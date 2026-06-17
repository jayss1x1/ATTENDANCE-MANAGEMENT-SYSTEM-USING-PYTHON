"""
EduTrack v3 — app.py
====================
Rules:
  - Attendance locked after first submission
  - Only advisor approval can change a locked record
  - Notifications stored in DB per user, dismissed manually
  - Period order shuffled by date seed (same day = same order)
"""

from flask import (Flask, render_template, request, redirect,
                   url_for, session, flash, make_response, jsonify)
import pymysql, pymysql.cursors
from datetime import date
from functools import wraps
from reportlab.lib.pagesizes import A4
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib import colors
from reportlab.lib.units import cm
import io, hashlib, random

app = Flask(__name__)
app.secret_key = 'edutrack_v3_2024'

DB_CONFIG = {
    'host': 'localhost', 'user': 'root', 'password': '',
    'database': 'edutrack_db', 'charset': 'utf8mb4',
    'cursorclass': pymysql.cursors.DictCursor
}

# ═══════════════════════════════════════════
# DATABASE UTILITIES
# ═══════════════════════════════════════════

def get_db():
    """Open and return a new MySQL connection."""
    return pymysql.connect(**DB_CONFIG)

def query_one(sql, params=()):
    """Run SELECT, return first row dict or None."""
    db = get_db()
    try:
        with db.cursor() as c:
            c.execute(sql, params)
            return c.fetchone()
    finally:
        db.close()

def query_all(sql, params=()):
    """Run SELECT, return list of row dicts."""
    db = get_db()
    try:
        with db.cursor() as c:
            c.execute(sql, params)
            return c.fetchall()
    finally:
        db.close()

def execute_write(sql, params=()):
    """Run INSERT/UPDATE/DELETE. Returns lastrowid."""
    db = get_db()
    try:
        with db.cursor() as c:
            c.execute(sql, params)
        db.commit()
        return c.lastrowid
    finally:
        db.close()

# ═══════════════════════════════════════════
# AUTH DECORATORS
# ═══════════════════════════════════════════

def faculty_required(f):
    """Block if not logged in as faculty."""
    @wraps(f)
    def wrap(*a, **kw):
        if session.get('role') not in ('advisor', 'teacher'):
            return redirect(url_for('login'))
        return f(*a, **kw)
    return wrap

def advisor_required(f):
    """Block if not a class advisor."""
    @wraps(f)
    def wrap(*a, **kw):
        if session.get('role') != 'advisor':
            flash('Only class advisors can access this.', 'error')
            return redirect(url_for('faculty_home'))
        return f(*a, **kw)
    return wrap

def student_required(f):
    """Block if not logged in as student."""
    @wraps(f)
    def wrap(*a, **kw):
        if session.get('role') != 'student':
            return redirect(url_for('login'))
        return f(*a, **kw)
    return wrap

# ═══════════════════════════════════════════
# NOTIFICATION FUNCTIONS
# ═══════════════════════════════════════════

def create_notification(user_type, user_id, message, notif_type='info'):
    """Create a new notification for a user if it doesn't already exist unread."""
    existing = query_one(
        """SELECT id FROM notifications
           WHERE user_type=%s AND user_id=%s AND message=%s AND is_read=0""",
        (user_type, user_id, message)
    )
    if not existing:
        execute_write(
            "INSERT INTO notifications (user_type,user_id,message,type) VALUES (%s,%s,%s,%s)",
            (user_type, user_id, message, notif_type)
        )

def get_unread_notifications(user_type, user_id):
    """Return all unread notifications for a user, newest first."""
    return query_all(
        """SELECT * FROM notifications WHERE user_type=%s AND user_id=%s AND is_read=0
           ORDER BY created_at DESC""",
        (user_type, user_id)
    )

def get_all_notifications(user_type, user_id):
    """Return all notifications (read + unread) for a user, newest first."""
    return query_all(
        """SELECT * FROM notifications WHERE user_type=%s AND user_id=%s
           ORDER BY created_at DESC LIMIT 50""",
        (user_type, user_id)
    )

def count_unread(user_type, user_id):
    """Return count of unread notifications for navbar badge."""
    row = query_one(
        "SELECT COUNT(*) as cnt FROM notifications WHERE user_type=%s AND user_id=%s AND is_read=0",
        (user_type, user_id)
    )
    return row['cnt'] if row else 0

def generate_advisor_login_notifications(faculty_id, class_id):
    """
    On advisor login: generate notifications for
    - Students below 75%
    - Students with 3+ consecutive absences
    - Pending correction requests
    """
    students = get_students_by_class(class_id)
    for stu in students:
        stats = get_student_overall_stats(stu['id'])
        if stats['total'] > 0 and stats['percentage'] < 75:
            create_notification('faculty', faculty_id,
                f"⚠️ {stu['name']} ({stu['roll_number']}) is at {stats['percentage']}% overall attendance",
                'warning')

    for a in get_consecutive_absences_for_class(class_id):
        create_notification('faculty', faculty_id,
            f"🚨 {a['name']} ({a['roll']}) absent for {a['days']} consecutive days",
            'error')

    for cr in get_pending_corrections_for_class(class_id):
        create_notification('faculty', faculty_id,
            f"📋 Correction request: {cr['student_name']} — {cr['subject']} on {cr['date']}",
            'info')

def generate_student_login_notifications(student_id, class_id):
    """On student login: generate notifications for subjects below 75%."""
    for s in calculate_student_subject_stats(student_id, class_id):
        if s['below75']:
            create_notification('student', student_id,
                f"⚠️ Your attendance in {s['subject']} is {s['percentage']}% — below 75%!",
                'warning')

# ═══════════════════════════════════════════
# STUDENT & ATTENDANCE FUNCTIONS
# ═══════════════════════════════════════════

def get_students_by_class(class_id):
    """Return all students in a class ordered by roll number."""
    return query_all(
        "SELECT id, name, roll_number FROM students WHERE class_id=%s ORDER BY roll_number",
        (class_id,)
    )

def get_faculty_assignments(faculty_id):
    """Return all assignments for a faculty member with class and subject info."""
    return query_all(
        """SELECT fa.id, fa.subject, fa.period_number,
                  c.class_name, c.department, c.id as class_id
           FROM faculty_assignments fa
           JOIN classes c ON fa.class_id = c.id
           WHERE fa.faculty_id=%s
           ORDER BY c.class_name, fa.period_number""",
        (faculty_id,)
    )

def get_shuffled_assignments(faculty_id, target_date):
    """
    Return faculty assignments in a date-seeded shuffled order.
    Same date = same shuffle (consistent all day).
    Different date = different order (changes daily).
    """
    assignments = list(get_faculty_assignments(faculty_id))
    seed = int(hashlib.md5(str(target_date).encode()).hexdigest(), 16) % 99999
    rng  = random.Random(seed)
    rng.shuffle(assignments)
    return assignments

def is_attendance_locked(assignment_id, att_date):
    """Check if attendance is already submitted and locked for this assignment+date."""
    row = query_one(
        "SELECT COUNT(*) as cnt FROM attendance WHERE assignment_id=%s AND date=%s AND is_locked=1",
        (assignment_id, att_date)
    )
    return (row['cnt'] > 0) if row else False

def get_existing_attendance(assignment_id, att_date):
    """Return {student_id: status} for a given assignment and date."""
    rows = query_all(
        "SELECT student_id, status FROM attendance WHERE assignment_id=%s AND date=%s",
        (assignment_id, att_date)
    )
    return {r['student_id']: r['status'] for r in rows}

def save_and_lock_attendance(assignment_id, att_date, student_ids, statuses):
    """
    Insert attendance for all students and lock immediately.
    Only called if attendance is NOT already locked.
    Returns number of records saved.
    """
    asgn = query_one("SELECT class_id FROM faculty_assignments WHERE id=%s", (assignment_id,))
    if not asgn:
        return 0
    db = get_db()
    count = 0
    try:
        with db.cursor() as c:
            for sid, status in zip(student_ids, statuses):
                c.execute(
                    """INSERT INTO attendance (student_id, assignment_id, date, status, is_locked)
                       VALUES (%s,%s,%s,%s,1)
                       ON DUPLICATE KEY UPDATE status=VALUES(status)""",
                    (sid, assignment_id, att_date, status)
                )
                count += 1
        db.commit()
    finally:
        db.close()
    return count

def calculate_student_subject_stats(student_id, class_id):
    """
    Return per-subject attendance stats for a student including faculty name.
    Each item: subject, period, faculty_name, total, present, absent, percentage, below75
    """
    assignments = query_all(
        """SELECT fa.id, fa.subject, fa.period_number, f.name as faculty_name
           FROM faculty_assignments fa
           JOIN faculty f ON fa.faculty_id = f.id
           WHERE fa.class_id=%s ORDER BY fa.period_number""",
        (class_id,)
    )
    stats = []
    for asgn in assignments:
        row = query_one(
            """SELECT COUNT(*) as total,
                      SUM(CASE WHEN status='Present' THEN 1 ELSE 0 END) as present_count
               FROM attendance WHERE student_id=%s AND assignment_id=%s""",
            (student_id, asgn['id'])
        )
        total   = row['total'] or 0
        present = int(row['present_count'] or 0)
        pct     = round((present / total * 100), 1) if total > 0 else 0
        stats.append({
            'assignment_id': asgn['id'],
            'subject':       asgn['subject'],
            'period':        asgn['period_number'],
            'faculty_name':  asgn['faculty_name'],
            'total':         total,
            'present':       present,
            'absent':        total - present,
            'percentage':    pct,
            'below75':       pct < 75 and total > 0,
            'can_miss':      max(int(present - 0.75 * total), 0)
        })
    return stats

def get_student_overall_stats(student_id):
    """Return total, present, absent, percentage for a student across ALL subjects."""
    row = query_one(
        """SELECT COUNT(*) as total,
                  SUM(CASE WHEN status='Present' THEN 1 ELSE 0 END) as present_count
           FROM attendance WHERE student_id=%s""",
        (student_id,)
    )
    total   = row['total'] or 0
    present = int(row['present_count'] or 0)
    pct     = round((present / total * 100), 1) if total > 0 else 0
    return {'total': total, 'present': present, 'absent': total - present, 'percentage': pct}

def get_students_with_stats(class_id):
    """Return all students with their overall attendance stats for advisor dashboard."""
    result = []
    for stu in get_students_by_class(class_id):
        stats = get_student_overall_stats(stu['id'])
        result.append({
            'id': stu['id'], 'name': stu['name'], 'roll': stu['roll_number'],
            **stats, 'below75': stats['percentage'] < 75 and stats['total'] > 0
        })
    return result

def get_low_attendance_students(class_id):
    """
    Return students below 75% with full subject-wise breakdown.
    Used for the dedicated Low Attendance page.
    """
    result = []
    for stu in get_students_by_class(class_id):
        subject_stats = calculate_student_subject_stats(stu['id'], class_id)
        overall       = get_student_overall_stats(stu['id'])
        if overall['percentage'] < 75 and overall['total'] > 0:
            result.append({
                'id': stu['id'], 'name': stu['name'], 'roll': stu['roll_number'],
                'overall': overall, 'subjects': subject_stats
            })
    return result

def get_consecutive_absences_for_class(class_id):
    """Return students with 3+ consecutive absences across all subjects."""
    alerts = []
    for stu in get_students_by_class(class_id):
        rows = query_all(
            "SELECT date, status FROM attendance WHERE student_id=%s ORDER BY date DESC LIMIT 10",
            (stu['id'],)
        )
        consec = 0
        for row in rows:
            if row['status'] == 'Absent':
                consec += 1
            else:
                break
        if consec >= 3:
            alerts.append({'name': stu['name'], 'roll': stu['roll_number'], 'days': consec})
    return alerts

def get_today_summary(class_id):
    """Return present_today, absent_today, total_students for advisor dashboard."""
    total = query_one("SELECT COUNT(*) as cnt FROM students WHERE class_id=%s", (class_id,))['cnt']
    present = query_one(
        """SELECT COUNT(DISTINCT a.student_id) as cnt FROM attendance a
           JOIN faculty_assignments fa ON a.assignment_id=fa.id
           WHERE fa.class_id=%s AND a.date=%s AND a.status='Present'""",
        (class_id, date.today())
    )['cnt']
    return present, total - present, total

def get_pending_corrections_for_class(class_id):
    """Return all pending correction requests from students in this class."""
    return query_all(
        """SELECT cr.id, s.name as student_name, s.roll_number,
                  fa.subject, a.date, a.status, cr.reason, cr.created_at, a.id as att_id
           FROM correction_requests cr
           JOIN students s             ON cr.student_id    = s.id
           JOIN attendance a           ON cr.attendance_id = a.id
           JOIN faculty_assignments fa ON a.assignment_id  = fa.id
           WHERE s.class_id=%s AND cr.status='Pending'
           ORDER BY cr.created_at DESC""",
        (class_id,)
    )

def get_student_history(student_id):
    """Return full attendance history for a student newest first."""
    return query_all(
        """SELECT a.id as att_id, a.date, a.status, fa.subject, fa.period_number
           FROM attendance a
           JOIN faculty_assignments fa ON a.assignment_id=fa.id
           WHERE a.student_id=%s ORDER BY a.date DESC, fa.period_number""",
        (student_id,)
    )

def get_student_correction_requests(student_id):
    """Return all correction requests submitted by a student."""
    return query_all(
        """SELECT cr.id, cr.reason, cr.status, cr.created_at, fa.subject, a.date
           FROM correction_requests cr
           JOIN attendance a           ON cr.attendance_id=a.id
           JOIN faculty_assignments fa ON a.assignment_id=fa.id
           WHERE cr.student_id=%s ORDER BY cr.created_at DESC LIMIT 20""",
        (student_id,)
    )

def get_advisor_records(class_id, f_date='', f_subject='', f_student=''):
    """Return attendance records for advisor with optional filters."""
    sql    = """SELECT a.id, s.name as student_name, s.roll_number,
                       fa.subject, fa.period_number, a.date, a.status
                FROM attendance a
                JOIN students s             ON a.student_id    = s.id
                JOIN faculty_assignments fa ON a.assignment_id = fa.id
                WHERE fa.class_id=%s"""
    params = [class_id]
    if f_date:    sql += " AND a.date=%s";                              params.append(f_date)
    if f_subject: sql += " AND fa.subject=%s";                          params.append(f_subject)
    if f_student: sql += " AND (s.name LIKE %s OR s.roll_number LIKE %s)"; params.extend([f'%{f_student}%', f'%{f_student}%'])
    sql += " ORDER BY a.date DESC, fa.period_number, s.roll_number LIMIT 500"
    return query_all(sql, params)

# ═══════════════════════════════════════════
# PDF BUILDER
# ═══════════════════════════════════════════

def build_pdf(class_name, dept, records, f_subject='', overall_pct=None):
    """Build and return a PDF BytesIO buffer for attendance records."""
    buf    = io.BytesIO()
    doc    = SimpleDocTemplate(buf, pagesize=A4,
                               leftMargin=1.5*cm, rightMargin=1.5*cm,
                               topMargin=2*cm, bottomMargin=2*cm)
    styles = getSampleStyleSheet()
    story  = []

    title_s = ParagraphStyle('T', parent=styles['Title'],   fontSize=16, spaceAfter=4,
                              textColor=colors.HexColor('#0d1117'))
    sub_s   = ParagraphStyle('S', parent=styles['Normal'],  fontSize=10, spaceAfter=6,
                              textColor=colors.grey)
    pct_s   = ParagraphStyle('P', parent=styles['Normal'],  fontSize=11, spaceAfter=10,
                              textColor=colors.HexColor('#059669'), fontName='Helvetica-Bold')

    story.append(Paragraph("EduTrack — Attendance Report", title_s))
    story.append(Paragraph(f"{class_name} · {dept}", sub_s))
    if f_subject: story.append(Paragraph(f"Subject: {f_subject}", sub_s))
    if overall_pct is not None:
        story.append(Paragraph(f"Overall Attendance Rate: {overall_pct}%", pct_s))
    story.append(Spacer(1, 0.3*cm))

    data = [['Roll No.','Student Name','Subject','Period','Date','Status']]
    for r in records:
        data.append([r['roll_number'], r['student_name'], r['subject'],
                     str(r['period_number']), str(r['date']), r['status']])
    if len(data) == 1:
        data.append(['—','No records found','','','',''])

    t = Table(data, colWidths=[2.5*cm, 4.8*cm, 4.5*cm, 1.5*cm, 3*cm, 2.2*cm])
    t.setStyle(TableStyle([
        ('BACKGROUND',     (0,0), (-1,0),  colors.HexColor('#0d1117')),
        ('TEXTCOLOR',      (0,0), (-1,0),  colors.white),
        ('FONTNAME',       (0,0), (-1,0),  'Helvetica-Bold'),
        ('FONTSIZE',       (0,0), (-1,0),  9),
        ('ROWBACKGROUNDS', (0,1), (-1,-1), [colors.white, colors.HexColor('#f0fdf4')]),
        ('FONTSIZE',       (0,1), (-1,-1), 8),
        ('GRID',           (0,0), (-1,-1), 0.4, colors.HexColor('#d1d5db')),
        ('ALIGN',          (0,0), (-1,-1), 'CENTER'),
        ('VALIGN',         (0,0), (-1,-1), 'MIDDLE'),
        ('PADDING',        (0,0), (-1,-1), 5),
    ]))
    for i, row in enumerate(data[1:], 1):
        if row[5] == 'Present':
            t.setStyle(TableStyle([('TEXTCOLOR',(5,i),(5,i), colors.HexColor('#16a34a'))]))
        elif row[5] == 'Absent':
            t.setStyle(TableStyle([('TEXTCOLOR',(5,i),(5,i), colors.HexColor('#dc2626'))]))
    story.append(t)
    doc.build(story)
    buf.seek(0)
    return buf

# ═══════════════════════════════════════════
# LOGIN / LOGOUT
# ═══════════════════════════════════════════

@app.route('/', methods=['GET', 'POST'])
def login():
    """Landing page — redirect if already logged in."""
    role = session.get('role')
    if role == 'advisor':  return redirect(url_for('advisor_dashboard'))
    if role == 'teacher':  return redirect(url_for('faculty_home'))
    if role == 'student':  return redirect(url_for('student_dashboard'))
    return render_template('login.html')

@app.route('/faculty/login', methods=['POST'])
def faculty_login():
    """Authenticate faculty. Redirect to advisor or teacher home."""
    username = request.form.get('username','').strip()
    password = request.form.get('password','').strip()
    fac = query_one("SELECT * FROM faculty WHERE username=%s AND password=%s", (username, password))
    if not fac:
        flash('INVALID', 'error')
        return redirect(url_for('login'))
    session.update({
        'user_id': fac['id'], 'user_name': fac['name'],
        'role': 'advisor' if fac['is_advisor'] else 'teacher'
    })
    if fac['is_advisor']:
        session['advisor_class_id'] = fac['advisor_class_id']
        cls = query_one("SELECT class_name, department FROM classes WHERE id=%s", (fac['advisor_class_id'],))
        session['class_name'] = cls['class_name'] if cls else ''
        session['department'] = cls['department']  if cls else ''
        generate_advisor_login_notifications(fac['id'], fac['advisor_class_id'])
        flash('ADVISOR_LOGIN', 'success')
        return redirect(url_for('advisor_dashboard'))
    flash('TEACHER_LOGIN', 'success')
    return redirect(url_for('faculty_home'))

@app.route('/student/login', methods=['POST'])
def student_login():
    """Authenticate student by roll number."""
    roll     = request.form.get('roll_number','').strip()
    password = request.form.get('password','').strip()
    stu = query_one(
        """SELECT s.*, c.class_name, c.department FROM students s
           JOIN classes c ON s.class_id=c.id
           WHERE s.roll_number=%s AND s.password=%s""",
        (roll, password)
    )
    if not stu:
        flash('INVALID', 'error')
        return redirect(url_for('login'))
    session.update({
        'user_id': stu['id'], 'user_name': stu['name'], 'roll': stu['roll_number'],
        'role': 'student', 'class_id': stu['class_id'],
        'class_name': stu['class_name'], 'department': stu['department']
    })
    generate_student_login_notifications(stu['id'], stu['class_id'])
    flash('STUDENT_LOGIN', 'success')
    return redirect(url_for('student_dashboard'))

@app.route('/logout')
def logout():
    """Clear session and return to login."""
    session.clear()
    flash('LOGOUT', 'info')
    return redirect(url_for('login'))

# ═══════════════════════════════════════════
# FACULTY HOME (Teacher — pick date + assignment)
# ═══════════════════════════════════════════

@app.route('/faculty')
@faculty_required
def faculty_home():
    """Teacher home: show assignments shuffled by today's date."""
    if session.get('role') == 'advisor':
        return redirect(url_for('advisor_dashboard'))
    selected_date = request.args.get('date', str(date.today()))
    assignments   = get_shuffled_assignments(session['user_id'], selected_date)
    unread        = count_unread('faculty', session['user_id'])
    return render_template('faculty_home.html',
        assignments=assignments, selected_date=selected_date, unread=unread)

# ═══════════════════════════════════════════
# MARK ATTENDANCE
# ═══════════════════════════════════════════

@app.route('/faculty/mark/<int:assignment_id>', methods=['GET', 'POST'])
@faculty_required
def mark_attendance(assignment_id):
    """
    GET  → Show attendance form. If locked, show read-only locked view.
    POST → Save and lock attendance (only if not already locked).
    """
    att_date   = request.args.get('date', str(date.today()))
    assignment = query_one(
        """SELECT fa.*, c.class_name, c.department, f.name as faculty_name
           FROM faculty_assignments fa
           JOIN classes c ON fa.class_id=c.id
           JOIN faculty f ON fa.faculty_id=f.id
           WHERE fa.id=%s""",
        (assignment_id,)
    )
    if not assignment:
        flash('Assignment not found.', 'error')
        return redirect(url_for('faculty_home'))

    # Security: only the assigned faculty (or advisor of that class) can access
    if assignment['faculty_id'] != session['user_id']:
        if session.get('role') != 'advisor':
            flash('Access denied.', 'error')
            return redirect(url_for('faculty_home'))

    locked   = is_attendance_locked(assignment_id, att_date)
    students = get_students_by_class(assignment['class_id'])
    existing = get_existing_attendance(assignment_id, att_date)
    unread   = count_unread('faculty', session['user_id'])

    if request.method == 'POST':
        if locked:
            flash('Attendance is locked and cannot be changed. Students must raise a correction request.', 'error')
            return redirect(url_for('mark_attendance', assignment_id=assignment_id, date=att_date))
        att_date    = request.form.get('date', str(date.today()))
        student_ids = request.form.getlist('student_ids')
        statuses    = request.form.getlist('statuses')
        count       = save_and_lock_attendance(assignment_id, att_date, student_ids, statuses)
        flash(f'MARKED:{count}', 'success')
        if session.get('role') == 'advisor':
            return redirect(url_for('advisor_dashboard'))
        return redirect(url_for('faculty_home'))

    return render_template('mark_attendance.html',
        assignment=assignment, students=students,
        existing=existing, locked=locked, att_date=att_date, unread=unread)

# ═══════════════════════════════════════════
# ADVISOR — DASHBOARD
# ═══════════════════════════════════════════

@app.route('/advisor')
@faculty_required
@advisor_required
def advisor_dashboard():
    """Main advisor dashboard with stats, alerts, quick mark, student overview."""
    class_id   = session['advisor_class_id']
    present_today, absent_today, total_students = get_today_summary(class_id)
    student_stats      = get_students_with_stats(class_id)
    consecutive_alerts = get_consecutive_absences_for_class(class_id)
    my_assignments     = get_shuffled_assignments(session['user_id'], str(date.today()))
    below75_count      = sum(1 for s in student_stats if s['below75'])
    pending_count      = len(get_pending_corrections_for_class(class_id))
    unread             = count_unread('faculty', session['user_id'])

    return render_template('advisor_dashboard.html',
        student_stats=student_stats,
        my_assignments=my_assignments,
        present_today=present_today,
        absent_today=absent_today,
        total_students=total_students,
        below75_count=below75_count,
        pending_count=pending_count,
        consecutive_alerts=consecutive_alerts,
        unread=unread,
        today=date.today()
    )

# ═══════════════════════════════════════════
# ADVISOR — MANAGE STUDENTS
# ═══════════════════════════════════════════

@app.route('/advisor/students')
@faculty_required
@advisor_required
def advisor_students():
    """Dedicated page to manage students — add, edit, remove."""
    class_id  = session['advisor_class_id']
    students  = get_students_with_stats(class_id)
    unread    = count_unread('faculty', session['user_id'])
    return render_template('advisor_students.html', students=students, unread=unread)

@app.route('/advisor/add-student', methods=['POST'])
@faculty_required
@advisor_required
def add_student():
    """Add a new student. Default password = roll number."""
    name = request.form.get('name','').strip()
    roll = request.form.get('roll_number','').strip()
    if not name or not roll:
        flash('Name and roll number are required.', 'error')
        return redirect(url_for('advisor_students'))
    try:
        execute_write(
            "INSERT INTO students (name, roll_number, password, class_id) VALUES (%s,%s,%s,%s)",
            (name, roll, roll, session['advisor_class_id'])
        )
        flash(f'STUDENT_ADDED:{name}:{roll}', 'success')
    except pymysql.IntegrityError:
        flash(f'Roll number {roll} already exists.', 'error')
    return redirect(url_for('advisor_students'))

@app.route('/advisor/edit-student/<int:sid>', methods=['POST'])
@faculty_required
@advisor_required
def edit_student(sid):
    """Update a student's name."""
    name = request.form.get('name','').strip()
    execute_write(
        "UPDATE students SET name=%s WHERE id=%s AND class_id=%s",
        (name, sid, session['advisor_class_id'])
    )
    flash('Student updated.', 'success')
    return redirect(url_for('advisor_students'))

@app.route('/advisor/delete-student/<int:sid>', methods=['POST'])
@faculty_required
@advisor_required
def delete_student(sid):
    """Remove a student (cascades attendance)."""
    execute_write(
        "DELETE FROM students WHERE id=%s AND class_id=%s",
        (sid, session['advisor_class_id'])
    )
    flash('Student removed.', 'info')
    return redirect(url_for('advisor_students'))

# ═══════════════════════════════════════════
# ADVISOR — LOW ATTENDANCE PAGE
# ═══════════════════════════════════════════

@app.route('/advisor/low-attendance')
@faculty_required
@advisor_required
def low_attendance():
    """Dedicated page showing all students below 75% with subject-wise breakdown."""
    class_id = session['advisor_class_id']
    students = get_low_attendance_students(class_id)
    unread   = count_unread('faculty', session['user_id'])
    return render_template('advisor_low_attendance.html', students=students, unread=unread)

# ═══════════════════════════════════════════
# ADVISOR — CORRECTIONS PAGE
# ═══════════════════════════════════════════

@app.route('/advisor/corrections')
@faculty_required
@advisor_required
def advisor_corrections():
    """Dedicated page showing all pending correction requests."""
    class_id    = session['advisor_class_id']
    corrections = get_pending_corrections_for_class(class_id)
    unread      = count_unread('faculty', session['user_id'])
    return render_template('advisor_corrections.html', corrections=corrections, unread=unread)

@app.route('/advisor/correction/<int:cid>/<action>', methods=['POST'])
@faculty_required
@advisor_required
def handle_correction(cid, action):
    """Approve or reject a correction request. If approved, unlock and flip to Present."""
    if action == 'approve':
        row = query_one("SELECT attendance_id, student_id FROM correction_requests WHERE id=%s", (cid,))
        if row:
            execute_write("UPDATE attendance SET status='Present', is_locked=1 WHERE id=%s", (row['attendance_id'],))
            create_notification('student', row['student_id'],
                '✅ Your correction request was approved — attendance updated to Present.', 'success')
        execute_write("UPDATE correction_requests SET status='Approved' WHERE id=%s", (cid,))
        flash('APPROVED', 'success')
    else:
        row = query_one("SELECT student_id FROM correction_requests WHERE id=%s", (cid,))
        if row:
            create_notification('student', row['student_id'],
                '❌ Your correction request was reviewed and rejected by the advisor.', 'error')
        execute_write("UPDATE correction_requests SET status='Rejected' WHERE id=%s", (cid,))
        flash('REJECTED', 'info')
    return redirect(url_for('advisor_corrections'))

# ═══════════════════════════════════════════
# ADVISOR — RECORDS & PDF EXPORT
# ═══════════════════════════════════════════

@app.route('/advisor/records')
@faculty_required
@advisor_required
def advisor_records():
    """Records page with filters and PDF export options."""
    class_id  = session['advisor_class_id']
    f_date    = request.args.get('date','')
    f_subject = request.args.get('subject','')
    f_student = request.args.get('student','')
    records   = get_advisor_records(class_id, f_date, f_subject, f_student)
    subjects  = query_all(
        "SELECT DISTINCT subject FROM faculty_assignments WHERE class_id=%s ORDER BY period_number",
        (class_id,)
    )
    present = sum(1 for r in records if r['status']=='Present')
    absent  = len(records) - present
    rate    = round((present/len(records)*100),1) if records else 0
    unread  = count_unread('faculty', session['user_id'])
    return render_template('advisor_records.html',
        records=records, subjects=subjects,
        f_date=f_date, f_subject=f_subject, f_student=f_student,
        present=present, absent=absent, rate=rate, unread=unread)

@app.route('/advisor/export-pdf')
@faculty_required
@advisor_required
def export_pdf():
    """Export attendance to PDF. Supports full or subject-wise export."""
    class_id   = session['advisor_class_id']
    class_name = session['class_name']
    department = session['department']
    f_date     = request.args.get('date','')
    f_subject  = request.args.get('subject','')
    f_student  = request.args.get('student','')
    records    = get_advisor_records(class_id, f_date, f_subject, f_student)
    present    = sum(1 for r in records if r['status']=='Present')
    overall_pct= round((present/len(records)*100),1) if records else 0
    buf        = build_pdf(class_name, department, records, f_subject, overall_pct)
    response   = make_response(buf.read())
    response.headers['Content-Type']        = 'application/pdf'
    fname = f"attendance_{class_name}_{f_subject or 'all'}_{f_date or 'all'}.pdf"
    response.headers['Content-Disposition'] = f'attachment; filename="{fname}"'
    return response

# ═══════════════════════════════════════════
# NOTIFICATIONS
# ═══════════════════════════════════════════

@app.route('/notifications')
def notifications_page():
    """Show all notifications for the logged-in user."""
    role    = session.get('role')
    user_id = session.get('user_id')
    if not role or not user_id:
        return redirect(url_for('login'))
    user_type   = 'faculty' if role in ('advisor','teacher') else 'student'
    notifs      = get_all_notifications(user_type, user_id)
    unread      = count_unread(user_type, user_id)
    return render_template('notifications.html', notifs=notifs, unread=unread)

@app.route('/notifications/dismiss/<int:nid>', methods=['POST'])
def dismiss_one(nid):
    """Dismiss a single notification."""
    role    = session.get('role')
    user_id = session.get('user_id')
    user_type = 'faculty' if role in ('advisor','teacher') else 'student'
    execute_write(
        "UPDATE notifications SET is_read=1 WHERE id=%s AND user_type=%s AND user_id=%s",
        (nid, user_type, user_id)
    )
    flash('NOTIF_DISMISSED', 'info')
    return redirect(url_for('notifications_page'))

@app.route('/notifications/dismiss-all', methods=['POST'])
def dismiss_all():
    """Dismiss all notifications for the current user."""
    role    = session.get('role')
    user_id = session.get('user_id')
    user_type = 'faculty' if role in ('advisor','teacher') else 'student'
    execute_write(
        "UPDATE notifications SET is_read=1 WHERE user_type=%s AND user_id=%s",
        (user_type, user_id)
    )
    flash('ALL_DISMISSED', 'success')
    return redirect(url_for('notifications_page'))

# ═══════════════════════════════════════════
# STUDENT DASHBOARD
# ═══════════════════════════════════════════

@app.route('/student')
@student_required
def student_dashboard():
    """Student main dashboard with overall % ring and subject cards."""
    student_id    = session['user_id']
    class_id      = session['class_id']
    subject_stats = calculate_student_subject_stats(student_id, class_id)
    overall       = get_student_overall_stats(student_id)
    unread        = count_unread('student', student_id)
    return render_template('student_dashboard.html',
        subject_stats=subject_stats, overall=overall, unread=unread)

@app.route('/student/history')
@student_required
def student_history():
    """Student full attendance history page."""
    student_id = session['user_id']
    history    = get_student_history(student_id)
    unread     = count_unread('student', student_id)
    return render_template('student_history.html', history=history, unread=unread)

@app.route('/student/corrections')
@student_required
def student_corrections():
    """Student correction requests page."""
    student_id  = session['user_id']
    history     = get_student_history(student_id)
    my_requests = get_student_correction_requests(student_id)
    unread      = count_unread('student', student_id)
    return render_template('student_corrections.html',
        history=history, my_requests=my_requests, unread=unread)

@app.route('/student/request-correction', methods=['POST'])
@student_required
def request_correction():
    """Student submits a correction request for a wrongly marked absent record."""
    att_id     = request.form.get('attendance_id','').strip()
    reason     = request.form.get('reason','').strip()
    student_id = session['user_id']
    if not att_id or not reason:
        flash('Provide a reason.', 'error')
        return redirect(url_for('student_corrections'))
    rec = query_one("SELECT id FROM attendance WHERE id=%s AND student_id=%s", (att_id, student_id))
    if not rec:
        flash('Invalid record.', 'error')
        return redirect(url_for('student_corrections'))
    dup = query_one(
        "SELECT id FROM correction_requests WHERE attendance_id=%s AND student_id=%s AND status='Pending'",
        (att_id, student_id)
    )
    if dup:
        flash('A pending request already exists for this record.', 'info')
        return redirect(url_for('student_corrections'))
    execute_write(
        "INSERT INTO correction_requests (student_id, attendance_id, reason) VALUES (%s,%s,%s)",
        (student_id, att_id, reason)
    )
    flash('CORRECTION_SUBMITTED', 'success')
    return redirect(url_for('student_corrections'))

@app.route('/student/change-password', methods=['GET', 'POST'])
@student_required
def change_password():
    """Dedicated change password page for students."""
    unread = count_unread('student', session['user_id'])
    if request.method == 'POST':
        current  = request.form.get('current_password','').strip()
        new_pass = request.form.get('new_password','').strip()
        confirm  = request.form.get('confirm_password','').strip()
        stu = query_one("SELECT id FROM students WHERE id=%s AND password=%s", (session['user_id'], current))
        if not stu:
            flash('Current password is incorrect.', 'error')
            return render_template('change_password.html', unread=unread)
        if new_pass != confirm:
            flash('New passwords do not match.', 'error')
            return render_template('change_password.html', unread=unread)
        if len(new_pass) < 4:
            flash('Password must be at least 4 characters.', 'error')
            return render_template('change_password.html', unread=unread)
        execute_write("UPDATE students SET password=%s WHERE id=%s", (new_pass, session['user_id']))
        flash('PASSWORD_CHANGED', 'success')
        return redirect(url_for('student_dashboard'))
    return render_template('change_password.html', unread=unread)

if __name__ == '__main__':
    app.run(debug=True, port=5000)

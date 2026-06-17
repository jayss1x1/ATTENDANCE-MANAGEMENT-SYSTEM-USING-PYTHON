# EduTrack v3 — Attendance Management System

## File Order (in exact order)

```
edutrack/
│
├── schema.sql                        ← STEP 1: Run in MySQL first
├── requirements.txt                  ← STEP 2: pip install
├── app.py                            ← STEP 3: Edit DB password, then run
│
├── static/
│   ├── style.css                     ← Auto-loaded (dark theme)
│   ├── sounds.js                     ← Auto-loaded (sounds + voice lines)
│   └── favicon.svg                   ← Browser tab icon
│
└── templates/
    ├── base.html                     ← Shared navbar, flash, bell icon
    ├── login.html                    ← Single login page (Faculty + Student)
    │
    ├── faculty_home.html             ← Teacher: pick date + shuffled periods
    ├── mark_attendance.html          ← Mark Present/Absent (locked after submit)
    │
    ├── advisor_dashboard.html        ← Advisor: main dashboard
    ├── advisor_students.html         ← Advisor: add/edit/remove students
    ├── advisor_low_attendance.html   ← Advisor: students below 75% with subject breakdown
    ├── advisor_corrections.html      ← Advisor: approve/reject correction requests
    ├── advisor_records.html          ← Advisor: filter records + PDF export
    │
    ├── student_dashboard.html        ← Student: overall ring + subject cards
    ├── student_history.html          ← Student: full attendance history
    ├── student_corrections.html      ← Student: raise correction requests
    ├── change_password.html          ← Student: dedicated change password page
    └── notifications.html            ← All users: notification centre
```

---

## Setup Steps

### Step 1 — MySQL (XAMPP)
1. Open phpMyAdmin → `http://localhost/phpmyadmin`
2. Create database named **`edutrack_db`**
3. Click **SQL** tab → paste contents of `schema.sql` → click **Go**

### Step 2 — Install packages
```bash
pip install -r requirements.txt
```

### Step 3 — Configure DB in app.py
```python
DB_CONFIG = {
    'host':     'localhost',
    'user':     'root',
    'password': '',        # ← your MySQL password (blank by default in XAMPP)
    'database': 'edutrack_db',
}
```

### Step 4 — Run
```bash
python app.py
```
Visit: **http://localhost:5000**

---

## Login Credentials

### Faculty — Advisors (full dashboard)
| Name              | Username | Password | Advises |
|-------------------|----------|----------|---------|
| Dr. Kavitha Rajan | kavitha  | pass123  | CSE-A   |
| Mr. Suresh Babu   | suresh   | pass123  | CSE-B   |
| Dr. Mohan Das     | mohan    | pass123  | ECE-A   |
| Mrs. Anitha Nair  | anitha   | pass123  | ECE-B   |
| Mrs. Nisha Thomas | nisha    | pass123  | IT-A    |
| Mr. Sanjay Gupta  | sanjay   | pass123  | MECH-A  |

### Faculty — Subject Teachers (mark attendance only)
| Name            | Username | Teaches Across                        |
|-----------------|----------|---------------------------------------|
| Mr. Rajesh Kumar| rajesh   | CSE-A, CSE-B, ECE-A, ECE-B, IT-A     |
| Mrs. Priya Mehta| priya_t  | CSE-A, ECE-A, ECE-B, MECH-A          |
| Mr. Arun Pillai | arun     | CSE-A, ECE-A, ECE-B, IT-A            |
| Mrs. Deepa Sharma| deepa   | CSE-A, CSE-B, IT-A, MECH-A           |
| Mr. Vijay Nair  | vijay    | ALL 6 classes (Mathematics)           |
| Mr. Karthik Menon| karthik | CSE-B, ECE-A, IT-A, MECH-A           |
| Mrs. Lakshmi Iyer| lakshmi | CSE-B, ECE-B, IT-A, MECH-A           |

### Students (Default password = Roll Number)
| Name          | Roll No.  | Class  |
|---------------|-----------|--------|
| Arjun Suresh  | 21CSA001  | CSE-A  |
| Priya Krishnan| 21CSA002  | CSE-A  |
| Rahul Menon   | 21CSA003  | CSE-A  |
| Akash Kumar   | 21CSB001  | CSE-B  |
| Faiz Ahmed    | 21ECA001  | ECE-A  |
| Lena George   | 21ITA001  | IT-A   |
| Qasim Ali     | 21MEA001  | MECH-A |

---

## Features

### All Users
- Single login page (Faculty / Student tabs)
- Female voice line on login, logout, errors, every operation
- Notification bell on navbar with unread count
- Dedicated notifications page — dismiss one or all
- Notifications stored in DB until dismissed

### Class Advisor
- Dashboard with today's summary stats
- Consecutive absence alerts (3+ days) with red pulse
- Quick mark their own subject periods (shuffled daily)
- Separate **Students** page — add/edit/remove (password auto = roll number)
- Separate **Low Attendance** page — all below 75% students with subject-wise breakdown
- Separate **Corrections** page — approve/reject student requests
- **Records** page — filter by date, subject, student + PDF export
- PDF has two options: full report and subject-wise filtered report
- Both PDFs include overall attendance percentage

### Subject Teacher
- Pick date → see assigned periods in shuffled order (changes daily)
- Click period → mark all students Present/Absent
- Each student's toggle is fully independent (radio bug fixed)
- Attendance locked after first submission
- If already submitted → shows read-only locked view

### Student
- Login with roll number
- Overall % animated ring (counts up on load)
- Subject-wise cards showing faculty name
- Below 75% warning banner
- Separate History page
- Separate Corrections page — raise request for wrongly marked absent records
- Separate Change Password page (redirects, not scroll down)

---

## Key Rules
- Attendance is **locked after first submission**
- Teacher **cannot re-mark** a locked period
- Only way to change: **student raises correction → advisor approves**
- Period order **shuffles daily** (same day = same order, next day = new order)

---

## Voice Lines (female TTS)
| Trigger | Voice Line |
|---------|-----------|
| Faculty login success | "Welcome back, [Name]. You are logged in as a class advisor." |
| Teacher login success | "Welcome back, [Name]. You are logged in." |
| Student login success | "Welcome back, [Name]. Here is your attendance overview." |
| Invalid login | "Invalid username or password. Please try again." |
| Logout | "Logged out successfully. Have a great day!" |
| Attendance saved | "Attendance saved successfully for [N] students." |
| Student added | "Student [Name] added. Default password is their roll number [roll]." |
| Password changed | "Password changed successfully." |
| Correction submitted | "Correction request submitted successfully. Your advisor will review it." |
| Correction approved | "Correction request approved. Attendance updated to present." |
| Correction rejected | "Correction request has been reviewed and rejected." |
| Notification dismissed | "Notification dismissed." |
| All dismissed | "All notifications dismissed." |

---

## Tech Stack
- **Backend** — Python 3, Flask
- **Database** — MySQL (via XAMPP / phpMyAdmin)
- **Frontend** — HTML + CSS (no frameworks)
- **PDF** — ReportLab
- **Sounds** — Web Audio API
- **Voice** — Browser SpeechSynthesis API (female voice)
- **Fonts** — Syne + DM Sans (Google Fonts)
- **Theme** — Dark `#0d1117`, Neon Blue `#00d4ff`, Neon Green `#00ff88`, Red `#ef4444`

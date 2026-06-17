-- =============================================
-- EduTrack v3 — Complete Schema
-- =============================================

CREATE DATABASE IF NOT EXISTS edutrack_db;
USE edutrack_db;

-- ─── Classes ───
CREATE TABLE IF NOT EXISTS classes (
    id         INT AUTO_INCREMENT PRIMARY KEY,
    class_name VARCHAR(50)  NOT NULL,
    department VARCHAR(100) NOT NULL
);

-- ─── Faculty ───
CREATE TABLE IF NOT EXISTS faculty (
    id               INT AUTO_INCREMENT PRIMARY KEY,
    name             VARCHAR(100) NOT NULL,
    username         VARCHAR(50)  UNIQUE NOT NULL,
    password         VARCHAR(100) NOT NULL,
    is_advisor       TINYINT(1)   DEFAULT 0,
    advisor_class_id INT          DEFAULT NULL,
    FOREIGN KEY (advisor_class_id) REFERENCES classes(id) ON DELETE SET NULL
);

-- ─── Faculty Assignments ───
CREATE TABLE IF NOT EXISTS faculty_assignments (
    id            INT AUTO_INCREMENT PRIMARY KEY,
    faculty_id    INT NOT NULL,
    class_id      INT NOT NULL,
    subject       VARCHAR(100) NOT NULL,
    period_number TINYINT NOT NULL,
    FOREIGN KEY (faculty_id) REFERENCES faculty(id) ON DELETE CASCADE,
    FOREIGN KEY (class_id)   REFERENCES classes(id) ON DELETE CASCADE,
    UNIQUE KEY unique_slot (class_id, period_number)
);

-- ─── Students ───
CREATE TABLE IF NOT EXISTS students (
    id          INT AUTO_INCREMENT PRIMARY KEY,
    name        VARCHAR(100) NOT NULL,
    roll_number VARCHAR(20)  UNIQUE NOT NULL,
    password    VARCHAR(100) NOT NULL,
    class_id    INT NOT NULL,
    FOREIGN KEY (class_id) REFERENCES classes(id) ON DELETE CASCADE
);

-- ─── Attendance (locked after first submission) ───
CREATE TABLE IF NOT EXISTS attendance (
    id            INT AUTO_INCREMENT PRIMARY KEY,
    student_id    INT NOT NULL,
    assignment_id INT NOT NULL,
    date          DATE NOT NULL,
    status        ENUM('Present','Absent') NOT NULL DEFAULT 'Absent',
    is_locked     TINYINT(1) DEFAULT 1,
    FOREIGN KEY (student_id)    REFERENCES students(id)            ON DELETE CASCADE,
    FOREIGN KEY (assignment_id) REFERENCES faculty_assignments(id) ON DELETE CASCADE,
    UNIQUE KEY no_dup (student_id, assignment_id, date)
);

-- ─── Correction Requests ───
CREATE TABLE IF NOT EXISTS correction_requests (
    id            INT AUTO_INCREMENT PRIMARY KEY,
    student_id    INT NOT NULL,
    attendance_id INT NOT NULL,
    reason        VARCHAR(255) NOT NULL,
    status        ENUM('Pending','Approved','Rejected') DEFAULT 'Pending',
    created_at    TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (student_id)    REFERENCES students(id)   ON DELETE CASCADE,
    FOREIGN KEY (attendance_id) REFERENCES attendance(id) ON DELETE CASCADE
);

-- ─── Notifications ───
CREATE TABLE IF NOT EXISTS notifications (
    id         INT AUTO_INCREMENT PRIMARY KEY,
    user_type  ENUM('faculty','student') NOT NULL,
    user_id    INT NOT NULL,
    message    TEXT NOT NULL,
    type       ENUM('warning','info','success','error') DEFAULT 'info',
    is_read    TINYINT(1) DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- =============================================
-- Sample Data
-- =============================================

INSERT INTO classes (class_name, department) VALUES
('CSE-A',  'Computer Science Engineering'),
('CSE-B',  'Computer Science Engineering'),
('ECE-A',  'Electronics & Communication'),
('ECE-B',  'Electronics & Communication'),
('IT-A',   'Information Technology'),
('MECH-A', 'Mechanical Engineering');

-- Advisors
INSERT INTO faculty (name, username, password, is_advisor, advisor_class_id) VALUES
('Dr. Kavitha Rajan',  'kavitha',  'pass123', 1, 1),
('Mr. Suresh Babu',    'suresh',   'pass123', 1, 2),
('Dr. Mohan Das',      'mohan',    'pass123', 1, 3),
('Mrs. Anitha Nair',   'anitha',   'pass123', 1, 4),
('Mrs. Nisha Thomas',  'nisha',    'pass123', 1, 5),
('Mr. Sanjay Gupta',   'sanjay',   'pass123', 1, 6);

-- Subject Teachers
INSERT INTO faculty (name, username, password, is_advisor, advisor_class_id) VALUES
('Mr. Rajesh Kumar',   'rajesh',   'pass123', 0, NULL),
('Mrs. Priya Mehta',   'priya_t',  'pass123', 0, NULL),
('Mr. Arun Pillai',    'arun',     'pass123', 0, NULL),
('Mrs. Deepa Sharma',  'deepa',    'pass123', 0, NULL),
('Mr. Vijay Nair',     'vijay',    'pass123', 0, NULL),
('Mr. Karthik Menon',  'karthik',  'pass123', 0, NULL),
('Mrs. Lakshmi Iyer',  'lakshmi',  'pass123', 0, NULL);

-- CSE-A (class 1)
INSERT INTO faculty_assignments (faculty_id, class_id, subject, period_number) VALUES
(1,  1, 'Data Structures',        1),
(7,  1, 'Operating Systems',      2),
(8,  1, 'Database Management',    3),
(9,  1, 'Computer Networks',      4),
(10, 1, 'Object Oriented Prog.',  5),
(11, 1, 'Mathematics',            6);

-- CSE-B (class 2)
INSERT INTO faculty_assignments (faculty_id, class_id, subject, period_number) VALUES
(2,  2, 'Data Structures',        1),
(1,  2, 'Operating Systems',      2),
(12, 2, 'Database Management',    3),
(13, 2, 'Computer Networks',      4),
(10, 2, 'Object Oriented Prog.',  5),
(11, 2, 'Mathematics',            6);

-- ECE-A (class 3)
INSERT INTO faculty_assignments (faculty_id, class_id, subject, period_number) VALUES
(3,  3, 'Circuit Theory',         1),
(7,  3, 'Electronic Devices',     2),
(8,  3, 'Signals & Systems',      3),
(9,  3, 'Digital Electronics',    4),
(12, 3, 'Microprocessors',        5),
(11, 3, 'Mathematics',            6);

-- ECE-B (class 4)
INSERT INTO faculty_assignments (faculty_id, class_id, subject, period_number) VALUES
(4,  4, 'Circuit Theory',         1),
(7,  4, 'Electronic Devices',     2),
(8,  4, 'Signals & Systems',      3),
(9,  4, 'Digital Electronics',    4),
(13, 4, 'Microprocessors',        5),
(11, 4, 'Mathematics',            6);

-- IT-A (class 5)
INSERT INTO faculty_assignments (faculty_id, class_id, subject, period_number) VALUES
(5,  5, 'Web Technology',         1),
(9,  5, 'Data Structures',        2),
(10, 5, 'Software Engineering',   3),
(12, 5, 'Database Management',    4),
(7,  5, 'Computer Networks',      5),
(11, 5, 'Mathematics',            6);

-- MECH-A (class 6)
INSERT INTO faculty_assignments (faculty_id, class_id, subject, period_number) VALUES
(6,  6, 'Engineering Mechanics',  1),
(13, 6, 'Thermodynamics',         2),
(10, 6, 'Fluid Mechanics',        3),
(8,  6, 'Manufacturing Processes',4),
(12, 6, 'Theory of Machines',     5),
(11, 6, 'Mathematics',            6);

-- Students CSE-A
INSERT INTO students (name, roll_number, password, class_id) VALUES
('Arjun Suresh',    '21CSA001', '21CSA001', 1),
('Priya Krishnan',  '21CSA002', '21CSA002', 1),
('Rahul Menon',     '21CSA003', '21CSA003', 1),
('Sneha Rajan',     '21CSA004', '21CSA004', 1),
('Kiran Thomas',    '21CSA005', '21CSA005', 1),
('Divya Pillai',    '21CSA006', '21CSA006', 1),
('Aditya Varma',    '21CSA007', '21CSA007', 1),
('Meera Nair',      '21CSA008', '21CSA008', 1);

-- Students CSE-B
INSERT INTO students (name, roll_number, password, class_id) VALUES
('Akash Kumar',     '21CSB001', '21CSB001', 2),
('Bhavana Iyer',    '21CSB002', '21CSB002', 2),
('Chetan Pillai',   '21CSB003', '21CSB003', 2),
('Diya Menon',      '21CSB004', '21CSB004', 2),
('Elan Raj',        '21CSB005', '21CSB005', 2);

-- Students ECE-A
INSERT INTO students (name, roll_number, password, class_id) VALUES
('Faiz Ahmed',      '21ECA001', '21ECA001', 3),
('Gayathri Nair',   '21ECA002', '21ECA002', 3),
('Harikrishna M',   '21ECA003', '21ECA003', 3),
('Irfan Khan',      '21ECA004', '21ECA004', 3),
('Jasmine Thomas',  '21ECA005', '21ECA005', 3);

-- Students IT-A
INSERT INTO students (name, roll_number, password, class_id) VALUES
('Lena George',     '21ITA001', '21ITA001', 5),
('Milan Kurian',    '21ITA002', '21ITA002', 5),
('Nadia Salam',     '21ITA003', '21ITA003', 5),
('Omar Farooq',     '21ITA004', '21ITA004', 5),
('Parvathy Das',    '21ITA005', '21ITA005', 5);

-- Students MECH-A
INSERT INTO students (name, roll_number, password, class_id) VALUES
('Qasim Ali',       '21MEA001', '21MEA001', 6),
('Riya Thomas',     '21MEA002', '21MEA002', 6),
('Sachin Nair',     '21MEA003', '21MEA003', 6),
('Tina George',     '21MEA004', '21MEA004', 6),
('Uday Kumar',      '21MEA005', '21MEA005', 6);

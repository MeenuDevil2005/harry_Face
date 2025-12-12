# database.py
import sqlite3
from werkzeug.security import generate_password_hash, check_password_hash
import os
from datetime import datetime

DB_PATH = "face_attendance.db"

def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()

    # users: admin and students (students are regular users)
    c.execute('''CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT UNIQUE,
                    password_hash TEXT,
                    role TEXT,
                    reg_no TEXT,
                    name TEXT
                 )''')

    # students mapping (reg_no unique)
    c.execute('''CREATE TABLE IF NOT EXISTS students (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    reg_no TEXT UNIQUE,
                    name TEXT
                 )''')

    # attendance table
    c.execute('''CREATE TABLE IF NOT EXISTS attendance (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    reg_no TEXT,
                    name TEXT,
                    date TEXT,
                    hour INTEGER,
                    timestamp TEXT,
                    confidence REAL,
                    status TEXT
                 )''')

    conn.commit()

    # Ensure default admin exists
    c.execute("SELECT * FROM users WHERE username=?", ("admin",))
    if not c.fetchone():
        admin_pw = generate_password_hash("admin123")
        c.execute("INSERT INTO users (username, password_hash, role) VALUES (?,?,?)",
                  ("admin", admin_pw, "admin"))
        conn.commit()

    conn.close()

def create_user(username, password, role="student", reg_no=None, name=None):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    pw_hash = generate_password_hash(password)
    try:
        c.execute("INSERT INTO users (username,password_hash,role,reg_no,name) VALUES (?,?,?,?,?)",
                  (username, pw_hash, role, reg_no, name))
        conn.commit()
        return True, "User created"
    except sqlite3.IntegrityError as e:
        return False, str(e)
    finally:
        conn.close()

def verify_user(username, password):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT id, password_hash, role, reg_no, name FROM users WHERE username=?", (username,))
    row = c.fetchone()
    conn.close()
    if not row:
        return False, "User not found"
    uid, pw_hash, role, reg_no, name = row
    if check_password_hash(pw_hash, password):
        return True, {"id": uid, "username": username, "role": role, "reg_no": reg_no, "name": name}
    return False, "Invalid password"

def add_student(reg_no, name):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    try:
        c.execute("INSERT OR IGNORE INTO students (reg_no, name) VALUES (?,?)", (reg_no, name))
        # Also create a user account for student with default pw = reg_no
        # (admin can change later)
        default_pw = reg_no
        c.execute("SELECT username FROM users WHERE reg_no=?", (reg_no,))
        if not c.fetchone():
            # create username same as reg_no for convenience
            from werkzeug.security import generate_password_hash
            pw_hash = generate_password_hash(default_pw)
            c.execute("INSERT INTO users (username,password_hash,role,reg_no,name) VALUES (?,?,?,?,?)",
                      (reg_no, pw_hash, "student", reg_no, name))
        conn.commit()
        return True, "Student added"
    except Exception as e:
        return False, str(e)
    finally:
        conn.close()

def get_all_students():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT reg_no, name FROM students")
    rows = c.fetchall()
    conn.close()
    return rows

def log_attendance(reg_no, name, date, hour, timestamp, confidence, status):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""INSERT INTO attendance (reg_no,name,date,hour,timestamp,confidence,status)
                 VALUES (?,?,?,?,?,?,?)""", (reg_no, name, date, hour, timestamp, confidence, status))
    conn.commit()
    conn.close()

def get_attendance_by_date(date):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT reg_no,name,date,hour,timestamp,confidence,status FROM attendance WHERE date=?", (date,))
    rows = c.fetchall()
    conn.close()
    return rows

def get_attendance_all():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT reg_no,name,date,hour,timestamp,confidence,status FROM attendance")
    rows = c.fetchall()
    conn.close()
    return rows

def already_marked_within_hour(reg_no, date, hour):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT COUNT(*) FROM attendance WHERE reg_no=? AND date=? AND hour=?", (reg_no, date, hour))
    count = c.fetchone()[0]
    conn.close()
    return count > 0

# def update_credentials(new_username)
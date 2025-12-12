# app.py
from flask import Flask, render_template, request, redirect, url_for, session, jsonify, send_file
from database import init_db, verify_user, create_user, add_student, get_all_students, get_attendance_by_date, get_attendance_all
from train import train_model, ensure_dirs
from attendance import recognize_and_mark
import os
from datetime import datetime, timedelta
import threading
import time
import csv
import pyttsx3

ensure_dirs()
init_db()
app = Flask(__name__)
app.secret_key = "replace_with_random_secret"

# hour schedule mapping (hour_number -> (start_hour, start_minute, end_hour, end_minute))
# Using 24-hour format
SCHEDULE = {
    1: ("18:40", "19:40"),
    2: ("11:00", "12:00"),
    3: ("12:00", "13:00"),
    4: ("14:00", "15:00"),
    5: ("15:00", "16:00"),
}

# active hour state
current_active_hour = None
window_end_time = None
window_start_time = None
window_lock = threading.Lock()

# TTS engine (server side)
tts_engine = pyttsx3.init()

def speak_server(text):
    try:
        tts_engine.say(text)
        tts_engine.runAndWait()
    except:
        pass

def check_schedule_loop():
    global current_active_hour, window_end_time, window_start_time
    while True:
        now = datetime.now()
        activated = False
        for hour_num, (start_str, end_str) in SCHEDULE.items():
            start_h, start_m = map(int, start_str.split(":"))
            # start time exactly as given
            start_dt = now.replace(hour=start_h, minute=start_m, second=0, microsecond=0)
            # each hour allows marking only for 10 minutes from start
            # that is start_dt to start_dt + 10 minutes
            window_start = start_dt
            window_end = start_dt + timedelta(minutes=10)
            if window_start <= now < window_end:
                with window_lock:
                    current_active_hour = hour_num
                    window_start_time = window_start
                    window_end_time = window_end
                activated = True
                break
        if not activated:
            with window_lock:
                current_active_hour = None
                window_end_time = None
                window_start_time = None
        time.sleep(10)  # check every 10 seconds

# start background thread
t = threading.Thread(target=check_schedule_loop, daemon=True)
t.start()

# helpers for CSV logs
def append_csv(hour_num, row):
    os.makedirs("attendance_log", exist_ok=True)
    fname = os.path.join("attendance_log", f"{hour_num}th_hour.csv")
    header = ["reg_no","name","date","hour","timestamp","confidence","status"]
    write_header = not os.path.exists(fname)
    with open(fname, "a", newline='', encoding="utf-8") as f:
        w = csv.writer(f)
        if write_header:
            w.writerow(header)
        w.writerow(row)
    # also write master
    master = os.path.join("attendance_log", "attendance_master.csv")
    write_header2 = not os.path.exists(master)
    with open(master, "a", newline='', encoding="utf-8") as f:
        w = csv.writer(f)
        if write_header2:
            w.writerow(header)
        w.writerow(row)

# route: login
@app.route("/", methods=["GET","POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username")
        password = request.form.get("password")
        ok, data = verify_user(username, password)
        if ok:
            session["user"] = data
            return redirect(url_for("dashboard"))
        else:
            return render_template("login.html", error=data)
    return render_template("login.html")

@app.route("/logout")
def logout():
    session.pop("user", None)
    return redirect(url_for("login"))

def login_required(f):
    from functools import wraps
    @wraps(f)
    def decorated(*args, **kwargs):
        if "user" not in session:
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return decorated

@app.route("/dashboard")
@login_required
def dashboard():
    user = session.get("user")
    students = get_all_students()
    # basic attendance summary for today
    today = datetime.now().strftime("%Y-%m-%d")
    rows = get_attendance_by_date(today)
    # calculate percentage: count presents / total students
    total_students = len(students)
    present_counts = {}
    for r in rows:
        reg_no = r[0]
        status = r[6]
        if status == "Present":
            present_counts[reg_no] = present_counts.get(reg_no, 0) + 1
    percent = {}
    for reg_no, name in students:
        present = present_counts.get(reg_no, 0)
        perc = (present / 5.0) * 100 if total_students>0 else 0
        percent[reg_no] = perc
    # active hour info
    with window_lock:
        active = current_active_hour
        end_time = window_end_time
        start_time = window_start_time
    remaining = None
    if end_time:
        remaining = max(0, int((end_time - datetime.now()).total_seconds()))
    return render_template("dashboard.html", user=user, students=students, todays=rows, active_hour=active, remaining=remaining)

# admin: create student (username = reg_no)
@app.route("/create_student", methods=["POST"])
@login_required
def create_student():
    user = session.get("user")
    if user["role"] != "admin":
        return jsonify({"status":"error","message":"Permission denied"}), 403
    reg_no = request.form.get("reg_no")
    name = request.form.get("name")
    ok, msg = add_student(reg_no, name)
    return jsonify({"status":"ok" if ok else "error","message":msg})

# admin: register face (capture)
@app.route("/register_face", methods=["POST"])
@login_required
def register_face():
    user = session.get("user")
    if user["role"] != "admin":
        return jsonify({"status":"error","message":"Permission denied"}), 403
    reg_no = request.form.get("reg_no")
    name = request.form.get("name")
    # capture multiple images to improve training
    import cv2
    os.makedirs("faces", exist_ok=True)
    cap = cv2.VideoCapture(0, cv2.CAP_DSHOW) if os.name=='nt' else cv2.VideoCapture(0)
    face_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    captured = 0
    max_images = 5
    start = time.time()
    while captured < max_images and time.time() - start < 20:
        ret, frame = cap.read()
        if not ret:
            continue
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        faces = face_cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=5)
        for (x,y,w,h) in faces:
            face_img = gray[y:y+h, x:x+w]
            face_resized = cv2.resize(face_img, (200,200))
            filename = f"{reg_no}_{name}_{captured+1}.jpg"
            filepath = os.path.join("faces", filename)
            cv2.imwrite(filepath, face_resized)
            captured += 1
            time.sleep(0.5)
            break
    cap.release()
    if captured == 0:
        return jsonify({"status":"error","message":"No face detected"})
    # create student record if not exists
    add_student(reg_no, name)
    # re-train model automatically
    trained = train_model()
    return jsonify({"status":"ok","captured":captured, "trained": trained})

# route to start attendance marking (student click)
@app.route("/mark_attendance", methods=["POST"])
@login_required
def mark_attendance_route():
    # Only allow marking if within 10-minute window
    with window_lock:
        active = current_active_hour
        end_time = window_end_time
    if not active:
        return jsonify({"status":"closed","message":"Attendance marking not open now."})
    # call recognition routine (server-side webcam)
    res = recognize_and_mark(active, duration_seconds=20)
    # log to CSV if marked or already
    if res.get("status") in ("marked","already"):
        reg_no = res["reg_no"]
        name = res["name"]
        date = datetime.now().strftime("%Y-%m-%d")
        hour = active
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        confidence = res.get("confidence", 0)
        status = "Present" if res["status"]=="marked" else "Already Marked"
        append_csv(hour, [reg_no, name, date, hour, timestamp, confidence, status])
    return jsonify(res)

# route: view logs & download
@app.route("/download_log/<which>")
@login_required
def download_log(which):
    # which: 'master' or '1'..'5'
    if which == "master":
        path = os.path.join("attendance_log", "attendance_master.csv")
    else:
        path = os.path.join("attendance_log", f"{which}th_hour.csv")
    if not os.path.exists(path):
        return "File not found", 404
    return send_file(path, as_attachment=True)

# route: export attendance as CSV for a date
@app.route("/export_csv", methods=["GET"])
@login_required
def export_csv():
    date = request.args.get("date")
    if not date:
        date = datetime.now().strftime("%Y-%m-%d")
    rows = get_attendance_by_date(date)
    path = os.path.join("attendance_log", f"export_{date}.csv")
    with open(path, "w", newline='', encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["reg_no","name","date","hour","timestamp","confidence","status"])
        w.writerows(rows)
    return send_file(path, as_attachment=True)

# API check status (active window)
@app.route("/status")
@login_required
def status():
    with window_lock:
        active = current_active_hour
        end_time = window_end_time
    remaining = 0
    if end_time:
        remaining = int((end_time - datetime.now()).total_seconds())
        if remaining < 0:
            remaining = 0
    return jsonify({"active_hour": active, "remaining_seconds": remaining})

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)

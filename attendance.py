# attendance.py
import cv2
import os
import time
from datetime import datetime
from database import log_attendance, already_marked_within_hour, DB_PATH
import sqlite3

MODEL_PATH = "model.yml"
FACES_DIR = "faces"
MAPPING_PATH = os.path.join(FACES_DIR, "mapping.txt")

# default threshold for LBPH - lower is better; experiment with 50-80
CONFIDENCE_THRESHOLD = 70.0

def load_mapping():
    mapping = {}
    if os.path.exists(MAPPING_PATH):
        with open(MAPPING_PATH, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                parts = line.split(",")
                if len(parts) >= 3:
                    id_label = int(parts[0])
                    reg_no = parts[1]
                    name = ",".join(parts[2:])
                    mapping[id_label] = (reg_no, name)
    return mapping

def recognize_and_mark(hour_allowed, duration_seconds=30):
    """
    Open webcam for up to duration_seconds and attempt recognition.
    Returns dict with result info.
    """
    if not os.path.exists(MODEL_PATH):
        return {"status": "error", "message": "Model not trained. Please ask admin to train."}
    recognizer = cv2.face.LBPHFaceRecognizer_create()
    recognizer.read(MODEL_PATH)
    face_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    mapping = load_mapping()

    cap = cv2.VideoCapture(0, cv2.CAP_DSHOW) if os.name == 'nt' else cv2.VideoCapture(0)
    start = time.time()
    found = False
    result = None

    while time.time() - start < duration_seconds:
        ret, frame = cap.read()
        if not ret:
            continue
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        faces = face_cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=5)
        for (x,y,w,h) in faces:
            face = gray[y:y+h, x:x+w]
            face = cv2.resize(face, (200,200))
            label, confidence = recognizer.predict(face)
            # lower confidence implies better match; LBPH returns distance-ish
            # We'll treat < CONFIDENCE_THRESHOLD as recognized
            if confidence < CONFIDENCE_THRESHOLD and label in mapping:
                reg_no, name = mapping[label]
                date = datetime.now().strftime("%Y-%m-%d")
                hour = hour_allowed
                timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                # check duplicate within same hour
                if already_marked_within_hour(reg_no, date, hour):
                    status = "Already Marked"
                    log_attendance(reg_no, name, date, hour, timestamp, confidence, status)
                    result = {"status":"already","reg_no":reg_no,"name":name,"confidence":confidence}
                else:
                    status = "Present"
                    log_attendance(reg_no, name, date, hour, timestamp, confidence, status)
                    result = {"status":"marked","reg_no":reg_no,"name":name,"confidence":confidence}
                found = True
                break
            else:
                # face detected but not recognized; continue trying within duration
                result = {"status":"not_recognized","confidence":confidence if isinstance(confidence, (int,float)) else None}
        if found:
            break
    cap.release()
    if not result:
        return {"status":"no_face"}
    return result

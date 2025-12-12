# train.py
import cv2
import os
import numpy as np
from database import DB_PATH, init_db, add_student
import sqlite3

FACES_DIR = "faces"
MODEL_PATH = "model.yml"

def ensure_dirs():
    if not os.path.exists(FACES_DIR):
        os.makedirs(FACES_DIR)
    if not os.path.exists("attendance_log"):
        os.makedirs("attendance_log")

def get_images_and_labels(path):
    image_paths = [os.path.join(path, f) for f in os.listdir(path) if f.lower().endswith(('.png','.jpg','.jpeg'))]
    face_samples = []
    ids = []
    labels = {}
    for imagePath in image_paths:
        # filename format: reg_no_name[_i].jpg
        filename = os.path.splitext(os.path.basename(imagePath))[0]
        parts = filename.split("_")
        # expect first part = regno, second = name (which may contain hyphens)
        if len(parts) < 2:
            continue
        reg_no = parts[0]
        name = parts[1]
        # id mapping: use reg_no as int if numeric else create incremental id mapping
        try:
            id_label = int(reg_no)
        except:
            # convert reg_no to hash int
            id_label = abs(hash(reg_no)) % 100000
        labels[id_label] = (reg_no, name)
        img = cv2.imread(imagePath, cv2.IMREAD_GRAYSCALE)
        if img is None:
            continue
        # detect face to align (use haar cascade)
        face_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
        faces = face_cascade.detectMultiScale(img, scaleFactor=1.1, minNeighbors=5)
        for (x, y, w, h) in faces:
            face_img = img[y:y+h, x:x+w]
            face_resized = cv2.resize(face_img, (200, 200))
            face_samples.append(face_resized)
            ids.append(id_label)
            break  # just first face
    return face_samples, ids, labels

def train_model():
    ensure_dirs()
    print("Gathering faces...")
    faces, ids, labels = get_images_and_labels(FACES_DIR)
    if len(ids) == 0:
        print("No face images found. Register faces first.")
        return False
    print(f"Training on {len(ids)} images...")
    recognizer = cv2.face.LBPHFaceRecognizer_create()
    recognizer.train(faces, np.array(ids))
    recognizer.write(MODEL_PATH)
    # persist labels to mapping SQLite table 'students' and a mapping CSV
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    # store mapping table if needed
    for id_label, (reg_no, name) in labels.items():
        # add student entry (safe)
        try:
            c.execute("INSERT OR IGNORE INTO students (reg_no, name) VALUES (?,?)", (reg_no, name))
        except:
            pass
    conn.commit()
    conn.close()

    # save mapping file for quick lookup
    with open("faces/mapping.txt", "w", encoding="utf-8") as f:
        for id_label, (reg_no, name) in labels.items():
            f.write(f"{id_label},{reg_no},{name}\n")
    print("Model trained and saved to", MODEL_PATH)
    return True

if __name__ == "__main__":
    init_db()
    train_model()

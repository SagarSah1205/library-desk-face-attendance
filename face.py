"""Face detection, sample storage, LBPH training and recognition."""
import base64, os, threading
import cv2, numpy as np

DATA, MODEL, THRESHOLD = "dataset", "trainer.yml", 55
cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
_lock, _rec = threading.Lock(), None


def decode(data_url):
    raw = np.frombuffer(base64.b64decode(data_url.split(",")[-1]), np.uint8)
    return cv2.imdecode(raw, cv2.IMREAD_GRAYSCALE)


def largest_face(gray):
    if gray is None:
        return None
    found = cascade.detectMultiScale(gray, 1.2, 6, minSize=(80, 80))
    if len(found) == 0:
        return None
    x, y, w, h = max(found, key=lambda r: r[2] * r[3])
    return cv2.resize(gray[y:y + h, x:x + w], (200, 200))


def save_sample(visitor_id, gray):
    face = largest_face(gray)
    if face is None:
        return False
    folder = os.path.join(DATA, str(visitor_id))
    os.makedirs(folder, exist_ok=True)
    cv2.imwrite(os.path.join(folder, f"{len(os.listdir(folder)) + 1}.jpg"), face)
    return True


def train():
    global _rec
    faces, ids = [], []
    for vid in os.listdir(DATA) if os.path.isdir(DATA) else []:
        folder = os.path.join(DATA, vid)
        if not (vid.isdigit() and os.path.isdir(folder)):
            continue
        for name in os.listdir(folder):
            img = cv2.imread(os.path.join(folder, name), cv2.IMREAD_GRAYSCALE)
            if img is not None:
                faces.append(img); ids.append(int(vid))
    if not faces:
        return 0
    rec = cv2.face.LBPHFaceRecognizer_create()
    rec.train(faces, np.array(ids))
    rec.write(MODEL)
    with _lock:
        _rec = rec
    return len(faces)


def recognize(gray):
    """Return visitor id, or None if no face / unknown face / no model."""
    global _rec
    with _lock:
        if _rec is None and os.path.exists(MODEL):
            _rec = cv2.face.LBPHFaceRecognizer_create()
            _rec.read(MODEL)
        rec = _rec
    face = largest_face(gray)
    if rec is None or face is None:
        return None
    vid, dist = rec.predict(face)
    return vid if dist < THRESHOLD else None

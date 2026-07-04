"""
Face Recognition Attendance System — web app with role-based screens.

Roles
-----
  Admin   : live kiosk camera, manage/view all students, reports, CSV export, reset.
  Student : personalised dashboard, own attendance status ("you're present today!"),
            own history and downloadable report.

Run:  python main.py   then open http://127.0.0.1:5000
The recognition model (trainer.yml / labels.pickle) loads if present; if OpenCV's
face module or a camera is missing the web app still runs (live feed shows a notice).
"""

from flask import (
    Flask, render_template, Response, jsonify, send_file,
    request, redirect, url_for, session, flash, abort,
)
import io
import os
import re
import sys
import hmac
import base64
import pickle

# Console may be cp1252 on Windows; emoji in log/print lines would otherwise crash
# request handlers. Force UTF-8 output (replace anything unencodable).
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:  # noqa: BLE001
        pass
from functools import wraps
import pandas as pd
from datetime import datetime

import auth
import config
import db

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
app = Flask(__name__)
app.secret_key = os.environ.get("ATTENDANCE_SECRET_KEY", "change-me-in-production-please")


def kiosk_token_required(view):
    """Allow access only when the correct kiosk token is supplied.

    The token may come from the `token` query parameter (browser kiosk URL) or the
    `X-Kiosk-Token` header (edge devices / API clients). Compared in constant time.
    """
    @wraps(view)
    def wrapper(*args, **kwargs):
        expected = config.get_config()["kiosk_token"]
        provided = request.args.get("token") or request.headers.get("X-Kiosk-Token", "")
        if not expected or not hmac.compare_digest(str(provided), str(expected)):
            return jsonify({"error": "Invalid or missing kiosk token"}), 403
        return view(*args, **kwargs)
    return wrapper

# --------------------------------------------------------------------------- #
# Model / recognition loading (degrades gracefully)
# --------------------------------------------------------------------------- #
RECOGNITION_AVAILABLE = False   # a trained model is loaded and ready to recognise
CV2_AVAILABLE = False           # OpenCV imported (needed for enrollment/retrain)
RECOGNITION_ERROR = None
recognizer = None
detector = None
labels = {}

# Stage 1: import OpenCV + the face detector. This is all we need for in-browser
# enrollment and (re)training, even before any model exists.
try:
    import cv2
    import numpy as np

    detector = cv2.CascadeClassifier(
        cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
    )
    CV2_AVAILABLE = True
except Exception as e:  # noqa: BLE001 - we want the app to run regardless
    RECOGNITION_ERROR = str(e)
    print(f"[WARN] OpenCV unavailable — face features disabled: {e}")

# Stage 2: load the trained model if it exists. Missing model is fine — the admin
# can enroll faces and retrain from the browser to create it.
if CV2_AVAILABLE:
    try:
        recognizer = cv2.face.LBPHFaceRecognizer_create()
        # Root path — train.py / in-app retrain write trainer.yml and labels.pickle
        # here together, so the model and the id->name map always stay in sync.
        recognizer.read(os.path.join(BASE_DIR, "trainer.yml"))
        with open(os.path.join(BASE_DIR, "labels.pickle"), "rb") as f:
            raw_labels = pickle.load(f)
            labels = {v: k for k, v in raw_labels.items()}
        RECOGNITION_AVAILABLE = True
    except Exception as e:  # noqa: BLE001
        RECOGNITION_ERROR = str(e)
        print(f"[WARN] No trained model yet — enroll faces and retrain to create one: {e}")

# LBPH match cutoff (distance; lower = stricter). Faces with a worse score than
# this are labelled "Unknown". Tune with the FACE_CONF_THRESHOLD env var.
CONF_THRESHOLD = float(os.environ.get("FACE_CONF_THRESHOLD", 50))


def get_all_students():
    """Source of truth for enrolled students.

    Prefer the trained model labels; fall back to the dataset folder names so the
    web app and accounts still work even when the model can't be loaded.
    """
    if labels:
        return sorted(labels.values())
    dataset_dir = os.path.join(BASE_DIR, "dataset")
    if os.path.isdir(dataset_dir):
        return sorted(
            d for d in os.listdir(dataset_dir)
            if os.path.isdir(os.path.join(dataset_dir, d))
        )
    return []


# Names that have an enrolled face in the trained model (used to show whether a
# student will be auto-recognised at the camera). Recognition is separate from
# the account list.
ENROLLED_NAMES = set(get_all_students())


def roster():
    """The official student list = every student *account*.

    Admin-added students count here immediately. On first run, accounts are
    seeded from the enrolled faces so the roster is never empty.
    """
    return sorted({s["name"] for s in auth.list_students()})


def create_dataset_folder(username):
    """Create dataset/<username>/ to hold the student's face photos.

    The username is sanitised to a safe folder name (prevents path traversal).
    Returns the relative folder path, or None if the name sanitised to empty.
    """
    safe = re.sub(r"[^A-Za-z0-9_.-]", "", username)
    if not safe:
        return None
    os.makedirs(os.path.join(BASE_DIR, "dataset", safe), exist_ok=True)
    return os.path.join("dataset", safe)


# --------------------------------------------------------------------------- #
# Attendance persistence (database-backed)
# --------------------------------------------------------------------------- #
def initialize_database():
    """Create tables and seed default accounts. All attendance lives in the DB.

    Attendance is never imported from CSV — the only way rows are created is live
    face recognition, the gate kiosk, or an admin manual correction.
    """
    db.init_db()
    auth.ensure_seed_accounts(sorted(ENROLLED_NAMES))


def read_attendance():
    """All attendance as a DataFrame (keeps the existing pandas-based logic)."""
    with db.session() as s:
        rows = s.query(db.Attendance).all()
    return pd.DataFrame(
        [{"Name": r.name, "Date": r.date, "Time": r.time,
          "Status": r.status, "Note": r.note or ""} for r in rows],
        columns=["Name", "Date", "Time", "Status", "Note"],
    )


def status_for_time(time_string):
    """On-time if at/before the configured 'late_after' cutoff, else Late."""
    late_after = config.get_config().get("late_after", "08:15")
    # compare HH:MM:SS against the end of the cutoff minute (e.g. 08:15:59)
    return "Late" if time_string > f"{late_after}:59" else "On-time"


def mark_attendance(name):
    """Log attendance once per student per day. Returns True if newly marked."""
    now = datetime.now()
    date_string = now.strftime("%Y-%m-%d")
    time_string = now.strftime("%H:%M:%S")
    status = status_for_time(time_string)
    with db.session() as s:
        existing = s.query(db.Attendance).filter_by(name=name, date=date_string).first()
        if existing:
            return False
        s.add(db.Attendance(name=name, date=date_string, time=time_string,
                            status=status, source="camera"))
        s.commit()
    print(f"✅ {name} marked {status.upper()} on {date_string} at {time_string}")
    return True


def compute_summary():
    """Build the daily summary (present/absent per day) from attendance rows."""
    df = read_attendance()
    students = roster()
    rows = []
    for date in sorted(df["Date"].unique()):
        present = df[df["Date"] == date]["Name"].tolist()
        absent = [s for s in students if s not in present]
        rows.append({
            "Date": date,
            "Total_Students": len(students),
            "Present_Count": len(present),
            "Absent_Count": len(absent),
            "Present_List": ", ".join(present) if present else "None",
            "Absent_List": ", ".join(absent) if absent else "None",
        })
    return pd.DataFrame(rows, columns=[
        "Date", "Total_Students", "Present_Count", "Absent_Count",
        "Present_List", "Absent_List",
    ])


def student_stats(name):
    """Per-student attendance figures used by both student and admin views."""
    df = read_attendance()
    total_days = df["Date"].nunique() if not df.empty else 0
    present_df = df[df["Name"] == name]                      # any row = attended
    present_days = present_df["Date"].nunique()
    late_days = present_df[present_df["Status"] == "Late"]["Date"].nunique()
    on_time_days = present_days - late_days
    percentage = round((present_days / total_days) * 100, 1) if total_days else 0.0
    last_seen = "-"
    if not present_df.empty:
        last = present_df.sort_values(["Date", "Time"]).iloc[-1]
        last_seen = f"{last['Date']} {last['Time']}"
    return {
        "name": name,
        "present_days": int(present_days),
        "on_time_days": int(on_time_days),
        "late_days": int(late_days),
        "total_days": int(total_days),
        "absent_days": int(total_days - present_days),
        "percentage": percentage,
        "last_seen": last_seen,
    }


# --------------------------------------------------------------------------- #
# Video streaming
# --------------------------------------------------------------------------- #
def create_error_frame(message):
    import numpy as np
    img = np.zeros((480, 640, 3), dtype="uint8")
    cv2.putText(img, message, (40, 230), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)
    cv2.putText(img, "Live recognition is unavailable", (40, 270),
                cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
    ok, buf = cv2.imencode(".jpg", img)
    return buf.tobytes()


def generate_frames(source=0):
    cap = cv2.VideoCapture(source)
    if not cap.isOpened():
        frame = create_error_frame("Camera not accessible")
        while True:
            yield (b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + frame + b"\r\n")

    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)

    while True:
        success, frame = cap.read()
        if not success:
            err = create_error_frame("Failed to capture frame")
            yield (b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + err + b"\r\n")
            continue

        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        faces = detector.detectMultiScale(
            gray, scaleFactor=1.1, minNeighbors=5, minSize=(100, 100)
        )
        for (x, y, w, h) in faces:
            # Same normalisation as training, otherwise the live face won't match.
            id_, conf = recognizer.predict(preprocess_face(gray[y:y + h, x:x + w]))

            # LBPH conf is a DISTANCE: lower = better match. Accept only confident
            # matches; anything above the threshold is treated as Unknown.
            if conf < CONF_THRESHOLD:
                base_name = labels.get(id_, "Unknown")
                display_name = f"{base_name} ({round(conf)})"
                mark_attendance(base_name)
                color = (0, 255, 0) # Green for match
            else:
                display_name = f"Unknown ({round(conf)})"
                color = (0, 0, 255) # Red for unknown

            cv2.rectangle(frame, (x, y), (x + w, y + h), color, 2)
            cv2.putText(frame, display_name, (x, y - 10),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.8, color, 2)

        cv2.putText(frame, datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
        ok, buffer = cv2.imencode(".jpg", frame)
        yield (b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + buffer.tobytes() + b"\r\n")

    cap.release()


# --------------------------------------------------------------------------- #
# Face enrollment + in-process (re)training
# --------------------------------------------------------------------------- #
FACE_SIZE = (200, 200)


def preprocess_face(gray_roi):
    """Normalise a grayscale face crop: equalise lighting + fixed size.

    The SAME steps are used for training and for live prediction so the data
    matches. Used by generate_frames(), the trainer and the enrollment check.
    """
    return cv2.resize(cv2.equalizeHist(gray_roi), FACE_SIZE)


def detect_largest_face(gray):
    """Return the biggest detected face box (x, y, w, h) or None."""
    faces = detector.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=5,
                                      minSize=(100, 100))
    if len(faces) == 0:
        return None
    return max(faces, key=lambda b: b[2] * b[3])


def train_from_dataset():
    """Rebuild the LBPH model from dataset/ and hot-reload it into the app.

    Returns a summary dict. No server restart needed — the global recognizer,
    label map and enrolled-name set are swapped in place.
    """
    global recognizer, labels, ENROLLED_NAMES, RECOGNITION_AVAILABLE, RECOGNITION_ERROR

    dataset_dir = os.path.join(BASE_DIR, "dataset")
    samples, ids, label_ids, current_id = [], [], {}, 0
    per_person = {}

    for root, _dirs, files in os.walk(dataset_dir):
        for fn in files:
            if not fn.lower().endswith((".png", ".jpg", ".jpeg")):
                continue
            label = os.path.basename(root)
            gray = cv2.imread(os.path.join(root, fn), cv2.IMREAD_GRAYSCALE)
            if gray is None:
                continue
            box = detect_largest_face(gray)
            if box is None:
                continue
            if label not in label_ids:
                label_ids[label] = current_id
                current_id += 1
            x, y, w, h = box
            samples.append(preprocess_face(gray[y:y + h, x:x + w]))
            ids.append(label_ids[label])
            per_person[label] = per_person.get(label, 0) + 1

    if not samples:
        return {"status": "error",
                "message": "No faces found in the dataset. Capture photos first."}

    model = cv2.face.LBPHFaceRecognizer_create()
    model.train(samples, np.array(ids))
    model.write(os.path.join(BASE_DIR, "trainer.yml"))
    with open(os.path.join(BASE_DIR, "labels.pickle"), "wb") as f:
        pickle.dump(label_ids, f)

    # Hot-swap the live model.
    recognizer = model
    labels = {v: k for k, v in label_ids.items()}
    ENROLLED_NAMES = set(labels.values())
    RECOGNITION_AVAILABLE = True
    RECOGNITION_ERROR = None

    return {"status": "ok",
            "students": sorted(label_ids.keys()),
            "samples": len(samples),
            "per_person": per_person,
            "message": f"Trained on {len(label_ids)} people "
                       f"({len(samples)} face samples). Recognition updated."}


# --------------------------------------------------------------------------- #
# Auth routes
# --------------------------------------------------------------------------- #
@app.route("/")
def index():
    if "username" in session:
        return redirect(url_for("dashboard"))
    return redirect(url_for("login"))


@app.before_request
def enforce_password_change():
    """Block everything except the change-password flow while a change is pending."""
    if session.get("must_change"):
        allowed = {"change_password", "logout", "login", "static"}
        if request.endpoint not in allowed:
            if request.path.startswith("/api/"):
                return jsonify({"error": "Password change required"}), 403
            return redirect(url_for("change_password"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        record = auth.verify_user(username, password)
        if record:
            session["username"] = username.lower()
            session["role"] = record["role"]
            session["name"] = record["name"]
            session["must_change"] = bool(record.get("must_change"))
            if session["must_change"]:
                return redirect(url_for("change_password"))
            next_url = request.form.get("next") or request.args.get("next")
            return redirect(next_url or url_for("dashboard"))
        flash("Invalid username or password.", "error")
    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/dashboard")
@auth.login_required
def dashboard():
    if session.get("must_change"):
        return redirect(url_for("change_password"))
    if session.get("role") == "admin":
        return redirect(url_for("admin"))
    return redirect(url_for("student_dashboard"))


@app.route("/change_password", methods=["GET", "POST"])
@auth.login_required
def change_password():
    forced = bool(session.get("must_change"))
    if request.method == "POST":
        current = request.form.get("current", "")
        new = request.form.get("new", "")
        confirm = request.form.get("confirm", "")
        # On a forced first-login change we don't re-ask the (default) password.
        if not forced and not auth.verify_user(session["username"], current):
            flash("Your current password is incorrect.", "error")
        elif len(new) < 4:
            flash("New password must be at least 4 characters.", "error")
        elif new != confirm:
            flash("New password and confirmation do not match.", "error")
        else:
            auth.set_password(session["username"], new)   # also clears must_change
            session["must_change"] = False
            flash("Password updated successfully.", "success")
            return redirect(url_for("dashboard"))
    return render_template("change_password.html", forced=forced,
                           name=session.get("name"), role=session.get("role"))


# --------------------------------------------------------------------------- #
# Admin screens
# --------------------------------------------------------------------------- #
@app.route("/admin")
@auth.role_required("admin")
def admin():
    return render_template(
        "admin.html",
        name=session.get("name"),
        students=roster(),
        recognition_available=RECOGNITION_AVAILABLE,
        recognition_error=RECOGNITION_ERROR,
    )


@app.route("/kiosk")
@auth.role_required("admin")
def kiosk():
    return render_template(
        "kiosk.html",
        recognition_available=RECOGNITION_AVAILABLE,
        recognition_error=RECOGNITION_ERROR,
    )


@app.route("/video_feed")
@auth.role_required("admin")
def video_feed():
    if not RECOGNITION_AVAILABLE:
        abort(503)
    return Response(generate_frames(0),
                    mimetype="multipart/x-mixed-replace; boundary=frame")


# --------------------------------------------------------------------------- #
# Public gate kiosk (token-protected, no login)
# --------------------------------------------------------------------------- #
@app.route("/kiosk/gate")
@kiosk_token_required
def gate_kiosk():
    cfg = config.get_config()
    return render_template(
        "gate.html",
        token=cfg["kiosk_token"],
        location=cfg["gate_location"],
        recognition_available=RECOGNITION_AVAILABLE,
        recognition_error=RECOGNITION_ERROR,
    )


@app.route("/gate_feed")
@kiosk_token_required
def gate_feed():
    """Live recognition stream from the configured gate camera (USB index or URL)."""
    if not RECOGNITION_AVAILABLE:
        abort(503)
    source = config.parse_source(config.get_config()["gate_camera_source"])
    return Response(generate_frames(source),
                    mimetype="multipart/x-mixed-replace; boundary=frame")


@app.route("/api/kiosk/recent")
@kiosk_token_required
def api_kiosk_recent():
    """Today's present list (most recent first) for the public kiosk display."""
    today = datetime.now().strftime("%Y-%m-%d")
    df = read_attendance()
    # Any row for today means the student attended (status is On-time/Late, or
    # legacy "Present"); absent students simply have no row.
    present = df[(df["Date"] == today) & (df["Status"] != "Absent")]
    present = present.sort_values("Time", ascending=False)
    records = present[["Name", "Time", "Status"]].copy()
    records["Status"] = records["Status"].replace("Present", "On-time")
    return jsonify({
        "date": today,
        "present_count": len(present),
        "total_students": len(roster()),
        "records": records.to_dict("records"),
    })


@app.route("/api/kiosk/mark", methods=["POST"])
@kiosk_token_required
def api_kiosk_mark():
    """Ingest endpoint for an edge device that recognises faces locally.

    POST JSON or form: {"name": "Areeb"}. Returns whether it was newly marked.
    """
    name = (request.json or request.form).get("name", "").strip() \
        if (request.is_json or request.form) else ""
    if not name:
        return jsonify({"status": "error", "message": "name is required"}), 400
    if name not in roster():
        return jsonify({"status": "error",
                        "message": f"Unknown student '{name}'"}), 400
    newly = mark_attendance(name)
    now = datetime.now().strftime("%H:%M:%S")
    return jsonify({
        "status": "ok",
        "name": name,
        "newly_marked": newly,
        "time": now,
        "message": (f"{name} marked present at {now}" if newly
                    else f"{name} was already present today"),
    })


# --------------------------------------------------------------------------- #
# Student screen
# --------------------------------------------------------------------------- #
@app.route("/student")
@auth.role_required("student")
def student_dashboard():
    return render_template("student.html", name=session.get("name"))


# --------------------------------------------------------------------------- #
# Shared / today's attendance API
# --------------------------------------------------------------------------- #
@app.route("/get_attendance")
@auth.role_required("admin")
def get_attendance():
    today = datetime.now().strftime("%Y-%m-%d")
    df = read_attendance()
    today_records = df[df["Date"] == today]
    attendance_list = []
    for student in roster():
        record = today_records[today_records["Name"] == student]
        if len(record) > 0:
            row = record.iloc[0]
            status = row["Status"]
            status = "On-time" if status == "Present" else status  # legacy
            attendance_list.append({
                "Name": student, "Time": row["Time"],
                "Status": status, "Note": row.get("Note") or "",
            })
        else:
            attendance_list.append({"Name": student, "Time": "-",
                                    "Status": "Absent", "Note": ""})
    present = [x for x in attendance_list if x["Status"] != "Absent"]
    return jsonify({
        "date": today,
        "total_students": len(attendance_list),
        "present_count": len(present),
        "late_count": sum(1 for x in present if x["Status"] == "Late"),
        "on_time_count": sum(1 for x in present if x["Status"] != "Late"),
        "absent_count": sum(1 for x in attendance_list if x["Status"] == "Absent"),
        "records": attendance_list,
    })


@app.route("/api/admin/students")
@auth.role_required("admin")
def api_admin_students():
    """User/student directory with attendance figures for the admin table.

    Driven by student accounts, so admin-added students appear immediately.
    """
    rows = []
    for s in auth.list_students():
        stats = student_stats(s["name"])
        stats["username"] = s["username"]
        stats["face_enrolled"] = s["name"] in ENROLLED_NAMES
        rows.append(stats)
    rows.sort(key=lambda r: r["name"].lower())
    return jsonify(rows)


@app.route("/api/admin/add_student", methods=["POST"])
@auth.role_required("admin")
def api_add_student():
    """Create a student account with admin-assigned username and password."""
    data = request.json or request.form
    name = (data.get("name") or "").strip()
    username = (data.get("username") or "").strip()
    password = (data.get("password") or "").strip()
    email = (data.get("email") or "").strip()
    phone = (data.get("phone") or "").strip()

    if not name or not username or not password:
        return jsonify({"status": "error",
                        "message": "Name, username and password are all required."}), 400
    if len(password) < 4:
        return jsonify({"status": "error",
                        "message": "Password must be at least 4 characters."}), 400
    if auth.user_exists(username):
        return jsonify({"status": "error",
                        "message": f"Username '{username}' is already taken."}), 400

    # must_change=1: the student is forced to set their own password on first login.
    auth.create_user(username, password, "student", name,
                     email=email, phone=phone, must_change=1)
    folder = create_dataset_folder(username)
    msg = f"Student '{name}' added."
    if folder:
        msg += f" Dataset folder '{folder}/' created — add face photos there, then retrain."
    return jsonify({
        "status": "ok",
        "message": msg,
        "face_enrolled": name in ENROLLED_NAMES,
        "dataset_folder": folder,
    })


@app.route("/api/admin/enroll_capture", methods=["POST"])
@auth.role_required("admin")
def api_enroll_capture():
    """Save one webcam frame (sent as a data URL) into the student's face folder.

    Only frames with a detectable face are kept. The folder is named after the
    student's account NAME so the trained label matches what attendance records.
    """
    if not CV2_AVAILABLE:
        return jsonify({"status": "error",
                        "message": "OpenCV is not available on the server."}), 503

    data = request.json or {}
    username = (data.get("username") or "").strip()
    image = data.get("image") or ""

    profile = auth.get_profile(username)
    if not profile or profile["role"] != "student":
        return jsonify({"status": "error", "message": "No such student."}), 404

    # Decode the data URL ("data:image/jpeg;base64,....").
    try:
        b64 = image.split(",", 1)[1] if "," in image else image
        raw = base64.b64decode(b64)
        arr = np.frombuffer(raw, np.uint8)
        bgr = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        if bgr is None:
            raise ValueError("could not decode image")
    except Exception:  # noqa: BLE001
        return jsonify({"status": "error", "message": "Invalid image data."}), 400

    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    box = detect_largest_face(gray)

    folder_rel = create_dataset_folder(profile["name"])
    folder_abs = os.path.join(BASE_DIR, folder_rel)
    existing = [f for f in os.listdir(folder_abs)
                if f.lower().endswith((".jpg", ".jpeg", ".png"))]

    if box is None:
        return jsonify({"status": "ok", "face": False, "saved_total": len(existing),
                        "message": "No face detected in this frame."})

    idx = len(existing) + 1
    cv2.imwrite(os.path.join(folder_abs, f"{idx:03d}.jpg"), bgr)
    return jsonify({"status": "ok", "face": True, "saved_total": idx,
                    "folder": folder_rel})


@app.route("/api/admin/enroll_count")
@auth.role_required("admin")
def api_enroll_count():
    """How many face photos a student already has on disk."""
    username = (request.args.get("username") or "").strip()
    profile = auth.get_profile(username)
    if not profile:
        return jsonify({"count": 0})
    folder_abs = os.path.join(BASE_DIR, create_dataset_folder(profile["name"]))
    count = len([f for f in os.listdir(folder_abs)
                 if f.lower().endswith((".jpg", ".jpeg", ".png"))])
    return jsonify({"count": count, "enrolled": profile["name"] in ENROLLED_NAMES})


@app.route("/api/admin/retrain", methods=["POST"])
@auth.role_required("admin")
def api_retrain():
    """Rebuild and hot-reload the recognition model from the dataset folders."""
    if not CV2_AVAILABLE:
        return jsonify({"status": "error",
                        "message": "OpenCV is not available on the server."}), 503
    result = train_from_dataset()
    return jsonify(result), (200 if result["status"] == "ok" else 400)


@app.route("/api/admin/reset_password", methods=["POST"])
@auth.role_required("admin")
def api_reset_password():
    data = request.json or request.form
    username = (data.get("username") or "").strip()
    password = (data.get("password") or "").strip()
    if not username or len(password) < 4:
        return jsonify({"status": "error",
                        "message": "Username and a password (4+ chars) are required."}), 400
    if not auth.set_password(username, password):
        return jsonify({"status": "error", "message": "No such user."}), 404
    # Admin-assigned password: force the student to change it at next login.
    auth.set_must_change(username, True)
    return jsonify({"status": "ok",
                    "message": f"Password updated for '{username}'. "
                               "They'll be asked to change it at next login."})


@app.route("/api/admin/delete_student", methods=["POST"])
@auth.role_required("admin")
def api_delete_student():
    data = request.json or request.form
    username = (data.get("username") or "").strip()
    users = auth.load_users()
    record = users.get(username.lower())
    if not record:
        return jsonify({"status": "error", "message": "No such user."}), 404
    if record.get("role") == "admin":
        return jsonify({"status": "error", "message": "Cannot delete an admin account."}), 400
    auth.delete_user(username)
    return jsonify({"status": "ok", "message": f"Removed account '{username}'."})


@app.route("/api/admin/manual_mark", methods=["POST"])
@auth.role_required("admin")
def api_manual_mark():
    """Manual correction: set a student's status for a date, with a reason.

    status 'Absent' un-marks (removes the row); 'On-time'/'Late' add or update it.
    """
    data = request.json or request.form
    name = (data.get("name") or "").strip()
    date = (data.get("date") or datetime.now().strftime("%Y-%m-%d")).strip()
    status = (data.get("status") or "").strip()
    reason = (data.get("reason") or "").strip()

    if name not in roster():
        return jsonify({"status": "error", "message": "Unknown student."}), 400
    if status not in ("On-time", "Late", "Absent"):
        return jsonify({"status": "error", "message": "Invalid status."}), 400
    if not reason:
        return jsonify({"status": "error", "message": "A reason is required."}), 400

    with db.session() as s:
        existing = s.query(db.Attendance).filter_by(name=name, date=date).first()
        if status == "Absent":
            if existing:
                s.delete(existing)
            else:
                return jsonify({"status": "error",
                                "message": f"{name} has no record on {date} to remove."}), 400
        else:
            time_str = datetime.now().strftime("%H:%M:%S")
            if existing:
                existing.status = status
                existing.note = reason
                existing.source = "manual"
            else:
                s.add(db.Attendance(name=name, date=date, time=time_str,
                                    status=status, note=reason, source="manual"))
        s.commit()
    return jsonify({"status": "ok",
                    "message": f"{name} set to {status} on {date}."})


@app.route("/api/admin/school_timing", methods=["GET", "POST"])
@auth.role_required("admin")
def api_school_timing():
    if request.method == "POST":
        data = request.json or request.form
        config.set_school_timing((data.get("school_start") or "").strip(),
                                 (data.get("late_after") or "").strip())
    cfg = config.get_config()
    return jsonify({"school_start": cfg["school_start"], "late_after": cfg["late_after"]})


@app.route("/api/admin/trend")
@auth.role_required("admin")
def api_admin_trend():
    """Per-day on-time / late / absent counts for the trend chart."""
    days = int(request.args.get("days", 14))
    df = read_attendance()
    total = len(roster())
    dates = sorted(df["Date"].unique())[-days:]
    out = []
    for d in dates:
        day = df[df["Date"] == d]
        late = int((day["Status"] == "Late").sum())
        present = int(len(day))
        out.append({"date": d, "on_time": present - late,
                    "late": late, "absent": max(0, total - present)})
    return jsonify(out)


@app.route("/api/admin/all_attendance")
@auth.role_required("admin")
def api_all_attendance():
    df = read_attendance().sort_values(["Date", "Time"], ascending=[False, False])
    return jsonify(df.to_dict("records"))


@app.route("/get_summary")
@auth.role_required("admin")
def get_summary():
    return jsonify(compute_summary().to_dict("records"))


@app.route("/api/admin/report")
@auth.role_required("admin")
def api_admin_report():
    """Filtered report: by student and/or date range."""
    student = request.args.get("student", "").strip()
    date_from = request.args.get("from", "").strip()
    date_to = request.args.get("to", "").strip()

    df = read_attendance()
    if student:
        df = df[df["Name"] == student]
    if date_from:
        df = df[df["Date"] >= date_from]
    if date_to:
        df = df[df["Date"] <= date_to]
    df = df.sort_values(["Date", "Time"])
    return jsonify({
        "count": len(df),
        "records": df.to_dict("records"),
    })


@app.route("/api/admin/kiosk_config")
@auth.role_required("admin")
def api_kiosk_config():
    """Return the public gate-kiosk URL + camera source for the admin panel."""
    cfg = config.get_config()
    base = request.host_url.rstrip("/")
    return jsonify({
        "token": cfg["kiosk_token"],
        "camera_source": cfg["gate_camera_source"],
        "location": cfg["gate_location"],
        "kiosk_url": f"{base}/kiosk/gate?token={cfg['kiosk_token']}",
    })


@app.route("/api/admin/kiosk_config", methods=["POST"])
@auth.role_required("admin")
def api_kiosk_config_update():
    """Update the gate camera source and/or regenerate the access token."""
    data = request.json or request.form
    if data.get("regenerate"):
        config.regenerate_token()
    if data.get("camera_source") is not None and str(data.get("camera_source")) != "":
        config.set_camera_source(data.get("camera_source"))
    return api_kiosk_config()


# --------------------------------------------------------------------------- #
# Student API
# --------------------------------------------------------------------------- #
@app.route("/api/student/today")
@auth.role_required("student")
def api_student_today():
    name = session.get("name")
    today = datetime.now().strftime("%Y-%m-%d")
    df = read_attendance()
    record = df[(df["Name"] == name) & (df["Date"] == today)]
    if len(record) > 0:
        row = record.iloc[0]
        status = "On-time" if row["Status"] == "Present" else row["Status"]
        return jsonify({"marked": True, "name": name, "status": status,
                        "time": row["Time"], "date": today})
    return jsonify({"marked": False, "name": name, "date": today})


@app.route("/api/student/me")
@auth.role_required("student")
def api_student_me():
    name = session.get("name")
    df = read_attendance()
    mine = df[df["Name"] == name].sort_values(["Date", "Time"], ascending=[False, False])

    # Trend over the most recent school days (a "school day" = any date with records)
    school_days = sorted(df["Date"].unique())[-14:]
    by_date = {r["Date"]: r["Status"] for _, r in mine.iterrows()}
    trend = []
    for d in school_days:
        st = by_date.get(d)
        st = "On-time" if st == "Present" else st
        trend.append({"date": d, "status": st or "Absent"})

    return jsonify({
        "stats": student_stats(name),
        "records": mine.to_dict("records"),
        "trend": trend,
    })


@app.route("/api/student/profile", methods=["GET", "POST"])
@auth.role_required("student")
def api_student_profile():
    username = session["username"]
    if request.method == "POST":
        data = request.json or request.form
        auth.update_profile(username,
                            (data.get("email") or "").strip(),
                            (data.get("phone") or "").strip())
    return jsonify(auth.get_profile(username))


# --------------------------------------------------------------------------- #
# Downloads / reports (CSV)
# --------------------------------------------------------------------------- #
def _send_dataframe_csv(df, filename):
    buf = io.BytesIO(df.to_csv(index=False).encode("utf-8"))
    buf.seek(0)
    return send_file(buf, mimetype="text/csv",
                     as_attachment=True, download_name=filename)


@app.route("/download_attendance")
@auth.role_required("admin")
def download_attendance():
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    df = read_attendance().sort_values(["Date", "Time"])
    return _send_dataframe_csv(df, f"attendance_report_{ts}.csv")


@app.route("/download_summary")
@auth.role_required("admin")
def download_summary():
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    return _send_dataframe_csv(compute_summary(), f"daily_summary_{ts}.csv")


@app.route("/api/admin/report.csv")
@auth.role_required("admin")
def admin_report_csv():
    student = request.args.get("student", "").strip()
    date_from = request.args.get("from", "").strip()
    date_to = request.args.get("to", "").strip()
    df = read_attendance()
    if student:
        df = df[df["Name"] == student]
    if date_from:
        df = df[df["Date"] >= date_from]
    if date_to:
        df = df[df["Date"] <= date_to]
    df = df.sort_values(["Date", "Time"])
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    label = student.replace(" ", "_") if student else "all"
    return _send_dataframe_csv(df, f"report_{label}_{ts}.csv")


@app.route("/api/student/report.csv")
@auth.role_required("student")
def student_report_csv():
    name = session.get("name")
    df = read_attendance()
    mine = df[df["Name"] == name].sort_values(["Date", "Time"])
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    return _send_dataframe_csv(mine, f"my_attendance_{name}_{ts}.csv")


@app.route("/reset_today")
@auth.role_required("admin")
def reset_today():
    try:
        today = datetime.now().strftime("%Y-%m-%d")
        with db.session() as s:
            s.query(db.Attendance).filter_by(date=today).delete()
            s.commit()
        return jsonify({"status": "success", "message": "Today's attendance reset"})
    except Exception as e:  # noqa: BLE001
        return jsonify({"status": "error", "message": str(e)})


if __name__ == "__main__":
    initialize_database()

    print("\n" + "=" * 60)
    print("🎯 FACE RECOGNITION ATTENDANCE SYSTEM — ROLE-BASED EDITION")
    print("=" * 60)
    print(f"Database: {db.DB_BACKEND.upper()}  ({db.DB_URL.split('://')[0]}://…)")
    print(f"Recognition model: {'ENABLED' if RECOGNITION_AVAILABLE else 'DISABLED'}")
    if not RECOGNITION_AVAILABLE:
        print(f"   reason: {RECOGNITION_ERROR}")
    _students = roster()
    print(f"Students on roster ({len(_students)}): {', '.join(_students) or 'none'}")
    print("\nDefault logins:")
    print("   admin    -> username: admin           password: admin123")
    print(f"   students -> username: <name lowercase> password: {auth.DEFAULT_STUDENT_PASSWORD}")

    host = os.environ.get("HOST", "0.0.0.0")
    port = int(os.environ.get("PORT", 5000))
    debug = os.environ.get("FLASK_DEBUG", "1") == "1"

    cfg = config.get_config()
    print("\n🚪 Gate kiosk (public, token-protected):")
    print(f"   camera source : {cfg['gate_camera_source']}  (USB index or RTSP/HTTP URL)")
    print(f"   kiosk URL     : http://127.0.0.1:{port}/kiosk/gate?token={cfg['kiosk_token']}")
    print("   (open this URL on the gate device; bookmark it. Manage from Admin dashboard.)")
    print(f"\n🌐 http://127.0.0.1:{port}   (listening on {host}:{port})")
    print("=" * 60 + "\n")
    # threaded=True lets the live video stream and API requests run concurrently.
    app.run(host=host, port=port, debug=debug, threaded=True)

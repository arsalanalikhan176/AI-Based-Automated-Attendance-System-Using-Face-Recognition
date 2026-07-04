"""
Capture face images for a student straight from the webcam.

The single biggest accuracy win for this LBPH model is MORE and MORE-VARIED
training images. Run this for each person, moving your head a little and changing
angle/expression while it captures, then re-run `python train.py`.

Usage:
    python capture_faces.py --name Arslan --count 60

Tips while it runs: turn your head slightly left/right/up/down, with and without
a smile, and vary your distance to the camera. Good, varied data beats any tweak.
"""

import argparse
import os
import sys
import time

import cv2

for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def main():
    ap = argparse.ArgumentParser(description="Capture webcam face images into dataset/<name>/")
    ap.add_argument("--name", required=True, help="Person's name (matches their dataset folder / account)")
    ap.add_argument("--count", type=int, default=60, help="How many images to capture (default 60)")
    ap.add_argument("--camera", default="0", help="Camera index (0) or RTSP/HTTP URL")
    ap.add_argument("--delay", type=float, default=0.15, help="Seconds between captures")
    args = ap.parse_args()

    out_dir = os.path.join(BASE_DIR, "dataset", args.name)
    os.makedirs(out_dir, exist_ok=True)

    # Continue numbering after any existing images.
    existing = [f for f in os.listdir(out_dir) if f.lower().endswith((".jpg", ".jpeg", ".png"))]
    start = len(existing)

    detector = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    source = int(args.camera) if str(args.camera).isdigit() else args.camera
    cap = cv2.VideoCapture(source)
    if not cap.isOpened():
        raise SystemExit(f"Could not open camera: {args.camera}")

    print(f"[capture] Saving up to {args.count} images for '{args.name}' into {out_dir}")
    print("[capture] Look at the camera and move slightly. Press 'q' to stop early.")

    saved = 0
    last = 0.0
    while saved < args.count:
        ok, frame = cap.read()
        if not ok:
            continue
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        faces = detector.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=5, minSize=(100, 100))

        for (x, y, w, h) in faces:
            cv2.rectangle(frame, (x, y), (x + w, y + h), (0, 255, 0), 2)
            if time.time() - last >= args.delay:
                # Save the full frame so train.py can re-detect the face consistently.
                fname = os.path.join(out_dir, f"{start + saved + 1:03d}.jpg")
                cv2.imwrite(fname, frame)
                saved += 1
                last = time.time()
            break  # one face per frame

        cv2.putText(frame, f"{args.name}: {saved}/{args.count}", (10, 30),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 0), 2)
        cv2.imshow("Capture faces - press q to stop", frame)
        if cv2.waitKey(1) & 0xFF == ord("q"):
            break

    cap.release()
    cv2.destroyAllWindows()
    print(f"[capture] Done. Saved {saved} images to {out_dir}")
    print("[capture] Now run:  python train.py   (then restart the app)")


if __name__ == "__main__":
    main()

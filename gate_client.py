"""
Gate edge client — run this on a device AT THE GATE (Raspberry Pi, spare laptop)
when the gate is far from the server. It captures from a local camera, recognises
faces with the same trained model, and reports "present" marks to the server's
kiosk ingest API over the network. The server does not need the camera or even
OpenCV's face module for this path to work.

Copy trainer.yml and labels.pickle next to this file (or point --model/--labels
at them), then run, e.g.:

  python gate_client.py --server http://192.168.1.50:5000 \
      --token YOUR_KIOSK_TOKEN --camera 0

Get the token from the Admin dashboard → Gate Kiosk, or the server startup log.
"""

import argparse
import pickle
import time

import cv2
import requests


def main():
    ap = argparse.ArgumentParser(description="Gate attendance edge client")
    ap.add_argument("--server", required=True, help="Server base URL, e.g. http://192.168.1.50:5000")
    ap.add_argument("--token", required=True, help="Kiosk token from the admin dashboard")
    ap.add_argument("--camera", default="0", help="Camera index (0) or RTSP/HTTP URL")
    ap.add_argument("--model", default="trainer.yml", help="Path to trainer.yml")
    ap.add_argument("--labels", default="labels.pickle", help="Path to labels.pickle")
    ap.add_argument("--threshold", type=float, default=80.0, help="Max LBPH distance to accept")
    ap.add_argument("--cooldown", type=int, default=60,
                    help="Seconds before the same name is reported again")
    args = ap.parse_args()

    recognizer = cv2.face.LBPHFaceRecognizer_create()
    recognizer.read(args.model)
    detector = cv2.CascadeClassifier(
        cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
    )
    with open(args.labels, "rb") as f:
        labels = {v: k for k, v in pickle.load(f).items()}

    source = int(args.camera) if str(args.camera).isdigit() else args.camera
    cap = cv2.VideoCapture(source)
    if not cap.isOpened():
        raise SystemExit(f"Could not open camera source: {args.camera}")

    mark_url = args.server.rstrip("/") + "/api/kiosk/mark"
    headers = {"X-Kiosk-Token": args.token}
    last_sent = {}  # name -> timestamp, to avoid spamming the server

    print(f"[gate] reporting to {mark_url}. Press Ctrl+C to stop.")
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                time.sleep(0.5)
                continue
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            faces = detector.detectMultiScale(gray, scaleFactor=1.1,
                                              minNeighbors=5, minSize=(100, 100))
            for (x, y, w, h) in faces:
                id_, conf = recognizer.predict(gray[y:y + h, x:x + w])
                if conf >= args.threshold:
                    continue
                name = labels.get(id_)
                if not name:
                    continue
                now = time.time()
                if now - last_sent.get(name, 0) < args.cooldown:
                    continue
                last_sent[name] = now
                try:
                    resp = requests.post(mark_url, json={"name": name},
                                         headers=headers, timeout=5)
                    print(f"[gate] {name}: {resp.json().get('message', resp.text)}")
                except requests.RequestException as e:
                    print(f"[gate] failed to report {name}: {e}")
            time.sleep(0.2)
    except KeyboardInterrupt:
        print("\n[gate] stopping.")
    finally:
        cap.release()


if __name__ == "__main__":
    main()

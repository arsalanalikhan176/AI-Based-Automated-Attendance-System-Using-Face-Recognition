"""
Kiosk configuration: the secret access token and the gate camera source.

Stored in kiosk_config.json next to this file so it survives restarts. The admin
can view (and regenerate) the token from the dashboard. Both values can also be
overridden with environment variables, which take precedence:

  KIOSK_TOKEN          -> the secret token required to open the public gate kiosk
  GATE_CAMERA_SOURCE   -> "0"/"1"/...  for a USB camera index, or an
                          "rtsp://..." / "http://..." URL for a network camera
"""

import os
import json
import secrets

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_FILE = os.path.join(BASE_DIR, "kiosk_config.json")

DEFAULTS = {
    "kiosk_token": None,          # generated on first run if not set
    "gate_camera_source": "0",    # USB index by default; can be an RTSP/HTTP URL
    "gate_location": "School Gate",
    # School timing. A student marked at or before `late_after` is "On-time";
    # after it they are "Late". `school_start` is shown for reference.
    "school_start": "08:00",
    "late_after": "08:15",
}


def _load_raw():
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except (json.JSONDecodeError, OSError):
            pass
    return {}


def save_config(cfg):
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)


def get_config():
    """Return the effective config, creating a token on first use.

    Environment variables override the stored file.
    """
    cfg = {**DEFAULTS, **_load_raw()}

    if not cfg.get("kiosk_token"):
        cfg["kiosk_token"] = secrets.token_urlsafe(24)
        save_config(cfg)

    # Environment overrides (do not persist these)
    if os.environ.get("KIOSK_TOKEN"):
        cfg["kiosk_token"] = os.environ["KIOSK_TOKEN"]
    if os.environ.get("GATE_CAMERA_SOURCE"):
        cfg["gate_camera_source"] = os.environ["GATE_CAMERA_SOURCE"]

    return cfg


def regenerate_token():
    """Create a brand-new token (invalidates the old kiosk URL). Returns it."""
    cfg = {**DEFAULTS, **_load_raw()}
    cfg["kiosk_token"] = secrets.token_urlsafe(24)
    save_config(cfg)
    return cfg["kiosk_token"]


def set_camera_source(source):
    cfg = {**DEFAULTS, **_load_raw()}
    cfg["gate_camera_source"] = str(source)
    save_config(cfg)
    return cfg["gate_camera_source"]


def set_school_timing(school_start, late_after):
    """Persist the school start and the 'late after' cutoff (both 'HH:MM')."""
    cfg = {**DEFAULTS, **_load_raw()}
    if school_start:
        cfg["school_start"] = school_start
    if late_after:
        cfg["late_after"] = late_after
    save_config(cfg)
    return {"school_start": cfg["school_start"], "late_after": cfg["late_after"]}


def parse_source(source):
    """Turn the stored source string into what cv2.VideoCapture expects.

    Pure digits -> integer camera index. Anything else (rtsp://, http://, a device
    path) is passed through unchanged.
    """
    s = str(source).strip()
    return int(s) if s.isdigit() else s

import csv
from pathlib import Path
from datetime import datetime
from config import LOG_FILE

FIELDS = [
    "timestamp", "driver_state", "calibrated",
    "EAR", "left_eye_ratio", "right_eye_ratio",
    "PERCLOS_percent", "eye_closure_duration_sec",
    "head_down", "face_detected", "left_eye_state", "right_eye_state",
    "heart_rate_BPM", "heart_rate_IR", "pitch_deg", "roll_deg",
    "heart_rate_valid", "mpu_valid", "data_source"
]

class DataLogger:
    def __init__(self):
        self.path = Path(LOG_FILE)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.file = self.path.open("a", newline="", encoding="utf-8-sig")
        self.writer = csv.DictWriter(self.file, fieldnames=FIELDS)
        if self.file.tell() == 0:
            self.writer.writeheader()

    def write(self, row):
        ts = row.get("timestamp")
        try:
            stamp = datetime.fromtimestamp(float(ts)).isoformat(sep=" ", timespec="milliseconds")
        except (ValueError, TypeError, OSError):
            stamp = datetime.now().isoformat(sep=" ", timespec="milliseconds")
        values = {
            "timestamp": stamp,
            "driver_state": row.get("state", "N"),
            "calibrated": row.get("calibrated"),
            "EAR": row.get("ear"),
            "left_eye_ratio": row.get("left_eye_ratio"),
            "right_eye_ratio": row.get("right_eye_ratio"),
            "PERCLOS_percent": row.get("perclos"),
            "eye_closure_duration_sec": row.get("closed_seconds"),
            "head_down": row.get("head_down"),
            "face_detected": row.get("face_detected"),
            "left_eye_state": row.get("left_eye_state"),
            "right_eye_state": row.get("right_eye_state"),
            "heart_rate_BPM": row.get("bpm"),
            "heart_rate_IR": row.get("ir_value"),
            "pitch_deg": row.get("pitch_deg"),
            "roll_deg": row.get("roll_deg"),
            "heart_rate_valid": row.get("heart_valid"),
            "mpu_valid": row.get("mpu_valid"),
            "data_source": row.get("telemetry_status", "camera_only")
        }
        self.writer.writerow(values)
        self.file.flush()

    def close(self):
        self.file.close()

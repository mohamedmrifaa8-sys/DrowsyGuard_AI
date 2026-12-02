import threading
import time

try:
    import serial
except ImportError:
    serial = None

from config import SERIAL_PORT, SERIAL_BAUD, TELEMETRY_MAX_AGE_SECONDS

class TelemetryReader:
    """Reads TEL records from the car Uno USB serial connection."""
    def __init__(self):
        self.latest = {"bpm": None, "ir_value": None, "pitch_deg": None,
                       "roll_deg": None, "heart_valid": False,
                       "mpu_valid": False, "received_at": None}
        self.lock = threading.Lock()
        self.stop_event = threading.Event()
        self.thread = None
        self.port = None

    def start(self):
        if serial is None:
            print("[TELEMETRY] pyserial missing; sensor columns will remain blank.")
            return
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def _run(self):
        try:
            with serial.Serial(SERIAL_PORT, SERIAL_BAUD, timeout=0.5) as port:
                self.port = port
                time.sleep(2.0)  # Arduino Uno resets when its serial port opens.
                print(f"[TELEMETRY] Connected to {SERIAL_PORT} at {SERIAL_BAUD} baud")
                while not self.stop_event.is_set():
                    line = port.readline().decode("ascii", errors="ignore").strip()
                    if not line.startswith("TEL,"):
                        continue
                    parts = line.split(",")
                    if len(parts) != 8:
                        continue
                    try:
                        _, _millis, bpm, ir, pitch, roll, heart_ok, mpu_ok = parts
                        record = {
                            "bpm": int(bpm) if int(heart_ok) else None,
                            "ir_value": int(ir),
                            "pitch_deg": int(pitch) if int(mpu_ok) else None,
                            "roll_deg": int(roll) if int(mpu_ok) else None,
                            "heart_valid": bool(int(heart_ok)),
                            "mpu_valid": bool(int(mpu_ok)),
                            "received_at": time.time(),
                        }
                        with self.lock:
                            self.latest = record
                    except (ValueError, IndexError):
                        continue
        except Exception as exc:
            print(f"[TELEMETRY] Serial unavailable on {SERIAL_PORT}: {exc}")

    def snapshot(self):
        with self.lock:
            data = dict(self.latest)
        received = data.get("received_at")
        if received is None or time.time() - received > TELEMETRY_MAX_AGE_SECONDS:
            data.update({"bpm": None, "pitch_deg": None, "roll_deg": None,
                         "heart_valid": False, "mpu_valid": False})
        return data

    def close(self):
        self.stop_event.set()
        if self.thread and self.thread.is_alive():
            self.thread.join(timeout=1.5)

import threading
import time
from pathlib import Path

import cv2
import numpy as np

from detector import VisionDetector, WARNING_SECONDS, DROWSY_SECONDS
from car_link import CarLink
from logger import DataLogger
from config import CAMERA_URL, DISPLAY_WINDOW
from telemetry_reader import TelemetryReader


# Car protocol
STATE_NAMES = {
    "0": "NORMAL",
    "1": "WARNING",
    "2": "DROWSY",
    "3": "DISTRACTED",
    "N": "UNKNOWN"
}

WINDOW_NAME = "DrowsyGuard AI"
DEBUG_WINDOW = "Eyes (what YOLO sees)"

DISPLAY_WIDTH = 900
DISPLAY_HEIGHT = 650

# Arduino CAMERA_TIMEOUT = 2.0s, so we must resend well before that.
SEND_INTERVAL = 0.3

CAMERA_STALE_SECONDS = 1.5
CAMERA_RECONNECT_SECONDS = 3.0


def safe_number(value, digits=2):

    if value is None:
        return "--"

    try:
        return f"{float(value):.{digits}f}"
    except (TypeError, ValueError):
        return "--"


# =====================================================
# Camera reader: keeps only the LATEST frame, auto reconnect
# =====================================================

class LatestFrame:

    def __init__(self, url):

        self.url = url
        self.cap = None
        self.frame = None
        self.lock = threading.Lock()
        self.running = True
        self.last_ok = time.time()

        self._open()

        self.thread = threading.Thread(target=self._loop, daemon=True)
        self.thread.start()

    def _open(self):

        if self.cap is not None:
            try:
                self.cap.release()
            except Exception:
                pass

        self.cap = cv2.VideoCapture(self.url)

        try:
            self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        except Exception:
            pass

    def _loop(self):

        while self.running:

            try:
                ok, frame = self.cap.read()
            except Exception:
                ok, frame = False, None

            if ok and frame is not None:

                with self.lock:
                    self.frame = frame

                self.last_ok = time.time()

            else:

                if time.time() - self.last_ok > CAMERA_RECONNECT_SECONDS:
                    print("[CAMERA] Reconnecting...")
                    self._open()
                    self.last_ok = time.time()

                time.sleep(0.05)

    def read(self):

        with self.lock:
            frame = self.frame
            self.frame = None

        return frame, time.time() - self.last_ok

    def is_opened(self):
        return self.cap is not None and self.cap.isOpened()

    def close(self):

        self.running = False

        try:
            self.thread.join(timeout=1.0)
        except Exception:
            pass

        if self.cap is not None:
            try:
                self.cap.release()
            except Exception:
                pass


# =====================================================
# Debug helpers
# =====================================================

def show_debug_crops(detector):

    left, right = detector.debug_crops

    def fit(image, w=240, h=120):

        canvas = np.zeros((h, w, 3), dtype=np.uint8)

        if image is None:
            return canvas

        ih, iw = image.shape[:2]
        scale = min(w / iw, h / ih)

        resized = cv2.resize(
            image,
            (max(1, int(iw * scale)), max(1, int(ih * scale))),
            interpolation=cv2.INTER_CUBIC
        )

        rh, rw = resized.shape[:2]
        y = (h - rh) // 2
        x = (w - rw) // 2

        canvas[y:y + rh, x:x + rw] = resized

        return canvas

    cv2.imshow(DEBUG_WINDOW, np.hstack([fit(left), fit(right)]))


def save_debug_crops(detector, result, forced=None):
    """
    Saves the current left/right eye crops, already sorted into folders:

      forced=None  (key S): sorted by what YOLO thinks
                            debug_crops/open/   debug_crops/closed/   debug_crops/unknown/
      forced="open"/"closed" (keys O / K): sorted by what YOU say is true
                            debug_crops/labeled/open/   debug_crops/labeled/closed/
                            (use these as the reliable test / training images)
    """

    base = Path("debug_crops")

    now = time.time()
    stamp = time.strftime("%Y%m%d_%H%M%S") + f"_{int(now * 1000) % 1000:03d}"

    left, right = detector.debug_crops

    for name, image, p in (
        ("L", left, result.get("left_p_closed")),
        ("R", right, result.get("right_p_closed")),
    ):

        if image is None:
            continue

        if forced is not None:
            folder = base / "labeled" / forced
        elif p is None:
            folder = base / "unknown"
        else:
            folder = base / ("closed" if p >= 0.5 else "open")

        folder.mkdir(parents=True, exist_ok=True)

        p_text = "na" if p is None else f"{p:.2f}"

        path = folder / f"{stamp}_{name}_pclosed{p_text}.png"

        cv2.imwrite(str(path), image)

        print("[DEBUG] saved", path)


# =====================================================
# Main
# =====================================================

def main():

    car = None
    detector = None
    logger = None
    telemetry = None
    camera = None

    try:

        print("[DrowsyGuard] Initializing car link...")
        car = CarLink()

        print("[DrowsyGuard] Loading MediaPipe + YOLO...")
        detector = VisionDetector()

        logger = DataLogger()

        telemetry = TelemetryReader()
        telemetry.start()

        print("[CAMERA] Connecting to:", CAMERA_URL)

        camera = LatestFrame(CAMERA_URL)
        time.sleep(1.0)

        if not camera.is_opened():
            print("[CAMERA] Not opened yet, will keep retrying...")

        if DISPLAY_WINDOW:

            cv2.namedWindow(WINDOW_NAME, cv2.WINDOW_NORMAL)
            cv2.resizeWindow(WINDOW_NAME, DISPLAY_WIDTH, DISPLAY_HEIGHT)

        print(f"[DrowsyGuard] Warning after {WARNING_SECONDS:.0f}s, "
              f"drowsy/stop after {DROWSY_SECONDS:.0f}s of closed eyes.")
        print("[DrowsyGuard] Keys: Q quit | C recalibrate | D debug eyes")
        print("[DrowsyGuard] Save eye crops: S = sorted by model (open/closed) | "
              "O = my eyes are OPEN | K = my eyes are CLOSED")

        show_debug = False

        last_log = 0.0
        last_state = None
        last_camera_warning = 0.0

        last_sent = None
        last_send_time = 0.0

        previous_time = time.time()

        result = {}

        while True:

            frame, age = camera.read()

            now_mono = time.monotonic()
            now_wall = time.time()

            # ---------------------------------------------
            # No new frame
            # ---------------------------------------------
            if frame is None:

                if age > CAMERA_STALE_SECONDS:

                    if now_mono - last_send_time >= SEND_INTERVAL:

                        try:
                            car.send("N")
                            last_sent = "N"
                            last_send_time = now_mono
                        except Exception as exc:
                            print("[CAR ERROR]", exc)

                    if now_wall - last_camera_warning >= 2.0:

                        print("[CAMERA] No frame received. Sending UNKNOWN.")
                        last_camera_warning = now_wall

                    if now_wall - last_log >= 1.0:

                        logger.write({
                            "timestamp": now_wall,
                            "state": "N",
                            "telemetry_status": "camera_unavailable"
                        })

                        last_log = now_wall

                time.sleep(0.01)

                if DISPLAY_WINDOW:
                    if cv2.waitKey(1) & 0xFF == ord("q"):
                        break

                continue

            # ---------------------------------------------
            # New frame
            # ---------------------------------------------
            frame = cv2.flip(frame, 1)

            view, result = detector.process(frame, now_mono)

            state = result["state"]

            # Send to car: on change, and repeat every SEND_INTERVAL
            if state != last_sent or now_mono - last_send_time >= SEND_INTERVAL:

                try:
                    car.send(state)
                    last_sent = state
                    last_send_time = now_mono
                except Exception as exc:
                    print("[CAR ERROR]", exc)

            current_time = time.time()
            fps = 1.0 / max(current_time - previous_time, 0.0001)
            previous_time = current_time

            # Logger
            if now_wall - last_log >= 1.0:

                sensor = telemetry.snapshot()

                logger.write({
                    "timestamp": now_wall,
                    "state": state,
                    "ear": result["ear"],
                    "perclos": result["perclos"],
                    "closed_seconds": result["closed_seconds"],
                    "head_down": result["head_down"],
                    "face_detected": result["face_detected"],
                    "calibrated": result["calibrated"],
                    "left_eye_ratio": result["left_eye_ratio"],
                    "right_eye_ratio": result["right_eye_ratio"],
                    "left_eye_state": result["left_eye_state"],
                    "right_eye_state": result["right_eye_state"],
                    "bpm": sensor["bpm"],
                    "ir_value": sensor["ir_value"],
                    "pitch_deg": sensor["pitch_deg"],
                    "roll_deg": sensor["roll_deg"],
                    "heart_valid": sensor["heart_valid"],
                    "mpu_valid": sensor["mpu_valid"],
                    "telemetry_status": (
                        "camera_plus_sensors"
                        if (sensor["heart_valid"] or sensor["mpu_valid"])
                        else "camera_only"
                    )
                })

                last_log = now_wall

            # Console
            if state != last_state:

                print(
                    f"[STATE] {STATE_NAMES.get(state, state)} | "
                    f"EAR={safe_number(result['ear'])} | "
                    f"YOLO={safe_number(result['yolo_score'])} | "
                    f"FUSED={safe_number(result['closed_score'])} | "
                    f"CLOSED={result['closed_seconds']:.2f}s | "
                    f"WHY={result['reason']}"
                )

                last_state = state

            # Display
            if DISPLAY_WINDOW:

                cv2.putText(
                    view,
                    f"FPS: {fps:.0f}",
                    (view.shape[1] - 90, 28),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.5,
                    (255, 255, 255),
                    1,
                    cv2.LINE_AA
                )

                frame_height, frame_width = view.shape[:2]

                scale = min(
                    DISPLAY_WIDTH / frame_width,
                    DISPLAY_HEIGHT / frame_height
                )

                display_frame = cv2.resize(
                    view,
                    (int(frame_width * scale), int(frame_height * scale)),
                    interpolation=cv2.INTER_AREA
                )

                cv2.imshow(WINDOW_NAME, display_frame)

                if show_debug:
                    show_debug_crops(detector)

                key = cv2.waitKey(1) & 0xFF

                if key == ord("q"):
                    break

                elif key == ord("c"):
                    detector.recalibrate()

                elif key == ord("d"):

                    show_debug = not show_debug

                    if not show_debug:
                        try:
                            cv2.destroyWindow(DEBUG_WINDOW)
                        except cv2.error:
                            pass

                elif key == ord("s"):
                    save_debug_crops(detector, result)

                elif key == ord("o"):
                    save_debug_crops(detector, result, forced="open")

                elif key == ord("k"):
                    save_debug_crops(detector, result, forced="closed")

    except KeyboardInterrupt:

        print("\n[DrowsyGuard] Stop requested by user.")

    except Exception as exc:

        print(f"[ERROR] {type(exc).__name__}: {exc}")

    finally:

        # Fail-safe command
        if car is not None:

            try:
                car.send("N")
                car.close()
            except Exception as exc:
                print("[CAR CLEANUP]", exc)

        if telemetry is not None:
            try:
                telemetry.close()
            except Exception:
                pass

        if camera is not None:
            camera.close()

        if detector is not None:
            detector.close()

        if logger is not None:
            try:
                logger.close()
            except Exception:
                pass

        cv2.destroyAllWindows()

        print("[DrowsyGuard] Stopped. State N sent.")


if __name__ == "__main__":
    main()
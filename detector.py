from collections import deque
from pathlib import Path
import time
import math

import cv2
import mediapipe as mp
import numpy as np
import tensorflow as tf
from ultralytics import YOLO

# main.py imports these names; existing values preserved.
WARNING_SECONDS = 0.80
DROWSY_SECONDS = 7.0
WARNING_HOLD_SECONDS = 1.0

BASE_DIR = Path(__file__).resolve().parent
MODEL_PATH = BASE_DIR / "models" / "best.pt"
CNN_MODEL_PATH = BASE_DIR / "models" / "best_cnn.keras"

YOLO_IMAGE_SIZE = 224
CROP_MIN_SIDE = 160
USE_CLAHE = False

# Existing decision tuning preserved.
CLOSE_WINDOW = 0.60
OPEN_WINDOW = 0.20
CLOSE_ON = 0.80
CLOSE_OFF = 0.55
WARN_MIN_CONF = 0.75
STOP_MIN_CONF = 0.85
USE_EAR = True
YOLO_WEIGHT = 0.60
INVERT_LABELS = False
SHOW_CROPS = True
SHOW_HUD = True

# CNN was trained at 128x128 RGB. Rescaling(1./255) is inside the model.
CNN_IMAGE_SIZE = (128, 128)

# Yawn detection tuning. These are initial heuristic values and need camera validation.
YAWN_MAR_ON = 0.40
YAWN_MAR_OFF = 0.20
YAWN_MIN_SECONDS = 0.75
YAWN_COOLDOWN_SECONDS = 1.25

LEFT_EYE = [33, 7, 163, 144, 145, 153, 154, 155, 133, 173, 157, 158, 159, 160, 161, 246]
RIGHT_EYE = [362, 382, 381, 380, 374, 373, 390, 249, 263, 466, 388, 387, 386, 385, 384, 398]
LEFT_EAR_PTS = [33, 160, 158, 133, 153, 144]
RIGHT_EAR_PTS = [362, 385, 387, 263, 373, 380]

GREEN = (50, 220, 90)
YELLOW = (0, 190, 255)
RED = (0, 0, 255)
WHITE = (245, 245, 245)


class YawnDetector:
    """MAR-based yawn event detector using the existing FaceMesh landmarks."""

    UPPER = (13, 82, 312)
    LOWER = (14, 87, 317)
    MOUTH_LEFT = 78
    MOUTH_RIGHT = 308

    def __init__(self):
        self.open_since = None
        self.count = 0
        self.last_counted_at = -1e9
        self.counted_this_opening = False

    @staticmethod
    def _distance(a, b):
        return float(np.linalg.norm(np.asarray(a, dtype=np.float32) -
                                    np.asarray(b, dtype=np.float32)))

    def reset_opening(self):
        self.open_since = None
        self.counted_this_opening = False

    def update(self, landmarks, width, height, now):
        """Return detected, count, MAR. Does not change eye-based vehicle state."""
        def xy(index):
            p = landmarks[index]
            return (p.x * width, p.y * height)

        mouth_width = self._distance(xy(self.MOUTH_LEFT), xy(self.MOUTH_RIGHT))
        if mouth_width < 1e-6:
            self.reset_opening()
            return False, self.count, None

        vertical = sum(self._distance(xy(a), xy(b))
                       for a, b in zip(self.UPPER, self.LOWER)) / 3.0
        mar = vertical / mouth_width

        if mar >= YAWN_MAR_ON:
            if self.open_since is None:
                self.open_since = now

            duration = now - self.open_since
            detected = duration >= YAWN_MIN_SECONDS

            if (detected and not self.counted_this_opening and
                    now - self.last_counted_at >= YAWN_COOLDOWN_SECONDS):
                self.count += 1
                self.last_counted_at = now
                self.counted_this_opening = True

            return detected, self.count, mar

        if mar <= YAWN_MAR_OFF:
            self.reset_opening()

        return False, self.count, mar


class VisionDetector:
    """States: 0 = NORMAL, 1 = WARNING, 2 = DROWSY/STOP, N = no face."""

    def __init__(self):
        if not MODEL_PATH.is_file():
            raise FileNotFoundError(f"Missing YOLO model: {MODEL_PATH}")
        if not CNN_MODEL_PATH.is_file():
            raise FileNotFoundError(f"Missing CNN model: {CNN_MODEL_PATH}")

        self.mesh = mp.solutions.face_mesh.FaceMesh(
            max_num_faces=1,
            refine_landmarks=True,
            min_detection_confidence=0.5,
            min_tracking_confidence=0.5,
        )
        try:
            self.model = YOLO(str(MODEL_PATH))
            if self.model.task != "classify":
                raise RuntimeError("best.pt must be a YOLO classification model.")

            raw_names = self.model.names
            names = ({int(k): str(v).strip().lower() for k, v in raw_names.items()}
                     if isinstance(raw_names, dict)
                     else {i: str(v).strip().lower() for i, v in enumerate(raw_names)})
            normalized = {k: v.replace("_", "").replace("-", "").replace(" ", "")
                          for k, v in names.items()}
            self.open_id = next((k for k, v in normalized.items() if v == "open"), None)
            self.closed_id = next((k for k, v in normalized.items() if v == "closed"), None)
            if self.open_id is None or self.closed_id is None:
                raise RuntimeError(f"Expected classes open/closed; model classes are {names}")
            print(f"[YOLO] Loaded {MODEL_PATH}; classes={names}")

            self.cnn_model = tf.keras.models.load_model(str(CNN_MODEL_PATH), compile=False)
            if self.cnn_model.input_shape[1:] != (128, 128, 3):
                raise RuntimeError(
                    f"Expected CNN input (None,128,128,3), got {self.cnn_model.input_shape}"
                )
            if self.cnn_model.output_shape[-1] != 1:
                raise RuntimeError(
                    f"Expected one sigmoid CNN output, got {self.cnn_model.output_shape}"
                )
            print(f"[CNN] Loaded {CNN_MODEL_PATH}; input={self.cnn_model.input_shape}")
            print("[CNN] Assumption: sigmoid output is P(OPEN), based on class_names=['closed','open'].")
        except Exception:
            self.mesh.close()
            raise

        self.debug_crops = (None, None)
        self.face_oval_points = None
        self.face_mesh_points = None
        self.eye_centers = None
        self.ear_history = deque(maxlen=900)
        self.yawn_detector = YawnDetector()
        self._reset_state()

    def _reset_state(self):
        self.closed_since = None
        self.warning_until = 0.0
        self.samples = deque()
        self.eyes_closed = False
        self.closed_sum = 0.0
        self.closed_n = 0

    @staticmethod
    def _crop_eye(frame, landmarks, indexes):
        h, w = frame.shape[:2]
        pts = np.asarray([(landmarks[i].x * w, landmarks[i].y * h)
                          for i in indexes], dtype=np.float32)
        x1, y1 = pts.min(axis=0)
        x2, y2 = pts.max(axis=0)
        ew, eh = x2 - x1, y2 - y1
        if ew < 5 or eh < 1:
            return None
        cx, cy = (x1 + x2) / 2.0, (y1 + y2) / 2.0
        half = max(ew * 1.5, eh * 2.5) / 2.0
        ix1, iy1 = int(max(0, cx - half)), int(max(0, cy - half))
        ix2, iy2 = int(min(w, cx + half)), int(min(h, cy + half))
        crop = frame[iy1:iy2, ix1:ix2]
        if crop.shape[0] < 4 or crop.shape[1] < 4:
            return None
        return crop.copy()

    @staticmethod
    def _prepare(crop):
        side = max(crop.shape[:2])
        if side < CROP_MIN_SIDE:
            s = CROP_MIN_SIDE / float(side)
            crop = cv2.resize(crop, None, fx=s, fy=s, interpolation=cv2.INTER_CUBIC)
        if USE_CLAHE:
            lab = cv2.cvtColor(crop, cv2.COLOR_BGR2LAB)
            l, a, b = cv2.split(lab)
            l = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(4, 4)).apply(l)
            crop = cv2.cvtColor(cv2.merge((l, a, b)), cv2.COLOR_LAB2BGR)
        return crop

    @staticmethod
    def _ear(landmarks, idx, w, h):
        p = [np.array([landmarks[i].x * w, landmarks[i].y * h], dtype=np.float32)
             for i in idx]
        horiz = np.linalg.norm(p[0] - p[3])
        if horiz < 1e-6:
            return None
        return float((np.linalg.norm(p[1] - p[5]) + np.linalg.norm(p[2] - p[4]))
                     / (2.0 * horiz))

    def _ear_closed_score(self, landmarks, w, h):
        values = [e for e in (self._ear(landmarks, LEFT_EAR_PTS, w, h),
                              self._ear(landmarks, RIGHT_EAR_PTS, w, h)) if e is not None]
        if not values:
            return None, None
        ear = sum(values) / len(values)
        if not self.eyes_closed:
            self.ear_history.append(ear)
        if len(self.ear_history) < 20:
            return ear, None
        baseline = float(np.percentile(self.ear_history, 85))
        if baseline < 1e-6:
            return ear, None
        ratio = ear / baseline
        return ear, float(np.clip((0.85 - ratio) / 0.30, 0.0, 1.0))

    def _predict_closed(self, crops):
        valid = [(i, crop) for i, crop in enumerate(crops) if crop is not None]
        probabilities = [None, None]
        if not valid:
            return probabilities
        predictions = self.model.predict(
            source=[self._prepare(crop) for _, crop in valid],
            imgsz=YOLO_IMAGE_SIZE,
            verbose=False,
        )
        for (eye_index, _), prediction in zip(valid, predictions):
            if prediction.probs is None:
                continue
            probs = prediction.probs.data.detach().cpu().numpy()
            p_open = float(probs[self.open_id])
            p_closed = float(probs[self.closed_id])
            total = p_open + p_closed
            if total > 1e-8:
                p = p_closed / total
                probabilities[eye_index] = (1.0 - p) if INVERT_LABELS else p
        return probabilities

    def _predict_cnn_closed(self, crops):
        valid = [(i, crop) for i, crop in enumerate(crops) if crop is not None]
        probabilities = [None, None]
        if not valid:
            return probabilities
        batch = []
        for _, crop in valid:
            rgb = cv2.cvtColor(crop, cv2.COLOR_BGR2RGB)
            rgb = cv2.resize(rgb, CNN_IMAGE_SIZE, interpolation=cv2.INTER_AREA)
            batch.append(rgb)
        batch = np.asarray(batch, dtype=np.float32)
        outputs = self.cnn_model.predict(batch, verbose=0).reshape(-1)
        for (eye_index, _), p_open in zip(valid, outputs):
            p_open = float(np.clip(p_open, 0.0, 1.0))
            probabilities[eye_index] = 1.0 - p_open
        return probabilities

    @staticmethod
    def _eye_label(p):
        if p is None:
            return "NO DATA"
        return "CLOSED" if p >= 0.5 else "OPEN"

    @staticmethod
    def _face_oval_points(landmarks, width, height):
        connections = mp.solutions.face_mesh.FACEMESH_FACE_OVAL
        indexes = sorted({index for edge in connections for index in edge})
        points = np.asarray(
            [(int(landmarks[i].x * width), int(landmarks[i].y * height))
             for i in indexes], dtype=np.int32)
        if len(points) < 3:
            return None
        center = points.astype(np.float32).mean(axis=0)
        angles = np.arctan2(points[:, 1] - center[1], points[:, 0] - center[0])
        return points[np.argsort(angles)].reshape((-1, 1, 2))

    @staticmethod
    def _corner(img, x, y, sx, sy, length, color, thickness):
        cv2.line(img, (int(x), int(y)), (int(x + sx * length), int(y)),
                 color, thickness, cv2.LINE_AA)
        cv2.line(img, (int(x), int(y)), (int(x), int(y + sy * length)),
                 color, thickness, cv2.LINE_AA)

    def _draw_hud(self, frame, color):
        h, w = frame.shape[:2]
        P = self.face_mesh_points
        oval = (self.face_oval_points.reshape(-1, 2) if self.face_oval_points is not None
                else np.asarray(P, dtype=np.int32))
        x1, y1 = oval.min(axis=0)
        x2, y2 = oval.max(axis=0)
        x1, y1, x2, y2 = int(x1), int(y1), int(x2), int(y2)
        fw, fh = x2 - x1, y2 - y1
        if fw < 40 or fh < 40:
            return
        overlay = frame.copy()
        aa = cv2.LINE_AA
        mx, my = int(fw * 0.22), int(fh * 0.14)
        length = max(16, int(min(fw, fh) * 0.20))
        bx1, by1, bx2, by2 = x1 - mx, y1 - my, x2 + mx, y2 + my
        self._corner(overlay, bx1, by1, 1, 1, length, color, 2)
        self._corner(overlay, bx2, by1, -1, 1, length, color, 2)
        self._corner(overlay, bx1, by2, 1, -1, length, color, 2)
        self._corner(overlay, bx2, by2, -1, -1, length, color, 2)

        boxes = []
        for idx in (LEFT_EYE, RIGHT_EYE):
            pts = np.asarray([P[i] for i in idx], dtype=np.int32)
            ex1, ey1 = pts.min(axis=0)
            ex2, ey2 = pts.max(axis=0)
            ew = int(ex2 - ex1)
            px, py = int(ew * 0.30), max(int(ew * 0.38), 8)
            boxes.append((int(ex1)-px, int(ey1)-py, int(ex2)+px, int(ey2)+py))
        boxes.sort(key=lambda b: b[0])
        for a, b, c, d in boxes:
            t = max(5, int((c-a)*0.24))
            self._corner(overlay, a, b, 1, 1, t, color, 1)
            self._corner(overlay, c, b, -1, 1, t, color, 1)
            self._corner(overlay, a, d, 1, -1, t, color, 1)
            self._corner(overlay, c, d, -1, -1, t, color, 1)

        lb, rb = boxes
        mid_y = int(((lb[1]+lb[3])/2 + (rb[1]+rb[3])/2)/2)
        reach = int(fw*0.32)
        cv2.line(overlay, (lb[0]-reach, mid_y), (lb[0]-2, mid_y), color, 1, aa)
        cv2.line(overlay, (lb[2]+2, mid_y), (rb[0]-2, mid_y), color, 1, aa)
        cv2.line(overlay, (rb[2]+2, mid_y), (rb[2]+reach, mid_y), color, 1, aa)
        r = max(5, int(fw*0.035))
        ccx, ccy = lb[0]-reach-r, mid_y
        cv2.circle(overlay, (ccx, ccy), r, color, 1, aa)
        s = max(4, int(fw*0.025))
        x0 = rb[2]+reach+4
        for k in range(3):
            xk = x0 + int(k*s*1.3)
            cv2.line(overlay, (xk, mid_y-s), (xk+s, mid_y), color, 1, aa)
            cv2.line(overlay, (xk+s, mid_y), (xk, mid_y+s), color, 1, aa)
        cy = int((y1+y2)/2 + fh*0.08)
        ra = max(8, int(fw*0.065))
        rx = int(np.clip(x2+fw*0.70, ra+8, w-ra-8))
        for dy in (-2.4, 0.0, 2.4):
            cv2.ellipse(overlay, (rx, cy+int(dy*ra)), (ra, ra),
                        0, 200, 340, color, 1, aa)
        cv2.addWeighted(overlay, 0.85, frame, 0.15, 0, frame)

    def _draw(self, frame, result):
        h, w = frame.shape[:2]
        state = result["state"]
        color = {"0": GREEN, "1": YELLOW, "2": RED, "N": WHITE}.get(state, WHITE)
        title = {"0": "NORMAL", "1": "WARNING", "2": "DROWSY - STOP", "N": "NO FACE"}.get(state, state)
        left_p, right_p = result["left_p_closed"], result["right_p_closed"]
        left_open = "--" if left_p is None else f"{(1.0-left_p)*100:.0f}% OPEN"
        right_open = "--" if right_p is None else f"{(1.0-right_p)*100:.0f}% OPEN"
        fused = result["closed_score"]
        fused_txt = "--" if fused is None else f"{fused*100:.0f}%"
        if SHOW_HUD and self.face_mesh_points is not None and state != "N":
            self._draw_hud(frame, color)
        cv2.putText(frame, f"L {self._eye_label(left_p)} {left_open}",
                    (12, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.48, WHITE, 1, cv2.LINE_AA)
        cv2.putText(frame, f"R {self._eye_label(right_p)} {right_open}",
                    (12, 52), cv2.FONT_HERSHEY_SIMPLEX, 0.48, WHITE, 1, cv2.LINE_AA)
        cv2.putText(frame, f"CLOSED: {result['closed_seconds']:.1f}s  score {fused_txt}",
                    (12, 76), cv2.FONT_HERSHEY_SIMPLEX, 0.48, WHITE, 1, cv2.LINE_AA)
        cl, cr = result["cnn_left_p_closed"], result["cnn_right_p_closed"]
        cl_txt = "--" if cl is None else f"{cl*100:.0f}%C"
        cr_txt = "--" if cr is None else f"{cr*100:.0f}%C"
        cv2.putText(frame, f"CNN L:{cl_txt} R:{cr_txt}",
                    (12, 100), cv2.FONT_HERSHEY_SIMPLEX, 0.43, WHITE, 1, cv2.LINE_AA)
        yawn_status = "YAWN DETECTED" if result["yawn_detected"] else "YAWN: NO"
        yawn_color = YELLOW if result["yawn_detected"] else WHITE
        mar_text = "--" if result["mar"] is None else f"{result['mar']:.2f}"
        cv2.putText(frame, f"{yawn_status}  COUNT:{result['yawn_count']}  MAR:{mar_text}",
                    (12, 124), cv2.FONT_HERSHEY_SIMPLEX, 0.43, yawn_color, 1, cv2.LINE_AA)
        cv2.putText(frame, title, (12, h-18), cv2.FONT_HERSHEY_SIMPLEX,
                    0.72, color, 2, cv2.LINE_AA)
        if SHOW_CROPS and w >= 190 and h >= 100:
            for k, crop in enumerate(self.debug_crops):
                if crop is not None:
                    frame[8:88, w-88-k*88:w-8-k*88] = cv2.resize(crop, (80, 80))

    def process(self, frame, now=None):
        now = time.monotonic() if now is None else now
        h, w = frame.shape[:2]
        result = {
            "state": "N", "reason": "no face", "ear": None, "perclos": None,
            "closed_seconds": 0.0, "head_down": False, "face_detected": False,
            "calibrated": True, "left_eye_ratio": None, "right_eye_ratio": None,
            "left_eye_state": "UNKNOWN", "right_eye_state": "UNKNOWN",
            "left_eye_confidence": 0.0, "right_eye_confidence": 0.0,
            "left_p_closed": None, "right_p_closed": None,
            "yolo_score": None, "ear_score": None, "closed_score": None,
            "yolo_active": True, "cnn_left_p_closed": None,
            "cnn_right_p_closed": None, "cnn_active": True,
            "yawn_detected": False, "yawn_count": self.yawn_detector.count,
            "mar": None,
        }
        faces = self.mesh.process(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)).multi_face_landmarks
        if not faces:
            self._reset_state()
            self.yawn_detector.reset_opening()
            self.debug_crops = (None, None)
            self.face_oval_points = None
            self.face_mesh_points = None
            self.eye_centers = None
            self._draw(frame, result)
            return frame, result

        landmarks = faces[0].landmark
        yawn_detected, yawn_count, mar = self.yawn_detector.update(landmarks, w, h, now)
        result.update({"yawn_detected": yawn_detected, "yawn_count": yawn_count, "mar": mar})

        self.face_oval_points = self._face_oval_points(landmarks, w, h)
        self.face_mesh_points = [(int(p.x*w), int(p.y*h)) for p in landmarks]
        self.eye_centers = []
        for eye_indexes in (LEFT_EYE, RIGHT_EYE):
            ex = int(np.mean([landmarks[i].x*w for i in eye_indexes]))
            ey = int(np.mean([landmarks[i].y*h for i in eye_indexes]))
            self.eye_centers.append((ex, ey))

        crops = (self._crop_eye(frame, landmarks, LEFT_EYE),
                 self._crop_eye(frame, landmarks, RIGHT_EYE))
        self.debug_crops = crops
        left_p, right_p = self._predict_closed(crops)
        cnn_left_p, cnn_right_p = self._predict_cnn_closed(crops)
        yolo_vals = [p for p in (left_p, right_p) if p is not None]
        yolo_score = sum(yolo_vals)/len(yolo_vals) if yolo_vals else None
        ear, ear_score = (None, None)
        if USE_EAR:
            ear, ear_score = self._ear_closed_score(landmarks, w, h)
        if yolo_score is not None and ear_score is not None:
            fused = YOLO_WEIGHT*yolo_score + (1.0-YOLO_WEIGHT)*ear_score
        elif yolo_score is not None:
            fused = yolo_score
        else:
            fused = ear_score

        if fused is not None:
            self.samples.append((now, fused))
            while self.samples and now-self.samples[0][0] > 1.0:
                self.samples.popleft()
            close_vals = [s for t, s in self.samples if now-t <= CLOSE_WINDOW]
            open_vals = [s for t, s in self.samples if now-t <= OPEN_WINDOW] or [fused]
            close_mean = sum(close_vals)/len(close_vals)
            open_mean = sum(open_vals)/len(open_vals)
            if not self.eyes_closed and close_mean >= CLOSE_ON:
                self.eyes_closed = True
            elif self.eyes_closed and open_mean <= CLOSE_OFF:
                self.eyes_closed = False

        if self.eyes_closed:
            if self.closed_since is None:
                self.closed_since = now
                self.closed_sum = 0.0
                self.closed_n = 0
            if fused is not None:
                self.closed_sum += fused
                self.closed_n += 1
            mean_conf = self.closed_sum/max(1, self.closed_n)
            self.warning_until = 0.0
            elapsed = now-self.closed_since
            if elapsed >= DROWSY_SECONDS and mean_conf >= STOP_MIN_CONF:
                state, reason = "2", f"eyes closed for {DROWSY_SECONDS:g} seconds"
            elif elapsed >= WARNING_SECONDS and mean_conf >= WARN_MIN_CONF:
                state, reason = "1", "eyes closed - warning"
            else:
                state, reason = "0", "eyes closing"
        else:
            if self.closed_since is not None:
                duration = now-self.closed_since
                mean_conf = self.closed_sum/max(1, self.closed_n)
                if WARNING_SECONDS <= duration < DROWSY_SECONDS and mean_conf >= WARN_MIN_CONF:
                    self.warning_until = now+WARNING_HOLD_SECONDS
                self.closed_since = None
            if now < self.warning_until:
                state, reason = "1", "eyes reopened - warning"
            else:
                state, reason = "0", "eyes open"

        elapsed = 0.0 if self.closed_since is None else now-self.closed_since
        result.update({
            "state": state, "reason": reason, "face_detected": True,
            "ear": ear, "closed_seconds": elapsed,
            "left_eye_state": self._eye_label(left_p),
            "right_eye_state": self._eye_label(right_p),
            "left_p_closed": left_p, "right_p_closed": right_p,
            "left_eye_confidence": 0.0 if left_p is None else max(left_p, 1.0-left_p),
            "right_eye_confidence": 0.0 if right_p is None else max(right_p, 1.0-right_p),
            "yolo_score": yolo_score, "ear_score": ear_score, "closed_score": fused,
            "cnn_left_p_closed": cnn_left_p, "cnn_right_p_closed": cnn_right_p,
        })
        self._draw(frame, result)
        return frame, result

    def recalibrate(self):
        self._reset_state()
        self.ear_history.clear()

    def close(self):
        self.mesh.close()

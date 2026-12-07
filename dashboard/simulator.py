"""Demo mode: a scripted driver session + a synthetic camera frame.

Nothing here touches the camera, the models or the car. It exists so the whole dashboard can be
explored (and screenshotted) on any machine. Demo rows are logged to data/demo_session.csv only.
"""
import math
import random

import cv2
import numpy as np

GREEN = (90, 220, 70)     # BGR
YELLOW = (60, 190, 245)
RED = (80, 80, 255)
WHITE = (240, 240, 240)
STATE_BGR = {"0": GREEN, "1": YELLOW, "2": RED, "3": (255, 140, 155), "N": WHITE}
STATE_TITLE = {"0": "NORMAL", "1": "WARNING", "2": "DROWSY - STOP", "3": "DISTRACTED", "N": "NO FACE"}

CYCLE = 100.0
CLOSURES = [(14.0, 16.4), (38.0, 47.0), (70.0, 71.6)]
NO_FACE = [(58.0, 61.0)]
YAWNS = [(24.0, 27.0), (82.0, 85.0)]


def _in(p, segs):
    for a, b in segs:
        if a <= p < b:
            return a, b
    return None


class Sim:
    def __init__(self, warning_s=0.8, drowsy_s=7.0):
        self.warning_s = warning_s
        self.drowsy_s = drowsy_s
        self.yawn_count = 0
        self._yawn_counted = None
        self._rng = random.Random(7)
        self._next_blink = 3.0
        self._blink_until = -1.0
        self._last_closed_dur = 0.0
        self._warn_hold_until = -1.0
        self._closure_prev = None
        self._cycle_prev = 0.0

    def step(self, t):
        """t = seconds since demo start. Returns (detect, telemetry)."""
        cycle_no = int(t // CYCLE)
        p = t % CYCLE
        if p < self._cycle_prev:
            self._yawn_counted = None
        self._cycle_prev = p
        rng = self._rng

        face = _in(p, NO_FACE) is None
        clos = _in(p, CLOSURES)
        yawn = _in(p, YAWNS)

        blink = False
        if clos is None and face:
            if t >= self._next_blink and self._blink_until < t:
                self._blink_until = t + 0.18
                self._next_blink = t + rng.uniform(2.5, 5.5)
            blink = t < self._blink_until

        eyes_closed = clos is not None and face
        closed_s = (p - clos[0]) if eyes_closed else 0.0

        # state machine (mirrors detector.py: WARNING after warning_s, DROWSY after drowsy_s)
        if not face:
            state, reason = "N", "no face"
        elif eyes_closed:
            if closed_s >= self.drowsy_s:
                state, reason = "2", f"eyes closed for {self.drowsy_s:g} seconds"
            elif closed_s >= self.warning_s:
                state, reason = "1", "eyes closed - warning"
            else:
                state, reason = "0", "eyes closing"
            self._closure_prev = (clos[0], closed_s)
        else:
            if self._closure_prev is not None:
                dur = self._closure_prev[1]
                if self.warning_s <= dur < self.drowsy_s:
                    self._warn_hold_until = p + 1.0
                self._closure_prev = None
            if p < self._warn_hold_until:
                state, reason = "1", "eyes reopened - warning"
            else:
                state, reason = "0", "eyes open"

        # visual scores
        if not face:
            score = None
        elif eyes_closed:
            score = min(1.0, 0.90 + rng.uniform(-0.03, 0.06))
        elif blink:
            score = 0.85 + rng.uniform(-0.05, 0.05)
        else:
            score = max(0.0, 0.07 + rng.uniform(-0.04, 0.07))
        ear = None
        if face:
            ear = (0.085 if (eyes_closed or blink) else 0.30) + rng.uniform(-0.012, 0.012)

        def jitter(v, a=0.05):
            return None if v is None else float(min(1.0, max(0.0, v + rng.uniform(-a, a))))

        lp, rp = jitter(score), jitter(score)
        cl, cr = jitter(score, 0.08), jitter(score, 0.08)
        ear_score = None if score is None else float(min(1, max(0, score + rng.uniform(-0.06, 0.06))))
        yolo_score = None if lp is None else (lp + rp) / 2

        mar = None
        yawn_detected = False
        if face:
            mar = 0.12 + rng.uniform(-0.02, 0.03)
            if yawn:
                ramp = min(1.0, (p - yawn[0]) / 0.5)
                mar = 0.12 + ramp * 0.45 + rng.uniform(-0.03, 0.03)
                if p - yawn[0] >= 0.75:
                    yawn_detected = True
                    if self._yawn_counted != (cycle_no, yawn[0]):
                        self._yawn_counted = (cycle_no, yawn[0])
                        self.yawn_count += 1

        label = lambda v: "NO DATA" if v is None else ("CLOSED" if v >= 0.5 else "OPEN")  # noqa: E731
        detect = {
            "state": state, "reason": reason, "face_detected": face, "ear": ear, "perclos": None,
            "closed_seconds": float(closed_s), "head_down": state == "2" and closed_s > self.drowsy_s + 1.5,
            "calibrated": True, "left_eye_ratio": None if ear is None else ear / 0.30,
            "right_eye_ratio": None if ear is None else ear / 0.30,
            "left_eye_state": label(lp), "right_eye_state": label(rp),
            "left_p_closed": lp, "right_p_closed": rp,
            "cnn_left_p_closed": cl, "cnn_right_p_closed": cr,
            "yolo_score": yolo_score, "ear_score": ear_score, "closed_score": score,
            "yawn_detected": yawn_detected, "yawn_count": self.yawn_count, "mar": mar,
        }

        drowsy_ramp = 1.0 if state == "2" else 0.0
        heart_ok = face or p % 7 > 1
        tel = {
            "bpm": int(round(73 + 4 * math.sin(t / 9.0) - 13 * drowsy_ramp + rng.uniform(-1, 1))) if heart_ok else None,
            "ir_value": int(83000 + 900 * math.sin(t / 3.0) + rng.uniform(-300, 300)),
            "pitch_deg": int(round(2 * math.sin(t / 5.0) - 14 * drowsy_ramp)),
            "roll_deg": int(round(1.6 * math.sin(t / 7.0) + 0.8 * drowsy_ramp)),
            "heart_valid": heart_ok, "mpu_valid": True, "serial_connected": True,
        }
        return detect, tel


# ---------------------------------------------------------------- synthetic frame
_BG = None


def _background(w, h):
    global _BG
    if _BG is None or _BG.shape[:2] != (h, w):
        g = np.linspace(0, 1, h, dtype=np.float32)[:, None]
        top, bot = np.array([46, 38, 30], np.float32), np.array([24, 20, 16], np.float32)
        col = top * (1 - g) + bot * g
        _BG = np.repeat(col[:, None, :], w, axis=1).astype(np.uint8)
    return _BG.copy()


def _corner(img, x, y, sx, sy, length, color, th):
    cv2.line(img, (int(x), int(y)), (int(x + sx * length), int(y)), color, th, cv2.LINE_AA)
    cv2.line(img, (int(x), int(y)), (int(x), int(y + sy * length)), color, th, cv2.LINE_AA)


def draw_frame(det, tel, t, w=640, h=400):
    """Stylised face with eyelids that follow the scripted closure."""
    img = _background(w, h)
    state = det["state"]
    color = STATE_BGR.get(state, WHITE)
    sway = int(6 * math.sin(t / 2.3))
    nod = 0
    if det["head_down"]:
        nod = 22
    cx, cy = w // 2 + sway, h // 2 + 8 + nod

    if det["face_detected"]:
        cv2.ellipse(img, (cx, cy - 4), (96, 122), 0, 0, 360, (130, 160, 205), -1, cv2.LINE_AA)
        cv2.ellipse(img, (cx, cy - 92), (100, 56), 0, 180, 360, (28, 26, 30), -1, cv2.LINE_AA)
        cv2.ellipse(img, (cx, cy - 4), (96, 122), 0, 0, 360, (95, 125, 170), 2, cv2.LINE_AA)
        closure = det["closed_score"] if det["closed_score"] is not None else 0.0
        lid = float(np.clip((closure - 0.15) / 0.75, 0, 1))
        for ex in (cx - 40, cx + 40):
            ey = cy - 22
            cv2.ellipse(img, (ex, ey), (22, 11), 0, 0, 360, (245, 245, 245), -1, cv2.LINE_AA)
            if lid < 0.85:
                cv2.circle(img, (ex, ey), 8, (40, 30, 24), -1, cv2.LINE_AA)
                cv2.circle(img, (ex + 2, ey - 2), 2, (240, 240, 240), -1, cv2.LINE_AA)
            cover = int(24 * lid)
            if cover > 0:
                cv2.rectangle(img, (ex - 24, ey - 12), (ex + 24, ey - 12 + cover), (130, 160, 205), -1)
                cv2.line(img, (ex - 22, ey - 12 + cover), (ex + 22, ey - 12 + cover), (60, 70, 110), 2, cv2.LINE_AA)
            cv2.ellipse(img, (ex, ey - 22), (24, 6), 0, 190, 350, (30, 28, 32), 3, cv2.LINE_AA)
        cv2.line(img, (cx, cy - 8), (cx - 6, cy + 20), (100, 130, 175), 2, cv2.LINE_AA)
        mar = det["mar"] or 0.12
        mh = int(6 + 46 * max(0.0, mar - 0.12))
        cv2.ellipse(img, (cx, cy + 56), (24, mh), 0, 0, 360, (50, 40, 120), -1, cv2.LINE_AA)

        # HUD brackets like detector._draw_hud
        x1, y1, x2, y2 = cx - 138, cy - 168, cx + 138, cy + 150
        L = 36
        _corner(img, x1, y1, 1, 1, L, color, 2)
        _corner(img, x2, y1, -1, 1, L, color, 2)
        _corner(img, x1, y2, 1, -1, L, color, 2)
        _corner(img, x2, y2, -1, -1, L, color, 2)
        for ex in (cx - 40, cx + 40):
            a, b, c2, d = ex - 32, cy - 44, ex + 32, cy - 2
            _corner(img, a, b, 1, 1, 10, color, 1)
            _corner(img, c2, b, -1, 1, 10, color, 1)
            _corner(img, a, d, 1, -1, 10, color, 1)
            _corner(img, c2, d, -1, -1, 10, color, 1)
    else:
        cv2.putText(img, "NO FACE", (w // 2 - 70, h // 2), cv2.FONT_HERSHEY_SIMPLEX, 1.0, WHITE, 2, cv2.LINE_AA)

    def eye_txt(label_, p):
        if p is None:
            return f"{label_} NO DATA --"
        return f"{label_} {'CLOSED' if p >= 0.5 else 'OPEN'} {(1 - p) * 100:.0f}% OPEN"

    font = cv2.FONT_HERSHEY_SIMPLEX
    fused = det["closed_score"]
    cv2.putText(img, eye_txt("L", det["left_p_closed"]), (12, 28), font, 0.48, WHITE, 1, cv2.LINE_AA)
    cv2.putText(img, eye_txt("R", det["right_p_closed"]), (12, 52), font, 0.48, WHITE, 1, cv2.LINE_AA)
    cv2.putText(img, f"CLOSED: {det['closed_seconds']:.1f}s  score {'--' if fused is None else f'{fused * 100:.0f}%'}",
                (12, 76), font, 0.48, WHITE, 1, cv2.LINE_AA)
    cv2.putText(img, "DEMO MODE - simulated", (12, 100), font, 0.43, (120, 200, 255), 1, cv2.LINE_AA)
    cv2.putText(img, STATE_TITLE.get(state, state), (12, h - 18), font, 0.72, color, 2, cv2.LINE_AA)
    return img


def eye_crops(img, det, w=640, h=400, t=0.0):
    """Two small eye crops from the synthetic frame (for the 'what the model sees' panel)."""
    if not det["face_detected"]:
        return None, None
    sway = int(6 * math.sin(t / 2.3))
    nod = 22 if det["head_down"] else 0
    cx, cy = w // 2 + sway, h // 2 + 8 + nod
    out = []
    for ex in (cx - 40, cx + 40):
        y = cy - 22
        crop = img[max(0, y - 30):y + 30, max(0, ex - 40):ex + 40]
        out.append(cv2.resize(crop, (160, 120), interpolation=cv2.INTER_CUBIC) if crop.size else None)
    return out[0], out[1]

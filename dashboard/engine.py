"""Pipeline engine: runs the project's real detector loop (live) or a simulation (demo)
in a background thread and publishes snapshots, MJPEG frames and history to the web server.

The live loop follows main.py step by step (same flip, same send interval, same 1 Hz logging,
same fail-safe "N" on stale camera and on stop) - it just publishes to the browser instead of
opening an OpenCV window.
"""
import csv
import importlib
import sys
import threading
import time
from collections import deque
from pathlib import Path

import cv2

import simulator

STATE_NAMES = {"0": "NORMAL", "1": "WARNING", "2": "DROWSY", "3": "DISTRACTED", "N": "UNKNOWN"}
SEND_INTERVAL = 0.3
CAMERA_STALE_SECONDS = 1.5
HISTORY_HZ = 5.0
MAX_STREAM_WIDTH = 960


def _blank_detect():
    return {
        "state": "N", "reason": "engine stopped", "face_detected": False, "ear": None, "perclos": None,
        "closed_seconds": 0.0, "head_down": False, "calibrated": False,
        "left_eye_ratio": None, "right_eye_ratio": None,
        "left_eye_state": "UNKNOWN", "right_eye_state": "UNKNOWN",
        "left_p_closed": None, "right_p_closed": None,
        "cnn_left_p_closed": None, "cnn_right_p_closed": None,
        "yolo_score": None, "ear_score": None, "closed_score": None,
        "yawn_detected": False, "yawn_count": 0, "mar": None,
    }


def _blank_tel():
    return {"bpm": None, "ir_value": None, "pitch_deg": None, "roll_deg": None,
            "heart_valid": False, "mpu_valid": False, "serial_connected": False}


def make_logger(path: Path):
    """A DataLogger (from the project's logger.py) that writes to `path` instead of config.LOG_FILE."""
    import logger as project_logger
    dl = project_logger.DataLogger.__new__(project_logger.DataLogger)
    dl.path = Path(path)
    dl.path.parent.mkdir(parents=True, exist_ok=True)
    dl.file = dl.path.open("a", newline="", encoding="utf-8-sig")
    dl.writer = csv.DictWriter(dl.file, fieldnames=project_logger.FIELDS)
    if dl.file.tell() == 0:
        dl.writer.writeheader()
    return dl


class Engine:
    def __init__(self, root: Path, store):
        self.root = Path(root)
        self.store = store
        self.lock = threading.RLock()
        self.cond = threading.Condition()
        self.thread = None
        self.stop_evt = threading.Event()
        self.mode = "idle"
        self.source_label = "-"
        self.error = None
        self.started_at = None
        self.fps = 0.0
        self.frame_id = 0
        self.jpeg = None
        self.crops = {"L": None, "R": None}
        self.detect = _blank_detect()
        self.tel = _blank_tel()
        self.camera = {"connected": False, "age": None, "calibrating": False}
        self.car = {"enabled": True, "transport": "-", "target": "-", "last_sent": None, "last_sent_at": None, "error": None}
        self.logging_enabled = True
        self.log_path = None
        self.models = {"yolo": False, "cnn": False}
        self.history = deque(maxlen=int(HISTORY_HZ * 60 * 30))
        self.events = deque(maxlen=200)
        self.cmds = deque()
        self.label_counts = {"open": 0, "closed": 0}
        self.run_id = time.strftime("%Y%m%d%H%M%S")
        self.car_link = None
        self._reset_session()

    # ------------------------------------------------------------------ session
    def _reset_session(self):
        self.session = {"started": None, "seconds": {"0": 0.0, "1": 0.0, "2": 0.0, "3": 0.0, "N": 0.0},
                        "warnings": 0, "drowsy_events": 0, "yawns": 0, "max_closed": 0.0,
                        "frames": 0, "rows_logged": 0}
        self._perclos = deque()
        self._last_state = None
        self._last_tick = None

    def _track(self, detect, now):
        s = self.session
        dt = 0.0 if self._last_tick is None else min(1.0, now - self._last_tick)
        self._last_tick = now
        st = detect["state"]
        s["seconds"][st] = s["seconds"].get(st, 0.0) + dt
        s["frames"] += 1
        s["max_closed"] = max(s["max_closed"], detect["closed_seconds"])
        s["yawns"] = max(s["yawns"], detect["yawn_count"])
        if st != self._last_state:
            if self._last_state is not None or st != "N":
                self.events.appendleft({"t": time.time(), "from": self._last_state, "to": st,
                                        "reason": detect["reason"], "closed": round(detect["closed_seconds"], 2)})
            if st == "1" and self._last_state != "1":
                s["warnings"] += 1
            if st == "2":
                s["drowsy_events"] += 1
            self._last_state = st

    def _perclos_update(self, detect, now, window, min_cov):
        score = detect["closed_score"]
        if detect["face_detected"] and score is not None:
            self._perclos.append((now, score >= 0.5))
        while self._perclos and now - self._perclos[0][0] > window:
            self._perclos.popleft()
        if len(self._perclos) < 5 or now - self._perclos[0][0] < min_cov:
            return None
        closed = total = 0.0
        pts = list(self._perclos)
        for (t0, c0), (t1, _) in zip(pts, pts[1:]):
            d = min(t1 - t0, 1.0)
            total += d
            closed += d if c0 else 0.0
        return None if total <= 0 else 100.0 * closed / total

    # ------------------------------------------------------------------ public API
    def running(self):
        return self.thread is not None and self.thread.is_alive()

    def start(self, mode, source=None, log=True):
        if self.running():
            return False, "already running"
        self.stop_evt.clear()
        self.mode = mode
        self.error = None
        self.logging_enabled = bool(log)
        self.history.clear()
        self.events.clear()
        self._reset_session()
        self.session["started"] = time.time()
        self.started_at = time.time()
        self.detect = _blank_detect()
        self.tel = _blank_tel()
        self.camera = {"connected": False, "age": None, "calibrating": mode == "live"}
        self.source_label = "demo" if mode == "demo" else (source or "esp32")
        target = self._run_demo if mode == "demo" else self._run_live
        self.thread = threading.Thread(target=target, args=(source,), daemon=True, name="dg-engine")
        self.thread.start()
        return True, "started"

    def stop(self):
        if not self.running():
            return False
        self.stop_evt.set()
        self.thread.join(timeout=6.0)
        return True

    def command(self, name):
        self.cmds.append(name)

    def snapshot(self):
        now = time.time()
        with self.lock:
            tel = dict(self.tel)
            return {
                "t": now,
                "engine": {"running": self.running(), "mode": self.mode if self.running() else "idle",
                           "source": self.source_label, "fps": round(self.fps, 1), "error": self.error,
                           "uptime": (now - self.started_at) if (self.started_at and self.running()) else 0,
                           "models": self.models, "logging": self.logging_enabled,
                           "log_file": str(self.log_path) if self.log_path else None},
                "camera": dict(self.camera),
                "car": dict(self.car),
                "telemetry": tel,
                "detect": dict(self.detect),
                "thresholds": {"warning": self._thr("WARNING_SECONDS"), "drowsy": self._thr("DROWSY_SECONDS")},
                "session": {**self.session, "seconds": dict(self.session["seconds"])},
                "events": list(self.events)[:30],
                "labels": dict(self.label_counts),
            }

    def _thr(self, key):
        return self.store.effective_detect()[key]

    def history_series(self, seconds=120):
        cutoff = time.time() - seconds
        pts = [h for h in list(self.history) if h[0] >= cutoff]
        return {"t": [round(p[0], 2) for p in pts], "score": [p[1] for p in pts], "ear": [p[2] for p in pts],
                "state": [p[3] for p in pts], "bpm": [p[4] for p in pts], "perclos": [p[5] for p in pts]}

    def wait_frame(self, last_id, timeout=1.0):
        with self.cond:
            if self.frame_id == last_id:
                self.cond.wait(timeout)
            return self.frame_id, self.jpeg

    def car_send(self, state):
        """Manual command from the dashboard (used for bench tests)."""
        if state not in ("0", "1", "2", "3", "N"):
            return False, "invalid state"
        try:
            self._ensure_car()
            self.car_link.send(state)
            self._car_sent(state)
            return True, "sent"
        except Exception as exc:  # noqa: BLE001
            self.car["error"] = str(exc)
            return False, str(exc)

    def set_car_enabled(self, value):
        self.car["enabled"] = bool(value)

    # ------------------------------------------------------------------ internals
    def _ensure_car(self):
        if self.car_link is None:
            for name in ("config", "car_link"):
                if name in sys.modules:
                    importlib.reload(sys.modules[name])
            import car_link
            self.car_link = car_link.CarLink()
            cfg = self.store.read_config()
            self.car["transport"] = car_link.TRANSPORT
            self.car["target"] = f"{cfg.get('ESP_IP')}:{cfg.get('ESP_PORT')}"

    def _car_sent(self, state):
        self.car["last_sent"] = state
        self.car["last_sent_at"] = time.time()
        self.car["error"] = None

    def _publish_frame(self, view):
        h, w = view.shape[:2]
        if w > MAX_STREAM_WIDTH:
            view = cv2.resize(view, (MAX_STREAM_WIDTH, int(h * MAX_STREAM_WIDTH / w)), interpolation=cv2.INTER_AREA)
        ok, buf = cv2.imencode(".jpg", view, [cv2.IMWRITE_JPEG_QUALITY, 82])
        if ok:
            with self.cond:
                self.jpeg = buf.tobytes()
                self.frame_id += 1
                self.cond.notify_all()

    def _set_crops(self, left, right):
        for side, img in (("L", left), ("R", right)):
            if img is None:
                self.crops[side] = None
                continue
            ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 85])
            self.crops[side] = buf.tobytes() if ok else None

    def _push(self, detect, tel, now_wall, fps):
        cfg = self.store.read_config()
        window = float(cfg.get("PERCLOS_WINDOW_SECONDS") or 60.0)
        min_cov = float(cfg.get("MIN_PERCLOS_COVERAGE_SECONDS") or 10.0)
        detect["perclos"] = self._perclos_update(detect, now_wall, window, min_cov)
        with self.lock:
            self.detect = detect
            self.tel = tel
            self.fps = fps
            self._track(detect, now_wall)
        if not self.history or now_wall - self.history[-1][0] >= 1.0 / HISTORY_HZ:
            self.history.append((now_wall, detect["closed_score"], detect["ear"], detect["state"],
                                 tel["bpm"], detect["perclos"]))

    def _log_row(self, writer, detect, tel, now_wall, status):
        writer.write({
            "timestamp": now_wall, "state": detect["state"], "ear": detect["ear"], "perclos": detect["perclos"],
            "closed_seconds": detect["closed_seconds"], "head_down": detect["head_down"],
            "face_detected": detect["face_detected"], "calibrated": detect["calibrated"],
            "left_eye_ratio": detect["left_eye_ratio"], "right_eye_ratio": detect["right_eye_ratio"],
            "left_eye_state": detect["left_eye_state"], "right_eye_state": detect["right_eye_state"],
            "bpm": tel["bpm"], "ir_value": tel["ir_value"], "pitch_deg": tel["pitch_deg"], "roll_deg": tel["roll_deg"],
            "heart_valid": tel["heart_valid"], "mpu_valid": tel["mpu_valid"], "telemetry_status": status,
        })
        self.session["rows_logged"] += 1

    def _save_label(self, detector, cls):
        """Save the current eye crops as labelled training data (read by test_Auto.py / train_esp)."""
        left, right = detector.debug_crops
        folder = self.root / "debug_crops" / "labeled" / cls
        folder.mkdir(parents=True, exist_ok=True)
        saved = 0
        for side, img in (("L", left), ("R", right)):
            if img is None:
                continue
            n = self.label_counts[cls] + 1
            cv2.imwrite(str(folder / f"{self.run_id}_{side}_{n:05d}.png"), img)
            saved += 1
        if saved:
            self.label_counts[cls] += 1

    # ------------------------------------------------------------------ demo loop
    def _run_demo(self, _source):
        logger = None
        try:
            eff = self.store.effective_detect()
            sim = simulator.Sim(eff["WARNING_SECONDS"], eff["DROWSY_SECONDS"])
            self.models = {"yolo": False, "cnn": False}
            self.car.update({"transport": "disabled in demo", "target": "-"})
            if self.logging_enabled:
                self.log_path = Path("data/demo_session.csv")
                logger = make_logger(self.root / self.log_path)
            t0 = time.monotonic()
            last_log = 0.0
            prev = time.time()
            self.camera = {"connected": True, "age": 0.0, "calibrating": False}
            while not self.stop_evt.is_set():
                self._drain_cmds_demo()
                t = time.monotonic() - t0
                detect, tel = sim.step(t)
                now_wall = time.time()
                fps = 1.0 / max(now_wall - prev, 1e-4)
                prev = now_wall
                self._push(detect, tel, now_wall, fps * 0.2 + self.fps * 0.8 if self.fps else fps)
                frame = simulator.draw_frame(detect, tel, t)
                self._publish_frame(frame)
                self._set_crops(*simulator.eye_crops(frame, detect, t=t))
                if logger and now_wall - last_log >= 1.0:
                    self._log_row(logger, detect, tel, now_wall, "demo_simulated")
                    last_log = now_wall
                self.stop_evt.wait(1 / 20)
        except Exception as exc:  # noqa: BLE001
            self.error = f"{type(exc).__name__}: {exc}"
        finally:
            if logger:
                try:
                    logger.close()
                except Exception:  # noqa: BLE001
                    pass
            self.fps = 0.0

    def _drain_cmds_demo(self):
        while self.cmds:
            self.cmds.popleft()

    # ------------------------------------------------------------------ live loop (mirrors main.py)
    def _run_live(self, source):
        car = detector = logger = telemetry = camera = None
        try:
            for name in ("config", "car_link", "telemetry_reader", "logger", "main"):
                if name in sys.modules:
                    importlib.reload(sys.modules[name])
            try:
                import detector as det_mod
                import main as main_mod
                from car_link import CarLink
                from telemetry_reader import TelemetryReader
                import config
            except Exception as exc:  # noqa: BLE001
                self.error = (f"{type(exc).__name__}: {exc}. Install the missing packages "
                              f"(see requirements_dashboard.txt) or use Demo mode.")
                return
            self.store.apply_to_detector(det_mod)
            try:
                detector = det_mod.VisionDetector()
            except Exception as exc:  # noqa: BLE001
                self.error = f"{type(exc).__name__}: {exc}"
                return
            self.models = {"yolo": True, "cnn": True}

            car = CarLink()
            self.car_link = car
            import car_link as cl_mod
            self.car.update({"transport": cl_mod.TRANSPORT, "target": f"{config.ESP_IP}:{config.ESP_PORT}"})

            log_path = Path(config.LOG_FILE)
            self.log_path = log_path
            if self.logging_enabled:
                import logger as logger_mod
                logger = logger_mod.DataLogger()

            telemetry = TelemetryReader()
            telemetry.start()

            src = source or "esp32"
            if str(src).startswith("webcam"):
                idx = int(str(src).split(":")[1]) if ":" in str(src) else 0
                camera = main_mod.LatestFrame(idx)
                self.source_label = f"webcam {idx}"
            else:
                camera = main_mod.LatestFrame(config.CAMERA_URL)
                self.source_label = config.CAMERA_URL
            time.sleep(0.8)

            last_log = 0.0
            last_sent = None
            last_send_time = 0.0
            prev = time.time()
            fps = 0.0
            result = {}
            last_warn_print = 0.0

            def send(state, now_mono):
                nonlocal last_sent, last_send_time
                if not self.car["enabled"]:
                    return
                try:
                    car.send(state)
                    last_sent = state
                    last_send_time = now_mono
                    self._car_sent(state)
                except Exception as exc:  # noqa: BLE001
                    self.car["error"] = str(exc)

            def tel_snapshot():
                snap = telemetry.snapshot()
                alive = bool(telemetry.port is not None and telemetry.thread and telemetry.thread.is_alive())
                got = snap.get("received_at")
                fresh = bool(got and time.time() - got < 3.0)
                # UDP: "connected" means packets are actually arriving; serial: the port is open
                snap["serial_connected"] = fresh if getattr(telemetry, "mode", "serial") == "udp" else alive
                snap["tel_listening"] = alive
                snap["tel_mode"] = getattr(telemetry, "mode", "serial")
                snap["tel_error"] = getattr(telemetry, "error", None)
                snap["tel_packets"] = getattr(telemetry, "packets", 0)
                return snap

            while not self.stop_evt.is_set():
                frame, age = camera.read()
                now_mono = time.monotonic()
                now_wall = time.time()
                self.camera = {"connected": age < CAMERA_STALE_SECONDS, "age": round(age, 2),
                               "calibrating": len(detector.ear_history) < 20}

                # commands from the UI
                while self.cmds:
                    c = self.cmds.popleft()
                    if c == "recalibrate":
                        detector.recalibrate()
                    elif c in ("label_open", "label_closed"):
                        self._save_label(detector, c.split("_")[1])
                    elif c == "save_crops":
                        try:
                            main_mod.save_debug_crops(detector, result or {})
                        except Exception as exc:  # noqa: BLE001
                            self.error = f"save crops: {exc}"

                if frame is None:
                    if age > CAMERA_STALE_SECONDS:
                        if now_mono - last_send_time >= SEND_INTERVAL:
                            send("N", now_mono)
                        d = _blank_detect()
                        d["reason"] = "no camera frame"
                        self._push(d, tel_snapshot(), now_wall, 0.0)
                        if logger and now_wall - last_log >= 1.0:
                            logger.write({"timestamp": now_wall, "state": "N", "telemetry_status": "camera_unavailable"})
                            self.session["rows_logged"] += 1
                            last_log = now_wall
                    time.sleep(0.01)
                    continue

                frame = cv2.flip(frame, 1)
                view, result = detector.process(frame, now_mono)
                state = result["state"]

                if state != last_sent or now_mono - last_send_time >= SEND_INTERVAL:
                    send(state, now_mono)

                cur = time.time()
                fps = 0.85 * fps + 0.15 * (1.0 / max(cur - prev, 1e-4)) if fps else 1.0 / max(cur - prev, 1e-4)
                prev = cur

                detect = _blank_detect()
                detect.update({k: result.get(k, detect[k]) for k in detect})
                detect["calibrated"] = not self.camera["calibrating"]
                tel = tel_snapshot()
                self._push(detect, tel, now_wall, fps)

                if logger and now_wall - last_log >= 1.0:
                    status = "camera_plus_sensors" if (tel["heart_valid"] or tel["mpu_valid"]) else "camera_only"
                    self._log_row(logger, detect, tel, now_wall, status)
                    last_log = now_wall

                self._publish_frame(view)
                left, right = detector.debug_crops
                self._set_crops(left, right)
        except Exception as exc:  # noqa: BLE001
            self.error = f"{type(exc).__name__}: {exc}"
        finally:
            # fail-safe, same as main.py
            if car is not None:
                try:
                    car.send("N")
                    self._car_sent("N")
                    car.close()
                except Exception:  # noqa: BLE001
                    pass
            self.car_link = None
            for obj, fn in ((telemetry, "close"), (camera, "close"), (detector, "close"), (logger, "close")):
                if obj is not None:
                    try:
                        getattr(obj, fn)()
                    except Exception:  # noqa: BLE001
                        pass
            self.fps = 0.0
            self.camera = {"connected": False, "age": None, "calibrating": False}

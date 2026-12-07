"""DrowsyGuard dashboard server.

    python dashboard/server.py            -> http://127.0.0.1:5000
    python dashboard/server.py --port 8080 --host 0.0.0.0

Runs next to the existing project and never modifies the original scripts.
"""
import argparse
import csv
import io
import os
import platform
import sys
import time
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)  # config.py uses paths relative to the project folder

import cv2  # noqa: E402
import numpy as np  # noqa: E402
from flask import Flask, Response, abort, jsonify, request, send_file, send_from_directory  # noqa: E402

from engine import Engine  # noqa: E402
from jobs import JobManager  # noqa: E402
from modelkit import IMG_EXT, ModelKit  # noqa: E402
from settings_store import SettingsStore  # noqa: E402

app = Flask(__name__, static_folder=str(HERE / "static"), static_url_path="/static")
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024 * 1024

store = SettingsStore(ROOT)
engine = Engine(ROOT, store)
kit = ModelKit(ROOT)
jobs = JobManager()

TOOLS = {
    "check_data": ("Check_data.py", "Dataset check"),
    "prepare_dataset": ("parpare_dataset.py", "Prepare dataset"),
    "train_yolo": ("train_yolo.py", "Train YOLO eye classifier"),
    "train_esp": ("test_Auto.py", "Fine-tune YOLO on ESP32 crops"),
}
DOC_FILES = [
    "START_HERE_EN.txt", "START_HERE_AR.txt", "START_HERE.txt", "CAMERA_CALIBRATION_GUIDE.txt",
    "SENSOR_INTEGRATION_EN.txt", "DATA_COLUMNS_AR.txt", "EYE_DISPLAY_UPDATE.txt",
    "auto_test_report.txt", "eye_pipeline_report.txt",
]
FIRMWARE = {"ESP32_Cam.ino": "Hardware_Code/ESP32_Cam.ino", "Car_Uno.ino": "Hardware_Code/Car_Uno.ino",
            "Remote_Nano.ino": "Hardware_Code/Remote_Nano.ino",
                    "Remote_Nano_WiFiTEL.ino (new)": "Hardware_Code/Remote_Nano_WiFiTEL/Remote_Nano_WiFiTEL.ino",
    "ESP32_Cam_TEL.ino (new)": "Hardware_Code/ESP32_Cam_TEL.ino"}
DATASET_ROOTS = {
    "test_eyes": ("test_eyes", ("open", "closed")),
    "DrowsyGuard_data": ("DrowsyGuard_data", None),
    "esp_dataset": ("esp_dataset", None),
    "labeled_crops": ("debug_crops/labeled", ("open", "closed")),
}


def read_text(path):
    return Path(path).read_text(encoding="utf-8-sig", errors="replace")


def ok(**kw):
    return jsonify({"ok": True, **kw})


def fail(msg, code=400):
    return jsonify({"ok": False, "error": str(msg)}), code


# ------------------------------------------------------------------ pages
@app.route("/")
def index():
    return send_from_directory(app.static_folder, "index.html")


# ------------------------------------------------------------------ live engine
@app.route("/api/status")
def api_status():
    return jsonify(engine.snapshot())


@app.route("/api/history")
def api_history():
    return jsonify(engine.history_series(float(request.args.get("seconds", 120))))


@app.route("/api/engine", methods=["POST"])
def api_engine():
    body = request.get_json(silent=True) or {}
    action = body.get("action")
    if action == "start":
        mode = body.get("mode", "demo")
        if mode not in ("live", "demo"):
            return fail("mode must be live or demo")
        started, msg = engine.start(mode, body.get("source"), body.get("log", True))
        return ok(started=started, message=msg) if started else fail(msg, 409)
    if action == "stop":
        engine.stop()
        return ok()
    return fail("unknown action")


@app.route("/api/engine/command", methods=["POST"])
def api_engine_command():
    name = (request.get_json(silent=True) or {}).get("name")
    if name not in ("recalibrate", "save_crops", "label_open", "label_closed"):
        return fail("unknown command")
    engine.command(name)
    return ok()


@app.route("/api/car/send", methods=["POST"])
def api_car_send():
    body = request.get_json(silent=True) or {}
    done, msg = engine.car_send(str(body.get("state", "")))
    return ok(message=msg) if done else fail(msg, 502)


@app.route("/api/car/enable", methods=["POST"])
def api_car_enable():
    engine.set_car_enabled((request.get_json(silent=True) or {}).get("enabled", True))
    return ok()


@app.route("/video.mjpg")
def video():
    def gen():
        last = -1
        while True:
            last, frame = engine.wait_frame(last, 1.0)
            if frame is None:
                time.sleep(0.2)
                continue
            yield b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: " + str(len(frame)).encode() + b"\r\n\r\n" + frame + b"\r\n"

    return Response(gen(), mimetype="multipart/x-mixed-replace; boundary=frame",
                    headers={"Cache-Control": "no-store"})


@app.route("/api/crop/<side>.jpg")
def api_crop(side):
    data = engine.crops.get(side.upper())
    if not data:
        abort(404)
    return Response(data, mimetype="image/jpeg", headers={"Cache-Control": "no-store"})


@app.route("/api/snapshot.jpg")
def api_snapshot():
    if not engine.jpeg:
        abort(404)
    return Response(engine.jpeg, mimetype="image/jpeg",
                    headers={"Content-Disposition": f"attachment; filename=drowsyguard_{int(time.time())}.jpg"})


# ------------------------------------------------------------------ system / settings
@app.route("/api/system")
def api_system():
    ports = []
    try:
        from serial.tools import list_ports
        ports = [{"device": p.device, "desc": p.description} for p in list_ports.comports()]
    except Exception:  # noqa: BLE001
        pass
    gpu = None
    try:
        import importlib.util
        if importlib.util.find_spec("torch"):
            import torch
            gpu = torch.cuda.get_device_name(0) if torch.cuda.is_available() else False
    except Exception:  # noqa: BLE001
        pass
    return jsonify({"python": platform.python_version(), "platform": platform.platform(), "root": str(ROOT),
                    "info": kit.info(), "ports": ports, "gpu": gpu})


@app.route("/api/settings", methods=["GET", "POST"])
def api_settings():
    if request.method == "GET":
        return jsonify(store.schema())
    body = request.get_json(silent=True) or {}
    try:
        applied = store.write_config(body.get("config", {})) if body.get("config") else []
        store.write_overrides(body.get("detect", {})) if body.get("detect") else None
    except (ValueError, TypeError) as exc:
        return fail(exc)
    if body.get("detect") and engine.running() and engine.mode == "live":
        try:
            import detector
            store.apply_to_detector(detector)
        except Exception:  # noqa: BLE001
            pass
    return ok(applied=applied)


@app.route("/api/settings/reset", methods=["POST"])
def api_settings_reset():
    store.reset_overrides()
    return ok()


# ------------------------------------------------------------------ data / logs
def _data_dir():
    return ROOT / "data"


def _resolve_log(name):
    d = _data_dir()
    if not name:
        cfg = store.read_config().get("LOG_FILE") or "data/drowsyguard_integrated_v3.csv"
        p = ROOT / cfg
        return p
    p = (d / Path(name).name)
    return p


def _parse_ts(s):
    for fmt in ("%Y-%m-%d %H:%M:%S.%f", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S.%f", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(s.strip(), fmt)
        except (ValueError, AttributeError):
            continue
    return None


def _load_rows(file, start, end, state):
    path = _resolve_log(file)
    if not path.exists():
        return path, None, []
    with path.open("r", newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        fields = reader.fieldnames or []
        rows = list(reader)
    t0, t1 = _parse_ts(start) if start else None, _parse_ts(end) if end else None
    out = []
    for r in rows:
        dt = _parse_ts(r.get("timestamp", ""))
        if dt is None:
            continue
        if (t0 and dt < t0) or (t1 and dt > t1):
            continue
        if state and r.get("driver_state") != state:
            continue
        out.append(r)
    return path, fields, out


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


@app.route("/api/logs/files")
def api_log_files():
    default = _resolve_log(None)
    files = []
    if _data_dir().exists():
        for p in sorted(_data_dir().glob("*.csv"), key=lambda x: x.stat().st_mtime, reverse=True):
            files.append({"name": p.name, "size": p.stat().st_size, "modified": p.stat().st_mtime,
                          "default": p.resolve() == default.resolve()})
    return jsonify({"files": files, "default": default.name})


@app.route("/api/logs")
def api_logs():
    a = request.args
    path, fields, rows = _load_rows(a.get("file"), a.get("start"), a.get("end"), a.get("state"))
    if fields is None:
        return jsonify({"exists": False, "file": path.name, "rows": [], "total": 0, "summary": None, "series": None})
    offset, limit = int(a.get("offset", 0)), min(int(a.get("limit", 200)), 1000)
    total = len(rows)
    counts = {"0": 0, "1": 0, "2": 0, "3": 0, "N": 0}
    ear, bpm, perclos, pitch = [], [], [], []
    for r in rows:
        counts[r.get("driver_state", "N")] = counts.get(r.get("driver_state", "N"), 0) + 1
        for lst, key in ((ear, "EAR"), (bpm, "heart_rate_BPM"), (perclos, "PERCLOS_percent"), (pitch, "pitch_deg")):
            v = _num(r.get(key))
            if v is not None:
                lst.append(v)

    def avg(x):
        return sum(x) / len(x) if x else None

    summary = {"total": total, "counts": counts, "avg_ear": avg(ear), "avg_bpm": avg(bpm),
               "min_bpm": min(bpm) if bpm else None, "max_bpm": max(bpm) if bpm else None,
               "avg_perclos": avg(perclos), "first": rows[0]["timestamp"] if rows else None,
               "last": rows[-1]["timestamp"] if rows else None,
               "with_sensors": sum(1 for r in rows if r.get("data_source") == "camera_plus_sensors"),
               "source_demo": any(r.get("data_source") == "demo_simulated" for r in rows[:5])}
    step = max(1, total // 600)
    sampled = rows[::step]
    series = {"t": [r["timestamp"][:19] for r in sampled], "state": [r.get("driver_state") for r in sampled],
              "ear": [_num(r.get("EAR")) for r in sampled], "bpm": [_num(r.get("heart_rate_BPM")) for r in sampled],
              "perclos": [_num(r.get("PERCLOS_percent")) for r in sampled],
              "closure": [_num(r.get("eye_closure_duration_sec")) for r in sampled],
              "pitch": [_num(r.get("pitch_deg")) for r in sampled], "roll": [_num(r.get("roll_deg")) for r in sampled]}
    return jsonify({"exists": True, "file": path.name, "fields": fields, "rows": rows[offset:offset + limit],
                    "total": total, "summary": summary, "series": series})


@app.route("/api/logs/export.csv")
def api_logs_export():
    a = request.args
    path, fields, rows = _load_rows(a.get("file"), a.get("start"), a.get("end"), a.get("state"))
    if fields is None:
        abort(404)
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=fields)
    w.writeheader()
    w.writerows(rows)
    data = ("﻿" + buf.getvalue()).encode("utf-8")
    return Response(data, mimetype="text/csv", headers={
        "Content-Disposition": f"attachment; filename=drowsyguard_{path.stem}_filtered.csv"})


@app.route("/api/logs/delete", methods=["POST"])
def api_logs_delete():
    name = (request.get_json(silent=True) or {}).get("file")
    p = _data_dir() / Path(name or "").name
    if not name or p.suffix != ".csv" or not p.exists():
        return fail("file not found", 404)
    if engine.running() and engine.log_path and Path(engine.log_path).name == p.name:
        return fail("this file is being written right now", 409)
    p.unlink()
    return ok()


# ------------------------------------------------------------------ model lab / datasets
def _safe_under(base: Path, *parts):
    p = base.joinpath(*parts).resolve()
    if base.resolve() not in p.parents and p != base.resolve():
        abort(403)
    return p


@app.route("/api/models")
def api_models():
    return jsonify(kit.info())


@app.route("/api/models/predict", methods=["POST"])
def api_predict():
    f = request.files.get("image")
    if not f:
        return fail("no image uploaded")
    img = cv2.imdecode(np.frombuffer(f.read(), np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        return fail("could not read this image")
    try:
        return ok(result=kit.predict_image(img))
    except Exception as exc:  # noqa: BLE001
        return fail(f"{type(exc).__name__}: {exc}", 500)


@app.route("/api/models/predict_sample", methods=["POST"])
def api_predict_sample():
    b = request.get_json(silent=True) or {}
    spec = DATASET_ROOTS.get(b.get("root"))
    if not spec:
        return fail("unknown dataset")
    p = _safe_under(ROOT / spec[0], b.get("cls", ""), b.get("name", ""))
    img = cv2.imread(str(p))
    if img is None:
        return fail("could not read this image")
    try:
        return ok(result=kit.predict_image(img))
    except Exception as exc:  # noqa: BLE001
        return fail(f"{type(exc).__name__}: {exc}", 500)


@app.route("/api/models/benchmark", methods=["POST"])
def api_benchmark():
    b = request.get_json(silent=True) or {}
    spec = DATASET_ROOTS.get(b.get("root", "test_eyes"))
    if not spec or spec[1] is None:
        return fail("choose a folder that contains open/ and closed/")
    folder = ROOT / spec[0]
    if not folder.is_dir():
        return fail(f"folder not found: {spec[0]}", 404)
    if jobs.running("benchmark"):
        return fail("a benchmark is already running", 409)
    limit = max(10, min(int(b.get("per_class", 300)), 2000))
    job = jobs.run_thread("benchmark", "Model benchmark", lambda j: kit.benchmark(j, folder, limit))
    return ok(job=job.id)


@app.route("/api/reports")
def api_reports():
    out = {}
    for name in ("auto_test_report.txt", "eye_pipeline_report.txt"):
        p = ROOT / name
        if p.exists():
            out[name] = read_text(p)
    return jsonify(out)


@app.route("/api/datasets")
def api_datasets():
    out = {}
    for key, (rel, classes) in DATASET_ROOTS.items():
        base = ROOT / rel
        if not base.is_dir():
            continue
        entry = {"path": rel, "splits": {}}
        if classes:
            entry["splits"]["all"] = {c: sum(1 for p in (base / c).glob("*") if p.suffix.lower() in IMG_EXT)
                                      for c in classes if (base / c).is_dir()}
        else:
            for split in ("train", "val", "test"):
                if (base / split).is_dir():
                    entry["splits"][split] = {c: sum(1 for p in (base / split / c).glob("*") if p.suffix.lower() in IMG_EXT)
                                              for c in ("open", "closed") if (base / split / c).is_dir()}
        out[key] = entry
    return jsonify(out)


@app.route("/api/samples")
def api_samples():
    root = request.args.get("root", "test_eyes")
    spec = DATASET_ROOTS.get(root)
    if not spec:
        return fail("unknown dataset")
    n = min(int(request.args.get("n", 24)), 80)
    out = {}
    for cls in ("open", "closed"):
        d = ROOT / spec[0] / cls
        files = sorted(p.name for p in d.iterdir() if p.suffix.lower() in IMG_EXT)[:n] if d.is_dir() else []
        out[cls] = files
    return jsonify(out)


@app.route("/api/img/<root>/<cls>/<name>")
def api_img(root, cls, name):
    spec = DATASET_ROOTS.get(root)
    if not spec or cls not in ("open", "closed"):
        abort(404)
    p = _safe_under(ROOT / spec[0], cls, name)
    if not p.is_file() or p.suffix.lower() not in IMG_EXT:
        abort(404)
    return send_file(p, max_age=3600)


@app.route("/api/ref_image")
def api_ref_image():
    p = ROOT / "image.png"
    if not p.exists():
        abort(404)
    return send_file(p, max_age=3600)


# ------------------------------------------------------------------ tools (training etc.)
@app.route("/api/tools")
def api_tools():
    items = []
    for key, (script, title) in TOOLS.items():
        items.append({"key": key, "script": script, "title": title, "exists": (ROOT / script).exists()})
    return jsonify({"tools": items})


@app.route("/api/tools/run", methods=["POST"])
def api_tools_run():
    key = (request.get_json(silent=True) or {}).get("tool")
    if key not in TOOLS:
        return fail("unknown tool")
    script, title = TOOLS[key]
    if not (ROOT / script).exists():
        return fail(f"{script} not found", 404)
    if jobs.running("tool"):
        return fail("another tool is still running", 409)
    job = jobs.run_script("tool", title, ROOT / script, ROOT)
    return ok(job=job.id)


@app.route("/api/jobs/<jid>")
def api_job(jid):
    job = jobs.get(jid)
    if not job:
        return fail("job not found", 404)
    return jsonify(job.to_dict(int(request.args.get("since", 0))))


@app.route("/api/jobs/<jid>/stop", methods=["POST"])
def api_job_stop(jid):
    return ok(stopped=jobs.stop(jid))


# ------------------------------------------------------------------ docs / firmware
@app.route("/api/docs")
def api_docs():
    docs = []
    for name in DOC_FILES:
        p = ROOT / name
        if p.exists():
            docs.append({"name": name, "text": read_text(p)})
    return jsonify({"docs": docs})


@app.route("/api/firmware")
def api_firmware():
    out = []
    for name, rel in FIRMWARE.items():
        p = ROOT / rel
        if p.exists():
            text = read_text(p)
            out.append({"name": name, "lines": text.count("\n") + 1, "text": text})
    return jsonify({"files": out})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=5000)
    args = ap.parse_args()
    print(f"\n  DrowsyGuard dashboard -> http://{args.host}:{args.port}\n")
    try:
        app.run(host=args.host, port=args.port, threaded=True, debug=False)
    finally:
        engine.stop()


if __name__ == "__main__":
    main()

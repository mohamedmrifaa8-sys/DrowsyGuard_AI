"""Model Lab backend: loads the project's YOLO (models/best.pt) and CNN (models/best_cnn.keras)
lazily and runs single-image tests and folder benchmarks, using the same conventions as
Test_model_yolo.py / Test_model_cnn.py (YOLO @224, CNN @128 RGB, CNN sigmoid = P(open)).
"""
import importlib.util
import threading
from pathlib import Path

import cv2
import numpy as np

IMG_EXT = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}


def _has(mod):
    try:
        return importlib.util.find_spec(mod) is not None
    except Exception:  # noqa: BLE001
        return False


class ModelKit:
    def __init__(self, root: Path):
        self.root = Path(root)
        self.yolo_path = self.root / "models" / "best.pt"
        self.cnn_path = self.root / "models" / "best_cnn.keras"
        self.yolo = None
        self.cnn = None
        self.open_id = self.closed_id = None
        self.names = {}
        self.cnn_shape = None
        self.lock = threading.Lock()
        self.errors = {}

    # ---------------------------------------------------------------- info
    def libs(self):
        return {m: _has(m) for m in ("cv2", "mediapipe", "ultralytics", "tensorflow", "torch", "serial", "numpy")}

    def info(self):
        def f(p):
            return {"exists": p.is_file(), "size": p.stat().st_size if p.is_file() else 0, "path": str(p.relative_to(self.root))}
        return {
            "yolo": {**f(self.yolo_path), "loaded": self.yolo is not None, "classes": self.names,
                     "error": self.errors.get("yolo"), "task": "classify", "input": "224 x 224"},
            "cnn": {**f(self.cnn_path), "loaded": self.cnn is not None, "input_shape": self.cnn_shape,
                    "error": self.errors.get("cnn"), "input": "128 x 128 RGB"},
            "libs": self.libs(),
        }

    # ---------------------------------------------------------------- loading
    def _load_yolo(self):
        if self.yolo is not None:
            return
        if not self.yolo_path.is_file():
            raise FileNotFoundError(f"Missing {self.yolo_path.name} in models/")
        try:
            from ultralytics import YOLO
        except Exception as exc:  # noqa: BLE001
            raise RuntimeError(f"ultralytics is not installed ({exc})") from exc
        model = YOLO(str(self.yolo_path))
        raw = model.names
        names = ({int(k): str(v).strip().lower() for k, v in raw.items()} if isinstance(raw, dict)
                 else {i: str(v).strip().lower() for i, v in enumerate(raw)})
        norm = {k: v.replace("_", "").replace("-", "").replace(" ", "") for k, v in names.items()}
        self.open_id = next((k for k, v in norm.items() if v == "open"), None)
        self.closed_id = next((k for k, v in norm.items() if v == "closed"), None)
        if self.open_id is None or self.closed_id is None:
            raise RuntimeError(f"Expected classes open/closed, model has {names}")
        self.names = names
        self.yolo = model

    def _load_cnn(self):
        if self.cnn is not None:
            return
        if not self.cnn_path.is_file():
            raise FileNotFoundError(f"Missing {self.cnn_path.name} in models/")
        try:
            import tensorflow as tf
        except Exception as exc:  # noqa: BLE001
            raise RuntimeError(f"tensorflow is not installed ({exc})") from exc
        model = tf.keras.models.load_model(str(self.cnn_path), compile=False)
        self.cnn_shape = list(model.input_shape[1:])
        self.cnn = model

    def ensure(self, which=("yolo", "cnn")):
        with self.lock:
            for name in which:
                try:
                    (self._load_yolo if name == "yolo" else self._load_cnn)()
                    self.errors.pop(name, None)
                except Exception as exc:  # noqa: BLE001
                    self.errors[name] = f"{type(exc).__name__}: {exc}"
        return {n: self.errors.get(n) for n in which}

    # ---------------------------------------------------------------- inference
    def _yolo_p_closed(self, images):
        preds = self.yolo.predict(source=list(images), imgsz=224, verbose=False)
        out = []
        for p in preds:
            probs = p.probs.data.detach().cpu().numpy()
            po, pc = float(probs[self.open_id]), float(probs[self.closed_id])
            tot = po + pc
            out.append(pc / tot if tot > 1e-8 else None)
        return out

    def _cnn_p_open(self, images):
        batch = np.asarray([cv2.resize(cv2.cvtColor(i, cv2.COLOR_BGR2RGB), (128, 128), interpolation=cv2.INTER_AREA)
                            for i in images], dtype=np.float32)
        out = np.asarray(self.cnn.predict(batch, verbose=0)).reshape(-1)
        return [float(np.clip(v, 0, 1)) for v in out]

    def predict_image(self, bgr):
        errs = self.ensure()
        res = {"yolo": None, "cnn": None, "errors": {k: v for k, v in errs.items() if v}}
        if self.yolo is not None:
            pc = self._yolo_p_closed([bgr])[0]
            res["yolo"] = None if pc is None else {"p_closed": pc, "p_open": 1 - pc,
                                                   "label": "closed" if pc >= 0.5 else "open"}
        if self.cnn is not None:
            po = self._cnn_p_open([bgr])[0]
            res["cnn"] = {"p_open": po, "p_closed": 1 - po, "label": "open" if po >= 0.5 else "closed"}
        if res["yolo"] and res["cnn"]:
            res["agree"] = res["yolo"]["label"] == res["cnn"]["label"]
        return res

    # ---------------------------------------------------------------- benchmark
    def benchmark(self, job, folder: Path, per_class=300):
        errs = self.ensure()
        if self.yolo is None and self.cnn is None:
            raise RuntimeError("; ".join(v for v in errs.values() if v) or "no model could be loaded")
        files = {}
        for cls in ("open", "closed"):
            d = folder / cls
            if not d.is_dir():
                raise FileNotFoundError(f"Missing folder: {d}")
            files[cls] = sorted(p for p in d.iterdir() if p.suffix.lower() in IMG_EXT)[:per_class]
            if not files[cls]:
                raise RuntimeError(f"No images in {d}")
        items = [(p, cls) for cls in ("open", "closed") for p in files[cls]]
        total = len(items)
        job.log(f"Benchmark on {total} images ({len(files['open'])} open / {len(files['closed'])} closed)")
        yolo_pc, cnn_po, truth, names = [], [], [], []
        B = 16
        for i in range(0, total, B):
            if job.cancel.is_set():
                break
            chunk = items[i:i + B]
            imgs, keep = [], []
            for p, cls in chunk:
                im = cv2.imread(str(p))
                if im is not None:
                    imgs.append(im)
                    keep.append((p, cls))
            if not imgs:
                continue
            yolo_pc += self._yolo_p_closed(imgs) if self.yolo is not None else [None] * len(imgs)
            cnn_po += self._cnn_p_open(imgs) if self.cnn is not None else [None] * len(imgs)
            truth += [c for _, c in keep]
            names += [p.name for p, _ in keep]
            job.progress = min(0.99, (i + B) / total)
            job.log(f"{min(i + B, total)}/{total}")

        def metrics(pc):
            ok = [(t, p) for t, p in zip(truth, pc) if p is not None]
            if not ok:
                return None
            tp = sum(1 for t, p in ok if t == "closed" and p >= 0.5)
            tn = sum(1 for t, p in ok if t == "open" and p < 0.5)
            fp = sum(1 for t, p in ok if t == "open" and p >= 0.5)
            fn = sum(1 for t, p in ok if t == "closed" and p < 0.5)
            n = len(ok)
            mo = [p for t, p in ok if t == "open"]
            mc = [p for t, p in ok if t == "closed"]
            return {"n": n, "acc": (tp + tn) / n, "tp": tp, "tn": tn, "fp": fp, "fn": fn,
                    "mean_closed_on_open": float(np.mean(mo)) if mo else None,
                    "mean_closed_on_closed": float(np.mean(mc)) if mc else None,
                    "recall_closed": tp / (tp + fn) if tp + fn else None,
                    "precision_closed": tp / (tp + fp) if tp + fp else None}

        out = {"total": len(truth), "open": truth.count("open"), "closed": truth.count("closed"),
               "folder": str(folder.name), "yolo": None, "cnn": None, "cnn_reversed": None, "agreement": None, "wrong": []}
        if self.yolo is not None:
            out["yolo"] = metrics(yolo_pc)
        if self.cnn is not None:
            cnn_pc = [None if v is None else 1 - v for v in cnn_po]
            out["cnn"] = metrics(cnn_pc)
            out["cnn_reversed"] = metrics([None if v is None else v for v in cnn_po])
        if self.yolo is not None and self.cnn is not None:
            pairs = [(a, 1 - b) for a, b in zip(yolo_pc, cnn_po) if a is not None and b is not None]
            out["agreement"] = sum(1 for a, b in pairs if (a >= 0.5) == (b >= 0.5)) / len(pairs) if pairs else None
        wrong = []
        for n, t, yp, cp in zip(names, truth, yolo_pc, cnn_po):
            yw = yp is not None and ((yp >= 0.5) != (t == "closed"))
            cw = cp is not None and (((1 - cp) >= 0.5) != (t == "closed"))
            if yw or cw:
                wrong.append({"name": n, "truth": t, "yolo": yp, "cnn": None if cp is None else 1 - cp})
        out["wrong"] = wrong[:40]
        return out

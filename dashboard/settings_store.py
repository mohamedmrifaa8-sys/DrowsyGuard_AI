"""Settings helpers for the DrowsyGuard dashboard.

* Connection settings live in the project's own config.py - we edit that file in place
  (a config.py.bak backup is written first) so main.py keeps working exactly as before.
* Detection thresholds are constants inside detector.py. We never edit that file; instead the
  dashboard keeps overrides in dashboard/settings.json and applies them to the detector module
  at runtime.
"""
import json
import re
import runpy
from pathlib import Path

CONFIG_FIELDS = [
    # key, type, group
    ("CAMERA_URL", "str", "link"),
    ("ESP_IP", "str", "link"),
    ("ESP_PORT", "int", "link"),
    ("SERIAL_PORT", "str", "link"),
    ("SERIAL_BAUD", "int", "link"),
    ("TELEMETRY_MAX_AGE_SECONDS", "float", "link"),
    ("LOG_FILE", "str", "data"),
    ("PERCLOS_WINDOW_SECONDS", "float", "data"),
    ("MIN_PERCLOS_COVERAGE_SECONDS", "float", "data"),
]

# key, default (taken from detector.py), min, max, step, group
DETECT_FIELDS = [
    ("WARNING_SECONDS", 0.80, 0.2, 5.0, 0.05, "timing"),
    ("DROWSY_SECONDS", 7.0, 1.0, 30.0, 0.5, "timing"),
    ("WARNING_HOLD_SECONDS", 1.0, 0.0, 5.0, 0.1, "timing"),
    ("CLOSE_ON", 0.80, 0.3, 1.0, 0.01, "fusion"),
    ("CLOSE_OFF", 0.55, 0.1, 0.95, 0.01, "fusion"),
    ("WARN_MIN_CONF", 0.75, 0.3, 1.0, 0.01, "fusion"),
    ("STOP_MIN_CONF", 0.85, 0.3, 1.0, 0.01, "fusion"),
    ("YOLO_WEIGHT", 0.60, 0.0, 1.0, 0.05, "fusion"),
    ("CLOSE_WINDOW", 0.60, 0.1, 2.0, 0.05, "fusion"),
    ("OPEN_WINDOW", 0.20, 0.05, 1.0, 0.05, "fusion"),
    ("YAWN_MAR_ON", 0.40, 0.2, 1.0, 0.01, "yawn"),
    ("YAWN_MAR_OFF", 0.20, 0.05, 0.8, 0.01, "yawn"),
    ("YAWN_MIN_SECONDS", 0.75, 0.2, 3.0, 0.05, "yawn"),
]
DETECT_BOOLS = [
    ("USE_EAR", True, "fusion"),
    ("INVERT_LABELS", False, "fusion"),
]


class SettingsStore:
    def __init__(self, root: Path):
        self.root = Path(root)
        self.config_path = self.root / "config.py"
        self.overrides_path = self.root / "dashboard" / "settings.json"

    # ---------- config.py ----------
    def read_config(self):
        try:
            data = runpy.run_path(str(self.config_path))
        except Exception:
            data = {}
        out = {}
        for key, typ, group in CONFIG_FIELDS:
            out[key] = data.get(key)
        return out

    def write_config(self, changes: dict):
        text = self.config_path.read_text(encoding="utf-8")
        types = {k: t for k, t, _ in CONFIG_FIELDS}
        applied = []
        for key, raw in changes.items():
            if key not in types:
                continue
            typ = types[key]
            if typ == "int":
                value = int(float(raw))
            elif typ == "float":
                value = float(raw)
            else:
                value = str(raw).strip()
                if not value:
                    raise ValueError(f"{key} cannot be empty")
            literal = json.dumps(value) if typ == "str" else repr(value)
            pattern = re.compile(rf"^({re.escape(key)}\s*=\s*)(.*?)(\s+#.*)?$", re.M)
            if not pattern.search(text):
                text = text.rstrip("\n") + f"\n{key} = {literal}\n"
            else:
                text = pattern.sub(lambda m: f"{m.group(1)}{literal}{m.group(3) or ''}", text, count=1)
            applied.append(key)
        if applied:
            backup = self.config_path.with_suffix(".py.bak")
            if not backup.exists():
                backup.write_text(self.config_path.read_text(encoding="utf-8"), encoding="utf-8")
            self.config_path.write_text(text, encoding="utf-8")
        return applied

    # ---------- detector overrides ----------
    def read_overrides(self):
        try:
            return json.loads(self.overrides_path.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def write_overrides(self, values: dict):
        current = self.read_overrides()
        meta = {k: (lo, hi) for k, _, lo, hi, _, _ in DETECT_FIELDS}
        bools = {k for k, _, _ in DETECT_BOOLS}
        for key, raw in values.items():
            if key in meta:
                lo, hi = meta[key]
                v = float(raw)
                if not (lo <= v <= hi):
                    raise ValueError(f"{key} must be between {lo} and {hi}")
                current[key] = v
            elif key in bools:
                current[key] = bool(raw)
        self.overrides_path.write_text(json.dumps(current, indent=2), encoding="utf-8")
        return current

    def reset_overrides(self):
        if self.overrides_path.exists():
            self.overrides_path.unlink()

    def effective_detect(self):
        o = self.read_overrides()
        out = {k: o.get(k, d) for k, d, *_ in DETECT_FIELDS}
        out.update({k: o.get(k, d) for k, d, _ in DETECT_BOOLS})
        return out

    def apply_to_detector(self, module):
        for key, value in self.effective_detect().items():
            if hasattr(module, key):
                setattr(module, key, value)

    def schema(self):
        cfg = self.read_config()
        eff = self.effective_detect()
        return {
            "config": [{"key": k, "type": t, "group": g, "value": cfg.get(k)} for k, t, g in CONFIG_FIELDS],
            "detect": [
                {"key": k, "type": "float", "group": g, "value": eff[k], "default": d, "min": lo, "max": hi, "step": st}
                for k, d, lo, hi, st, g in DETECT_FIELDS
            ] + [
                {"key": k, "type": "bool", "group": g, "value": eff[k], "default": d}
                for k, d, g in DETECT_BOOLS
            ],
        }

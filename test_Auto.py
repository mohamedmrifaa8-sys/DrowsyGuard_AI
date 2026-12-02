"""
Fine-tune the YOLO eye classifier on YOUR ESP32-CAM crops.

Reads:   debug_crops/labeled/open and debug_crops/labeled/closed (keys O / K in main.py)
Creates: esp_dataset/ (train/val split) and runs/esp_eyes/weights/best.pt
Does NOT touch models/best.pt. Run from the project folder:

    python train_esp.py

Tip: run auto_test.py 3-4 times first (different head angle / light each time).
Every run adds new crops, so the dataset grows and generalizes better.
"""
import shutil
from collections import defaultdict
from pathlib import Path

from ultralytics import YOLO

BASE = Path(__file__).resolve().parent
SRC = BASE / "debug_crops" / "labeled"   # made with keys O (open) / K (closed) in main.py
DST = BASE / "esp_dataset"
START_MODEL = BASE / "models" / "best.pt"
RUNS = BASE / "runs"
VAL_FRACTION = 0.2


def build_dataset():
    if DST.exists():
        shutil.rmtree(DST)
    counts = {}
    for cls in ("open", "closed"):
        files = sorted((SRC / cls).glob("*.png"))
        if not files:
            raise SystemExit(f"No images in {SRC / cls}. Collect images first with keys O / K in main.py.")
        # group by capture run (file name prefix) and keep the LAST part of every
        # run for validation, so near-identical neighbouring frames don't leak
        groups = defaultdict(list)
        for p in files:
            groups[p.name.split("_")[0]].append(p)
        n_train = n_val = 0
        for _, items in groups.items():
            cut = int(len(items) * (1.0 - VAL_FRACTION))
            for i, p in enumerate(items):
                sub = "train" if i < cut else "val"
                out = DST / sub / cls
                out.mkdir(parents=True, exist_ok=True)
                shutil.copy2(p, out / p.name)
                if sub == "train":
                    n_train += 1
                else:
                    n_val += 1
        counts[cls] = (n_train, n_val)
    for cls, (t, v) in counts.items():
        print(f"{cls:7s} train={t:4d} val={v:4d}")
    return counts


def main():
    if not START_MODEL.is_file():
        raise SystemExit(f"Missing {START_MODEL}")
    build_dataset()

    model = YOLO(str(START_MODEL))
    model.train(
        data=str(DST),
        epochs=30,
        imgsz=224,
        batch=16,
        device="cpu",
        workers=0,           # avoids multiprocessing problems on Windows
        patience=10,
        project=str(RUNS),
        name="esp_eyes",
        exist_ok=True,
    )

    best = getattr(getattr(model, "trainer", None), "best", None)
    if best is None:
        best = RUNS / "esp_eyes" / "weights" / "best.pt"
    print("\nDone.")
    print("New model:", best)
    print("Check 'top1_acc' in the validation lines above (that is accuracy on frames "
          "the model did not train on).")
    print("models/best.pt was NOT changed.")


if __name__ == "__main__":
    main()

from pathlib import Path
import torch
from ultralytics import YOLO

# -------------------- CONFIGURATION --------------------

ROOT = Path(__file__).resolve().parent
DATASET = ROOT / "DrowsyGuard_data"

EPOCHS = 30
IMAGE_SIZE = 224
BATCH_SIZE = 16
DEVICE = 0

PROJECT = ROOT / "runs" / "classify"
RUN_NAME = "DrowsyGuard_Eyes"

EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}

# -------------------- CHECK DATASET --------------------

print("\n========== DATASET CHECK ==========")
print("Dataset:", DATASET)

if not DATASET.is_dir():
    raise FileNotFoundError(f"Dataset not found: {DATASET}")

total_images = 0

for split in ["train", "val", "test"]:
    for cls in ["open", "closed"]:

        folder = DATASET / split / cls

        if not folder.is_dir():
            raise FileNotFoundError(
                f"Missing dataset folder: {folder}"
            )

        count = sum(
            1 for file in folder.iterdir()
            if file.is_file()
            and file.suffix.lower() in EXTENSIONS
        )

        if count == 0:
            raise RuntimeError(f"No images found in: {folder}")

        total_images += count
        print(f"{split}/{cls}: {count:,} images")

print("-----------------------------------")
print("TOTAL IMAGES:", f"{total_images:,}")
print("===================================\n")

# -------------------- CHECK CUDA --------------------

if not torch.cuda.is_available():
    raise RuntimeError(
        "CUDA is unavailable. Training stopped to avoid CPU training."
    )

print("GPU:", torch.cuda.get_device_name(0))
print("PyTorch:", torch.__version__)
print("CUDA:", torch.version.cuda)

# -------------------- LOAD MODEL --------------------

print("\nLoading YOLO11 classification model...")

model = YOLO("yolo11n-cls.pt")

print("Model loaded successfully!")

# -------------------- TRAINING --------------------

print("\nStarting DrowsyGuard training...\n")

results = model.train(
    data=str(DATASET),

    epochs=EPOCHS,
    imgsz=IMAGE_SIZE,
    batch=BATCH_SIZE,
    device=DEVICE,

    # Windows stability
    workers=0,

    # Optimization
    optimizer="AdamW",
    lr0=0.001,
    patience=8,

    # Data augmentation
    auto_augment="randaugment",
    erasing=0.2,

    # Training controls
    amp=True,
    cache=False,
    seed=42,
    deterministic=True,

    # Save checkpoints and plots
    save=True,
    save_period=1,
    plots=True,
    verbose=True,

    project=str(PROJECT),
    name=RUN_NAME,
    exist_ok=True
)

# -------------------- BEST MODEL --------------------

best_path = Path(results.save_dir) / "weights" / "best.pt"
last_path = Path(results.save_dir) / "weights" / "last.pt"

if not best_path.exists():
    raise FileNotFoundError(
        f"Best checkpoint was not created: {best_path}"
    )

print("\n========== TRAINING FINISHED ==========")
print("Best model:", best_path)
print("Last checkpoint:", last_path)

# -------------------- TEST EVALUATION --------------------

print("\nEvaluating on TEST dataset...")

best_model = YOLO(str(best_path))

test_results = best_model.val(
    data=str(DATASET),
    split="test",
    imgsz=IMAGE_SIZE,
    batch=BATCH_SIZE,
    device=DEVICE,
    workers=0,
    plots=True
)

print("\n========== FINAL RESULTS ==========")
print("Best model:", best_path)
print("Test results saved in:", test_results.save_dir)
print("DrowsyGuard training completed!")
import random
import hashlib
import shutil
from pathlib import Path
from PIL import Image

# مكان الداتا الأصلية
SOURCE = Path("DataSet")

# مكان النسخة الجديدة
OUTPUT = Path("DrowsyGuard_data")

COUNTS = {
    "train": 15000,
    "val": 4000,
    "test": 1600
}

CLASSES = ["open", "closed"]
random.seed(42)

# فحص الصورة وحساب بصمتها لاكتشاف التكرار
def check_image(path):
    try:
        with Image.open(path) as img:
            img.verify()

        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        return digest
    except Exception:
        return None

used_hashes = set()

for split, count in COUNTS.items():
    for cls in CLASSES:
        source_folder = SOURCE / split / cls
        output_folder = OUTPUT / split / cls
        output_folder.mkdir(parents=True, exist_ok=True)

        if not source_folder.exists():
            raise FileNotFoundError(
                f"Folder not found: {source_folder}"
            )

        candidates = [
            p for p in source_folder.iterdir()
            if p.is_file()
        ]

        random.shuffle(candidates)

        selected = []

        for path in candidates:
            digest = check_image(path)

            # تجاهل الصور التالفة والمكررة
            if digest is None or digest in used_hashes:
                continue

            used_hashes.add(digest)
            selected.append(path)

            if len(selected) == count:
                break

        if len(selected) < count:
            raise RuntimeError(
                f"Not enough clean images in {source_folder}. "
                f"Found {len(selected)}, needed {count}"
            )

        for i, path in enumerate(selected):
            shutil.copy2(
                path,
                output_folder / f"{cls}_{i:05d}{path.suffix.lower()}"
            )

        print(f"{split}/{cls}: {len(selected)} images")

print("\nDataset preparation completed!")
print("Output:", OUTPUT.resolve())
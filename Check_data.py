from pathlib import Path

dataset = Path("DrowsyGuard_data")
extensions = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}

print("Dataset path:", dataset.resolve())

if not dataset.exists():
    print("ERROR: Dataset folder not found!")
else:
    total = 0

    for split in ["train", "val", "test"]:
        for cls in ["open", "closed"]:
            folder = dataset / split / cls

            if not folder.is_dir():
                print(f"{split}/{cls}: FOLDER NOT FOUND")
                continue

            count = sum(
                1 for f in folder.iterdir()
                if f.is_file() and f.suffix.lower() in extensions
            )

            total += count
            print(f"{split}/{cls}: {count:,} images")

    print("-" * 35)
    print(f"TOTAL IMAGES: {total:,}")
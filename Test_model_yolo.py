from ultralytics import YOLO
from pathlib import Path

model = YOLO("models/best.pt")

image_path = input("Enter image path: ").strip().strip('"')

if not Path(image_path).is_file():
    print("Image not found!")
else:
    results = model.predict(source=image_path, imgsz=224)

    for result in results:
        index = result.probs.top1
        confidence = result.probs.top1conf.item() * 100
        label = result.names[index]

        print(f"Prediction: {label}")
        print(f"Confidence: {confidence:.2f}%")
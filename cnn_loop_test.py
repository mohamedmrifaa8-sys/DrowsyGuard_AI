from pathlib import Path
import numpy as np
import cv2
import tensorflow as tf

MODEL_PATH = Path(__file__).resolve().parent / "models" / "best_cnn.keras"
IMAGE_SIZE = (128, 128)


def predict_image(model, image_path):
    image = cv2.imread(str(image_path))
    if image is None:
        print("Could not read this image. Check the path and try again.")
        return

    # Same preprocessing as training: RGB, 128x128.
    # Do not divide by 255; Rescaling(1./255) is inside the model.
    image = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
    image = cv2.resize(image, IMAGE_SIZE, interpolation=cv2.INTER_AREA)
    image = np.expand_dims(image.astype(np.float32), axis=0)

    output = np.asarray(model.predict(image, verbose=0)).reshape(-1)
    if output.size != 1:
        print(f"Unexpected model output shape: {output.shape}")
        return

    # Training class order: ["closed", "open"].
    # Binary sigmoid output represents P(open).
    open_percent = float(np.clip(output[0], 0.0, 1.0)) * 100
    closed_percent = 100.0 - open_percent

    print("\n----- CNN RESULT -----")
    print(f"OPEN:   {open_percent:.2f}%")
    print(f"CLOSED: {closed_percent:.2f}%")
    print("PREDICTION:", "OPEN" if open_percent >= closed_percent else "CLOSED")
    print("----------------------\n")


def main():
    if not MODEL_PATH.is_file():
        print(f"CNN model not found: {MODEL_PATH}")
        print("Make sure best_cnn.keras is inside the models folder.")
        return

    print("Loading CNN model...")
    model = tf.keras.models.load_model(MODEL_PATH, compile=False)
    print("CNN loaded successfully.")
    print("Paste an image path each time. Type Q then Enter to quit.\n")

    while True:
        image_text = input("Enter image path (Q to quit): ").strip()

        if image_text.lower() == "q":
            print("Stopped by user.")
            break

        image_text = image_text.strip('"').strip("'")
        if not image_text:
            print("Please enter an image path, or Q to quit.\n")
            continue

        image_path = Path(image_text).expanduser()
        if not image_path.is_absolute():
            image_path = (Path.cwd() / image_path).resolve()

        if not image_path.is_file():
            print(f"Image not found: {image_path}\n")
            continue

        predict_image(model, image_path)


if __name__ == "__main__":
    main()

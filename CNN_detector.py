import cv2
import numpy as np
import tensorflow as tf

class CNNDetector:
    def __init__(self, model_path="models/best_cnn.keras"):
        self.model = tf.keras.models.load_model(model_path)

    def predict(self, eye_image):
        if eye_image is None or eye_image.size == 0:
            return "UNKNOWN", 0.0

        image = cv2.resize(eye_image, (128, 128))
        image = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)

        image = np.expand_dims(image, axis=0)

        probability = float(
            self.model.predict(image, verbose=0)[0][0]
        )

        if probability >= 0.5:
            return "OPEN", probability

        return "CLOSED", 1.0 - probability
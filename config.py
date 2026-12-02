# Keep these values aligned with the currently working ESP32-CAM setup.
CAMERA_URL = "http://10.190.228.253:81/stream"
ESP_IP = "10.190.228.253"
ESP_PORT = 4210

# Detection settings. These are initial test values, not clinically validated.
EAR_CLOSED_THRESH = 0.21
PERCLOS_WINDOW_SECONDS = 60.0
PERCLOS_WARNING = 15.0
PERCLOS_DROWSY = 40.0
CLOSED_EYE_DROWSY_SECONDS = 1.5
HEAD_DOWN_DELTA = 0.055
HEAD_DOWN_DISTRACT_SECONDS = 1.5
MIN_PERCLOS_COVERAGE_SECONDS = 10.0

DISPLAY_WINDOW = True
LOG_FILE = "data/drowsyguard_integrated_v3.csv"

# USB serial from the car Arduino Uno. Set to the Uno COM port in Windows.
SERIAL_PORT = "COM3"
SERIAL_BAUD = 9600
TELEMETRY_MAX_AGE_SECONDS = 2.0


# Adaptive eye calibration and temporal filtering
EYE_CALIBRATION_SECONDS = 2.5
EYE_CALIBRATION_MIN_SAMPLES = 20
EYE_CLOSED_RATIO = 0.58       # closed threshold relative to each eye's open baseline
EYE_OPEN_RATIO = 0.78         # reopen threshold (hysteresis)
EYE_SMOOTHING_SAMPLES = 5
EYE_MIN_BASELINE_EAR = 0.16
EYE_MAX_BASELINE_EAR = 0.55
EYE_CLOSURE_CONFIRM_SECONDS = 0.40

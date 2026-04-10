import cv2
import torch
import time
import numpy as np
import requests
from ultralytics import YOLO
from ultralytics.nn.tasks import DetectionModel
import os
import sys

# Fix Windows console encoding issues
if sys.platform == 'win32':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')

# ---------------- SAFE LOAD ----------------
torch.serialization.add_safe_globals([DetectionModel])

# CRITICAL: Validate model file exists before loading
if not os.path.exists("best.pt"):
    print("ERROR: best.pt not found in current directory")
    exit(1)

# ---------------- LOAD MODEL ----------------
model = YOLO('best.pt')
# YOLO auto-manages device, no need for manual to(device)

class_names = [
    'Early Blight', 'Healthy', 'Late Blight', 'Leaf Miner',
    'Leaf Mold', 'Mosaic Virus', 'Septoria',
    'Spider Mites', 'Yellow Leaf Curl Virus'
]

colors = {
    0: (0, 255, 255),
    1: (0, 255, 0),
    2: (255, 0, 0),
    3: (255, 0, 255),
    4: (0, 165, 255),
    5: (255, 255, 0),
    6: (128, 0, 128),
    7: (0, 0, 255),
    8: (128, 128, 0)
}

CONFIDENCE_THRESHOLD = 0.50  # Lowered from 0.75 for better real-world detection

# ---------------- SERVER API ----------------
SERVER_URL = "http://esskay-012024.live/leaf1/insert.php"

last_sent_disease = ""

# ---------------- IP CAMERA ----------------
IP_CAMERA_URL = "http://192.168.0.44/cam-hi.jpg"

def get_frame():
    try:
        r = requests.get(IP_CAMERA_URL, timeout=1)
        img = np.frombuffer(r.content, np.uint8)
        return cv2.imdecode(img, cv2.IMREAD_COLOR)
    except:
        return None

# ---------------- IMAGE ENHANCEMENT ----------------
def enhance_image(frame):
    # Resize to 640x640 (required for YOLO - must be divisible by 32)
    frame = cv2.resize(frame, (640, 640), interpolation=cv2.INTER_CUBIC)
    return frame


# ---------------- SEND DATA TO SERVER ----------------
def send_to_server(disease, status, confidence):
    try:
        url = f"{SERVER_URL}?disease={disease}&status={status}&confidence={confidence}"
        r = requests.get(url, timeout=3)
        # Silent success - only print errors
    except Exception as e:
        pass  # Silent fail - prevents random output spam

# ---------------- HEARTBEAT ----------------
def send_heartbeat():
    try:
        url = f"{SERVER_URL}?disease=heartbeat&status=active&confidence=1.0"
        r = requests.get(url, timeout=3)
        # Silent operation - no console spam
        return True
    except Exception as e:
        return False

last_heartbeat_time = 0
HEARTBEAT_INTERVAL = 10  # Send heartbeat every 10 seconds


print("Starting disease detection | Press Q to Exit")

# ---------------- WARM-UP PERIOD ----------------
print("Warming up camera (5 seconds)...")
time.sleep(5)  # Allow camera to stabilize
print("Camera ready - starting detection")

# Send initial heartbeat to activate ESP32
send_heartbeat()
last_heartbeat_time = time.time()

# Skip first 10 frames after warm-up
skip_frames = 10
frame_count = 0

# -------- MAIN LOOP WITH EXCEPTION HANDLING --------
try:
    while True:
        frame = get_frame()
        if frame is None:
            time.sleep(0.1)  # CRITICAL FIX: Reduced from 1.0s to prevent system freeze
            continue

        frame_count += 1
        if frame_count <= skip_frames:
            continue  # Skip initial frames

        # Send heartbeat periodically
        current_time = time.time()
        if current_time - last_heartbeat_time > HEARTBEAT_INTERVAL:
            send_heartbeat()
            last_heartbeat_time = current_time

        frame = enhance_image(frame)
        
        # NOTE: YOLO expects uint8 numpy array (0-255), not normalized tensor
        # Keep frame in BGR format with values 0-255
        
        # -------- YOLO DETECTION --------
        # CRITICAL: Validate results and handle exceptions
        try:
            results = model(frame, conf=CONFIDENCE_THRESHOLD, verbose=False)
        except Exception as e:
            print(f"ERROR in YOLO detection: {e}")
            results = None

        detected_classes = []
        detected_diseases = set()
        detection_count = 0

        # CRITICAL: Validate results object before processing
        if results is not None and len(results) > 0:
            for r in results:
                if r.boxes is None or len(r.boxes) == 0:
                    continue
                for box in r.boxes:
                    cls = int(box.cls[0])
                    conf = float(box.conf[0])
                    detection_count += 1

                    # CRITICAL: Bounds check for class index
                    if cls >= len(class_names):
                        print(f"WARNING: Unknown class index {cls}")
                        continue

                    detected_classes.append(cls)

                    if cls != 1:
                        detected_diseases.add(class_names[cls])
                        print(f"DETECTED: {class_names[cls]} ({conf:.2f})")

                    x1, y1, x2, y2 = map(int, box.xyxy[0])
                    label = f"{class_names[cls]} {conf:.2f}"
                    color = colors.get(cls, (255, 255, 255))
                    cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
                    cv2.putText(frame, label, (x1, y1 - 8),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)

        # ---------- STATUS CHECK ----------
        if detected_classes:
            if all(cls == 1 for cls in detected_classes):
                disease = "Healthy"
                if last_sent_disease != disease:
                    send_to_server(disease, "Normal", 1.0)
                    last_sent_disease = disease
            else:
                disease_names = ', '.join(detected_diseases)
                if last_sent_disease != disease_names:
                    send_to_server(disease_names, "Detected", 0.8)
                    last_sent_disease = disease_names
        else:
            # No detections - report healthy
            disease = "Healthy"
            if last_sent_disease != disease:
                send_to_server(disease, "No Object", 1.0)
                last_sent_disease = disease

        cv2.imshow("YOLO Plant Disease Detection", frame)
        if cv2.waitKey(1) & 0xFF == ord('q'):
            break

        time.sleep(0.5)  # Control frame rate

except KeyboardInterrupt:
    print("\nInterrupted by user")
except Exception as e:
    print(f"CRITICAL ERROR: {type(e).__name__}: {e}")
finally:
    print("Cleaning up resources...")
    cv2.destroyAllWindows()
    print("Program ended successfully")

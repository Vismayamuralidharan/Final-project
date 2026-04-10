import cv2
import torch
import numpy as np
import requests
from ultralytics import YOLO
from ultralytics.nn.tasks import DetectionModel
import os
import sys
import time

# Fix Windows console encoding issues
if sys.platform == 'win32':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')

# 🔥 EigenCAM
from pytorch_grad_cam import EigenCAM
from pytorch_grad_cam.utils.image import show_cam_on_image

# ---------------- SAFE LOAD ----------------
torch.serialization.add_safe_globals([DetectionModel])

# CRITICAL: Validate model file exists before loading
if not os.path.exists("best.pt"):
    print("ERROR: best.pt not found in current directory")
    exit(1)

# ---------------- LOAD MODEL ----------------
model = YOLO("best.pt")
# YOLO auto-manages device, no need for manual to(device)
# Note: Device can be explicitly set if needed: model = YOLO("best.pt").to(device)

class_names = [
    'Early Blight','Healthy','Late Blight','Leaf Miner',
    'Leaf Mold','Mosaic Virus','Septoria',
    'Spider Mites','Yellow Leaf Curl Virus'
]

CONFIDENCE_THRESHOLD = 0.50  # Lowered from 0.75 for better real-world detection

SERVER_URL = "http://esskay-012024.live/leaf1/insert.php"
last_sent_disease = ""

# ---------------- CAMERA DETECTION ----------------
def find_available_cameras(max_index=10):
    """Find available cameras with faster enumeration"""
    available = []
    print("Scanning for available cameras...")

    for i in range(max_index):
        try:
            # Try to open camera without reading frame (faster)
            cap = cv2.VideoCapture(i, cv2.CAP_DSHOW)
            if cap.isOpened():
                # Quick check if camera is responsive
                cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)  # Reduce buffer
                ret, _ = cap.read()
                if ret:
                    available.append(i)
                    print(f"  Camera {i}: OK")
                cap.release()
            else:
                cap.release()
        except Exception as e:
            pass  # Skip problematic devices

    return available

available_cameras = find_available_cameras()
if not available_cameras:
    print("ERROR: No cameras found with standard method, trying alternative...")
    # Fallback: Try without CAP_DSHOW
    for i in range(5):
        try:
            cap = cv2.VideoCapture(i)
            if cap.isOpened():
                available_cameras.append(i)
                print(f"  Camera {i}: OK (fallback)")
                cap.release()
        except:
            pass

if not available_cameras:
    print("ERROR: No cameras found at all. Check USB connections.")
    exit(1)

if len(available_cameras) == 1:
    camera_index = available_cameras[0]
    print(f"Using camera {camera_index}")
else:
    print(f"\nFound cameras: {available_cameras}")
    print("Select camera (0=laptop/built-in, 1+=external USB):")
    try:
        user_input = input(f"Enter index (default {available_cameras[-1]}): ").strip()
        camera_index = int(user_input) if user_input else available_cameras[-1]
    except (ValueError, EOFError):
        camera_index = available_cameras[-1]
    
    if camera_index not in available_cameras:
        print(f"Warning: Camera {camera_index} not available. Using camera {available_cameras[-1]}")
        camera_index = available_cameras[-1]

# ---------------- WEBCAM ----------------
cap = cv2.VideoCapture(camera_index, cv2.CAP_DSHOW)

if not cap.isOpened():
    print(f"ERROR: Camera {camera_index} failed to open")
    exit(1)

print(f"Camera {camera_index} initialized")

# CRITICAL: Set explicit camera properties for consistency and performance
cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
cap.set(cv2.CAP_PROP_FPS, 15)  # Reduced from 30 to 15 for better performance
cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)  # Prevent frame stacking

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

# ---------------- WARM-UP PERIOD ----------------
# External USB cameras need longer warm-up time
warmup_time = 10 if camera_index > 0 else 5  # 10s for external, 5s for built-in
print(f"Warming up camera ({warmup_time} seconds)...")

# Test frames during warm-up to ensure camera is stable
stable_frames = 0
required_stable = 5

for i in range(warmup_time * 2):  # Check every 0.5 seconds
    ret, test_frame = cap.read()
    if ret and test_frame is not None and test_frame.shape[0] > 0:
        stable_frames += 1
    time.sleep(0.5)

if stable_frames < required_stable:
    print(f"Warning: Camera only got {stable_frames}/{required_stable} stable frames during warm-up")

print("Camera ready - starting detection")

# Send initial heartbeat to activate ESP32
send_heartbeat()
last_heartbeat_time = time.time()

# Skip more frames for external cameras to prevent false detections
skip_frames = 20 if camera_index > 0 else 10  # 20 frames for external, 10 for built-in
frame_count = 0
failed_reads = 0
MAX_FAILED_READS = 20

# ---------------- IMAGE ENHANCE ----------------
def enhance_image(frame):
    # Resize to 640x640 (required for YOLO - must be divisible by 32)
    frame = cv2.resize(frame, (640, 640))
    return frame


# ---------------- EIGEN CAM SETUP ----------------
target_layers = [model.model.model[-2]]
cam = EigenCAM(model.model, target_layers)


# ---------------- SEND DATA ----------------
def send_to_server(disease, status, confidence):
    try:
        # Clean input to prevent encoding issues
        disease = str(disease).strip()
        status = str(status).strip()
        confidence = str(confidence).strip()

        url = f"{SERVER_URL}?disease={disease}&status={status}&confidence={confidence}"
        r = requests.get(url, timeout=2)  # Reduced timeout

        # Only log errors, not successes (prevents spam)
        if r.status_code != 200:
            print(f"Server error: {r.status_code}")

    except requests.exceptions.RequestException as e:
        # Silent fail for network issues, but log encoding problems
        if "encoding" in str(e).lower():
            print(f"Encoding issue: {e}")
    except Exception as e:
        # Catch any other issues silently
        pass


print("Starting disease detection...")

# -------- MAIN LOOP WITH EXCEPTION HANDLING --------
try:
    while True:

        ret,frame = cap.read()

        if not ret:
            failed_reads += 1
            time.sleep(0.5)
            if failed_reads >= MAX_FAILED_READS:
                print(f"ERROR: Cannot grab frames from camera after {MAX_FAILED_READS} attempts. Exiting.")
                break
            continue

        failed_reads = 0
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

                    x1,y1,x2,y2 = map(int,box.xyxy[0])

                    label = f"{class_names[cls]} {conf:.2f}"

                    cv2.rectangle(frame,(x1,y1),(x2,y2),(0,255,0),2)

                    cv2.putText(frame,label,(x1,y1-5),
                                cv2.FONT_HERSHEY_SIMPLEX,0.6,(0,255,0),2)

        # -------- EIGEN CAM (Only when diseases detected - MAJOR PERFORMANCE FIX) --------
        if detected_classes and not all(cls == 1 for cls in detected_classes):
            try:
                # Prepare tensor for EigenCAM visualization (only when needed)
                img_tensor = torch.from_numpy(frame).permute(2,0,1).float()/255.0
                img_tensor = img_tensor.unsqueeze(0).to(next(model.model.parameters()).device)

                rgb_img = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                rgb_img = np.float32(rgb_img) / 255.0
                grayscale_cam = cam(input_tensor=img_tensor)[0]
                visualization = show_cam_on_image(rgb_img, grayscale_cam, use_rgb=True)
                display = cv2.cvtColor(visualization, cv2.COLOR_RGB2BGR)
            except Exception as e:
                display = frame  # Silent fail, use original frame
        else:
            display = frame  # No EigenCAM processing for healthy/no detections

        # -------- STATUS --------
        if detected_classes:
            if all(cls == 1 for cls in detected_classes):
                disease = "Healthy"
                if last_sent_disease != disease:
                    send_to_server(disease, "Normal", 1.0)
                    last_sent_disease = disease
            else:
                disease_names = ", ".join(detected_diseases)
                if last_sent_disease != disease_names:
                    send_to_server(disease_names, "Detected", 0.8)
                    last_sent_disease = disease_names
        else:
            # No detections - report healthy status
            disease = "Healthy"
            if last_sent_disease != disease:
                send_to_server(disease, "No Object", 1.0)
                last_sent_disease = disease

        cv2.imshow("Plant Disease Detection + EigenCAM", display)

        if cv2.waitKey(1) & 0xFF == ord('q'):
            break

        time.sleep(0.1)  # Reduced from 0.5s to 0.1s for better responsiveness

except KeyboardInterrupt:
    print("\nInterrupted by user")
except Exception as e:
    print(f"CRITICAL ERROR: {type(e).__name__}: {e}")
finally:
    print("Cleaning up resources...")
    cap.release()
    cv2.destroyAllWindows()
    print("Program ended successfully")

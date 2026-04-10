# ⚡ Quick Start - 5 Minute Setup

## **Prerequisites Installed?**
- [x] Python 3.13
- [x] Virtual environment (myenv)
- [x] YOLO model (best.pt)
- [x] Arduino IDE 2.0+

## **FASTEST Path to Deployment**

### **1. Arduino Uno Setup (5 min)**
```powershell
# Open Arduino IDE
# 1. File → Open → arduino_serial\arduino_serial.ino
# 2. Tools → Board → Arduino Uno
# 3. Tools → Port → COM3 (check Device Manager)
# 4. Click Upload (→)
# Done! ✓
```

### **2. ESP32-CAM Setup (5 min)**
```powershell
# 1. File → Open → esp32cam\esp32cam.ino
# 2. Tools → Board → "AI Thinker ESP32-CAM"
# 3. Tools → Port → COM4 (or your COM port)
# 4. Click Upload (→)
# 5. When done, open Serial Monitor (9600 baud)
# 6. Note the camera IP: http://192.168.X.X/cam-hi.jpg
```

### **3. Update Python with Camera IP**
```powershell
# Edit ipcam.py, line 41:
IP_CAMERA_URL = "http://YOUR_ESP32_CAM_IP/cam-hi.jpg"
# Save file
```

### **4. Upload ESP32 Main Controller (5 min)**
```powershell
# 1. Disconnect ESP32-CAM
# 2. File → Open → esp32\esp32.ino
# 3. Tools → Board → "ESP32 Dev Module"
# 4. Tools → Port → COM5 (your ESP32 main port)
# 5. Click Upload (→)
# Done! ✓
```

### **5. Run Detection (2 min)**
```powershell
cd "c:\Users\vismaya\Desktop\Final project"
.\myenv\Scripts\Activate.ps1
python ipcam.py
```

**That's it!** You should see the detection window with live feed.

---

## **Default Credentials**
| Device | WiFi SSID | Password |
|--------|-----------|----------|
| Both ESP32 | Firmware | Solutions@12345 |
| Server | - | http://esskay-012024.live |

---

## **What Should Happen?**

### ✅ Success Indicators:
1. **Python console**: Shows "✅ Detection Started"
2. **Detection window**: Shows live camera feed with bounding boxes
3. **ESP32 Serial Monitor**: Shows "✅ WiFi Connected"
4. **Arduino Serial Monitor**: Waits for relay commands

### ❌ If Nothing Happens:
```powershell
# Check Python imports
python -c "import cv2; import torch; import requests; print('OK')"

# Check camera
python -c "import cv2; cap = cv2.VideoCapture(1); print(cap.isOpened())"

# Check server
curl http://esskay-012024.live/leaf1/insert.php
```

---

## **USB Connections Needed**

| Device | PC Port | Purpose |
|--------|---------|---------|
| Arduino Uno | COM3 | Relay control for spray |
| ESP32 Main | COM4 | Vehicle motor control |
| ESP32-CAM | COM5 | Sends video frames |
| Main PC | (internal) | Runs Python detection |

---

## **Next Steps**

1. ✅ Complete steps above
2. ✅ Test each component individually
3. ✅ Point camera at plant
4. ✅ Adjust confidence threshold if too many false positives (line 33)
5. ✅ Deploy to field

---

## **Performance Tuning**

If running slow:
```python
# In ipcam.py, line 57:
CONFIDENCE_THRESHOLD = 0.80  # Higher = fewer false positives but faster
```

If too many false positives:
```python
# In ipcam.py, line 57:
CONFIDENCE_THRESHOLD = 0.70  # Lower = more detections but slower
```

---

**Estimated Total Time: 20 minutes ⏱️**

Good luck! 🚀

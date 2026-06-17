import cv2
import pickle
import numpy as np

# Load the trained model
recognizer = cv2.face.LBPHFaceRecognizer_create()
recognizer.read("trainer.yml")

# Load labels
with open("labels.pickle", "rb") as f:
    labels = pickle.load(f)
    labels = {v: k for k, v in labels.items()}

# Load face detector
detector = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")

print("="*50)
print("FACE RECOGNITION TEST")
print("="*50)
print(f"Registered students: {list(labels.values())}")
print(f"Label mapping: {labels}")
print("="*50)

# Open camera
cap = cv2.VideoCapture(0)

if not cap.isOpened():
    print("❌ Cannot open camera")
    exit()

print("\n📸 Looking for faces. Press 'q' to quit...\n")

while True:
    ret, frame = cap.read()
    if not ret:
        break
    
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    faces = detector.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=5, minSize=(100, 100))
    
    for (x, y, w, h) in faces:
        roi_gray = gray[y:y+h, x:x+w]
        
        # Predict face
        id_, conf = recognizer.predict(roi_gray)
        
        # Get name
        name = labels.get(id_, "Unknown")
        
        # Display information
        cv2.rectangle(frame, (x, y), (x+w, y+h), (0, 255, 0), 2)
        
        # Show confidence and ID
        info_text = f"{name} (ID:{id_}, Conf:{conf:.1f})"
        cv2.putText(frame, info_text, (x, y-10), 
                   cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)
        
        # Print to terminal for debugging
        print(f"Detected: {name} | ID: {id_} | Confidence: {conf:.1f} | Threshold: {'PASS' if conf < 80 else 'FAIL'}")
    
    cv2.imshow("Face Recognition Test", frame)
    
    if cv2.waitKey(1) & 0xFF == ord('q'):
        break

cap.release()
cv2.destroyAllWindows()
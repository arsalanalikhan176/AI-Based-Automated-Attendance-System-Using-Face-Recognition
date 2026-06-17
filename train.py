import cv2
import numpy as np
from PIL import Image
import os
import pickle

# Aapke main dataset folder ka path jahan Areeb, Arslan etc. ke folders hain
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
dataset_path = os.path.join(BASE_DIR, 'dataset')

# Trainer folder banayega agar nahi hai
os.makedirs('trainer', exist_ok=True)

recognizer = cv2.face.LBPHFaceRecognizer_create()
detector = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")

current_id = 0
label_ids = {}  # Yeh dictionary labels.pickle banne ke kaam aayegi
faceSamples = []
ids = []

print("\n[INFO] Folders are scanning for training data...")

# Folders aur sub-folders ko read karna
for root, dirs, files in os.walk(dataset_path):
    for file in files:
        if file.lower().endswith(('png', 'jpg', 'jpeg')):
            path = os.path.join(root, file)
            
            # Folder ka naam nikalna (Jaise 'Areeb' ya 'Arslan')
            label = os.path.basename(root)
            
            # Agar yeh naam dictionary mein nahi hai, toh isko naya ID de do
            if label not in label_ids:
                label_ids[label] = current_id
                current_id += 1
            
            id_ = label_ids[label]
            
            # Image ko Black & White mein read karna
            PIL_img = Image.open(path).convert('L')
            img_numpy = np.array(PIL_img, 'uint8')
            
            # Face detect karna
            faces = detector.detectMultiScale(img_numpy, scaleFactor=1.1, minNeighbors=5)
            
            for (x, y, w, h) in faces:
                faceSamples.append(img_numpy[y:y+h, x:x+w])
                ids.append(id_)

if len(faceSamples) == 0:
    print("\n[ERROR] No faces found in the dataset. Please check your images and try again.")
else:
    # 1. Model train karke trainer.yml save karein
    recognizer.train(faceSamples, np.array(ids))
    recognizer.write('trainer/trainer.yml')
    print(f"\n✅ [SUCCESS] {len(label_ids)} students model trained successfully and 'trainer/trainer.yml' file created.")

    # 2. main.py ke liye labels.pickle file save karein
    with open("labels.pickle", "wb") as f:
        pickle.dump(label_ids, f)
    print("✅ [SUCCESS] 'labels.pickle' file created successfully with student IDs.")


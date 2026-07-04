import os

# === CONFIG ===
# Change this to the folder containing Arslan's images
folder_path = r"dataset\Arslan"

# Change this to the label number you want Arslan to have
# IMPORTANT: this must be a label number NOT used by any other person
label = 2

# === STEP 1: List all image files in the folder ===
valid_extensions = (".jpg", ".jpeg", ".png")
files = [f for f in os.listdir(folder_path) if f.lower().endswith(valid_extensions)]
files.sort()  # ensures consistent ordering

if not files:
    print("No image files found in", folder_path)
    exit()

print(f"Found {len(files)} images in {folder_path}")

# === STEP 2: Rename to temporary names first (avoids collisions) ===
temp_names = []
for i, filename in enumerate(files):
    old_path = os.path.join(folder_path, filename)
    temp_name = f"__temp__{i}{os.path.splitext(filename)[1]}"
    temp_path = os.path.join(folder_path, temp_name)
    os.rename(old_path, temp_path)
    temp_names.append(temp_path)

# === STEP 3: Rename from temporary names to final names ===
for i, temp_path in enumerate(temp_names, start=1):
    ext = os.path.splitext(temp_path)[1]
    final_name = f"User.{label}.{i}{ext}"
    final_path = os.path.join(folder_path, final_name)
    os.rename(temp_path, final_path)
    print(f"Renamed -> {final_name}")

print("\nDone. All Arslan images renamed safely with label", label)
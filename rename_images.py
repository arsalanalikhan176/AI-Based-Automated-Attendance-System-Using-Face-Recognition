import os

# Aapke main folder ka naam
dataset_folder = 'dataset'

print("Images ko Number format mein rename kiya ja raha hai...\n")

# Ek dictionary banate hain taake yaad rahe kon sa number kis student ka hai
student_mapping = {}
current_id = 1  # Pehle student ka ID 1 se shuru hoga

# Har folder (Areeb, Arslan, zain) ke andar jayen
for folder_name in os.listdir(dataset_folder):
    folder_path = os.path.join(dataset_folder, folder_name)
    
    # Check karein ke yeh waqai ek folder hai
    if os.path.isdir(folder_path):
        
        # Student ke naam aur ID ko save kar lein (e.g., 1 = Areeb)
        student_mapping[current_id] = folder_name
        
        count = 1  # Har folder ke andar images ki ginti 1 se shuru hogi
        
        # Us folder ke andar ki saari images ko read karein
        for filename in os.listdir(folder_path):
            if filename.lower().endswith(('.jpg', '.jpeg', '.png')):
                
                # Naya naam NUMBER format mein banayein (e.g., User.1.1.jpg)
                new_name = f"User.{current_id}.{count}.jpg"
                
                # Puranay aur naye mukammal path banayein
                old_file_path = os.path.join(folder_path, filename)
                new_file_path = os.path.join(folder_path, new_name)
                
                # Usi folder ke andar file ko rename kar dein
                os.rename(old_file_path, new_file_path)
                
                count += 1
        
        print(f"✅ Folder '{folder_name}' ki {count-1} images ID '{current_id}' se rename ho gayin.")
        
        # Agle folder (student) ke liye ID barha dein (1 se 2, 2 se 3)
        current_id += 1

# End mein IDs ki list print karein taake aap usay save kar sakein
print("\n🎉 Kaam mukammal! Saari images perfectly rename ho gayi hain.")
print("\n" + "="*30)
print(" 📋 STUDENT ID LIST (Isko likh lein)")
print("="*30)
for id_num, name in student_mapping.items():
    print(f" ID {id_num} ---> {name}")
print("="*30)
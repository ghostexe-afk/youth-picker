import json
import os

# --- CONFIGURATION ---
# We use the current file names (which still contain the old text data) for input
OLD_GIRLS_FILE = 'girls.json'


# We'll use temporary names for the output to avoid overwriting them during the read process
NEW_GIRLS_FILE = 'girls_converted.json'

# --- CONVERSION LOGIC ---

def convert_to_json(input_filename, output_filename, gender_value):
    """
    Reads data from the old text file, converts each line to the required 
    JSON dictionary format, and saves it to the new JSON file.
    """
    if not os.path.exists(input_filename):
        print(f"Input file not found: {input_filename}. Skipping.")
        return

    output_data = {}
    
    with open(input_filename, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue

            # Assume the format is generally "data1, data2"
            parts = line.split(",", 1)
            if len(parts) < 2:
                print(f"Skipping malformed line: {line}")
                continue

            # Attempt to determine which part is the phone number
            # We assume a phone number will contain only digits (after removing a potential '+')
            a, b = parts[0].strip(), parts[1].strip()
            
            phone, name = None, None
            
            # Use basic check to find the phone number
            if a.replace("+", "").isdigit():
                phone, name = a, b
            elif b.replace("+", "").isdigit():
                phone, name = b, a
            else:
                print(f"Warning: Could not identify phone number on line: {line}. Skipping.")
                continue

            # Add the user to the new dictionary with the required fields
            output_data[phone] = {
                "name": name,
                "gender": gender_value,
                "contacted_last_week": False  # Start all fresh for the new system
            }

    # Save the new structured data as a JSON file
    with open(output_filename, 'w', encoding="utf-8") as f:
        json.dump(output_data, f, indent=4)
    
    print(f"Successfully converted {len(output_data)} entries from {input_filename} to {output_filename}.")


if __name__ == '__main__':
    print("Starting data conversion...")
    
    # Convert Girls File
    convert_to_json(OLD_GIRLS_FILE, NEW_GIRLS_FILE, "girl")
    
    print("Conversion complete!")
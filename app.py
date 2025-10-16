from flask import Flask, request, render_template, redirect, url_for, session, flash
import os, json, csv, random
from datetime import date, datetime

# --- Flask App Setup ---
app = Flask(__name__)
# !!! IMPORTANT: Change this to a long, secure, random string !!!
app.secret_key = "my_super_secret_key_for_youth_app"

# ---------------- CONFIG ----------------
# !!! IMPORTANT: CHANGE THIS PASSWORD !!!
ADMIN_PASSWORD = "change_this_admin_password_to_a_secure_one"
GIRLS_FILE = "girls.json"
BOYS_FILE = "boys.json"
ASSIGNMENTS_FILE = "assignments.json"
ATTENDANCE_FILE = "attendance.csv"
REGISTRATION_LOG_FILE = 'registration_log.csv'

# ---------------- UTILITIES ----------------

def ensure_files():
    """Ensures all necessary data files exist on startup."""
    for fn in (GIRLS_FILE, BOYS_FILE):
        # The data file must start as a valid JSON object (an empty dictionary)
        if not os.path.exists(fn) or os.path.getsize(fn) == 0:
            with open(fn, "w", encoding="utf-8") as f:
                json.dump({}, f)
                
    if not os.path.exists(ASSIGNMENTS_FILE) or os.path.getsize(ASSIGNMENTS_FILE) == 0:
        initial_data = {
            "current": {}, "last": {}, "history": {}, "generated_week": None
        }
        with open(ASSIGNMENTS_FILE, "w", encoding="utf-8") as f:
            json.dump(initial_data, f, indent=2)
            
    if not os.path.exists(ATTENDANCE_FILE):
        with open(ATTENDANCE_FILE, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["timestamp","week","phone","name","gender","assigned_phone","assigned_name","contacted_last_week"])

def load_people(filename):
    """Loads full user object data from JSON files."""
    data = {}
    if os.path.exists(filename):
        with open(filename, "r", encoding="utf-8") as f:
            try:
                data = json.load(f)
            except json.JSONDecodeError:
                print(f"Warning: Could not decode JSON from {filename}. Starting fresh.")
                data = {}
    return data

def save_people(filename, data):
    """Saves the people dictionary to a file (girls.json or boys.json)."""
    with open(filename, 'w', encoding="utf-8") as f:
        json.dump(data, f, indent=4)

def load_all_people():
    """Loads all data from both boys and girls files into one dictionary."""
    girls = load_people(GIRLS_FILE)
    boys = load_people(BOYS_FILE)
    all_people = {}
    all_people.update(girls)
    all_people.update(boys)
    return all_people

def save_all_people(people_data):
    """Saves data back to the individual boys and girls files."""
    girls_data = {
        phone: data 
        for phone, data in people_data.items() 
        if data['gender'] == 'girl'
    }
    boys_data = {
        phone: data 
        for phone, data in people_data.items() 
        if data['gender'] == 'boy'
    }
    save_people(GIRLS_FILE, girls_data)
    save_people(BOYS_FILE, boys_data)

def load_assignments():
    """Loads the main assignments data (current, last, history)."""
    with open(ASSIGNMENTS_FILE,"r",encoding="utf-8") as f:
        return json.load(f)

def save_assignments(data):
    """Saves the main assignments data."""
    with open(ASSIGNMENTS_FILE,"w",encoding="utf-8") as f:
        json.dump(data,f,indent=2)

def week_number():
    """Returns the ISO week number for checking weekly reset."""
    return date.today().isocalendar()[1]

def log_attendance(phone, name, gender, assigned_phone, assigned_name, contacted_last_week):
    """Logs the user lookup event to the CSV attendance file."""
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    wk = week_number()
    fieldnames = ['timestamp', 'week', 'phone', 'name', 'gender', 'assigned_phone', 'assigned_name', 'contacted_last_week']
    file_exists = os.path.exists(ATTENDANCE_FILE)
    
    with open(ATTENDANCE_FILE, "a", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        if not file_exists:
            writer.writerow(fieldnames)
        writer.writerow([ts, wk, phone, name, gender, assigned_phone, assigned_name, contacted_last_week])

def log_registration(phone, name, gender):
    """Logs a new user registration to the CSV file."""
    filename = REGISTRATION_LOG_FILE
    file_exists = os.path.exists(filename)
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    log_entry = {'timestamp': timestamp, 'phone': phone, 'name': name, 'gender': gender, 'status': 'Registered'}
    
    with open(filename, 'a', newline='', encoding='utf-8') as csvfile:
        fieldnames = ['timestamp', 'phone', 'name', 'gender', 'status']
        writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
        if not file_exists:
            writer.writeheader()
        writer.writerow(log_entry)

def find_immediate_partner(caller_phone, all_people):
    """
    Finds the first available partner of the same gender who wasn't 
    contacted last week. (Using simple logic for immediate matching)
    """
    caller_data = all_people[caller_phone]
    caller_gender = caller_data['gender']
    target_gender = 'boy' if caller_gender == 'boy' else 'girl'
    
    # Filter for candidates: target gender AND not contacted last week
    available_partners = [
        phone 
        for phone, data in all_people.items() 
        if data['gender'] == target_gender 
        and phone != caller_phone  # <--- CRITICAL FIX: Exclude the caller's own number
        and not data.get('contacted_last_week', False)
    ]
    
    # If available partners exist, pick a random one
    if available_partners:
        return random.choice(available_partners)
    
    return None

def make_derangement(phones, history_map, tries=500):
    """Generates a non-repeating match map."""
    n = len(phones)
    if n < 2: return {}
    phones_list = phones[:]
    
    for _ in range(tries):
        random.shuffle(phones_list)
        mapping = {}
        valid_mapping = True
        
        for i in range(n):
            caller_phone = phones[i]
            partner_phone = phones_list[i]
            
            if caller_phone == partner_phone: valid_mapping = False; break
            if partner_phone in history_map.get(caller_phone, []): valid_mapping = False; break

            mapping[caller_phone] = partner_phone

        if valid_mapping: return mapping
        
    print(f"⚠️ Falling back to simple rotation for a pool of size {n}.")
    rotated = phones[1:] + phones[:1]
    return {phones[i]: rotated[i] for i in range(n)}

def generate_weekly_matches(girls, boys):
    """Generates new non-repeating matches for the current week."""
    data = load_assignments()
    data["last"] = data.get("current", {})
    history = data.get("history", {})
    
    gphones = list(girls.keys())
    bphones = list(boys.keys())
    
    gmap = make_derangement(gphones, history)
    bmap = make_derangement(bphones, history)
    
    current = {}; current.update(gmap); current.update(bmap)
    
    for p, partner in current.items():
        history.setdefault(p, []).append(partner)
            
    data["current"] = current
    data["history"] = history
    data["generated_week"] = week_number()
    save_assignments(data)
    print(f"✅ Generated new matches for week {data['generated_week']}. {len(current)} total assignments.")
    return current

def ensure_weekly_matches_exist():
    """Checks if matches have been generated for the current week. If not, generates them."""
    data = load_assignments()
    wk = week_number()
    
    if not data.get("current") or data.get("generated_week") != wk:
        girls = load_people(GIRLS_FILE)
        boys = load_people(BOYS_FILE)
        return generate_weekly_matches(girls, boys)
        
    return data["current"]

def reset_history_if_needed():
    # Placeholder for the future logic if needed
    pass

# ---------------- ROUTES ----------------

@app.route("/", methods=["GET","POST"])
def home():
    """Main landing page to enter phone number."""
    ensure_files()
    if request.method=="POST":
        phone = request.form.get("phone","").strip().replace(" ", "").replace("-", "")
        
        if not phone:
            return render_template("home.html", error="Please enter a phone number.")
            
        all_people = load_all_people()
        data = load_assignments()
        last_map = data.get("last", {})
        
        if phone in all_people:
            # CRITICAL FIX: Ensure weekly matches exist before checking 'last_partner'
            ensure_weekly_matches_exist()

            last_partner = last_map.get(phone)
            
            if last_partner:
                return redirect(url_for("ask_contact", phone=phone))
            else:
                return redirect(url_for("get_partner", phone=phone))
        else:
            flash("Welcome! Please register to find a partner.")
            return redirect(url_for("register", phone=phone))
            
    return render_template("home.html")

@app.route("/register/<phone>", methods=["GET","POST"])
def register(phone):
    all_people = load_all_people()
    
    if phone in all_people:
        flash(f"Welcome back, {all_people[phone]['name']}! Getting your partner now...")
        return redirect(url_for('get_partner', phone=phone))

    if request.method == "POST":
        name = request.form.get("name").strip()
        gender = request.form.get("gender")
        
        if not name or not gender:
            return render_template("register.html", phone=phone, error="Name and gender are required.")

        # Prepare new user data and save
        new_user = {'name': name, 'gender': gender, 'contacted_last_week': False}
        all_people[phone] = new_user
        save_all_people(all_people)
        
        log_registration(phone, name, gender)

        flash(f"Welcome to the family, {name}! 🎉 Getting your first partner now...")
        return redirect(url_for("get_partner", phone=phone))
        
    return render_template("register.html", phone=phone)

@app.route("/get_partner/<phone>")
def get_partner(phone):
    current_map = ensure_weekly_matches_exist()
    all_people = load_all_people()
    
    if phone not in all_people:
        flash("Error: Number not registered.")
        return redirect(url_for('register')) 
        
    caller_data = all_people[phone]
    caller_name = caller_data['name']
    caller_gender = caller_data['gender']
    
    assigned_phone = current_map.get(phone)
    
    # Dynamic Partnering Logic for users added mid-week
    if not assigned_phone:
        # Note: find_immediate_partner only finds a partner, it doesn't assign them globally
        # We'll use the existing current map for assignment logic if possible.
        
        # If the user is new and the weekly match generation didn't catch them, 
        # we still check the main pools first before doing an immediate match.
        
        # NOTE: Since all users are currently being assigned in ensure_weekly_matches_exist() 
        # this path should only happen if the user pool changes mid-week.
        assigned_phone = find_immediate_partner(phone, all_people)

    if assigned_phone:
        partner_data = all_people.get(assigned_phone)
        assigned_name = partner_data.get('name', "Unknown") if partner_data else "Unknown"

        # Log the user's check-in (attendance)
        log_attendance(phone, caller_name, caller_gender, assigned_phone, assigned_name, "N/A")

        message = f"**Hello {caller_name}!** This week, your mission is to share some joy with: **{assigned_name}** ({assigned_phone}). 🙏 Call them up, ask how they're doing, and let them know they are valued! You've got this!"
        return render_template("result.html", message=message)
    else:
        # No Partner Found (Pool empty or history maxed)
        message=f"Hi **{caller_name}**! 👋 It looks like there are no other available partners in your pool this week. Please check back later, or contact your youth leader. Keep spreading the joy! 🙏"
        return render_template("result.html", message=message)

@app.route("/ask_contact/<phone>", methods=["GET","POST"])
def ask_contact(phone):
    all_people = load_all_people()
    if phone not in all_people:
        flash("Error: Number not registered.")
        return redirect(url_for('register')) 
    
    data = load_assignments()
    last_partner = data.get("last", {}).get(phone)
    
    if not last_partner:
        return redirect(url_for("get_partner", phone=phone))
        
    partner_name = all_people.get(last_partner, {}).get('name', 'Unknown')
    
    if request.method=="POST":
        contacted = request.form.get("contacted")
        caller_data = all_people[phone]
        
        # Log attendance with the information from last week
        log_attendance(phone, caller_data['name'], caller_data['gender'], last_partner, partner_name, contacted)
        
        return redirect(url_for("get_partner", phone=phone))
        
    return render_template("ask_contact.html", phone=phone, partner_name=partner_name)

# ---------------- ADMIN ROUTES ----------------

@app.route("/admin", methods=["GET","POST"])
def admin_login():
    if request.method=="POST":
        password=request.form.get("password","")
        if password==ADMIN_PASSWORD:
            session["admin"]=True
            return redirect(url_for("admin_dashboard"))
        else:
            return render_template("admin_login.html", error="Wrong password.")
    return render_template("admin_login.html")

@app.route("/admin/dashboard")
def admin_dashboard():
    if not session.get("admin"):
        return redirect(url_for("admin_login"))
        
    all_people = load_all_people()
    assignments = load_assignments()
    current_matches = assignments.get("current", {})
    
    dashboard_people = []
    for phone, data in all_people.items():
        dashboard_people.append({
            'phone': phone, 
            'name': data['name'], 
            'gender': data['gender'].capitalize(), 
            'current_match': current_matches.get(phone, 'None')
        })

    attendance_rows=[]
    try:
        with open(ATTENDANCE_FILE,"r",encoding="utf-8") as f:
            reader=csv.DictReader(f)
            attendance_rows = list(reader)
            attendance_rows.reverse() 
    except FileNotFoundError:
        pass

    return render_template(
        "admin_dashboard.html", 
        all_people=dashboard_people,
        attendance_rows=attendance_rows,
        current_week=week_number(),
        generated_week=assignments.get("generated_week", "N/A"),
        total_people=len(all_people),
        total_matches=len(current_matches)
    )

@app.route("/admin/logout")
def admin_logout():
    session.pop("admin",None)
    return redirect(url_for("home"))

# ---------------- RUN ----------------

if __name__=="__main__":
    ensure_files()
    app.run(host="0.0.0.0", port=5000, debug=True)
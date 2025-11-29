import cv2
import face_recognition
import sqlite3
import numpy as np
import os
import pyttsx3
import random
import tkinter as tk
from tkinter import ttk
from PIL import Image, ImageTk
from datetime import datetime, timedelta

# Handle resampling for different Pillow versions
try:
    resample_mode = Image.Resampling.LANCZOS
except AttributeError:
    resample_mode = Image.LANCZOS

# Initialize text-to-speech
engine = pyttsx3.init()
engine.setProperty("rate", 150)
voices = engine.getProperty("voices")
engine.setProperty("voice", voices[1].id)

# Create folder if it doesn't exist
if not os.path.exists("student_faces"):
    os.makedirs("student_faces")

motivational_quotes = [
    "Success is not final, failure is not fatal: it is the courage to continue that counts.",
    "The best way to predict the future is to create it.",
    "Your limitation—it's only your imagination.",
    "Push yourself, because no one else is going to do it for you.",
    "Great things never come from comfort zones."
]

# Class schedule definition
class_schedule = [
    {"start": "09:00", "end": "10:00", "period": 1},  # 9:00 AM - 10:00 AM (Period 1)
    {"start": "11:00", "end": "12:00", "period": 2},  # 11:00 AM - 12:00 PM (Period 2)
    {"start": "13:00", "end": "14:00", "period": 3},  # 1:00 PM - 2:00 PM (Period 3)
    {"start": "15:00", "end": "16:00", "period": 4},  # 3:00 PM - 4:00 PM (Period 4)
    {"start": "17:00", "end": "18:00", "period": 5},  # 5:00 PM - 6:00 PM (Period 5)
]

def make_white_bg_transparent(logo_path):
    logo = Image.open(logo_path).convert("RGBA")
    datas = logo.getdata()
    newData = []
    for item in datas:
        if item[0] > 240 and item[1] > 240 and item[2] > 240:
            newData.append((255, 255, 255, 0))
        else:
            newData.append(item)
    logo.putdata(newData)
    return logo

def merge_logo_on_background():
    background = Image.open("plainbg.jpg").convert("RGBA")
    background = background.resize((700, 900), resample_mode)
    logo = make_white_bg_transparent("mamce.jpeg")
    logo = logo.resize((500, 150), resample_mode)
    x = (background.width - logo.width) // 2
    # MODIFIED: Adjust Y position of logo to ensure it's fully visible
    y = 40  # Changed from 30 to 120 to move logo further down
    background.paste(logo, (x, y), mask=logo)
    merged_path = "final_output.png"
    background.save(merged_path)
    return merged_path

# Database setup with attendance table validation
def initialize_db():
    conn = sqlite3.connect("students.db")
    c = conn.cursor()

    # Create students table if not exists
    c.execute("""
    CREATE TABLE IF NOT EXISTS students (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT,
        dob TEXT,
        department TEXT,
        year TEXT,
        image_path TEXT
    )
    """)

    # Check if attendance table exists
    c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='attendance'")
    if c.fetchone() is not None:
        # Table exists, check columns
        c.execute("PRAGMA table_info(attendance)")
        columns = [col[1] for col in c.fetchall()]

        # If 'student_id' missing, drop and recreate table
        if "student_id" not in columns or "class_time" not in columns:
            c.execute("DROP TABLE IF EXISTS attendance")
            print("⚠️ Old attendance table dropped due to missing required fields.")

    # Now create attendance table (if dropped, or if it never existed)
    c.execute("""
    CREATE TABLE IF NOT EXISTS attendance (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        student_id INTEGER,
        date TEXT,
        time TEXT,
        period INTEGER,
        class_time TEXT,
        status TEXT,
        FOREIGN KEY(student_id) REFERENCES students(id)
    )
    """)
    print("✅ Attendance table ready.")

    conn.commit()
    conn.close()

# Get current period based on time with attendance window
def get_current_period():
    now = datetime.now()
    current_time = now.strftime("%H:%M")
    
    for class_period in class_schedule:
        # Parse class start and end times
        start_time = datetime.strptime(class_period["start"], "%H:%M").time()
        end_time = datetime.strptime(class_period["end"], "%H:%M").time()
        
        # Calculate attendance window (class end time + 15 minutes)
        attendance_end = (datetime.combine(datetime.today(), end_time) + timedelta(minutes=15)).time()
        
        # Check if current time is within class period or attendance window
        if (start_time <= now.time() <= end_time) or (end_time <= now.time() <= attendance_end):
            # If within class time
            if start_time <= now.time() <= end_time:
                return class_period["period"], "on_time", class_period["start"]
            # If within 15-min window after class
            else:
                return class_period["period"], "late", class_period["start"]
    
    return None, None, None

# Create a transparent label (using system color for background)
def create_transparent_label(master, **kwargs):
    return tk.Label(master, bg=master["bg"], **kwargs)

# Confirmation window with periods attended (keeping close button)
def show_confirmation(name, image_path):
    today = datetime.now().strftime("%d-%m-%Y")
    conn = sqlite3.connect("students.db")
    c = conn.cursor()
    
    # Get student ID
    c.execute("SELECT id FROM students WHERE name=?", (name,))
    student_id = c.fetchone()
    
    # Initialize attendance status for all 5 periods
    attendance_status = {1: "Absent", 2: "Absent", 3: "Absent", 4: "Absent", 5: "Absent"}
    
    # Current period info
    current_period, _, _ = get_current_period()
    current_time = datetime.now().time()
    
    if student_id:
        # Get attendance records for today
        c.execute("""
            SELECT period, status
            FROM attendance
            WHERE student_id=? AND date=?
        """, (student_id[0], today))
        
        for period, status in c.fetchall():
            if status == "on_time":
                attendance_status[period] = "Present"
            elif status == "late":
                attendance_status[period] = "Late (Marked Absent)"
    
    # Update future periods as "Waiting"
    current_hour = datetime.now().hour
    for period_info in class_schedule:
        period = period_info["period"]
        start_hour = int(period_info["start"].split(":")[0])
        if start_hour > current_hour:
            attendance_status[period] = "Waiting"
    
    conn.close()

    # Create confirmation window with a colored background that matches your image
    confirm = tk.Tk()
    confirm.title("Attendance Confirmation")
    confirm.geometry("700x900")
    confirm.resizable(False, False)
    
    # Create a canvas to display the background image
    canvas = tk.Canvas(confirm, width=700, height=900, highlightthickness=0)
    canvas.pack(fill="both", expand=True)
    
    # Set background image on canvas
    bg_image = ImageTk.PhotoImage(Image.open(merge_logo_on_background()))
    canvas.create_image(0, 0, image=bg_image, anchor="nw")
    
    # Student info section - Create labels directly on canvas
    base_y = 200  # Adjusted position below logo
    canvas.create_text(350, base_y, text="Attendance Status", font=("Arial", 22, "bold"), fill="green")
    canvas.create_text(320, base_y+50, text=f"Name: {name}", font=("Arial", 14, "bold"), fill="white")
    canvas.create_text(320, base_y+80, text=f"Date: {today}", font=("Arial", 14, "bold"), fill="white")
    
    # Create a semi-transparent white rectangle for the status table
    table_x, table_y = 150, base_y+120
    table_width, table_height = 400, 200
    # Create semi-transparent white rectangle
    canvas.create_rectangle(table_x, table_y, table_x+table_width, table_y+table_height, 
                          fill="#ffffff", outline="#000000", stipple="gray50")
    
    # Table headers
    header_y = table_y + 20
    canvas.create_text(table_x + 50, header_y, text="Period", font=("Arial", 12, "bold"), fill="black")
    canvas.create_text(table_x + 200, header_y, text="Time", font=("Arial", 12, "bold"), fill="black")
    canvas.create_text(table_x + 350, header_y, text="Status", font=("Arial", 12, "bold"), fill="black")
    
    # Draw horizontal line under headers
    canvas.create_line(table_x+10, header_y+20, table_x+table_width-10, header_y+20, fill="black")
    
    # Fill with period data - create a table like in the screenshot
    row_height = 30
    for i, period_info in enumerate(class_schedule):
        period = period_info["period"]
        period_time = f"{period_info['start']} - {period_info['end']}"
        status = attendance_status[period]
        
        row_y = header_y + 30 + (i * row_height)
        
        # Set background color based on status
        if status == "Present":
            bg_color = "#e8f5e9"  # Light green
        elif status == "Late (Marked Absent)":
            bg_color = "#fff3e0"  # Light orange
        elif status == "Absent":
            bg_color = "#ffebee"  # Light red
        else:  # Waiting
            bg_color = "#e3f2fd"  # Light blue
        
        # Create row background rectangle
        canvas.create_rectangle(
            table_x+10, row_y-15, 
            table_x+table_width-10, row_y+15, 
            fill=bg_color, outline="#dddddd")
        
        # Determine text color based on status
        if status == "Present":
            fg_color = "#2e7d32"  # Dark green
        elif status == "Late (Marked Absent)":
            fg_color = "#e65100"  # Dark orange
        elif status == "Absent":
            fg_color = "#c62828"  # Dark red
        else:  # Waiting
            fg_color = "#1565c0"  # Dark blue
            
        # Period number
        canvas.create_text(table_x + 50, row_y, text=f"Period {period}", font=("Arial", 11), fill=fg_color)
        
        # Period time
        canvas.create_text(table_x + 200, row_y, text=period_time, font=("Arial", 11), fill=fg_color)
        
        # Status
        canvas.create_text(table_x + 350, row_y, text=status, font=("Arial", 11, "bold"), fill=fg_color)
    
    # Show student image
    try:
        img = cv2.imread(image_path)
        img = cv2.resize(img, (180, 180))
        cv2.imwrite("temp.jpg", img)
        student_photo = ImageTk.PhotoImage(Image.open("temp.jpg"))
        
        # Create a white frame for the image
        photo_frame_x, photo_frame_y = 260, base_y+340
        frame_width, frame_height = 184, 184
        
        # Draw frame rectangle with white fill and black border
        canvas.create_rectangle(photo_frame_x, photo_frame_y, 
                              photo_frame_x+frame_width, photo_frame_y+frame_height,
                              fill="white", outline="black", width=2)
        
        # Place photo on canvas
        canvas.create_image(photo_frame_x+frame_width//2, photo_frame_y+frame_height//2, 
                           image=student_photo)
        
        canvas.create_text(350, base_y+540, text="Student Photo", font=("Arial", 12), fill="#555555")
    except Exception as e:
        print(f"Error loading image: {e}")
        canvas.create_text(350, base_y+400, text="Image Not Available", font=("Arial", 12), fill="black")

    # Create close button - buttons can be added on top of canvas
    close_button = tk.Button(confirm, text="Close", command=confirm.destroy, font=("Arial", 12), 
                            bg="#4CAF50", fg="white", width=10)
    button_window = canvas.create_window(350, base_y+580, window=close_button)
    
    confirm.mainloop()

# Save student to DB
def save_face(name, dob, department, year, frame):
    image_path = f"student_faces/{name}.jpg"
    cv2.imwrite(image_path, frame)
    conn = sqlite3.connect("students.db")
    c = conn.cursor()
    c.execute("INSERT INTO students (name, dob, department, year, image_path) VALUES (?, ?, ?, ?, ?)",
              (name, dob, department, year, image_path))
    conn.commit()
    conn.close()
    print(f"{name} registered successfully!")
    engine.say(f"{name} registered successfully!")
    engine.runAndWait()
    show_confirmation(name, image_path)

def load_faces():
    conn = sqlite3.connect("students.db")
    c = conn.cursor()
    c.execute("SELECT name, image_path FROM students")
    data = c.fetchall()
    conn.close()
    known_names, known_encodings = [], []
    for name, path in data:
        if os.path.exists(path):
            image = face_recognition.load_image_file(path)
            encoding = face_recognition.face_encodings(image)
            if encoding:
                known_names.append(name)
                known_encodings.append(encoding[0])
    return known_names, known_encodings

def show_registration_form(frame):
    def submit():
        name = name_entry.get()
        dob = f"{day_var.get()}/{month_var.get()}/{year_var.get()}"
        department = dept_entry.get()
        year = year_entry.get()
        root.destroy()
        save_face(name, dob, department, year, frame)

    root = tk.Tk()
    root.title("Student Registration")
    root.geometry("700x800")
    
    # Create a canvas to display the background image
    canvas = tk.Canvas(root, width=700, height=800, highlightthickness=0)
    canvas.pack(fill="both", expand=True)
    
    # Set background image on canvas
    bg_image = ImageTk.PhotoImage(Image.open(merge_logo_on_background()))
    canvas.create_image(0, 0, image=bg_image, anchor="nw")
    
    # Title text directly on canvas
    canvas.create_text(350, 280, text="Student Registration", font=("Helvetica", 22, "bold"), fill="White")
    
    # Create a semi-transparent white rectangle for the form
    form_x, form_y = 150, 320
    form_width, form_height = 400, 200
    # Create semi-transparent white rectangle
    canvas.create_rectangle(form_x, form_y, form_x+form_width, form_y+form_height, 
                          fill="#ffffff", outline="#000000", stipple="gray50")
    
    # Name label and entry
    canvas.create_text(form_x + 100, form_y + 30, text="Enter Name:", font=("Arial", 12), fill="black")
    name_entry = tk.Entry(root, width=30)
    canvas.create_window(form_x + 280, form_y + 30, window=name_entry)
    
    # Date of Birth
    canvas.create_text(form_x + 100, form_y + 70, text="Date of Birth:", font=("Arial", 12), fill="black")
    
    # Style for comboboxes
    style = ttk.Style()
    style.configure('TCombobox', fieldbackground='white', background='white')
    
    day_var = ttk.Combobox(root, values=[str(i) for i in range(1, 32)], width=5)
    canvas.create_window(form_x + 210, form_y + 70, window=day_var)
    day_var.set("Day")
    
    month_var = ttk.Combobox(root, values=[str(i) for i in range(1, 13)], width=5)
    canvas.create_window(form_x + 280, form_y + 70, window=month_var)
    month_var.set("Month")
    
    year_var = ttk.Combobox(root, values=[str(i) for i in range(1990, 2026)], width=7)
    canvas.create_window(form_x + 350, form_y + 70, window=year_var)
    year_var.set("Year")
    
    # Department
    canvas.create_text(form_x + 100, form_y + 110, text="Department:", font=("Arial", 12), fill="black")
    dept_entry = tk.Entry(root, width=30)
    canvas.create_window(form_x + 280, form_y + 110, window=dept_entry)
    
    # Year of Study
    canvas.create_text(form_x + 100, form_y + 150, text="Year of Study:", font=("Arial", 12), fill="black")
    year_entry = tk.Entry(root, width=30)
    canvas.create_window(form_x + 280, form_y + 150, window=year_entry)
    
    # Submit button
    submit_button = tk.Button(root, text="Submit", command=submit, bg="#4CAF50", fg="white", font=("Arial", 14), width=12)
    canvas.create_window(350, form_y + 230, window=submit_button)
    
    root.mainloop()

def recognize_or_register_student():
    cap = cv2.VideoCapture(0)
    face_detected = False
    
    known_names, known_encodings = load_faces()
    
    while not face_detected:
        ret, frame = cap.read()
        if not ret:
            break
            
        rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        faces = face_recognition.face_locations(rgb_frame)
        
        cv2.imshow("Face Recognition", frame)
        
        if faces:
            encodings = face_recognition.face_encodings(rgb_frame, faces)
            
            for enc in encodings:
                matches = face_recognition.compare_faces(known_encodings, enc)
                
                if True in matches:
                    # Known face detected
                    idx = matches.index(True)
                    name = known_names[idx]
                    face_detected = True
                    
                    conn = sqlite3.connect("students.db")
                    c = conn.cursor()
                    c.execute("SELECT id FROM students WHERE name=?", (name,))
                    student_id = c.fetchone()
                    
                    # Get current period information
                    period, status, class_time = get_current_period()
                    today = datetime.now().strftime("%Y-%m-%d")
                    now_time = datetime.now().strftime("%H:%M:%S")
                    
                    if student_id and period:
                        # Check if attendance already marked for this period
                        c.execute("SELECT * FROM attendance WHERE student_id=? AND date=? AND period=?", 
                                  (student_id[0], today, period))
                        if not c.fetchone():
                            # Mark attendance with status
                            c.execute("""
                                INSERT INTO attendance 
                                (student_id, date, time, period, class_time, status) 
                                VALUES (?, ?, ?, ?, ?, ?)
                            """, (student_id[0], today, now_time, period, class_time, status))
                            conn.commit()
                            
                            # Prepare status message
                            status_msg = "on time" if status == "on_time" else "marked late"
                            engine.say(f"Hello {name}, attendance for period {period} {status_msg}!")
                            engine.say(random.choice(motivational_quotes))
                        else:
                            engine.say(f"Hello {name}, your attendance for period {period} was already marked!")
                    else:
                        engine.say(f"Hello {name}, there is no active class period right now!")
                    
                    conn.close()
                    engine.runAndWait()
                    
                    cap.release()
                    cv2.destroyAllWindows()
                    show_confirmation(name, f"student_faces/{name}.jpg")
                    break
                else:
                    # New face detected
                    face_detected = True
                    engine.say("New face detected! Please register.")
                    engine.runAndWait()
                    cap.release()
                    cv2.destroyAllWindows()
                    show_registration_form(frame)
                    break
            
        if cv2.waitKey(1) & 0xFF == ord('q'):
            break
    
    cap.release()
    cv2.destroyAllWindows()

# Main entry point - directly starts the camera
if __name__ == "__main__":
    initialize_db()
    recognize_or_register_student()

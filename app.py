
from flask import Flask, render_template, request, make_response
import sqlite3
import csv
import io

app = Flask(__name__)


def get_db_connection():
    return sqlite3.connect("fearless_voice.db")


def detect_category(description):
    text = description.lower()
    categories = []

    if any(word in text for word in ["washroom", "toilet", "restroom", "bathroom"]):
        categories.append("Washroom")

    if any(word in text for word in ["classroom", "class room", "class rooms", "bench", "desk"]):
        categories.append("Classroom")

    if any(word in text for word in ["faculty", "teacher", "lecturer", "professor"]):
        categories.append("Faculty")

    if any(word in text for word in ["bus", "transport", "vehicle"]):
        categories.append("Transportation")

    if any(word in text for word in ["hostel", "warden"]):
        categories.append("Hostel")

    if any(word in text for word in ["exam", "marks", "attendance", "academic"]):
        categories.append("Academics")

    if any(word in text for word in ["safety", "security", "harassment"]):
        categories.append("Safety")

    return ", ".join(categories) if categories else "Other"


def detect_department(category):
    departments = {
        "Washroom": "Sanitation Department",
        "Classroom": "Maintenance Department",
        "Faculty": "Review Committee",
        "Academics": "Academic Department",
        "Transportation": "Transportation Department",
        "Hostel": "Hostel Department",
        "Safety": "Review Committee"
    }

    assigned_departments = []

    for item in category.split(", "):
        department = departments.get(item)

        if department and department not in assigned_departments:
            assigned_departments.append(department)

    return ", ".join(assigned_departments) if assigned_departments else "Not Assigned"


def update_old_categories():
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT id, description FROM complaints")
    complaints = cursor.fetchall()

    for complaint_id, description in complaints:
        category = detect_category(description)

        cursor.execute(
            "UPDATE complaints SET category = ? WHERE id = ?",
            (category, complaint_id)
        )

    conn.commit()
    conn.close()


def update_old_departments():
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT id, category FROM complaints")
    complaints = cursor.fetchall()

    for complaint_id, category in complaints:
        department = detect_department(category)

        cursor.execute(
            """UPDATE complaints
               SET department = ?
               WHERE id = ? AND department = 'Not Assigned'""",
            (department, complaint_id)
        )

    conn.commit()
    conn.close()


def fix_complaint_one_department():
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute(
        "UPDATE complaints SET department = ? WHERE id = ?",
        ("Sanitation Department, Maintenance Department", 1)
    )

    conn.commit()
    conn.close()


def fix_complaint_six_department():
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute(
        "UPDATE complaints SET department = ? WHERE id = ?",
        ("Sanitation Department, Maintenance Department", 6)
    )

    conn.commit()
    conn.close()


def create_database():
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS complaints (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            institution TEXT NOT NULL,
            description TEXT NOT NULL,
            status TEXT DEFAULT 'Submitted'
        )
    """)

    cursor.execute("PRAGMA table_info(complaints)")
    columns = [column[1] for column in cursor.fetchall()]

    if "department" not in columns:
        cursor.execute(
            "ALTER TABLE complaints ADD COLUMN department TEXT DEFAULT 'Not Assigned'"
        )

    cursor.execute("PRAGMA table_info(complaints)")
    columns = [column[1] for column in cursor.fetchall()]

    if "solution" not in columns:
        cursor.execute(
            "ALTER TABLE complaints ADD COLUMN solution TEXT DEFAULT 'Not Updated'"
        )

    cursor.execute("PRAGMA table_info(complaints)")
    columns = [column[1] for column in cursor.fetchall()]

    if "category" not in columns:
        cursor.execute(
            "ALTER TABLE complaints ADD COLUMN category TEXT DEFAULT 'Other'"
        )

    # Add complaint submission date
    cursor.execute("PRAGMA table_info(complaints)")
    columns = [column[1] for column in cursor.fetchall()]

    if "created_at" not in columns:
        cursor.execute(
            "ALTER TABLE complaints ADD COLUMN created_at TEXT"
        )

    # Give existing complaints a date if they do not have one
    cursor.execute("""
        UPDATE complaints
        SET created_at = date('now', 'localtime')
        WHERE created_at IS NULL OR created_at = ''
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            complaint_id INTEGER NOT NULL,
            sender TEXT NOT NULL,
            message TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS status_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            complaint_id INTEGER NOT NULL,
            old_status TEXT,
            new_status TEXT NOT NULL,
            changed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    conn.commit()
    conn.close()


@app.route("/")
def home():
    return render_template("index.html")


@app.route("/complaint")
def complaint():
    return render_template("complaint.html")


@app.route("/track")
def track():
    return render_template("track.html")


@app.route("/management")
def management():
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT id, institution, description, status,
               department, solution, category, created_at
        FROM complaints
        ORDER BY id
    """)

    complaints = cursor.fetchall()

    departments = [
        "Sanitation Department",
        "Maintenance Department",
        "Review Committee",
        "Academic Department",
        "Transportation Department",
        "Hostel Department"
    ]

    department_complaints = {}

    for department in departments:
        department_complaints[department] = [
            complaint for complaint in complaints
            if department in (complaint[4] or "").split(", ")
        ]

    conn.close()

    return render_template(
        "management.html",
        complaints=complaints,
        department_complaints=department_complaints
    )


@app.route("/submit_complaint", methods=["POST"])
def submit_complaint():
    institution = request.form["institution"]
    description = request.form["description"]

    category = detect_category(description)
    department = detect_department(category)

    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("""
        INSERT INTO complaints
        (institution, description, category, department, created_at)
        VALUES (?, ?, ?, ?, date('now', 'localtime'))
    """, (institution, description, category, department))

    complaint_id = cursor.lastrowid

    cursor.execute("""
        INSERT INTO status_history
        (complaint_id, old_status, new_status)
        VALUES (?, ?, ?)
    """, (complaint_id, None, "Submitted"))

    conn.commit()
    conn.close()

    return "Your complaint has been saved successfully! <a href='/'>Back to Home</a>"


@app.route("/track_complaint", methods=["POST"])
def track_complaint():
    complaint_id = request.form["complaint_id"]

    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute(
        "SELECT * FROM complaints WHERE id = ?",
        (complaint_id,)
    )

    complaint = cursor.fetchone()

    cursor.execute("""
        SELECT old_status, new_status, changed_at
        FROM status_history
        WHERE complaint_id = ?
        ORDER BY changed_at, id
    """, (complaint_id,))

    history = cursor.fetchall()

    conn.close()

    if complaint:
        return render_template(
            "track_result.html",
            complaint=complaint,
            history=history
        )

    return "No complaint found with this ID."


@app.route("/assign_department/<int:complaint_id>", methods=["POST"])
def assign_department(complaint_id):
    department = request.form["department"]

    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute(
        "UPDATE complaints SET department = ? WHERE id = ?",
        (department, complaint_id)
    )

    conn.commit()
    conn.close()

    return "Department assigned successfully! <a href='/management'>Back to Dashboard</a>"


@app.route("/update_status/<int:complaint_id>", methods=["POST"])
def update_status(complaint_id):
    status = request.form["status"]

    allowed_statuses = [
        "Submitted",
        "Assigned",
        "Under Investigation",
        "Action In Progress",
        "Solution Proposed"
    ]

    if status not in allowed_statuses:
        return "Invalid status!"

    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute(
        "SELECT status FROM complaints WHERE id = ?",
        (complaint_id,)
    )

    result = cursor.fetchone()

    if result:
        old_status = result[0]

        if old_status != status:
            cursor.execute(
                "UPDATE complaints SET status = ? WHERE id = ?",
                (status, complaint_id)
            )

            cursor.execute("""
                INSERT INTO status_history
                (complaint_id, old_status, new_status)
                VALUES (?, ?, ?)
            """, (complaint_id, old_status, status))

    conn.commit()
    conn.close()

    return "Status updated successfully! <a href='/management'>Back to Dashboard</a>"


@app.route("/update_solution/<int:complaint_id>", methods=["POST"])
def update_solution(complaint_id):
    solution = request.form["solution"]

    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute(
        "UPDATE complaints SET solution = ? WHERE id = ?",
        (solution, complaint_id)
    )

    conn.commit()
    conn.close()

    return "Solution saved successfully! <a href='/management'>Back to Dashboard</a>"


@app.route("/verify_solution/<int:complaint_id>", methods=["POST"])
def verify_solution(complaint_id):
    decision = request.form["decision"]

    if decision == "Accept":
        status = "Resolved"
    elif decision == "Reject":
        status = "Reopened"
    else:
        return "Invalid decision!"

    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute(
        "SELECT status FROM complaints WHERE id = ?",
        (complaint_id,)
    )

    result = cursor.fetchone()

    if result:
        old_status = result[0]

        if old_status != status:
            cursor.execute(
                "UPDATE complaints SET status = ? WHERE id = ?",
                (status, complaint_id)
            )

            cursor.execute("""
                INSERT INTO status_history
                (complaint_id, old_status, new_status)
                VALUES (?, ?, ?)
            """, (complaint_id, old_status, status))

    conn.commit()
    conn.close()

    return "Your response has been saved! <a href='/'>Back to Home</a>"


@app.route("/messages/<int:complaint_id>", methods=["GET", "POST"])
def messages(complaint_id):
    conn = get_db_connection()
    cursor = conn.cursor()

    if request.method == "POST":
        sender = request.form["sender"]
        message = request.form["message"]

        cursor.execute("""
            INSERT INTO messages (complaint_id, sender, message)
            VALUES (?, ?, ?)
        """, (complaint_id, sender, message))

        conn.commit()

    cursor.execute(
        "SELECT * FROM messages WHERE complaint_id = ? ORDER BY created_at",
        (complaint_id,)
    )

    all_messages = cursor.fetchall()
    conn.close()

    return render_template(
        "messages.html",
        messages=all_messages,
        complaint_id=complaint_id
    )


@app.route("/department/<department_name>")
def department_dashboard(department_name):
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT id, institution, description, status,
               department, solution, category
        FROM complaints
    """)

    all_complaints = cursor.fetchall()

    department_complaints = [
        complaint for complaint in all_complaints
        if department_name in (complaint[4] or "").split(", ")
    ]

    conn.close()

    return render_template(
        "department.html",
        department=department_name,
        complaints=department_complaints
    )


@app.route("/department_update_status/<int:complaint_id>", methods=["POST"])
def department_update_status(complaint_id):
    status = request.form["status"]

    allowed_statuses = [
        "Assigned",
        "Under Investigation",
        "Action In Progress",
        "Solution Proposed"
    ]

    if status not in allowed_statuses:
        return "Invalid status!"

    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute(
        "SELECT status FROM complaints WHERE id = ?",
        (complaint_id,)
    )

    result = cursor.fetchone()

    if result:
        old_status = result[0]

        if old_status != status:
            cursor.execute(
                "UPDATE complaints SET status = ? WHERE id = ?",
                (status, complaint_id)
            )

            cursor.execute("""
                INSERT INTO status_history
                (complaint_id, old_status, new_status)
                VALUES (?, ?, ?)
            """, (complaint_id, old_status, status))

    conn.commit()
    conn.close()

    return "Status updated successfully! <a href='/management'>Back to Dashboard</a>"


def view_complaints():
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM complaints")
    complaints = cursor.fetchall()

    print("ALL COMPLAINTS:", complaints)

    conn.close()
@app.route("/export_complaints")
def export_complaints():

    conn = sqlite3.connect("fearless_voice.db")
    cursor = conn.cursor()

    cursor.execute("""
        SELECT id, institution, description, status, department,
               solution, category, created_at
        FROM complaints
        ORDER BY id
    """)

    complaints = cursor.fetchall()
    conn.close()

    output = io.StringIO()
    writer = csv.writer(output)

    writer.writerow([
        "Complaint ID",
        "Institution",
        "Description",
        "Status",
        "Department",
        "Solution",
        "Category",
        "Submitted Date"
    ])

    writer.writerows(complaints)

    response = make_response("\ufeff" + output.getvalue())
    response.headers["Content-Disposition"] = "attachment; filename=fearless_voice_complaints.csv"
    response.headers["Content-Type"] = "text/csv; charset=utf-8"

    return response


if __name__ == "__main__":
    create_database()
    update_old_categories()
    update_old_departments()
    fix_complaint_one_department()
    fix_complaint_six_department()
    view_complaints()
    app.run(debug=True)

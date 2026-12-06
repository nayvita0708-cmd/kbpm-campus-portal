import os
import re
import secrets
import sqlite3
import smtplib
from datetime import datetime
from functools import wraps
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

from flask import (
    Flask, render_template, request, redirect, url_for,
    session, flash, send_from_directory, abort, g
)
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

# ==========================================
# CONFIGURATION & SECURITY SETTINGS
# ==========================================
app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "kbpm_pandharpur_bca_2026_super_secret_key")

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
DB_PATH = os.path.join(BASE_DIR, "kbpm_campus.db")
UPLOAD_FOLDER = os.path.join(BASE_DIR, "static", "uploads")
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024  # 5 MB limit as per PDF report
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

ALLOWED_EXTENSIONS = {"pdf", "doc", "docx", "ppt", "pptx", "txt", "png", "jpg", "jpeg"}

# Email Notification Configuration
NOTIFY_EMAIL = "nayvita0708@gmail.com"
SMTP_SERVER = "smtp.gmail.com"
SMTP_PORT = 587
SMTP_USER = os.environ.get("SMTP_USER", "nayvita0708@gmail.com")
# Generate a 16-char Google App Password in your Google Account -> Security -> App Passwords
SMTP_PASSWORD = os.environ.get("SMTP_PASSWORD", "")


# ==========================================
# DATABASE CONNECTION & INITIALIZATION
# ==========================================
def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(error):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()

    # 1. Users Table (Admin/HOD, Faculty, Student)
    c.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            full_name TEXT NOT NULL,
            email TEXT NOT NULL,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL CHECK(role IN ('admin', 'faculty', 'student')),
            class_name TEXT DEFAULT 'BCA',
            created_at TEXT NOT NULL
        )
    """)

    # 2. Circulars Table
    c.execute("""
        CREATE TABLE IF NOT EXISTS circulars (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            description TEXT NOT NULL,
            category TEXT NOT NULL,
            file_name TEXT,
            posted_by TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    """)

    # 3. Course Notes & Materials Table
    c.execute("""
        CREATE TABLE IF NOT EXISTS course_notes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            subject TEXT NOT NULL,
            class_name TEXT NOT NULL,
            faculty_name TEXT NOT NULL,
            file_name TEXT NOT NULL,
            description TEXT,
            created_at TEXT NOT NULL
        )
    """)

    # 4. Helpdesk Tickets Table
    c.execute("""
        CREATE TABLE IF NOT EXISTS tickets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ticket_ref TEXT UNIQUE NOT NULL,
            student_name TEXT NOT NULL,
            student_email TEXT NOT NULL,
            subject TEXT NOT NULL,
            category TEXT NOT NULL,
            query_text TEXT NOT NULL,
            response_text TEXT DEFAULT 'Awaiting review from BCA Department.',
            status TEXT DEFAULT 'Open' CHECK(status IN ('Open', 'In Progress', 'Resolved')),
            created_at TEXT NOT NULL
        )
    """)

    # Seed Default Accounts if empty
    c.execute("SELECT COUNT(*) FROM users")
    if c.fetchone()[0] == 0:
        now = datetime.now().strftime("%d %b %Y")
        default_users = [
            ("admin", "HOD & Admin (BCA Dept)", "nayvita0708@gmail.com", generate_password_hash("Admin@123"), "admin", "Department"),
            ("faculty", "Prof. S. P. Gade", "gade.faculty@kbpm.edu.in", generate_password_hash("Faculty@123"), "faculty", "Faculty"),
            ("4017", "Nivedita Chandgude", "nayvita0708@gmail.com", generate_password_hash("Student@123"), "student", "BCA-II")
        ]
        c.executemany(
            "INSERT INTO users (username, full_name, email, password_hash, role, class_name, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            [(u[0], u[1], u[2], u[3], u[4], u[5], now) for u in default_users]
        )

    # Seed Sample Circulars matching PDF Output Design
    c.execute("SELECT COUNT(*) FROM circulars")
    if c.fetchone()[0] == 0:
        sample_circulars = [
            ("BCA Internal Exam Schedule", "Internal Continuous Evaluation (CIE) timetable for BCA-I, II, and III.", "Examination", "", "HOD BCA", "10 Jan 2027"),
            ("Guest Lecture on Web Technologies", "Special workshop on Full-Stack Web Security at Rayat Auditorium.", "Event", "", "Prof. S. P. Gade", "08 Jan 2027"),
            ("Holiday Notice - Makar Sankranti", "College remains closed on account of Makar Sankranti.", "General", "", "Principal Office", "06 Jan 2027"),
            ("BCA Practical & Viva Voce Timetable", "External practical examination schedule for Sem-IV lab courses.", "Practical", "", "HOD BCA", "12 Jan 2027")
        ]
        c.executemany(
            "INSERT INTO circulars (title, description, category, file_name, posted_by, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            sample_circulars
        )

    # Seed Sample Study Materials matching PDF Output Design
    c.execute("SELECT COUNT(*) FROM course_notes")
    if c.fetchone()[0] == 0:
        sample_notes = [
            ("Python Programming", "BCA-II", "Prof. S. P. Gade", "Python_Notes.pdf", "Complete unit-wise Python Flask & OOP notes.", "05 Jan 2027"),
            ("Web Development", "BCA-II", "Faculty", "Web_Development_Notes.pdf", "HTML5, CSS3, JS & responsive design handbook.", "06 Jan 2027"),
            ("DBMS", "BCA-II", "Faculty", "DBMS_Lab_Manual.pdf", "SQLite & RDBMS normalization lab manual.", "07 Jan 2027")
        ]
        c.executemany(
            "INSERT INTO course_notes (subject, class_name, faculty_name, file_name, description, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            sample_notes
        )

    # Seed Sample Tickets matching PDF Output Design
    c.execute("SELECT COUNT(*) FROM tickets")
    if c.fetchone()[0] == 0:
        sample_tickets = [
            ("#TK1001", "Nivedita Chandgude", "nayvita0708@gmail.com", "Need BCA syllabus copy", "Academic", "Please upload updated NEP 2020 BCA-II syllabus PDF.", "Syllabus copy is being verified by BOS coordinator.", "In Progress", "09 Jan 2027"),
            ("#TK1000", "Rohan Patil", "rohan@student.kbpm.in", "Lab system not working", "Facility", "PC-14 in Computer Lab 2 has Python environment issue.", "Lab technician resolved the issue and reinstalled Python.", "Resolved", "07 Jan 2027")
        ]
        c.executemany(
            "INSERT INTO tickets (ticket_ref, student_name, student_email, subject, category, query_text, response_text, status, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            sample_tickets
        )

    conn.commit()
    conn.close()


# ==========================================
# SECURITY HELPERS (CSRF, RBAC, HEADERS)
# ==========================================
def generate_csrf_token():
    if "_csrf_token" not in session:
        session["_csrf_token"] = secrets.token_hex(32)
    return session["_csrf_token"]


app.jinja_env.globals["csrf_token"] = generate_csrf_token


@app.before_request
def csrf_protect():
    if request.method == "POST":
        token = session.get("_csrf_token")
        form_token = request.form.get("csrf_token")
        if not token or not form_token or not secrets.compare_digest(token, form_token):
            abort(403, description="CSRF Validation Failed. Refresh and try again.")


@app.after_request
def add_security_headers(response):
    response.headers["X-Frame-Options"] = "SAMEORIGIN"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; "
        "style-src 'self' 'unsafe-inline' https://cdnjs.cloudflare.com https://fonts.googleapis.com; "
        "font-src 'self' https://cdnjs.cloudflare.com https://fonts.gstatic.com; "
        "script-src 'self' 'unsafe-inline'; "
        "img-src 'self' data:;"
    )
    return response


def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def login_required(roles=None):
    def decorator(f):
        @wraps(f)
        def wrapped(*args, **kwargs):
            if "user_id" not in session:
                flash("Please login to access this section.", "warning")
                return redirect(url_for("login"))
            if roles and session.get("role") not in roles:
                flash("Access denied: Insufficient permissions.", "danger")
                return redirect(url_for("index"))
            return f(*args, **kwargs)
        return wrapped
    return decorator


# ==========================================
# EMAIL NOTIFICATION SERVICE
# ==========================================
def send_email_notification(subject, body_html):
    """Sends automated alert to nayvita0708@gmail.com"""
    if not SMTP_PASSWORD:
        print(f"[EMAIL LOG - Configure SMTP_PASSWORD to send live]\nTo: {NOTIFY_EMAIL}\nSubject: {subject}\n")
        return False

    try:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = f"[KBPM Portal] {subject}"
        msg["From"] = SMTP_USER
        msg["To"] = NOTIFY_EMAIL
        msg.attach(MIMEText(body_html, "html"))

        with smtplib.SMTP(SMTP_SERVER, SMTP_PORT) as server:
            server.starttls()
            server.login(SMTP_USER, SMTP_PASSWORD)
            server.sendmail(SMTP_USER, NOTIFY_EMAIL, msg.as_string())
        return True
    except Exception as e:
        print(f"Email notification error: {e}")
        return False


# ==========================================
# PUBLIC & STUDENT ROUTES
# ==========================================
@app.route("/")
def index():
    db = get_db()
    latest_circulars = db.execute("SELECT * FROM circulars ORDER BY id DESC LIMIT 3").fetchall()
    latest_notes = db.execute("SELECT * FROM course_notes ORDER BY id DESC LIMIT 3").fetchall()
    return render_template("index.html", circulars=latest_circulars, notes=latest_notes)


@app.route("/circulars")
def circulars():
    db = get_db()
    category = request.args.get("category", "All")
    if category and category != "All":
        rows = db.execute("SELECT * FROM circulars WHERE category = ? ORDER BY id DESC", (category,)).fetchall()
    else:
        rows = db.execute("SELECT * FROM circulars ORDER BY id DESC").fetchall()
    return render_template("circulars.html", circulars=rows, selected_category=category)


@app.route("/materials")
def materials():
    db = get_db()
    search_q = request.args.get("q", "").strip()
    if search_q:
        like_q = f"%{search_q}%"
        rows = db.execute(
            "SELECT * FROM course_notes WHERE subject LIKE ? OR class_name LIKE ? OR faculty_name LIKE ? OR file_name LIKE ? ORDER BY id DESC",
            (like_q, like_q, like_q, like_q)
        ).fetchall()
    else:
        rows = db.execute("SELECT * FROM course_notes ORDER BY id DESC").fetchall()
    return render_template("materials.html", materials=rows, search_q=search_q)


@app.route("/download/<path:filename>")
def download_file(filename):
    safe_name = secure_filename(filename)
    file_path = os.path.join(app.config["UPLOAD_FOLDER"], safe_name)
    if os.path.exists(file_path):
        return send_from_directory(app.config["UPLOAD_FOLDER"], safe_name, as_attachment=True)
    flash("Sample demo document selected. Upload a live PDF via Faculty/Admin panel to download actual files.", "info")
    return redirect(request.referrer or url_for("index"))


@app.route("/helpdesk", methods=["GET", "POST"])
def helpdesk():
    db = get_db()
    if request.method == "POST":
        student_name = request.form.get("student_name", "").strip() or session.get("full_name", "BCA Student")
        student_email = request.form.get("student_email", "").strip() or session.get("email", "student@kbpm.edu.in")
        subject = request.form.get("subject", "").strip()
        category = request.form.get("category", "Academic").strip()
        query_text = request.form.get("query_text", "").strip()

        if not subject or not query_text:
            flash("Please fill in both Subject and Message fields.", "danger")
            return redirect(url_for("helpdesk"))

        last_row = db.execute("SELECT id FROM tickets ORDER BY id DESC LIMIT 1").fetchone()
        next_num = 1000 + (last_row["id"] + 1 if last_row else 1)
        ticket_ref = f"#TK{next_num}"
        created_at = datetime.now().strftime("%d %b %Y")

        db.execute(
            """INSERT INTO tickets (ticket_ref, student_name, student_email, subject, category, query_text, status, created_at)
               VALUES (?, ?, ?, ?, ?, ?, 'Open', ?)""",
            (ticket_ref, student_name, student_email, subject, category, query_text, created_at)
        )
        db.commit()

        # Notify nayvita0708@gmail.com
        send_email_notification(
            f"New Student Ticket {ticket_ref}: {subject}",
            f"""
            <h3>New Helpdesk Submission - KBPM BCA Portal</h3>
            <p><b>Ticket ID:</b> {ticket_ref}</p>
            <p><b>Student:</b> {student_name} ({student_email})</p>
            <p><b>Category:</b> {category}</p>
            <p><b>Subject:</b> {subject}</p>
            <p><b>Query:</b><br>{query_text}</p>
            """
        )

        flash(f"Ticket submitted successfully! Your Ticket Reference is {ticket_ref}", "success")
        return redirect(url_for("tickets"))

    return render_template("helpdesk.html")


@app.route("/tickets")
def tickets():
    db = get_db()
    ref_search = request.args.get("ref", "").strip()
    if ref_search:
        rows = db.execute("SELECT * FROM tickets WHERE ticket_ref LIKE ? ORDER BY id DESC", (f"%{ref_search}%",)).fetchall()
    else:
        rows = db.execute("SELECT * FROM tickets ORDER BY id DESC").fetchall()
    return render_template("tickets.html", tickets=rows, ref_search=ref_search)


# ==========================================
# AUTHENTICATION (LOGIN, REGISTER, LOGOUT)
# ==========================================
@app.route("/login", methods=["GET", "POST"])
def login():
    db = get_db()
    if request.method == "POST":
        action = request.form.get("action", "login")

        if action == "register":
            username = request.form.get("username", "").strip()
            full_name = request.form.get("full_name", "").strip()
            email = request.form.get("email", "").strip()
            class_name = request.form.get("class_name", "BCA-II").strip()
            password = request.form.get("password", "")

            if not username or not full_name or not email or len(password) < 6:
                flash("All fields are required and password must be at least 6 characters.", "danger")
                return redirect(url_for("login"))

            existing = db.execute("SELECT id FROM users WHERE username = ?", (username,)).fetchone()
            if existing:
                flash("Username or Roll Number already registered.", "danger")
                return redirect(url_for("login"))

            db.execute(
                "INSERT INTO users (username, full_name, email, password_hash, role, class_name, created_at) VALUES (?, ?, ?, ?, 'student', ?, ?)",
                (username, full_name, email, generate_password_hash(password), class_name, datetime.now().strftime("%d %b %Y"))
            )
            db.commit()
            flash("Student registration successful! Please log in.", "success")
            return redirect(url_for("login"))

        # Standard Login
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        user = db.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()

        if user and check_password_hash(user["password_hash"], password):
            session["user_id"] = user["id"]
            session["username"] = user["username"]
            session["full_name"] = user["full_name"]
            session["email"] = user["email"]
            session["role"] = user["role"]
            flash(f"Welcome back, {user['full_name']}!", "success")

            if user["role"] == "admin":
                return redirect(url_for("admin_dashboard"))
            elif user["role"] == "faculty":
                return redirect(url_for("faculty_dashboard"))
            return redirect(url_for("index"))

        flash("Invalid username or password.", "danger")

    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out securely.", "info")
    return redirect(url_for("index"))


# ==========================================
# FACULTY PANEL ROUTES
# ==========================================
@app.route("/faculty", methods=["GET", "POST"])
@login_required(roles=["faculty", "admin"])
def faculty_dashboard():
    db = get_db()

    if request.method == "POST":
        subject = request.form.get("subject", "").strip()
        class_name = request.form.get("class_name", "BCA-II").strip()
        description = request.form.get("description", "").strip()
        file = request.files.get("material_file")

        if not subject or not file or file.filename == "":
            flash("Subject name and a valid document file are required.", "danger")
            return redirect(url_for("faculty_dashboard"))

        if not allowed_file(file.filename):
            flash("Invalid file type! Allowed: PDF, DOC, DOCX, PPT, PPTX, PNG, JPG.", "danger")
            return redirect(url_for("faculty_dashboard"))

        filename = secure_filename(file.filename)
        file.save(os.path.join(app.config["UPLOAD_FOLDER"], filename))

        faculty_name = session.get("full_name", "Faculty")
        created_at = datetime.now().strftime("%d %b %Y")

        db.execute(
            "INSERT INTO course_notes (subject, class_name, faculty_name, file_name, description, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (subject, class_name, faculty_name, filename, description, created_at)
        )
        db.commit()

        # Email Alert to nayvita0708@gmail.com
        send_email_notification(
            f"New Study Material Uploaded: {subject} ({class_name})",
            f"""
            <h3>New Study Material Added - KBPM BCA Portal</h3>
            <p><b>Subject:</b> {subject} ({class_name})</p>
            <p><b>Uploaded By:</b> {faculty_name}</p>
            <p><b>File:</b> {filename}</p>
            <p><b>Description:</b> {description}</p>
            """
        )

        flash("Study material uploaded and published successfully!", "success")
        return redirect(url_for("faculty_dashboard"))

    my_materials = db.execute("SELECT * FROM course_notes ORDER BY id DESC").fetchall()
    circulars_count = db.execute("SELECT COUNT(*) FROM circulars").fetchone()[0]
    pending_tickets = db.execute("SELECT COUNT(*) FROM tickets WHERE status != 'Resolved'").fetchone()[0]

    return render_template(
        "faculty.html",
        materials=my_materials,
        circulars_count=circulars_count,
        pending_tickets=pending_tickets
    )


# ==========================================
# ADMIN & HOD DASHBOARD ROUTES
# ==========================================
@app.route("/admin")
@login_required(roles=["admin"])
def admin_dashboard():
    db = get_db()
    stats = {
        "users": db.execute("SELECT COUNT(*) FROM users").fetchone()[0],
        "circulars": db.execute("SELECT COUNT(*) FROM circulars").fetchone()[0],
        "materials": db.execute("SELECT COUNT(*) FROM course_notes").fetchone()[0],
        "open_tickets": db.execute("SELECT COUNT(*) FROM tickets WHERE status != 'Resolved'").fetchone()[0]
    }
    circulars_list = db.execute("SELECT * FROM circulars ORDER BY id DESC").fetchall()
    materials_list = db.execute("SELECT * FROM course_notes ORDER BY id DESC").fetchall()
    tickets_list = db.execute("SELECT * FROM tickets ORDER BY id DESC").fetchall()
    users_list = db.execute("SELECT id, username, full_name, email, role, class_name FROM users ORDER BY id DESC").fetchall()

    return render_template(
        "admin.html",
        stats=stats,
        circulars=circulars_list,
        materials=materials_list,
        tickets=tickets_list,
        users=users_list
    )


@app.route("/admin/circular/add", methods=["POST"])
@login_required(roles=["admin"])
def add_circular():
    db = get_db()
    title = request.form.get("title", "").strip()
    category = request.form.get("category", "General").strip()
    description = request.form.get("description", "").strip()
    file = request.files.get("circular_file")

    if not title:
        flash("Circular title is required.", "danger")
        return redirect(url_for("admin_dashboard"))

    filename = ""
    if file and file.filename != "":
        if allowed_file(file.filename):
            filename = secure_filename(file.filename)
            file.save(os.path.join(app.config["UPLOAD_FOLDER"], filename))
        else:
            flash("Unsupported file attachment type.", "danger")
            return redirect(url_for("admin_dashboard"))

    db.execute(
        "INSERT INTO circulars (title, description, category, file_name, posted_by, created_at) VALUES (?, ?, ?, ?, ?, ?)",
        (title, description, category, filename, session.get("full_name", "HOD BCA"), datetime.now().strftime("%d %b %Y"))
    )
    db.commit()
    flash("New circular published successfully!", "success")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/ticket/update/<int:ticket_id>", methods=["POST"])
@login_required(roles=["admin"])
def update_ticket(ticket_id):
    db = get_db()
    status = request.form.get("status", "In Progress")
    response_text = request.form.get("response_text", "").strip()
    db.execute(
        "UPDATE tickets SET status = ?, response_text = ? WHERE id = ?",
        (status, response_text, ticket_id)
    )
    db.commit()
    flash("Ticket response and status updated!", "success")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/user/add", methods=["POST"])
@login_required(roles=["admin"])
def add_staff_user():
    """Allows HOD/Admin to add Faculty or Co-Admin accounts"""
    db = get_db()
    username = request.form.get("username", "").strip()
    full_name = request.form.get("full_name", "").strip()
    email = request.form.get("email", "").strip()
    role = request.form.get("role", "faculty")
    password = request.form.get("password", "")

    if not username or not full_name or len(password) < 6:
        flash("Please provide valid user details and password (min 6 chars).", "danger")
        return redirect(url_for("admin_dashboard"))

    try:
        db.execute(
            "INSERT INTO users (username, full_name, email, password_hash, role, class_name, created_at) VALUES (?, ?, ?, ?, ?, 'BCA Dept', ?)",
            (username, full_name, email, generate_password_hash(password), role, datetime.now().strftime("%d %b %Y"))
        )
        db.commit()
        flash(f"New {role.upper()} account created for {full_name}!", "success")
    except sqlite3.IntegrityError:
        flash("Username already exists.", "danger")

    return redirect(url_for("admin_dashboard"))


@app.route("/admin/delete/<string:item_type>/<int:item_id>", methods=["POST"])
@login_required(roles=["admin"])
def delete_item(item_type, item_id):
    db = get_db()
    table_map = {
        "circular": "circulars",
        "material": "course_notes",
        "ticket": "tickets"
    }
    if item_type in table_map:
        db.execute(f"DELETE FROM {table_map[item_type]} WHERE id = ?", (item_id,))
        db.commit()
        flash(f"{item_type.capitalize()} deleted successfully.", "info")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/backup")
@login_required(roles=["admin"])
def backup_database():
    """Downloads a full SQLite backup file for HOD/Admin recovery"""
    return send_from_directory(BASE_DIR, "kbpm_campus.db", as_attachment=True)


# Initialize database on startup
init_db()

if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=5000)
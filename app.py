import os
import sqlite3
import json
import uuid
from functools import wraps
from datetime import datetime
from flask import Flask, render_template, request, redirect, url_for, session, flash, g
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
DATABASE = os.path.join(BASE_DIR, "creativepulse.db")
UPLOAD_FOLDER = os.path.join(BASE_DIR, "static", "uploads", "equipment")
ALLOWED_IMAGE_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}
MAX_PHOTOS_PER_APPLICATION = 6
EQUIPMENT_OPTIONS = [
    "Camera", "Camera lenses", "Smartphone", "Microphone", "Wireless microphone",
    "Tripod / Gimbal", "Lighting / Softbox", "Drone", "Laptop / Editing PC",
    "Audio recorder", "Memory cards / Storage", "Other equipment",
]
# Scoring: each criterion's maximum (the five add up to MAX_SCORE)
SCORE_LIMITS = {"quality": 4000, "participation": 2500, "creativity": 1500, "commitment": 1000, "teamwork": 1000}
MAX_SCORE = sum(SCORE_LIMITS.values())  # 10000
MEMBER_DETAIL_COLUMNS = {
    "phone": "TEXT DEFAULT ''",
    "location": "TEXT DEFAULT ''",
    "portfolio": "TEXT DEFAULT ''",
    "experience": "TEXT DEFAULT ''",
    "skills": "TEXT DEFAULT ''",
    "equipment": "TEXT DEFAULT '[]'",
    "equipment_notes": "TEXT DEFAULT ''",
    "photo_filenames": "TEXT DEFAULT '[]'",
}

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "change-this-secret-key-before-deployment")
app.config["MAX_CONTENT_LENGTH"] = 32 * 1024 * 1024
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DATABASE)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db

@app.teardown_appcontext
def close_db(error=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()

def init_db():
    db = sqlite3.connect(DATABASE)
    db.execute("PRAGMA foreign_keys = ON")
    db.executescript("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        email TEXT NOT NULL UNIQUE,
        password_hash TEXT NOT NULL,
        role TEXT NOT NULL CHECK(role IN ('admin','member')) DEFAULT 'member',
        specialty TEXT DEFAULT '',
        created_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS projects (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        description TEXT DEFAULT '',
        category TEXT DEFAULT 'Photography',
        status TEXT NOT NULL DEFAULT 'In progress',
        deadline TEXT DEFAULT '',
        created_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS project_members (
        project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        PRIMARY KEY(project_id, user_id)
    );
    CREATE TABLE IF NOT EXISTS evaluations (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        evaluator_id INTEGER NOT NULL REFERENCES users(id),
        quality INTEGER NOT NULL,
        participation INTEGER NOT NULL,
        creativity INTEGER NOT NULL,
        commitment INTEGER NOT NULL,
        teamwork INTEGER NOT NULL,
        feedback TEXT DEFAULT '',
        created_at TEXT NOT NULL,
        UNIQUE(project_id, user_id)
    );
    CREATE TABLE IF NOT EXISTS member_applications (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        email TEXT NOT NULL COLLATE NOCASE UNIQUE,
        password_hash TEXT NOT NULL,
        phone TEXT DEFAULT '',
        location TEXT DEFAULT '',
        specialty TEXT DEFAULT '',
        experience TEXT DEFAULT '',
        skills TEXT DEFAULT '',
        equipment TEXT DEFAULT '[]',
        equipment_notes TEXT DEFAULT '',
        photo_filenames TEXT DEFAULT '[]',
        status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','accepted','rejected')),
        created_at TEXT NOT NULL,
        reviewed_at TEXT DEFAULT '',
        reviewed_by INTEGER REFERENCES users(id),
        user_id INTEGER REFERENCES users(id)
    );
    """)
    # Add the member-detail columns to databases created before they existed
    existing_cols = {row[1] for row in db.execute("PRAGMA table_info(users)")}
    for col, definition in MEMBER_DETAIL_COLUMNS.items():
        if col not in existing_cols:
            db.execute(f"ALTER TABLE users ADD COLUMN {col} {definition}")
    # One-time move of old evaluations from the /100 scale to the /10000 scale
    if db.execute("PRAGMA user_version").fetchone()[0] < 1:
        db.execute("""UPDATE evaluations SET quality=quality*100, participation=participation*100,
                      creativity=creativity*100, commitment=commitment*100, teamwork=teamwork*100""")
        db.execute("PRAGMA user_version = 1")
    count = db.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    if count == 0:
        db.execute(
            "INSERT INTO users(name,email,password_hash,role,specialty,created_at) VALUES(?,?,?,?,?,?)",
            ("VALIDO Admin", "admin@creativepulse.local",
             generate_password_hash("Admin123!"), "admin", "Team Manager",
             datetime.now().isoformat(timespec="seconds"))
        )
    db.commit()
    db.close()


# Initialize the database when the application starts.
# This is important because production servers such as Gunicorn import app.py
# instead of running it as the main script.
init_db()


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get("user_id"):
            return redirect(url_for("login"))
        return fn(*args, **kwargs)
    return wrapper

def admin_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get("user_id"):
            return redirect(url_for("login"))
        if session.get("role") != "admin":
            flash("You don't have permission to access that page.", "error")
            return redirect(url_for("dashboard"))
        return fn(*args, **kwargs)
    return wrapper

@app.template_filter("pts")
def format_points(value):
    try:
        return f"{float(value):,.0f}"
    except (TypeError, ValueError):
        return "0"

@app.context_processor
def inject_scoring():
    return {"max_score": MAX_SCORE, "score_limits": SCORE_LIMITS, "equipment_options": EQUIPMENT_OPTIONS}

@app.context_processor
def inject_user():
    return {"current_user": get_db().execute(
        "SELECT * FROM users WHERE id=?", (session.get("user_id"),)
    ).fetchone() if session.get("user_id") else None}

@app.route("/")
def home():
    return redirect(url_for("dashboard") if session.get("user_id") else url_for("login"))

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        user = get_db().execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
        if user and check_password_hash(user["password_hash"], password):
            session.clear()
            session["user_id"] = user["id"]
            session["role"] = user["role"]
            flash(f"Welcome back, {user['name'].split()[0]}!", "success")
            return redirect(url_for("dashboard"))
        pending = get_db().execute("SELECT status FROM member_applications WHERE email=?", (email,)).fetchone()
        if pending and pending["status"] == "pending":
            flash("Your application is still waiting for admin approval.", "error")
        elif pending and pending["status"] == "rejected":
            flash("Your application was not approved. Please contact the admin for more information.", "error")
        else:
            flash("Invalid email or password.", "error")
    return render_template("login.html")

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        db = get_db()
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        phone = request.form.get("phone", "").strip()
        location = request.form.get("location", "").strip()
        specialty = request.form.get("specialty", "").strip()
        experience = request.form.get("experience", "").strip()
        skills = request.form.get("skills", "").strip()
        equipment = [item.strip() for item in request.form.getlist("equipment") if item.strip()]
        equipment_notes = request.form.get("equipment_notes", "").strip()
        photos = request.files.getlist("equipment_photos")
        photos = [photo for photo in photos if photo and photo.filename]

        if not name or not email or "@" not in email or len(password) < 8:
            flash("Please enter your name, a valid email, and a password of at least 8 characters.", "error")
            return render_template("register.html")
        if len(photos) > MAX_PHOTOS_PER_APPLICATION:
            flash(f"You can upload up to {MAX_PHOTOS_PER_APPLICATION} equipment photos.", "error")
            return render_template("register.html")
        for photo in photos:
            ext = photo.filename.rsplit(".", 1)[-1].lower() if "." in photo.filename else ""
            if ext not in ALLOWED_IMAGE_EXTENSIONS:
                flash("Equipment photos must be JPG, PNG, or WEBP files.", "error")
                return render_template("register.html")

        existing = db.execute("SELECT 1 FROM users WHERE email=? UNION SELECT 1 FROM member_applications WHERE email=?", (email, email)).fetchone()
        if existing:
            flash("This email is already registered or has an application under review.", "error")
            return render_template("register.html")

        saved_photos = []
        for photo in photos:
            ext = photo.filename.rsplit(".", 1)[-1].lower()
            filename = f"{uuid.uuid4().hex}.{ext}"
            photo.save(os.path.join(UPLOAD_FOLDER, filename))
            saved_photos.append(filename)
        try:
            db.execute("""INSERT INTO member_applications
                (name,email,password_hash,phone,location,specialty,experience,skills,equipment,equipment_notes,photo_filenames,created_at)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
                (name,email,generate_password_hash(password),phone,location,specialty,experience,skills,
                 json.dumps(equipment),equipment_notes,json.dumps(saved_photos),datetime.now().isoformat(timespec="seconds")))
            db.commit()
        except sqlite3.IntegrityError:
            for filename in saved_photos:
                try: os.remove(os.path.join(UPLOAD_FOLDER, filename))
                except OSError: pass
            flash("An application already exists for this email address.", "error")
            return render_template("register.html")
        flash("Your application has been submitted. You can sign in after the admin approves it.", "success")
        return redirect(url_for("login"))
    return render_template("register.html")

@app.route("/admin/applications")
@admin_required
def applications():
    rows = get_db().execute("SELECT * FROM member_applications ORDER BY CASE status WHEN 'pending' THEN 0 ELSE 1 END, created_at DESC").fetchall()
    return render_template("applications.html", applications=rows)

@app.route("/admin/applications/<int:application_id>")
@admin_required
def application_detail(application_id):
    application = get_db().execute("SELECT * FROM member_applications WHERE id=?", (application_id,)).fetchone()
    if not application:
        flash("Application not found.", "error")
        return redirect(url_for("applications"))
    return render_template("application_detail.html", application=application,
                           equipment=json.loads(application["equipment"] or "[]"),
                           photos=json.loads(application["photo_filenames"] or "[]"))

@app.route("/admin/applications/<int:application_id>/decision", methods=["POST"])
@admin_required
def decide_application(application_id):
    db = get_db()
    application = db.execute("SELECT * FROM member_applications WHERE id=?", (application_id,)).fetchone()
    decision = request.form.get("decision")
    if not application:
        flash("Application not found.", "error")
    elif application["status"] != "pending":
        flash("This application has already been reviewed.", "error")
    elif decision == "accept":
        try:
            cur = db.execute("""INSERT INTO users(name,email,password_hash,role,specialty,created_at,
                phone,location,experience,skills,equipment,equipment_notes,photo_filenames)
                VALUES(?,?,?,'member',?,?,?,?,?,?,?,?,?)""",
                (application["name"], application["email"], application["password_hash"],
                 application["specialty"] or application["skills"], datetime.now().isoformat(timespec="seconds"),
                 application["phone"], application["location"], application["experience"], application["skills"],
                 application["equipment"], application["equipment_notes"], application["photo_filenames"]))
            db.execute("""UPDATE member_applications SET status='accepted', reviewed_at=?, reviewed_by=?, user_id=? WHERE id=?""",
                       (datetime.now().isoformat(timespec="seconds"), session["user_id"], cur.lastrowid, application_id))
            db.commit()
            flash(f"{application['name']} has been accepted and can now sign in.", "success")
        except sqlite3.IntegrityError:
            db.rollback()
            flash("An account with this email already exists. The application was not changed.", "error")
    elif decision == "reject":
        db.execute("UPDATE member_applications SET status='rejected', reviewed_at=?, reviewed_by=? WHERE id=?",
                   (datetime.now().isoformat(timespec="seconds"), session["user_id"], application_id))
        db.commit()
        flash("The application has been rejected.", "success")
    else:
        flash("Invalid decision.", "error")
    return redirect(url_for("application_detail", application_id=application_id))

@app.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("login"))

@app.route("/dashboard")
@login_required
def dashboard():
    db = get_db()
    is_admin = session["role"] == "admin"
    uid = session["user_id"]
    if is_admin:
        members = db.execute("SELECT COUNT(*) FROM users WHERE role='member'").fetchone()[0]
        active_projects = db.execute("SELECT COUNT(*) FROM projects WHERE status='In progress'").fetchone()[0]
        avg_score = db.execute("SELECT AVG((quality+participation+creativity+commitment+teamwork)) FROM evaluations").fetchone()[0]
        recent = db.execute("""
            SELECT e.*, u.name AS member_name, p.title AS project_title
            FROM evaluations e JOIN users u ON u.id=e.user_id
            JOIN projects p ON p.id=e.project_id ORDER BY e.created_at DESC LIMIT 6
        """).fetchall()
        leaderboard = db.execute("""
            SELECT u.id,u.name,u.specialty,ROUND(AVG(e.quality+e.participation+e.creativity+e.commitment+e.teamwork),1) score,
            COUNT(e.id) projects_count
            FROM users u LEFT JOIN evaluations e ON e.user_id=u.id
            WHERE u.role='member' GROUP BY u.id ORDER BY score DESC, projects_count DESC LIMIT 5
        """).fetchall()
        project_count = db.execute("SELECT COUNT(*) FROM projects").fetchone()[0]
        personal_score = None
        cat_row = db.execute("SELECT AVG(quality),AVG(participation),AVG(creativity),AVG(commitment),AVG(teamwork) FROM evaluations").fetchone()
    else:
        members = None
        active_projects = db.execute("""
            SELECT COUNT(DISTINCT p.id) FROM projects p
            JOIN project_members pm ON pm.project_id=p.id
            WHERE pm.user_id=? AND p.status='In progress'
        """, (uid,)).fetchone()[0]
        row = db.execute("SELECT AVG(quality+participation+creativity+commitment+teamwork) FROM evaluations WHERE user_id=?", (uid,)).fetchone()
        personal_score = round(row[0], 1) if row[0] is not None else 0
        recent = db.execute("""
            SELECT e.*, p.title AS project_title FROM evaluations e
            JOIN projects p ON p.id=e.project_id
            WHERE e.user_id=? ORDER BY e.created_at DESC LIMIT 6
        """, (uid,)).fetchall()
        leaderboard = db.execute("""
            SELECT u.id,u.name,u.specialty,ROUND(AVG(e.quality+e.participation+e.creativity+e.commitment+e.teamwork),1) score,
            COUNT(e.id) projects_count
            FROM users u LEFT JOIN evaluations e ON e.user_id=u.id
            WHERE u.role='member' GROUP BY u.id ORDER BY score DESC, projects_count DESC LIMIT 5
        """).fetchall()
        project_count = db.execute("""
            SELECT COUNT(*) FROM project_members WHERE user_id=?
        """, (uid,)).fetchone()[0]
        avg_score = personal_score
        cat_row = db.execute("SELECT AVG(quality),AVG(participation),AVG(creativity),AVG(commitment),AVG(teamwork) FROM evaluations WHERE user_id=?", (uid,)).fetchone()
    category_avgs = [round(v) if v is not None else 0 for v in cat_row]
    return render_template("dashboard.html", is_admin=is_admin, members=members,
        active_projects=active_projects, avg_score=round(avg_score or 0),
        recent=recent, leaderboard=leaderboard, project_count=project_count,
        personal_score=personal_score, category_avgs=category_avgs)

@app.route("/members")
@admin_required
def members():
    rows = get_db().execute("""
        SELECT u.*, ROUND(AVG(e.quality+e.participation+e.creativity+e.commitment+e.teamwork),1) score,
        COUNT(e.id) evaluations_count
        FROM users u LEFT JOIN evaluations e ON e.user_id=u.id
        WHERE u.role='member' GROUP BY u.id ORDER BY u.name
    """).fetchall()
    return render_template("members.html", members=rows)

@app.route("/members/add", methods=["POST"])
@admin_required
def add_member():
    name = request.form.get("name", "").strip()
    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")
    specialty = request.form.get("specialty", "").strip()
    phone = request.form.get("phone", "").strip()
    location = request.form.get("location", "").strip()
    portfolio = request.form.get("portfolio", "").strip()
    experience = request.form.get("experience", "").strip()
    skills = request.form.get("skills", "").strip()
    equipment = [i for i in request.form.getlist("equipment") if i in EQUIPMENT_OPTIONS]
    equipment_notes = request.form.get("equipment_notes", "").strip()
    photos = [p for p in request.files.getlist("equipment_photos") if p and p.filename]

    if not name or not email or "@" not in email or len(password) < 8:
        flash("Enter a name, valid email and password (at least 8 characters).", "error")
        return redirect(url_for("members"))
    if len(photos) > MAX_PHOTOS_PER_APPLICATION:
        flash(f"You can upload up to {MAX_PHOTOS_PER_APPLICATION} equipment photos.", "error")
        return redirect(url_for("members"))
    for photo in photos:
        ext = photo.filename.rsplit(".", 1)[-1].lower() if "." in photo.filename else ""
        if ext not in ALLOWED_IMAGE_EXTENSIONS:
            flash("Equipment photos must be JPG, PNG, or WEBP files.", "error")
            return redirect(url_for("members"))

    db = get_db()
    if db.execute("SELECT 1 FROM users WHERE email=?", (email,)).fetchone():
        flash("That email address is already registered.", "error")
        return redirect(url_for("members"))

    saved_photos = []
    for photo in photos:
        ext = photo.filename.rsplit(".", 1)[-1].lower()
        filename = f"{uuid.uuid4().hex}.{ext}"
        photo.save(os.path.join(UPLOAD_FOLDER, filename))
        saved_photos.append(filename)
    try:
        db.execute("""INSERT INTO users(name,email,password_hash,role,specialty,created_at,
            phone,location,portfolio,experience,skills,equipment,equipment_notes,photo_filenames)
            VALUES(?,?,?,'member',?,?,?,?,?,?,?,?,?,?)""",
            (name, email, generate_password_hash(password), specialty,
             datetime.now().isoformat(timespec="seconds"), phone, location, portfolio,
             experience, skills, json.dumps(equipment), equipment_notes, json.dumps(saved_photos)))
        db.commit()
        flash("Team member added successfully.", "success")
    except sqlite3.IntegrityError:
        for filename in saved_photos:
            try: os.remove(os.path.join(UPLOAD_FOLDER, filename))
            except OSError: pass
        flash("That email address is already registered.", "error")
    return redirect(url_for("members"))

@app.route("/members/<int:user_id>")
@login_required
def member_profile(user_id):
    if session["role"] != "admin" and session["user_id"] != user_id:
        flash("You can only view your own profile.", "error")
        return redirect(url_for("dashboard"))
    db = get_db()
    member = db.execute("SELECT * FROM users WHERE id=? AND role='member'", (user_id,)).fetchone()
    if not member:
        flash("Member not found.", "error")
        return redirect(url_for("dashboard"))
    evaluations = db.execute("""
        SELECT e.*,p.title AS project_title FROM evaluations e
        JOIN projects p ON p.id=e.project_id WHERE e.user_id=? ORDER BY e.created_at DESC
    """, (user_id,)).fetchall()
    score = db.execute("SELECT AVG(quality+participation+creativity+commitment+teamwork) FROM evaluations WHERE user_id=?", (user_id,)).fetchone()[0]
    rank = db.execute("""
        SELECT position FROM (
            SELECT u.id, RANK() OVER (ORDER BY AVG(e.quality+e.participation+e.creativity+e.commitment+e.teamwork) DESC) position
            FROM users u LEFT JOIN evaluations e ON e.user_id=u.id
            WHERE u.role='member' GROUP BY u.id
        ) WHERE id=?
    """, (user_id,)).fetchone()
    return render_template("profile.html", member=member, evaluations=evaluations,
                           score=round(score) if score is not None else 0,
                           rank=rank["position"] if rank else "—",
                           member_equipment=json.loads(member["equipment"] or "[]"),
                           member_photos=json.loads(member["photo_filenames"] or "[]"))

@app.route("/projects")
@login_required
def projects():
    db = get_db()
    if session["role"] == "admin":
        rows = db.execute("""
            SELECT p.*, COUNT(pm.user_id) member_count FROM projects p
            LEFT JOIN project_members pm ON pm.project_id=p.id
            GROUP BY p.id ORDER BY p.created_at DESC
        """).fetchall()
    else:
        rows = db.execute("""
            SELECT p.*, COUNT(pm2.user_id) member_count FROM projects p
            JOIN project_members mine ON mine.project_id=p.id AND mine.user_id=?
            LEFT JOIN project_members pm2 ON pm2.project_id=p.id
            GROUP BY p.id ORDER BY p.created_at DESC
        """, (session["user_id"],)).fetchall()
    return render_template("projects.html", projects=rows)

@app.route("/projects/add", methods=["GET", "POST"])
@admin_required
def add_project():
    db = get_db()
    team = db.execute("SELECT id,name,specialty FROM users WHERE role='member' ORDER BY name").fetchall()
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        if not title:
            flash("Project title is required.", "error")
            return render_template("project_form.html", team=team)
        cur = db.execute("""INSERT INTO projects(title,description,category,status,deadline,created_at)
            VALUES(?,?,?,?,?,?)""", (title, request.form.get("description","").strip(),
            request.form.get("category","Photography"), request.form.get("status","In progress"),
            request.form.get("deadline",""), datetime.now().isoformat(timespec="seconds")))
        project_id = cur.lastrowid
        for member_id in request.form.getlist("members"):
            db.execute("INSERT OR IGNORE INTO project_members(project_id,user_id) VALUES(?,?)",
                       (project_id, int(member_id)))
        db.commit()
        flash("Project created successfully.", "success")
        return redirect(url_for("projects"))
    return render_template("project_form.html", team=team)

@app.route("/projects/<int:project_id>/edit", methods=["GET", "POST"])
@admin_required
def edit_project(project_id):
    db = get_db()
    project = db.execute("SELECT * FROM projects WHERE id=?", (project_id,)).fetchone()
    if not project:
        flash("Project not found.", "error")
        return redirect(url_for("projects"))

    team = db.execute(
        "SELECT id,name,specialty FROM users WHERE role='member' ORDER BY name"
    ).fetchall()
    assigned_rows = db.execute(
        "SELECT user_id FROM project_members WHERE project_id=?", (project_id,)
    ).fetchall()
    assigned_ids = {row["user_id"] for row in assigned_rows}

    if request.method == "POST":
        title = request.form.get("title", "").strip()
        if not title:
            flash("Project title is required.", "error")
            return render_template(
                "project_form.html", team=team, project=project,
                assigned_ids=assigned_ids, is_edit=True
            )

        category = request.form.get("category", "Photography").strip()
        status = request.form.get("status", "In progress").strip()
        allowed_categories = {
            "Photography", "Videography", "Social media content",
            "Graphic design", "Campaign", "Other"
        }
        allowed_statuses = {"Planning", "In progress", "Completed"}
        if category not in allowed_categories or status not in allowed_statuses:
            flash("Please choose a valid project category and status.", "error")
            return render_template(
                "project_form.html", team=team, project=project,
                assigned_ids=assigned_ids, is_edit=True
            )

        member_ids = set()
        for value in request.form.getlist("members"):
            try:
                member_ids.add(int(value))
            except (TypeError, ValueError):
                continue
        valid_member_ids = {
            row["id"] for row in db.execute(
                "SELECT id FROM users WHERE role='member'"
            ).fetchall()
        }
        member_ids &= valid_member_ids

        db.execute(
            """UPDATE projects
               SET title=?, description=?, category=?, status=?, deadline=?
               WHERE id=?""",
            (title, request.form.get("description", "").strip(), category, status,
             request.form.get("deadline", "").strip(), project_id)
        )
        db.execute("DELETE FROM project_members WHERE project_id=?", (project_id,))
        db.executemany(
            "INSERT INTO project_members(project_id,user_id) VALUES(?,?)",
            [(project_id, member_id) for member_id in sorted(member_ids)]
        )
        db.commit()
        flash("Project updated successfully.", "success")
        return redirect(url_for("projects"))

    return render_template(
        "project_form.html", team=team, project=project,
        assigned_ids=assigned_ids, is_edit=True
    )

@app.route("/projects/<int:project_id>/delete", methods=["POST"])
@admin_required
def delete_project(project_id):
    db = get_db()
    project = db.execute(
        "SELECT id,title FROM projects WHERE id=?", (project_id,)
    ).fetchone()
    if not project:
        flash("Project not found or it has already been deleted.", "error")
        return redirect(url_for("projects"))

    # Both related tables use ON DELETE CASCADE. Removing the project also removes
    # its team assignments and evaluations, keeping the database consistent.
    db.execute("DELETE FROM projects WHERE id=?", (project_id,))
    db.commit()
    flash(f'Project "{project["title"]}" and its related evaluations were deleted.', "success")
    return redirect(url_for("projects"))

@app.route("/evaluations")
@admin_required
def evaluations():
    rows = get_db().execute("""
        SELECT e.*,u.name AS member_name,p.title AS project_title,a.name AS evaluator_name
        FROM evaluations e JOIN users u ON u.id=e.user_id
        JOIN projects p ON p.id=e.project_id JOIN users a ON a.id=e.evaluator_id
        ORDER BY e.created_at DESC
    """).fetchall()
    return render_template("evaluations.html", evaluations=rows)

@app.route("/evaluations/add", methods=["GET", "POST"])
@admin_required
def add_evaluation():
    db = get_db()
    projects = db.execute("SELECT * FROM projects ORDER BY created_at DESC").fetchall()
    members = db.execute("SELECT * FROM users WHERE role='member' ORDER BY name").fetchall()
    if request.method == "POST":
        try:
            vals = [int(request.form.get(k, -1)) for k in
                    ("quality","participation","creativity","commitment","teamwork")]
            limits = list(SCORE_LIMITS.values())
            if any(v < 0 or v > lim for v,lim in zip(vals,limits)):
                raise ValueError
            project_id = int(request.form["project_id"])
            user_id = int(request.form["user_id"])
            assigned = db.execute("SELECT 1 FROM project_members WHERE project_id=? AND user_id=?",
                                  (project_id,user_id)).fetchone()
            if not assigned:
                flash("This member must be assigned to the project before evaluation.", "error")
                return render_template("evaluation_form.html", projects=projects, members=members)
            db.execute("""INSERT INTO evaluations(project_id,user_id,evaluator_id,quality,participation,
                creativity,commitment,teamwork,feedback,created_at)
                VALUES(?,?,?,?,?,?,?,?,?,?)""",
                (project_id,user_id,session["user_id"],*vals,request.form.get("feedback","").strip(),
                 datetime.now().isoformat(timespec="seconds")))
            db.commit()
            flash(f"Evaluation saved: {sum(vals):,}/{MAX_SCORE:,} points.", "success")
            return redirect(url_for("evaluations"))
        except sqlite3.IntegrityError:
            flash("This member already has an evaluation for this project. Edit functionality can be added next.", "error")
        except (ValueError, KeyError):
            flash("Please enter valid scores within each criterion's limit.", "error")
    return render_template("evaluation_form.html", projects=projects, members=members)

@app.route("/leaderboard")
@login_required
def leaderboard():
    rows = get_db().execute("""
        SELECT u.id,u.name,u.specialty,ROUND(AVG(e.quality+e.participation+e.creativity+e.commitment+e.teamwork),1) score,
        COUNT(e.id) projects_count
        FROM users u LEFT JOIN evaluations e ON e.user_id=u.id
        WHERE u.role='member' GROUP BY u.id ORDER BY score DESC, projects_count DESC, u.name
    """).fetchall()
    return render_template("leaderboard.html", leaderboard=rows)

@app.route("/settings", methods=["GET", "POST"])
@login_required
def settings():
    db = get_db()
    if request.method == "POST":
        name = request.form.get("name","").strip()
        specialty = request.form.get("specialty","").strip()
        new_password = request.form.get("new_password","")
        if not name:
            flash("Name cannot be empty.", "error")
        elif new_password and len(new_password) < 8:
            flash("New password must contain at least 8 characters.", "error")
        else:
            if new_password:
                db.execute("UPDATE users SET name=?,specialty=?,password_hash=? WHERE id=?",
                           (name,specialty,generate_password_hash(new_password),session["user_id"]))
            else:
                db.execute("UPDATE users SET name=?,specialty=? WHERE id=?",
                           (name,specialty,session["user_id"]))
            db.commit()
            flash("Your profile has been updated.", "success")
            return redirect(url_for("settings"))
    user = db.execute("SELECT * FROM users WHERE id=?", (session["user_id"],)).fetchone()
    return render_template("settings.html", user=user)

if __name__ == "__main__":
    app.run(debug=False)

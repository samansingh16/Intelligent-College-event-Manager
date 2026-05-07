from flask import Flask, render_template, request, redirect, url_for, session, abort, flash
import sqlite3
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
import os

app = Flask(__name__)
app.secret_key = "secret123"

# ---------------- UPLOAD CONFIG ---------------- #
UPLOAD_FOLDER = 'static/uploads'
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif'}
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
os.makedirs(UPLOAD_FOLDER, exist_ok=True)  # Ensure upload folder exists

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

# ---------------- DATABASE ---------------- #
BASE_DIR = os.path.dirname(os.path.abspath(__name__))

def get_db_connection():
    conn = sqlite3.connect(os.path.join(BASE_DIR, "database.db"))
    conn.row_factory = sqlite3.Row
    return conn

def create_tables():
    conn = get_db_connection()
    conn.execute('''
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT,
        email TEXT UNIQUE,
        password TEXT,
        interest TEXT,
        role TEXT DEFAULT 'user',
        profile_picture TEXT DEFAULT 'default_avatar.png'
    )''')
    conn.execute('''
    CREATE TABLE IF NOT EXISTS events (
        event_id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        date TEXT NOT NULL,
        venue TEXT NOT NULL,
        category TEXT NOT NULL,
        description TEXT
    )''')
    conn.execute('''
    CREATE TABLE IF NOT EXISTS registrations (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        event_id INTEGER
    )''')
    conn.commit()
    conn.close()

create_tables()

# ---------------- HOME ---------------- #
@app.route("/")
def home():
    conn = get_db_connection()
    events = conn.execute("SELECT * FROM events").fetchall()
    conn.close()
    return render_template("FRONTEND_MWT.html", events=events)

# ---------------- SIGNUP ---------------- #
@app.route("/signup", methods=["GET", "POST"])
def signup():
    if request.method == "POST":
        hashed_password = generate_password_hash(request.form["password"])
        conn = get_db_connection()
        try:
            conn.execute(
                "INSERT INTO users (name, email, password, interest, role) VALUES (?, ?, ?, ?, ?)",
                (
                    request.form["name"],
                    request.form["email"],
                    hashed_password,
                    request.form["interest"],
                    'user'
                )
            )
            conn.commit()
            flash("Signup successful! Please login.", "success")
        except sqlite3.IntegrityError:
            conn.close()
            flash("Email already registered. Please login.", "danger")
            return redirect(url_for("login"))
        conn.close()
        return redirect(url_for("login"))

    return render_template("signup.html")

# ---------------- LOGIN ---------------- #
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        conn = get_db_connection()
        email = request.form["email"]
        password = request.form["password"]

        user = conn.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
        conn.close()

        if user is None:
            flash("Invalid email or password", "danger")
            return redirect(url_for("login"))

        stored_password = user["password"]
        if stored_password.startswith("pbkdf2:sha256") or stored_password.startswith("scrypt:"):
            if not check_password_hash(stored_password, password):
                flash("Invalid email or password", "danger")
                return redirect(url_for("login"))
        else:
            if stored_password != password:
                flash("Invalid email or password", "danger")
                return redirect(url_for("login"))
            new_hash = generate_password_hash(password)
            conn = get_db_connection()
            conn.execute("UPDATE users SET password=? WHERE id=?", (new_hash, user["id"]))
            conn.commit()
            conn.close()

        session["user_id"] = user["id"]
        session["interest"] = user["interest"]
        session["role"] = user["role"]
        flash(f"Welcome back, {user['name']}!", "success")
        return redirect(url_for("dashboard"))

    return render_template("login.html")

# ---------------- DASHBOARD ---------------- #
@app.route("/dashboard")
def dashboard():
    if "user_id" not in session:
        return redirect(url_for("login"))

    conn = get_db_connection()
    user = conn.execute("SELECT * FROM users WHERE id=?", (session["user_id"],)).fetchone()
    events = conn.execute("SELECT * FROM events WHERE LOWER(category)=LOWER(?)", (user["interest"],)).fetchall()
    conn.close()

    return render_template("dashboard.html", user=user, events=events)

# ---------------- PROFILE ---------------- #
@app.route("/profile", methods=["GET", "POST"])
def profile():
    if 'user_id' not in session:
        flash("Please login first", "warning")
        return redirect(url_for('login'))

    conn = get_db_connection()
    user = conn.execute("SELECT * FROM users WHERE id=?", (session['user_id'],)).fetchone()
    conn.close()

    if request.method == 'POST':
        name = request.form.get('name')
        file = request.files.get('profile_picture')

        filename = user['profile_picture']
        if file and allowed_file(file.filename):
            filename = secure_filename(file.filename)
            file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))

        conn = get_db_connection()
        conn.execute("UPDATE users SET name=?, profile_picture=? WHERE id=?", (name, filename, session['user_id']))
        conn.commit()
        conn.close()
        flash("Profile updated successfully!", "success")
        return redirect(url_for('dashboard'))

    return render_template("profile.html", user=user)

# ---------------- ADD EVENT ---------------- #
@app.route("/add_event", methods=["GET", "POST"])
def add_event():
    if "user_id" not in session:
        return redirect(url_for("login"))

    if session.get("role") != "admin":
        flash("Access Denied: Admins only", "danger")
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        conn = get_db_connection()
        conn.execute(
            "INSERT INTO events (title, date, venue, category, description) VALUES (?, ?, ?, ?, ?)",
            (
                request.form["title"],
                request.form["date"],
                request.form["venue"],
                request.form["category"],
                request.form["description"]
            )
        )
        conn.commit()
        conn.close()
        flash("Event added successfully!", "success")
        return redirect(url_for("events"))

    return render_template("add_event.html")

# ---------------- EVENTS ---------------- #
@app.route("/events")
def events():
    if "user_id" not in session:
        return redirect(url_for("login"))

    conn = get_db_connection()
    events = conn.execute("SELECT * FROM events").fetchall()
    conn.close()
    return render_template("events.html", events=events)

# ---------------- REGISTER ---------------- #
@app.route("/register/<int:event_id>", methods=["GET", "POST"])
def register(event_id):
    if "user_id" not in session:
        return redirect(url_for("login"))

    conn = get_db_connection()
    event = conn.execute("SELECT * FROM events WHERE event_id=?", (event_id,)).fetchone()

    if event is None:
        conn.close()
        abort(404)

    if request.method == "POST":
        existing = conn.execute(
            "SELECT * FROM registrations WHERE user_id=? AND event_id=?",
            (session["user_id"], event_id)
        ).fetchone()

        if existing is None:
            conn.execute(
                "INSERT INTO registrations (user_id, event_id) VALUES (?, ?)",
                (session["user_id"], event_id)
            )
            conn.commit()
            flash("Successfully registered for the event!", "success")

        conn.close()
        return render_template("register.html", event=event, success=True)

    conn.close()
    return render_template("register.html", event=event)

# ---------------- MY REGISTRATIONS ---------------- #
@app.route("/my_registrations")
def my_registrations():
    if "user_id" not in session:
        return redirect(url_for("login"))

    conn = get_db_connection()
    events = conn.execute("""
        SELECT events.* FROM events
        JOIN registrations ON events.event_id = registrations.event_id
        WHERE registrations.user_id=?
    """, (session["user_id"],)).fetchall()
    conn.close()

    return render_template("my_registrations.html", events=events)

# ---------------- EDIT EVENT ---------------- #
@app.route("/edit_event/<int:event_id>", methods=["GET", "POST"])
def edit_event(event_id):
    if "user_id" not in session:
        return redirect(url_for("login"))

    if session.get("role") != "admin":
        flash("Access Denied: Admins only", "danger")
        return redirect(url_for("dashboard"))

    conn = get_db_connection()
    event = conn.execute("SELECT * FROM events WHERE event_id=?", (event_id,)).fetchone()

    if event is None:
        conn.close()
        abort(404)

    if request.method == "POST":
        conn.execute("""
            UPDATE events SET title=?, date=?, venue=?, category=?, description=? WHERE event_id=?
        """, (
            request.form["title"],
            request.form["date"],
            request.form["venue"],
            request.form["category"],
            request.form["description"],
            event_id
        ))
        conn.commit()
        conn.close()
        flash("Event updated successfully!", "success")
        return redirect(url_for("events"))

    conn.close()
    return render_template("edit_events.html", event=event)

# ---------------- DELETE EVENT ---------------- #
@app.route("/delete_event/<int:event_id>")
def delete_event(event_id):
    if "user_id" not in session:
        return redirect(url_for("login"))

    if session.get("role") != "admin":
        flash("Access Denied: Admins only", "danger")
        return redirect(url_for("dashboard"))

    conn = get_db_connection()
    event = conn.execute("SELECT * FROM events WHERE event_id=?", (event_id,)).fetchone()
    if event is None:
        conn.close()
        abort(404)

    conn.execute("DELETE FROM events WHERE event_id=?", (event_id,))
    conn.commit()
    conn.close()
    flash("Event deleted successfully!", "success")
    return redirect(url_for("events"))

# ---------------- LOGOUT ---------------- #
@app.route("/logout")
def logout():
    session.clear()
    flash("Logged out successfully!", "success")
    return redirect(url_for("login"))

# ---------------- ADMIN PANEL ---------------- #
@app.route("/admin")
def admin_panel():
    if "user_id" not in session:
        return redirect(url_for("login"))

    if session.get("role") != "admin":
        flash("Access Denied: Admins only", "danger")
        return redirect(url_for("dashboard"))

    conn = get_db_connection()
    users = conn.execute("SELECT id, name, email, interest, role FROM users").fetchall()
    events = conn.execute("SELECT * FROM events").fetchall()
    registrations = conn.execute("""
        SELECT r.id, u.name AS user_name, u.email, e.title AS event_title, e.date
        FROM registrations r
        JOIN users u ON r.user_id = u.id
        JOIN events e ON r.event_id = e.event_id
    """).fetchall()
    conn.close()

    return render_template("admin_panel.html", users=users, events=events, registrations=registrations)

# ---------------- RUN ---------------- #
if __name__ == "__main__":
    app.run(debug=True)
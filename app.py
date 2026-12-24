
import os
import sqlite3
import secrets
from datetime import datetime
from difflib import SequenceMatcher
from functools import wraps

import qrcode
from flask import (
    Flask, render_template, request, redirect,
    url_for, session, flash, abort
)
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

app = Flask(__name__)

app.secret_key = os.environ.get("SECRET_KEY", "smartrecover-development-key")

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
DATABASE = os.path.join(BASE_DIR, "smartrecover.db")
UPLOAD_FOLDER = os.path.join(BASE_DIR, "static", "uploads")
QR_FOLDER = os.path.join(BASE_DIR, "static", "qr")

ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "gif", "webp"}

os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(QR_FOLDER, exist_ok=True)


# DATABASE CONNECTION
def get_db():
    connection = sqlite3.connect(DATABASE)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


# DATABASE SETUP
def init_db():
    connection = get_db()

    connection.executescript("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        email TEXT UNIQUE NOT NULL,
        password TEXT NOT NULL,
        role TEXT DEFAULT 'user'
    );

    CREATE TABLE IF NOT EXISTS reports (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        item_name TEXT NOT NULL,
        category TEXT NOT NULL,
        description TEXT NOT NULL,
        location TEXT NOT NULL,
        report_type TEXT NOT NULL,
        item_date TEXT,
        image TEXT,
        status TEXT DEFAULT 'Open',
        created_at TEXT NOT NULL,
        FOREIGN KEY(user_id) REFERENCES users(id)
    );

    CREATE TABLE IF NOT EXISTS claims (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        report_id INTEGER NOT NULL,
        user_id INTEGER NOT NULL,
        explanation TEXT NOT NULL,
        status TEXT DEFAULT 'Pending',
        created_at TEXT NOT NULL,
        FOREIGN KEY(report_id) REFERENCES reports(id),
        FOREIGN KEY(user_id) REFERENCES users(id)
    );
    """)

    connection.commit()
    connection.close()


# LOGIN REQUIRED
def login_required(function):
    @wraps(function)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            flash("Please login first.", "warning")
            return redirect(url_for("login"))
        return function(*args, **kwargs)
    return wrapper


# ADMIN REQUIRED
def admin_required(function):
    @wraps(function)
    def wrapper(*args, **kwargs):
        if "user_id" not in session or session.get("role") != "admin":
            abort(403)
        return function(*args, **kwargs)
    return wrapper


# FILE VALIDATION
def allowed_file(filename):
    return (
        "." in filename
        and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS
    )


# HOME PAGE
@app.route("/")
def index():
    connection = get_db()

    reports = connection.execute("""
        SELECT reports.*, users.name
        FROM reports
        JOIN users ON reports.user_id = users.id
        WHERE reports.status = 'Open'
        ORDER BY reports.id DESC
        LIMIT 6
    """).fetchall()

    connection.close()

    return render_template("index.html", reports=reports)


# REGISTER
@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if not name or not email or not password:
            flash("Please fill in all fields.", "danger")
            return redirect(url_for("register"))

        if len(password) < 6:
            flash("Password must contain at least 6 characters.", "danger")
            return redirect(url_for("register"))

        connection = get_db()

        try:
            connection.execute("""
                INSERT INTO users (name, email, password)
                VALUES (?, ?, ?)
            """, (name, email, generate_password_hash(password)))

            connection.commit()
            flash("Registration successful. Please login.", "success")
            return redirect(url_for("login"))

        except sqlite3.IntegrityError:
            flash("Email already registered.", "danger")

        finally:
            connection.close()

    return render_template("register.html")


# LOGIN
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        connection = get_db()
        user = connection.execute(
            "SELECT * FROM users WHERE email = ?", (email,)
        ).fetchone()
        connection.close()

        if user and check_password_hash(user["password"], password):
            session["user_id"] = user["id"]
            session["name"] = user["name"]
            session["role"] = user["role"]

            flash("Login successful!", "success")
            return redirect(url_for("dashboard"))

        flash("Invalid email or password.", "danger")

    return render_template("login.html")


# LOGOUT
@app.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("index"))


# REPORT LOST OR FOUND ITEM
@app.route("/report", methods=["GET", "POST"])
@login_required
def report():
    if request.method == "POST":
        item_name = request.form.get("item_name", "").strip()
        category = request.form.get("category", "").strip()
        description = request.form.get("description", "").strip()
        location = request.form.get("location", "").strip()
        report_type = request.form.get("report_type", "").strip()
        item_date = request.form.get("item_date", "").strip()

        if not all([item_name, category, description, location]):
            flash("Please complete all required fields.", "danger")
            return redirect(url_for("report"))

        if report_type not in ["Lost", "Found"]:
            flash("Select Lost or Found.", "danger")
            return redirect(url_for("report"))

        image = None
        uploaded_file = request.files.get("image")

        if uploaded_file and uploaded_file.filename:
            if not allowed_file(uploaded_file.filename):
                flash("Unsupported image format.", "danger")
                return redirect(url_for("report"))

            filename = secure_filename(uploaded_file.filename)
            unique_name = secrets.token_hex(8) + "_" + filename
            uploaded_file.save(os.path.join(UPLOAD_FOLDER, unique_name))
            image = unique_name

        connection = get_db()

        connection.execute("""
            INSERT INTO reports
            (user_id, item_name, category, description,
             location, report_type, item_date, image, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            session["user_id"], item_name, category,
            description, location, report_type,
            item_date, image, datetime.now().strftime("%Y-%m-%d %H:%M")
        ))

        connection.commit()
        connection.close()

        flash("Your item report was submitted successfully!", "success")
        return redirect(url_for("reports"))

    return render_template("report.html")


# VIEW ALL REPORTS AND SEARCH
@app.route("/reports")
def reports():
    search = request.args.get("search", "").strip()
    category = request.args.get("category", "").strip()
    report_type = request.args.get("type", "").strip()

    query = """
        SELECT reports.*, users.name
        FROM reports
        JOIN users ON reports.user_id = users.id
        WHERE reports.status = 'Open'
    """
    values = []

    if search:
        query += """
            AND (reports.item_name LIKE ?
            OR reports.description LIKE ?
            OR reports.location LIKE ?)
        """
        values.extend([f"%{search}%"] * 3)

    if category:
        query += " AND reports.category = ?"
        values.append(category)

    if report_type in ["Lost", "Found"]:
        query += " AND reports.report_type = ?"
        values.append(report_type)

    query += " ORDER BY reports.id DESC"

    connection = get_db()
    all_reports = connection.execute(query, values).fetchall()
    connection.close()

    return render_template("reports.html", reports=all_reports)


# REPORT DETAILS
@app.route("/report/<int:report_id>")
def report_detail(report_id):
    connection = get_db()

    item = connection.execute("""
        SELECT reports.*, users.name
        FROM reports
        JOIN users ON reports.user_id = users.id
        WHERE reports.id = ?
    """, (report_id,)).fetchone()

    connection.close()

    if item is None:
        abort(404)

    return render_template("report_detail.html", item=item)


# DASHBOARD
@app.route("/dashboard")
@login_required
def dashboard():
    connection = get_db()

    my_reports = connection.execute("""
        SELECT * FROM reports
        WHERE user_id = ?
        ORDER BY id DESC
    """, (session["user_id"],)).fetchall()

    my_claims = connection.execute("""
        SELECT claims.*, reports.item_name
        FROM claims
        JOIN reports ON claims.report_id = reports.id
        WHERE claims.user_id = ?
        ORDER BY claims.id DESC
    """, (session["user_id"],)).fetchall()

    connection.close()

    return render_template(
        "dashboard.html",
        reports=my_reports,
        claims=my_claims
    )


# SMART MATCHING
@app.route("/matches/<int:report_id>")
@login_required
def matches(report_id):
    connection = get_db()

    source = connection.execute(
        "SELECT * FROM reports WHERE id = ?", (report_id,)
    ).fetchone()

    if source is None:
        connection.close()
        abort(404)

    if source["user_id"] != session["user_id"] and session.get("role") != "admin":
        connection.close()
        abort(403)

    candidates = connection.execute("""
        SELECT * FROM reports
        WHERE id != ?
        AND report_type != ?
        AND status = 'Open'
    """, (report_id, source["report_type"])).fetchall()

    connection.close()

    results = []

    for candidate in candidates:
        name_score = SequenceMatcher(
            None,
            source["item_name"].lower(),
            candidate["item_name"].lower()
        ).ratio()

        description_score = SequenceMatcher(
            None,
            source["description"].lower(),
            candidate["description"].lower()
        ).ratio()

        category_score = 1 if source["category"] == candidate["category"] else 0
        location_score = SequenceMatcher(
            None,
            source["location"].lower(),
            candidate["location"].lower()
        ).ratio()

        score = (
            name_score * 0.40
            + description_score * 0.20
            + category_score * 0.25
            + location_score * 0.15
        ) * 100

        if score >= 25:
            results.append({
                "item": candidate,
                "score": round(score, 2)
            })

    results.sort(key=lambda result: result["score"], reverse=True)

    return render_template(
        "matches.html",
        source=source,
        matches=results
    )


# CLAIM AN ITEM
@app.route("/claim/<int:report_id>", methods=["GET", "POST"])
@login_required
def claim(report_id):
    connection = get_db()

    item = connection.execute(
        "SELECT * FROM reports WHERE id = ?", (report_id,)
    ).fetchone()

    if item is None:
        connection.close()
        abort(404)

    if item["user_id"] == session["user_id"]:
        connection.close()
        flash("You cannot claim your own report.", "warning")
        return redirect(url_for("report_detail", report_id=report_id))

    if item["status"] != "Open":
        connection.close()
        flash("This item is no longer available for claims.", "warning")
        return redirect(url_for("report_detail", report_id=report_id))

    if request.method == "POST":
        explanation = request.form.get("explanation", "").strip()

        if not explanation:
            connection.close()
            flash("Please explain why this item belongs to you.", "danger")
            return redirect(url_for("claim", report_id=report_id))

        connection.execute("""
            INSERT INTO claims (report_id, user_id, explanation, created_at)
            VALUES (?, ?, ?, ?)
        """, (
            report_id,
            session["user_id"],
            explanation,
            datetime.now().strftime("%Y-%m-%d %H:%M")
        ))

        connection.commit()
        connection.close()

        flash("Your claim has been submitted.", "success")
        return redirect(url_for("dashboard"))

    connection.close()
    return render_template("claim.html", item=item)


# ADMIN DASHBOARD
@app.route("/admin")
@login_required
@admin_required
def admin():
    connection = get_db()

    all_reports = connection.execute("""
        SELECT reports.*, users.name
        FROM reports
        JOIN users ON reports.user_id = users.id
        ORDER BY reports.id DESC
    """).fetchall()

    all_claims = connection.execute("""
        SELECT claims.*, reports.item_name, users.name
        FROM claims
        JOIN reports ON claims.report_id = reports.id
        JOIN users ON claims.user_id = users.id
        ORDER BY claims.id DESC
    """).fetchall()

    connection.close()

    return render_template(
        "admin.html",
        reports=all_reports,
        claims=all_claims
    )


# ADMIN: APPROVE OR REJECT CLAIM
@app.route("/admin/claim/<int:claim_id>/<action>")
@login_required
@admin_required
def update_claim(claim_id, action):
    if action not in ["approve", "reject"]:
        abort(400)

    connection = get_db()

    claim_record = connection.execute(
        "SELECT * FROM claims WHERE id = ?", (claim_id,)
    ).fetchone()

    if claim_record is None:
        connection.close()
        abort(404)

    new_status = "Approved" if action == "approve" else "Rejected"

    connection.execute(
        "UPDATE claims SET status = ? WHERE id = ?",
        (new_status, claim_id)
    )

    if action == "approve":
        connection.execute(
            "UPDATE reports SET status = 'Claimed' WHERE id = ?",
            (claim_record["report_id"],)
        )

    connection.commit()
    connection.close()

    flash(f"Claim {new_status.lower()} successfully.", "success")
    return redirect(url_for("admin"))


# ADMIN: DELETE REPORT
@app.route("/admin/delete/<int:report_id>", methods=["POST"])
@login_required
@admin_required
def delete_report(report_id):
    connection = get_db()

    item = connection.execute(
        "SELECT * FROM reports WHERE id = ?", (report_id,)
    ).fetchone()

    if item:
        connection.execute(
            "DELETE FROM claims WHERE report_id = ?", (report_id,)
        )
        connection.execute(
            "DELETE FROM reports WHERE id = ?", (report_id,)
        )
        connection.commit()

        if item["image"]:
            image_path = os.path.join(UPLOAD_FOLDER, item["image"])
            if os.path.exists(image_path):
                os.remove(image_path)

        flash("Report deleted successfully.", "success")

    connection.close()
    return redirect(url_for("admin"))


# QR CODE
@app.route("/qr/<int:report_id>")
def qr(report_id):
    connection = get_db()

    item = connection.execute(
        "SELECT * FROM reports WHERE id = ?", (report_id,)
    ).fetchone()

    connection.close()

    if item is None:
        abort(404)

    page_url = request.url_root.rstrip("/") + url_for(
        "report_detail", report_id=report_id
    )

    qr_image = qrcode.make(page_url)

    filename = f"report_{report_id}.png"
    qr_image.save(os.path.join(QR_FOLDER, filename))

    return render_template("qr.html", item=item, filename=filename)


# ERROR PAGES
@app.errorhandler(403)
def forbidden(error):
    return render_template(
        "error.html",
        code=403,
        message="You do not have permission to access this page."
    ), 403


@app.errorhandler(404)
def not_found(error):
    return render_template(
        "error.html",
        code=404,
        message="The page or item you requested was not found."
    ), 404


# START APPLICATION
init_db()

if __name__ == "__main__":
    app.run(debug=True)

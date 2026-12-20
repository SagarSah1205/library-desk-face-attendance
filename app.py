import os
from datetime import datetime
from functools import wraps

import pymysql
from flask import Flask, jsonify, redirect, render_template, request, session, url_for, flash
from werkzeug.security import check_password_hash, generate_password_hash

import ai
import face

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-only-change-me")

# ---------------- MySQL connection settings (override with environment variables) ----------------
DB_HOST = os.environ.get("DB_HOST", "localhost")
DB_PORT = int(os.environ.get("DB_PORT", "3306"))
DB_USER = os.environ.get("DB_USER", "root")
DB_PASSWORD = os.environ.get("DB_PASSWORD", "")
DB_NAME = os.environ.get("DB_NAME", "library_desk")


def conn(use_db=True):
    return pymysql.connect(
        host=DB_HOST, port=DB_PORT, user=DB_USER, password=DB_PASSWORD,
        database=DB_NAME if use_db else None,
        cursorclass=pymysql.cursors.DictCursor)


def q(sql, args=(), one=False, commit=False):
    """Run one SQL statement. Use ? as the placeholder."""
    con = conn()
    try:
        with con.cursor() as cur:
            cur.execute(sql.replace("?", "%s"), args)
            rows = cur.fetchall()
        if commit:
            con.commit()
    finally:
        con.close()
    return (rows[0] if rows else None) if one else rows


def init_db():
    """Creates the MySQL database and its tables the first time the app starts."""
    con = conn(use_db=False)
    with con.cursor() as cur:
        cur.execute(f"CREATE DATABASE IF NOT EXISTS `{DB_NAME}` CHARACTER SET utf8mb4")
    con.close()
    con = conn()
    with con.cursor() as cur:
        cur.execute("""CREATE TABLE IF NOT EXISTS admins(
            username VARCHAR(100) PRIMARY KEY,
            pw_hash VARCHAR(255) NOT NULL)""")
        cur.execute("""CREATE TABLE IF NOT EXISTS visitors(
            id INT PRIMARY KEY,
            name VARCHAR(100) NOT NULL)""")
        cur.execute("""CREATE TABLE IF NOT EXISTS visits(
            id INT AUTO_INCREMENT PRIMARY KEY,
            visitor_id INT NOT NULL,
            visit_date VARCHAR(10) NOT NULL,
            in_time VARCHAR(8) NOT NULL,
            out_time VARCHAR(8) NULL,
            duration INT NULL,
            FOREIGN KEY (visitor_id) REFERENCES visitors(id))""")
    con.commit()
    con.close()


def hms(sec):
    return "-" if sec is None else f"{sec // 3600:02d}:{sec % 3600 // 60:02d}:{sec % 60:02d}"


def summarize(rows):
    done = [r["duration"] for r in rows if r["duration"] is not None]
    return dict(visits=len(rows), days=len({r["visit_date"] for r in rows}),
                avg=f"{sum(done) / len(done) / 3600:.2f} h" if done else "-")


def student_required(f):
    @wraps(f)
    def wrap(*a, **k):
        if not session.get("student_id"):
            return redirect(url_for("student"))
        return f(*a, **k)
    return wrap


def admin_required(f):
    @wraps(f)
    def wrap(*a, **k):
        if not session.get("admin"):
            return redirect(url_for("login"))
        return f(*a, **k)
    return wrap


def member_required(f):
    @wraps(f)
    def wrap(*a, **k):
        if not (session.get("admin") or session.get("student")):
            return redirect(url_for("student"))
        return f(*a, **k)
    return wrap


def identify(image):
    vid = face.recognize(face.decode(image))
    return q("SELECT * FROM visitors WHERE id=?", (vid,), one=True) if vid is not None else None


# ---------------- Admin accounts ----------------
@app.route("/")
def home():
    if session.get("admin"):
        return redirect(url_for("dashboard"))
    if session.get("student_id"):
        return redirect(url_for("me"))
    return render_template("home.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if q("SELECT 1 FROM admins LIMIT 1", one=True) and not session.get("admin"):
        flash("Admin accounts can only be created by an existing admin.")
        return redirect(url_for("login"))
    if request.method == "POST":
        u, p = request.form["username"].strip(), request.form["password"]
        if not u or len(p) < 6:
            flash("Enter a username and a password of at least 6 characters.")
        elif q("SELECT 1 FROM admins WHERE username=?", (u,), one=True):
            flash("That username is taken. Choose another.")
        else:
            q("INSERT INTO admins VALUES(?,?)", (u, generate_password_hash(p)), commit=True)
            flash("Admin created. Sign in below.")
            return redirect(url_for("login"))
    return render_template("auth.html", title="Create admin account", button="Create account",
                           alt=("login", "I already have an account") if not session.get("admin") else None)


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        row = q("SELECT * FROM admins WHERE username=?", (request.form["username"].strip(),), one=True)
        if row and check_password_hash(row["pw_hash"], request.form["password"]):
            session["admin"] = row["username"]
            return redirect(url_for("dashboard"))
        flash("Wrong username or password.")
    return render_template("auth.html", title="Admin sign in", button="Sign in",
                           alt=None if q("SELECT 1 FROM admins LIMIT 1", one=True) else ("register", "Create the first admin account"))


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/dashboard")
@admin_required
def dashboard():
    inside = q("SELECT COUNT(*) c FROM visits WHERE out_time IS NULL", one=True)["c"]
    people = q("SELECT COUNT(*) c FROM visitors", one=True)["c"]
    today = q("SELECT COUNT(*) c FROM visits WHERE visit_date=?",
              (datetime.now().strftime("%Y-%m-%d"),), one=True)["c"]
    return render_template("dashboard.html", inside=inside, people=people, today=today)


# ---------------- Register readers ----------------
@app.route("/enroll")
@admin_required
def enroll():
    return render_template("enroll.html")


@app.post("/api/enroll")
@admin_required
def api_enroll():
    d = request.json
    try:
        vid = int(d["visitor_id"])
    except (KeyError, ValueError):
        return jsonify(ok=False, msg="Visitor ID must be a number.")
    name = d["name"].strip()
    if not name:
        return jsonify(ok=False, msg="Enter a name.")
    q("INSERT INTO visitors(id,name) VALUES(?,?) ON DUPLICATE KEY UPDATE name=VALUES(name)",
      (vid, name), commit=True)
    return jsonify(ok=face.save_sample(vid, face.decode(d["image"])))


@app.post("/api/train")
@admin_required
def api_train():
    n = face.train()
    return jsonify(ok=n > 0, msg=f"Trained on {n} face images." if n else "No face images to train on.")


# ---------------- Check in / check out ----------------
@app.route("/scan/<mode>")
@member_required
def scan_page(mode):
    if mode not in ("in", "out"):
        return redirect(url_for("dashboard"))
    return render_template("scan.html", title=f"Check {mode}",
                           endpoint=url_for("api_scan", mode=mode),
                           hint="Look at the camera. Your visit is recorded when your face is recognised.")


@app.post("/api/scan/<mode>")
@member_required
def api_scan(mode):
    v = identify(request.json["image"])
    if v is None:
        return jsonify(ok=False, msg="No registered face recognised yet.")
    now = datetime.now()
    d, t = now.strftime("%Y-%m-%d"), now.strftime("%H:%M:%S")
    open_ = q("SELECT * FROM visits WHERE visitor_id=? AND out_time IS NULL ORDER BY id DESC LIMIT 1",
              (v["id"],), one=True)
    if mode == "in":
        if open_:
            return jsonify(ok=False, name=v["name"], msg=f"Already checked in at {open_['in_time']}.")
        q("INSERT INTO visits(visitor_id,visit_date,in_time) VALUES(?,?,?)", (v["id"], d, t), commit=True)
        return jsonify(ok=True, name=v["name"], msg=f"Checked in at {t}.")
    if not open_:
        return jsonify(ok=False, name=v["name"], msg="No open check-in found for this person.")
    start = datetime.strptime(f"{open_['visit_date']} {open_['in_time']}", "%Y-%m-%d %H:%M:%S")
    secs = int((now - start).total_seconds())
    q("UPDATE visits SET out_time=?, duration=? WHERE id=?", (t, secs, open_["id"]), commit=True)
    return jsonify(ok=True, name=v["name"], msg=f"Checked out at {t}. Time inside: {hms(secs)}.")


# ---------------- Reports ----------------
@app.route("/report")
@member_required
def report():
    admin = bool(session.get("admin"))
    vid = request.args.get("visitor", type=int) if admin else session.get("student_id")
    visitors = q("SELECT * FROM visitors ORDER BY name") if admin else []
    rows = q("SELECT v.*, p.name FROM visits v JOIN visitors p ON p.id=v.visitor_id "
             + ("WHERE v.visitor_id=? " if vid else "") + "ORDER BY v.id DESC", (vid,) if vid else ())
    return render_template("report.html", visitors=visitors, rows=rows, vid=vid, locked=not admin,
                           stats=summarize(rows), hms=hms)


# ---------------- Student sign-in and study helper ----------------
@app.route("/student")
def student():
    return render_template("scan.html", title="Student sign in", endpoint=url_for("api_student"),
                           hint="Look at the camera to sign in and open the book and study helpers.")


@app.post("/api/student")
def api_student():
    v = identify(request.json["image"])
    if v is None:
        return jsonify(ok=False, msg="Face not recognised. Ask the librarian to register you.")
    session["student"], session["student_id"] = v["name"], v["id"]
    return jsonify(ok=True, name=v["name"], msg="Welcome back! Opening your space...",
                   redirect=url_for("me"))


@app.route("/signup")
def signup():
    return render_template("signup.html")


@app.post("/api/signup/start")
def signup_start():
    name = request.json.get("name", "").strip()
    if len(name) < 2:
        return jsonify(ok=False, msg="Enter your full name.")
    top = q("SELECT COALESCE(MAX(id),0) m FROM visitors", one=True)["m"]
    if os.path.isdir(face.DATA):
        top = max([top] + [int(d) for d in os.listdir(face.DATA) if d.isdigit()])
    vid = top + 1
    while True:  # reserve the ID by creating its folder
        try:
            os.makedirs(os.path.join(face.DATA, str(vid)))
            break
        except FileExistsError:
            vid += 1
    session["signup"] = {"id": vid, "name": name}
    return jsonify(ok=True)


@app.post("/api/signup/frame")
def signup_frame():
    s = session.get("signup")
    if not s:
        return jsonify(ok=False, msg="Session expired. Reload the page and start again.")
    return jsonify(ok=face.save_sample(s["id"], face.decode(request.json["image"])))


@app.post("/api/signup/finish")
def signup_finish():
    s = session.get("signup")
    if not s or len(os.listdir(os.path.join(face.DATA, str(s["id"])))) < 20:
        return jsonify(ok=False, msg="Not enough clear face samples. Please try again.")
    q("INSERT INTO visitors(id,name) VALUES(?,?)", (s["id"], s["name"]), commit=True)
    face.train()
    session.pop("signup")
    session["student"], session["student_id"] = s["name"], s["id"]
    return jsonify(ok=True, msg=f"Account created. Your reader ID is {s['id']}.", redirect=url_for("me"))


@app.route("/me")
@student_required
def me():
    rows = q("SELECT * FROM visits WHERE visitor_id=? ORDER BY id DESC", (session["student_id"],))
    inside = any(r["out_time"] is None for r in rows)
    return render_template("me.html", stats=summarize(rows), inside=inside, rid=session["student_id"])


@app.route("/assistant")
@member_required
def assistant():
    return render_template("assistant.html", who=session.get("student") or session.get("admin"))


@app.post("/api/ask")
@member_required
def api_ask():
    d = request.json
    msg = d.get("message", "").strip()
    if not msg or d.get("kind") not in ai.PROMPTS:
        return jsonify(text="Type a topic or goal first.")
    return jsonify(text=ai.ask(d["kind"], msg))


init_db()

if __name__ == "__main__":
    app.run(debug=True)
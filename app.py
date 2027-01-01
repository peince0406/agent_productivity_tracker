import sqlite3
from datetime import datetime
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, flash
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = "busibud-agent-productivity-secret-key"

DB_NAME = "productivity.db"

# Business Rules from Assignment
HOURLY_TARGET = 13           # 13 emails sent per hour
SHIFT_HOURS = 4              # 4 hours per day
DAILY_TARGET = HOURLY_TARGET * SHIFT_HOURS  # 52 emails/day
DAYS_PER_WEEK = 6
MONTHLY_PAY = 150.0          # $150/month
# Approx 26 working days/month * 4 hrs = 104 hrs/month
MONTHLY_SCHEDULED_HOURS = 104.0
HOURLY_RATE = round(MONTHLY_PAY / MONTHLY_SCHEDULED_HOURS, 4)


def get_db():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    return conn


def calculate_metrics(sent_emails):
    """Calculate productive, waste, and extra hours strictly from Sent emails."""
    productive_hrs = round(sent_emails / HOURLY_TARGET, 2)
    if sent_emails < DAILY_TARGET:
        waste_hrs = round(SHIFT_HOURS - productive_hrs, 2)
        extra_hrs = 0.0
        base_productive_hrs = productive_hrs
    else:
        waste_hrs = 0.0
        extra_hrs = round(productive_hrs - SHIFT_HOURS, 2)
        base_productive_hrs = float(SHIFT_HOURS)
    return base_productive_hrs, waste_hrs, extra_hrs


def init_db():
    conn = get_db()
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL CHECK(role IN ('agent', 'admin'))
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS daily_reports (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            report_date TEXT NOT NULL,
            closed_not_sent INTEGER DEFAULT 0,
            drafted INTEGER DEFAULT 0,
            approved INTEGER DEFAULT 0,
            sent INTEGER NOT NULL,
            approved_dont_send INTEGER DEFAULT 0,
            not_approved INTEGER DEFAULT 0,
            base_productive_hrs REAL NOT NULL,
            waste_hrs REAL NOT NULL,
            extra_hrs REAL NOT NULL,
            extra_status TEXT DEFAULT 'n/a', -- n/a, pending, approved, rejected
            created_at TEXT NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users (id)
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS outstanding_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            report_id INTEGER NOT NULL,
            completed_sent_emails INTEGER NOT NULL,
            completed_hours REAL NOT NULL,
            status TEXT DEFAULT 'pending', -- pending, approved, rejected
            submitted_at TEXT NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users (id),
            FOREIGN KEY (report_id) REFERENCES daily_reports (id)
        )
    """)

    # Seed dummy users & sample data if empty
    cur.execute("SELECT COUNT(*) FROM users")
    if cur.fetchone()[0] == 0:
        users = [
            ("Admin Manager", "admin@busibud.com", generate_password_hash("admin123"), "admin"),
            ("Jennifer", "jennifer@busibud.com", generate_password_hash("agent123"), "agent"),
            ("Rahul Sharma", "rahul@busibud.com", generate_password_hash("agent123"), "agent"),
        ]
        cur.executemany(
            "INSERT INTO users (name, email, password_hash, role) VALUES (?, ?, ?, ?)",
            users
        )

        # Fetch IDs
        cur.execute("SELECT id, name FROM users WHERE role = 'agent'")
        agent_map = {row["name"]: row["id"] for row in cur.fetchall()}

        # Sample Report 1: Jennifer's exact report from the assignment (29/12/2026)
        b1, w1, e1 = calculate_metrics(35)
        cur.execute("""
            INSERT INTO daily_reports (
                user_id, report_date, closed_not_sent, drafted, approved, sent,
                approved_dont_send, not_approved, base_productive_hrs, waste_hrs,
                extra_hrs, extra_status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            agent_map["Jennifer"], "2026-12-29", 10, 40, 35, 35, 5, 0,
            b1, w1, e1, "n/a", datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        ))

        # Sample Report 2: Jennifer with extra emails (pending admin approval)
        b2, w2, e2 = calculate_metrics(65)
        cur.execute("""
            INSERT INTO daily_reports (
                user_id, report_date, closed_not_sent, drafted, approved, sent,
                approved_dont_send, not_approved, base_productive_hrs, waste_hrs,
                extra_hrs, extra_status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            agent_map["Jennifer"], "2026-12-30", 4, 70, 65, 65, 2, 3,
            b2, w2, e2, "pending", datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        ))

        # Sample Report 3: Rahul meeting exact target (52 sent)
        b3, w3, e3 = calculate_metrics(52)
        cur.execute("""
            INSERT INTO daily_reports (
                user_id, report_date, closed_not_sent, drafted, approved, sent,
                approved_dont_send, not_approved, base_productive_hrs, waste_hrs,
                extra_hrs, extra_status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            agent_map["Rahul Sharma"], "2026-12-29", 5, 55, 52, 52, 1, 2,
            b3, w3, e3, "n/a", datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        ))

    conn.commit()
    conn.close()


def login_required(role=None):
    def decorator(f):
        @wraps(f)
        def wrapper(*args, **kwargs):
            if "user_id" not in session:
                return redirect(url_for("login"))
            if role and session.get("role") != role:
                flash("Access denied for this role.", "danger")
                return redirect(url_for("index"))
            return f(*args, **kwargs)
        return wrapper
    return decorator


@app.route("/")
def index():
    if "user_id" not in session:
        return redirect(url_for("login"))
    if session.get("role") == "admin":
        return redirect(url_for("admin_dashboard"))
    return redirect(url_for("agent_dashboard"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        conn = get_db()
        user = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        conn.close()

        if user and check_password_hash(user["password_hash"], password):
            session["user_id"] = user["id"]
            session["name"] = user["name"]
            session["role"] = user["role"]
            flash(f"Welcome back, {user['name']}!", "success")
            return redirect(url_for("index"))
        flash("Invalid email or password.", "danger")
    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    flash("Logged out successfully.", "info")
    return redirect(url_for("login"))


@app.route("/agent", methods=["GET", "POST"])
@login_required(role="agent")
def agent_dashboard():
    conn = get_db()
    user_id = session["user_id"]

    if request.method == "POST":
        report_date = request.form.get("report_date")
        closed_not_sent = int(request.form.get("closed_not_sent") or 0)
        drafted = int(request.form.get("drafted") or 0)
        approved = int(request.form.get("approved") or 0)
        sent = int(request.form.get("sent") or 0)
        approved_dont_send = int(request.form.get("approved_dont_send") or 0)
        not_approved = int(request.form.get("not_approved") or 0)

        base_prod, waste_hrs, extra_hrs = calculate_metrics(sent)
        extra_status = "pending" if extra_hrs > 0 else "n/a"

        conn.execute("""
            INSERT INTO daily_reports (
                user_id, report_date, closed_not_sent, drafted, approved, sent,
                approved_dont_send, not_approved, base_productive_hrs, waste_hrs,
                extra_hrs, extra_status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            user_id, report_date, closed_not_sent, drafted, approved, sent,
            approved_dont_send, not_approved, base_prod, waste_hrs,
            extra_hrs, extra_status, datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        ))
        conn.commit()
        flash("Daily productivity report submitted successfully!", "success")
        return redirect(url_for("agent_dashboard"))

    reports = conn.execute("""
        SELECT * FROM daily_reports WHERE user_id = ? ORDER BY report_date DESC, id DESC
    """, (user_id,)).fetchall()

    outstanding_logs = conn.execute("""
        SELECT o.*, r.report_date
        FROM outstanding_logs o
        JOIN daily_reports r ON o.report_id = r.id
        WHERE o.user_id = ?
        ORDER BY o.id DESC
    """, (user_id,)).fetchall()

    total_sent = sum(r["sent"] for r in reports)
    total_base_prod = sum(r["base_productive_hrs"] for r in reports)
    total_waste = sum(r["waste_hrs"] for r in reports)
    approved_extra = sum(r["extra_hrs"] for r in reports if r["extra_status"] == "approved")
    approved_outstanding = sum(o["completed_hours"] for o in outstanding_logs if o["status"] == "approved")

    payable_hours = round(total_base_prod + approved_extra + approved_outstanding, 2)
    estimated_pay = round(payable_hours * HOURLY_RATE, 2)

    conn.close()
    return render_template(
        "agent_dashboard.html",
        reports=reports,
        outstanding_logs=outstanding_logs,
        total_sent=total_sent,
        total_waste=round(total_waste, 2),
        payable_hours=payable_hours,
        estimated_pay=estimated_pay,
        hourly_rate=HOURLY_RATE,
        daily_target=DAILY_TARGET,
    )


@app.route("/agent/complete-outstanding/<int:report_id>", methods=["POST"])
@login_required(role="agent")
def complete_outstanding(report_id):
    completed_sent = int(request.form.get("completed_sent_emails") or 0)
    if completed_sent <= 0:
        flash("Please enter a valid number of sent emails.", "danger")
        return redirect(url_for("agent_dashboard"))

    completed_hours = round(completed_sent / HOURLY_TARGET, 2)
    conn = get_db()
    conn.execute("""
        INSERT INTO outstanding_logs (user_id, report_id, completed_sent_emails, completed_hours, status, submitted_at)
        VALUES (?, ?, ?, ?, 'pending', ?)
    """, (session["user_id"], report_id, completed_sent, completed_hours, datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
    conn.commit()
    conn.close()
    flash("Outstanding hours submitted for Admin approval!", "success")
    return redirect(url_for("agent_dashboard"))


@app.route("/admin")
@login_required(role="admin")
def admin_dashboard():
    conn = get_db()

    all_reports = conn.execute("""
        SELECT r.*, u.name AS agent_name
        FROM daily_reports r
        JOIN users u ON r.user_id = u.id
        ORDER BY r.report_date DESC, r.id DESC
    """).fetchall()

    pending_extras = conn.execute("""
        SELECT r.*, u.name AS agent_name
        FROM daily_reports r
        JOIN users u ON r.user_id = u.id
        WHERE r.extra_status = 'pending'
        ORDER BY r.report_date DESC
    """).fetchall()

    pending_outstanding = conn.execute("""
        SELECT o.*, u.name AS agent_name, r.report_date
        FROM outstanding_logs o
        JOIN users u ON o.user_id = u.id
        JOIN daily_reports r ON o.report_id = r.id
        WHERE o.status = 'pending'
        ORDER BY o.id DESC
    """).fetchall()

    agents = conn.execute("SELECT id, name, email FROM users WHERE role = 'agent'").fetchall()
    payroll = []
    for ag in agents:
        ag_reports = [r for r in all_reports if r["user_id"] == ag["id"]]
        ag_out = conn.execute("""
            SELECT COALESCE(SUM(completed_hours), 0) AS hrs
            FROM outstanding_logs
            WHERE user_id = ? AND status = 'approved'
        """, (ag["id"],)).fetchone()["hrs"]

        base_prod = sum(r["base_productive_hrs"] for r in ag_reports)
        waste = sum(r["waste_hrs"] for r in ag_reports)
        app_extra = sum(r["extra_hrs"] for r in ag_reports if r["extra_status"] == "approved")
        total_sent = sum(r["sent"] for r in ag_reports)
        payable_hrs = round(base_prod + app_extra + ag_out, 2)
        pay_amount = round(payable_hrs * HOURLY_RATE, 2)

        payroll.append({
            "name": ag["name"],
            "email": ag["email"],
            "total_sent": total_sent,
            "base_prod": round(base_prod, 2),
            "waste": round(waste, 2),
            "approved_extra": round(app_extra, 2),
            "approved_outstanding": round(ag_out, 2),
            "payable_hrs": payable_hrs,
            "pay_amount": pay_amount,
        })

    conn.close()
    return render_template(
        "admin_dashboard.html",
        all_reports=all_reports,
        pending_extras=pending_extras,
        pending_outstanding=pending_outstanding,
        payroll=payroll,
        hourly_rate=HOURLY_RATE,
        total_agents=len(agents),
        total_sent_all=sum(r["sent"] for r in all_reports),
    )


@app.route("/admin/extra/<int:report_id>/<action>", methods=["POST"])
@login_required(role="admin")
def handle_extra(report_id, action):
    if action not in ("approved", "rejected"):
        return redirect(url_for("admin_dashboard"))
    conn = get_db()
    conn.execute("UPDATE daily_reports SET extra_status = ? WHERE id = ?", (action, report_id))
    conn.commit()
    conn.close()
    flash(f"Extra productivity marked as {action}.", "info")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/outstanding/<int:log_id>/<action>", methods=["POST"])
@login_required(role="admin")
def handle_outstanding(log_id, action):
    if action not in ("approved", "rejected"):
        return redirect(url_for("admin_dashboard"))
    conn = get_db()
    conn.execute("UPDATE outstanding_logs SET status = ? WHERE id = ?", (action, log_id))
    conn.commit()
    conn.close()
    flash(f"Outstanding log marked as {action}.", "info")
    return redirect(url_for("admin_dashboard"))


if __name__ == "__main__":
    init_db()
    app.run(debug=True)

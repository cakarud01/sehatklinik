import os
import secrets
import sqlite3
from datetime import date, datetime
from functools import wraps
from pathlib import Path

from flask import (
    Flask,
    abort,
    flash,
    g,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash


app = Flask(__name__)
app.config.update(
    SECRET_KEY=os.environ.get("SECRET_KEY", "change-this-secret-before-production"),
    DATABASE=os.environ.get("DATABASE_PATH", str(Path(__file__).parent / "data" / "clinic.db")),
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE", "0") == "1",
)


def connect_db():
    database = Path(app.config["DATABASE"])
    database.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(str(database))
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def init_db():
    db = connect_db()
    db.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY,
            username TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            full_name TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'staff'
        );
        CREATE TABLE IF NOT EXISTS patients (
            id INTEGER PRIMARY KEY,
            medical_record_no TEXT NOT NULL UNIQUE,
            full_name TEXT NOT NULL,
            national_id TEXT NOT NULL DEFAULT '',
            birth_date TEXT NOT NULL DEFAULT '',
            gender TEXT NOT NULL DEFAULT '',
            phone TEXT NOT NULL DEFAULT '',
            address TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS visits (
            id INTEGER PRIMARY KEY,
            patient_id INTEGER NOT NULL REFERENCES patients(id),
            visit_date TEXT NOT NULL,
            chief_complaint TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'Menunggu',
            doctor_name TEXT NOT NULL DEFAULT '',
            diagnosis TEXT NOT NULL DEFAULT '',
            notes TEXT NOT NULL DEFAULT '',
            prescription TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS invoices (
            id INTEGER PRIMARY KEY,
            patient_id INTEGER NOT NULL REFERENCES patients(id),
            visit_id INTEGER REFERENCES visits(id),
            description TEXT NOT NULL,
            amount INTEGER NOT NULL CHECK(amount >= 0),
            status TEXT NOT NULL DEFAULT 'Belum dibayar',
            created_at TEXT NOT NULL,
            paid_at TEXT
        );
        """
    )
    existing = db.execute("SELECT id FROM users WHERE username = 'admin'").fetchone()
    if not existing:
        db.execute(
            "INSERT INTO users (username, password_hash, full_name, role) VALUES (?, ?, ?, ?)",
            (
                "admin",
                generate_password_hash(
                    os.environ.get("ADMIN_PASSWORD", "admin123"), method="pbkdf2:sha256"
                ),
                "Administrator Klinik",
                "admin",
            ),
        )
    db.commit()
    db.close()


@app.before_request
def open_database():
    g.db = connect_db()
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_hex(24)
    if request.method == "POST":
        submitted = request.form.get("csrf_token", "")
        if not secrets.compare_digest(submitted, session["csrf_token"]):
            abort(400, description="Token formulir tidak valid. Muat ulang halaman dan coba kembali.")


@app.teardown_appcontext
def close_database(_error=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


@app.context_processor
def inject_globals():
    return {"csrf_token": session.get("csrf_token", "")}


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("login", next=request.path))
        return view(*args, **kwargs)

    return wrapped


def money(value):
    return "Rp {:,}".format(int(value or 0)).replace(",", ".")


app.jinja_env.filters["rupiah"] = money


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        user = g.db.execute(
            "SELECT * FROM users WHERE username = ?", (request.form.get("username", "").strip(),)
        ).fetchone()
        if user and check_password_hash(user["password_hash"], request.form.get("password", "")):
            session.clear()
            session["user_id"] = user["id"]
            session["full_name"] = user["full_name"]
            session["role"] = user["role"]
            session["csrf_token"] = secrets.token_hex(24)
            destination = request.args.get("next", "")
            return redirect(destination if destination.startswith("/") and not destination.startswith("//") else url_for("dashboard"))
        flash("Nama pengguna atau kata sandi tidak sesuai.", "error")
    return render_template("login.html")


@app.route("/logout", methods=["POST"])
@login_required
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/")
@login_required
def dashboard():
    today = date.today().isoformat()
    stats = {
        "patients": g.db.execute("SELECT COUNT(*) FROM patients").fetchone()[0],
        "today_visits": g.db.execute("SELECT COUNT(*) FROM visits WHERE visit_date = ?", (today,)).fetchone()[0],
        "waiting": g.db.execute("SELECT COUNT(*) FROM visits WHERE status = 'Menunggu'").fetchone()[0],
        "unpaid": g.db.execute("SELECT COALESCE(SUM(amount), 0) FROM invoices WHERE status = 'Belum dibayar'").fetchone()[0],
    }
    recent = g.db.execute(
        """SELECT v.*, p.full_name, p.medical_record_no FROM visits v
           JOIN patients p ON p.id = v.patient_id ORDER BY v.id DESC LIMIT 6"""
    ).fetchall()
    return render_template("dashboard.html", stats=stats, recent=recent)


@app.route("/patients")
@login_required
def patients():
    query = request.args.get("q", "").strip()
    search = f"%{query}%"
    records = g.db.execute(
        """SELECT * FROM patients WHERE (? = '' OR full_name LIKE ? OR medical_record_no LIKE ?
           OR phone LIKE ?) ORDER BY id DESC""",
        (query, search, search, search),
    ).fetchall()
    return render_template("patients.html", patients=records, query=query)


@app.route("/patients/new", methods=["GET", "POST"])
@login_required
def new_patient():
    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        if not full_name:
            flash("Nama pasien wajib diisi.", "error")
        else:
            today_code = datetime.now().strftime("RM%y%m%d")
            count = g.db.execute(
                "SELECT COUNT(*) FROM patients WHERE medical_record_no LIKE ?", (today_code + "%",)
            ).fetchone()[0]
            mrn = f"{today_code}{count + 1:04d}"
            try:
                cursor = g.db.execute(
                    """INSERT INTO patients (medical_record_no, full_name, national_id, birth_date,
                       gender, phone, address, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        mrn,
                        full_name,
                        request.form.get("national_id", "").strip(),
                        request.form.get("birth_date", ""),
                        request.form.get("gender", ""),
                        request.form.get("phone", "").strip(),
                        request.form.get("address", "").strip(),
                        datetime.now().isoformat(timespec="minutes"),
                    ),
                )
                g.db.commit()
                flash(f"Pasien {full_name} berhasil didaftarkan dengan nomor rekam medis {mrn}.", "success")
                return redirect(url_for("patient_detail", patient_id=cursor.lastrowid))
            except sqlite3.IntegrityError:
                g.db.rollback()
                flash("Nomor rekam medis duplikat. Silakan coba kembali.", "error")
    return render_template("patient_form.html", patient=None)


@app.route("/patients/<int:patient_id>")
@login_required
def patient_detail(patient_id):
    patient = g.db.execute("SELECT * FROM patients WHERE id = ?", (patient_id,)).fetchone()
    if not patient:
        abort(404)
    visits = g.db.execute(
        "SELECT * FROM visits WHERE patient_id = ? ORDER BY id DESC", (patient_id,)
    ).fetchall()
    return render_template("patient_form.html", patient=patient, visits=visits, detail=True)


@app.route("/patients/<int:patient_id>/edit", methods=["GET", "POST"])
@login_required
def edit_patient(patient_id):
    patient = g.db.execute("SELECT * FROM patients WHERE id = ?", (patient_id,)).fetchone()
    if not patient:
        abort(404)
    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        if not full_name:
            flash("Nama pasien wajib diisi.", "error")
        else:
            g.db.execute(
                """UPDATE patients SET full_name = ?, national_id = ?, birth_date = ?,
                   gender = ?, phone = ?, address = ? WHERE id = ?""",
                (
                    full_name,
                    request.form.get("national_id", "").strip(),
                    request.form.get("birth_date", ""),
                    request.form.get("gender", ""),
                    request.form.get("phone", "").strip(),
                    request.form.get("address", "").strip(),
                    patient_id,
                ),
            )
            g.db.commit()
            flash("Data pasien berhasil diperbarui.", "success")
            return redirect(url_for("patient_detail", patient_id=patient_id))
    return render_template("patient_form.html", patient=patient, detail=False)


@app.route("/visits")
@login_required
def visits():
    selected_date = request.args.get("date", date.today().isoformat())
    records = g.db.execute(
        """SELECT v.*, p.full_name, p.medical_record_no FROM visits v
           JOIN patients p ON p.id = v.patient_id WHERE v.visit_date = ?
           ORDER BY CASE v.status WHEN 'Menunggu' THEN 0 WHEN 'Diperiksa' THEN 1 ELSE 2 END, v.id""",
        (selected_date,),
    ).fetchall()
    return render_template("visits.html", visits=records, selected_date=selected_date)


@app.route("/visits/new", methods=["GET", "POST"])
@login_required
def new_visit():
    patient_list = g.db.execute("SELECT id, full_name, medical_record_no FROM patients ORDER BY full_name").fetchall()
    if request.method == "POST":
        patient_id = request.form.get("patient_id", type=int)
        complaint = request.form.get("chief_complaint", "").strip()
        if not patient_id or not complaint:
            flash("Pasien dan keluhan utama wajib diisi.", "error")
        elif not g.db.execute("SELECT id FROM patients WHERE id = ?", (patient_id,)).fetchone():
            flash("Pasien tidak ditemukan.", "error")
        else:
            g.db.execute(
                """INSERT INTO visits (patient_id, visit_date, chief_complaint, doctor_name, created_at)
                   VALUES (?, ?, ?, ?, ?)""",
                (
                    patient_id,
                    request.form.get("visit_date") or date.today().isoformat(),
                    complaint,
                    request.form.get("doctor_name", "").strip(),
                    datetime.now().isoformat(timespec="minutes"),
                ),
            )
            g.db.commit()
            flash("Kunjungan baru masuk ke antrean.", "success")
            return redirect(url_for("visits"))
    return render_template("visit_form.html", patients=patient_list, today=date.today().isoformat())


@app.route("/visits/<int:visit_id>/consult", methods=["GET", "POST"])
@login_required
def consult(visit_id):
    visit = g.db.execute(
        """SELECT v.*, p.full_name, p.medical_record_no, p.birth_date, p.gender, p.phone
           FROM visits v JOIN patients p ON p.id = v.patient_id WHERE v.id = ?""",
        (visit_id,),
    ).fetchone()
    if not visit:
        abort(404)
    if request.method == "POST":
        status = request.form.get("status", "Diperiksa")
        if status not in ("Diperiksa", "Selesai"):
            status = "Diperiksa"
        g.db.execute(
            """UPDATE visits SET status = ?, doctor_name = ?, diagnosis = ?, notes = ?, prescription = ?
               WHERE id = ?""",
            (
                status,
                request.form.get("doctor_name", "").strip(),
                request.form.get("diagnosis", "").strip(),
                request.form.get("notes", "").strip(),
                request.form.get("prescription", "").strip(),
                visit_id,
            ),
        )
        g.db.commit()
        flash("Catatan pemeriksaan berhasil disimpan.", "success")
        return redirect(url_for("consult", visit_id=visit_id))
    return render_template("consultation.html", visit=visit)


@app.route("/finance", methods=["GET", "POST"])
@login_required
def finance():
    if request.method == "POST":
        action = request.form.get("action")
        if action == "create":
            patient_id = request.form.get("patient_id", type=int)
            amount = request.form.get("amount", type=int)
            description = request.form.get("description", "").strip()
            if not patient_id or amount is None or amount < 0 or not description:
                flash("Lengkapi pasien, deskripsi, dan nominal tagihan yang valid.", "error")
            elif not g.db.execute("SELECT id FROM patients WHERE id = ?", (patient_id,)).fetchone():
                flash("Pasien tidak ditemukan.", "error")
            else:
                visit_id = request.form.get("visit_id", type=int)
                if visit_id and not g.db.execute(
                    "SELECT id FROM visits WHERE id = ? AND patient_id = ?", (visit_id, patient_id)
                ).fetchone():
                    flash("Kunjungan yang dipilih bukan milik pasien tersebut.", "error")
                else:
                    g.db.execute(
                        """INSERT INTO invoices (patient_id, visit_id, description, amount, created_at)
                           VALUES (?, ?, ?, ?, ?)""",
                        (patient_id, visit_id or None, description, amount, datetime.now().isoformat(timespec="minutes")),
                    )
                    g.db.commit()
                    flash("Tagihan berhasil dibuat.", "success")
                    return redirect(url_for("finance"))
        elif action == "pay":
            invoice_id = request.form.get("invoice_id", type=int)
            g.db.execute(
                "UPDATE invoices SET status = 'Lunas', paid_at = ? WHERE id = ? AND status = 'Belum dibayar'",
                (datetime.now().isoformat(timespec="minutes"), invoice_id),
            )
            g.db.commit()
            flash("Pembayaran berhasil dicatat.", "success")
            return redirect(url_for("finance"))
    invoices = g.db.execute(
        """SELECT i.*, p.full_name, p.medical_record_no FROM invoices i
           JOIN patients p ON p.id = i.patient_id ORDER BY i.id DESC"""
    ).fetchall()
    patients_list = g.db.execute("SELECT id, full_name, medical_record_no FROM patients ORDER BY full_name").fetchall()
    recent_visits = g.db.execute(
        """SELECT v.id, v.patient_id, v.visit_date, v.chief_complaint, p.full_name
           FROM visits v JOIN patients p ON p.id = v.patient_id ORDER BY v.id DESC LIMIT 100"""
    ).fetchall()
    summary = g.db.execute(
        """SELECT COALESCE(SUM(CASE WHEN status = 'Lunas' THEN amount ELSE 0 END), 0) AS paid,
           COALESCE(SUM(CASE WHEN status = 'Belum dibayar' THEN amount ELSE 0 END), 0) AS unpaid FROM invoices"""
    ).fetchone()
    return render_template(
        "finance.html",
        invoices=invoices,
        patients=patients_list,
        recent_visits=recent_visits,
        summary=summary,
    )


@app.errorhandler(400)
@app.errorhandler(404)
def handle_error(error):
    return render_template("error.html", error=error), error.code


init_db()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "8000")))

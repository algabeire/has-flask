from flask import Flask, render_template, request, redirect, url_for, flash, g, session
import hmac
import os
import sqlite3
from pathlib import Path
from datetime import date, datetime

BASE_DIR = Path(__file__).resolve().parent
DATABASE = BASE_DIR / "hms.db"

app = Flask(__name__)
app.config["SECRET_KEY"] = "change-this-secret-key-in-production"
ADMIN_USERNAME = os.environ.get("HMS_ADMIN_USERNAME", "admin")
ADMIN_PASSWORD = os.environ.get("HMS_ADMIN_PASSWORD", "admin123")


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DATABASE)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


@app.teardown_appcontext
def close_db(exception=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def query(sql, params=(), one=False):
    cur = get_db().execute(sql, params)
    rows = cur.fetchall()
    cur.close()
    return rows[0] if one and rows else (None if one else rows)


def execute(sql, params=()):
    db = get_db()
    cur = db.execute(sql, params)
    db.commit()
    return cur.lastrowid


def init_db():
    db = get_db()
    db.executescript("""
    CREATE TABLE IF NOT EXISTS doctors (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        specialty TEXT NOT NULL,
        department TEXT NOT NULL,
        phone TEXT,
        email TEXT,
        status TEXT NOT NULL DEFAULT 'Available',
        room TEXT,
        experience INTEGER DEFAULT 0
    );

    CREATE TABLE IF NOT EXISTS patients (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        patient_no TEXT UNIQUE NOT NULL,
        name TEXT NOT NULL,
        dob TEXT,
        gender TEXT,
        phone TEXT,
        email TEXT,
        address TEXT,
        blood_group TEXT,
        emergency_contact TEXT,
        emergency_phone TEXT,
        status TEXT NOT NULL DEFAULT 'Active',
        created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS appointments (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        patient_id INTEGER NOT NULL,
        doctor_id INTEGER NOT NULL,
        appointment_date TEXT NOT NULL,
        appointment_time TEXT NOT NULL,
        reason TEXT,
        status TEXT NOT NULL DEFAULT 'Scheduled',
        FOREIGN KEY(patient_id) REFERENCES patients(id) ON DELETE CASCADE,
        FOREIGN KEY(doctor_id) REFERENCES doctors(id) ON DELETE CASCADE
    );

    CREATE TABLE IF NOT EXISTS beds (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        ward TEXT NOT NULL,
        room TEXT NOT NULL,
        bed_number TEXT NOT NULL,
        type TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'Available',
        patient_id INTEGER,
        FOREIGN KEY(patient_id) REFERENCES patients(id) ON DELETE SET NULL
    );

    CREATE TABLE IF NOT EXISTS invoices (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        invoice_no TEXT UNIQUE NOT NULL,
        patient_id INTEGER NOT NULL,
        description TEXT NOT NULL,
        amount REAL NOT NULL,
        paid REAL NOT NULL DEFAULT 0,
        status TEXT NOT NULL DEFAULT 'Pending',
        invoice_date TEXT NOT NULL,
        FOREIGN KEY(patient_id) REFERENCES patients(id) ON DELETE CASCADE
    );

    CREATE TABLE IF NOT EXISTS medical_records (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        patient_id INTEGER NOT NULL,
        visit_date TEXT NOT NULL,
        diagnosis TEXT,
        symptoms TEXT,
        medications TEXT,
        allergies TEXT,
        blood_pressure TEXT,
        temperature TEXT,
        weight TEXT,
        notes TEXT,
        FOREIGN KEY(patient_id) REFERENCES patients(id) ON DELETE CASCADE
    );
    """)
    db.commit()

    if db.execute("SELECT COUNT(*) FROM doctors").fetchone()[0] == 0:
        doctors = [
            ("Dr. Sarah Mitchell", "Cardiology", "Cardiology", "+44 20 7000 1001", "sarah@medicore.local", "Available", "C-201", 14),
            ("Dr. Ahmed Khan", "Neurology", "Neurology", "+44 20 7000 1002", "ahmed@medicore.local", "Available", "N-104", 11),
            ("Dr. Emily Carter", "Paediatrics", "Paediatrics", "+44 20 7000 1003", "emily@medicore.local", "In consultation", "P-302", 9),
            ("Dr. James Wilson", "Orthopaedics", "Orthopaedics", "+44 20 7000 1004", "james@medicore.local", "Available", "O-110", 17),
            ("Dr. Olivia Brown", "Dermatology", "Dermatology", "+44 20 7000 1005", "olivia@medicore.local", "On leave", "D-205", 8),
        ]
        db.executemany("""INSERT INTO doctors
            (name,specialty,department,phone,email,status,room,experience)
            VALUES (?,?,?,?,?,?,?,?)""", doctors)

    if db.execute("SELECT COUNT(*) FROM patients").fetchone()[0] == 0:
        today = date.today().isoformat()
        patients = [
            ("P-1001", "Michael Anderson", "1984-04-18", "Male", "+44 7700 900101", "michael@example.com", "London", "O+", "Jane Anderson", "+44 7700 900201", "Active", today),
            ("P-1002", "Sophia Williams", "1991-09-02", "Female", "+44 7700 900102", "sophia@example.com", "London", "A+", "David Williams", "+44 7700 900202", "Active", today),
            ("P-1003", "Daniel Taylor", "1975-12-11", "Male", "+44 7700 900103", "daniel@example.com", "Croydon", "B+", "Laura Taylor", "+44 7700 900203", "Admitted", today),
            ("P-1004", "Amelia Jones", "2002-06-27", "Female", "+44 7700 900104", "amelia@example.com", "Wembley", "AB+", "Mark Jones", "+44 7700 900204", "Active", today),
            ("P-1005", "Noah Davies", "1968-02-09", "Male", "+44 7700 900105", "noah@example.com", "Bromley", "O-", "Grace Davies", "+44 7700 900205", "Discharged", today),
        ]
        db.executemany("""INSERT INTO patients
            (patient_no,name,dob,gender,phone,email,address,blood_group,
             emergency_contact,emergency_phone,status,created_at)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""", patients)

    if db.execute("SELECT COUNT(*) FROM appointments").fetchone()[0] == 0:
        tomorrow = date.fromordinal(date.today().toordinal() + 1).isoformat()
        db.executemany("""INSERT INTO appointments
            (patient_id,doctor_id,appointment_date,appointment_time,reason,status)
            VALUES (?,?,?,?,?,?)""", [
            (1, 1, date.today().isoformat(), "09:30", "Cardiology review", "Confirmed"),
            (2, 2, date.today().isoformat(), "11:00", "Neurology consultation", "Scheduled"),
            (3, 4, tomorrow, "10:00", "Follow-up", "Scheduled"),
            (4, 3, tomorrow, "14:30", "Routine paediatric review", "Scheduled"),
        ])

    if db.execute("SELECT COUNT(*) FROM beds").fetchone()[0] == 0:
        beds = []
        for i in range(1, 9):
            beds.append(("West Wing", "W-10", f"W10-{i:02d}", "General", "Occupied" if i <= 3 else "Available", i if i <= 3 else None))
        for i in range(1, 7):
            beds.append(("Cardiology", "C-20", f"C20-{i:02d}", "Cardiac", "Occupied" if i <= 2 else "Available", i + 1 if i <= 2 else None))
        for i in range(1, 7):
            beds.append(("Private", "P-30", f"P30-{i:02d}", "Private", "Reserved" if i == 1 else "Available", None))
        db.executemany("""INSERT INTO beds
            (ward,room,bed_number,type,status,patient_id)
            VALUES (?,?,?,?,?,?)""", beds)

    if db.execute("SELECT COUNT(*) FROM invoices").fetchone()[0] == 0:
        today = date.today().isoformat()
        db.executemany("""INSERT INTO invoices
            (invoice_no,patient_id,description,amount,paid,status,invoice_date)
            VALUES (?,?,?,?,?,?,?)""", [
            ("INV-2026-001", 1, "Cardiology consultation", 180.00, 180.00, "Paid", today),
            ("INV-2026-002", 2, "Neurology consultation + tests", 420.00, 200.00, "Partial", today),
            ("INV-2026-003", 3, "Inpatient care", 1250.00, 0.00, "Pending", today),
            ("INV-2026-004", 4, "Paediatric consultation", 120.00, 120.00, "Paid", today),
        ])

    if db.execute("SELECT COUNT(*) FROM medical_records").fetchone()[0] == 0:
        today = date.today().isoformat()
        db.executemany("""INSERT INTO medical_records
            (patient_id,visit_date,diagnosis,symptoms,medications,allergies,
             blood_pressure,temperature,weight,notes)
            VALUES (?,?,?,?,?,?,?,?,?,?)""", [
            (1, today, "Hypertension", "Occasional headache", "Amlodipine 5mg",
             "Penicillin", "132/84", "36.7 °C", "82 kg", "Continue monitoring blood pressure."),
            (2, today, "Migraine", "Recurring headache and photophobia", "Sumatriptan",
             "None known", "118/76", "36.6 °C", "67 kg", "Review in four weeks."),
            (3, today, "Knee osteoarthritis", "Knee pain and stiffness", "Paracetamol",
             "NSAIDs", "126/80", "36.8 °C", "91 kg", "Physiotherapy recommended."),
        ])
    db.commit()


@app.context_processor
def global_data():
    return {
        "today": date.today().isoformat(),
        "current_year": date.today().year
    }


@app.before_request
def require_admin_login():
    if request.endpoint in {"login", "static"}:
        return
    if not session.get("admin_logged_in"):
        return redirect(url_for("login", next=request.path))


@app.route("/", methods=["GET", "POST"])
def login():
    if session.get("admin_logged_in"):
        return redirect(url_for("dashboard"))

    next_url = request.form.get("next") or request.args.get("next") or url_for("dashboard")
    if not next_url.startswith("/") or next_url.startswith("//"):
        next_url = url_for("dashboard")
    if request.method == "POST":
        username = request.form.get("username", "")
        password = request.form.get("password", "")
        if hmac.compare_digest(username, ADMIN_USERNAME) and hmac.compare_digest(password, ADMIN_PASSWORD):
            session.clear()
            session["admin_logged_in"] = True
            return redirect(next_url)
        flash("Invalid administrator credentials.", "error")
    return render_template("login.html", next_url=next_url)


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/dashboard")
def dashboard():
    stats = {
        "patients": query("SELECT COUNT(*) c FROM patients", one=True)["c"],
        "doctors": query("SELECT COUNT(*) c FROM doctors", one=True)["c"],
        "appointments": query("SELECT COUNT(*) c FROM appointments WHERE appointment_date=?", (date.today().isoformat(),), one=True)["c"],
        "beds": query("SELECT COUNT(*) c FROM beds WHERE status='Available'", one=True)["c"],
        "occupied": query("SELECT COUNT(*) c FROM beds WHERE status='Occupied'", one=True)["c"],
        "revenue": query("SELECT COALESCE(SUM(paid),0) s FROM invoices", one=True)["s"],
        "outstanding": query("SELECT COALESCE(SUM(amount-paid),0) s FROM invoices", one=True)["s"],
    }
    total_beds = stats["beds"] + stats["occupied"] + query("SELECT COUNT(*) c FROM beds WHERE status='Reserved'", one=True)["c"]
    stats["occupancy"] = round((stats["occupied"] / total_beds) * 100) if total_beds else 0

    appointments = query("""
        SELECT a.*, p.name patient_name, p.patient_no, d.name doctor_name,
               d.specialty
        FROM appointments a
        JOIN patients p ON p.id=a.patient_id
        JOIN doctors d ON d.id=a.doctor_id
        ORDER BY a.appointment_date, a.appointment_time
        LIMIT 6
    """)
    patients = query("SELECT * FROM patients ORDER BY id DESC LIMIT 5")
    return render_template("dashboard.html", stats=stats, appointments=appointments, patients=patients)


@app.route("/doctors")
def doctors():
    q = request.args.get("q", "").strip()
    if q:
        rows = query("""SELECT * FROM doctors
                        WHERE name LIKE ? OR specialty LIKE ? OR department LIKE ?
                        ORDER BY name""", (f"%{q}%", f"%{q}%", f"%{q}%"))
    else:
        rows = query("SELECT * FROM doctors ORDER BY name")
    return render_template("doctors/index.html", doctors=rows, q=q)


@app.route("/doctors/new", methods=["GET", "POST"])
def doctor_new():
    if request.method == "POST":
        execute("""INSERT INTO doctors
            (name,specialty,department,phone,email,status,room,experience)
            VALUES (?,?,?,?,?,?,?,?)""", (
            request.form["name"], request.form["specialty"], request.form["department"],
            request.form.get("phone"), request.form.get("email"),
            request.form.get("status", "Available"), request.form.get("room"),
            request.form.get("experience") or 0
        ))
        flash("Doctor added successfully.", "success")
        return redirect(url_for("doctors"))
    return render_template("doctors/form.html", doctor=None)


@app.route("/doctors/<int:doctor_id>/edit", methods=["GET", "POST"])
def doctor_edit(doctor_id):
    doctor = query("SELECT * FROM doctors WHERE id=?", (doctor_id,), one=True)
    if not doctor:
        return "Doctor not found", 404
    if request.method == "POST":
        execute("""UPDATE doctors SET name=?,specialty=?,department=?,phone=?,email=?,
                   status=?,room=?,experience=? WHERE id=?""", (
            request.form["name"], request.form["specialty"], request.form["department"],
            request.form.get("phone"), request.form.get("email"),
            request.form.get("status"), request.form.get("room"),
            request.form.get("experience") or 0, doctor_id
        ))
        flash("Doctor updated.", "success")
        return redirect(url_for("doctors"))
    return render_template("doctors/form.html", doctor=doctor)


@app.route("/doctors/<int:doctor_id>/delete", methods=["POST"])
def doctor_delete(doctor_id):
    execute("DELETE FROM doctors WHERE id=?", (doctor_id,))
    flash("Doctor removed.", "success")
    return redirect(url_for("doctors"))


@app.route("/patients")
def patients():
    q = request.args.get("q", "").strip()
    if q:
        rows = query("""SELECT * FROM patients
                        WHERE name LIKE ? OR patient_no LIKE ? OR phone LIKE ?
                        ORDER BY id DESC""", (f"%{q}%", f"%{q}%", f"%{q}%"))
    else:
        rows = query("SELECT * FROM patients ORDER BY id DESC")
    return render_template("patients/index.html", patients=rows, q=q)


@app.route("/patients/new", methods=["GET", "POST"])
def patient_new():
    if request.method == "POST":
        patient_no = request.form.get("patient_no") or f"P-{1000 + (query('SELECT COUNT(*) c FROM patients', one=True)['c'] + 1)}"
        try:
            execute("""INSERT INTO patients
                (patient_no,name,dob,gender,phone,email,address,blood_group,
                 emergency_contact,emergency_phone,status,created_at)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""", (
                patient_no, request.form["name"], request.form.get("dob"),
                request.form.get("gender"), request.form.get("phone"),
                request.form.get("email"), request.form.get("address"),
                request.form.get("blood_group"), request.form.get("emergency_contact"),
                request.form.get("emergency_phone"), request.form.get("status", "Active"),
                datetime.now().isoformat(timespec="seconds")
            ))
        except sqlite3.IntegrityError:
            flash("Patient number already exists.", "error")
            return render_template("patients/form.html", patient=request.form)
        flash("Patient registered successfully.", "success")
        return redirect(url_for("patients"))
    return render_template("patients/form.html", patient=None)


@app.route("/patients/<int:patient_id>")
def patient_profile(patient_id):
    patient = query("SELECT * FROM patients WHERE id=?", (patient_id,), one=True)
    if not patient:
        return "Patient not found", 404
    records = query("""SELECT * FROM medical_records WHERE patient_id=?
                       ORDER BY visit_date DESC, id DESC""", (patient_id,))
    appointments = query("""SELECT a.*, d.name doctor_name, d.specialty
                            FROM appointments a JOIN doctors d ON d.id=a.doctor_id
                            WHERE a.patient_id=? ORDER BY a.appointment_date DESC""", (patient_id,))
    invoices = query("""SELECT * FROM invoices WHERE patient_id=?
                        ORDER BY invoice_date DESC, id DESC""", (patient_id,))
    return render_template("patients/profile.html", patient=patient, records=records,
                           appointments=appointments, invoices=invoices)


@app.route("/patients/<int:patient_id>/edit", methods=["GET", "POST"])
def patient_edit(patient_id):
    patient = query("SELECT * FROM patients WHERE id=?", (patient_id,), one=True)
    if not patient:
        return "Patient not found", 404
    if request.method == "POST":
        execute("""UPDATE patients SET name=?,dob=?,gender=?,phone=?,email=?,address=?,
                   blood_group=?,emergency_contact=?,emergency_phone=?,status=?
                   WHERE id=?""", (
            request.form["name"], request.form.get("dob"), request.form.get("gender"),
            request.form.get("phone"), request.form.get("email"), request.form.get("address"),
            request.form.get("blood_group"), request.form.get("emergency_contact"),
            request.form.get("emergency_phone"), request.form.get("status"), patient_id
        ))
        flash("Patient updated.", "success")
        return redirect(url_for("patient_profile", patient_id=patient_id))
    return render_template("patients/form.html", patient=patient)


@app.route("/patients/<int:patient_id>/delete", methods=["POST"])
def patient_delete(patient_id):
    execute("DELETE FROM patients WHERE id=?", (patient_id,))
    flash("Patient deleted.", "success")
    return redirect(url_for("patients"))


@app.route("/appointments")
def appointments():
    rows = query("""SELECT a.*, p.name patient_name, p.patient_no, d.name doctor_name,
                    d.specialty FROM appointments a
                    JOIN patients p ON p.id=a.patient_id
                    JOIN doctors d ON d.id=a.doctor_id
                    ORDER BY a.appointment_date DESC, a.appointment_time DESC""")
    return render_template("appointments/index.html", appointments=rows)


@app.route("/appointments/new", methods=["GET", "POST"])
def appointment_new():
    patients = query("SELECT id,name,patient_no FROM patients ORDER BY name")
    doctors = query("SELECT id,name,specialty FROM doctors ORDER BY name")
    if request.method == "POST":
        execute("""INSERT INTO appointments
            (patient_id,doctor_id,appointment_date,appointment_time,reason,status)
            VALUES (?,?,?,?,?,?)""", (
            request.form["patient_id"], request.form["doctor_id"],
            request.form["appointment_date"], request.form["appointment_time"],
            request.form.get("reason"), request.form.get("status", "Scheduled")
        ))
        flash("Appointment created.", "success")
        return redirect(url_for("appointments"))
    return render_template("appointments/form.html", patients=patients, doctors=doctors)


@app.route("/appointments/<int:appointment_id>/status", methods=["POST"])
def appointment_status(appointment_id):
    execute("UPDATE appointments SET status=? WHERE id=?",
            (request.form["status"], appointment_id))
    flash("Appointment status updated.", "success")
    return redirect(url_for("appointments"))


@app.route("/beds")
def beds():
    rows = query("""SELECT b.*, p.name patient_name, p.patient_no
                    FROM beds b LEFT JOIN patients p ON p.id=b.patient_id
                    ORDER BY b.ward,b.room,b.bed_number""")
    summary = {
        "total": len(rows),
        "available": sum(1 for x in rows if x["status"] == "Available"),
        "occupied": sum(1 for x in rows if x["status"] == "Occupied"),
        "reserved": sum(1 for x in rows if x["status"] == "Reserved"),
    }
    patients = query("SELECT id,name,patient_no FROM patients WHERE status='Admitted' OR status='Active' ORDER BY name")
    return render_template("beds/index.html", beds=rows, summary=summary, patients=patients)


@app.route("/beds/<int:bed_id>", methods=["POST"])
def bed_update(bed_id):
    status = request.form["status"]
    patient_id = request.form.get("patient_id") or None
    if status != "Occupied":
        patient_id = None
    execute("UPDATE beds SET status=?, patient_id=? WHERE id=?", (status, patient_id, bed_id))
    flash("Bed status updated.", "success")
    return redirect(url_for("beds"))


@app.route("/billing")
def billing():
    rows = query("""SELECT i.*, p.name patient_name, p.patient_no
                    FROM invoices i JOIN patients p ON p.id=i.patient_id
                    ORDER BY i.invoice_date DESC, i.id DESC""")
    total = sum(x["amount"] for x in rows)
    paid = sum(x["paid"] for x in rows)
    outstanding = total - paid
    return render_template("billing/index.html", invoices=rows,
                           total=total, paid=paid, outstanding=outstanding)


@app.route("/billing/new", methods=["GET", "POST"])
def billing_new():
    patients = query("SELECT id,name,patient_no FROM patients ORDER BY name")
    if request.method == "POST":
        amount = float(request.form["amount"])
        paid = float(request.form.get("paid") or 0)
        if paid >= amount:
            status = "Paid"
            paid = amount
        elif paid > 0:
            status = "Partial"
        else:
            status = "Pending"
        count = query("SELECT COUNT(*) c FROM invoices", one=True)["c"] + 1
        invoice_no = f"INV-{date.today().year}-{count:03d}"
        execute("""INSERT INTO invoices
            (invoice_no,patient_id,description,amount,paid,status,invoice_date)
            VALUES (?,?,?,?,?,?,?)""", (
            invoice_no, request.form["patient_id"], request.form["description"],
            amount, paid, status, date.today().isoformat()
        ))
        flash("Invoice created.", "success")
        return redirect(url_for("billing"))
    return render_template("billing/form.html", patients=patients)


@app.route("/billing/<int:invoice_id>/payment", methods=["POST"])
def billing_payment(invoice_id):
    invoice = query("SELECT * FROM invoices WHERE id=?", (invoice_id,), one=True)
    if not invoice:
        return "Invoice not found", 404
    payment = float(request.form["payment"])
    paid = min(invoice["amount"], invoice["paid"] + max(0, payment))
    status = "Paid" if paid >= invoice["amount"] else ("Partial" if paid > 0 else "Pending")
    execute("UPDATE invoices SET paid=?,status=? WHERE id=?", (paid, status, invoice_id))
    flash("Payment recorded.", "success")
    return redirect(url_for("billing"))


@app.route("/emr")
def emr():
    patients = query("SELECT * FROM patients ORDER BY name")
    recent = query("""SELECT m.*, p.name patient_name, p.patient_no
                      FROM medical_records m JOIN patients p ON p.id=m.patient_id
                      ORDER BY m.visit_date DESC, m.id DESC LIMIT 10""")
    return render_template("emr/index.html", patients=patients, recent=recent)


@app.route("/emr/<int:patient_id>", methods=["GET", "POST"])
def emr_patient(patient_id):
    patient = query("SELECT * FROM patients WHERE id=?", (patient_id,), one=True)
    if not patient:
        return "Patient not found", 404
    if request.method == "POST":
        execute("""INSERT INTO medical_records
            (patient_id,visit_date,diagnosis,symptoms,medications,allergies,
             blood_pressure,temperature,weight,notes)
            VALUES (?,?,?,?,?,?,?,?,?,?)""", (
            patient_id, request.form["visit_date"], request.form.get("diagnosis"),
            request.form.get("symptoms"), request.form.get("medications"),
            request.form.get("allergies"), request.form.get("blood_pressure"),
            request.form.get("temperature"), request.form.get("weight"),
            request.form.get("notes")
        ))
        flash("Medical record added.", "success")
        return redirect(url_for("emr_patient", patient_id=patient_id))
    records = query("""SELECT * FROM medical_records WHERE patient_id=?
                       ORDER BY visit_date DESC, id DESC""", (patient_id,))
    return render_template("emr/patient.html", patient=patient, records=records)


@app.errorhandler(404)
def not_found(error):
    return render_template("404.html"), 404


with app.app_context():
    init_db()


if __name__ == "__main__":
    app.run(debug=True)

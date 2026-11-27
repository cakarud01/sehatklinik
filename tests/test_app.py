import os
import tempfile
import unittest

os.environ["DATABASE_PATH"] = os.path.join(tempfile.gettempdir(), "sim-klinik-test-default.db")
os.environ["SECRET_KEY"] = "test-secret"

import app as clinic_app


class ClinicAppTest(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        clinic_app.app.config.update(
            TESTING=True,
            DATABASE=os.path.join(self.tempdir.name, "clinic.db"),
            SECRET_KEY="test-secret",
        )
        clinic_app.init_db()
        self.client = clinic_app.app.test_client()

    def tearDown(self):
        self.tempdir.cleanup()

    def token(self, response):
        html = response.get_data(as_text=True)
        marker = 'name="csrf_token" value="'
        return html.split(marker, 1)[1].split('"', 1)[0]

    def login(self):
        response = self.client.get("/login")
        return self.client.post(
            "/login",
            data={"csrf_token": self.token(response), "username": "admin", "password": "admin123"},
            follow_redirects=True,
        )

    def test_login_and_create_patient_and_visit(self):
        response = self.login()
        self.assertIn(b"Dashboard", response.data)

        patient_form = self.client.get("/patients/new")
        response = self.client.post(
            "/patients/new",
            data={
                "csrf_token": self.token(patient_form),
                "full_name": "Siti Aminah",
                "phone": "08123456789",
                "gender": "Perempuan",
            },
            follow_redirects=True,
        )
        self.assertIn(b"Siti Aminah", response.data)
        self.assertIn(b"RM", response.data)
        edit_form = self.client.get("/patients/1/edit")
        response = self.client.post(
            "/patients/1/edit",
            data={
                "csrf_token": self.token(edit_form),
                "full_name": "Siti Aminah Putri",
                "phone": "08123456789",
                "gender": "Perempuan",
            },
            follow_redirects=True,
        )
        self.assertIn(b"Siti Aminah Putri", response.data)

        visit_form = self.client.get("/visits/new")
        response = self.client.post(
            "/visits/new",
            data={
                "csrf_token": self.token(visit_form),
                "patient_id": "1",
                "visit_date": "2026-11-28",
                "chief_complaint": "Demam",
            },
            follow_redirects=True,
        )
        self.assertIn(b"Demam", response.data)
        self.assertIn(b"Siti Aminah", response.data)

    def test_post_without_csrf_is_rejected(self):
        response = self.client.post("/login", data={"username": "admin", "password": "admin123"})
        self.assertEqual(response.status_code, 400)

    def test_finance_invoice_and_payment_workflow(self):
        self.login()
        db = clinic_app.connect_db()
        db.execute(
            """INSERT INTO patients (medical_record_no, full_name, created_at)
               VALUES ('RMTEST0001', 'Budi Santoso', '2026-11-28T08:00')"""
        )
        db.commit()
        db.close()

        finance = self.client.get("/finance")
        response = self.client.post(
            "/finance",
            data={
                "csrf_token": self.token(finance),
                "action": "create",
                "patient_id": "1",
                "description": "Konsultasi umum",
                "amount": "150000",
            },
            follow_redirects=True,
        )
        self.assertIn(b"Rp 150.000", response.data)
        finance = self.client.get("/finance")
        response = self.client.post(
            "/finance",
            data={"csrf_token": self.token(finance), "action": "pay", "invoice_id": "1"},
            follow_redirects=True,
        )
        self.assertIn(b"Lunas", response.data)

    def test_consultation_saves_medical_record(self):
        self.login()
        db = clinic_app.connect_db()
        db.execute(
            """INSERT INTO patients (medical_record_no, full_name, created_at)
               VALUES ('RMTEST0002', 'Dewi Lestari', '2026-11-28T08:00')"""
        )
        db.execute(
            """INSERT INTO visits (patient_id, visit_date, chief_complaint, created_at)
               VALUES (1, '2026-11-28', 'Batuk', '2026-11-28T08:00')"""
        )
        db.commit()
        db.close()
        response = self.client.get("/visits/1/consult")
        response = self.client.post(
            "/visits/1/consult",
            data={
                "csrf_token": self.token(response),
                "doctor_name": "dr. Andi",
                "diagnosis": "ISPA ringan",
                "notes": "Istirahat cukup.",
                "prescription": "Paracetamol 500 mg, 3 kali sehari",
                "status": "Selesai",
            },
            follow_redirects=True,
        )
        self.assertIn(b"ISPA ringan", response.data)
        self.assertIn(b"Selesai", response.data)


if __name__ == "__main__":
    unittest.main()

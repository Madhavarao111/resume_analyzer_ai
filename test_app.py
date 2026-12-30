"""Run with python -m unittest. All requests use a temporary database."""

import hashlib
import hmac
import json
import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import patch
import httpx
from fastapi.testclient import TestClient

from docx import Document

from analyzer import analyze_resume, skills

import app as web
import database as db
import payments
import admin
import gemini


RESUME = "Sam Example\nsam@example.org\nSkills: Python, SQL\nProjects 2025\nBuilt a tool for 120 users."
JOB = "Python, PostgreSQL, AWS and SQL"
FORM = {"resume_text": RESUME, "job_description": JOB}


class ScoringTests(unittest.TestCase):
    def test_whole_terms_and_aliases(self):
        self.assertEqual(skills("React.js, Node.js, MySQL, C++, C# and AWS"),
                         {"React", "Node.js", "MySQL", "C++", "C#", "AWS"})
        self.assertEqual(skills("K8s, JS, Postgres, POWER BI and Amazon Web Services"),
                         {"Kubernetes", "JavaScript", "PostgreSQL", "Power BI", "AWS"})
        self.assertNotIn("Java", skills("JavaScript"))

    def test_report_is_repeatable_and_explainable(self):
        data = analyze_resume(RESUME, JOB)
        self.assertEqual(data, analyze_resume(RESUME, JOB))
        self.assertEqual(data["skills_found"], ["Python", "SQL"])
        self.assertEqual(data["skills_missing"], ["AWS", "PostgreSQL"])
        self.assertEqual(data["skills_score"], 50)
        # Two mentions at 60% and two missing at 0% give 30% job evidence.
        self.assertEqual(data["review"]["evidence"], 30)
        self.assertEqual(data["overall_score"], 58)
        self.assertIn("AWS", data["improvements"][0]["description"])

    def test_priority_aliases_and_alternatives(self):
        job = "Required skills\nPython or Java\nSQL\nPreferred qualifications\nAWS\nResponsibilities\nGit"
        resume = "Skills: SQL\nProjects 2024\nBuilt a Java service on Amazon Web Services."
        data = analyze_resume(resume, job)
        rows = {r["name"]: r for r in data["review"]["rows"]}
        self.assertEqual(rows["Java or Python"]["matched"], "Java")
        self.assertEqual(rows["Java or Python"]["priority"], "Required")
        self.assertEqual(rows["AWS"]["priority"], "Preferred")
        self.assertEqual(rows["Git"]["priority"], "Listed")
        self.assertEqual(data["skills_missing"], ["Git"])
        self.assertEqual(data["skills_score"], 75)
        self.assertEqual(data["review"]["evidence"], round((300 + 180 + 100) / 9))
        self.assertEqual(rows["SQL"]["section"], "Skills")
        self.assertEqual(rows["AWS"]["line"], 3)

    def test_repetition_is_not_work_evidence(self):
        baseline = analyze_resume(RESUME, JOB)
        repeated = analyze_resume(RESUME.replace("Python", "Python Python Python"), JOB)
        self.assertEqual(baseline["overall_score"], repeated["overall_score"])
        applied = analyze_resume(RESUME.replace("tool", "Python tool"), JOB)
        self.assertEqual(applied["review"]["evidence"], 40)
        row = next(r for r in applied["review"]["rows"] if r["name"] == "Python")
        self.assertEqual((row["status"], row["line"], row["section"]), ("shown", 5, "Projects"))

    def test_extracted_text_and_custom_terms(self):
        resume = "python@example.org\nEducation\n2024 · 98%\nExperience\nBuilt dashboards with Looker."
        job = "Python required, Looker preferred.\n3+ years of experience\nBachelor's degree\nC#"
        data = analyze_resume(resume, job, "Looker")
        self.assertEqual(data["skills_found"], ["Looker"])
        self.assertEqual(data["skills_missing"], ["C#", "Python"])
        self.assertEqual(data["content_score"], 50)
        self.assertEqual(data["experience_score"], 67)
        self.assertEqual([m["line"] for m in data["review"]["manual"]], [2, 3])
        self.assertNotIn("example.org", json.dumps(data))
        with self.assertRaises(ValueError):
            analyze_resume(resume, job, "unrelated")

    def test_unknown_job_terms_do_not_penalize(self):
        data = analyze_resume(RESUME, "Looking for a violinist")
        self.assertEqual(data["keywords"], [])
        self.assertEqual(data["overall_score"], 89)
        self.assertIn("excluded", data["summary"])

    def test_limited_coverage_and_project_evidence(self):
        for job in ("Agile and problem-solving", "Agile Communication Teamwork", "Python SQL"):
            report = analyze_resume(RESUME + " " + job, job)
            self.assertEqual(report["job_fit_reason"], "Limited coverage")
            self.assertIn("excluded", report["summary"])
        self.assertEqual(skills("HTML5 CSS3 NextJS Responsive Web Design"),
                         {"HTML", "CSS", "Next.js", "Responsive Design"})
        self.assertEqual(analyze_resume(RESUME, JOB)["experience_score"], 67)
        self.assertEqual(analyze_resume(RESUME.replace("tool", "Python tool"), JOB)["experience_score"], 100)

    def test_missing_sections_have_concrete_advice(self):
        data = analyze_resume("I have worked in sales", "Sales and Excel")
        self.assertEqual(data["content_score"], 0)
        self.assertIn("Quantify a result", [fix["title"] for fix in data["improvements"]])


class WebTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.enterContext(patch.object(db, "DATABASE", str(Path(temp.name) / "reports.db")))
        self.enterContext(patch.object(db, "POSTGRES", None))
        self.enterContext(patch.object(gemini, "API_KEY", ""))
        self.browser = self.enterContext(TestClient(web.app))

    def account(self, email="sam@example.org"):
        signup = self.browser.post("/register", data={
            "name": "Sam", "email": email, "password": "fixture-password",
        }, follow_redirects=True)
        self.assertIn(b"Welcome, Sam", signup.content)

    def upload(self, content, filename):
        return self.browser.post("/analyze", data={"job_description": JOB},
                                 files={"resume_file": (filename, content)})

    def test_reopen_limited_report(self):
        self.account()
        job = "Looking for Agile and Problem Solving skills"
        response = self.browser.post("/analyze", data={
            "resume_text": RESUME + "\nAgile and Problem Solving", "job_description": job,
        })
        for page in (response, self.browser.get("/result/1")):
            self.assertIn("2 of 2 skills", page.text)
            self.assertIn("Resume writing score", page.text)
            self.assertIn("Skill coverage <strong>N/A", page.text)
            self.assertNotIn("All recognized skills were found", page.text)
            self.assertIn("Draft a stronger bullet", page.text)
            self.assertNotIn("using Agile", page.text)

    def test_saved_review_and_legacy_report(self):
        self.account()
        form = dict(FORM, extra_keywords="Looker")
        self.assertEqual(self.browser.post("/api/analyze", data=form).status_code, 400)
        form["job_description"] += " and Looker"
        data = self.browser.post("/api/analyze", data=form).json()
        saved = self.browser.get("/api/reports/1").json()
        self.assertEqual(saved["review"], data["review"])
        self.assertIn("Looker", saved["keywords"])
        page = self.browser.get("/result/1").text
        self.assertIn("Job keyword analysis", page)
        self.assertIn("Skills · line 3", page)
        self.assertIn("Looker", page)
        with db.connect() as conn:
            conn.execute("UPDATE analyses SET keywords=? WHERE id=1", (json.dumps(saved["keywords"]),))
        old = self.browser.get("/result/1").text
        self.assertIn("Skill match", old)
        self.assertNotIn("Job keyword analysis", old)

    def test_public_pages(self):
        for path in ["/example", "/pricing", "/contact", "/login", "/register", "/admin/login"]:
            with self.subTest(path=path):
                self.assertEqual(self.browser.get(path).status_code, 200)

    def test_guest_must_sign_in(self):
        for path in ["/", "/analyze", "/dashboard", "/history", "/result/1", "/upgrade"]:
            response = self.browser.get(path, follow_redirects=False)
            self.assertEqual(response.status_code, 303)
            self.assertEqual(response.headers["location"], "/login")
        response = self.browser.post("/analyze", data=FORM, follow_redirects=False)
        self.assertEqual(response.headers["location"], "/login")
        self.assertEqual(self.browser.post("/api/analyze", data=FORM).status_code, 401)
        self.assertEqual(self.browser.post("/create-order").status_code, 401)
        with db.connect() as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM analyses").fetchone()[0], 0)

    def test_bad_upload_and_retry(self):
        self.account()
        for content, name in [(b"oops", "resume.pdf"), (b"x", "resume.docx"),
                              (b"x", "resume.exe"), (b"", "resume.txt"),
                              (bytes(5 * 1024 * 1024 + 1), "large.pdf")]:
            response = self.upload(content, name)
            self.assertEqual(response.status_code, 400)
            self.assertIn(JOB.encode(), response.content)
        self.assertEqual(self.upload(bytes(6 * 1024 * 1024), "huge.txt").status_code, 413)
        self.assertIn(b"2 of 4 skills", self.upload(RESUME.encode(), "resume.TXT").content)

    def test_docx_including_table(self):
        self.account()
        doc = Document()
        doc.add_paragraph("Sam Example built an app")
        doc.add_table(rows=1, cols=1).cell(0, 0).text = "Python and SQL"
        stream = BytesIO()
        doc.save(stream)
        self.assertIn(b"2 of 4 skills", self.upload(stream.getvalue(), "cv.docx").content)

    def test_text_pdf(self):
        self.account()
        # A single page using Helvetica and a short text stream.
        pdf = b"""%PDF-1.4
1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj
2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj
3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 600 800]
/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >> endobj
4 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj
5 0 obj << /Length 78 >> stream
BT /F1 12 Tf 50 700 Td (Built a Python and SQL tool for reporting) Tj ET
endstream
endobj
trailer << /Root 1 0 R /Size 6 >>
%%EOF"""
        self.assertIn(b"2 of 4 skills", self.upload(pdf, "cv.pdf").content)

    def test_history_limit_and_ownership(self):
        self.account()
        for _ in range(3):
            response = self.browser.post("/analyze", data=FORM, follow_redirects=True)
            self.assertIn(b"2 of 4 skills", response.content)
        self.assertIn(b"free reports today", self.browser.post("/analyze", data=FORM).content)
        self.assertEqual(self.browser.get("/history").content.count(b"Pasted resume"), 3)
        self.assertEqual(self.browser.get("/upgrade").status_code, 200)
        self.browser.get("/logout")
        self.account("second@example.org")
        self.assertEqual(self.browser.get("/result/1", follow_redirects=False).headers["location"], "/dashboard")
        self.assertNotIn(b"Pasted resume", self.browser.get("/history").content)

    def test_automatic_coaching_and_ai_failure(self):
        self.account()
        with patch.object(gemini, "API_KEY", "fixture"), patch.object(gemini.httpx, "post") as send:
            page = self.browser.get("/analyze")
            self.assertNotIn('name="coach"', page.text)
            self.assertIn("Google Gemini", page.text)
            self.assertEqual(self.browser.post("/analyze", data={"resume_text": RESUME}).status_code, 400)
            self.browser.get("/example")
            send.assert_not_called()
            send.side_effect = httpx.ReadTimeout("Timeout")
            response = self.browser.post("/analyze", data=FORM)
            send.assert_called_once()
            self.assertIn(b"Gemini coaching was unavailable", response.content)
            self.assertIn(b"2 of 4 skills", response.content)
            send.side_effect = None
            send.return_value.json.return_value = {"candidates": [{
                "finishReason": "STOP",
                "content": {"parts": [{"thought": True, "text": "hidden-part"},
                                      {"text": '{"rewrite":"Try a concrete rewrite.","evidence":"Python","gap":"AWS"}'}]}
            }]}
            response = self.browser.post("/analyze", data=FORM)
            self.assertIn("AI coaching for this job", response.text)
            self.assertIn("Suggested bullet", response.text)
            self.assertIn(b"Try a concrete rewrite.", response.content)
            self.assertNotIn(b"hidden-part", response.content)
            self.assertEqual(send.call_args.kwargs["headers"]["x-goog-api-key"], "fixture")
            self.assertIn("generateContent", send.call_args.args[0])
            self.assertNotIn("sam@example.org", str(send.call_args.kwargs["json"]))
            message = send.call_args.kwargs["json"]["contents"][0]["parts"][0]["text"]
            self.assertEqual(json.loads(message)["job"], JOB)
            self.assertIn("\n[email]\n", json.loads(message)["resume"])
            result = self.browser.post("/api/analyze", data=FORM).json()
            self.assertEqual(result["overall_score"], analyze_resume(RESUME, JOB)["overall_score"])
            self.assertEqual(len(result["quick_wins"]), 3)
            self.assertEqual(self.browser.post("/api/analyze", data=FORM).status_code, 429)
            self.browser.get("/result/2")
            self.assertEqual(send.call_count, 3)
        self.browser.get("/logout")
        self.assertEqual(self.browser.get("/api/reports/3").status_code, 401)
        self.browser.get("/history")
        login = self.browser.post("/login", data={"email": "sam@example.org", "password": "fixture-password"})
        self.assertEqual(login.url.path, "/history")
        self.assertEqual(login.content.count(b"Pasted resume"), 3)
        self.assertIn(b"Try a concrete rewrite.", self.browser.get("/result/3").content)

    def test_missing_gemini_or_blocked_response(self):
        self.account()
        with patch.object(gemini.httpx, "post") as send:
            self.assertNotIn("ai-notice", self.browser.get("/analyze").text)
            response = self.browser.post("/api/analyze", data=FORM)
            self.assertIn("not configured", response.json()["summary"])
            send.assert_not_called()
            with patch.object(gemini, "API_KEY", "fixture"):
                send.return_value.json.return_value = {"candidates": []}
                result = self.browser.post("/api/analyze", data=FORM).json()
                self.assertIn("unavailable", result["summary"])
                self.assertEqual(result["id"], 2)

    def test_gemini_upload_and_contact_masking(self):
        self.account()
        with patch.object(gemini, "API_KEY", "fixture"), patch.object(gemini.httpx, "post") as send:
            send.return_value.json.return_value = {"candidates": [{"finishReason": "STOP",
                "content": {"parts": [{"text": "{}"}]}}]}
            response = self.upload((RESUME + "\n+91 98765 43210").encode(), "test.txt")
            send.assert_called_once()
            payload = json.loads(send.call_args.kwargs["json"]["contents"][0]["parts"][0]["text"])
            self.assertTrue(payload["resume"].endswith("\n[phone]"))
            self.assertNotIn("sam@example.org", payload["resume"])
            self.assertIn("Gemini coaching was unavailable", response.text)
            self.assertIn("2 of 4 skills", response.text)

    def test_legacy_report_and_admin_views(self):
        self.account()
        self.browser.post("/analyze", data=FORM)
        with db.connect() as conn:
            conn.execute("UPDATE analyses SET job_fit_reason='Older AI report'")
            conn.commit()
        self.assertIn(b"Older AI report", self.browser.get("/result/1").content)
        self.browser.get("/logout")
        with patch.object(admin, "ADMIN_PASSWORD", "fixture-admin"):
            credentials = {"email": admin.ADMIN_EMAIL, "password": "fixture-admin"}
            self.browser.post("/admin/login", data=credentials)
            for path in ["/admin", "/admin/users", "/admin/analyses", "/admin/messages", "/admin/payments"]:
                response = self.browser.get(path)
                self.assertEqual(response.url.path, path)
                self.assertEqual(response.status_code, 200)
            self.assertEqual(self.browser.post("/admin/user/1/toggle").status_code, 403)
            token = self.browser.get("/admin/users").text.split('name="csrf" value="')[1].split('"')[0]
            self.browser.post("/admin/user/1/toggle", data={"csrf": token})
            self.assertEqual(db.one("SELECT is_active FROM users")["is_active"], 0)
            self.browser.get("/logout")
            self.assertEqual(self.browser.get("/admin").url.path, "/admin/login")

    def test_regular_user_cannot_manage_accounts(self):
        self.account()
        for path in ["/admin", "/admin/payments", "/admin/users", "/admin/messages"]:
            self.assertEqual(self.browser.get(path).url.path, "/admin/login")
        self.browser.post("/admin/user/1/upgrade")
        self.assertEqual(db.one("SELECT plan FROM users")["plan"], "free")
        self.browser.post("/admin/login", data={"email": "sam@example.org", "password": "fixture-password"})
        self.assertEqual(self.browser.get("/admin").url.path, "/admin/login")

    def test_json_api(self):
        self.assertEqual(self.browser.get("/api/health").json()["status"], "ok")
        self.assertIn("/api/analyze", self.browser.get("/openapi.json").json()["paths"])
        self.assertEqual(self.browser.get("/api/reports").status_code, 401)
        self.account()
        self.assertEqual(self.browser.post("/api/analyze", data=FORM).json()["id"], 1)
        self.assertEqual(len(self.browser.get("/api/reports").json()), 1)
        self.assertEqual(self.browser.get("/api/reports/1").json()["skills_score"], 50)
        self.assertEqual(self.browser.get("/api/reports/2").status_code, 404)

    def test_login_and_contact(self):
        self.account()
        self.browser.get("/logout")
        login = self.browser.post("/login", data={"email": "sam@example.org", "password": "fixture-password"})
        self.assertIn(b"Welcome, Sam", login.content)
        self.browser.post("/contact", data={"email": "sam@example.org", "name": "Sam", "message": "Hello"})
        self.assertEqual(db.one("SELECT message FROM contact_messages")["message"], "Hello")

    def test_disabled_payments(self):
        self.account()
        with patch.object(payments, "SECRET", None):
            self.assertIn(b"payments are unavailable", self.browser.get("/upgrade").content)
            self.assertEqual(self.browser.post("/create-order").status_code, 503)

    def checkout_fixture(self):
        self.account()
        self.enterContext(patch.object(payments, "KEY_ID", "test_key"))
        self.enterContext(patch.object(payments, "SECRET", "test_secret"))
        mock = self.enterContext(patch.object(payments.httpx, "request"))
        mock.return_value.json.return_value = {"id": "order_test", "amount": 9900, "currency": "INR"}
        self.assertIn(b"payment.js", self.browser.get("/upgrade").content)
        order = self.browser.post("/create-order").json()
        self.assertEqual(order["amount"], 9900)
        self.assertNotIn("test_secret", str(order))
        signature = hmac.new(b"test_secret", b"order_test|pay_test", hashlib.sha256).hexdigest()
        details = {"razorpay_order_id": "order_test", "razorpay_payment_id": "pay_test",
                   "razorpay_signature": signature}
        payment = {"id": "pay_test", "order_id": "order_test", "amount": 9900,
                   "currency": "INR", "status": "captured"}
        return mock, details, payment

    def test_payment_verification(self):
        mock, details, payment = self.checkout_fixture()
        bad = dict(details, razorpay_signature="0"*64)
        self.assertEqual(self.browser.post("/verify-payment", json=bad).status_code, 400)
        for change in [dict(amount=1), dict(currency="USD"), dict(order_id="order_other"),
                       dict(status="authorized"), dict(amount_refunded=9900)]:
            mock.return_value.json.return_value = dict(payment, **change)
            self.assertGreaterEqual(self.browser.post("/verify-payment", json=details).status_code, 400)
            self.assertEqual(db.one("SELECT plan FROM users")["plan"], "free")
        mock.return_value.json.return_value = payment
        self.assertTrue(self.browser.post("/verify-payment", json=details).json()["success"])
        self.assertIn(b"Welcome to Pro", self.browser.get("/payment-success").content)
        self.assertEqual(self.browser.post("/create-order").status_code, 409)
        self.assertIn(b"pay_test", self.browser.get("/history").content)
        self.browser.get("/logout")
        self.account("second@example.org")
        self.assertNotIn(b"pay_test", self.browser.get("/history").content)
        self.assertEqual(db.one("SELECT payment_id FROM payment_orders")["payment_id"], "pay_test")

    def test_order_ownership(self):
        mock, details, payment = self.checkout_fixture()
        self.browser.get("/logout")
        self.account("second@example.org")
        mock.return_value.json.return_value = payment
        self.assertEqual(self.browser.post("/verify-payment", json=details).status_code, 404)
        self.assertEqual(db.one("SELECT COUNT(*) AS total FROM users WHERE plan='pro'")["total"], 0)

    def test_signed_webhook_is_idempotent(self):
        _, _, payment = self.checkout_fixture()
        event = {"event": "payment.captured", "payload": {"payment": {"entity": payment}}}
        body = json.dumps(event).encode()
        signature = hmac.new(b"webhook_test", body, hashlib.sha256).hexdigest()
        headers = {"X-Razorpay-Signature": signature, "Content-Type": "application/json"}
        path = "/webhooks/razorpay"
        with patch.object(payments, "WEBHOOK_SECRET", "webhook_test"):
            self.assertEqual(self.browser.post(path, content=body).status_code, 400)
            self.assertEqual(self.browser.post(path, content=body, headers=headers).status_code, 200)
            self.assertEqual(db.one("SELECT plan FROM users")["plan"], "pro")
            with db.connect() as conn:
                conn.execute("UPDATE users SET plan='free'")
            self.browser.post(path, content=body, headers=headers)
            self.assertEqual(db.one("SELECT plan FROM users")["plan"], "free")


if __name__ == "__main__":
    unittest.main()

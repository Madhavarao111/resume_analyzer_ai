"""FastAPI entry point. HTML pages and the JSON API share the same analyzer."""

import logging
import os
import secrets
from contextlib import asynccontextmanager

import httpx
import uvicorn
from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

import database as db
import gemini
import admin
from analyzer import analyze_resume
import payments
from uploads import read_resume
from views import remember_page, redirect, render, require_user

@asynccontextmanager
async def lifespan(app):
    if os.getenv("VERCEL") and not os.getenv("SECRET_KEY"):
        raise RuntimeError("Configure SECRET_KEY in Vercel.")
    db.initialize()
    yield


app = FastAPI(title="ResumeAI", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=db.ROOT / "static"), name="static")
app.include_router(admin.router)
app.include_router(payments.router)


@app.middleware("http")
async def check_request(request: Request, call_next):
    if request.method == "POST":
        if request.headers.get("sec-fetch-site") == "cross-site":
            return JSONResponse({"detail": "Cross-site submission blocked."}, 403)
        # Reject anonymous uploads before FastAPI parses the multipart body.
        if request.url.path in {"/analyze", "/api/analyze"} and not request.session.get("user_id"):
            if request.url.path == "/api/analyze":
                return JSONResponse({"detail": "Please log in."}, 401)
            remember_page(request)
            return redirect("/login")
        length = request.headers.get("content-length", "")
        if not length.isdigit() or len(length) > 9 or int(length) > 6 * 1024 * 1024:
            message = "Request too large. Choose one file up to 5 MB."
            if request.url.path == "/analyze":
                return render(request, "analyze.html", 413, error=message, ai=bool(gemini.API_KEY))
            return JSONResponse({"detail": message}, 413)
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


app.add_middleware(
    SessionMiddleware, secret_key=os.getenv("SECRET_KEY") or secrets.token_hex(32),
    session_cookie="resume_session", max_age=None,
    https_only=bool(os.getenv("VERCEL")) or os.getenv("COOKIE_SECURE", "").lower() == "true",
)


@app.get("/api/health")
def health():
    db.one("SELECT 1 FROM users LIMIT 1")
    return {
        "status": "ok",
        "ai_configured": bool(gemini.API_KEY),
        "payment_configured": bool(payments.KEY_ID and payments.SECRET),
        "webhook_configured": bool(payments.WEBHOOK_SECRET),
    }


@app.get("/example", include_in_schema=False)
def example(request: Request):
    resume = ("Sam Example\nsam@example.org\nSkills: Python, SQL, Flask, Git\nProjects 2025\n"
              "Built a reporting service in Python and Flask for 300 users.\nAutomated weekly exports.")
    job = ("Backend developer\nRequired: Python, SQL, Flask and Docker.\n"
           "Responsibilities: Build REST APIs and use Git.\nPreferred: AWS or Azure.\n"
           "A bachelor's degree or equivalent experience is welcome.")
    data = analyze_resume(resume, job)
    data["filename"] = "Backend developer"
    return render(request, "result.html", data=data, example=True, resume=resume, job=job)


def at_limit(user):
    with db.connect() as conn:
        return user["plan"] != "pro" and db.today_count(conn, user["id"]) >= db.FREE_DAILY_LIMIT


@app.get("/", include_in_schema=False)
@app.get("/analyze", include_in_schema=False)
def analyzer_page(request: Request, user=Depends(require_user)):
    return render(request, "analyze.html", ai=bool(gemini.API_KEY), free_limit=db.FREE_DAILY_LIMIT,
                  limit_reached=at_limit(user))


@app.post("/api/analyze")
@app.post("/analyze", include_in_schema=False)
def analyze(request: Request, job_description: str = Form(""), resume_text: str = Form(""),
            extra_keywords: str = Form(""),
            resume_file: UploadFile | None = File(None), coach: bool = Form(False),
            user=Depends(require_user)):
    """Sign in first. Each successful analysis saves a report to your account."""
    api = request.url.path.startswith("/api/")
    if at_limit(user):
        if api:
            raise HTTPException(429, "Report limit reached.")
        return analyzer_page(request, user)

    job = job_description.strip()
    pasted = resume_text.strip()
    try:
        if resume_file and pasted:
            raise ValueError("Choose one resume source. Clear the pasted text or the file.")
        if not job or len(job) > 15000:
            raise ValueError("Enter a job description up to 15,000 characters.")
        resume = read_resume(resume_file) if resume_file else pasted
        if len(resume) > 60000 or len(resume.split()) < 5:
            raise ValueError("Enter at least five words and at most 60,000 characters of resume text.")
        if len(extra_keywords) > 500:
            raise ValueError("Keep extra keywords under 500 characters.")
        data = analyze_resume(resume, job, extra_keywords)
    except ValueError as exc:
        if api:
            raise HTTPException(400, str(exc)) from exc
        return render(request, "analyze.html", 400, error=str(exc), ai=bool(gemini.API_KEY),
                      resume_text=pasted[:60000], job_description=job[:15000], extra_keywords=extra_keywords[:500])

    data["filename"] = secure_filename(resume_file.filename) if resume_file else "Pasted resume"
    if coach and not gemini.API_KEY:
        data["summary"] += " Gemini is not configured. Your local checks are complete."
    elif coach:
        try:
            data["quick_wins"] = gemini.coaching(resume, job)
        except (httpx.HTTPError, ValueError, TypeError, AttributeError):
            data["summary"] += " Gemini coaching was unavailable. Your local checks are complete."

    try:
        report_id = db.save_report(user, data)
    except db.DatabaseError:
        logging.exception("Could not save report")
        data["summary"] += " The report could not be saved. Print it to keep a copy."
        if api:
            return JSONResponse({"detail": "Report was not saved.", "report": data}, 503)
        return render(request, "result.html", 503, data=data)
    if report_id is None:
        if api:
            raise HTTPException(429, "Report limit reached.")
        return redirect("/analyze")
    return dict(data, id=report_id) if api else redirect(f"/result/{report_id}")


@app.get("/api/reports/{report_id}")
@app.get("/result/{report_id}", include_in_schema=False)
def report(request: Request, report_id: int, user=Depends(require_user)):
    data = db.report(user["id"], report_id)
    if request.url.path.startswith("/api/"):
        if not data:
            raise HTTPException(404, "Report not found.")
        return data
    return render(request, "result.html", data=data) if data else redirect("/dashboard")


@app.get("/api/reports")
@app.get("/history", include_in_schema=False)
def history(request: Request, user=Depends(require_user)):
    reports = db.reports(user["id"])
    if request.url.path == "/api/reports":
        return reports
    return render(request, "history.html", analyses=reports, purchases=db.purchases(user["id"]))


@app.get("/dashboard", include_in_schema=False)
def dashboard(request: Request, user=Depends(require_user)):
    stats = db.one("""
        SELECT COUNT(*) AS total, AVG(overall_score) AS avg, MAX(overall_score) AS best
        FROM analyses WHERE user_id=?
    """, (user["id"],))
    with db.connect() as conn:
        count = db.today_count(conn, user["id"])
    return render(
        request, "dashboard.html", user_name=user["name"], user_plan=user["plan"],
        recent=db.reports(user["id"], 5), total=stats["total"], avg=round(stats["avg"] or 0),
        best=stats["best"], today_count=count, free_limit=db.FREE_DAILY_LIMIT,
    )


@app.get("/register", include_in_schema=False)
@app.get("/login", include_in_schema=False)
@app.get("/pricing", include_in_schema=False)
@app.get("/contact", include_in_schema=False)
def page(request: Request):
    return render(request, request.url.path[1:] + ".html")


@app.post("/contact", include_in_schema=False)
def contact(request: Request, name: str = Form(), email: str = Form(), message: str = Form()):
    with db.connect() as conn:
        conn.execute("INSERT INTO contact_messages (name,email,message) VALUES (?,?,?)",
                     (name.strip(), email.strip(), message.strip()))
    return render(request, "contact.html", success=True)


def sign_in(request, user_id, plan):
    destination = request.session.get("after_login", "/dashboard")
    request.session.clear()
    request.session.update(user_id=user_id, user_plan=plan)
    return redirect(destination)


@app.post("/register", include_in_schema=False)
def register(request: Request, name: str = Form(""), email: str = Form(""), password: str = Form("")):
    name, email = name.strip(), email.strip()
    if not name or "@" not in email or len(password.strip()) < 6:
        return render(request, "register.html", error="Enter your name, email and a password of at least six characters.")
    try:
        with db.connect() as conn:
            cursor = conn.execute("INSERT INTO users (name,email,password) VALUES (?,?,?) RETURNING id",
                                  (name, email, generate_password_hash(password)))
            return sign_in(request, cursor.fetchone()["id"], "free")
    except db.IntegrityError:
        return render(request, "register.html", error="Email already registered.")


@app.post("/login")
def login(request: Request, email: str = Form(""), password: str = Form("")):
    """Start a signed browser session and return to the requested page."""
    email = email.strip()
    user = db.one("SELECT * FROM users WHERE email=?", (email,))
    if user and user["is_active"] and check_password_hash(user["password"], password):
        return sign_in(request, user["id"], user["plan"])
    return render(request, "login.html", error="Invalid credentials or inactive account.")


@app.get("/logout", include_in_schema=False)
def logout(request: Request):
    request.session.clear()
    return redirect("/login")


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=5000)

# ResumeAI

Compare a resume with one job posting. The FastAPI app runs locally without an API key.

## Deploy on Vercel

1. Import this GitHub repository as a [FastAPI project](https://vercel.com/docs/frameworks/backend/fastapi). Keep the repository root and default build settings.
2. Connect a PostgreSQL database through Vercel Storage, for example Neon. Set `DATABASE_URL` to its pooled connection string. Use a separate database for previews. Tables are created at startup. Your local accounts and reports stay on your PC.
3. Set `SECRET_KEY` to a new random secret in the Vercel project settings. Set `ADMIN_EMAIL` and `ADMIN_PASSWORD` for administrator access. Add Gemini and Razorpay credentials separately as needed. Keep these values outside Git.
4. Deploy and check `/api/health`, then sign up and verify that a saved report appears in History after signing back in. Use small files on Vercel because [function payload limits](https://vercel.com/docs/functions/limitations) apply before the app receives an upload.

## Run on Windows

From PowerShell in the project folder, create an environment once if needed. Python 3.12 was used for testing.

```powershell
py -3.12 -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
```

Start the app using the existing environment.

```powershell
.\venv\Scripts\python.exe app.py
```

Open [the analyzer](http://127.0.0.1:5000) or [the sample report](http://127.0.0.1:5000/example). Stop the server with Ctrl+C.

Run the tests with `.\venv\Scripts\python.exe -m unittest -v`. They use a temporary database and mock both Gemini and Razorpay.

## How the app works

- [app.py](app.py) handles HTML forms, signed sessions, authentication and JSON APIs. [views.py](views.py) shares login checks and page rendering.
- [database.py](database.py) opens short-lived SQLite connections. Startup applies [schema.sql](schema.sql) to create missing tables for users, analyses, messages and payment orders. It keeps existing accounts and report IDs.
- [admin.py](admin.py) manages users and displays saved reports and messages.
- [payments.py](payments.py) creates orders, verifies captured payments and processes signed notifications. [payment.js](static/payment.js) opens Razorpay Checkout and lets a customer retry verification.
- [uploads.py](uploads.py) reads PDF, DOCX and UTF-8 TXT files up to 5 MB. PDFs must have selectable text and no more than 20 pages. The app keeps no permanent copy of the upload. The web server can use temporary files during processing.
- [matching.py](matching.py) identifies keywords, priorities and evidence locations. [analyzer.py](analyzer.py) scores the checks and suggests edits. [gemini.py](gemini.py) requests job-specific coaching when configured. Update [test_app.py](test_app.py) when adding roles.
- [templates](templates) contains the Jinja pages. [style.css](static/css/style.css) handles responsive layouts. [analyze.js](static/analyze.js) controls file drops, paste mode, the sample job and counters.

Sign in to analyze a resume. The sample report is public. The History page lists your saved reports and confirmed payments. Free accounts can save three reports per UTC day. Pro accounts have no daily limit. Saved reports include the filename, scores, matched and missing skills, feedback and any Gemini suggestions. Coaching may contain resume excerpts. Resume and job text are not stored as separate fields.

### Admin access

Open [admin login](http://127.0.0.1:5000/admin/login) and use the local ADMIN_EMAIL and ADMIN_PASSWORD from `.env`. This is separate from user registration. Set a unique password and restart the server after changes. Leave ADMIN_PASSWORD empty to disable access. Users cannot reach the admin pages through a regular session.

The [dashboard](http://127.0.0.1:5000/admin) displays account and report counts, score averages, captured payments and whether Gemini and Razorpay are configured. Admins can review messages, report metadata and orders, deactivate or upgrade accounts, and delete accounts. Deleting a user removes their reports and local order records. It does not refund payments.

### Reading the score

New reports show raw keyword coverage separately from the weighted score. Recognized required, listed and preferred terms have weights of 3, 2 and 1. A term paired with an action verb in an Experience or Projects statement earns full credit, another mention earns 60% and a missing term earns zero. Repetition earns no bonus. An explicit choice like Python or Java counts once. Add up to ten comma-separated phrases from the posting with the optional extra keywords field (API form field `extra_keywords`). Reports save these terms and section and line references.

The overall score combines job evidence (50%), experience (20%), structure (15%) and impact (15%). When fewer than three requirements are recognized or all are general skills, only the average of the three writing categories is shown. These English text checks cannot verify proficiency, inspect visual layout or predict a hiring decision. Line references use extracted text, so wrapping and tables can affect the numbering. Older reports retain their original scores and format.

## Try the API

Open [interactive FastAPI docs](http://127.0.0.1:5000/docs). The browser UI and API use the same session and limits. Sign in through the web page before testing saved reports.

| Method and path | Purpose |
| --- | --- |
| `GET /api/health` | Check SQL connectivity and whether provider credentials are present |
| `POST /api/analyze` | Submit `job_description` and either `resume_text` or `resume_file`. When configured, Gemini receives text automatically. The response includes suggestions in `quick_wins`. |
| `GET /api/reports` | List your saved reports |
| `GET /api/reports/{report_id}` | Open one of your reports |
| `POST /create-order` | Create a Razorpay order for the signed-in account |
| `POST /verify-payment` | Verify the checkout signature, order owner and payment details |
| `POST /webhooks/razorpay` | Receive signed payment capture notifications |

## Optional configuration

Edit the existing local `.env` file. For a new installation, copy [.env.example](.env.example) to `.env` first or set environment variables. Restart the app after edits. Keep credentials outside source control.

| Variable | Purpose |
| --- | --- |
| `SECRET_KEY` | Use one stable, random value across restarts and workers in deployment. Without it, each process starts with a new session key. |
| `RESUME_DATABASE` | SQLite file path. Defaults to `resumeai_pro.db` in the working directory. Use persistent storage in deployment. |
| `GEMINI_API_KEY` | Enables automatic coaching for every valid signed-in analysis. Up to 10,000 resume characters and 5,000 job characters go to Google Gemini. The app tries to mask emails and phone numbers. Names and other sensitive details may remain. Leave unset for local scoring only. |
| `GEMINI_MODEL` | Optional model override. Defaults to `gemini-3.1-flash-lite`. |
| `ADMIN_EMAIL`, `ADMIN_PASSWORD` | Configure administrator access. Admin login stays disabled without a password. |
| `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET` | Enable the existing ₹99 order flow. The code sets the account to Pro after verification. There is no recurring billing scheduler. |
| `RAZORPAY_WEBHOOK_SECRET` | Separate signing secret for payment capture notifications |
| `COOKIE_SECURE` | Set to `true` for HTTPS deployments. Leave false on local HTTP. |

### External services

1. Configure a [Gemini API key](https://aistudio.google.com/api-keys) and restart the server. The server calls [generateContent](https://ai.google.dev/api/generate-content) automatically and keeps the key out of the browser. The form explains the transfer before submission. If the call fails, the report still shows local checks. Opening a saved or sample report never calls Gemini.
2. For checkout, use Razorpay **test** keys first. Configure automatic capture and open Upgrade from a free account. The server verifies the [Checkout signature](https://razorpay.com/docs/payments/payment-gateway/web-integration/standard/integration-steps/) and checks the [payment record](https://razorpay.com/docs/api/payments/fetch-with-id/) before granting access.
3. For delayed payments, configure the `payment.captured` event at your public HTTPS URL ending in `/webhooks/razorpay` and set the matching [webhook secret](https://razorpay.com/docs/webhooks/validate-test/). Localhost is reachable only on your computer. Repeat deliveries for a paid order do not upgrade the account again.
4. Use the Uvicorn [Procfile](Procfile) on a host with a persistent, writable SQLite volume. Use a stable session key, HTTPS, and test the full payment flow before accepting live payments.

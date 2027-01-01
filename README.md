# Agent Productivity Tracker

A Flask-based web application built for the Busibud Full Stack Developer assignment to track customer support agent productivity, calculate waste and extra hours, manage admin approvals, and compute payroll strictly based on **approved productive hours**.

## Business Rules Implemented
- **Hourly Target:** 13 emails sent/hour
- **Daily Shift:** 4 hours/day (52 emails/day target)
- **Base Monthly Pay:** $150/month for scheduled hours (~104 hrs/month, `$1.4423/hr`)
- **Only `Sent` emails** count toward productivity calculations
- Shortfall is recorded as **Waste Hours** (can be completed later and submitted for Admin approval)
- Extra emails above target are recorded as **Extra Hours** (requires Admin approval before pay calculation)

## Demo Login Credentials
- **Admin:** `admin@busibud.com` / `admin123`
- **Agent (Jennifer):** `jennifer@busibud.com` / `agent123`
- **Agent (Rahul):** `rahul@busibud.com` / `agent123`

## Setup & Run Locally
```bash
python -m venv venv
venv\Scripts\activate      # On macOS/Linux: source venv/bin/activate
pip install -r requirements.txt
python app.py
```
Open `http://127.0.0.1:5000` in your browser.

## Deployment (Render / Railway)
- **Start Command:** `gunicorn app:app`

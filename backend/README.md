# AccessAble AI API

FastAPI backend for Google-authenticated profiles and community reports.

## Local setup
1. Create and activate a Python virtual environment.
2. Install dependencies: `pip install -r requirements.txt`.
3. Copy `.env.example` to `.env` and set `GOOGLE_CLIENT_ID`.
4. Run from this directory: `uvicorn app.main:app --reload --host 0.0.0.0 --port 8000`.

SQLite is used by default for local development. Set `DATABASE_URL` to PostgreSQL for hosted use.

## Google sign-in
The API verifies Google Identity Services ID tokens server-side. Configure the same OAuth Web Client ID in the frontend and backend, and add frontend origins in Google Cloud Console. Protected profile/report endpoints require `Authorization: Bearer <Google ID token>`.

Never commit `.env`, OAuth secrets, database passwords, or service-account files.

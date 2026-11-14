# HealthScope Frontend (React + Vite)

Built and tested against the real HealthScope backend responses.

## Run it (two black windows)
1. Backend window (folder healthscope_backend, with (venv) active):
       uvicorn app.main:app --reload
2. Frontend window (THIS folder):
       npm install      (first time only)
       npm run dev
3. Open http://localhost:5173

## Pages
Home · Medicines · Companies · Lab Prices · Facilities (map) · Services · Price Changes · Data & Sources · CRUD Lab

## CRUD Lab
Writes need an API key. Put API_KEY=anything-secret in the backend .env, restart the backend,
then paste the same value into the "API key" box on the CRUD Lab page.

## Backend address
Copy .env.example to .env and edit:  VITE_API_URL=http://localhost:8000

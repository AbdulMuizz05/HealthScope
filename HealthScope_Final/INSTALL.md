# HealthScope complete frontend

This is a standalone project reconstructed from the original uploaded frontend and the extension update. Do not merge it with the different D: drive frontend. Extract to an empty folder, open the folder containing package.json, then run:

```powershell
Copy-Item .env.example .env
npm install
npm run build
npm run dev
```

Keep the existing FastAPI backend running on port 8000. Stop other frontend servers using port 5173. No backend files or database changes are included.

All source files passed static JSX/JS transpilation and relative import/export checks. The full Vite build could not be run here because npm registry DNS access was unavailable; live API compatibility is not verified. Review npm audit before public deployment. The new APIs are based on the supplied report, not a verified live OpenAPI schema.

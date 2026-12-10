# StatementIQ frontend

Static HTML/CSS/JS — no build step.

1. Start the API: `uvicorn main:app --port 9001` (from the project root)
2. Serve this folder: `python3 -m http.server 5173` (from `frontend/`)
3. Open http://localhost:5173 — the API URL (top right) defaults to http://127.0.0.1:9001.

"Preview with sample data" renders the UI without calling the API.
Allowed CORS origins can be changed with the `CORS_ORIGINS` env var (comma-separated).

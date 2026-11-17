# StudentCode AI Frontend

React + Vite frontend for the existing Django backend.

## Requirements
- Node.js LTS (npm is included)
- Django backend running at `http://127.0.0.1:8000`
- `GET /api/health/`
- `POST /api/chat/` accepts `{ "message": "...", "code": "..." }` and returns `{ "answer": "..." }`

## Install and run (PowerShell)
1. Install Node.js LTS from https://nodejs.org/
2. Close and reopen VS Code.
3. Open a terminal in this `frontend` folder and run:

```powershell
npm install
npm run dev
```

4. Visit http://127.0.0.1:5173/

## Run both servers
Terminal 1 — existing Django backend:
```powershell
cd C:\Users\User\performance-platform\backend
# Activate your existing virtual environment if needed:
.\venv\Scripts\Activate.ps1
python manage.py runserver 127.0.0.1:8000
```
Terminal 2 — frontend:
```powershell
cd C:\Users\User\performance-platform\frontend
npm install
npm run dev
```

Vite proxies `/api/*` to Django. Chat history is saved only in this browser's local storage. This frontend does not alter or retrain the model. It does not execute submitted code.

# Omni360 AI Health Route Fix

Use this hotfix if `GET /ai/health` returns `404 Not Found` after installing the AI Reliability patch.

From the Omni360_2 project root:

```powershell
Expand-Archive -Path .\Omni360_AI_Health_Route_Fix.zip -DestinationPath .\ai_health_route_hotfix -Force
python .\ai_health_route_hotfix\Omni360_AI_Health_Route_Fix\apply_ai_health_route_fix.py --project-root .
```

Then stop Uvicorn with Ctrl+C and restart:

```powershell
venv\Scripts\activate
python -m uvicorn backend.main:app --reload
```

Open `http://127.0.0.1:8000/ai/health`. This only edits backend/main.py, creates a backup, and does not touch the database. If the route is already present but still 404, use the path diagnostic printed by the installer to ensure Uvicorn loads the expected backend/main.py.

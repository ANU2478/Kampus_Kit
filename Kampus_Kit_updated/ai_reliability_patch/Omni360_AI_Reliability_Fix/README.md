# Omni360 AI Reliability Fix

This patch addresses the AI errors and assignment-routing issues in the supplied Omni360 project.

## What it changes

- Adds `GET /ai/health` so you can see whether Ollama is reachable and whether `qwen3:4b` is installed.
- Gives Ollama connectivity, missing-model, timeout, and HTTP errors clearer messages.
- Creates a professional, deduplicated resume from saved profile information when Ollama is unavailable, instead of returning HTTP 503 for the resume builder.
- Removes repeated resume input fields from the frontend request and filters repeated lines from generated Markdown.
- Normalizes common typos such as `assingement` and `attendence` before student assignment/attendance routing.
- Makes assignment questions use deterministic answers from the logged-in student's assignment records; it will not invent assignments.
- Fixes assignment insert constructors to save required `course` and `semester` values.
- Matches course/semester when faculty creates assignments with tolerant semester-number matching, including legacy `1rd Semester` vs `1st Semester` values.
- Creates timestamped backups before changing project files. It does not reset the SQLite database.

## Install (Windows PowerShell)

Save this ZIP in `C:\Users\LENOVO\OneDrive\Desktop\Omni360_2`, open PowerShell in that folder, then run:

```powershell
Expand-Archive -Path .\Omni360_AI_Reliability_Fix.zip -DestinationPath .\ai_reliability_patch -Force
python .\ai_reliability_patch\Omni360_AI_Reliability_Fix\apply_ai_reliability_fix.py --project-root .
```

Restart the backend:

```powershell
venv\Scripts\activate
python -m uvicorn backend.main:app --reload
```

Keep the Vite frontend running. Refresh the site with Ctrl+F5.

## Verify Ollama

Open `http://127.0.0.1:8000/ai/health`.

- If it says Ollama cannot connect, launch the Ollama app.
- If it says `qwen3:4b` is not installed, run `ollama pull qwen3:4b` in PowerShell.
- `ollama list` shows installed models.

## Test

1. Student chatbot: `do i have any assingement?`
   - If no assignments are saved for that student, it should say no assignments are recorded.
   - After Faculty creates an assignment for the student's course and semester, it should list the record and status.
2. Student chatbot: `what is my attendence percentage?`
   - If no attendance rows exist, it should say no attendance records are currently recorded.
3. Resume Builder: generate with Ollama running and with Ollama stopped. With Ollama stopped, the structured local template should still be returned, and the UI should display a notice.

This patch does not fabricate missing student information or automatically create assignment data. Assignments must still be created by Faculty or added through an appropriate Admin workflow.

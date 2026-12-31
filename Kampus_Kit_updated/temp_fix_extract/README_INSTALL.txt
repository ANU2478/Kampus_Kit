OMNI360 READY UPDATE — PLACEMENT PROFILE + TIMETABLE IMPROVEMENTS

WHY THIS PACKAGE IS DIFFERENT
This ZIP uses the correct project-relative paths at its root: backend\... and frontend\src\... . The earlier ZIP had an extra top-level folder which made it easier to copy to the wrong location. This package includes an installer that checks all paths, creates backups, then copies the files.

INSTALL (WINDOWS)
1. Stop FastAPI and Vite using Ctrl+C.
2. Download this ZIP and choose Extract All.
3. Open the extracted folder.
4. Right-click Apply-Omni360-Update.ps1 and choose Run with PowerShell, OR open PowerShell in the extracted folder and run:
   Set-ExecutionPolicy -Scope Process Bypass
   .\Apply-Omni360-Update.ps1
5. If it says project folder not found, confirm the folder is at:
   C:\Users\LENOVO\OneDrive\Desktop\Omni360_2
   Do not copy files elsewhere. Tell me if your actual project is in a different path.
6. Start backend from the project root:
   .\venv\Scripts\Activate.ps1
   python -m uvicorn backend.main:app --reload
7. In another terminal:
   cd frontend
   npm run dev
8. Open http://localhost:5173 and press Ctrl+F5.

WHAT CHANGED
- Removed duplicate AI Resume Builder banner. Keep one Resume Builder card and a separate Placement Profile card.
- Timetable day grouping now includes Sunday and common abbreviations (Mon/Tue etc.).
- Times sort chronologically for HH:MM, 9 AM, 1:30 PM formats rather than plain text ordering.
- Timetable request shows a useful loading state, aborts after 15 seconds, resets state reliably, and includes Refresh.
- Student timetable API sorts classes, returns course/semester, normalizes weekdays and filters duplicate schedule rows.
- Faculty timetable API avoids repeated department database lookups per student and removes per-student debug printing.
- Existing placement profile and AI resume features remain in place.

TEST
Run `npm run build` from the frontend folder and restart backend. Check Placement Profile, save details, generate resume, and test Student/Faculty timetable screens. Academic performance entered by a student remains unverified unless recorded through an official results workflow.

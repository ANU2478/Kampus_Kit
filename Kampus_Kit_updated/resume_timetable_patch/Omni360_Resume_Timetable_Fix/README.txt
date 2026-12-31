OMNI360 RESUME + FACULTY DEPARTMENT FIX

WHAT THIS PATCH DOES
- Improves the timetable department-mismatch explanation and lists configured departments.
- Adds Admin -> User Management -> Faculty controls to correct an existing Faculty department.
- Uses a dedicated resume prompt instead of wrapping the resume instructions inside the normal campus chatbot prompt.
- Removes duplicate resume lines and avoids adding the same placement profile details to the prompt twice.
- Shows the resume as a formatted preview rather than raw Markdown.
- Adds actual Word (.docx) and PDF downloads.
- Preserves the existing SQLite database and makes backups of patched files.

INSTALLATION (Windows / PowerShell)
1. Copy Omni360_Resume_Timetable_Fix.zip into:
   C:\Users\LENOVO\OneDrive\Desktop\Omni360_2

2. Open PowerShell in that folder and run:
   Expand-Archive -Path .\Omni360_Resume_Timetable_Fix.zip -DestinationPath .\resume_timetable_patch -Force
   python .\resume_timetable_patch\Omni360_Resume_Timetable_Fix\apply_omni360_resume_timetable_fix.py --project-root .

3. Install the two document-export libraries inside your existing virtual environment:
   venv\Scripts\activate
   pip install -r requirements.txt

4. Restart FastAPI:
   Stop the current backend with Ctrl+C, then run:
   python -m uvicorn backend.main:app --reload

5. Keep the frontend running and press Ctrl+F5 in the browser.

FIX THE SPECIFIC FACULTY MESSAGE
The supplied project has Academic Structure Department = "Computer Applications" and Course = "MCA", while the sample Faculty account Bibhu has Department = "MCA". These values do not match because course and department are different fields.
- Sign in as Admin.
- Open User Management -> Faculty.
- Find Bibhu and set Faculty Department to the exact configured department name, for example "Computer Applications".
- Click Save Department.
- Open Academic Structure and confirm which Faculty is appointed as Timetable Coordinator.
Changing a Faculty department does not itself grant timetable editing rights. Only the appointed coordinator can create timetable entries; other faculty remain read-only.

NOTES
- Backups are created as backup_before_resume_timetable_fix_YYYYMMDD_HHMMSS inside the project folder.
- The export buttons download .docx and .pdf from the backend. The database is not reset.
- If your local files have diverged from the supplied ZIP and the installer reports a missing matching block, it stops before writing the patched source files. Share the current file versions rather than forcing the patch.

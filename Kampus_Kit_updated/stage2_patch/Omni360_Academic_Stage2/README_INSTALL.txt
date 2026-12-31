OMNI360 ACADEMIC STAGE 2 - INSTALLATION

WHAT THIS PATCH DOES
- Adds an Academic Structure section to the Admin dashboard.
- Allows Admin to configure departments, courses, semester subjects, teaching faculty, rooms, and one timetable coordinator per department.
- Replaces the Faculty free-text timetable fields with dropdowns from the academic catalog.
- Shows normal Faculty a read-only department timetable.
- Keeps coordinator-only timetable creation enforced in the backend.
- Matches course/department names without case differences and corrects semester label typos such as "1rd Semester" for matching existing students.
- Creates automatic backups of App.jsx, main.py and academic_routes.py before applying the patch.

BEFORE YOU START
1. Keep a backup of the project folder if possible.
2. Make sure Stage 1 is already installed and working: backend/academic_routes.py exists and the Academic Structure endpoints appear at http://127.0.0.1:8000/docs.
3. Keep your existing SQLite database. Do not delete omni360.db.

INSTALL
1. Put Omni360_Academic_Stage2.zip in:
   C:\Users\LENOVO\OneDrive\Desktop\Omni360_2
2. Open PowerShell in that project root:
   cd C:\Users\LENOVO\OneDrive\Desktop\Omni360_2
3. Extract it:
   Expand-Archive -Path .\Omni360_Academic_Stage2.zip -DestinationPath .\stage2_patch -Force
4. Run the installer FROM THE PROJECT ROOT:
   python .\stage2_patch\Omni360_Academic_Stage2\apply_stage2.py

The script stops without editing source files if expected files or anchor sections are missing.
Backups are named:
- frontend\src\App.jsx.before_stage2
- backend\main.py.before_stage2
- backend\academic_routes.py.before_stage2

AFTER INSTALL
1. The frontend dev server should hot-reload. If it does not, restart it in a second terminal:
   cd C:\Users\LENOVO\OneDrive\Desktop\Omni360_2\frontend
   npm run dev
2. Restart backend if needed:
   cd C:\Users\LENOVO\OneDrive\Desktop\Omni360_2
   venv\Scripts\activate
   python -m uvicorn backend.main:app --reload
3. Optionally validate the frontend build:
   cd C:\Users\LENOVO\OneDrive\Desktop\Omni360_2\frontend
   npm run build

FIRST TEST
1. Login as Admin.
2. Open Academic Structure.
3. Add at least one real classroom/room (e.g. room code 201, if that room exists in your college). Do not add a duplicate department/course/subject already in the catalog.
4. Ensure the Computer Applications coordinator is Priya Mehra (Faculty ID 2). This assignment was previously verified by the user.
5. Logout and login as Priya Mehra; open Faculty > Timetable. The form should have dropdowns for Course, Semester, Subject and Room.
6. Try a timetable entry using an actual student cohort, a registered subject and room.
7. Create or activate another Faculty user in that department. Their Timetable page should be read-only and the POST API should reject creation for a non-coordinator.

SCOPE NOTE
The current legacy Student and Timetable tables do not have a section field. This patch therefore uses Department > Course > Semester > Subject > Room; section support should be added together with a Section field on the Student and timetable data model rather than as a disconnected dropdown.

ROLLBACK
Stop the backend/frontend, then restore the three backup files over their originals. Remove the two new JSX component files if you want a full rollback. Do not delete the database.

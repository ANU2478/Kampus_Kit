Omni360 - Timetable Coordinator, Faculty Directory and Account Lifecycle patch (compatibility fix)

THIS VERSION FIXES THE INSTALLER ERROR
The previous installer expected a Faculty card layout without the Faculty Department editor. If the Resume/Timetable patch was already applied, that editor already exists, so the old installer stopped at "Could not safely patch Faculty department alignment control". This updated installer recognizes that existing editor and avoids inserting a duplicate handler. The original failed run stopped before writing project files, so no rollback is needed for that failed attempt.

WHAT THIS PATCH ADDS
1. Coordinator reassignment in Admin > Academic Structure. Choose an active Faculty member who belongs to the selected Academic Structure department, then choose Assign/Reassign Coordinator. The Admin must confirm their current password. The previous coordinator is replaced automatically and loses timetable edit permission.
2. Faculty Directory accessible from the public navigation by all visitors/roles. Profiles show only values actually present in the faculty record or supplied by Admin; no contact details, qualifications, publications or research credentials are fabricated.
3. Admin Faculty Directory editor for official phone, office location/hours, qualifications, specialization, research interests, biography, courses taught, publications and optional website/Google Scholar/ORCID links. Admin must confirm the current password to save a profile.
4. Admin User Management actions to deactivate former students/faculty and restore an account if needed. Deactivation requires confirmation, the current Admin password and a reason. The account no longer appears in the active directory/list and its login is blocked. Historical academic/finance/attendance/gate-pass records are retained rather than being physically deleted.
5. If a Faculty member is deactivated, their Timetable Coordinator assignment is removed and assigned-subject links are cleared so Admin can assign a replacement.
6. Faculty department editor for Admin User Management. For timetable eligibility the Faculty department must match the Academic Structure department name (for example, department "Computer Applications" is different from course "MCA"). Changing department releases old coordinator responsibilities and clears assigned-subject links.

INSTALLATION (Windows PowerShell)
1. Copy Omni360_Coordinator_Directory_Admin_Fix_v2.zip to:
   C:\Users\LENOVO\OneDrive\Desktop\Omni360_2
2. Open PowerShell in that project folder and run:
   Expand-Archive -Path .\Omni360_Coordinator_Directory_Admin_Fix_v2.zip -DestinationPath .\Omni360_Coordinator_Directory_Admin_Fix -Force
   python .\Omni360_Coordinator_Directory_Admin_Fix\apply_coordinator_directory_fix.py --project-root .
3. The installer validates all source changes before writing, then creates a backup_before_directory_admin_<timestamp> folder before making edits. It does not drop or reset the SQLite database.
4. Restart FastAPI from the project root:
   venv\Scripts\activate
   python -m uvicorn backend.main:app --reload
5. Make sure the frontend dev server is running in a second terminal:
   cd frontend
   npm run dev
   Then refresh the website with Ctrl+F5.

HOW TO USE
- Reassign Coordinator: Admin > Academic Structure > select the replacement Faculty member in the department's coordinator dropdown > Reassign Coordinator > enter Admin password.
- Correct Faculty department: Admin > User Management > Faculty card > Faculty Department (must match Academic Structure) > Save Department.
- Edit a Faculty directory profile: Admin > Faculty Directory > edit profile > fill in verified details > Save (password confirmation required).
- Deactivate an account: Admin > User Management > Deactivate / Remove > confirm > enter Admin password > enter reason.
- View former accounts: enable "Include former / inactive accounts". Select Restore Access to reactivate a record.

IMPORTANT
- Use accurate, organization-approved public contact details only. The directory does not automatically look up or invent staff contact information.
- "Deactivate / Remove" is a reversible deactivation, not a physical database delete. It blocks login and hides the person from active lists while keeping historical records for audit and institutional recordkeeping.
- If the installer stops on a different source mismatch, do not delete the database or manually edit data. Copy the reported error and stop there.
- Test coordinator reassignment with two active faculty records, public directory cards, and deactivation/reactivation using a non-production test account first.

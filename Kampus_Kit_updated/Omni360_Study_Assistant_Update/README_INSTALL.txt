OMNI360 PERSONAL STUDY ASSISTANT UPDATE
=======================================

WHAT THIS UPDATE ADDS
---------------------
- Student Personal Study Assistant dashboard.
- Course/semester/subject scoped syllabus uploads and publication status.
- Previous-year question paper and learning-resource upload/download library.
- Admin-managed, subject-scoped teacher permissions (syllabus, resources, tests, results).
- Admin override for managing content, plus permission revocation.
- Weekly tests with MCQ, short-answer and descriptive questions.
- Exact-match auto-grading for MCQ/short answers; descriptive answers wait for teacher review.
- Student topic-level performance estimates, logged study sessions and recent test history.
- Local Ollama/Qwen-backed study coaching with evidence-based fallback recommendations.
- Admin can archive published syllabi, resources and tests; historic attempts/files are retained.

BEFORE INSTALLING
-----------------
1. Stop the currently running FastAPI and Vite terminal windows.
2. Extract the update ZIP to a separate folder (for example Downloads\Omni360_Study_Assistant_Update).
3. Keep your actual project folder separate; this update does not contain your database or virtual environment.

APPLY THE UPDATE
----------------
Open PowerShell in the extracted update folder and run:

  Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
  .\Apply-Omni360-Study-Assistant.ps1 -ProjectRoot "C:\Users\LENOVO\OneDrive\Desktop\Omni360_2"

If your project is somewhere else, replace that path with the folder that contains backend\main.py and frontend\src\App.jsx.
The script makes timestamped backups before replacing the two existing application files and copying the new module files.

START THE BACKEND
-----------------
Open PowerShell in the Omni360_2 project root:

  .\venv\Scripts\Activate.ps1
  python -m uvicorn backend.main:app --reload

New study-assistant tables are created automatically at backend startup. Existing tables and records are not dropped.
Check http://127.0.0.1:8000/docs for the new /study endpoints.

START THE FRONTEND
------------------
Open a second PowerShell window:

  cd "$HOME\OneDrive\Desktop\Omni360_2\frontend"
  npm run dev

Open the URL Vite prints (usually http://localhost:5173/).

INITIAL SETUP CHECKLIST
-----------------------
1. Sign in as Admin and open Administration Modules > Study Assistant.
2. Ensure Academic Structure has the relevant department, course, semester and subjects. The study module reuses this structure; it does not create duplicate courses.
3. Enter the current Admin password to grant a teacher permissions for a specific course/semester/subject.
4. Select the capabilities the teacher may use, then grant/update permission.
5. Sign in as that teacher and open Study Assistant. Re-enter the teacher's current password for write operations.
6. Upload and publish the syllabus. Enter structured topic text as well as a file when possible; topic text helps the AI give syllabus-aware advice.
7. Upload previous-year question papers / resources.
8. Create a weekly test with the JSON example in the teacher/admin screen. Publish only after reviewing the questions and answers.
9. Sign in as a student whose registered course and semester match Academic Structure. Open Personal Study Assistant, download resources, take a published test, then ask for a study recommendation.

QUESTION JSON FORMAT
--------------------
Example MCQ:
[
  {
    "topic": "Arrays",
    "prompt": "Which index does the first element of a zero-indexed array use?",
    "question_type": "mcq",
    "options": ["0", "1", "-1", "2"],
    "correct_answer": "0",
    "explanation": "Zero-indexed arrays begin at index 0.",
    "difficulty": "easy",
    "marks": 1
  }
]

question_type may be mcq, short, or descriptive. MCQ and short-answer grading uses exact text match after trimming and case-folding. Descriptive answers are marked pending until a teacher/admin reviews them in the results panel. For MCQ, correct_answer must exactly match one of the options.

IMPORTANT NOTES / LIMITATIONS
-----------------------------
- Student course matching relies on the existing students.course and students.semester text matching the centrally configured Academic Structure. If the student dashboard says the course cannot be matched, correct the course/semester data in the existing app before using the study module.
- The topic mastery percentage is an estimate from saved answers, not a formal assessment of a student's ability. Topics without test evidence remain unassessed.
- AI recommendations use the published syllabus text entered in the module plus saved test evidence. A PDF is downloadable, but this first version does not automatically extract text from uploaded PDFs. Enter syllabus topics into the text field too for best AI results.
- Weekly test duration is shown to students, but this initial version does not enforce a server-side countdown/deadline. It also disables repeat attempts for a test.
- File uploads are limited to 20 MB and PDF/DOC/DOCX/PPT/PPTX/TXT/MD extensions.
- Teacher and Admin write actions re-verify their credentials. The existing Omni360 login architecture passes student IDs from the client and does not yet use server-issued access tokens/sessions for every endpoint. Before real-world deployment, implement a unified server-side session/JWT authorization layer, TLS, upload content validation, rate limits and audit monitoring.
- Descriptive grading is a basic teacher-review flow; review policy and grade-change audit history should be expanded before production use.

TROUBLESHOOTING
---------------
- If startup reports a missing Python package, activate the existing venv and install the project's requirements.txt.
- If no subjects appear, configure Academic Structure first.
- If a teacher sees 403 Forbidden, ask Admin to grant the exact subject scope and capability needed.
- If student course matching fails, compare the student's course/semester values against the names/codes in Academic Structure.
- If the AI service is unavailable, the assistant returns a deterministic recommendation based on saved results where possible. Ensure Ollama is running and Qwen3:4b is installed for model-powered answers.

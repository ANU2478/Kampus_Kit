# KampusKit Rebuild

A clean rebuild of the KampusKit Intelligent Campus Management System.

See [`docs/PROJECT_ARCHITECTURE.md`](docs/PROJECT_ARCHITECTURE.md) for the full system architecture, module map, role model, and request/data flows.

## Backend

From the `KampusKit_Rebuild` folder:

```powershell
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python -m backend.create_admin
python -m uvicorn backend.main:app --reload
```

Backend docs:
`http://127.0.0.1:8000/docs`

## Ollama AI

Install Ollama separately and make sure the local model is available:

```powershell
ollama pull qwen3:4b
ollama run qwen3:4b
```

The API uses the local Ollama service at `http://127.0.0.1:11434`.

## Frontend

Open a second terminal:

```powershell
cd frontend
npm install
npm run dev
```

Vite normally serves the frontend at:
`http://localhost:5173`

## Demo Admin

The seed helper creates:

Email: `admin@omni360.local`
Password: `Admin@12345`

Change this for any real deployment.

## Database and moving the project

Accounts, activation state and password hashes are stored in the SQLite database at the project root, normally `kampuskit.db`. Keep this file in the project folder when copying or backing up KampusKit; without it, the backend creates a new empty database and existing accounts will appear unactivated. Password hashes work across computers and do not need to be reset.

If both `kampuskit.db` and the older `omni360.db` are present, the backend selects the file with the most credentialed accounts. You can select a specific database by setting `KAMPUSKIT_DATABASE_PATH` in the root `.env` file (absolute path or a path relative to the project root). Copying a folder creates an independent local database; account changes made on one computer do not sync to another automatically.

## Personal Study Assistant

The student Study Assistant now uses the Academic Structure course, semester and subject records to show the published syllabus and previous-year papers, run weekly tests, estimate topic strengths from assessed answers, and provide syllabus-aware AI study recommendations. Students can log study sessions; those self-reported logs are distinguished from test evidence.

Admins can grant, adjust, and revoke teacher permissions by course/subject and capability. Authorized teachers manage and publish the syllabus, learning resources, and tests, review descriptive answers, and view assigned-subject results. Admins retain override access and can archive study content. Configure courses, semesters, and subjects in the Academic Structure admin area before assigning permissions or publishing materials.

Study documents are stored under `backend/uploads/study/` and exposed through the project `/uploads` file route. See `docs/PROJECT_STATUS.md` for current authentication and assessment limitations.

## Online Library

Students can search the library catalogue by title, author, ISBN, or category, check current hard-copy availability, read available PDF/text e-books, request a hard copy, and track issue status and return deadlines. New book arrivals automatically appear in Library Updates. Library staff can publish additional updates, add books, manage loans, and remove catalogue entries. Admins assign or revoke Library Manager authority for faculty and retain full management access. Library uploads are stored under `backend/uploads/library/`.

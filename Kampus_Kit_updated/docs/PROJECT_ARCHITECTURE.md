# KampusKit — System Architecture

## 1. System overview

KampusKit is a modular campus management web application. The browser runs a React single-page application; a single FastAPI application serves the REST API, applies business rules, and uses SQLAlchemy to access one SQLite database. Uploaded documents are stored as files under `backend/uploads/`. Optional AI features call a local Ollama service; campus AI answers can also use trusted application data and deterministic fallbacks.

```mermaid
flowchart LR
  subgraph Client[User devices]
    S[Student browser]
    F[Faculty / delegated staff browser]
    A[Admin browser]
  end

  subgraph Frontend[React 19 + Vite SPA]
    APP[App.jsx · dashboards and navigation]
    MOD[Feature modules\nStudy Assistant · Library · Timetable\nSmart Campus · Resume]
  end

  subgraph Backend[FastAPI application · backend/main.py]
    API[Core campus routes]
    ROUTERS[Academic Structure · Directory\nStudy · Library · Engagement\nSmart Features · Resume]
    RULES[Validation · role checks\npermissions · grading · workflows]
  end

  DB[(SQLite via SQLAlchemy)]
  FILES[(Local uploaded files\nbackend/uploads/)]
  AI[Optional local Ollama\nQwen model]
  SMTP[Optional SMTP service\nAdmin OTP email]

  S --> APP
  F --> APP
  A --> APP
  APP --> MOD
  APP <-->|HTTP / JSON / multipart| API
  MOD <-->|HTTP / JSON / multipart| ROUTERS
  API --> RULES
  ROUTERS --> RULES
  RULES --> DB
  RULES --> FILES
  RULES -. AI prompts .-> AI
  API -. OTP email .-> SMTP
```

## 2. Runtime and deployment view

```mermaid
flowchart TB
  Browser[Browser · localhost:5173 in development]
  Vite[Vite development server / built static React assets]
  FastAPI[Uvicorn hosting FastAPI · localhost:8000]
  SQLite[(kampuskit.db or selected SQLite file)]
  Uploads[backend/uploads subfolders]
  Ollama[Ollama · localhost:11434 · optional]
  Email[Configured SMTP · optional]

  Browser --> Vite
  Browser -->|REST API| FastAPI
  FastAPI --> SQLite
  FastAPI --> Uploads
  FastAPI -.-> Ollama
  FastAPI -.-> Email
```

The current configuration is designed for local development: frontend origins are explicitly allowed by FastAPI CORS, the API address is configured in the frontend source, SQLite is local to the project, and Ollama is optional. A production deployment would normally put the frontend and API behind HTTPS and a reverse proxy, use managed relational storage and durable file/object storage, and move secrets into deployment configuration.

## 3. Application layers

| Layer | Location | Responsibility |
| --- | --- | --- |
| Presentation | `frontend/src/` | Role dashboards, forms, lists, filters, file uploads/downloads and feature views. `App.jsx` coordinates the main student, faculty and admin flows; larger modules are split into components. |
| HTTP/API | `backend/main.py` and routers | REST endpoints, request parsing, response serialization, validation, error handling and static `/uploads` file delivery. |
| Domain logic | `backend/academic_routes.py`, `study_routes.py`, `library_management.py`, `engagement.py`, `smart_features.py`, `resume_auto.py`, plus core route handlers | Academic structure and timetables, delegated permissions, assessments, library circulation, engagement workflows, analytics and resume assembly. |
| Persistence | `backend/database/database.py`, `backend/models/`, SQLAlchemy models declared in feature routers | Shared SQLAlchemy engine/session and SQLite schema. `get_db()` supplies a request-scoped session. |
| File storage | `backend/uploads/` | Profile photos, certificates, assignments, payment proofs, study materials, library e-books and other uploaded files. |
| AI / integrations | `backend/ai_service.py`, `backend/resume_ai.py`, `backend/email_service.py` | Optional local Ollama inference and optional SMTP delivery for Admin OTP. |

The feature routers are modules inside one FastAPI process, not independently deployed services. They share the same database engine and application-level identity records.

## 4. Functional modules

| Module | Main responsibilities | Main implementation |
| --- | --- | --- |
| Core campus operations | Accounts and activation, Admin/Faculty/Student records, attendance, assignments, notices, applications, complaints, campus issues, certificates, fees, hostel and gate passes, timetable and campus AI | `backend/main.py`, `backend/models/` |
| Academic structure | Departments, courses, semesters, subjects, rooms and timetable coordinators. Active structure is the source for linked academic dropdowns. | `backend/academic_routes.py`, `frontend/src/AcademicStructureAdmin.jsx`, `frontend/src/FacultyTimetablePanel.jsx` |
| Study Assistant | Course-scoped syllabus and resources, teacher permissions, weekly tests, attempts, grading feedback, study activity and recommendations | `backend/study_routes.py`, `backend/study_assistant.py`, `frontend/src/StudyAssistant.jsx` |
| Library | Catalogue, physical copy counts, e-books, updates/new arrivals, student requests, loans and due dates; Admin may delegate library management to Faculty | `backend/library_management.py`, `frontend/src/Library.jsx` |
| Smart Campus / engagement | Notifications, accessibility preferences, achievement passport, document verification, analytics and related campus utilities | `backend/smart_features.py`, `backend/engagement.py`, `frontend/src/SmartCampus.jsx`, `frontend/src/NotifyCenter.jsx` |
| Resume tools | Resume generation from existing student records, profile corrections and document export | `backend/resume_auto.py`, `backend/resume_ai.py`, `backend/resume_export.py`, `frontend/src/ResumeAuto.jsx` |

## 5. Role and delegation model

```mermaid
flowchart TD
  Admin[Admin] -->|full override| Academic[Academic Structure]
  Admin -->|grant / revoke scoped capabilities| Teacher[Faculty / Teacher]
  Admin -->|grant / revoke librarian authority| Librarian[Assigned library faculty]
  Teacher -->|permitted course / subject operations| Study[Study content and tests]
  Librarian -->|authorized library operations| Library[Books, updates and circulation]
  Student[Student] -->|own study activity and tests| Study
  Student -->|search, request, read and track loans| Library
  Student -->|own campus records| Campus[Campus services]
```

Admin retains override authority. Study permissions can be scoped by course, semester and subject, with separate capabilities for syllabus, resources, tests and results. Library authority is assigned to a Faculty account. Teacher and staff writes in these feature modules re-verify credentials and check their authority server-side. Academic course/semester removal deactivates the master data so it disappears from active dropdowns while preserving historical database references.

## 6. Data and file ownership

The database is the source of truth for account records, academic structure, campus workflows, study metadata and test attempts, library catalogue/copy/loan records, engagement state and permissions. Uploaded binaries are stored separately on disk; database rows retain their paths and descriptive metadata.

```mermaid
flowchart LR
  Student[students] --> Campus[Attendance · assignment · fee\nnotice · certificate · hostel records]
  Faculty[faculty] --> Delegation[Coordinator · study permissions\nlibrary manager assignment]
  Department[academic_departments] --> Course[academic_courses]
  Course --> Semester[academic_semesters]
  Semester --> Subject[academic_subjects]
  Course --> Study[Study syllabi · resources · tests]
  Subject --> Study
  Student --> Attempts[Study activities · test attempts]
  Student --> Loans[Library requests and loans]
  Books[Library catalogue · updates] --> Loans
  Study --> StudyFiles[uploads/study]
  Books --> LibraryFiles[uploads/library]
  Campus --> CampusFiles[uploads/profiles · certificates\nassignments · complaints · payments]
```

`backend/database/database.py` resolves the database relative to the project folder. If both `kampuskit.db` and legacy `omni360.db` exist, it chooses the file with the most credentialed accounts unless `KAMPUSKIT_DATABASE_PATH` overrides the choice. SQLAlchemy `create_all()` creates missing tables additively; it is not a general schema migration system. Keep the selected database and `backend/uploads/` together when backing up or moving the local installation.

## 7. Important request flows

### Student weekly test and study guidance

1. React loads the student's matched academic scope and published materials from the Study Assistant API.
2. A weekly test submission is sent to FastAPI; the API validates the test and stores the attempt and answers.
3. Deterministically gradable questions are scored. Descriptive answers can wait for authorized teacher review.
4. Study recommendations use syllabus scope, assessed topic performance and separately identified student study logs. If configured, the service requests AI guidance from local Ollama; fallback behavior is available when the model is unavailable.

### Faculty academic management

1. Admin grants a teacher a capability for an academic scope.
2. The teacher submits a content/test change with credentials.
3. FastAPI validates the credentials, active account, scope and capability before changing records or saving files.
4. Students can read published resources relevant to their course/semester. Attempts and review feedback remain in the database.

### Library circulation

1. Students search active catalogue records and see available physical copy counts and e-book options.
2. A student requests a physical copy; authorized Admin/library faculty manages request and issue status.
3. The issue is recorded with a due date; students can see current status and return deadline.
4. New book records can generate a new-arrival update; e-book files are served from the library upload area.

## 8. Security and operational boundaries

- Passwords are hashed; Admin OTP delivery depends on SMTP configuration. AI and SMTP are optional external processes/services.
- The Study Assistant and Library modules validate sensitive Faculty/Admin writes and delegated authority at the API layer.
- Several legacy student endpoints still accept a client-supplied student ID, as described in the feature architecture notes. This project does not yet have one consistent server-issued session/JWT authorization boundary across all routes. Before public deployment, derive identities from authenticated server-side sessions/tokens and enforce role/ownership checks on every protected endpoint.
- The upload route currently serves files from the local uploads tree. Sensitive files should use authenticated download endpoints, storage access policies and file scanning before production use.
- SQLite is suitable for this local single-instance project but may constrain concurrent writes and horizontal scaling. Use backups and test restores before upgrades; database changes should eventually move from implicit table creation/raw compatibility changes to versioned migrations.
- Configure strong non-demo credentials, SMTP secrets, CORS origins, API URLs, Ollama URL/model and database path through deployment environment configuration. Do not expose local development defaults to the public internet.

## 9. Source map

- Frontend entry: `frontend/src/main.jsx`
- Main role navigation and dashboards: `frontend/src/App.jsx`
- Backend entry and core routes: `backend/main.py`
- Database configuration: `backend/database/database.py`
- Existing model definitions: `backend/models/`
- Academic master data and coordinator APIs: `backend/academic_routes.py`
- Study Assistant: `backend/study_routes.py`, `frontend/src/StudyAssistant.jsx`
- Library: `backend/library_management.py`, `frontend/src/Library.jsx`
- AI service configuration: `backend/ai_service.py`, `backend/resume_ai.py`
- Local setup: `README.md`

# Omni360 Personal Study Assistant — Architecture

## Components

- **React UI:** `frontend/src/StudyAssistant.jsx`, integrated into the existing student, faculty and admin dashboards in `frontend/src/App.jsx`.
- **FastAPI routes:** `backend/study_routes.py`, registered by `backend/main.py` under `/study`.
- **Existing academic master data:** `academic_departments`, `academic_courses`, `academic_semesters`, and `academic_subjects` from `backend/academic_routes.py`.
- **Persistence:** SQLAlchemy models create the additional tables listed below at startup; the update does not drop existing tables.
- **AI:** existing `backend.ai_service.ask_omni_ai` / local Ollama service. A deterministic fallback is used when the model is unavailable.
- **Files:** uploaded study documents live under `backend/uploads/study/` and are served by the existing `/uploads` static mount.

## Added tables

- `study_content_permissions`: teacher scope and capabilities.
- `study_syllabi`: syllabus metadata, text, file reference, publication state and version.
- `study_resources`: previous-year papers and other published learning materials.
- `study_questions`: topic-tagged questions and answer keys/rubrics.
- `study_weekly_tests`: course/semester/subject test definitions and publication state.
- `study_test_attempts`: submitted answers, scores, feedback and pending-review state.
- `study_activities`: student-logged study topic, activity type and minutes spent.

## Request flows

1. Admin verifies their credentials and grants a teacher capability for a configured course/semester/subject.
2. Teacher re-verifies credentials for writes; FastAPI checks active permissions for the exact scope.
3. Teacher or Admin uploads syllabus/resource files and publishes them. Students only see published content matching their registered course/semester.
4. Teacher or Admin creates a test and its topic-tagged questions. MCQ and short-answer items use deterministic exact-match grading. Descriptive items are held for manual review.
5. Test feedback is persisted. Topic-level performance is derived from actual submitted answers. Students can also log study sessions and time spent; these logs are self-reported and are kept separate from assessed knowledge. The study coach uses published syllabus text, test evidence and study logs to make recommendations.
6. Admin can revoke permissions and archive content. Files and historical attempts are retained rather than destructively deleted.

## Authorization note

Admin and teacher writes re-verify credentials. Teacher scope is enforced by backend routes; hiding frontend controls is not treated as authorization. The existing app's student APIs still use client-supplied student IDs and the project does not yet have a unified session/JWT middleware. This is acceptable only as a local-development increment, not as a production security boundary. A server-issued authenticated session/JWT and per-endpoint role/scope checks are required before real deployment.

## Current MVP limitations

- Course matching maps the existing free-text `students.course` and `students.semester` fields to the structured academic tables. Data needs to align.
- Uploaded PDF text is not automatically extracted. Store the topic outline in `syllabus_text` for AI context.
- Test duration is displayed but not enforced by a server timer/deadline; repeated attempts are disabled.
- Topic mastery is an evidence-based estimate, not a psychological or comprehensive ability measurement.
- Descriptive grading is a basic manual-review workflow and should gain a richer audit trail before production.

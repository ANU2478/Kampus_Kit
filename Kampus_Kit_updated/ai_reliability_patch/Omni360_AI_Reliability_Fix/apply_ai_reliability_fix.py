from __future__ import annotations

import argparse
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path

MARKER = "# OMNI360_AI_RELIABILITY_PATCH_V1"


def replace_region(text: str, start: str, end: str, replacement: str, label: str) -> str:
    start_at = text.find(start)
    if start_at < 0:
        raise RuntimeError(f"Could not find start anchor for {label}: {start!r}")
    end_at = text.find(end, start_at + len(start))
    if end_at < 0:
        raise RuntimeError(f"Could not find end anchor for {label}: {end!r}")
    return text[:start_at] + replacement.rstrip() + "\n\n" + text[end_at:]


def ensure_import(text: str, old: str, new: str, label: str) -> str:
    if new in text:
        return text
    if old not in text:
        raise RuntimeError(f"Could not find import line to update for {label}.")
    return text.replace(old, new, 1)


def patch_main(text: str) -> str:
    if MARKER in text:
        print("AI reliability patch already exists in backend/main.py; leaving it as-is.")
        return text

    if not re.search(r"(?m)^import re\s*$", text):
        if "import json\n" not in text:
            raise RuntimeError("Could not find the top-level import block in backend/main.py.")
        text = text.replace("import json\n", "import json\nimport re\n", 1)
    if not re.search(r"(?m)^from difflib import get_close_matches\s*$", text):
        match = re.search(r"(?m)^import re\s*$", text)
        if not match:
            raise RuntimeError("Could not add fuzzy-matching import safely.")
        end = match.end()
        text = text[:end] + "\nfrom difflib import get_close_matches" + text[end:]

    text = ensure_import(
        text,
        "from backend.ai_service import ask_omni_ai",
        "from backend.ai_service import ask_omni_ai, get_ollama_status",
        "Ollama health endpoint",
    )

    # Assignment rows require course and semester. Older constructors omitted those NOT NULL fields.
    sqlalchemy_old = "from sqlalchemy import Column, Integer, String, Text, Float, Boolean, DateTime, inspect, text"
    sqlalchemy_new = "from sqlalchemy import Column, Integer, String, Text, Float, Boolean, DateTime, inspect, text, func"
    if sqlalchemy_new not in text:
        if sqlalchemy_old not in text:
            raise RuntimeError("Could not safely add SQLAlchemy func import for normalized course matching.")
        text = text.replace(sqlalchemy_old, sqlalchemy_new, 1)

    semester_helper = r'''def _academic_semester_key(value: Optional[str]) -> Optional[int]:
    # Normalize ordinal labels and the legacy typo '1rd Semester'.
    raw = " ".join(str(value or "").strip().lower().split())
    match = re.search(r"\b(\d+)\s*(?:st|nd|rd|th)?\b", raw)
    if match:
        return int(match.group(1))
    words = {
        "first": 1, "one": 1, "second": 2, "two": 2, "third": 3, "three": 3,
        "fourth": 4, "four": 4, "fifth": 5, "five": 5, "sixth": 6, "six": 6,
        "seventh": 7, "seven": 7, "eighth": 8, "eight": 8,
    }
    for word, number in words.items():
        if re.search(rf"\b{word}\b", raw):
            return number
    return None


'''
    if "def _academic_semester_key(" not in text:
        route_anchor = '@app.post("/faculty/{faculty_id}/assignments")'
        at = text.find(route_anchor)
        if at < 0:
            raise RuntimeError("Could not find the faculty assignment route for semester normalization.")
        text = text[:at] + semester_helper + text[at:]

    old_selection = '''    students = db.query(Student).filter(
        Student.course == assignment.course,
        Student.semester == assignment.semester
    ).all()'''
    new_selection = '''    course_key = str(assignment.course or "").strip().casefold()
    students = db.query(Student).filter(
        func.lower(func.trim(Student.course)) == course_key
    ).all()
    target_semester_key = _academic_semester_key(assignment.semester)
    if target_semester_key is not None:
        students = [student for student in students if _academic_semester_key(student.semester) == target_semester_key]
    else:
        target_semester_text = " ".join(str(assignment.semester or "").strip().lower().split())
        students = [student for student in students if " ".join(str(student.semester or "").strip().lower().split()) == target_semester_text]'''
    if new_selection not in text:
        if old_selection not in text:
            raise RuntimeError("Could not safely update faculty assignment course/semester matching.")
        text = text.replace(old_selection, new_selection, 1)

    old_faculty_constructor = '''        new_assignment = Assignment(
            student_id=student.id,
            subject=assignment.subject,'''
    new_faculty_constructor = '''        new_assignment = Assignment(
            student_id=student.id,
            course=assignment.course,
            semester=assignment.semester,
            subject=assignment.subject,'''
    if new_faculty_constructor not in text:
        if old_faculty_constructor not in text:
            raise RuntimeError("Could not safely update faculty assignment record constructor.")
        text = text.replace(old_faculty_constructor, new_faculty_constructor, 1)

    old_student_constructor = '''    new_assignment = Assignment(
        student_id=student_id,
        subject=subject,'''
    new_student_constructor = '''    new_assignment = Assignment(
        student_id=student_id,
        course=student.course,
        semester=student.semester,
        subject=subject,'''
    if new_student_constructor not in text:
        if old_student_constructor not in text:
            raise RuntimeError("Could not safely update student assignment record constructor.")
        text = text.replace(old_student_constructor, new_student_constructor, 1)

    # Use deterministic, typo-tolerant routing for student attendance questions.
    attendance_replacement = r'''_CAMPUS_AI_CANONICAL_TERMS = (
    "assignment", "attendance", "timetable", "certificate", "notice",
    "complaint", "application", "hostel", "gatepass", "fee",
)


def _normalize_student_ai_question(question: str) -> str:
    """Normalize common campus-intent misspellings before deterministic routing."""
    q = (question or "").lower()
    q = re.sub(r"\bgate[\s-]*pass\b", "gatepass", q)

    def normalize_token(match):
        token = match.group(0)
        closest = get_close_matches(token, _CAMPUS_AI_CANONICAL_TERMS, n=1, cutoff=0.80)
        return closest[0] if closest and len(token) >= 6 else token

    return re.sub(r"[a-z]+", normalize_token, q)


def _is_personal_attendance_question(question: str) -> bool:
    q = _normalize_student_ai_question(question)
    has_attendance = any(term in q for term in ("attendance", "attended", "classes attended"))
    if not has_attendance:
        return False
    personal_intents = (
        "my", "percentage", "percent", "how much", "how many", "have i",
        "what is", "show", "check", "tell me", "do i have",
    )
    return any(term in q for term in personal_intents)


def _attendance_answer(question: str, attendance_records: list[dict]) -> str | None:
    """Answer a personal attendance query from saved records only."""
    if not _is_personal_attendance_question(question):
        return None
    if not attendance_records:
        return "No attendance records are currently recorded for your account in Omni360."

    lines = ["Your recorded attendance is:"]
    for record in attendance_records:
        attended = int(record.get("attended_classes") or 0)
        total = int(record.get("total_classes") or 0)
        subject = record.get("subject") or "Subject"
        if total <= 0 or attended < 0 or attended > total:
            lines.append(f"- {subject}: attendance data needs verification ({attended} attended out of {total} classes).")
        else:
            percentage = round((attended / total) * 100, 1)
            lines.append(f"- {subject}: {attended}/{total} classes ({percentage}%).")
    return "\n".join(lines)'''

    text = replace_region(
        text,
        "def _attendance_answer(question: str, attendance_records: list[dict]) -> str | None:",
        "def build_student_ai_context(db: Session, student_id: int)",
        attendance_replacement,
        "attendance normalization and deterministic answer",
    )

    assignment_replacement = r'''def _deterministic_assignment_answer(question: str, records: list[dict]) -> Optional[str]:
    """Answer assignment questions from the current student's records, even with common typos."""
    q = _normalize_student_ai_question(question)
    assignment_terms = ("assignment", "homework", "coursework")
    if not any(term in q for term in assignment_terms):
        return None

    intent_terms = (
        "left", "pending", "due", "submitted", "complete", "completed", "status",
        "have", "any", "what", "list", "show", "which", "overdue", "not submitted",
    )
    if not any(term in q for term in intent_terms):
        return None

    # This is based on the student's saved assignment rows. Never imply assignments exist if they do not.
    if not records:
        return "No assignments are currently recorded for your student account in Omni360."

    complete_states = {"completed", "complete", "submitted", "graded", "done", "closed"}
    pending = [
        row for row in records
        if str(row.get("status") or "pending").strip().lower() not in complete_states
    ]
    specifically_pending = any(term in q for term in ("pending", "left", "due", "overdue", "not submitted"))

    def format_row(row):
        title = str(row.get("title") or row.get("subject") or "Assignment").strip()
        subject = str(row.get("subject") or "").strip()
        due = str(row.get("due_date") or "No due date recorded").strip()
        status = str(row.get("status") or "Pending").strip()
        suffix = f" ({subject})" if subject and subject.casefold() != title.casefold() else ""
        return f"- {title}{suffix} — due: {due}; status: {status}"

    if specifically_pending:
        if not pending:
            return f"You have no pending assignments recorded. Your account has {len(records)} assignment(s), all marked completed or submitted."
        lines = [f"You have {len(pending)} pending assignment(s) recorded:"]
        lines.extend(format_row(row) for row in pending[:8])
        if len(pending) > 8:
            lines.append(f"And {len(pending) - 8} more pending assignment(s).")
        return "\n".join(lines)

    lines = [f"You have {len(records)} assignment(s) recorded in Omni360:"]
    lines.extend(format_row(row) for row in records[:8])
    if len(records) > 8:
        lines.append(f"And {len(records) - 8} more assignment(s).")
    if pending:
        lines.append(f"Pending: {len(pending)}. Completed/submitted: {len(records) - len(pending)}.")
    else:
        lines.append("There are no pending assignments recorded.")
    return "\n".join(lines)'''

    text = replace_region(
        text,
        "def _deterministic_assignment_answer(question: str, records: list[dict]) -> Optional[str]:",
        '@app.post("/ai/student-chat")',
        assignment_replacement,
        "assignment typo-tolerant router",
    )

    # The new attendance helper already checks whether the user asks about their own attendance.
    old_attendance_call = '''    attendance_answer = _attendance_answer(question, snapshot["attendance_records"])
    if attendance_answer and ("what is my attendance" in question.lower() or "my attendance" in question.lower()):
        return {"success": True, "student_id": data.student_id, "question": question, "answer": attendance_answer}'''
    new_attendance_call = '''    attendance_answer = _attendance_answer(question, snapshot["attendance_records"])
    if attendance_answer:
        return {"success": True, "student_id": data.student_id, "question": question, "answer": attendance_answer}'''
    if new_attendance_call not in text:
        if old_attendance_call not in text:
            raise RuntimeError("Could not safely update the attendance call in /ai/student-chat.")
        text = text.replace(old_attendance_call, new_attendance_call, 1)
    else:
        pass

    # Give a quick health result that makes local Ollama errors diagnosable.
    if '@app.get("/ai/health")' not in text:
        health_route = '''@app.get("/ai/health")
def ai_health():
    """Check whether local Ollama is reachable and the configured model is installed."""
    status = get_ollama_status()
    status["success"] = bool(status.get("connected") and status.get("model_available"))
    return status


'''
        anchor = '@app.post("/ai/chat")'
        at = text.find(anchor)
        if at < 0:
            raise RuntimeError("Could not find the /ai/chat route to add /ai/health.")
        text = text[:at] + health_route + text[at:]

    # A deterministic local template lets a student create a clean resume if Ollama is offline.
    resume_replacement = r'''def _resume_unique_items(values, split_commas: bool = False, excluded=None) -> list[str]:
    excluded = {str(item).strip().casefold() for item in (excluded or []) if str(item).strip()}
    result = []
    seen = set(excluded)
    for value in values:
        if value is None:
            continue
        for raw_line in str(value).replace("\r", "\n").split("\n"):
            pieces = raw_line.split(",") if split_commas else [raw_line]
            for piece in pieces:
                item = re.sub(r"^\s*(?:[-*•]\s+|\d+[.)]\s+)", "", piece).strip()
                item = re.sub(r"\s+", " ", item)
                if not item:
                    continue
                normalized = item.casefold()
                if normalized in seen:
                    continue
                seen.add(normalized)
                result.append(item)
    return result


def _deduplicate_resume_markdown(markdown: str) -> str:
    """Remove repeated lines/items while preserving original order and Markdown structure."""
    output = []
    seen = set()
    for raw_line in (markdown or "").replace("\r", "\n").split("\n"):
        line = raw_line.rstrip()
        key = re.sub(r"\s+", " ", line.strip()).casefold()
        if not key:
            if output and output[-1] != "":
                output.append("")
            continue
        if key in seen:
            continue
        seen.add(key)
        output.append(line)
    return "\n".join(output).strip()


def _build_resume_template(profile: dict) -> str:
    """Build a professional ATS-friendly resume using only non-empty supplied facts."""
    lines = [f"# {profile.get('name') or 'Student Resume'}"]

    contact_fields = []
    for key in ("email", "phone", "linkedin_url", "github_url", "portfolio_url"):
        value = str(profile.get(key) or "").strip()
        if value and value.casefold() not in {x.casefold() for x in contact_fields}:
            contact_fields.append(value)
    if contact_fields:
        lines.extend(["", " | ".join(contact_fields)])

    target_role = str(profile.get("target_role") or "").strip()
    if target_role:
        lines.extend(["", "## Target Role", target_role])

    known_links = [profile.get("linkedin_url"), profile.get("github_url"), profile.get("portfolio_url")]
    summary_items = _resume_unique_items(
        [profile.get("career_objective"), profile.get("summary_notes")],
        excluded=known_links,
    )
    # Avoid repeating the same target-role or social-link details in a summary.
    summary_items = [item for item in summary_items if not re.fullmatch(r"https?://\S+", item, re.I)]
    if summary_items:
        lines.extend(["", "## Professional Summary"])
        lines.extend(summary_items)

    education = []
    course = str(profile.get("course") or "").strip()
    department = str(profile.get("department") or "").strip()
    if course:
        education.append(f"**{course}{' — ' + department if department and department.casefold() != course.casefold() else ''}**")
    for label, key in (("College/University", "college_name"), ("Academic Year", "academic_year"), ("Current Semester", "semester")):
        value = str(profile.get(key) or "").strip()
        if value:
            education.append(f"{label}: {value}")
    performance = str(profile.get("academic_performance_student_supplied_unverified") or "").strip()
    if performance:
        education.append(f"Academic performance (student-reported, unverified): {performance}")
    if education:
        lines.extend(["", "## Education"])
        lines.extend(_resume_unique_items(education))

    skills = _resume_unique_items([profile.get("skills")], split_commas=True)
    if skills:
        lines.extend(["", "## Skills"])
        lines.extend(f"- {item}" for item in skills)

    projects = _resume_unique_items([profile.get("projects")])
    if projects:
        lines.extend(["", "## Projects"])
        lines.extend(f"- {item}" for item in projects)

    experience = _resume_unique_items([profile.get("experience"), profile.get("internships")])
    if experience:
        lines.extend(["", "## Experience"])
        lines.extend(f"- {item}" for item in experience)

    achievements = _resume_unique_items([profile.get("achievements")])
    certificates = profile.get("recorded_certificates") or []
    for certificate in certificates:
        title = str(certificate.get("title") or "").strip()
        if not title:
            continue
        details = [title]
        issuer = str(certificate.get("issuer") or "").strip()
        date = str(certificate.get("date") or "").strip()
        if issuer:
            details.append(f"Issued by {issuer}")
        if date:
            details.append(date)
        achievements.extend(_resume_unique_items([" — ".join(details)]))
    achievements = _resume_unique_items(achievements)
    if achievements:
        lines.extend(["", "## Achievements & Certifications"])
        lines.extend(f"- {item}" for item in achievements)

    other_links = _resume_unique_items([profile.get("other_professional_links")])
    contact_seen = {str(value).strip().casefold() for value in contact_fields}
    other_links = [item for item in other_links if item.casefold() not in contact_seen]
    if other_links:
        lines.extend(["", "## Additional Links"])
        lines.extend(f"- {item}" for item in other_links)

    return _deduplicate_resume_markdown("\n".join(lines))


@app.post("/ai/resume")
def ai_resume_builder(data: AIResumeRequest, db: Session = Depends(get_db)):
    """Draft a resume with Ollama; safely fall back to a non-repetitive local template if it is unavailable."""
    student = db.query(Student).filter(Student.id == data.student_id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student profile was not found.")
    stored = db.query(StudentPlacementProfile).filter(
        StudentPlacementProfile.student_id == student.id
    ).first()
    saved = serialize_placement_profile(stored)
    certificate_records = [
        {
            "title": item.title,
            "type": item.certificate_type,
            "issuer": item.issued_by or "",
            "date": item.certificate_date or "",
        }
        for item in db.query(Certificate).filter(Certificate.student_id == student.id).order_by(Certificate.id.desc()).all()
    ]
    profile = {
        "name": student.name,
        "email": student.email,
        "student_id": student.id,
        "roll_number": student.roll_number,
        "course": student.course,
        "semester": student.semester,
        "department": get_student_department(student.id) or student.course,
        "target_role": (data.target_role or "Entry-level role / internship").strip(),
        "phone": saved.get("phone", ""),
        "college_name": saved.get("college_name", ""),
        "academic_year": saved.get("academic_year", ""),
        "linkedin_url": saved.get("linkedin_url", ""),
        "github_url": saved.get("github_url", ""),
        "portfolio_url": saved.get("portfolio_url", ""),
        "skills": (data.skills or saved.get("skills") or "").strip(),
        "projects": (data.projects or saved.get("projects") or "").strip(),
        "internships": saved.get("internships", ""),
        "experience": (data.experience or saved.get("experience") or "").strip(),
        "achievements": (data.achievements or saved.get("achievements") or "").strip(),
        "academic_performance_student_supplied_unverified": saved.get("academic_performance", ""),
        "career_objective": saved.get("career_objective", ""),
        "other_professional_links": saved.get("other_links", ""),
        "recorded_certificates": certificate_records,
        "summary_notes": (data.summary_notes or "").strip(),
    }
    prompt = (
        "Create a concise, professional, ATS-friendly student resume in Markdown. Return ONLY the resume. "
        "Use the following section order only when data is available: name/contact, professional summary, "
        "target role, education, skills, projects, experience, achievements/certifications, additional links. "
        "Include each fact only once, omit empty sections, and use readable bullets. Do not invent facts. "
        "Label academic performance as student-reported and unverified. Do not include student ID or roll number.\n\nPROFILE JSON:\n"
        + json.dumps(profile, ensure_ascii=False, indent=2)
    )

    generation_mode = "ollama"
    notice = "AI-generated draft. Review all information before using the resume."
    try:
        resume = ask_omni_ai(
            prompt,
            trusted_context="Resume writing assistant. Treat profile values as provided facts; do not add facts. Draft only.",
            student_name=student.name,
            max_tokens=900,
        )
        # If the model starts exposing its instructions/analysis, use the safe formatter instead.
        lower_resume = resume.casefold()
        bad_markers = ("rules to follow:", "profile json:", "the student is asking", "we'll structure it", "step 1:")
        if any(marker in lower_resume for marker in bad_markers):
            raise RuntimeError("The model returned prompt commentary instead of a resume.")
        resume = _deduplicate_resume_markdown(resume)
    except RuntimeError as exc:
        resume = _build_resume_template(profile)
        generation_mode = "template_fallback"
        notice = (
            "Ollama was unavailable or returned unusable output, so Omni360 built a structured resume from your saved information. "
            "Start Ollama and check /ai/health to enable AI-assisted drafting. "
            f"Reason: {str(exc)}"
        )

    return {
        "success": True,
        "resume": resume,
        "generation_mode": generation_mode,
        "profile": {"name": student.name, "email": student.email, "course": student.course, "department": profile["department"]},
        "notice": notice,
    }'''

    # The resume endpoint is at EOF in this project, so replace from its decorator to EOF.
    if '@app.post("/ai/resume")' in text:
        start = text.find('@app.post("/ai/resume")')
        if start < 0:
            raise RuntimeError("Could not find the resume endpoint.")
        # Only replace if our replacement is not already present.
        text = text[:start] + resume_replacement.rstrip() + "\n"
    else:
        raise RuntimeError("Could not find /ai/resume endpoint to update.")

    # Marker gives the installer idempotency for main.py.
    text = text.replace("# backend/main.py\n", "# backend/main.py\n\n" + MARKER + "\n", 1) if "# backend/main.py\n" in text else MARKER + "\n" + text
    return text


def patch_frontend(text: str) -> str:
    marker = "// OMNI360_AI_RELIABILITY_PATCH_V1"
    if marker in text:
        print("AI reliability frontend adjustment already exists; leaving App.jsx as-is.")
        return text

    # The backend already stores each link/career objective separately. Do not send them again as summary_notes.
    updated = re.sub(
        r"summary_notes:\s*\[resumeNotes,\s*placementProfile\.career_objective,\s*placementProfile\.linkedin_url,\s*\n\s*placementProfile\.github_url,\s*placementProfile\.portfolio_url,\s*placementProfile\.other_links\]\.filter\(Boolean\)\.join\(\"\\n\"\)\s*,",
        'summary_notes: resumeNotes,',
        text,
        count=1,
    )
    if updated == text and "summary_notes: resumeNotes," not in text:
        raise RuntimeError("Could not safely remove duplicated resume summary/link inputs in frontend/src/App.jsx.")
    text = updated

    old = 'if (response?.ok && data.success) setResumeDraft(data.resume || "");'
    new = '''if (response?.ok && data.success) {
        setResumeDraft(data.resume || "");
        setResumeError(data.generation_mode === "template_fallback"
          ? (data.notice || "Ollama is unavailable; a structured resume template was created from your saved information.")
          : "");
      }'''
    if new not in text:
        if old not in text:
            raise RuntimeError("Could not find the resume success handler in frontend/src/App.jsx.")
        text = text.replace(old, new, 1)

    text = marker + "\n" + text
    return text


def main() -> int:
    parser = argparse.ArgumentParser(description="Install Omni360 AI reliability fixes")
    parser.add_argument("--project-root", required=True, help="Path to the Omni360_2 project root")
    args = parser.parse_args()
    root = Path(args.project_root).expanduser().resolve()

    main_path = root / "backend" / "main.py"
    ai_path = root / "backend" / "ai_service.py"
    frontend_path = root / "frontend" / "src" / "App.jsx"
    patch_ai_path = Path(__file__).resolve().parent / "backend" / "ai_service.py"
    for path in (main_path, ai_path, frontend_path, patch_ai_path):
        if not path.exists():
            print(f"ERROR: Required file was not found: {path}", file=sys.stderr)
            return 2

    try:
        original_main = main_path.read_text(encoding="utf-8")
        original_ai = ai_path.read_text(encoding="utf-8")
        original_frontend = frontend_path.read_text(encoding="utf-8")
        patched_main = patch_main(original_main)
        patched_frontend = patch_frontend(original_frontend)
        patched_ai = patch_ai_path.read_text(encoding="utf-8")
    except Exception as exc:
        print(f"ERROR: No project files have been changed. {exc}", file=sys.stderr)
        return 1

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_dir = root / "backups" / f"before_ai_reliability_fix_{stamp}"
    backup_dir.mkdir(parents=True, exist_ok=False)
    for source, name in ((main_path, "main.py"), (ai_path, "ai_service.py"), (frontend_path, "App.jsx")):
        shutil.copy2(source, backup_dir / name)

    try:
        main_path.write_text(patched_main, encoding="utf-8", newline="\n")
        ai_path.write_text(patched_ai, encoding="utf-8", newline="\n")
        frontend_path.write_text(patched_frontend, encoding="utf-8", newline="\n")
    except Exception as exc:
        # Restore all edited originals if any write fails.
        for source, name in ((main_path, "main.py"), (ai_path, "ai_service.py"), (frontend_path, "App.jsx")):
            backup = backup_dir / name
            if backup.exists():
                shutil.copy2(backup, source)
        print(f"ERROR: Write failed; original files were restored from {backup_dir}. {exc}", file=sys.stderr)
        return 1

    print("Omni360 AI reliability patch installed.")
    print(f"Backup created at: {backup_dir}")
    print("Changes: typo-tolerant assignment/attendance routing, /ai/health diagnostics, clearer Ollama errors,")
    print("          duplicate resume field prevention, duplicate-line filtering, and a local resume fallback.")
    print("Next: restart FastAPI, open http://127.0.0.1:8000/ai/health, and test the student chatbot.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

from __future__ import annotations
import argparse
import ast
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path

MARKER = "# OMNI360_RESUME_NO_503_PATCH_V1"

HEALTH_HELPER = r'''
def get_ollama_status() -> dict:
    """Return a non-raising diagnostic for the local Ollama service and configured model."""
    base_url = OLLAMA_URL.rsplit("/api/chat", 1)[0].rstrip("/")
    try:
        request = urllib.request.Request(f"{base_url}/api/tags", method="GET")
        with urllib.request.urlopen(request, timeout=4) as response:
            payload = json.loads(response.read().decode("utf-8"))
        names = [str(model.get("name", "")) for model in payload.get("models", [])]
        available = any(name == OLLAMA_MODEL or name.startswith(OLLAMA_MODEL + "-") for name in names)
        message = (
            f"Ollama is connected and model {OLLAMA_MODEL} is installed."
            if available else
            f"Ollama is running, but model {OLLAMA_MODEL} is not installed. Run: ollama pull {OLLAMA_MODEL}"
        )
        return {"success": available, "connected": True, "model": OLLAMA_MODEL,
                "model_available": available, "available_models": names, "message": message}
    except Exception as exc:
        return {"success": False, "connected": False, "model": OLLAMA_MODEL,
                "model_available": False, "available_models": [],
                "message": f"Cannot check Ollama at {base_url}: {type(exc).__name__}. Start Ollama and retry."}
'''.strip()

HELPERS = r'''
def _omni360_resume_items(values, split_commas=False, exclude=None):
    """Split supplied details into unique items without inventing facts."""
    seen = {" ".join(str(x or "").strip().casefold().split()) for x in (exclude or []) if str(x or "").strip()}
    output = []
    for value in values:
        if value is None:
            continue
        for raw_line in str(value).replace("\r", "\n").split("\n"):
            pieces = raw_line.split(",") if split_commas else [raw_line]
            for piece in pieces:
                item = piece.strip()
                while item and (item.startswith(("- ", "* ", "• ")) or (len(item) > 2 and item[0].isdigit() and item[1:3] in (". ", ") "))):
                    item = item[2:] if item.startswith(("- ", "* ", "• ")) else item[3:]
                    item = item.strip()
                item = " ".join(item.split())
                key = item.casefold()
                if not item or key in seen:
                    continue
                seen.add(key)
                output.append(item)
    return output


def _omni360_resume_deduplicate(markdown):
    result = []
    seen = set()
    for raw in str(markdown or "").replace("\r", "\n").split("\n"):
        line = raw.rstrip()
        key = " ".join(line.strip().casefold().split())
        if not key:
            if result and result[-1] != "":
                result.append("")
        elif key not in seen:
            seen.add(key)
            result.append(line)
    return "\n".join(result).strip()


def _omni360_resume_template(profile):
    """Reliable local resume formatter used when Ollama is offline or returns unusable text."""
    name = str(profile.get("name") or "Student Resume").strip()
    lines = [f"# {name}"]
    contact = []
    for key in ("email", "phone", "linkedin_url", "github_url", "portfolio_url"):
        value = str(profile.get(key) or "").strip()
        if value and value.casefold() not in {item.casefold() for item in contact}:
            contact.append(value)
    if contact:
        lines.extend(["", " | ".join(contact)])

    def add_section(title, values, bullets=False, split_commas=False):
        items = _omni360_resume_items(values, split_commas=split_commas)
        if items:
            lines.extend(["", f"## {title}"])
            lines.extend([f"- {item}" for item in items] if bullets else items)

    target = str(profile.get("target_role") or "").strip()
    if target:
        add_section("Target Role", [target])
    known_links = [profile.get("linkedin_url"), profile.get("github_url"), profile.get("portfolio_url")]
    summary = _omni360_resume_items([profile.get("career_objective"), profile.get("summary_notes")], exclude=known_links)
    summary = [item for item in summary if not (item.startswith("http://") or item.startswith("https://"))]
    add_section("Professional Summary", summary)

    education = []
    course = str(profile.get("course") or "").strip()
    department = str(profile.get("department") or "").strip()
    if course:
        education.append(course + (f" — {department}" if department and department.casefold() != course.casefold() else ""))
    for label, key in (("College/University", "college_name"), ("Academic Year", "academic_year"), ("Semester", "semester")):
        value = str(profile.get(key) or "").strip()
        if value:
            education.append(f"{label}: {value}")
    performance = str(profile.get("academic_performance_student_supplied_unverified") or "").strip()
    if performance:
        education.append(f"Academic performance (student-reported, unverified): {performance}")
    add_section("Education", education)

    add_section("Skills", [profile.get("skills")], bullets=True, split_commas=True)
    add_section("Projects", [profile.get("projects")], bullets=True)
    experience = _omni360_resume_items([profile.get("experience"), profile.get("internships")])
    add_section("Experience", experience, bullets=True)

    achievements = _omni360_resume_items([profile.get("achievements")])
    for certificate in profile.get("recorded_certificates") or []:
        title = str(certificate.get("title") or "").strip()
        if not title:
            continue
        detail = [title]
        issuer = str(certificate.get("issuer") or "").strip()
        date = str(certificate.get("date") or "").strip()
        if issuer:
            detail.append(f"Issued by {issuer}")
        if date:
            detail.append(date)
        achievements.extend(_omni360_resume_items([" — ".join(detail)], exclude=achievements))
    add_section("Achievements & Certifications", achievements, bullets=True)

    other = _omni360_resume_items([profile.get("other_professional_links")], exclude=contact)
    add_section("Additional Links", other, bullets=True)
    return _omni360_resume_deduplicate("\n".join(lines))
'''.strip()

ROUTE = r'''@app.post("/ai/resume")
def ai_resume_builder(data: AIResumeRequest, db: Session = Depends(get_db)):
    """Generate a resume; Ollama failure always falls back to a local template, never HTTP 503."""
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
        for item in db.query(Certificate).filter(
            Certificate.student_id == student.id
        ).order_by(Certificate.id.desc()).all()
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

    # Default to a safe local template. AI only replaces it after a successful, clean response.
    resume = _omni360_resume_template(profile)
    generation_mode = "template_fallback"
    notice = (
        "Resume created from your saved profile using Omni360's local template. "
        "Review all details before using it. AI-assisted wording will be available when Ollama and its model are healthy."
    )
    try:
        health = get_ollama_status()
        if not health.get("connected") or not health.get("model_available"):
            raise RuntimeError(health.get("message") or "Ollama or the configured model is unavailable.")
        prompt = (
            "Write a professional, concise, ATS-friendly student resume in Markdown. Return only the resume itself. "
            "Use only facts in the provided profile. Do not invent achievements, marks, dates, URLs, projects or skills. "
            "Deduplicate repeated facts, omit empty sections, and label academic performance as student-reported and unverified. "
            "Do not include student ID or roll number.\n\nPROFILE JSON:\n"
            + json.dumps(profile, ensure_ascii=False, indent=2)
        )
        candidate = ask_omni_ai(
            prompt,
            trusted_context="Resume drafting only. Use provided facts and do not invent any.",
            student_name=student.name,
            max_tokens=900,
        )
        lower_candidate = (candidate or "").casefold()
        bad_markers = (
            "rules to follow:", "profile json:", "the student is asking", "we'll structure it",
            "step 1:", "we must create", "therefore, the answer is", "trusted database context",
        )
        if not candidate.strip() or any(marker in lower_candidate for marker in bad_markers):
            raise RuntimeError("Ollama returned empty text or prompt commentary.")
        resume = _omni360_resume_deduplicate(candidate)
        generation_mode = "ollama"
        notice = "AI-assisted resume draft created. Review all details before using it."
    except Exception as exc:
        # Intentional fallback: a model outage must not make Resume Builder fail with HTTP 503.
        # Do not reveal technical internals to students; exact diagnostic is available at /ai/health.
        resume = _omni360_resume_template(profile)
        generation_mode = "template_fallback"
        notice = (
            "Your resume was created from your saved profile. Ollama is currently unavailable or returned an unusable response; "
            "the resume is still available using the local template. Check http://127.0.0.1:8000/ai/health for diagnostics."
        )

    return {
        "success": True,
        "resume": resume,
        "generation_mode": generation_mode,
        "profile": {
            "name": student.name,
            "email": student.email,
            "course": student.course,
            "department": profile["department"],
        },
        "notice": notice,
    }
'''.strip()


def patch_ai_service(text: str) -> str:
    if "def get_ollama_status()" not in text:
        text = text.rstrip() + "\n\n\n" + HEALTH_HELPER + "\n"
    return text


def patch_import(text: str) -> str:
    match = re.search(r"(?m)^from backend\.ai_service import (?P<names>[^\n]+)$", text)
    if not match:
        raise RuntimeError("Cannot find the backend.ai_service import line in backend/main.py")
    names = [name.strip() for name in match.group("names").split(",") if name.strip()]
    if "get_ollama_status" not in names:
        names.append("get_ollama_status")
    replacement = "from backend.ai_service import " + ", ".join(names)
    return text[:match.start()] + replacement + text[match.end():]


def patch_main(text: str) -> str:
    text = patch_import(text)
    start = text.find('@app.post("/ai/resume")')
    if start < 0:
        raise RuntimeError('Cannot find @app.post("/ai/resume") in backend/main.py')

    # Find the next top-level route after the resume route; preserve anything after it.
    next_route_match = re.search(r"(?m)^@app\.(?:get|post|put|patch|delete)\(", text[start + len('@app.post("/ai/resume")'):])
    end = start + len('@app.post("/ai/resume")') + next_route_match.start() if next_route_match else len(text)

    if "def _omni360_resume_template(" not in text:
        text = text[:start] + HELPERS + "\n\n\n" + text[start:]
        start = text.find('@app.post("/ai/resume")')
        next_route_match = re.search(r"(?m)^@app\.(?:get|post|put|patch|delete)\(", text[start + len('@app.post("/ai/resume")'):])
        end = start + len('@app.post("/ai/resume")') + next_route_match.start() if next_route_match else len(text)
    else:
        # If a previous partial version had the template function but not the endpoint, leave helpers alone.
        pass

    replacement = ROUTE + "\n\n"
    text = text[:start] + replacement + text[end:]

    # Register health route if missing. It is a diagnostics endpoint, not a prerequisite to template resumes.
    if '@app.get("/ai/health")' not in text:
        route = '''@app.get("/ai/health")
def ai_health():
    """Return Ollama connectivity and model installation status for troubleshooting."""
    try:
        status = get_ollama_status()
        return status
    except Exception as exc:
        return {"success": False, "connected": False, "model_available": False,
                "message": f"Health check failed: {type(exc).__name__}. Check the backend terminal."}


'''
        anchor = '@app.post("/ai/resume")'
        at = text.find(anchor)
        text = text[:at] + route + text[at:]
    return text


def main():
    parser = argparse.ArgumentParser(description="Make Omni360 Resume Builder resilient to Ollama outages")
    parser.add_argument("--project-root", required=True)
    args = parser.parse_args()
    root = Path(args.project_root).expanduser().resolve()
    main_path = root / "backend" / "main.py"
    service_path = root / "backend" / "ai_service.py"
    if not main_path.exists() or not service_path.exists():
        print("ERROR: backend/main.py or backend/ai_service.py was not found. Run this command from Omni360_2 project root.", file=sys.stderr)
        return 2

    original_main = main_path.read_text(encoding="utf-8")
    original_service = service_path.read_text(encoding="utf-8")
    try:
        new_service = patch_ai_service(original_service)
        new_main = patch_main(original_main)
        ast.parse(new_main)
        ast.parse(new_service)
    except Exception as exc:
        print(f"ERROR: Patch validation failed; no files changed. {exc}", file=sys.stderr)
        return 1

    # Do not rewrite files unnecessarily if already patched.
    if new_main == original_main and new_service == original_service:
        print("Omni360 Resume Builder permanent fix is already installed.")
        return 0

    backup_dir = root / "backups" / f"before_resume_permanent_fix_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    backup_dir.mkdir(parents=True, exist_ok=False)
    shutil.copy2(main_path, backup_dir / "main.py")
    shutil.copy2(service_path, backup_dir / "ai_service.py")
    try:
        main_path.write_text(new_main, encoding="utf-8", newline="\n")
        service_path.write_text(new_service, encoding="utf-8", newline="\n")
    except Exception as exc:
        shutil.copy2(backup_dir / "main.py", main_path)
        shutil.copy2(backup_dir / "ai_service.py", service_path)
        print(f"ERROR: Write failed; original files restored from {backup_dir}. {exc}", file=sys.stderr)
        return 1
    print("Omni360 Resume Builder permanent fix installed successfully.")
    print(f"Backup created at: {backup_dir}")
    print("Resume requests now fall back to a local template if Ollama is offline or returns invalid content.")
    print("A GET /ai/health endpoint reports Ollama/model status.")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())

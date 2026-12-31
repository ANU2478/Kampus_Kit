from __future__ import annotations

import re
import shutil
from pathlib import Path

ROOT = Path.cwd()
SCRIPT_DIR = Path(__file__).resolve().parent
APP = ROOT / "frontend" / "src" / "App.jsx"
MAIN = ROOT / "backend" / "main.py"
ACADEMIC = ROOT / "backend" / "academic_routes.py"
COMPONENT_DIR = ROOT / "frontend" / "src"
SOURCE_COMPONENT_DIR = SCRIPT_DIR / "frontend" / "src"

if not APP.is_file() or not MAIN.is_file() or not ACADEMIC.is_file():
    raise SystemExit(
        "Run this script from Omni360_2 project root. Expected files: "
        "frontend/src/App.jsx, backend/main.py and backend/academic_routes.py"
    )

app_text = APP.read_text(encoding="utf-8")
main_text = MAIN.read_text(encoding="utf-8")
academic_text = ACADEMIC.read_text(encoding="utf-8")

# Refuse to patch files if the target version does not contain the expected UI/API anchors.
required_app = [
    'import { useEffect, useMemo, useState } from "react";',
    'onClick={() => openAdminSection("reports")}',
    '{/* ========================================================\n              ADMIN USER MANAGEMENT',
    '{facultySection === "timetable" &&',
    '{facultySection === "assignments" &&',
]
for anchor in required_app:
    if anchor not in app_text:
        raise SystemExit(f"App.jsx doesn't contain the expected anchor: {anchor[:70]!r}. No files changed.")
if '@app.get("/faculty/{faculty_id}/timetable")' not in main_text or '@app.post("/faculty/{faculty_id}/timetable")' not in main_text:
    raise SystemExit("main.py doesn't contain the expected Faculty timetable endpoints. No files changed.")
if "def assert_timetable_coordinator" not in academic_text:
    raise SystemExit("academic_routes.py does not include the Stage 1 coordinator API. No files changed.")

# Preserve the very first backups even if someone accidentally reruns the installer.
for source, backup_name in (
    (APP, "App.jsx.before_stage2"),
    (MAIN, "main.py.before_stage2"),
    (ACADEMIC, "academic_routes.py.before_stage2"),
):
    backup = source.with_name(backup_name)
    if not backup.exists():
        shutil.copy2(source, backup)

# Add a reusable import for the new UI components.
if 'from "./AcademicStructureAdmin"' not in app_text:
    app_text = app_text.replace(
        'import { useEffect, useMemo, useState } from "react";\nimport "./App.css";',
        'import { useEffect, useMemo, useState } from "react";\n'
        'import "./App.css";\n'
        'import AcademicStructureAdmin from "./AcademicStructureAdmin";\n'
        'import FacultyTimetablePanel from "./FacultyTimetablePanel";',
        1,
    )

# Add an Admin navigation entry without removing any existing module.
if 'openAdminSection("academic")' not in app_text:
    marker = '<button className="module-button" type="button" onClick={() => openAdminSection("reports")}><span>📈</span><strong>Reports</strong><small>Analytics & insights</small></button>'
    app_text = app_text.replace(
        marker,
        '<button className="module-button" type="button" onClick={() => openAdminSection("academic")}><span>📚</span><strong>Academic Structure</strong><small>Departments, courses, subjects, rooms & timetable coordinator</small></button>\n              ' + marker,
        1,
    )

# Render the stand-alone Academic Structure manager as another Admin section.
if 'adminSection === "academic" && <AcademicStructureAdmin />' not in app_text:
    marker = '          {/* ========================================================\n              ADMIN USER MANAGEMENT'
    app_text = app_text.replace(
        marker,
        '          {adminSection === "academic" && <AcademicStructureAdmin />}\n\n' + marker,
        1,
    )

# Replace the old free-text timetable form with the catalog-driven manager.
if '<FacultyTimetablePanel faculty={facultyData} />' not in app_text:
    timetable_pattern = re.compile(
        r'\{facultySection === "timetable" && .*?(?=\{facultySection === "assignments" &&)',
        flags=re.DOTALL,
    )
    app_text, timetable_count = timetable_pattern.subn(
        '{facultySection === "timetable" && <FacultyTimetablePanel faculty={facultyData} />}\n          ',
        app_text,
        count=1,
    )
    if timetable_count != 1:
        raise SystemExit("Could not safely replace the Faculty timetable UI. No source files written.")

# Add helpers to the academic router. They resolve selected display names to IDs and validate
# the department/course/semester/subject/room against the central catalog.
if "def resolve_timetable_entry(" not in academic_text:
    helper_code = r'''

# ---------------------------------------------------------------------------
# Timetable validation helpers used by the legacy Timetable table endpoints.
# ---------------------------------------------------------------------------

def normalize_academic_name(value: Optional[str]) -> str:
    """Normalize case, whitespace and common singular/plural department spelling."""
    normalized = " ".join(str(value or "").strip().casefold().split())
    words = normalized.split(" ")
    if words:
        last = words[-1]
        # Keep acronyms/terms such as physics intact, but allow the existing
        # "Computer Application" and catalog "Computer Applications" variants to match.
        if last.endswith("s") and len(last) > 3 and not last.endswith(("ss", "ics")):
            words[-1] = last[:-1]
    return " ".join(words)


def normalize_semester_name(value: Optional[str]) -> str:
    """Normalize capitalization and repair common ordinal suffix typos like 1rd."""
    import re
    normalized = " ".join(str(value or "").strip().casefold().split())

    def fix_ordinal(match):
        number = int(match.group(1))
        if 10 <= number % 100 <= 20:
            suffix = "th"
        else:
            suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
        return f"{number}{suffix}"

    normalized = re.sub(r"\b(\d+)(?:st|nd|rd|th)\b", fix_ordinal, normalized)
    return normalized


def resolve_timetable_entry(
    db: Session,
    faculty_id: int,
    course_name: str,
    semester_name: str,
    subject_name: str,
    room_code: str,
) -> dict:
    """Validate a timetable request against the catalog and coordinator role."""
    coordinator = assert_timetable_coordinator(db, faculty_id)
    faculty_department_key = normalize_academic_name(coordinator.department)
    departments = db.query(AcademicDepartment).filter(AcademicDepartment.is_active.is_(True)).all()
    department = next((item for item in departments if normalize_academic_name(item.name) == faculty_department_key), None)
    if not department:
        raise HTTPException(status_code=404, detail="Your department is not configured in Academic Structure.")

    courses = db.query(AcademicCourse).filter(
        AcademicCourse.department_id == department.id,
        AcademicCourse.is_active.is_(True),
    ).all()
    course = next((item for item in courses if normalize_academic_name(item.name) == normalize_academic_name(course_name)), None)
    if not course:
        raise HTTPException(status_code=404, detail="Select a valid course from the Academic Structure.")

    semesters = db.query(AcademicSemester).filter(
        AcademicSemester.course_id == course.id,
        AcademicSemester.is_active.is_(True),
    ).all()
    semester = next((item for item in semesters if normalize_semester_name(item.name) == normalize_semester_name(semester_name)), None)
    if not semester:
        raise HTTPException(status_code=404, detail="Select a valid semester for the selected course.")

    subjects = db.query(AcademicSubject).filter(
        AcademicSubject.semester_id == semester.id,
        AcademicSubject.is_active.is_(True),
    ).all()
    subject = next((item for item in subjects if normalize_academic_name(item.name) == normalize_academic_name(subject_name)), None)
    if not subject:
        raise HTTPException(status_code=404, detail="Select a registered subject for the selected semester.")

    rooms = db.query(AcademicRoom).filter(AcademicRoom.is_active.is_(True)).all()
    room = next((item for item in rooms if item.room_code.strip().casefold() == str(room_code or "").strip().casefold()), None)
    if not room:
        raise HTTPException(status_code=404, detail="Select a room registered by Admin.")

    teacher = _faculty_or_404(db, subject.assigned_faculty_id) if subject.assigned_faculty_id else coordinator
    if normalize_academic_name(teacher.department) != faculty_department_key:
        raise HTTPException(status_code=400, detail="The subject's assigned teaching faculty must belong to this department.")

    return {
        "coordinator": coordinator,
        "department": department,
        "course": course,
        "semester": semester,
        "subject": subject,
        "room": room,
        "teacher": teacher,
    }
'''
    academic_text += helper_code

new_timetable_routes = r'''@app.get("/faculty/{faculty_id}/timetable")
def get_faculty_timetable(faculty_id: int, db: Session = Depends(get_db)):
    """Return the department timetable in read-only form to all Faculty in that department."""
    faculty = db.query(Faculty).filter(Faculty.id == faculty_id).first()
    if not faculty:
        return {"success": False, "message": "Faculty member not found."}

    from backend.academic_routes import normalize_academic_name, normalize_semester_name

    department_key = normalize_academic_name(faculty.department)
    department_students = []
    for student in db.query(Student).all():
        student_department = get_student_department(student.id) or ""
        if normalize_academic_name(student_department) == department_key:
            department_students.append(student)

    if not department_students:
        return {"success": True, "faculty_id": faculty.id, "timetable": []}

    student_by_id = {student.id: student for student in department_students}
    rows = db.query(Timetable).filter(Timetable.student_id.in_(list(student_by_id))).all()
    unique_records = {}
    for record in rows:
        student = student_by_id.get(record.student_id)
        if not student:
            continue
        key = (
            (student.course or "").strip().casefold(),
            normalize_semester_name(student.semester),
            (record.day or "").strip().casefold(),
            (record.subject or "").strip().casefold(),
            (record.start_time or "").strip(),
            (record.end_time or "").strip(),
            (record.room or "").strip().casefold(),
            (record.faculty or "").strip().casefold(),
        )
        if key not in unique_records:
            unique_records[key] = {
                "id": record.id,
                "course": student.course,
                "semester": student.semester,
                "day": record.day,
                "subject": record.subject,
                "start_time": record.start_time,
                "end_time": record.end_time,
                "room": record.room,
                "faculty": record.faculty,
            }

    records = sorted(unique_records.values(), key=lambda item: ((item["day"] or ""), (item["start_time"] or "")))
    return {"success": True, "faculty_id": faculty.id, "timetable": records}


@app.post("/faculty/{faculty_id}/timetable")
def create_faculty_timetable(
    faculty_id: int,
    timetable: FacultyTimetableCreate,
    db: Session = Depends(get_db)
):
    """Only the appointed coordinator can add catalog-validated timetable entries."""
    faculty = db.query(Faculty).filter(Faculty.id == faculty_id).first()
    if not faculty:
        return {"success": False, "message": "Faculty member not found."}

    from backend.academic_routes import normalize_academic_name, normalize_semester_name, resolve_timetable_entry
    academic = resolve_timetable_entry(
        db=db,
        faculty_id=faculty_id,
        course_name=timetable.course,
        semester_name=timetable.semester,
        subject_name=timetable.subject,
        room_code=timetable.room,
    )

    department_key = normalize_academic_name(academic["department"].name)
    course_key = normalize_academic_name(academic["course"].name)
    semester_key = normalize_semester_name(academic["semester"].name)
    students = []
    for student in db.query(Student).all():
        student_department = get_student_department(student.id) or ""
        if normalize_academic_name(student_department) != department_key:
            continue
        if normalize_academic_name(student.course) != course_key:
            continue
        if normalize_semester_name(student.semester) != semester_key:
            continue
        students.append(student)

    if not students:
        return {
            "success": False,
            "message": (
                f"No students match {academic['course'].name}, {academic['semester'].name}, "
                f"and department {academic['department'].name}. Check the Student records in Admin User Management."
            ),
        }

    created_records = []
    for student in students:
        new_record = Timetable(
            student_id=student.id,
            day=timetable.day,
            subject=academic["subject"].name,
            start_time=timetable.start_time,
            end_time=timetable.end_time,
            room=academic["room"].room_code,
            # Coordinator manages the schedule; the assigned subject teacher teaches it.
            faculty=academic["teacher"].name,
        )
        db.add(new_record)
        created_records.append(new_record)

    db.commit()
    return {
        "success": True,
        "message": "Timetable entry created successfully.",
        "students_updated": len(created_records),
        "course": academic["course"].name,
        "semester": academic["semester"].name,
        "subject": academic["subject"].name,
        "teaching_faculty": academic["teacher"].name,
        "room": academic["room"].room_code,
    }
'''

main_pattern = re.compile(
    r'@app.get\("/faculty/\{faculty_id\}/timetable"\).*?(?=\n\n@app.get\("/faculty/\{faculty_id\}/assignments"\))',
    flags=re.DOTALL,
)
main_text, routes_count = main_pattern.subn(new_timetable_routes.rstrip(), main_text, count=1)
if routes_count != 1:
    raise SystemExit("Could not safely replace the timetable API block. Backups exist; source files were not written.")

# Write all updated files only after all patch transformations succeeded.
# Copy the new components from the extracted patch package into the project.
for component_name in ("AcademicStructureAdmin.jsx", "FacultyTimetablePanel.jsx"):
    source_component = SOURCE_COMPONENT_DIR / component_name
    if not source_component.is_file():
        raise SystemExit(f"Patch package is missing {source_component}. No source files written.")

APP.write_text(app_text, encoding="utf-8")
MAIN.write_text(main_text, encoding="utf-8")
ACADEMIC.write_text(academic_text, encoding="utf-8")
for component_name in ("AcademicStructureAdmin.jsx", "FacultyTimetablePanel.jsx"):
    shutil.copy2(SOURCE_COMPONENT_DIR / component_name, COMPONENT_DIR / component_name)

print("Omni360 Academic Stage 2 applied successfully.")
print("Backups created: App.jsx.before_stage2, main.py.before_stage2, academic_routes.py.before_stage2")
print("New UI components: AcademicStructureAdmin.jsx and FacultyTimetablePanel.jsx")
print("Next: restart FastAPI, then run `npm run build` in the frontend folder.")

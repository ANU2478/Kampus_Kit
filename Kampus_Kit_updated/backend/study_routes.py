"""Omni360 syllabus library, delegated academic permissions, weekly tests and study assistant.

New tables only: existing campus records are not dropped or rewritten.
For the current local app, teacher/admin write operations re-verify credentials on each request.
Student endpoints follow the existing app's student_id request convention; replace this with
server-issued sessions/tokens before production deployment.
"""
from __future__ import annotations

import json
import re
import secrets
from datetime import datetime
from pathlib import Path
from typing import Optional, Literal

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from pydantic import BaseModel, Field
from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, Float
from sqlalchemy.orm import Session

from backend.database.database import Base, engine, get_db
from backend.models.student import Student
from backend.models.faculty import Faculty
from backend.models.admin import Admin
from backend.academic_routes import AcademicCourse, AcademicDepartment, AcademicSemester, AcademicSubject
from backend.directory_lifecycle_routes import is_account_active, verify_admin_credentials
from backend.ai_service import ask_omni_ai

router = APIRouter(prefix="/study", tags=["Personal Study Assistant"])
BASE_DIR = Path(__file__).resolve().parent
STUDY_UPLOAD_DIR = BASE_DIR / "uploads" / "study"
STUDY_UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
MAX_FILE_BYTES = 20 * 1024 * 1024
ALLOWED_EXTENSIONS = {".pdf", ".doc", ".docx", ".ppt", ".pptx", ".txt", ".md"}


class StudyContentPermission(Base):
    __tablename__ = "study_content_permissions"
    __table_args__ = (UniqueConstraint("faculty_id", "course_id", "semester_id", "subject_id", name="uq_study_permission_scope"),)
    id = Column(Integer, primary_key=True, index=True)
    faculty_id = Column(Integer, ForeignKey("faculty.id"), nullable=False, index=True)
    course_id = Column(Integer, ForeignKey("academic_courses.id"), nullable=False, index=True)
    semester_id = Column(Integer, ForeignKey("academic_semesters.id"), nullable=True, index=True)
    subject_id = Column(Integer, ForeignKey("academic_subjects.id"), nullable=True, index=True)
    can_manage_syllabus = Column(Boolean, nullable=False, default=True)
    can_manage_resources = Column(Boolean, nullable=False, default=True)
    can_manage_tests = Column(Boolean, nullable=False, default=True)
    can_view_results = Column(Boolean, nullable=False, default=True)
    is_active = Column(Boolean, nullable=False, default=True)
    granted_by_admin_id = Column(Integer, nullable=False)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)


class StudySyllabus(Base):
    __tablename__ = "study_syllabi"
    id = Column(Integer, primary_key=True, index=True)
    course_id = Column(Integer, ForeignKey("academic_courses.id"), nullable=False, index=True)
    semester_id = Column(Integer, ForeignKey("academic_semesters.id"), nullable=False, index=True)
    subject_id = Column(Integer, ForeignKey("academic_subjects.id"), nullable=False, index=True)
    title = Column(String(200), nullable=False)
    syllabus_text = Column(Text, nullable=False, default="")
    file_path = Column(String(500), nullable=True)
    status = Column(String(20), nullable=False, default="draft", index=True)
    version = Column(Integer, nullable=False, default=1)
    uploaded_by_role = Column(String(20), nullable=False)
    uploaded_by_id = Column(Integer, nullable=False)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)


class StudyResource(Base):
    __tablename__ = "study_resources"
    id = Column(Integer, primary_key=True, index=True)
    course_id = Column(Integer, ForeignKey("academic_courses.id"), nullable=False, index=True)
    semester_id = Column(Integer, ForeignKey("academic_semesters.id"), nullable=False, index=True)
    subject_id = Column(Integer, ForeignKey("academic_subjects.id"), nullable=False, index=True)
    resource_type = Column(String(40), nullable=False, index=True)  # previous_year_question, notes, reference
    title = Column(String(200), nullable=False)
    academic_year = Column(String(30), nullable=True, default="")
    exam_type = Column(String(80), nullable=True, default="")
    description = Column(Text, nullable=True, default="")
    file_path = Column(String(500), nullable=False)
    status = Column(String(20), nullable=False, default="draft", index=True)
    uploaded_by_role = Column(String(20), nullable=False)
    uploaded_by_id = Column(Integer, nullable=False)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class StudyQuestion(Base):
    __tablename__ = "study_questions"
    id = Column(Integer, primary_key=True, index=True)
    subject_id = Column(Integer, ForeignKey("academic_subjects.id"), nullable=False, index=True)
    topic = Column(String(200), nullable=False, index=True)
    prompt = Column(Text, nullable=False)
    question_type = Column(String(20), nullable=False, default="mcq")
    options_json = Column(Text, nullable=False, default="[]")
    correct_answer = Column(Text, nullable=False, default="")
    explanation = Column(Text, nullable=True, default="")
    difficulty = Column(String(20), nullable=False, default="medium")
    marks = Column(Integer, nullable=False, default=1)
    created_by_faculty_id = Column(Integer, nullable=False)
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class StudyWeeklyTest(Base):
    __tablename__ = "study_weekly_tests"
    id = Column(Integer, primary_key=True, index=True)
    course_id = Column(Integer, ForeignKey("academic_courses.id"), nullable=False, index=True)
    semester_id = Column(Integer, ForeignKey("academic_semesters.id"), nullable=False, index=True)
    subject_id = Column(Integer, ForeignKey("academic_subjects.id"), nullable=False, index=True)
    title = Column(String(200), nullable=False)
    description = Column(Text, nullable=True, default="")
    question_ids_json = Column(Text, nullable=False, default="[]")
    duration_minutes = Column(Integer, nullable=False, default=20)
    status = Column(String(20), nullable=False, default="draft", index=True)
    created_by_role = Column(String(20), nullable=False)
    created_by_id = Column(Integer, nullable=False)
    published_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class StudyTestAttempt(Base):
    __tablename__ = "study_test_attempts"
    id = Column(Integer, primary_key=True, index=True)
    test_id = Column(Integer, ForeignKey("study_weekly_tests.id"), nullable=False, index=True)
    student_id = Column(Integer, ForeignKey("students.id"), nullable=False, index=True)
    answers_json = Column(Text, nullable=False, default="{}")
    feedback_json = Column(Text, nullable=False, default="[]")
    score = Column(Float, nullable=False, default=0)
    total_marks = Column(Integer, nullable=False, default=0)
    pending_review = Column(Boolean, nullable=False, default=False)
    submitted_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class StudyActivity(Base):
    __tablename__ = "study_activities"
    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, ForeignKey("students.id"), nullable=False, index=True)
    subject_id = Column(Integer, ForeignKey("academic_subjects.id"), nullable=True, index=True)
    topic = Column(String(200), nullable=False, index=True)
    activity_type = Column(String(40), nullable=False, default="self_study")
    minutes_spent = Column(Integer, nullable=False, default=25)
    notes = Column(Text, nullable=True, default="")
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)


Base.metadata.create_all(bind=engine)


class PermissionGrant(BaseModel):
    admin_email: str = Field(min_length=3, max_length=255)
    admin_password: str = Field(min_length=1, max_length=200)
    faculty_id: int
    course_id: int
    semester_id: Optional[int] = None
    subject_id: Optional[int] = None
    can_manage_syllabus: bool = True
    can_manage_resources: bool = True
    can_manage_tests: bool = True
    can_view_results: bool = True
    is_active: bool = True


class PermissionDelete(BaseModel):
    admin_email: str
    admin_password: str


class ContentAction(BaseModel):
    actor_role: Literal["Admin", "Faculty"]
    actor_id: int
    actor_email: str
    actor_password: str


class QuestionCreate(BaseModel):
    topic: str = Field(min_length=1, max_length=200)
    prompt: str = Field(min_length=2, max_length=5000)
    question_type: Literal["mcq", "short", "descriptive"] = "mcq"
    options: list[str] = Field(default_factory=list, max_length=10)
    correct_answer: str = Field(default="", max_length=2000)
    explanation: str = Field(default="", max_length=3000)
    difficulty: Literal["easy", "medium", "hard"] = "medium"
    marks: int = Field(default=1, ge=1, le=100)


class TestCreate(BaseModel):
    actor_role: Literal["Admin", "Faculty"]
    actor_id: int
    actor_email: str = Field(min_length=3, max_length=255)
    actor_password: str = Field(min_length=1, max_length=200)
    course_id: int
    semester_id: int
    subject_id: int
    title: str = Field(min_length=2, max_length=200)
    description: str = Field(default="", max_length=2000)
    duration_minutes: int = Field(default=20, ge=5, le=240)
    status: Literal["draft", "published"] = "draft"
    questions: list[QuestionCreate] = Field(min_length=1, max_length=100)


class AskStudyQuestion(BaseModel):
    question: str = Field(min_length=2, max_length=2000)


class SubmitTest(BaseModel):
    answers: dict[str, str]


class GradeAttempt(BaseModel):
    actor_role: Literal["Admin", "Faculty"]
    actor_id: int
    actor_email: str
    actor_password: str
    grades: dict[str, dict]


class StudyActivityCreate(BaseModel):
    topic: str = Field(min_length=1, max_length=200)
    activity_type: Literal["read_syllabus", "practice", "video_lecture", "revision", "assignment", "other"] = "read_syllabus"
    minutes_spent: int = Field(default=25, ge=1, le=480)
    subject_id: Optional[int] = None
    notes: str = Field(default="", max_length=2000)


def _now() -> datetime:
    return datetime.utcnow()


def _json(value, fallback):
    try:
        return json.loads(value or "")
    except (TypeError, ValueError):
        return fallback


def _course_scope(db: Session, course_id: int, semester_id: int, subject_id: int):
    course = db.query(AcademicCourse).filter(AcademicCourse.id == course_id, AcademicCourse.is_active.is_(True)).first()
    semester = db.query(AcademicSemester).filter(AcademicSemester.id == semester_id, AcademicSemester.course_id == course_id, AcademicSemester.is_active.is_(True)).first()
    subject = db.query(AcademicSubject).filter(AcademicSubject.id == subject_id, AcademicSubject.semester_id == semester_id, AcademicSubject.is_active.is_(True)).first()
    if not course or not semester or not subject:
        raise HTTPException(status_code=400, detail="Select a valid course, semester and subject from Academic Structure.")
    return course, semester, subject


def _verify_actor(db: Session, role: str, actor_id: int, email: str, password: str):
    if role not in {"Admin", "Faculty"}:
        raise HTTPException(status_code=400, detail="Actor role must be Admin or Faculty.")
    if role == "Admin":
        admin = verify_admin_credentials(db, email, password)
        if actor_id and actor_id != admin.id:
            raise HTTPException(status_code=403, detail="Admin identity does not match the verified account.")
        return admin
    faculty = db.query(Faculty).filter(Faculty.id == actor_id, Faculty.email.ilike((email or "").strip())).first()
    if not faculty or not is_account_active(db, "Faculty", faculty.id):
        raise HTTPException(status_code=401, detail="Active teacher account not found.")
    from passlib.context import CryptContext
    context = CryptContext(schemes=["bcrypt"], deprecated="auto")
    stored = faculty.password_hash or ""
    valid = False
    try:
        if stored.startswith(("$2a$", "$2b$", "$2y$")):
            valid = context.verify(password, stored)
        else:
            import secrets as _secrets
            valid = _secrets.compare_digest(str(stored), str(password))
    except Exception:
        valid = False
    if not valid:
        raise HTTPException(status_code=401, detail="Teacher verification failed. Check your email and password.")
    return faculty


def _assert_permission(db: Session, faculty_id: int, course_id: int, semester_id: int, subject_id: int, capability: str):
    rows = db.query(StudyContentPermission).filter(
        StudyContentPermission.faculty_id == faculty_id,
        StudyContentPermission.course_id == course_id,
        StudyContentPermission.is_active.is_(True),
    ).all()
    for row in rows:
        if row.semester_id is not None and row.semester_id != semester_id:
            continue
        if row.subject_id is not None and row.subject_id != subject_id:
            continue
        if bool(getattr(row, capability, False)):
            return row
    raise HTTPException(status_code=403, detail="You are not authorized to manage this course/subject. Ask an Admin to grant the required Study Assistant permission.")


def _authorize_content(db: Session, role: str, actor_id: int, actor_email: str, actor_password: str, course_id: int, semester_id: int, subject_id: int, capability: str):
    actor = _verify_actor(db, role, actor_id, actor_email, actor_password)
    _course_scope(db, course_id, semester_id, subject_id)
    if role == "Faculty":
        _assert_permission(db, actor.id, course_id, semester_id, subject_id, capability)
    return actor


def _student_or_404(db: Session, student_id: int) -> Student:
    student = db.query(Student).filter(Student.id == student_id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found.")
    if not is_account_active(db, "Student", student.id):
        raise HTTPException(status_code=403, detail="This student account is inactive.")
    return student


def _student_course_ids(db: Session, student: Student) -> set[int]:
    value = (student.course or "").strip().casefold()
    if not value:
        return set()
    scored = []
    for course in db.query(AcademicCourse).filter(AcademicCourse.is_active.is_(True)).all():
        dept = db.query(AcademicDepartment).filter(AcademicDepartment.id == course.department_id).first()
        course_names = [course.name, course.code]
        dept_names = [dept.name if dept else "", dept.code if dept else ""]
        names = [x.strip().casefold() for x in course_names if x and x.strip()]
        depts = [x.strip().casefold() for x in dept_names if x and x.strip()]
        exact = [x for x in names + depts if value == x]
        if exact:
            score = 4
        elif any(x in value or value in x for x in depts):
            score = 3
        elif any(x in value or value in x for x in names):
            score = 1
        else:
            continue
        scored.append((score, course.id))
    if not scored:
        return set()
    best = max(score for score, _ in scored)
    return {course_id for score, course_id in scored if score == best}


def _student_semester_numbers(student: Student) -> set[int]:
    nums = re.findall(r"\d+", str(student.semester or ""))
    if nums:
        return {int(nums[0])}
    text = str(student.semester or "").strip().casefold()
    names = {"first": 1, "one": 1, "second": 2, "two": 2, "third": 3, "three": 3, "fourth": 4, "four": 4, "fifth": 5, "five": 5, "sixth": 6, "six": 6, "seventh": 7, "seven": 7, "eighth": 8, "eight": 8}
    return {v for k, v in names.items() if k in text}


def _student_subject_ids(db: Session, student: Student) -> set[int]:
    course_ids = _student_course_ids(db, student)
    semester_nums = _student_semester_numbers(student)
    if not course_ids or not semester_nums:
        return set()
    semesters = db.query(AcademicSemester).filter(AcademicSemester.course_id.in_(course_ids), AcademicSemester.number.in_(semester_nums), AcademicSemester.is_active.is_(True)).all()
    sem_ids = [s.id for s in semesters]
    return {s.id for s in db.query(AcademicSubject).filter(AcademicSubject.semester_id.in_(sem_ids), AcademicSubject.is_active.is_(True)).all()} if sem_ids else set()


def _subject_context(db: Session, subject_id: int) -> dict:
    subject = db.query(AcademicSubject).filter(AcademicSubject.id == subject_id).first()
    semester = db.query(AcademicSemester).filter(AcademicSemester.id == subject.semester_id).first() if subject else None
    course = db.query(AcademicCourse).filter(AcademicCourse.id == semester.course_id).first() if semester else None
    return {"subject": subject.name if subject else "", "subject_code": subject.code if subject else "", "semester": semester.number if semester else None, "course": course.name if course else "", "course_id": course.id if course else None, "semester_id": semester.id if semester else None}


def _permission_payload(db: Session, row: StudyContentPermission) -> dict:
    faculty = db.query(Faculty).filter(Faculty.id == row.faculty_id).first()
    course = db.query(AcademicCourse).filter(AcademicCourse.id == row.course_id).first()
    semester = db.query(AcademicSemester).filter(AcademicSemester.id == row.semester_id).first() if row.semester_id else None
    subject = db.query(AcademicSubject).filter(AcademicSubject.id == row.subject_id).first() if row.subject_id else None
    return {"id": row.id, "faculty_id": row.faculty_id, "faculty_name": faculty.name if faculty else "", "faculty_email": faculty.email if faculty else "", "course_id": row.course_id, "course_name": course.name if course else "", "semester_id": row.semester_id, "semester_name": semester.name if semester else "All semesters", "subject_id": row.subject_id, "subject_name": subject.name if subject else "All subjects", "can_manage_syllabus": row.can_manage_syllabus, "can_manage_resources": row.can_manage_resources, "can_manage_tests": row.can_manage_tests, "can_view_results": row.can_view_results, "is_active": row.is_active, "updated_at": row.updated_at.isoformat() if row.updated_at else None}


@router.get("/structure")
def study_structure(db: Session = Depends(get_db)):
    departments = db.query(AcademicDepartment).filter(AcademicDepartment.is_active.is_(True)).order_by(AcademicDepartment.name).all()
    result = []
    for dept in departments:
        courses = db.query(AcademicCourse).filter(AcademicCourse.department_id == dept.id, AcademicCourse.is_active.is_(True)).order_by(AcademicCourse.name).all()
        for course in courses:
            semesters = db.query(AcademicSemester).filter(AcademicSemester.course_id == course.id, AcademicSemester.is_active.is_(True)).order_by(AcademicSemester.number).all()
            for sem in semesters:
                subjects = db.query(AcademicSubject).filter(AcademicSubject.semester_id == sem.id, AcademicSubject.is_active.is_(True)).order_by(AcademicSubject.name).all()
                result.append({"department_id": dept.id, "department_name": dept.name, "course_id": course.id, "course_name": course.name, "course_code": course.code, "semester_id": sem.id, "semester_number": sem.number, "semester_name": sem.name, "subjects": [{"id": sub.id, "name": sub.name, "code": sub.code, "assigned_faculty_id": sub.assigned_faculty_id} for sub in subjects]})
    return {"success": True, "structure": result}


@router.post("/admin/permissions")
def grant_permission(data: PermissionGrant, db: Session = Depends(get_db)):
    admin = verify_admin_credentials(db, data.admin_email, data.admin_password)
    faculty = db.query(Faculty).filter(Faculty.id == data.faculty_id).first()
    if not faculty or not is_account_active(db, "Faculty", faculty.id):
        raise HTTPException(status_code=404, detail="Active teacher not found.")
    course = db.query(AcademicCourse).filter(AcademicCourse.id == data.course_id, AcademicCourse.is_active.is_(True)).first()
    if not course:
        raise HTTPException(status_code=404, detail="Course not found.")
    if data.semester_id is not None:
        sem = db.query(AcademicSemester).filter(AcademicSemester.id == data.semester_id, AcademicSemester.course_id == data.course_id).first()
        if not sem: raise HTTPException(status_code=400, detail="Semester does not belong to this course.")
    if data.subject_id is not None:
        sub = db.query(AcademicSubject).filter(AcademicSubject.id == data.subject_id).first()
        if not sub or (data.semester_id is not None and sub.semester_id != data.semester_id): raise HTTPException(status_code=400, detail="Subject does not match the selected semester.")
        if data.semester_id is None: raise HTTPException(status_code=400, detail="Choose a semester when assigning a specific subject.")
    row = db.query(StudyContentPermission).filter(StudyContentPermission.faculty_id == faculty.id, StudyContentPermission.course_id == course.id, StudyContentPermission.semester_id == data.semester_id, StudyContentPermission.subject_id == data.subject_id).first()
    values = {k: getattr(data, k) for k in ["can_manage_syllabus", "can_manage_resources", "can_manage_tests", "can_view_results", "is_active"]}
    if row:
        for k, v in values.items(): setattr(row, k, v)
        row.granted_by_admin_id = admin.id; row.updated_at = _now()
    else:
        row = StudyContentPermission(faculty_id=faculty.id, course_id=course.id, semester_id=data.semester_id, subject_id=data.subject_id, granted_by_admin_id=admin.id, **values)
        db.add(row)
    db.commit(); db.refresh(row)
    return {"success": True, "message": "Teacher permissions saved.", "permission": _permission_payload(db, row)}


@router.post("/admin/permissions/list")
def list_permissions(data: PermissionDelete, db: Session = Depends(get_db)):
    verify_admin_credentials(db, data.admin_email, data.admin_password)
    rows = db.query(StudyContentPermission).order_by(StudyContentPermission.updated_at.desc()).all()
    return {"success": True, "permissions": [_permission_payload(db, row) for row in rows]}


@router.delete("/admin/permissions/{permission_id}")
def revoke_permission(permission_id: int, data: PermissionDelete, db: Session = Depends(get_db)):
    verify_admin_credentials(db, data.admin_email, data.admin_password)
    row = db.query(StudyContentPermission).filter(StudyContentPermission.id == permission_id).first()
    if not row: raise HTTPException(status_code=404, detail="Permission not found.")
    row.is_active = False; row.updated_at = _now(); db.commit()
    return {"success": True, "message": "Teacher permission revoked. New management requests will be denied."}


@router.get("/faculty/{faculty_id}/permissions")
def faculty_permissions(faculty_id: int, db: Session = Depends(get_db)):
    if not db.query(Faculty).filter(Faculty.id == faculty_id).first(): raise HTTPException(status_code=404, detail="Teacher not found.")
    rows = db.query(StudyContentPermission).filter(StudyContentPermission.faculty_id == faculty_id, StudyContentPermission.is_active.is_(True)).all()
    return {"success": True, "permissions": [_permission_payload(db, row) for row in rows]}


async def _save_upload(upload: UploadFile) -> str:
    suffix = Path(upload.filename or "").suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=400, detail="Allowed file types: PDF, DOC/DOCX, PPT/PPTX, TXT and MD.")
    content = await upload.read(MAX_FILE_BYTES + 1)
    if not content: raise HTTPException(status_code=400, detail="The uploaded file is empty.")
    if len(content) > MAX_FILE_BYTES: raise HTTPException(status_code=413, detail="File is too large. Maximum size is 20 MB.")
    name = f"{datetime.utcnow():%Y%m%d%H%M%S}_{secrets.token_hex(8)}{suffix}"
    target = STUDY_UPLOAD_DIR / name
    target.write_bytes(content)
    return f"uploads/study/{name}"


@router.post("/syllabi")
async def upload_syllabus(actor_role: str = Form(...), actor_id: int = Form(...), actor_email: str = Form(...), actor_password: str = Form(...), course_id: int = Form(...), semester_id: int = Form(...), subject_id: int = Form(...), title: str = Form(...), syllabus_text: str = Form(""), status: str = Form("published"), upload: Optional[UploadFile] = File(None), db: Session = Depends(get_db)):
    if status not in {"draft", "published"}: raise HTTPException(status_code=400, detail="Status must be draft or published.")
    if len(title.strip()) < 2: raise HTTPException(status_code=400, detail="Enter a syllabus title.")
    actor = _authorize_content(db, actor_role, actor_id, actor_email, actor_password, course_id, semester_id, subject_id, "can_manage_syllabus")
    file_path = await _save_upload(upload) if upload else None
    if not file_path and not syllabus_text.strip(): raise HTTPException(status_code=400, detail="Upload a syllabus file or enter syllabus text/topics.")
    previous = db.query(StudySyllabus).filter(StudySyllabus.subject_id == subject_id).order_by(StudySyllabus.version.desc()).first()
    row = StudySyllabus(course_id=course_id, semester_id=semester_id, subject_id=subject_id, title=title.strip(), syllabus_text=syllabus_text.strip(), file_path=file_path, status=status, version=(previous.version + 1 if previous else 1), uploaded_by_role=actor_role, uploaded_by_id=actor.id)
    db.add(row); db.commit(); db.refresh(row)
    return {"success": True, "message": "Syllabus saved.", "syllabus": _syllabus_payload(db, row)}


def _syllabus_payload(db: Session, row: StudySyllabus):
    ctx = _subject_context(db, row.subject_id)
    return {"id": row.id, "subject_id": row.subject_id, **ctx, "title": row.title, "syllabus_text": row.syllabus_text, "file_path": row.file_path, "status": row.status, "version": row.version, "uploaded_by_role": row.uploaded_by_role, "created_at": row.created_at.isoformat() if row.created_at else None}


def _resource_payload(db: Session, row: StudyResource):
    return {"id": row.id, "subject_id": row.subject_id, **_subject_context(db, row.subject_id), "resource_type": row.resource_type, "title": row.title, "academic_year": row.academic_year, "exam_type": row.exam_type, "description": row.description, "file_path": row.file_path, "status": row.status, "created_at": row.created_at.isoformat() if row.created_at else None}


@router.post("/resources")
async def upload_resource(actor_role: str = Form(...), actor_id: int = Form(...), actor_email: str = Form(...), actor_password: str = Form(...), course_id: int = Form(...), semester_id: int = Form(...), subject_id: int = Form(...), resource_type: str = Form(...), title: str = Form(...), academic_year: str = Form(""), exam_type: str = Form(""), description: str = Form(""), status: str = Form("published"), upload: UploadFile = File(...), db: Session = Depends(get_db)):
    if resource_type not in {"previous_year_question", "notes", "reference", "assignment_resource"}: raise HTTPException(status_code=400, detail="Unsupported resource type.")
    if status not in {"draft", "published"}: raise HTTPException(status_code=400, detail="Status must be draft or published.")
    actor = _authorize_content(db, actor_role, actor_id, actor_email, actor_password, course_id, semester_id, subject_id, "can_manage_resources")
    path = await _save_upload(upload)
    row = StudyResource(course_id=course_id, semester_id=semester_id, subject_id=subject_id, resource_type=resource_type, title=title.strip(), academic_year=academic_year.strip(), exam_type=exam_type.strip(), description=description.strip(), file_path=path, status=status, uploaded_by_role=actor_role, uploaded_by_id=actor.id)
    db.add(row); db.commit(); db.refresh(row)
    return {"success": True, "message": "Resource uploaded.", "resource": _resource_payload(db, row)}


@router.get("/faculty/{faculty_id}/content")
def faculty_content(faculty_id: int, db: Session = Depends(get_db)):
    if not db.query(Faculty).filter(Faculty.id == faculty_id).first(): raise HTTPException(status_code=404, detail="Teacher not found.")
    permissions = db.query(StudyContentPermission).filter(StudyContentPermission.faculty_id == faculty_id, StudyContentPermission.is_active.is_(True)).all()
    allowed = {(p.course_id, p.semester_id, p.subject_id) for p in permissions}
    syllabi, resources, tests = [], [], []
    for row in db.query(StudySyllabus).order_by(StudySyllabus.created_at.desc()).all():
        if any(row.course_id == c and (s is None or s == row.semester_id) and (sub is None or sub == row.subject_id) for c,s,sub in allowed): syllabi.append(_syllabus_payload(db,row))
    for row in db.query(StudyResource).order_by(StudyResource.created_at.desc()).all():
        if any(row.course_id == c and (s is None or s == row.semester_id) and (sub is None or sub == row.subject_id) for c,s,sub in allowed): resources.append(_resource_payload(db,row))
    for row in db.query(StudyWeeklyTest).order_by(StudyWeeklyTest.created_at.desc()).all():
        if any(row.course_id == c and (s is None or s == row.semester_id) and (sub is None or sub == row.subject_id) for c,s,sub in allowed): tests.append(_test_payload(db,row,False))
    return {"success": True, "syllabi": syllabi, "resources": resources, "tests": tests}


@router.post("/syllabi/{syllabus_id}/archive")
def delete_syllabus(syllabus_id: int, data: ContentAction, db: Session = Depends(get_db)):
    row = db.query(StudySyllabus).filter(StudySyllabus.id == syllabus_id).first()
    if not row: raise HTTPException(status_code=404, detail="Syllabus not found.")
    _authorize_content(db, data.actor_role, data.actor_id, data.actor_email, data.actor_password, row.course_id, row.semester_id, row.subject_id, "can_manage_syllabus")
    row.status = "archived"; db.commit()
    return {"success": True, "message": "Syllabus archived; the uploaded file is retained for audit/history."}


@router.post("/resources/{resource_id}/archive")
def delete_resource(resource_id: int, data: ContentAction, db: Session = Depends(get_db)):
    row = db.query(StudyResource).filter(StudyResource.id == resource_id).first()
    if not row: raise HTTPException(status_code=404, detail="Resource not found.")
    _authorize_content(db, data.actor_role, data.actor_id, data.actor_email, data.actor_password, row.course_id, row.semester_id, row.subject_id, "can_manage_resources")
    row.status = "archived"; db.commit()
    return {"success": True, "message": "Resource archived; the uploaded file is retained for audit/history."}


@router.post("/tests")
def create_weekly_test(data: TestCreate, db: Session = Depends(get_db)):
    actor = _authorize_content(db, data.actor_role, data.actor_id, data.actor_email, data.actor_password, data.course_id, data.semester_id, data.subject_id, "can_manage_tests")
    question_ids = []
    for q in data.questions:
        if q.question_type == "mcq" and (len(q.options) < 2 or not q.correct_answer.strip()):
            raise HTTPException(status_code=400, detail="Every MCQ needs at least two options and a correct answer.")
        if q.question_type == "mcq" and q.correct_answer.strip() not in [option.strip() for option in q.options]:
            raise HTTPException(status_code=400, detail="For each MCQ, correct_answer must exactly match one of its options.")
        row = StudyQuestion(subject_id=data.subject_id, topic=q.topic.strip(), prompt=q.prompt.strip(), question_type=q.question_type, options_json=json.dumps(q.options), correct_answer=q.correct_answer.strip(), explanation=q.explanation.strip(), difficulty=q.difficulty, marks=q.marks, created_by_faculty_id=actor.id if data.actor_role == "Faculty" else 0)
        db.add(row); db.flush(); question_ids.append(row.id)
    test = StudyWeeklyTest(course_id=data.course_id, semester_id=data.semester_id, subject_id=data.subject_id, title=data.title.strip(), description=data.description.strip(), question_ids_json=json.dumps(question_ids), duration_minutes=data.duration_minutes, status=data.status, created_by_role=data.actor_role, created_by_id=actor.id, published_at=_now() if data.status == "published" else None)
    db.add(test); db.commit(); db.refresh(test)
    return {"success": True, "message": "Weekly test created." if test.status == "draft" else "Weekly test published.", "test": _test_payload(db, test, include_answers=False)}


def _test_payload(db: Session, test: StudyWeeklyTest, include_answers: bool):
    ids = _json(test.question_ids_json, [])
    questions = db.query(StudyQuestion).filter(StudyQuestion.id.in_(ids), StudyQuestion.is_active.is_(True)).all() if ids else []
    by_id = {q.id:q for q in questions}
    payload = []
    for qid in ids:
        q = by_id.get(qid)
        if not q: continue
        item = {"id": q.id, "topic": q.topic, "prompt": q.prompt, "question_type": q.question_type, "options": _json(q.options_json, []), "difficulty": q.difficulty, "marks": q.marks, "explanation": q.explanation if include_answers else ""}
        if include_answers: item["correct_answer"] = q.correct_answer
        payload.append(item)
    return {"id": test.id, **_subject_context(db, test.subject_id), "title": test.title, "description": test.description, "duration_minutes": test.duration_minutes, "status": test.status, "questions": payload, "created_at": test.created_at.isoformat() if test.created_at else None}


@router.post("/admin/content")
def list_all_study_content(data: PermissionDelete, db: Session = Depends(get_db)):
    verify_admin_credentials(db, data.admin_email, data.admin_password)
    syllabi = db.query(StudySyllabus).order_by(StudySyllabus.created_at.desc()).all()
    resources = db.query(StudyResource).order_by(StudyResource.created_at.desc()).all()
    tests = db.query(StudyWeeklyTest).order_by(StudyWeeklyTest.created_at.desc()).all()
    return {"success": True, "syllabi": [_syllabus_payload(db, row) for row in syllabi], "resources": [_resource_payload(db, row) for row in resources], "tests": [_test_payload(db, row, False) for row in tests]}


@router.post("/tests/{test_id}/archive")
def archive_test(test_id: int, data: ContentAction, db: Session = Depends(get_db)):
    test = db.query(StudyWeeklyTest).filter(StudyWeeklyTest.id == test_id).first()
    if not test:
        raise HTTPException(status_code=404, detail="Test not found.")
    _authorize_content(db, data.actor_role, data.actor_id, data.actor_email, data.actor_password, test.course_id, test.semester_id, test.subject_id, "can_manage_tests")
    test.status = "archived"
    db.commit()
    return {"success": True, "message": "Test archived. Previous attempts are retained for history."}


@router.get("/students/{student_id}/overview")
def student_study_overview(student_id: int, db: Session = Depends(get_db)):
    student = _student_or_404(db, student_id)
    subject_ids = _student_subject_ids(db, student)
    if not subject_ids:
        return {"success": True, "course_match": False, "message": "Your registered course/semester could not be matched to Academic Structure. Ask Admin to align the course and semester names.", "syllabi": [], "resources": [], "tests": [], "attempts": [], "mastery": []}
    syllabi = db.query(StudySyllabus).filter(StudySyllabus.subject_id.in_(subject_ids), StudySyllabus.status == "published").order_by(StudySyllabus.subject_id, StudySyllabus.version.desc()).all()
    resources = db.query(StudyResource).filter(StudyResource.subject_id.in_(subject_ids), StudyResource.status == "published").order_by(StudyResource.created_at.desc()).all()
    tests = db.query(StudyWeeklyTest).filter(StudyWeeklyTest.subject_id.in_(subject_ids), StudyWeeklyTest.status == "published").order_by(StudyWeeklyTest.created_at.desc()).all()
    attempts = db.query(StudyTestAttempt).filter(StudyTestAttempt.student_id == student_id).order_by(StudyTestAttempt.submitted_at.desc()).all()
    attempts_data = []
    for a in attempts:
        t = db.query(StudyWeeklyTest).filter(StudyWeeklyTest.id == a.test_id).first()
        if t and t.subject_id in subject_ids:
            attempts_data.append({"id": a.id, "test_id": a.test_id, "test_title": t.title, "score": a.score, "total_marks": a.total_marks, "pending_review": a.pending_review, "submitted_at": a.submitted_at.isoformat()})
    mastery = _mastery_from_attempts(db, attempts, subject_ids)
    activities = db.query(StudyActivity).filter(StudyActivity.student_id == student_id).order_by(StudyActivity.created_at.desc()).limit(50).all()
    activity_data = [{"id": a.id, "topic": a.topic, "activity_type": a.activity_type, "minutes_spent": a.minutes_spent, "notes": a.notes, "subject": _subject_context(db, a.subject_id).get("subject", "") if a.subject_id else "", "created_at": a.created_at.isoformat() if a.created_at else None} for a in activities]
    topic_minutes = {}
    for a in activities:
        topic_minutes[a.topic] = topic_minutes.get(a.topic, 0) + a.minutes_spent
    study_time = [{"topic": topic, "minutes": minutes} for topic, minutes in sorted(topic_minutes.items(), key=lambda pair: pair[1], reverse=True)]
    return {"success": True, "course_match": True, "student": {"name": student.name, "course": student.course, "semester": student.semester}, "syllabi": [_syllabus_payload(db,x) for x in syllabi], "resources": [_resource_payload(db,x) for x in resources], "tests": [_test_payload(db,x,False) for x in tests], "attempts": attempts_data, "mastery": mastery, "activities": activity_data, "study_time_by_topic": study_time}


def _mastery_from_attempts(db: Session, attempts: list[StudyTestAttempt], subject_ids: set[int]):
    stats = {}
    for attempt in attempts:
        test = db.query(StudyWeeklyTest).filter(StudyWeeklyTest.id == attempt.test_id).first()
        if not test or test.subject_id not in subject_ids: continue
        feedback = _json(attempt.feedback_json, [])
        for item in feedback:
            topic = item.get("topic") or "Uncategorized"
            rec = stats.setdefault(topic, {"topic": topic, "correct": 0, "questions": 0, "earned_marks": 0, "possible_marks": 0})
            rec["questions"] += 1; rec["correct"] += 1 if item.get("is_correct") else 0
            rec["earned_marks"] += float(item.get("earned_marks", 0)); rec["possible_marks"] += float(item.get("marks", 0))
    result = []
    for item in stats.values():
        item["accuracy_percent"] = round(100 * item["earned_marks"] / item["possible_marks"], 1) if item["possible_marks"] else 0
        item["evidence_count"] = item["questions"]
        item["level"] = "Strong" if item["accuracy_percent"] >= 80 and item["questions"] >= 3 else "Developing" if item["accuracy_percent"] >= 55 else "Needs revision"
        result.append(item)
    return sorted(result, key=lambda x: (x["accuracy_percent"], x["topic"]))


@router.post("/students/{student_id}/activities")
def log_study_activity(student_id: int, data: StudyActivityCreate, db: Session = Depends(get_db)):
    student = _student_or_404(db, student_id)
    subject_id = data.subject_id
    allowed_subjects = _student_subject_ids(db, student)
    if subject_id is not None and subject_id not in allowed_subjects:
        raise HTTPException(status_code=403, detail="Choose a subject from your registered course and semester.")
    row = StudyActivity(student_id=student.id, subject_id=subject_id, topic=data.topic.strip(), activity_type=data.activity_type, minutes_spent=data.minutes_spent, notes=data.notes.strip())
    db.add(row); db.commit(); db.refresh(row)
    return {"success": True, "message": "Study session saved.", "activity": {"id": row.id, "topic": row.topic, "activity_type": row.activity_type, "minutes_spent": row.minutes_spent, "created_at": row.created_at.isoformat()}}


@router.get("/students/{student_id}/tests/{test_id}")
def get_test_for_student(student_id: int, test_id: int, db: Session = Depends(get_db)):
    student = _student_or_404(db, student_id)
    test = db.query(StudyWeeklyTest).filter(StudyWeeklyTest.id == test_id, StudyWeeklyTest.status == "published").first()
    if not test: raise HTTPException(status_code=404, detail="Published test not found.")
    if test.subject_id not in _student_subject_ids(db, student): raise HTTPException(status_code=403, detail="This test is not part of your registered course and semester.")
    previous = db.query(StudyTestAttempt).filter(StudyTestAttempt.test_id == test_id, StudyTestAttempt.student_id == student_id).first()
    if previous: raise HTTPException(status_code=409, detail="You have already submitted this test. Repeated attempts are disabled for this test.")
    return {"success": True, "test": _test_payload(db, test, False)}


@router.post("/students/{student_id}/tests/{test_id}/submit")
def submit_test(student_id: int, test_id: int, data: SubmitTest, db: Session = Depends(get_db)):
    student = _student_or_404(db, student_id)
    test = db.query(StudyWeeklyTest).filter(StudyWeeklyTest.id == test_id, StudyWeeklyTest.status == "published").first()
    if not test: raise HTTPException(status_code=404, detail="Published test not found.")
    if test.subject_id not in _student_subject_ids(db, student): raise HTTPException(status_code=403, detail="This test is not part of your registered course and semester.")
    if db.query(StudyTestAttempt).filter(StudyTestAttempt.test_id == test_id, StudyTestAttempt.student_id == student_id).first(): raise HTTPException(status_code=409, detail="This test has already been submitted.")
    ids = _json(test.question_ids_json, [])
    qs = db.query(StudyQuestion).filter(StudyQuestion.id.in_(ids), StudyQuestion.is_active.is_(True)).all() if ids else []
    by_id = {q.id:q for q in qs}; score = 0; total = 0; pending = False; feedback = []; normalized_answers = {}
    for qid in ids:
        q = by_id.get(qid)
        if not q: continue
        answer = str(data.answers.get(str(qid), "")).strip(); normalized_answers[str(qid)] = answer
        total += q.marks
        correct = False; earned = 0; comment = ""
        if q.question_type in {"mcq", "short"}:
            correct = answer.casefold() == q.correct_answer.strip().casefold()
            earned = q.marks if correct else 0
            score += earned
            comment = q.explanation or ("Correct." if correct else "Review this topic and try a similar question.")
        else:
            pending = True
            comment = "Your descriptive answer is saved for teacher review."
        feedback.append({"question_id": q.id, "topic": q.topic, "prompt": q.prompt, "question_type": q.question_type, "is_correct": correct, "earned_marks": earned, "marks": q.marks, "feedback": comment})
    attempt = StudyTestAttempt(test_id=test_id, student_id=student_id, answers_json=json.dumps(normalized_answers), feedback_json=json.dumps(feedback), score=score, total_marks=total, pending_review=pending)
    db.add(attempt); db.commit(); db.refresh(attempt)
    return {"success": True, "message": "Test submitted. Descriptive answers will be marked pending teacher review." if pending else "Test submitted and auto-graded.", "result": {"attempt_id": attempt.id, "score": score, "total_marks": total, "pending_review": pending, "feedback": feedback}}


@router.post("/results")
def list_study_results(data: GradeAttempt, course_id: int, semester_id: int, subject_id: int, db: Session = Depends(get_db)):
    actor = _authorize_content(db, data.actor_role, data.actor_id, data.actor_email, data.actor_password, course_id, semester_id, subject_id, "can_view_results")
    tests = db.query(StudyWeeklyTest).filter(StudyWeeklyTest.subject_id == subject_id).all()
    test_map = {t.id: t for t in tests}
    attempts = db.query(StudyTestAttempt).filter(StudyTestAttempt.test_id.in_(list(test_map) or [-1])).order_by(StudyTestAttempt.submitted_at.desc()).all()
    records = []
    for attempt in attempts:
        student = db.query(Student).filter(Student.id == attempt.student_id).first()
        records.append({"id": attempt.id, "test_id": attempt.test_id, "test_title": test_map[attempt.test_id].title, "student_id": attempt.student_id, "student_name": student.name if student else "Unknown", "roll_number": student.roll_number if student else "", "score": attempt.score, "total_marks": attempt.total_marks, "pending_review": attempt.pending_review, "answers": _json(attempt.answers_json, {}), "feedback": _json(attempt.feedback_json, []), "submitted_at": attempt.submitted_at.isoformat() if attempt.submitted_at else None})
    return {"success": True, "results": records}


@router.post("/attempts/{attempt_id}/grade")
def grade_study_attempt(attempt_id: int, data: GradeAttempt, db: Session = Depends(get_db)):
    attempt = db.query(StudyTestAttempt).filter(StudyTestAttempt.id == attempt_id).first()
    if not attempt: raise HTTPException(status_code=404, detail="Test attempt not found.")
    test = db.query(StudyWeeklyTest).filter(StudyWeeklyTest.id == attempt.test_id).first()
    if not test: raise HTTPException(status_code=404, detail="Associated test not found.")
    _authorize_content(db, data.actor_role, data.actor_id, data.actor_email, data.actor_password, test.course_id, test.semester_id, test.subject_id, "can_view_results")
    feedback = _json(attempt.feedback_json, [])
    allowed = {str(item.get("question_id")): item for item in feedback if item.get("question_type") == "descriptive"}
    for qid, grade in data.grades.items():
        item = allowed.get(str(qid))
        if not item: raise HTTPException(status_code=400, detail=f"Question {qid} is not a descriptive question in this attempt.")
        marks = grade.get("marks", 0)
        try: marks = float(marks)
        except (TypeError, ValueError): raise HTTPException(status_code=400, detail=f"Invalid marks for question {qid}.")
        if marks < 0 or marks > float(item.get("marks", 0)): raise HTTPException(status_code=400, detail=f"Marks for question {qid} must be between 0 and {item.get('marks', 0)}.")
        item["earned_marks"] = marks
        item["is_correct"] = marks >= float(item.get("marks", 0))
        item["feedback"] = str(grade.get("feedback", "Reviewed by teacher"))[:2000]
        item["reviewed_by_role"] = data.actor_role
        item["reviewed_by_id"] = actor.id if (actor := _verify_actor(db, data.actor_role, data.actor_id, data.actor_email, data.actor_password)) else data.actor_id
    attempt.score = sum(float(item.get("earned_marks", 0)) for item in feedback)
    attempt.feedback_json = json.dumps(feedback)
    attempt.pending_review = any(item.get("question_type") == "descriptive" and not item.get("reviewed_by_id") for item in feedback)
    db.commit()
    return {"success": True, "message": "Descriptive answers graded and result updated.", "score": attempt.score, "total_marks": attempt.total_marks, "pending_review": attempt.pending_review}


@router.post("/students/{student_id}/ask")
def ask_study_assistant(student_id: int, data: AskStudyQuestion, db: Session = Depends(get_db)):
    student = _student_or_404(db, student_id)
    subject_ids = _student_subject_ids(db, student)
    if not subject_ids:
        raise HTTPException(status_code=422, detail="Your registered course/semester could not be matched to Academic Structure yet.")
    syllabi = db.query(StudySyllabus).filter(StudySyllabus.subject_id.in_(subject_ids), StudySyllabus.status == "published").all()
    attempts = db.query(StudyTestAttempt).filter(StudyTestAttempt.student_id == student_id).order_by(StudyTestAttempt.submitted_at.desc()).limit(30).all()
    mastery = _mastery_from_attempts(db, attempts, subject_ids)
    syllabus_context = []
    for s in syllabi:
        ctx = _subject_context(db, s.subject_id)
        syllabus_context.append(f"{ctx['subject']} (Semester {ctx['semester']}): {s.title}. Topics: {s.syllabus_text[:3500]}")
    context = "STUDENT PROFILE: " + json.dumps({"course": student.course, "semester": student.semester}, ensure_ascii=False)
    context += "\nPUBLISHED SYLLABUS:\n" + ("\n".join(syllabus_context) if syllabus_context else "No published syllabus text available; do not invent syllabus topics.")
    context += "\nASSESSED TOPIC EVIDENCE:\n" + json.dumps(mastery, ensure_ascii=False)
    activities = db.query(StudyActivity).filter(StudyActivity.student_id == student_id).order_by(StudyActivity.created_at.desc()).limit(30).all()
    activity_context = [{"topic": a.topic, "activity_type": a.activity_type, "minutes_spent": a.minutes_spent, "notes": a.notes, "created_at": a.created_at.isoformat() if a.created_at else None} for a in activities]
    context += "\nSTUDENT-LOGGED STUDY ACTIVITY (self-reported, not independently verified):\n" + json.dumps(activity_context, ensure_ascii=False)
    prompt = ("Act as a supportive personal study coach. Answer the student's question using the published syllabus and assessed topic evidence. "
              "Give concrete next steps, explain why a topic is recommended, and clearly say when evidence is limited. Do not claim to know topics that are absent from the syllabus. "
              "If asked for a study plan, give a manageable ordered plan. Student question: " + data.question.strip())
    try:
        answer = ask_omni_ai(prompt, trusted_context=context, student_name=student.name, max_tokens=500)
        if not answer.strip(): raise RuntimeError("Empty AI answer")
        source = "ollama"
    except Exception:
        weak = [m["topic"] for m in mastery if m["accuracy_percent"] < 70]
        if weak:
            answer = "Start with these topics based on your saved test results: " + ", ".join(weak[:4]) + ". Review the relevant syllabus section, solve 5 practice questions, then retest yourself. These recommendations use your recorded test answers; topics without assessment data are not yet evaluated."
        elif mastery:
            answer = "Your recorded topics are currently progressing well. Choose one topic from the published syllabus that you have not practiced recently, study it for 25 minutes, solve 5 questions, and take a short self-test. I have limited evidence for topics that have not appeared in your saved tests."
        else:
            answer = "I don't have enough test history to estimate your strengths yet. Start by reviewing your published syllabus, then take a weekly test so I can identify strong and weak topics from your answers."
        source = "evidence-based-fallback"
    return {"success": True, "answer": answer, "source": source, "mastery": mastery, "evidence_note": "Topic mastery is an estimate based on saved assessments, not a formal diagnosis of ability."}

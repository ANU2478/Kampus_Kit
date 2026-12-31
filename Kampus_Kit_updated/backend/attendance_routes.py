"""Session-based attendance built on KampusKit's academic master data."""
from base64 import urlsafe_b64decode, urlsafe_b64encode
from datetime import date, datetime, timedelta
import hashlib
import hmac
import json
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import CheckConstraint, Column, Date, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.academic_routes import AcademicCourse, AcademicDepartment, AcademicSemester, AcademicSubject, normalize_academic_name, normalize_semester_name
from backend.database.database import Base, engine, get_db
from backend.directory_lifecycle_routes import is_account_active, verify_admin_credentials
from backend.models.admin import Admin
from backend.models.attendance import Attendance
from backend.models.faculty import Faculty
from backend.models.student import Student
from backend.models.timetable import Timetable

router = APIRouter(prefix="/attendance", tags=["Attendance"])
STATUSES = {"present", "absent", "late", "unmarked"}


class AttendanceSession(Base):
    __tablename__ = "attendance_sessions"
    __table_args__ = (UniqueConstraint("course_id", "semester_id", "subject_id", "session_date", "class_session", name="uq_attendance_class_session"),)

    id = Column(Integer, primary_key=True, index=True)
    department_id = Column(Integer, ForeignKey("academic_departments.id"), nullable=False, index=True)
    course_id = Column(Integer, ForeignKey("academic_courses.id"), nullable=False, index=True)
    semester_id = Column(Integer, ForeignKey("academic_semesters.id"), nullable=False, index=True)
    subject_id = Column(Integer, ForeignKey("academic_subjects.id"), nullable=False, index=True)
    class_session = Column(String(160, collation="NOCASE"), nullable=False)
    session_date = Column(Date, nullable=False, index=True)
    status = Column(String(20), nullable=False, default="draft", index=True)
    recorded_by_faculty_id = Column(Integer, ForeignKey("faculty.id"), nullable=False, index=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)
    submitted_at = Column(DateTime, nullable=True)


class AttendanceMark(Base):
    __tablename__ = "attendance_marks"
    __table_args__ = (
        UniqueConstraint("session_id", "student_id", name="uq_attendance_mark_session_student"),
        CheckConstraint("status IN ('present','absent','late','unmarked')", name="ck_attendance_mark_status"),
    )

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(Integer, ForeignKey("attendance_sessions.id"), nullable=False, index=True)
    student_id = Column(Integer, ForeignKey("students.id"), nullable=False, index=True)
    status = Column(String(20), nullable=False, default="unmarked")
    remarks = Column(Text, nullable=False, default="")
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)


class AttendanceCorrection(Base):
    __tablename__ = "attendance_corrections"
    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(Integer, ForeignKey("attendance_sessions.id"), nullable=False, index=True)
    student_id = Column(Integer, ForeignKey("students.id"), nullable=False, index=True)
    old_status = Column(String(20), nullable=False)
    new_status = Column(String(20), nullable=False)
    old_remarks = Column(Text, nullable=False, default="")
    new_remarks = Column(Text, nullable=False, default="")
    admin_id = Column(Integer, ForeignKey("admins.id"), nullable=False)
    reason = Column(Text, nullable=False)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)


Base.metadata.create_all(bind=engine)


class MarkInput(BaseModel):
    student_id: int
    status: str
    remarks: str = Field(default="", max_length=1000)


class SessionInput(BaseModel):
    department_id: int
    course_id: int
    semester_id: int
    subject_id: int
    session_date: date
    class_session: str = Field(min_length=1, max_length=160)
    entries: list[MarkInput]


class CorrectionInput(BaseModel):
    entries: list[MarkInput]
    reason: str = Field(min_length=3, max_length=1000)


class AdminCredentialInput(BaseModel):
    admin_email: str
    admin_password: str


def issue_attendance_token(role: str, record_id: int, password_hash: str) -> str:
    """Create a short-lived token signed with the user's current credential hash."""
    payload = {"role": role, "id": int(record_id), "exp": int((datetime.utcnow() + timedelta(hours=12)).timestamp())}
    encoded = urlsafe_b64encode(json.dumps(payload, separators=(",", ":")).encode()).decode().rstrip("=")
    signature = hmac.new(str(password_hash).encode(), encoded.encode(), hashlib.sha256).digest()
    return encoded + "." + urlsafe_b64encode(signature).decode().rstrip("=")


def _decode_part(value: str) -> bytes:
    return urlsafe_b64decode(value + "=" * (-len(value) % 4))


def authenticate_attendance_token(db: Session, authorization: Optional[str], role: Optional[str] = None, record_id: Optional[int] = None) -> dict:
    raw = (authorization or "").strip()
    if not raw.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Sign in again to access attendance.")
    token = raw[7:].strip()
    try:
        encoded, signature = token.split(".", 1)
        payload = json.loads(_decode_part(encoded))
        token_role, token_id = str(payload["role"]), int(payload["id"])
        if int(payload["exp"]) < int(datetime.utcnow().timestamp()):
            raise ValueError("expired")
    except Exception:
        raise HTTPException(status_code=401, detail="Attendance session expired. Sign in again.")
    if role and token_role != role or record_id is not None and token_id != int(record_id):
        raise HTTPException(status_code=403, detail="This account is not authorized for that attendance record.")
    model = {"Student": Student, "Faculty": Faculty, "Admin": Admin}.get(token_role)
    user = db.query(model).filter(model.id == token_id).first() if model else None
    if not user or not getattr(user, "password_hash", None):
        raise HTTPException(status_code=401, detail="Attendance session is no longer valid.")
    expected = hmac.new(str(user.password_hash).encode(), encoded.encode(), hashlib.sha256).digest()
    try:
        supplied = _decode_part(signature)
    except Exception:
        supplied = b""
    if not hmac.compare_digest(expected, supplied) or token_role != "Admin" and not is_account_active(db, token_role, token_id):
        raise HTTPException(status_code=401, detail="Attendance session is no longer valid. Sign in again.")
    if token_role == "Admin" and not getattr(user, "is_active", True):
        raise HTTPException(status_code=401, detail="Admin account is inactive.")
    return {"role": token_role, "id": token_id, "user": user}


def _faculty_or_forbidden(db: Session, faculty_id: int, authorization: Optional[str]):
    actor = authenticate_attendance_token(db, authorization, "Faculty", faculty_id)
    return actor["user"]


def _active_class(db: Session, department_id: int, course_id: int, semester_id: int, subject_id: int):
    department = db.query(AcademicDepartment).filter(AcademicDepartment.id == department_id, AcademicDepartment.is_active.is_(True)).first()
    course = db.query(AcademicCourse).filter(AcademicCourse.id == course_id, AcademicCourse.department_id == department_id, AcademicCourse.is_active.is_(True)).first()
    semester = db.query(AcademicSemester).filter(AcademicSemester.id == semester_id, AcademicSemester.course_id == course_id, AcademicSemester.is_active.is_(True)).first()
    subject = db.query(AcademicSubject).filter(AcademicSubject.id == subject_id, AcademicSubject.semester_id == semester_id, AcademicSubject.is_active.is_(True)).first()
    if not all((department, course, semester, subject)):
        raise HTTPException(status_code=409, detail="This department, course, semester, or subject is no longer active. Refresh Academic Structure.")
    return department, course, semester, subject


def _faculty_can_teach(db: Session, faculty: Faculty, department, course, semester, subject) -> bool:
    if (faculty.department or "").strip().casefold() != department.name.strip().casefold():
        return False
    if subject.assigned_faculty_id is not None:
        return subject.assigned_faculty_id == faculty.id
    # Compatibility for timetable assignments created before AcademicSubject assignments were added.
    rows = db.query(Timetable).filter(Timetable.subject.ilike(subject.name), Timetable.course.ilike(course.name), Timetable.semester.ilike(semester.name), Timetable.faculty.ilike(faculty.name)).limit(1).all()
    return bool(rows)


def _roster(db: Session, department, course, semester) -> list[Student]:
    department_column = db.execute(text("PRAGMA table_info(students)")).fetchall()
    has_department = any(row[1] == "department" for row in department_column)
    if has_department:
        rows = db.execute(text("SELECT id, department FROM students")).fetchall()
        department_map = {int(row[0]): str(row[1] or "") for row in rows}
    else:
        department_map = {}
    same_named_courses = db.query(AcademicCourse).filter(AcademicCourse.name.ilike(course.name), AcademicCourse.is_active.is_(True)).count()
    students = db.query(Student).all()
    return [student for student in students
            if is_account_active(db, "Student", student.id)
            and normalize_academic_name(student.course) == normalize_academic_name(course.name)
            and normalize_semester_name(student.semester) == normalize_semester_name(semester.name)
            and (normalize_academic_name(department_map[student.id]) == normalize_academic_name(department.name) if department_map.get(student.id) else same_named_courses == 1)]


def _session_payload(db: Session, session: AttendanceSession, include_marks: bool = False) -> dict:
    department = db.query(AcademicDepartment).filter(AcademicDepartment.id == session.department_id).first()
    course = db.query(AcademicCourse).filter(AcademicCourse.id == session.course_id).first()
    semester = db.query(AcademicSemester).filter(AcademicSemester.id == session.semester_id).first()
    subject = db.query(AcademicSubject).filter(AcademicSubject.id == session.subject_id).first()
    faculty = db.query(Faculty).filter(Faculty.id == session.recorded_by_faculty_id).first()
    entries = db.query(AttendanceMark).filter(AttendanceMark.session_id == session.id).all()
    counts = {status: sum(mark.status == status for mark in entries) for status in STATUSES}
    payload = {"id": session.id, "department_id": session.department_id, "department": department.name if department else "Archived department",
               "course_id": session.course_id, "course": course.name if course else "Archived course",
               "semester_id": session.semester_id, "semester": semester.name if semester else "Archived semester",
               "subject_id": session.subject_id, "subject": subject.name if subject else "Archived subject",
               "class_session": session.class_session, "session_date": session.session_date.isoformat(), "status": session.status,
               "recorded_by_faculty_id": session.recorded_by_faculty_id, "recorded_by_faculty": faculty.name if faculty else "Former faculty", "created_at": session.created_at.isoformat(),
               "updated_at": session.updated_at.isoformat(), "submitted_at": session.submitted_at.isoformat() if session.submitted_at else None,
               "counts": counts, "student_count": len(entries), "percentage": round(counts["present"] * 100 / len(entries), 2) if entries and session.status == "finalized" else 0}
    if include_marks:
        rows = []
        for mark in entries:
            student = db.query(Student).filter(Student.id == mark.student_id).first()
            if student:
                rows.append({"student_id": student.id, "name": student.name, "roll_number": student.roll_number, "status": mark.status, "remarks": mark.remarks or ""})
        payload["entries"] = sorted(rows, key=lambda row: row["roll_number"].casefold())
    return payload


def _validate_entries(entries: list[MarkInput], roster: list[Student], allow_unmarked: bool):
    ids = [entry.student_id for entry in entries]
    if len(ids) != len(set(ids)):
        raise HTTPException(status_code=400, detail="A student may appear only once in an attendance sheet.")
    expected = {student.id for student in roster}
    if set(ids) != expected:
        raise HTTPException(status_code=409, detail="The submitted class list does not match the current enrolled roster. Reload the students and try again.")
    if any(entry.status not in STATUSES for entry in entries):
        raise HTTPException(status_code=400, detail="Attendance status must be Present, Absent, Late, or Unmarked.")
    if not allow_unmarked and any(entry.status == "unmarked" for entry in entries):
        raise HTTPException(status_code=400, detail="Mark every student before submitting attendance.")


def _session_query(db: Session, faculty_id: Optional[int] = None, department_id: Optional[int] = None, course_id: Optional[int] = None,
                   semester_id: Optional[int] = None, subject_id: Optional[int] = None, from_date: Optional[date] = None, to_date: Optional[date] = None):
    query = db.query(AttendanceSession)
    if faculty_id is not None: query = query.filter(AttendanceSession.recorded_by_faculty_id == faculty_id)
    if department_id is not None: query = query.filter(AttendanceSession.department_id == department_id)
    if course_id is not None: query = query.filter(AttendanceSession.course_id == course_id)
    if semester_id is not None: query = query.filter(AttendanceSession.semester_id == semester_id)
    if subject_id is not None: query = query.filter(AttendanceSession.subject_id == subject_id)
    if from_date: query = query.filter(AttendanceSession.session_date >= from_date)
    if to_date: query = query.filter(AttendanceSession.session_date <= to_date)
    return query


@router.get("/faculty/{faculty_id}/assignments")
def faculty_assignments(faculty_id: int, authorization: Optional[str] = Header(None), db: Session = Depends(get_db)):
    faculty = _faculty_or_forbidden(db, faculty_id, authorization)
    departments = db.query(AcademicDepartment).filter(AcademicDepartment.is_active.is_(True)).order_by(AcademicDepartment.name).all()
    result = []
    for department in departments:
        if (faculty.department or "").strip().casefold() != department.name.strip().casefold(): continue
        for course in db.query(AcademicCourse).filter(AcademicCourse.department_id == department.id, AcademicCourse.is_active.is_(True)).order_by(AcademicCourse.name).all():
            for semester in db.query(AcademicSemester).filter(AcademicSemester.course_id == course.id, AcademicSemester.is_active.is_(True)).order_by(AcademicSemester.number).all():
                for subject in db.query(AcademicSubject).filter(AcademicSubject.semester_id == semester.id, AcademicSubject.is_active.is_(True)).order_by(AcademicSubject.name).all():
                    if not _faculty_can_teach(db, faculty, department, course, semester, subject): continue
                    slots = db.query(Timetable).filter(Timetable.course.ilike(course.name), Timetable.semester.ilike(semester.name), Timetable.subject.ilike(subject.name), Timetable.faculty.ilike(faculty.name)).all()
                    unique_slots = {}
                    for slot in slots:
                        key = f"{slot.start_time or ''}–{slot.end_time or ''} · {slot.room or 'Room TBA'}"
                        unique_slots[key] = {"label": key, "day": slot.day}
                    result.append({"department_id": department.id, "department": department.name, "course_id": course.id, "course": course.name,
                                   "semester_id": semester.id, "semester": semester.name, "subject_id": subject.id, "subject": subject.name,
                                   "subject_code": subject.code, "sessions": list(unique_slots.values())})
    return {"success": True, "assignments": result}


@router.get("/faculty/{faculty_id}/roster")
def faculty_roster(faculty_id: int, department_id: int, course_id: int, semester_id: int, subject_id: int,
                   session_date: date, class_session: str = Query(..., min_length=1, max_length=160),
                   authorization: Optional[str] = Header(None), db: Session = Depends(get_db)):
    faculty = _faculty_or_forbidden(db, faculty_id, authorization)
    department, course, semester, subject = _active_class(db, department_id, course_id, semester_id, subject_id)
    if not _faculty_can_teach(db, faculty, department, course, semester, subject):
        raise HTTPException(status_code=403, detail="You are not assigned to teach this subject.")
    students = _roster(db, department, course, semester)
    if not students:
        raise HTTPException(status_code=404, detail="No active enrolled students match this class. Check Admin User Management enrollment details.")
    existing = db.query(AttendanceSession).filter(AttendanceSession.course_id == course.id, AttendanceSession.semester_id == semester.id,
        AttendanceSession.subject_id == subject.id, AttendanceSession.session_date == session_date, AttendanceSession.class_session == class_session).first()
    if existing and existing.recorded_by_faculty_id != faculty.id:
        raise HTTPException(status_code=409, detail="This class session is already recorded by another faculty member.")
    return {"success": True, "students": [{"id": student.id, "name": student.name, "roll_number": student.roll_number} for student in sorted(students, key=lambda row: row.roll_number.casefold())],
            "session": _session_payload(db, existing, True) if existing else None}


@router.post("/faculty/{faculty_id}/sessions/draft")
def save_draft(faculty_id: int, data: SessionInput, authorization: Optional[str] = Header(None), db: Session = Depends(get_db)):
    faculty = _faculty_or_forbidden(db, faculty_id, authorization)
    department, course, semester, subject = _active_class(db, data.department_id, data.course_id, data.semester_id, data.subject_id)
    if not _faculty_can_teach(db, faculty, department, course, semester, subject): raise HTTPException(status_code=403, detail="You are not assigned to teach this subject.")
    students = _roster(db, department, course, semester)
    if not students: raise HTTPException(status_code=404, detail="No active enrolled students match this class.")
    _validate_entries(data.entries, students, True)
    session = db.query(AttendanceSession).filter(AttendanceSession.course_id == course.id, AttendanceSession.semester_id == semester.id,
        AttendanceSession.subject_id == subject.id, AttendanceSession.session_date == data.session_date, AttendanceSession.class_session == data.class_session.strip()).first()
    if session and (session.status == "finalized" or session.recorded_by_faculty_id != faculty.id):
        raise HTTPException(status_code=409, detail="This session is already finalized or belongs to another teacher.")
    if not session:
        session = AttendanceSession(department_id=department.id, course_id=course.id, semester_id=semester.id, subject_id=subject.id,
            session_date=data.session_date, class_session=data.class_session.strip(), recorded_by_faculty_id=faculty.id, status="draft")
        db.add(session)
        try: db.flush()
        except IntegrityError:
            db.rollback(); raise HTTPException(status_code=409, detail="This session was created by another request. Reload it before saving.")
    roster_ids = {student.id for student in students}
    db.query(AttendanceMark).filter(AttendanceMark.session_id == session.id, AttendanceMark.student_id.notin_(roster_ids)).delete(synchronize_session=False)
    for entry in data.entries:
        mark = db.query(AttendanceMark).filter(AttendanceMark.session_id == session.id, AttendanceMark.student_id == entry.student_id).first()
        if mark: mark.status, mark.remarks = entry.status, entry.remarks.strip()
        else: db.add(AttendanceMark(session_id=session.id, student_id=entry.student_id, status=entry.status, remarks=entry.remarks.strip()))
    session.updated_at = datetime.utcnow()
    db.commit(); db.refresh(session)
    return {"success": True, "message": "Attendance draft saved.", "session": _session_payload(db, session, True)}


@router.post("/faculty/{faculty_id}/sessions/submit")
def submit_session(faculty_id: int, data: SessionInput, authorization: Optional[str] = Header(None), db: Session = Depends(get_db)):
    faculty = _faculty_or_forbidden(db, faculty_id, authorization)
    department, course, semester, subject = _active_class(db, data.department_id, data.course_id, data.semester_id, data.subject_id)
    if not _faculty_can_teach(db, faculty, department, course, semester, subject): raise HTTPException(status_code=403, detail="You are not assigned to teach this subject.")
    students = _roster(db, department, course, semester)
    if not students: raise HTTPException(status_code=404, detail="No active enrolled students match this class.")
    _validate_entries(data.entries, students, False)
    session = db.query(AttendanceSession).filter(AttendanceSession.course_id == course.id, AttendanceSession.semester_id == semester.id,
        AttendanceSession.subject_id == subject.id, AttendanceSession.session_date == data.session_date, AttendanceSession.class_session == data.class_session.strip()).first()
    if session and session.status == "finalized": raise HTTPException(status_code=409, detail="Attendance has already been submitted for this class session.")
    if session and session.recorded_by_faculty_id != faculty.id: raise HTTPException(status_code=403, detail="This draft belongs to another teacher.")
    if not session:
        session = AttendanceSession(department_id=department.id, course_id=course.id, semester_id=semester.id, subject_id=subject.id,
            session_date=data.session_date, class_session=data.class_session.strip(), recorded_by_faculty_id=faculty.id, status="draft")
        db.add(session)
        try: db.flush()
        except IntegrityError:
            db.rollback(); raise HTTPException(status_code=409, detail="This session was created by another request. Reload it before submitting.")
    roster_ids = {student.id for student in students}
    db.query(AttendanceMark).filter(AttendanceMark.session_id == session.id, AttendanceMark.student_id.notin_(roster_ids)).delete(synchronize_session=False)
    for entry in data.entries:
        mark = db.query(AttendanceMark).filter(AttendanceMark.session_id == session.id, AttendanceMark.student_id == entry.student_id).first()
        if mark: mark.status, mark.remarks = entry.status, entry.remarks.strip()
        else: db.add(AttendanceMark(session_id=session.id, student_id=entry.student_id, status=entry.status, remarks=entry.remarks.strip()))
    session.status = "finalized"; session.submitted_at = datetime.utcnow(); session.updated_at = datetime.utcnow()
    try: db.commit()
    except IntegrityError:
        db.rollback(); raise HTTPException(status_code=409, detail="Attendance conflicts with an existing class session.")
    db.refresh(session)
    return {"success": True, "message": "Attendance submitted successfully.", "session": _session_payload(db, session, True)}


@router.get("/faculty/{faculty_id}/history")
def faculty_history(faculty_id: int, department_id: Optional[int] = None, course_id: Optional[int] = None, semester_id: Optional[int] = None,
                    subject_id: Optional[int] = None, from_date: Optional[date] = None, to_date: Optional[date] = None,
                    authorization: Optional[str] = Header(None), db: Session = Depends(get_db)):
    _faculty_or_forbidden(db, faculty_id, authorization)
    sessions = _session_query(db, faculty_id, department_id, course_id, semester_id, subject_id, from_date, to_date).order_by(AttendanceSession.session_date.desc(), AttendanceSession.id.desc()).limit(500).all()
    return {"success": True, "sessions": [_session_payload(db, session, True) for session in sessions]}


@router.get("/students/{student_id}/history")
def student_history(student_id: int, authorization: Optional[str] = Header(None), db: Session = Depends(get_db)):
    authenticate_attendance_token(db, authorization, "Student", student_id)
    marks = db.query(AttendanceMark, AttendanceSession).join(AttendanceSession, AttendanceSession.id == AttendanceMark.session_id).filter(
        AttendanceMark.student_id == student_id, AttendanceSession.status == "finalized").order_by(AttendanceSession.session_date.desc()).all()
    grouped = {}
    records = []
    for mark, session in marks:
        item = _session_payload(db, session)
        item.update({"status_for_student": mark.status, "remarks": mark.remarks})
        records.append(item)
        if session.subject_id not in grouped: grouped[session.subject_id] = {"subject_id": session.subject_id, "subject": item["subject"], "present": 0, "total": 0}
        grouped[session.subject_id]["total"] += 1
        if mark.status == "present": grouped[session.subject_id]["present"] += 1
    for summary in grouped.values(): summary["percentage"] = round(summary["present"] * 100 / summary["total"], 2) if summary["total"] else 0
    legacy = db.query(Attendance).filter(Attendance.student_id == student_id).order_by(Attendance.subject).all()
    return {"success": True, "sessions": records, "subjects": list(grouped.values()),
            "legacy_totals": [{"subject": item.subject, "attended_classes": item.attended_classes, "total_classes": item.total_classes,
                               "percentage": round(item.attended_classes * 100 / item.total_classes, 2) if item.total_classes else 0} for item in legacy]}


@router.get("/admin/report")
def admin_report(department_id: Optional[int] = None, course_id: Optional[int] = None, semester_id: Optional[int] = None, subject_id: Optional[int] = None,
                 faculty_id: Optional[int] = None, from_date: Optional[date] = None, to_date: Optional[date] = None,
                 authorization: Optional[str] = Header(None), db: Session = Depends(get_db)):
    authenticate_attendance_token(db, authorization, "Admin")
    sessions = _session_query(db, faculty_id, department_id, course_id, semester_id, subject_id, from_date, to_date).filter(AttendanceSession.status == "finalized").order_by(AttendanceSession.session_date.desc()).limit(1000).all()
    payload = [_session_payload(db, session, True) for session in sessions]
    for item in payload:
        item["corrections"] = [{"student_id": row.student_id, "old_status": row.old_status, "new_status": row.new_status,
                                "old_remarks": row.old_remarks, "new_remarks": row.new_remarks, "reason": row.reason,
                                "admin_id": row.admin_id, "created_at": row.created_at.isoformat()}
                               for row in db.query(AttendanceCorrection).filter(AttendanceCorrection.session_id == item["id"]).order_by(AttendanceCorrection.id.desc()).all()]
    grouped = {}
    for session in sessions:
        marks = db.query(AttendanceMark).filter(AttendanceMark.session_id == session.id).all()
        for mark in marks:
            key = (session.course_id, session.semester_id, session.subject_id, mark.student_id)
            row = grouped.setdefault(key, {"student_id": mark.student_id, "course_id": session.course_id, "semester_id": session.semester_id, "subject_id": session.subject_id, "present": 0, "total": 0})
            row["total"] += 1
            if mark.status == "present": row["present"] += 1
    low_attendance = []
    for row in grouped.values():
        student = db.query(Student).filter(Student.id == row["student_id"]).first()
        if not student: continue
        row.update({"student_name": student.name, "roll_number": student.roll_number, "percentage": round(row["present"] * 100 / row["total"], 2) if row["total"] else 0})
        if row["percentage"] < 75: low_attendance.append(row)
    return {"success": True, "sessions": payload, "low_attendance": sorted(low_attendance, key=lambda row: row["percentage"]),
            "policy": "Late and Absent are not included in Present; percentage uses finalized sessions only."}


@router.put("/admin/sessions/{session_id}/corrections")
def correct_session(session_id: int, data: CorrectionInput, authorization: Optional[str] = Header(None), db: Session = Depends(get_db)):
    admin = authenticate_attendance_token(db, authorization, "Admin")["user"]
    session = db.query(AttendanceSession).filter(AttendanceSession.id == session_id, AttendanceSession.status == "finalized").first()
    if not session: raise HTTPException(status_code=404, detail="Finalized attendance session not found.")
    existing = db.query(AttendanceMark).filter(AttendanceMark.session_id == session.id).all()
    _validate_entries(data.entries, [db.query(Student).filter(Student.id == mark.student_id).first() for mark in existing], False)
    lookup = {mark.student_id: mark for mark in existing}
    for entry in data.entries:
        mark = lookup[entry.student_id]
        if mark.status != entry.status or mark.remarks != entry.remarks.strip():
            db.add(AttendanceCorrection(session_id=session.id, student_id=entry.student_id, old_status=mark.status, new_status=entry.status,
                old_remarks=mark.remarks or "", new_remarks=entry.remarks.strip(), admin_id=admin.id, reason=data.reason.strip()))
            mark.status, mark.remarks = entry.status, entry.remarks.strip()
    session.updated_at = datetime.utcnow()
    db.commit(); db.refresh(session)
    return {"success": True, "message": "Attendance correction saved with an audit history.", "session": _session_payload(db, session, True)}


"""KampusKit academic master data and timetable-coordinator APIs.

Add this module to backend/academic_routes.py and import its router and
assert_timetable_coordinator helper from backend/main.py.
"""

from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String, UniqueConstraint, text
from sqlalchemy.orm import Session

from backend.database.database import Base, engine, get_db
from backend.models.faculty import Faculty
from backend.models.student import Student
from backend.models.timetable import Timetable
from backend.models.assignment import Assignment
from backend.models.attendance import Attendance
from backend.directory_lifecycle_routes import is_account_active, verify_admin_credentials

router = APIRouter(tags=["Academic Structure"])


# ---------------------------------------------------------------------------
# SQLAlchemy tables. These are new tables; existing student/faculty records
# are left in place.
# ---------------------------------------------------------------------------

class AcademicDepartment(Base):
    __tablename__ = "academic_departments"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False, unique=True, index=True)
    code = Column(String, nullable=False, unique=True, index=True)
    is_active = Column(Boolean, nullable=False, default=True)


class AcademicCourse(Base):
    __tablename__ = "academic_courses"
    __table_args__ = (UniqueConstraint("department_id", "name", name="uq_academic_course_department_name"),)

    id = Column(Integer, primary_key=True, index=True)
    department_id = Column(Integer, ForeignKey("academic_departments.id"), nullable=False, index=True)
    name = Column(String, nullable=False)
    code = Column(String, nullable=False, unique=True, index=True)
    duration_semesters = Column(Integer, nullable=False, default=6)
    is_active = Column(Boolean, nullable=False, default=True)


class AcademicSemester(Base):
    __tablename__ = "academic_semesters"
    __table_args__ = (UniqueConstraint("course_id", "number", name="uq_academic_semester_course_number"),)

    id = Column(Integer, primary_key=True, index=True)
    course_id = Column(Integer, ForeignKey("academic_courses.id"), nullable=False, index=True)
    number = Column(Integer, nullable=False)
    name = Column(String, nullable=False)
    is_active = Column(Boolean, nullable=False, default=True)


class AcademicSubject(Base):
    __tablename__ = "academic_subjects"
    __table_args__ = (UniqueConstraint("semester_id", "name", name="uq_academic_subject_semester_name"),)

    id = Column(Integer, primary_key=True, index=True)
    semester_id = Column(Integer, ForeignKey("academic_semesters.id"), nullable=False, index=True)
    code = Column(String, nullable=True)
    name = Column(String, nullable=False)
    assigned_faculty_id = Column(Integer, ForeignKey("faculty.id"), nullable=True, index=True)
    is_active = Column(Boolean, nullable=False, default=True)


class AcademicRoom(Base):
    __tablename__ = "academic_rooms"

    id = Column(Integer, primary_key=True, index=True)
    room_code = Column(String, nullable=False, unique=True, index=True)
    building = Column(String, nullable=True)
    capacity = Column(Integer, nullable=True)
    is_active = Column(Boolean, nullable=False, default=True)


class TimetableCoordinator(Base):
    """Exactly one coordinator per department; a faculty member has at most one assignment."""
    __tablename__ = "timetable_coordinators"

    id = Column(Integer, primary_key=True, index=True)
    department_id = Column(Integer, ForeignKey("academic_departments.id"), nullable=False, unique=True)
    faculty_id = Column(Integer, ForeignKey("faculty.id"), nullable=False, unique=True)
    assigned_at = Column(DateTime, nullable=False, default=datetime.utcnow)


# Create only the new academic tables. create_all does not drop or rewrite data.
Base.metadata.create_all(bind=engine)


# ---------------------------------------------------------------------------
# Request schemas
# ---------------------------------------------------------------------------

class DepartmentCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    code: str = Field(min_length=2, max_length=20)


class CourseCreate(BaseModel):
    department_id: int
    name: str = Field(min_length=2, max_length=100)
    code: str = Field(min_length=2, max_length=20)
    duration_semesters: int = Field(ge=1, le=12)


class SubjectCreate(BaseModel):
    semester_id: int
    name: str = Field(min_length=2, max_length=120)
    code: Optional[str] = Field(default=None, max_length=30)
    assigned_faculty_id: Optional[int] = None


class DepartmentUpdate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    code: str = Field(min_length=2, max_length=20)


class CourseUpdate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    code: str = Field(min_length=2, max_length=20)


class SemesterUpdate(BaseModel):
    name: str = Field(min_length=2, max_length=80)


class SubjectUpdate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    code: Optional[str] = Field(default=None, max_length=30)
    assigned_faculty_id: Optional[int] = None


class RoomCreate(BaseModel):
    room_code: str = Field(min_length=1, max_length=40)
    building: Optional[str] = Field(default=None, max_length=100)
    capacity: Optional[int] = Field(default=None, ge=1, le=10000)


class CoordinatorAssign(BaseModel):
    faculty_id: int
    admin_email: str = Field(min_length=3, max_length=255)
    admin_password: str = Field(min_length=1, max_length=200)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def semester_label(number: int) -> str:
    """Generate correct labels such as 1st Semester, 2nd Semester, 3rd Semester."""
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix} Semester"


def _faculty_or_404(db: Session, faculty_id: int) -> Faculty:
    faculty = db.query(Faculty).filter(Faculty.id == faculty_id).first()
    if not faculty:
        raise HTTPException(status_code=404, detail="Faculty member not found.")
    return faculty


def _department_or_404(db: Session, department_id: int) -> AcademicDepartment:
    department = db.query(AcademicDepartment).filter(
        AcademicDepartment.id == department_id,
        AcademicDepartment.is_active.is_(True),
    ).first()
    if not department:
        raise HTTPException(status_code=404, detail="Department not found or inactive.")
    return department


def _require_academic_admin(db: Session, authorization: Optional[str]):
    from backend.attendance_routes import authenticate_attendance_token
    return authenticate_attendance_token(db, authorization, "Admin")["user"]


def _students_in_academic_group(db: Session, department: AcademicDepartment, course: AcademicCourse, semester: Optional[AcademicSemester] = None) -> list[int]:
    columns = db.execute(text("PRAGMA table_info(students)")).fetchall()
    has_department = any(row[1] == "department" for row in columns)
    departments = {int(row[0]): str(row[1] or "") for row in db.execute(text("SELECT id, department FROM students")).fetchall()} if has_department else {}
    same_named_courses = db.query(AcademicCourse).filter(AcademicCourse.name.ilike(course.name), AcademicCourse.is_active.is_(True)).count()
    ids = []
    for student in db.query(Student).all():
        if normalize_academic_name(student.course) != normalize_academic_name(course.name): continue
        student_department = departments.get(student.id, "")
        if student_department and normalize_academic_name(student_department) != normalize_academic_name(department.name): continue
        if not student_department and same_named_courses > 1: continue
        if semester and normalize_semester_name(student.semester) != normalize_semester_name(semester.name): continue
        ids.append(student.id)
    return ids


def _assert_rename_roster_is_unambiguous(db: Session, course: AcademicCourse):
    count = db.query(AcademicCourse).filter(AcademicCourse.name.ilike(course.name), AcademicCourse.is_active.is_(True)).count()
    if count <= 1: return
    columns = db.execute(text("PRAGMA table_info(students)")).fetchall()
    if not any(row[1] == "department" for row in columns):
        ambiguous = db.query(Student).filter(Student.course.ilike(course.name)).first()
        if ambiguous: raise HTTPException(status_code=409, detail="Students use this course name in more than one department and the Student table has no department field. Update enrollment records before renaming.")
        return
    ambiguous = db.execute(text("SELECT id FROM students WHERE lower(trim(course)) = lower(trim(:course)) AND trim(COALESCE(department, '')) = '' LIMIT 1"), {"course": course.name}).first()
    if ambiguous: raise HTTPException(status_code=409, detail="Some students with this course name have no department saved, so their enrollment cannot be safely identified. Update those enrollment records before renaming.")


def _coordinator_row(db: Session, department_id: int) -> Optional[TimetableCoordinator]:
    return db.query(TimetableCoordinator).filter(
        TimetableCoordinator.department_id == department_id
    ).first()


def assert_timetable_coordinator(db: Session, faculty_id: int) -> Faculty:
    """Raise 403 unless this Faculty ID is the assigned coordinator for its department."""
    faculty = _faculty_or_404(db, faculty_id)
    if not is_account_active(db, "Faculty", faculty.id):
        raise HTTPException(status_code=403, detail="This Faculty account is inactive and cannot manage timetable entries.")
    department_name = (faculty.department or "").strip().casefold()
    department = db.query(AcademicDepartment).filter(
        AcademicDepartment.name.ilike(department_name),
        AcademicDepartment.is_active.is_(True),
    ).first()
    assignment = _coordinator_row(db, department.id) if department else None

    if not assignment or assignment.faculty_id != faculty.id:
        raise HTTPException(
            status_code=403,
            detail=(
                "Timetable management is restricted to the assigned Timetable Coordinator "
                "for this department. You can still view the timetable."
            ),
        )
    return faculty


def _faculty_payload(faculty: Optional[Faculty]) -> Optional[dict]:
    if not faculty:
        return None
    return {
        "id": faculty.id,
        "name": faculty.name,
        "employee_id": faculty.employee_id,
        "department": faculty.department,
        "designation": faculty.designation,
        "email": faculty.email,
    }


# ---------------------------------------------------------------------------
# Public read APIs for linked dropdowns
# ---------------------------------------------------------------------------

@router.get("/academic/structure")
def get_academic_structure(db: Session = Depends(get_db)):
    """Return the centrally configured departments, courses, semesters and subjects."""
    departments = db.query(AcademicDepartment).filter(
        AcademicDepartment.is_active.is_(True)
    ).order_by(AcademicDepartment.name).all()

    result = []
    for department in departments:
        courses = db.query(AcademicCourse).filter(
            AcademicCourse.department_id == department.id,
            AcademicCourse.is_active.is_(True),
        ).order_by(AcademicCourse.name).all()
        course_data = []
        for course in courses:
            semesters = db.query(AcademicSemester).filter(
                AcademicSemester.course_id == course.id,
                AcademicSemester.is_active.is_(True),
            ).order_by(AcademicSemester.number).all()
            semester_data = []
            for semester in semesters:
                subjects = db.query(AcademicSubject).filter(
                    AcademicSubject.semester_id == semester.id,
                    AcademicSubject.is_active.is_(True),
                ).order_by(AcademicSubject.name).all()
                semester_data.append({
                    "id": semester.id,
                    "number": semester.number,
                    "name": semester.name,
                    "subjects": [
                        {
                            "id": subject.id,
                            "name": subject.name,
                            "code": subject.code,
                            "assigned_faculty_id": subject.assigned_faculty_id,
                            "assigned_faculty": _faculty_payload(
                                db.query(Faculty).filter(Faculty.id == subject.assigned_faculty_id).first()
                            ) if subject.assigned_faculty_id else None,
                        }
                        for subject in subjects
                    ],
                })
            course_data.append({
                "id": course.id,
                "name": course.name,
                "code": course.code,
                "duration_semesters": course.duration_semesters,
                "semesters": semester_data,
            })
        result.append({
            "id": department.id,
            "name": department.name,
            "code": department.code,
            "courses": course_data,
        })

    return {"success": True, "departments": result}


@router.get("/academic/rooms")
def get_academic_rooms(db: Session = Depends(get_db)):
    rooms = db.query(AcademicRoom).filter(AcademicRoom.is_active.is_(True)).order_by(AcademicRoom.room_code).all()
    return {"success": True, "rooms": [
        {"id": room.id, "room_code": room.room_code, "building": room.building, "capacity": room.capacity}
        for room in rooms
    ]}


@router.get("/academic/departments/{department_id}/faculty")
def get_department_faculty(department_id: int, db: Session = Depends(get_db)):
    department = _department_or_404(db, department_id)
    # Faculty.department is the existing source field; compare without case sensitivity.
    faculty_members = db.query(Faculty).all()
    matched = [f for f in faculty_members if is_account_active(db, "Faculty", f.id) and (f.department or "").strip().casefold() == department.name.casefold()]
    return {"success": True, "faculty": [_faculty_payload(f) for f in sorted(matched, key=lambda f: f.name or "")]}


# ---------------------------------------------------------------------------
# Admin master-data APIs
# ---------------------------------------------------------------------------

@router.post("/admin/academic/departments")
def create_academic_department(data: DepartmentCreate, authorization: Optional[str] = Header(None), db: Session = Depends(get_db)):
    _require_academic_admin(db, authorization)
    name = data.name.strip()
    code = data.code.strip().upper()
    if db.query(AcademicDepartment).filter(
        (AcademicDepartment.name.ilike(name)) | (AcademicDepartment.code.ilike(code))
    ).first():
        raise HTTPException(status_code=409, detail="A department with this name or code already exists.")
    department = AcademicDepartment(name=name, code=code)
    db.add(department)
    db.commit()
    db.refresh(department)
    return {"success": True, "message": "Department added.", "department": {"id": department.id, "name": department.name, "code": department.code}}


@router.patch("/admin/academic/departments/{department_id}")
def update_academic_department(department_id: int, data: DepartmentUpdate, authorization: Optional[str] = Header(None), db: Session = Depends(get_db)):
    _require_academic_admin(db, authorization)
    department = _department_or_404(db, department_id)
    name, code = data.name.strip(), data.code.strip().upper()
    conflict = db.query(AcademicDepartment).filter(AcademicDepartment.id != department.id, ((AcademicDepartment.name.ilike(name)) | (AcademicDepartment.code.ilike(code)))).first()
    if conflict: raise HTTPException(status_code=409, detail="A department with this name or code already exists.")
    previous_name = department.name
    department.name, department.code = name, code
    db.query(Faculty).filter(Faculty.department.ilike(previous_name)).update({Faculty.department: name}, synchronize_session=False)
    columns = db.execute(text("PRAGMA table_info(students)")).fetchall()
    if any(row[1] == "department" for row in columns):
        db.execute(text("UPDATE students SET department = :new_name WHERE lower(trim(COALESCE(department, ''))) = lower(trim(:old_name))"), {"new_name": name, "old_name": previous_name})
    db.commit(); db.refresh(department)
    return {"success": True, "message": "Department updated. Faculty and enrolled-student department labels were synchronized.", "department": {"id": department.id, "name": department.name, "code": department.code}}


@router.delete("/admin/academic/departments/{department_id}")
def deactivate_academic_department(department_id: int, authorization: Optional[str] = Header(None), db: Session = Depends(get_db)):
    _require_academic_admin(db, authorization)
    department = _department_or_404(db, department_id)
    department.is_active = False
    courses = db.query(AcademicCourse).filter(AcademicCourse.department_id == department.id).all()
    course_ids = [course.id for course in courses]
    if course_ids:
        db.query(AcademicCourse).filter(AcademicCourse.id.in_(course_ids)).update({AcademicCourse.is_active: False}, synchronize_session=False)
        semester_ids = [row.id for row in db.query(AcademicSemester).filter(AcademicSemester.course_id.in_(course_ids)).all()]
        if semester_ids:
            db.query(AcademicSemester).filter(AcademicSemester.id.in_(semester_ids)).update({AcademicSemester.is_active: False}, synchronize_session=False)
            db.query(AcademicSubject).filter(AcademicSubject.semester_id.in_(semester_ids)).update({AcademicSubject.is_active: False}, synchronize_session=False)
    db.commit()
    return {"success": True, "message": "Department removed from active choices. Courses and historical attendance were retained."}


@router.post("/admin/academic/courses")
def create_academic_course(data: CourseCreate, authorization: Optional[str] = Header(None), db: Session = Depends(get_db)):
    _require_academic_admin(db, authorization)
    department = _department_or_404(db, data.department_id)
    name, code = data.name.strip(), data.code.strip().upper()
    if db.query(AcademicCourse).filter(
        (AcademicCourse.code.ilike(code)) |
        ((AcademicCourse.department_id == department.id) & (AcademicCourse.name.ilike(name)))
    ).first():
        raise HTTPException(status_code=409, detail="This course name or code already exists.")

    course = AcademicCourse(
        department_id=department.id,
        name=name,
        code=code,
        duration_semesters=data.duration_semesters,
    )
    db.add(course)
    db.flush()
    for number in range(1, data.duration_semesters + 1):
        db.add(AcademicSemester(course_id=course.id, number=number, name=semester_label(number)))
    db.commit()
    db.refresh(course)
    return {
        "success": True,
        "message": f"Course added with {data.duration_semesters} semesters.",
        "course": {
            "id": course.id,
            "department_id": course.department_id,
            "name": course.name,
            "code": course.code,
            "duration_semesters": course.duration_semesters,
        },
    }


@router.delete("/admin/academic/courses/{course_id}")
def deactivate_academic_course(course_id: int, authorization: Optional[str] = Header(None), db: Session = Depends(get_db)):
    _require_academic_admin(db, authorization)
    course = db.query(AcademicCourse).filter(AcademicCourse.id == course_id, AcademicCourse.is_active.is_(True)).first()
    if not course:
        raise HTTPException(status_code=404, detail="Course not found or already inactive.")
    course.is_active = False
    db.query(AcademicSemester).filter(AcademicSemester.course_id == course.id).update({AcademicSemester.is_active: False}, synchronize_session=False)
    semester_ids = [row.id for row in db.query(AcademicSemester.id).filter(AcademicSemester.course_id == course.id).all()]
    if semester_ids:
        db.query(AcademicSubject).filter(AcademicSubject.semester_id.in_(semester_ids)).update({AcademicSubject.is_active: False}, synchronize_session=False)
    db.commit()
    return {"success": True, "message": "Course and its semesters were removed from active academic choices."}


@router.patch("/admin/academic/courses/{course_id}")
def update_academic_course(course_id: int, data: CourseUpdate, authorization: Optional[str] = Header(None), db: Session = Depends(get_db)):
    _require_academic_admin(db, authorization)
    course = db.query(AcademicCourse).filter(AcademicCourse.id == course_id, AcademicCourse.is_active.is_(True)).first()
    if not course: raise HTTPException(status_code=404, detail="Course not found or inactive.")
    name, code = data.name.strip(), data.code.strip().upper()
    conflict = db.query(AcademicCourse).filter(AcademicCourse.id != course.id, ((AcademicCourse.code.ilike(code)) | ((AcademicCourse.department_id == course.department_id) & AcademicCourse.name.ilike(name)))).first()
    if conflict: raise HTTPException(status_code=409, detail="This course name or code already exists.")
    _assert_rename_roster_is_unambiguous(db, course)
    old_name = course.name
    department = db.query(AcademicDepartment).filter(AcademicDepartment.id == course.department_id).first()
    student_ids = _students_in_academic_group(db, department, course) if department else []
    course.name, course.code = name, code
    if student_ids:
        db.query(Student).filter(Student.id.in_(student_ids)).update({Student.course: name}, synchronize_session=False)
        db.query(Timetable).filter(Timetable.student_id.in_(student_ids), Timetable.course.ilike(old_name)).update({Timetable.course: name}, synchronize_session=False)
        db.query(Assignment).filter(Assignment.student_id.in_(student_ids), Assignment.course.ilike(old_name)).update({Assignment.course: name}, synchronize_session=False)
    db.commit(); db.refresh(course)
    return {"success": True, "message": "Course updated. Enrolled roster and linked timetable/assignment labels were synchronized.", "course": {"id": course.id, "name": course.name, "code": course.code}}


@router.delete("/admin/academic/semesters/{semester_id}")
def deactivate_academic_semester(semester_id: int, authorization: Optional[str] = Header(None), db: Session = Depends(get_db)):
    _require_academic_admin(db, authorization)
    semester = db.query(AcademicSemester).filter(AcademicSemester.id == semester_id, AcademicSemester.is_active.is_(True)).first()
    if not semester:
        raise HTTPException(status_code=404, detail="Semester not found or already inactive.")
    semester.is_active = False
    db.query(AcademicSubject).filter(AcademicSubject.semester_id == semester.id).update({AcademicSubject.is_active: False}, synchronize_session=False)
    db.commit()
    return {"success": True, "message": "Semester and its subjects were removed from active academic choices."}


@router.patch("/admin/academic/semesters/{semester_id}")
def update_academic_semester(semester_id: int, data: SemesterUpdate, authorization: Optional[str] = Header(None), db: Session = Depends(get_db)):
    _require_academic_admin(db, authorization)
    semester = db.query(AcademicSemester).filter(AcademicSemester.id == semester_id, AcademicSemester.is_active.is_(True)).first()
    if not semester: raise HTTPException(status_code=404, detail="Semester not found or inactive.")
    name = data.name.strip()
    collision = db.query(AcademicSemester).filter(AcademicSemester.id != semester.id, AcademicSemester.course_id == semester.course_id, AcademicSemester.name.ilike(name), AcademicSemester.is_active.is_(True)).first()
    if collision: raise HTTPException(status_code=409, detail="This semester name is already used by the selected course.")
    course = db.query(AcademicCourse).filter(AcademicCourse.id == semester.course_id).first()
    department = db.query(AcademicDepartment).filter(AcademicDepartment.id == course.department_id).first() if course else None
    if course: _assert_rename_roster_is_unambiguous(db, course)
    student_ids = _students_in_academic_group(db, department, course, semester) if department and course else []
    old_name = semester.name
    semester.name = name
    if student_ids:
        db.query(Student).filter(Student.id.in_(student_ids)).update({Student.semester: name}, synchronize_session=False)
        db.query(Timetable).filter(Timetable.student_id.in_(student_ids), Timetable.semester.ilike(old_name)).update({Timetable.semester: name}, synchronize_session=False)
        db.query(Assignment).filter(Assignment.student_id.in_(student_ids), Assignment.semester.ilike(old_name)).update({Assignment.semester: name}, synchronize_session=False)
    db.commit(); db.refresh(semester)
    return {"success": True, "message": "Semester updated. Enrolled roster and linked timetable/assignment labels were synchronized."}


@router.post("/admin/academic/subjects")
def create_academic_subject(data: SubjectCreate, authorization: Optional[str] = Header(None), db: Session = Depends(get_db)):
    _require_academic_admin(db, authorization)
    semester = db.query(AcademicSemester).filter(
        AcademicSemester.id == data.semester_id,
        AcademicSemester.is_active.is_(True),
    ).first()
    if not semester:
        raise HTTPException(status_code=404, detail="Semester not found or inactive.")
    cleaned_name = data.name.strip()
    if db.query(AcademicSubject).filter(
        AcademicSubject.semester_id == semester.id,
        AcademicSubject.name.ilike(cleaned_name),
    ).first():
        raise HTTPException(status_code=409, detail="This subject already exists in the selected semester.")

    assigned_faculty_id = data.assigned_faculty_id
    if assigned_faculty_id is not None:
        faculty = _faculty_or_404(db, assigned_faculty_id)
        if not is_account_active(db, "Faculty", faculty.id):
            raise HTTPException(status_code=400, detail="An inactive faculty member cannot be assigned to teach this subject.")
        course = db.query(AcademicCourse).filter(AcademicCourse.id == semester.course_id).first()
        department = _department_or_404(db, course.department_id)
        if (faculty.department or "").strip().casefold() != department.name.casefold():
            raise HTTPException(status_code=400, detail="The selected faculty member must belong to this department.")

    subject = AcademicSubject(
        semester_id=semester.id,
        name=cleaned_name,
        code=data.code.strip().upper() if data.code and data.code.strip() else None,
        assigned_faculty_id=assigned_faculty_id,
    )
    db.add(subject)
    db.commit()
    db.refresh(subject)
    return {"success": True, "message": "Subject added.", "subject": {
        "id": subject.id, "semester_id": subject.semester_id, "name": subject.name,
        "code": subject.code, "assigned_faculty_id": subject.assigned_faculty_id,
    }}


@router.patch("/admin/academic/subjects/{subject_id}")
def update_academic_subject(subject_id: int, data: SubjectUpdate, authorization: Optional[str] = Header(None), db: Session = Depends(get_db)):
    _require_academic_admin(db, authorization)
    subject = db.query(AcademicSubject).filter(AcademicSubject.id == subject_id, AcademicSubject.is_active.is_(True)).first()
    if not subject: raise HTTPException(status_code=404, detail="Subject not found or inactive.")
    name = data.name.strip()
    collision = db.query(AcademicSubject).filter(AcademicSubject.id != subject.id, AcademicSubject.semester_id == subject.semester_id, AcademicSubject.name.ilike(name), AcademicSubject.is_active.is_(True)).first()
    if collision: raise HTTPException(status_code=409, detail="This subject name already exists in the semester.")
    semester = db.query(AcademicSemester).filter(AcademicSemester.id == subject.semester_id).first()
    course = db.query(AcademicCourse).filter(AcademicCourse.id == semester.course_id).first() if semester else None
    department = db.query(AcademicDepartment).filter(AcademicDepartment.id == course.department_id).first() if course else None
    if course: _assert_rename_roster_is_unambiguous(db, course)
    faculty = _faculty_or_404(db, data.assigned_faculty_id) if data.assigned_faculty_id is not None else None
    if faculty and department and (faculty.department or "").strip().casefold() != department.name.casefold():
        raise HTTPException(status_code=400, detail="The selected faculty member must belong to this department.")
    if faculty and not is_account_active(db, "Faculty", faculty.id):
        raise HTTPException(status_code=400, detail="An inactive faculty member cannot be assigned to teach this subject.")
    old_name = subject.name
    student_ids = _students_in_academic_group(db, department, course, semester) if department and course and semester else []
    subject.name = name
    subject.code = data.code.strip().upper() if data.code and data.code.strip() else None
    subject.assigned_faculty_id = data.assigned_faculty_id
    if student_ids:
        timetable_updates = {Timetable.subject: name}
        if faculty: timetable_updates[Timetable.faculty] = faculty.name
        db.query(Timetable).filter(Timetable.student_id.in_(student_ids), Timetable.subject.ilike(old_name)).update(timetable_updates, synchronize_session=False)
        db.query(Assignment).filter(Assignment.student_id.in_(student_ids), Assignment.subject.ilike(old_name)).update({Assignment.subject: name}, synchronize_session=False)
        db.query(Attendance).filter(Attendance.student_id.in_(student_ids), Attendance.subject.ilike(old_name)).update({Attendance.subject: name}, synchronize_session=False)
    db.commit(); db.refresh(subject)
    return {"success": True, "message": "Subject and its teaching assignment were updated. Linked timetable and legacy labels were synchronized."}


@router.delete("/admin/academic/subjects/{subject_id}")
def deactivate_academic_subject(subject_id: int, authorization: Optional[str] = Header(None), db: Session = Depends(get_db)):
    _require_academic_admin(db, authorization)
    subject = db.query(AcademicSubject).filter(AcademicSubject.id == subject_id, AcademicSubject.is_active.is_(True)).first()
    if not subject: raise HTTPException(status_code=404, detail="Subject not found or already inactive.")
    subject.is_active = False
    db.commit()
    return {"success": True, "message": "Subject removed from active choices. Existing attendance and class history were retained."}


@router.post("/admin/academic/rooms")
def create_academic_room(data: RoomCreate, db: Session = Depends(get_db)):
    room_code = data.room_code.strip().upper()
    if db.query(AcademicRoom).filter(AcademicRoom.room_code.ilike(room_code)).first():
        raise HTTPException(status_code=409, detail="This room code already exists.")
    room = AcademicRoom(room_code=room_code, building=(data.building or "").strip() or None, capacity=data.capacity)
    db.add(room)
    db.commit()
    db.refresh(room)
    return {"success": True, "message": "Room added.", "room": {
        "id": room.id, "room_code": room.room_code, "building": room.building, "capacity": room.capacity,
    }}


@router.put("/admin/academic/departments/{department_id}/coordinator")
def assign_timetable_coordinator(department_id: int, data: CoordinatorAssign, db: Session = Depends(get_db)):
    verify_admin_credentials(db, data.admin_email, data.admin_password)
    department = _department_or_404(db, department_id)
    faculty = _faculty_or_404(db, data.faculty_id)
    if not is_account_active(db, "Faculty", faculty.id):
        raise HTTPException(status_code=400, detail="An inactive Faculty account cannot be appointed as Timetable Coordinator.")
    if (faculty.department or "").strip().casefold() != department.name.casefold():
        raise HTTPException(status_code=400, detail="The Timetable Coordinator must belong to the selected department.")

    # A faculty member may coordinate only one department at a time.
    other_assignment = db.query(TimetableCoordinator).filter(
        TimetableCoordinator.faculty_id == faculty.id,
        TimetableCoordinator.department_id != department.id,
    ).first()
    if other_assignment:
        raise HTTPException(status_code=409, detail="This faculty member is already the coordinator for another department.")

    assignment = _coordinator_row(db, department.id)
    if assignment:
        assignment.faculty_id = faculty.id
        assignment.assigned_at = datetime.utcnow()
    else:
        assignment = TimetableCoordinator(
            department_id=department.id,
            faculty_id=faculty.id,
            assigned_at=datetime.utcnow(),
        )
        db.add(assignment)
    db.commit()
    db.refresh(assignment)
    return {"success": True, "message": f"{faculty.name} is now the Timetable Coordinator for {department.name}.",
            "department": {"id": department.id, "name": department.name},
            "coordinator": _faculty_payload(faculty)}


@router.get("/academic/departments/{department_id}/coordinator")
def get_timetable_coordinator(department_id: int, db: Session = Depends(get_db)):
    department = _department_or_404(db, department_id)
    assignment = _coordinator_row(db, department.id)
    faculty = _faculty_or_404(db, assignment.faculty_id) if assignment else None
    return {"success": True, "department": {"id": department.id, "name": department.name},
            "coordinator": _faculty_payload(faculty)}


@router.get("/faculty/{faculty_id}/timetable-permission")
def get_timetable_permission(faculty_id: int, db: Session = Depends(get_db)):
    faculty = _faculty_or_404(db, faculty_id)
    department = db.query(AcademicDepartment).filter(
        AcademicDepartment.name.ilike((faculty.department or "").strip()),
        AcademicDepartment.is_active.is_(True),
    ).first()
    assignment = _coordinator_row(db, department.id) if department else None
    coordinator = _faculty_payload(_faculty_or_404(db, assignment.faculty_id)) if assignment else None
    can_manage = bool(assignment and assignment.faculty_id == faculty.id)
    return {"success": True, "faculty_id": faculty.id, "department": faculty.department,
            "can_manage_timetable": can_manage, "coordinator": coordinator}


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

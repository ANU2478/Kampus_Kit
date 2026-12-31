"""Public faculty directory and safe Admin account lifecycle endpoints.

Faculty/student records are deactivated rather than physically deleted so
historic attendance, fee, gate-pass and audit records remain connected.
"""
from datetime import datetime
import secrets
from typing import Optional
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import Boolean, Column, DateTime, Integer, String, Text, UniqueConstraint, text
from sqlalchemy.orm import Session
from passlib.context import CryptContext

from backend.database.database import Base, engine, get_db
from backend.models.admin import Admin
from backend.models.faculty import Faculty
from backend.models.student import Student

router = APIRouter(tags=["Faculty Directory and Account Lifecycle"])
_pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


class FacultyDirectoryProfile(Base):
    __tablename__ = "faculty_directory_profiles"

    faculty_id = Column(Integer, primary_key=True, index=True)
    official_phone = Column(String(40), nullable=True, default="")
    office_location = Column(String(160), nullable=True, default="")
    office_hours = Column(String(160), nullable=True, default="")
    qualifications = Column(Text, nullable=True, default="")
    specialization = Column(Text, nullable=True, default="")
    research_interests = Column(Text, nullable=True, default="")
    biography = Column(Text, nullable=True, default="")
    courses_taught = Column(Text, nullable=True, default="")
    publications = Column(Text, nullable=True, default="")
    personal_website = Column(String(500), nullable=True, default="")
    google_scholar_url = Column(String(500), nullable=True, default="")
    orcid_url = Column(String(500), nullable=True, default="")
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)


class AccountLifecycle(Base):
    __tablename__ = "account_lifecycle"
    __table_args__ = (UniqueConstraint("role", "record_id", name="uq_account_lifecycle_role_record"),)

    id = Column(Integer, primary_key=True, index=True)
    role = Column(String(20), nullable=False, index=True)
    record_id = Column(Integer, nullable=False, index=True)
    is_active = Column(Boolean, nullable=False, default=True)
    reason = Column(String(500), nullable=True, default="")
    updated_by_email = Column(String(255), nullable=True, default="")
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)


# Create only these additional tables. Existing records are not dropped or reset.
Base.metadata.create_all(bind=engine)


class AdminCredential(BaseModel):
    admin_email: str = Field(min_length=3, max_length=255)
    admin_password: str = Field(min_length=1, max_length=200)


class AccountAction(AdminCredential):
    role: str
    record_id: int
    reason: Optional[str] = Field(default="", max_length=500)


class FacultyProfileUpdate(AdminCredential):
    official_phone: Optional[str] = Field(default="", max_length=40)
    office_location: Optional[str] = Field(default="", max_length=160)
    office_hours: Optional[str] = Field(default="", max_length=160)
    qualifications: Optional[str] = Field(default="", max_length=3000)
    specialization: Optional[str] = Field(default="", max_length=3000)
    research_interests: Optional[str] = Field(default="", max_length=3000)
    biography: Optional[str] = Field(default="", max_length=6000)
    courses_taught: Optional[str] = Field(default="", max_length=3000)
    publications: Optional[str] = Field(default="", max_length=6000)
    personal_website: Optional[str] = Field(default="", max_length=500)
    google_scholar_url: Optional[str] = Field(default="", max_length=500)
    orcid_url: Optional[str] = Field(default="", max_length=500)


def is_account_active(db: Session, role: str, record_id: int) -> bool:
    status = db.query(AccountLifecycle).filter(
        AccountLifecycle.role == role,
        AccountLifecycle.record_id == record_id,
    ).first()
    return True if status is None else bool(status.is_active)


def verify_admin_credentials(db: Session, email: str, password: str) -> Admin:
    admin = db.query(Admin).filter(Admin.email.ilike((email or "").strip())).first()
    if not admin or not getattr(admin, "is_active", True):
        raise HTTPException(status_code=401, detail="Admin verification failed. Sign in with an active Admin account.")
    stored = getattr(admin, "password_hash", "") or ""
    valid = False
    if stored.startswith(("$2a$", "$2b$", "$2y$")):
        try:
            valid = _pwd_context.verify(password, stored)
        except Exception:
            valid = False
    else:
        # Compatibility with older local development accounts; production should use hashes only.
        valid = secrets.compare_digest(str(stored), str(password))
    if not valid:
        raise HTTPException(status_code=401, detail="Admin verification failed. The password was incorrect.")
    return admin


def _profile_values(profile: Optional[FacultyDirectoryProfile]) -> dict:
    names = [
        "official_phone", "office_location", "office_hours", "qualifications",
        "specialization", "research_interests", "biography", "courses_taught",
        "publications", "personal_website", "google_scholar_url", "orcid_url",
    ]
    return {name: (getattr(profile, name, "") or "") for name in names}


def _directory_payload(db: Session, faculty: Faculty) -> dict:
    profile = db.query(FacultyDirectoryProfile).filter(
        FacultyDirectoryProfile.faculty_id == faculty.id
    ).first()
    result = {
        "id": faculty.id,
        "name": faculty.name,
        "employee_id": faculty.employee_id,
        "department": faculty.department,
        "designation": faculty.designation,
        "email": faculty.email,
        "profile_photo": faculty.profile_photo,
    }
    # Include only details supplied by Admin; the system never fabricates staff details.
    result.update(_profile_values(profile))
    return result


@router.get("/directory/faculty")
def list_public_faculty(
    search: Optional[str] = Query(default=None, max_length=120),
    department: Optional[str] = Query(default=None, max_length=120),
    db: Session = Depends(get_db),
):
    members = db.query(Faculty).order_by(Faculty.department.asc(), Faculty.name.asc()).all()
    search_text = (search or "").strip().casefold()
    department_text = (department or "").strip().casefold()
    records = []
    for faculty in members:
        if not is_account_active(db, "Faculty", faculty.id):
            continue
        if department_text and department_text not in (faculty.department or "").casefold():
            continue
        profile = _directory_payload(db, faculty)
        searchable = " ".join(str(profile.get(k) or "") for k in (
            "name", "department", "designation", "email", "qualifications",
            "specialization", "research_interests", "courses_taught",
        )).casefold()
        if search_text and search_text not in searchable:
            continue
        records.append(profile)
    return {"success": True, "count": len(records), "faculty": records}


@router.get("/directory/faculty/{faculty_id}")
def get_public_faculty_profile(faculty_id: int, db: Session = Depends(get_db)):
    faculty = db.query(Faculty).filter(Faculty.id == faculty_id).first()
    if not faculty or not is_account_active(db, "Faculty", faculty_id):
        raise HTTPException(status_code=404, detail="Faculty profile not found.")
    return {"success": True, "faculty": _directory_payload(db, faculty)}


@router.put("/admin/faculty/{faculty_id}/directory-profile")
def update_faculty_directory_profile(
    faculty_id: int,
    data: FacultyProfileUpdate,
    db: Session = Depends(get_db),
):
    verify_admin_credentials(db, data.admin_email, data.admin_password)
    faculty = db.query(Faculty).filter(Faculty.id == faculty_id).first()
    if not faculty:
        raise HTTPException(status_code=404, detail="Faculty member not found.")
    if not is_account_active(db, "Faculty", faculty_id):
        raise HTTPException(status_code=409, detail="Restore this faculty account before editing its public profile.")
    profile = db.query(FacultyDirectoryProfile).filter(
        FacultyDirectoryProfile.faculty_id == faculty_id
    ).first()
    if profile is None:
        profile = FacultyDirectoryProfile(faculty_id=faculty_id)
        db.add(profile)
    for name in ("personal_website", "google_scholar_url", "orcid_url"):
        value = (getattr(data, name, "") or "").strip()
        if value:
            parsed = urlparse(value)
            if parsed.scheme not in {"http", "https"} or not parsed.netloc:
                raise HTTPException(status_code=400, detail=f"{name} must be a valid http:// or https:// URL.")
    for name in (
        "official_phone", "office_location", "office_hours", "qualifications",
        "specialization", "research_interests", "biography", "courses_taught",
        "publications", "personal_website", "google_scholar_url", "orcid_url",
    ):
        value = getattr(data, name, "")
        setattr(profile, name, (value or "").strip())
    profile.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(profile)
    return {"success": True, "message": "Faculty public profile saved.", "faculty": _directory_payload(db, faculty)}


@router.post("/admin/accounts/deactivate")
def deactivate_account(data: AccountAction, db: Session = Depends(get_db)):
    admin = verify_admin_credentials(db, data.admin_email, data.admin_password)
    role = (data.role or "").strip().title()
    if role not in {"Student", "Faculty"}:
        raise HTTPException(status_code=400, detail="Only Student and Faculty accounts can be removed here.")
    model = Student if role == "Student" else Faculty
    record = db.query(model).filter(model.id == data.record_id).first()
    if not record:
        raise HTTPException(status_code=404, detail=f"{role} account not found.")
    status = db.query(AccountLifecycle).filter(
        AccountLifecycle.role == role, AccountLifecycle.record_id == data.record_id
    ).first()
    if status and not status.is_active:
        raise HTTPException(status_code=409, detail="This account is already inactive.")
    if status is None:
        status = AccountLifecycle(role=role, record_id=data.record_id)
        db.add(status)
    status.is_active = False
    status.reason = (data.reason or "Account removed by Admin").strip()[:500]
    status.updated_by_email = admin.email
    status.updated_at = datetime.utcnow()
    if role == "Faculty":
        # Release the coordinator slot and unassign future subject ownership. Historic timetable
        # and academic records remain for audit; an Admin can appoint a replacement coordinator.
        try:
            db.execute(text("DELETE FROM timetable_coordinators WHERE faculty_id = :fid"), {"fid": data.record_id})
        except Exception:
            pass
        try:
            db.execute(text("UPDATE academic_subjects SET assigned_faculty_id = NULL WHERE assigned_faculty_id = :fid"), {"fid": data.record_id})
        except Exception:
            pass
    db.commit()
    return {"success": True, "message": f"{role} account removed from active KampusKit access. Historical records have been retained.", "role": role, "record_id": data.record_id}


@router.post("/admin/accounts/reactivate")
def reactivate_account(data: AccountAction, db: Session = Depends(get_db)):
    admin = verify_admin_credentials(db, data.admin_email, data.admin_password)
    role = (data.role or "").strip().title()
    if role not in {"Student", "Faculty"}:
        raise HTTPException(status_code=400, detail="Only Student and Faculty accounts can be restored here.")
    model = Student if role == "Student" else Faculty
    record = db.query(model).filter(model.id == data.record_id).first()
    if not record:
        raise HTTPException(status_code=404, detail=f"{role} account not found.")
    status = db.query(AccountLifecycle).filter(
        AccountLifecycle.role == role, AccountLifecycle.record_id == data.record_id
    ).first()
    if status is None or status.is_active:
        raise HTTPException(status_code=409, detail="This account is already active.")
    status.is_active = True
    status.reason = ""
    status.updated_by_email = admin.email
    status.updated_at = datetime.utcnow()
    db.commit()
    return {"success": True, "message": f"{role} account restored. Check account activation status before use.", "role": role, "record_id": data.record_id}

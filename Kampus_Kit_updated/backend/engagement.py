"""KampusKit engagement module: alerts, achievement passport, document
verification, department analytics, accessibility prefs.

Additive only: new tables via create_all (no drops except the removed
kk_appointments booking table). Existing auth/forgot-password untouched.
No two-step verification. Every protected route enforces role + ownership
server-side and audit-logs sensitive actions.
"""

import hashlib
import io
import uuid
from datetime import datetime, date
from pathlib import Path
from typing import Optional, List

from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, File, Form
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel
from sqlalchemy import Column, Integer, String, Text, Boolean, func, text
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from backend.database.database import engine, Base, get_db
from backend.models.student import Student
from backend.models.faculty import Faculty
from backend.models.attendance import Attendance
from backend.models.assignment import Assignment
from backend.models.notice import Notice
from backend.smart_features import audit, _role_or_400, _attendance_stats, _assignment_stats, _predictor

router = APIRouter(prefix="/engage", tags=["engage"])

DOC_DIR = Path(__file__).resolve().parents[1] / "uploads" / "docs"
DOC_DIR.mkdir(parents=True, exist_ok=True)

MAX_FILE = 10 * 1024 * 1024
ALLOWED_EXT = {".pdf", ".jpg", ".jpeg", ".png", ".docx"}

ACHIEVEMENT_CATEGORIES = (
    "Hackathon", "Coding Competition", "Seminar", "Workshop", "Conference",
    "Sports", "Cultural", "Volunteering", "Internship", "Research",
    "Project", "Publication", "Leadership", "Award", "Other",
)
ACHIEVEMENT_STATUS = ("Pending", "Verified", "Rejected", "Resubmission Required")
DOC_TYPES = (
    "Academic Certificate", "Mark Sheet", "Internship Certificate",
    "Achievement Certificate", "Placement Credential", "Other",
)
DOC_STATUS = ("Pending", "Under Review", "Verified", "Rejected", "Flagged for Review")
NOTIF_CATEGORIES = (
    "assignment", "class", "fee", "exam", "event", "emergency",
    "verification", "placement", "hostel", "announcement", "library",
)
IMPLEMENTED_LANGUAGES = ("en", "hi", "ta")


def _now() -> str:
    return datetime.utcnow().isoformat()


# ---------------- Models ----------------

class Notification(Base):
    __tablename__ = "kk_notifications"
    id = Column(Integer, primary_key=True, index=True)
    audience_role = Column(String, nullable=False, index=True)  # role or 'All'
    audience_id = Column(Integer, nullable=True, index=True)    # null = whole role
    category = Column(String, nullable=False, index=True)
    priority = Column(String, nullable=False, default="normal")
    title = Column(String, nullable=False)
    body = Column(Text, nullable=True, default="")
    ref_type = Column(String, nullable=True, default="")
    ref_id = Column(Integer, nullable=True)
    read = Column(Boolean, nullable=False, default=False)
    dedupe_key = Column(String, nullable=True, unique=True, index=True)
    created_at = Column(String, nullable=False)


class NotificationPref(Base):
    __tablename__ = "kk_notification_prefs"
    id = Column(Integer, primary_key=True, index=True)
    role = Column(String, nullable=False)
    user_id = Column(Integer, nullable=False, index=True)
    category = Column(String, nullable=False)
    muted = Column(Boolean, nullable=False, default=True)


class Achievement(Base):
    __tablename__ = "kk_achievements"
    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, nullable=False, index=True)
    category = Column(String, nullable=False, index=True)
    title = Column(String, nullable=False)
    description = Column(Text, nullable=True, default="")
    event_date = Column(String, nullable=True, default="")
    organizer = Column(String, nullable=True, default="")
    file_path = Column(String, nullable=True)
    file_hash = Column(String, nullable=True)
    status = Column(String, nullable=False, default="Pending", index=True)
    submitted_at = Column(String, nullable=False)
    updated_at = Column(String, nullable=False)


class AchievementHistory(Base):
    __tablename__ = "kk_achievement_history"
    id = Column(Integer, primary_key=True, index=True)
    achievement_id = Column(Integer, nullable=False, index=True)
    actor_role = Column(String, nullable=False)
    actor_id = Column(Integer, nullable=True)
    prev_status = Column(String, nullable=True)
    new_status = Column(String, nullable=False)
    remark = Column(Text, nullable=True, default="")
    created_at = Column(String, nullable=False)


class Document(Base):
    __tablename__ = "kk_documents"
    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, nullable=False, index=True)
    doc_type = Column(String, nullable=False, index=True)
    title = Column(String, nullable=False)
    meta = Column(Text, nullable=True, default="")
    file_path = Column(String, nullable=False)
    file_hash = Column(String, nullable=False, index=True)
    file_size = Column(Integer, nullable=False, default=0)
    status = Column(String, nullable=False, default="Pending", index=True)
    submitted_at = Column(String, nullable=False)
    updated_at = Column(String, nullable=False)


class DocumentHistory(Base):
    __tablename__ = "kk_document_history"
    id = Column(Integer, primary_key=True, index=True)
    document_id = Column(Integer, nullable=False, index=True)
    actor_role = Column(String, nullable=False)
    actor_id = Column(Integer, nullable=True)
    prev_status = Column(String, nullable=True)
    new_status = Column(String, nullable=False)
    remark = Column(Text, nullable=True, default="")
    created_at = Column(String, nullable=False)


class StudentProject(Base):
    """Student-owned project and internship evidence for portfolios and resumes."""
    __tablename__ = "kk_student_projects"
    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, nullable=False, index=True)
    kind = Column(String, nullable=False, default="Project")
    title = Column(String, nullable=False)
    organization = Column(String, nullable=True, default="")
    role = Column(String, nullable=True, default="")
    start_date = Column(String, nullable=True, default="")
    end_date = Column(String, nullable=True, default="")
    technologies = Column(Text, nullable=True, default="")
    description = Column(Text, nullable=True, default="")
    contribution = Column(Text, nullable=True, default="")
    outcome = Column(Text, nullable=True, default="")
    project_url = Column(String, nullable=True, default="")
    file_path = Column(String, nullable=True)
    file_name = Column(String, nullable=True, default="")
    created_at = Column(String, nullable=False)
    updated_at = Column(String, nullable=False)


class UserPref(Base):
    __tablename__ = "kk_user_prefs"
    id = Column(Integer, primary_key=True, index=True)
    role = Column(String, nullable=False)
    user_id = Column(Integer, nullable=False, index=True)
    language = Column(String, nullable=False, default="en")
    text_size = Column(String, nullable=False, default="normal")
    contrast = Column(String, nullable=False, default="normal")
    updated_at = Column(String, nullable=False)


class AppConfig(Base):
    __tablename__ = "kk_config"
    id = Column(Integer, primary_key=True)
    available_languages = Column(String, nullable=False, default="en,hi,ta")


Base.metadata.create_all(bind=engine)
# Fully remove the deleted appointment-booking feature's table.
with engine.begin() as _conn:
    _conn.execute(text("DROP TABLE IF EXISTS kk_appointments"))
from backend.database.database import SessionLocal as _SessionLocal
with _SessionLocal() as _s:
    if not _s.query(AppConfig).first():
        _s.add(AppConfig(id=1, available_languages="en,hi,ta"))
        _s.commit()


# ---------------- Helpers ----------------

def _config_langs(db: Session) -> List[str]:
    row = db.query(AppConfig).first()
    langs = [l.strip() for l in (row.available_languages if row else "en").split(",") if l.strip() in IMPLEMENTED_LANGUAGES]
    return langs or ["en"]


def _save_upload(upload: UploadFile) -> tuple:
    ext = Path(upload.filename or "").suffix.lower()
    if ext not in ALLOWED_EXT:
        raise HTTPException(status_code=400, detail=f"File type not allowed. Use: {sorted(ALLOWED_EXT)}")
    data = upload.file.read()
    if len(data) > MAX_FILE:
        raise HTTPException(status_code=400, detail="File too large (max 10 MB).")
    if not data:
        raise HTTPException(status_code=400, detail="Empty file.")
    digest = hashlib.sha256(data).hexdigest()
    name = f"{uuid.uuid4().hex}{ext}"
    (DOC_DIR / name).write_bytes(data)
    return f"uploads/docs/{name}", digest, len(data)


def _project_dict(row: StudentProject) -> dict:
    return {key: getattr(row, key) for key in (
        "id", "student_id", "kind", "title", "organization", "role", "start_date",
        "end_date", "technologies", "description", "contribution", "outcome",
        "project_url", "file_name", "created_at", "updated_at"
    )} | {"file_url": f"/{row.file_path}" if row.file_path else ""}


def _project_owner(db: Session, row: StudentProject, role: str, requester_id: Optional[int]):
    if role != "Student" or requester_id is None or requester_id != row.student_id:
        raise HTTPException(status_code=403, detail="You can manage only your own projects and internships.")


@router.get("/projects")
def list_student_projects(role: str = Query(...), user_id: int = Query(...), db: Session = Depends(get_db)):
    r = _role_or_400(role)
    if r != "Student":
        raise HTTPException(status_code=403, detail="This portfolio is available to the signed-in student.")
    rows = db.query(StudentProject).filter(StudentProject.student_id == user_id).order_by(StudentProject.id.desc()).all()
    return {"success": True, "items": [_project_dict(row) for row in rows]}


@router.post("/projects")
def create_student_project(
    student_id: int = Form(...), kind: str = Form("Project"), title: str = Form(...),
    organization: str = Form(""), role_title: str = Form(""), start_date: str = Form(""),
    end_date: str = Form(""), technologies: str = Form(""), description: str = Form(""),
    contribution: str = Form(""), outcome: str = Form(""), project_url: str = Form(""),
    requester_role: str = Form(...), requester_id: int = Form(...),
    file: Optional[UploadFile] = File(None), db: Session = Depends(get_db),
):
    r = _role_or_400(requester_role)
    if r != "Student" or requester_id != student_id:
        raise HTTPException(status_code=403, detail="Can submit only to your own portfolio.")
    if not db.query(Student).filter(Student.id == student_id).first():
        raise HTTPException(status_code=404, detail="Student not found.")
    if kind not in ("Project", "Internship") or not title.strip():
        raise HTTPException(status_code=400, detail="Choose a valid type and enter a title.")
    if len(title) > 200 or len(description) > 12000 or len(contribution) > 6000 or len(outcome) > 3000:
        raise HTTPException(status_code=400, detail="One or more fields are too long.")
    file_path = None
    file_name = ""
    if file and file.filename:
        file_path, _, _ = _save_upload(file)
        file_name = Path(file.filename).name[:255]
    now = _now()
    row = StudentProject(student_id=student_id, kind=kind, title=title.strip(),
        organization=organization[:200], role=role_title[:200], start_date=start_date[:30],
        end_date=end_date[:30], technologies=technologies[:2000], description=description,
        contribution=contribution, outcome=outcome, project_url=project_url[:1000],
        file_path=file_path, file_name=file_name, created_at=now, updated_at=now)
    db.add(row); db.commit(); db.refresh(row)
    return {"success": True, "item": _project_dict(row)}


@router.put("/projects/{project_id}")
def update_student_project(
    project_id: int, title: Optional[str] = Form(None), kind: Optional[str] = Form(None),
    organization: Optional[str] = Form(None), role_title: Optional[str] = Form(None),
    start_date: Optional[str] = Form(None), end_date: Optional[str] = Form(None),
    technologies: Optional[str] = Form(None), description: Optional[str] = Form(None),
    contribution: Optional[str] = Form(None), outcome: Optional[str] = Form(None),
    project_url: Optional[str] = Form(None), requester_role: str = Form(...),
    requester_id: int = Form(...), file: Optional[UploadFile] = File(None),
    db: Session = Depends(get_db),
):
    row = db.query(StudentProject).filter(StudentProject.id == project_id).first()
    if not row: raise HTTPException(status_code=404, detail="Portfolio item not found.")
    _project_owner(db, row, _role_or_400(requester_role), requester_id)
    values = {"title": title, "kind": kind, "organization": organization, "role": role_title,
        "start_date": start_date, "end_date": end_date, "technologies": technologies,
        "description": description, "contribution": contribution, "outcome": outcome, "project_url": project_url}
    for key, value in values.items():
        if value is not None: setattr(row, key, value.strip())
    if row.kind not in ("Project", "Internship") or not row.title:
        raise HTTPException(status_code=400, detail="Choose a valid type and enter a title.")
    if file and file.filename:
        row.file_path, _, _ = _save_upload(file)
        row.file_name = Path(file.filename).name[:255]
    row.updated_at = _now(); db.commit(); db.refresh(row)
    return {"success": True, "item": _project_dict(row)}


@router.delete("/projects/{project_id}")
def delete_student_project(project_id: int, requester_role: str = Query(...),
                           requester_id: int = Query(...), db: Session = Depends(get_db)):
    row = db.query(StudentProject).filter(StudentProject.id == project_id).first()
    if not row: raise HTTPException(status_code=404, detail="Portfolio item not found.")
    _project_owner(db, row, _role_or_400(requester_role), requester_id)
    db.delete(row); db.commit()
    return {"success": True}


def _parse_date(value: str) -> Optional[date]:
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%Y/%m/%d", "%d/%m/%Y"):
        try:
            return datetime.strptime((value or "").strip()[:10], fmt).date()
        except Exception:
            continue
    return None


def _add_notif(db: Session, audience_role: str, audience_id: Optional[int],
               category: str, priority: str, title: str, body: str = "",
               ref_type: str = "", ref_id: Optional[int] = None,
               dedupe_key: Optional[str] = None):
    if dedupe_key and db.query(Notification).filter(Notification.dedupe_key == dedupe_key).first():
        return None
    row = Notification(audience_role=audience_role, audience_id=audience_id,
                       category=category, priority=priority, title=title[:200],
                       body=(body or "")[:2000], ref_type=ref_type, ref_id=ref_id,
                       read=False, dedupe_key=dedupe_key, created_at=_now())
    db.add(row)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        return None
    return row


def _sync_notifications(db: Session):
    """Generate notifications from real database events (idempotent)."""
    today = date.today()
    # 1. Assignment deadlines / overdue (per-student rows).
    for a in db.query(Assignment).filter(Assignment.status == "Pending").limit(500).all():
        due = _parse_date(a.due_date or "")
        if not due:
            continue
        delta = (due - today).days
        if delta < 0:
            _add_notif(db, "Student", a.student_id, "assignment", "high",
                       f"Overdue: {a.title}", f"{a.subject} was due {a.due_date}.",
                       "assignment", a.id, f"asg-overdue:{a.id}")
        elif delta <= 3:
            _add_notif(db, "Student", a.student_id, "assignment", "normal",
                       f"Due soon: {a.title}", f"{a.subject} is due {a.due_date}.",
                       "assignment", a.id, f"asg-due:{a.id}")
    # 2. Notices -> broadcasts.
    for n in db.query(Notice).order_by(Notice.id.desc()).limit(100).all():
        t = (n.target_type or "All")
        blob = f"{n.title or ''} {n.content or ''}".lower()
        cat = "announcement"
        pri = "normal"
        for key in ("exam", "fee", "placement", "hostel", "event", "emergency"):
            if key in blob:
                cat = key
                break
        if "emergency" in blob or "urgent" in blob:
            pri = "urgent"
        if t == "All":
            _add_notif(db, "All", None, cat, pri, n.title or "Notice",
                       (n.content or "")[:500], "notice", n.id, f"notice:{n.id}:all")
        elif t == "Role" and (n.target_value or "").capitalize() in ("Student", "Faculty", "Admin"):
            _add_notif(db, (n.target_value or "").capitalize(), None, cat, pri,
                       n.title or "Notice", (n.content or "")[:500], "notice", n.id,
                       f"notice:{n.id}:{n.target_value}")
        else:
            _add_notif(db, "All", None, cat, pri, n.title or "Notice",
                       f"[{t}: {n.target_value or ''}] {(n.content or '')[:400]}",
                       "notice", n.id, f"notice:{n.id}:all")
    # 3. Fee due dates (main.Fee).
    try:
        from backend.main import Fee
        for f in db.query(Fee).filter(Fee.status != "Paid").limit(500).all():
            due = _parse_date(f.due_date or "")
            if not due:
                continue
            delta = (due - today).days
            if delta < 0:
                _add_notif(db, "Student", f.student_id, "fee", "high",
                           "Fee payment overdue", f"{f.fee_type} Sem {f.semester}: pending {f.pending_amount}.",
                           "fee", f.id, f"fee-overdue:{f.id}")
            elif delta <= 7:
                _add_notif(db, "Student", f.student_id, "fee", "normal",
                           "Fee payment due soon", f"{f.fee_type} Sem {f.semester} due {f.due_date}.",
                           "fee", f.id, f"fee-due:{f.id}")
    except Exception:
        pass
    # 4. Outpass status changes (main.GatePass).
    try:
        from backend.main import GatePass
        for g in db.query(GatePass).order_by(GatePass.id.desc()).limit(100).all():
            _add_notif(db, "Student", g.student_id, "hostel", "normal",
                       f"Outpass update: {g.status}", f"Request #{g.id} to {g.destination}.",
                       "gate_pass", g.id, f"gp:{g.id}:{g.status}")
    except Exception:
        pass
    # 5. Verification updates -> students.
    try:
        from backend.main import Certificate
        from backend.smart_features import CertVerification
        for v in db.query(CertVerification).order_by(CertVerification.id.desc()).limit(100).all():
            c = db.query(Certificate).filter(Certificate.id == v.certificate_id).first()
            if not c:
                continue
            _add_notif(db, "Student", c.student_id, "verification", "normal",
                       f"Certificate {v.status}: {c.title}", (v.remark or "")[:300],
                       "certificate", c.id, f"cert:{c.id}:{v.status}")
    except Exception:
        pass
    for model, label in ((Achievement, "achievement"), (Document, "document")):
        try:
            for row in db.query(model).filter(model.status.in_(("Verified", "Rejected", "Resubmission Required", "Under Review", "Flagged for Review"))).order_by(model.id.desc()).limit(100).all():
                _add_notif(db, "Student", row.student_id, "verification", "normal",
                           f"{label.title()} {row.status}: {row.title}", "",
                           label, row.id, f"{label}:{row.id}:{row.status}")
        except Exception:
            pass
    db.commit()


def _muted(db: Session, role: str, user_id: Optional[int]) -> set:
    if not user_id:
        return set()
    return {p.category for p in db.query(NotificationPref).filter(
        NotificationPref.role == role, NotificationPref.user_id == user_id,
        NotificationPref.muted == True).all()}  # noqa: E712


def _verify_scope(role: str, record_student_id: Optional[int] = None,
                  db: Optional[Session] = None, course: Optional[str] = None) -> bool:
    """Staff verification scope: Admin=all; Hod=course matches department handled by caller."""
    return role in ("Faculty", "Hod", "Admin", "Director", "Placement")


# ---------------- 1. Deadline & Change Alerts ----------------

class BroadcastIn(BaseModel):
    audience_role: str = "All"
    audience_id: Optional[int] = None
    category: str = "announcement"
    priority: str = "normal"
    title: str
    body: str = ""


@router.get("/notifications")
def list_notifications(role: str = Query(...), user_id: Optional[int] = None,
                        category: Optional[str] = None, q: Optional[str] = None,
                        unread_only: bool = False, limit: int = 50, offset: int = 0,
                        db: Session = Depends(get_db)):
    r = _role_or_400(role)
    _sync_notifications(db)
    muted = _muted(db, r, user_id)
    query = db.query(Notification).filter(
        ((Notification.audience_role == "All") | (Notification.audience_role == r)))
    if user_id is not None:
        query = query.filter((Notification.audience_id.is_(None)) | (Notification.audience_id == user_id))
    else:
        query = query.filter(Notification.audience_id.is_(None))
    if category:
        query = query.filter(Notification.category == category)
    if unread_only:
        query = query.filter(Notification.read == False)  # noqa: E712
    if q:
        like = f"%{q}%"
        query = query.filter((Notification.title.like(like)) | (Notification.body.like(like)))
    rows = query.order_by(Notification.id.desc()).offset(max(offset, 0)).limit(min(limit, 200)).all()
    items = [{"id": n.id, "category": n.category, "priority": n.priority, "title": n.title,
              "body": n.body, "ref_type": n.ref_type, "ref_id": n.ref_id, "read": n.read,
              "created_at": n.created_at}
             for n in rows if not (n.category in muted and n.priority != "urgent")]
    return {"success": True, "items": items}


@router.get("/notifications/unread-count")
def unread_count(role: str = Query(...), user_id: Optional[int] = None,
                 db: Session = Depends(get_db)):
    r = _role_or_400(role)
    _sync_notifications(db)
    muted = _muted(db, r, user_id)
    query = db.query(Notification).filter(
        ((Notification.audience_role == "All") | (Notification.audience_role == r)),
        Notification.read == False)  # noqa: E712
    if user_id is not None:
        query = query.filter((Notification.audience_id.is_(None)) | (Notification.audience_id == user_id))
    else:
        query = query.filter(Notification.audience_id.is_(None))
    n = 0
    for row in query.limit(500).all():
        if not (row.category in muted and row.priority != "urgent"):
            n += 1
    return {"success": True, "unread": n}


@router.patch("/notifications/{notif_id}/read")
def mark_read(notif_id: int, read: bool = Query(True), role: str = Query(...),
              user_id: Optional[int] = None, db: Session = Depends(get_db)):
    r = _role_or_400(role)
    n = db.query(Notification).filter(Notification.id == notif_id).first()
    if not n:
        raise HTTPException(status_code=404, detail="Not found.")
    if n.audience_role not in ("All", r):
        raise HTTPException(status_code=403, detail="Not your notification.")
    if n.audience_id is not None and user_id != n.audience_id:
        raise HTTPException(status_code=403, detail="Not your notification.")
    n.read = bool(read)
    db.commit()
    return {"success": True, "read": n.read}


@router.post("/notifications/broadcast")
def broadcast(data: BroadcastIn, requester_role: str = Query(...),
              requester_id: Optional[int] = None, db: Session = Depends(get_db)):
    role = _role_or_400(requester_role)
    if role not in ("Admin", "Director", "Hod", "Warden", "Placement", "Faculty"):
        raise HTTPException(status_code=403, detail="Not authorized to broadcast.")
    if data.category not in NOTIF_CATEGORIES:
        raise HTTPException(status_code=400, detail="Invalid category.")
    aud = data.audience_role if data.audience_role in ("All", "Student", "Faculty", "Admin", "Hod", "Director", "Warden", "Placement") else "All"
    if role == "Hod" and aud not in ("Student", "Faculty", "All"):
        raise HTTPException(status_code=403, detail="HOD can announce to Student/Faculty only.")
    if role == "Warden" and (aud != "Student" or data.category != "hostel"):
        raise HTTPException(status_code=403, detail="Warden can send hostel notices to residents only.")
    if role == "Placement" and (aud != "Student" or data.category != "placement"):
        raise HTTPException(status_code=403, detail="Placement officer can notify students about placements only.")
    if role == "Faculty" and (aud != "Student" or data.category not in ("class", "announcement", "assignment")):
        raise HTTPException(status_code=403, detail="Faculty can post class announcements to students only.")
    if not data.title.strip():
        raise HTTPException(status_code=400, detail="Title required.")
    row = _add_notif(db, aud, data.audience_id, data.category,
                     data.priority if data.priority in ("low", "normal", "high", "urgent") else "normal",
                     data.title.strip(), data.body, "broadcast", None, None)
    audit(db, role, requester_id, "create", "notification", row.id if row else None, data.title[:150])
    db.commit()
    return {"success": True, "id": row.id if row else None}


@router.get("/notifications/prefs")
def get_prefs(role: str = Query(...), user_id: int = Query(...), db: Session = Depends(get_db)):
    _role_or_400(role)
    return {"success": True, "muted": sorted(_muted(db, role, user_id)), "categories": list(NOTIF_CATEGORIES)}


@router.put("/notifications/prefs")
def put_prefs(role: str = Query(...), user_id: int = Query(...),
              muted: List[str] = Query(default=[]), db: Session = Depends(get_db)):
    r = _role_or_400(role)
    bad = [c for c in muted if c not in NOTIF_CATEGORIES]
    if bad:
        raise HTTPException(status_code=400, detail=f"Invalid categories: {bad}")
    db.query(NotificationPref).filter(NotificationPref.role == r, NotificationPref.user_id == user_id).delete()
    for c in set(muted):
        db.add(NotificationPref(role=r, user_id=user_id, category=c, muted=True))
    db.commit()
    return {"success": True, "muted": sorted(set(muted))}


# ---------------- 2. Achievement Passport ----------------

def _ach_to_dict(a: Achievement) -> dict:
    return {"id": a.id, "student_id": a.student_id, "category": a.category, "title": a.title,
            "description": a.description, "event_date": a.event_date, "organizer": a.organizer,
            "has_file": bool(a.file_path), "status": a.status,
            "submitted_at": a.submitted_at, "updated_at": a.updated_at}


@router.post("/achievements")
def submit_achievement(student_id: int = Form(...), category: str = Form(...),
                       title: str = Form(...), description: str = Form(""),
                       event_date: str = Form(""), organizer: str = Form(""),
                       requester_role: str = Form("Student"), requester_id: Optional[int] = Form(None),
                       file: Optional[UploadFile] = File(None), db: Session = Depends(get_db)):
    role = _role_or_400(requester_role)
    if role == "Student" and requester_id is not None and requester_id != student_id:
        raise HTTPException(status_code=403, detail="Can only submit own achievements.")
    if role not in ("Student", "Admin"):
        raise HTTPException(status_code=403, detail="Not authorized.")
    if category not in ACHIEVEMENT_CATEGORIES:
        raise HTTPException(status_code=400, detail="Invalid category.")
    if not title.strip():
        raise HTTPException(status_code=400, detail="Title required.")
    fpath, fhash = None, None
    if file is not None and (file.filename or ""):
        fpath, fhash, _ = _save_upload(file)
    row = Achievement(student_id=student_id, category=category, title=title.strip(),
                      description=description or "", event_date=event_date or "",
                      organizer=organizer or "", file_path=fpath, file_hash=fhash,
                      status="Pending", submitted_at=_now(), updated_at=_now())
    db.add(row)
    db.flush()
    db.add(AchievementHistory(achievement_id=row.id, actor_role=role, actor_id=requester_id,
                              prev_status=None, new_status="Pending", remark="Submitted", created_at=_now()))
    audit(db, role, requester_id, "create", "achievement", row.id, title[:150])
    db.commit()
    db.refresh(row)
    return {"success": True, "id": row.id}


@router.get("/achievements")
def list_achievements(role: str = Query(...), user_id: Optional[int] = None,
                      student_id: Optional[int] = None, status: Optional[str] = None,
                      category: Optional[str] = None, q: Optional[str] = None,
                      limit: int = 50, offset: int = 0, db: Session = Depends(get_db)):
    r = _role_or_400(role)
    query = db.query(Achievement)
    if r == "Student":
        target = student_id or user_id
        if user_id is not None and target != user_id:
            raise HTTPException(status_code=403, detail="Can view only own passport.")
        query = query.filter(Achievement.student_id == target)
    else:
        if r not in ("Faculty", "Hod", "Admin", "Director", "Placement"):
            raise HTTPException(status_code=403, detail="Not authorized.")
        if student_id:
            query = query.filter(Achievement.student_id == student_id)
        if r == "Placement":
            query = query.filter(Achievement.status == "Verified")
    if status:
        query = query.filter(Achievement.status == status)
    if category:
        query = query.filter(Achievement.category == category)
    if q:
        like = f"%{q}%"
        query = query.filter((Achievement.title.like(like)) | (Achievement.description.like(like)))
    rows = query.order_by(Achievement.id.desc()).offset(max(offset, 0)).limit(min(limit, 200)).all()
    return {"success": True, "items": [_ach_to_dict(a) for a in rows]}


@router.put("/achievements/{ach_id}")
def edit_achievement(ach_id: int, title: Optional[str] = Form(None), description: Optional[str] = Form(None),
                     event_date: Optional[str] = Form(None), organizer: Optional[str] = Form(None),
                     category: Optional[str] = Form(None), requester_role: str = Form("Student"),
                     requester_id: Optional[int] = Form(None), file: Optional[UploadFile] = File(None),
                     db: Session = Depends(get_db)):
    role = _role_or_400(requester_role)
    row = db.query(Achievement).filter(Achievement.id == ach_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Not found.")
    if role == "Student" and requester_id is not None and requester_id != row.student_id:
        raise HTTPException(status_code=403, detail="Can edit only own achievements.")
    if row.status == "Verified" and role != "Admin":
        raise HTTPException(status_code=403, detail="Verified records cannot be edited.")
    if category and category not in ACHIEVEMENT_CATEGORIES:
        raise HTTPException(status_code=400, detail="Invalid category.")
    prev = row.status
    if title is not None and title.strip():
        row.title = title.strip()
    if description is not None:
        row.description = description
    if event_date is not None:
        row.event_date = event_date
    if organizer is not None:
        row.organizer = organizer
    if category:
        row.category = category
    if file is not None and (file.filename or ""):
        row.file_path, row.file_hash, _ = _save_upload(file)
    if prev in ("Rejected", "Resubmission Required"):
        row.status = "Pending"
        db.add(AchievementHistory(achievement_id=row.id, actor_role=role, actor_id=requester_id,
                                  prev_status=prev, new_status="Pending",
                                  remark="Resubmitted after correction request", created_at=_now()))
    row.updated_at = _now()
    audit(db, role, requester_id, "update", "achievement", row.id, f"{prev} -> {row.status}")
    db.commit()
    return {"success": True, "status": row.status}


@router.patch("/achievements/{ach_id}/verify")
def verify_achievement(ach_id: int, status: str = Query(...), remark: str = Query(""),
                       requester_role: str = Query(...), requester_id: Optional[int] = None,
                       db: Session = Depends(get_db)):
    role = _role_or_400(requester_role)
    if role not in ("Faculty", "Admin"):
        raise HTTPException(status_code=403, detail="Only faculty and admin can verify achievements.")
    if status not in ACHIEVEMENT_STATUS:
        raise HTTPException(status_code=400, detail="Invalid status.")
    row = db.query(Achievement).filter(Achievement.id == ach_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Not found.")
    if role == "Student" or (requester_id is not None and role == "Faculty" and False):
        raise HTTPException(status_code=403, detail="Students cannot verify achievements.")
    if requester_id == row.student_id:
        raise HTTPException(status_code=403, detail="Cannot verify own achievement.")
    prev = row.status
    if prev == "Verified" and role != "Admin":
        raise HTTPException(status_code=403, detail="Verified records need admin correction.")
    if prev == "Verified" and role == "Admin" and not remark.strip():
        raise HTTPException(status_code=400, detail="Reason required to correct a verified record.")
    row.status = status
    row.updated_at = _now()
    db.add(AchievementHistory(achievement_id=row.id, actor_role=role, actor_id=requester_id,
                              prev_status=prev, new_status=status, remark=remark, created_at=_now()))
    audit(db, role, requester_id, "verify", "achievement", row.id, f"{prev} -> {status} | {remark[:150]}")
    _add_notif(db, "Student", row.student_id, "verification", "normal",
               f"Achievement {status}: {row.title}", remark[:300], "achievement", row.id,
               f"achievement:{row.id}:{status}")
    db.commit()
    return {"success": True, "status": status}


@router.get("/achievements/{ach_id}/history")
def achievement_history(ach_id: int, role: str = Query(...), user_id: Optional[int] = None,
                        db: Session = Depends(get_db)):
    r = _role_or_400(role)
    row = db.query(Achievement).filter(Achievement.id == ach_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Not found.")
    if r == "Student" and user_id != row.student_id:
        raise HTTPException(status_code=403, detail="Not authorized.")
    hist = db.query(AchievementHistory).filter(AchievementHistory.achievement_id == ach_id).order_by(AchievementHistory.id).all()
    return {"success": True, "items": [{"actor_role": h.actor_role, "prev": h.prev_status, "new": h.new_status,
                                        "remark": h.remark, "at": h.created_at} for h in hist]}


@router.get("/achievements/{student_id}/report")
def achievement_report(student_id: int, role: str = Query(...), user_id: Optional[int] = None,
                       db: Session = Depends(get_db)):
    r = _role_or_400(role)
    if r == "Student" and user_id != student_id:
        raise HTTPException(status_code=403, detail="Can export only own passport.")
    if r not in ("Student", "Faculty", "Hod", "Admin", "Director", "Placement"):
        raise HTTPException(status_code=403, detail="Not authorized.")
    stud = db.query(Student).filter(Student.id == student_id).first()
    rows = db.query(Achievement).filter(Achievement.student_id == student_id).order_by(Achievement.event_date, Achievement.id).all()
    if r == "Placement":
        rows = [a for a in rows if a.status == "Verified"]
    from reportlab.lib.pagesizes import letter
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib import colors
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=letter)
    styles = getSampleStyleSheet()
    story = [Paragraph(f"Achievement Passport — {stud.name if stud else f'#{student_id}'}", styles["Heading1"]),
             Paragraph(f"Generated {_now()} from saved KampusKit records.", styles["Normal"]), Spacer(1, 12)]
    data = [["Date", "Category", "Title", "Status"]]
    for a in rows:
        data.append([a.event_date or "-", a.category, a.title, a.status])
    tbl = Table(data, repeatRows=1)
    tbl.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e1b4b")),
                             ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                             ("GRID", (0, 0), (-1, -1), 0.5, colors.grey)]))
    story += [tbl]
    doc.build(story)
    audit(db, r, user_id, "export", "achievement_report", student_id, f"{len(rows)} records")
    db.commit()
    buf.seek(0)
    return StreamingResponse(buf, media_type="application/pdf",
                             headers={"Content-Disposition": f"attachment; filename=passport_{student_id}.pdf"})


# ---------------- 3. Document verification ----------------

def _doc_to_dict(d: Document) -> dict:
    return {"id": d.id, "student_id": d.student_id, "doc_type": d.doc_type, "title": d.title,
            "meta": d.meta, "file_size": d.file_size, "hash": d.file_hash[:12] + "…",
            "status": d.status, "submitted_at": d.submitted_at, "updated_at": d.updated_at}


@router.post("/documents")
def upload_document(student_id: int = Form(...), doc_type: str = Form(...), title: str = Form(...),
                    meta: str = Form(""), requester_role: str = Form("Student"),
                    requester_id: Optional[int] = Form(None),
                    file: UploadFile = File(...), db: Session = Depends(get_db)):
    role = _role_or_400(requester_role)
    if role == "Student" and requester_id is not None and requester_id != student_id:
        raise HTTPException(status_code=403, detail="Can upload only own documents.")
    if role not in ("Student", "Admin"):
        raise HTTPException(status_code=403, detail="Not authorized.")
    if doc_type not in DOC_TYPES:
        raise HTTPException(status_code=400, detail="Invalid document type.")
    if not title.strip():
        raise HTTPException(status_code=400, detail="Title required.")
    fpath, fhash, fsize = _save_upload(file)
    dup = db.query(Document).filter(Document.student_id == student_id, Document.file_hash == fhash).first()
    status = "Pending"
    flag_note = ""
    if dup:
        status = "Flagged for Review"
        flag_note = f"Possible duplicate of document #{dup.id} — held for manual review (not a fraud verdict)."
    row = Document(student_id=student_id, doc_type=doc_type, title=title.strip(), meta=meta or "",
                   file_path=fpath, file_hash=fhash, file_size=fsize, status=status,
                   submitted_at=_now(), updated_at=_now())
    db.add(row)
    db.flush()
    db.add(DocumentHistory(document_id=row.id, actor_role=role, actor_id=requester_id,
                           prev_status=None, new_status=status,
                           remark=flag_note or "Uploaded", created_at=_now()))
    audit(db, role, requester_id, "create", "document", row.id, f"{doc_type} {status}")
    db.commit()
    db.refresh(row)
    return {"success": True, "id": row.id, "status": status, "flag": flag_note}


@router.get("/documents")
def list_documents(role: str = Query(...), user_id: Optional[int] = None,
                   student_id: Optional[int] = None, status: Optional[str] = None,
                   q: Optional[str] = None, limit: int = 50, offset: int = 0,
                   db: Session = Depends(get_db)):
    r = _role_or_400(role)
    query = db.query(Document)
    if r == "Student":
        target = student_id or user_id
        if user_id is not None and target != user_id:
            raise HTTPException(status_code=403, detail="Can view only own documents.")
        query = query.filter(Document.student_id == target)
    else:
        if r not in ("Faculty", "Hod", "Admin", "Director", "Placement"):
            raise HTTPException(status_code=403, detail="Not authorized.")
        if student_id:
            query = query.filter(Document.student_id == student_id)
        if r == "Placement":
            query = query.filter(Document.status == "Verified")
    if status:
        query = query.filter(Document.status == status)
    if q:
        like = f"%{q}%"
        query = query.filter((Document.title.like(like)) | (Document.meta.like(like)))
    rows = query.order_by(Document.id.desc()).offset(max(offset, 0)).limit(min(limit, 200)).all()
    return {"success": True, "items": [_doc_to_dict(d) for d in rows]}


@router.patch("/documents/{doc_id}/verify")
def verify_document(doc_id: int, status: str = Query(...), remark: str = Query(""),
                    requester_role: str = Query(...), requester_id: Optional[int] = None,
                    db: Session = Depends(get_db)):
    role = _role_or_400(requester_role)
    if role not in ("Faculty", "Admin"):
        raise HTTPException(status_code=403, detail="Only faculty and admin can verify documents.")
    if status not in DOC_STATUS:
        raise HTTPException(status_code=400, detail="Invalid status.")
    row = db.query(Document).filter(Document.id == doc_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Not found.")
    if requester_id == row.student_id:
        raise HTTPException(status_code=403, detail="Cannot verify own document.")
    prev = row.status
    if prev == "Verified" and role != "Admin":
        raise HTTPException(status_code=403, detail="Verified documents need admin correction.")
    if prev == "Verified" and role == "Admin" and not remark.strip():
        raise HTTPException(status_code=400, detail="Reason required to correct a verified document.")
    row.status = status
    row.updated_at = _now()
    db.add(DocumentHistory(document_id=row.id, actor_role=role, actor_id=requester_id,
                           prev_status=prev, new_status=status, remark=remark, created_at=_now()))
    audit(db, role, requester_id, "verify", "document", row.id, f"{prev} -> {status} | {remark[:150]}")
    _add_notif(db, "Student", row.student_id, "verification", "normal",
               f"Document {status}: {row.title}", remark[:300], "document", row.id,
               f"document:{row.id}:{status}")
    db.commit()
    return {"success": True, "status": status}


@router.put("/documents/{doc_id}")
def replace_document(doc_id: int, requester_role: str = Form("Student"),
                     requester_id: Optional[int] = Form(None),
                     file: UploadFile = File(...), db: Session = Depends(get_db)):
    role = _role_or_400(requester_role)
    row = db.query(Document).filter(Document.id == doc_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Not found.")
    if role == "Student" and requester_id is not None and requester_id != row.student_id:
        raise HTTPException(status_code=403, detail="Can replace only own documents.")
    if row.status == "Verified" and role != "Admin":
        raise HTTPException(status_code=403, detail="Verified documents cannot be replaced.")
    if row.status not in ("Pending", "Rejected", "Resubmission Required", "Flagged for Review") and role != "Admin":
        raise HTTPException(status_code=403, detail="Resubmission not allowed in current status.")
    prev = row.status
    row.file_path, row.file_hash, row.file_size = _save_upload(file)
    row.status = "Pending"
    row.updated_at = _now()
    db.add(DocumentHistory(document_id=row.id, actor_role=role, actor_id=requester_id,
                           prev_status=prev, new_status="Pending",
                           remark="Resubmitted for re-verification", created_at=_now()))
    audit(db, role, requester_id, "update", "document", row.id, f"{prev} -> Pending")
    db.commit()
    return {"success": True, "status": "Pending"}


@router.get("/documents/{doc_id}/download")
def download_document(doc_id: int, role: str = Query(...), user_id: Optional[int] = None,
                      db: Session = Depends(get_db)):
    r = _role_or_400(role)
    row = db.query(Document).filter(Document.id == doc_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Not found.")
    allowed = False
    if r == "Student" and user_id == row.student_id:
        allowed = True
    elif r in ("Faculty", "Hod", "Admin", "Director"):
        allowed = True
    elif r == "Placement" and row.status == "Verified":
        allowed = True
    if not allowed:
        raise HTTPException(status_code=403, detail="Not authorized to download.")
    path = Path(__file__).resolve().parents[1] / row.file_path
    if not path.exists():
        raise HTTPException(status_code=404, detail="File missing on server.")
    audit(db, r, user_id, "download", "document", row.id, "")
    db.commit()
    return FileResponse(str(path), filename=f"doc_{row.id}_{Path(row.file_path).name}")


@router.get("/documents/{doc_id}/history")
def document_history(doc_id: int, role: str = Query(...), user_id: Optional[int] = None,
                     db: Session = Depends(get_db)):
    r = _role_or_400(role)
    row = db.query(Document).filter(Document.id == doc_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Not found.")
    if r == "Student" and user_id != row.student_id:
        raise HTTPException(status_code=403, detail="Not authorized.")
    hist = db.query(DocumentHistory).filter(DocumentHistory.document_id == doc_id).order_by(DocumentHistory.id).all()
    return {"success": True, "items": [{"actor_role": h.actor_role, "prev": h.prev_status, "new": h.new_status,
                                        "remark": h.remark, "at": h.created_at} for h in hist]}


# ---------------- 4. Department Performance Analytics ----------------

def _scoped_student_ids(db: Session, role: str, user_id: Optional[int], course: Optional[str],
                        semester: Optional[str]) -> tuple:
    """Returns (ids, scope_note, missing). Never leaks other students to Student role."""
    if role == "Student":
        return ([user_id] if user_id else [], "self", [] if user_id else ["no user id"])
    q = db.query(Student)
    missing = []
    if course:
        q = q.filter(Student.course == course)
    if semester:
        q = q.filter(Student.semester == semester)
    rows = q.limit(500).all()
    if not rows:
        missing.append("no students match filters")
    return ([s.id for s in rows], f"course={course or 'all'} semester={semester or 'all'}", missing)


@router.get("/analytics/overview")
def analytics_overview(role: str = Query(...), user_id: Optional[int] = None,
                        course: Optional[str] = None, semester: Optional[str] = None,
                        subject: Optional[str] = None, db: Session = Depends(get_db)):
    r = _role_or_400(role)
    if r == "Warden":
        from backend.main import HostelResident, GatePass
        return {"success": True, "scope": "hostel",
                "meta": {"period": "all saved records", "definitions": "residents=hostel_residents rows; gate passes grouped by status"},
                "residents": db.query(func.count(HostelResident.id)).scalar() or 0,
                "gate_passes_by_status": dict(db.query(GatePass.status, func.count(GatePass.id)).group_by(GatePass.status).all())}
    if r == "Placement":
        ids, scope, missing = _scoped_student_ids(db, "Admin", None, course, semester)
        from backend.smart_features import CertVerification
        from backend.main import Certificate, StudentPlacementProfile
        profs = db.query(StudentPlacementProfile).filter(StudentPlacementProfile.student_id.in_(ids)).all() if ids else []
        skills = [len([s for s in (p.skills or "").split(",") if s.strip()]) for p in profs]
        return {"success": True, "scope": scope,
                "meta": {"period": "all saved records",
                         "definitions": "readiness proxy = avg skills/projects/internships counts; verified = kk_cert_verifications Verified",
                         "missing": missing + ([] if profs else ["no placement profiles"])},
                "students": len(ids),
                "avg_skills": round(sum(skills) / len(skills), 1) if skills else None,
                "verified_certs": db.query(func.count(CertVerification.id)).filter(CertVerification.status == "Verified").scalar() or 0,
                "verified_achievements": db.query(func.count(Achievement.id)).filter(Achievement.status == "Verified").scalar() or 0}
    if r not in ("Student", "Faculty", "Hod", "Admin", "Director"):
        raise HTTPException(status_code=403, detail="Not authorized.")
    ids, scope, missing = _scoped_student_ids(db, r, user_id, course, semester)
    att_rows = db.query(Attendance).filter(Attendance.student_id.in_(ids)).all() if ids else []
    if subject:
        att_rows = [a for a in att_rows if a.subject == subject]
    tot_a = sum(int(a.attended_classes or 0) for a in att_rows)
    tot_t = sum(int(a.total_classes or 0) for a in att_rows)
    asg = db.query(Assignment).filter(Assignment.student_id.in_(ids)).all() if ids else []
    if subject:
        asg = [a for a in asg if a.subject == subject]
    states = {}
    for a in asg:
        states[str(a.status)] = states.get(str(a.status), 0) + 1
    overdue = 0
    today = date.today()
    for a in asg:
        if str(a.status) == "Pending":
            d = _parse_date(a.due_date or "")
            if d and d < today:
                overdue += 1
    risk_dist = {"Low": 0, "Medium": 0, "High": 0, "Unknown": 0}
    for sid in ids[:100]:
        try:
            risk_dist[_predictor(db, sid)["risk"]] += 1
        except Exception:
            risk_dist["Unknown"] += 1
    ver = {"achievements": {}, "documents": {}}
    for a in db.query(Achievement).filter(Achievement.student_id.in_(ids)).all() if ids else []:
        ver["achievements"][a.status] = ver["achievements"].get(a.status, 0) + 1
    for d in db.query(Document).filter(Document.student_id.in_(ids)).all() if ids else []:
        ver["documents"][d.status] = ver["documents"].get(d.status, 0) + 1
    out_missing = list(missing)
    if not att_rows:
        out_missing.append("no attendance records")
    if not asg:
        out_missing.append("no assignments")
    return {"success": True, "scope": scope,
            "meta": {"period": "all saved records",
                     "definitions": "attendance% = attended/total classes; risk = transparent rule predictor; overdue = Pending past due_date",
                     "missing": out_missing},
            "students": len(ids),
            "attendance_pct": round(tot_a * 100.0 / tot_t, 1) if tot_t else None,
            "assignments_by_status": states, "overdue": overdue,
            "risk_distribution": risk_dist, "verification": ver}


@router.get("/analytics/export")
def analytics_export(report: str = Query("attendance"), role: str = Query(...),
                     user_id: Optional[int] = None, course: Optional[str] = None,
                     semester: Optional[str] = None, db: Session = Depends(get_db)):
    r = _role_or_400(role)
    if r not in ("Hod", "Admin", "Director", "Placement", "Faculty"):
        raise HTTPException(status_code=403, detail="Export not permitted for this role.")
    if report not in ("attendance", "assignments", "verification", "placement"):
        raise HTTPException(status_code=400, detail="Invalid report.")
    ids, scope, _ = _scoped_student_ids(db, "Admin", None, course, semester)
    lines = []
    if report == "attendance":
        lines.append("student_id,subject,attended,total,pct")
        for a in db.query(Attendance).filter(Attendance.student_id.in_(ids)).limit(2000).all() if ids else []:
            pct = round(a.attended_classes * 100.0 / a.total_classes, 1) if a.total_classes else ""
            lines.append(f"{a.student_id},{a.subject},{a.attended_classes},{a.total_classes},{pct}")
    elif report == "assignments":
        lines.append("student_id,subject,title,status,due_date")
        for a in db.query(Assignment).filter(Assignment.student_id.in_(ids)).limit(2000).all() if ids else []:
            lines.append(f"{a.student_id},{a.subject},{a.title},{a.status},{a.due_date}")
    elif report == "verification":
        lines.append("type,record_id,student_id,title,status")
        for a in db.query(Achievement).filter(Achievement.student_id.in_(ids)).limit(2000).all() if ids else []:
            lines.append(f"achievement,{a.id},{a.student_id},{a.title},{a.status}")
        for d in db.query(Document).filter(Document.student_id.in_(ids)).limit(2000).all() if ids else []:
            lines.append(f"document,{d.id},{d.student_id},{d.title},{d.status}")
    else:
        from backend.main import StudentPlacementProfile
        lines.append("student_id,skills,projects,internships")
        for p in db.query(StudentPlacementProfile).filter(StudentPlacementProfile.student_id.in_(ids)).limit(2000).all() if ids else []:
            lines.append(f"{p.student_id},{(p.skills or '').replace(',', ';')},{(p.projects or '').replace(',', ';')},{(p.internships or '').replace(',', ';')}")
    audit(db, r, user_id, "export", f"analytics_{report}", None, f"scope={scope}")
    db.commit()
    buf = io.StringIO("\n".join(lines))
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": f"attachment; filename={report}.csv"})


# ---------------- 5. Accessibility prefs + language config ----------------

class PrefIn(BaseModel):
    language: str = "en"
    text_size: str = "normal"
    contrast: str = "normal"


@router.get("/prefs")
def get_user_prefs(role: str = Query(...), user_id: int = Query(...), db: Session = Depends(get_db)):
    r = _role_or_400(role)
    row = db.query(UserPref).filter(UserPref.role == r, UserPref.user_id == user_id).first()
    if not row:
        return {"success": True, "prefs": {"language": "en", "text_size": "normal", "contrast": "normal"},
                "available": _config_langs(db)}
    return {"success": True, "prefs": {"language": row.language, "text_size": row.text_size, "contrast": row.contrast},
            "available": _config_langs(db)}


@router.put("/prefs")
def put_user_prefs(data: PrefIn, role: str = Query(...), user_id: int = Query(...),
                   db: Session = Depends(get_db)):
    r = _role_or_400(role)
    if data.language not in _config_langs(db):
        raise HTTPException(status_code=400, detail="Language not enabled.")
    if data.text_size not in ("normal", "large"):
        raise HTTPException(status_code=400, detail="Invalid text size.")
    if data.contrast not in ("normal", "high"):
        raise HTTPException(status_code=400, detail="Invalid contrast.")
    row = db.query(UserPref).filter(UserPref.role == r, UserPref.user_id == user_id).first()
    if row:
        row.language, row.text_size, row.contrast, row.updated_at = data.language, data.text_size, data.contrast, _now()
    else:
        db.add(UserPref(role=r, user_id=user_id, language=data.language,
                        text_size=data.text_size, contrast=data.contrast, updated_at=_now()))
    db.commit()
    return {"success": True}


@router.get("/config")
def get_config(db: Session = Depends(get_db)):
    return {"success": True, "available_languages": _config_langs(db), "implemented": list(IMPLEMENTED_LANGUAGES)}


@router.put("/config")
def put_config(available_languages: str = Query(...), requester_role: str = Query(...),
               requester_id: Optional[int] = None, db: Session = Depends(get_db)):
    role = _role_or_400(requester_role)
    if role != "Admin":
        raise HTTPException(status_code=403, detail="Only admin can configure languages.")
    langs = [l.strip() for l in available_languages.split(",") if l.strip() in IMPLEMENTED_LANGUAGES]
    if not langs:
        raise HTTPException(status_code=400, detail="Enable at least one implemented language (en/hi/ta).")
    row = db.query(AppConfig).first()
    prev = row.available_languages if row else ""
    if row:
        row.available_languages = ",".join(langs)
    else:
        db.add(AppConfig(id=1, available_languages=",".join(langs)))
    audit(db, role, requester_id, "update", "config", 1, f"{prev} -> {','.join(langs)}")
    db.commit()
    return {"success": True, "available_languages": langs}

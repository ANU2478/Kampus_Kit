"""KampusKit automatic resume generator.

Aggregates the student's EXISTING records (no duplicate tables, no invented
data): Student, StudentPlacementProfile, Certificates + verifications,
kk_achievements, verified kk_documents. Only new tables are presentation
settings and correction requests. No two-step verification.
"""

import io
import json
import re
from datetime import datetime
from typing import Optional, List, Dict, Any

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy import Column, Integer, String, Text
from sqlalchemy.orm import Session

from backend.database.database import engine, Base, get_db
from backend.models.student import Student
from backend.smart_features import audit, _role_or_400

router = APIRouter(prefix="/resume", tags=["resume"])

TEMPLATES = ("ats", "modern", "technical", "academic")
DEFAULT_ORDER = ["personal", "education", "skills", "projects", "internships",
                 "achievements", "certifications", "links"]


def _now() -> str:
    return datetime.utcnow().isoformat()


class ResumeSettings(Base):
    __tablename__ = "kk_resume_settings"
    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, unique=True, nullable=False, index=True)
    template = Column(String, nullable=False, default="ats")
    section_order = Column(Text, nullable=True, default="")
    hidden_sections = Column(Text, nullable=True, default="")
    show_unverified = Column(Integer, nullable=False, default=0)
    summary_override = Column(Text, nullable=True, default="")
    updated_at = Column(String, nullable=False)


class CorrectionRequest(Base):
    __tablename__ = "kk_correction_requests"
    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, nullable=False, index=True)
    record_type = Column(String, nullable=False)
    record_id = Column(Integer, nullable=True)
    message = Column(Text, nullable=False)
    status = Column(String, nullable=False, default="Open")
    created_at = Column(String, nullable=False)


Base.metadata.create_all(bind=engine)


# ---------------- Aggregation ----------------

def _lines(value: Optional[str]) -> List[str]:
    return [l.strip(" •-\t") for l in str(value or "").replace("\r", "").split("\n") if l.strip(" •-\t")]


def _skills(value: Optional[str]) -> List[str]:
    out = []
    for part in str(value or "").replace("\n", ",").split(","):
        s = part.strip()
        if s and s.lower() not in {x.lower() for x in out}:
            out.append(s)
    return out


def _settings(db: Session, student_id: int) -> ResumeSettings:
    row = db.query(ResumeSettings).filter(ResumeSettings.student_id == student_id).first()
    if not row:
        row = ResumeSettings(student_id=student_id, template="ats", section_order="",
                             hidden_sections="", show_unverified=0,
                             summary_override="", updated_at=_now())
        db.add(row)
        db.commit()
        db.refresh(row)
    return row


def build_resume_data(db: Session, student_id: int) -> Dict[str, Any]:
    from backend.main import StudentPlacementProfile, Certificate
    from backend.smart_features import CertVerification
    from backend.engagement import Achievement, Document

    stud = db.query(Student).filter(Student.id == student_id).first()
    if not stud:
        raise HTTPException(status_code=404, detail="Student not found.")
    prof = db.query(StudentPlacementProfile).filter(
        StudentPlacementProfile.student_id == student_id).first()
    p = prof or {}

    def g(name: str) -> str:
        return str(getattr(p, name, "") or "") if not isinstance(p, dict) else str(p.get(name, "") or "")

    certs = db.query(Certificate).filter(Certificate.student_id == student_id).all()
    ver = {v.certificate_id: v.status for v in db.query(CertVerification).all()}
    achievements = db.query(Achievement).filter(Achievement.student_id == student_id).order_by(Achievement.id.desc()).all()
    verified_docs = db.query(Document).filter(Document.student_id == student_id,
                                              Document.status == "Verified").all()
    st = _settings(db, student_id)
    try:
        order = json.loads(st.section_order or "") or list(DEFAULT_ORDER)
    except Exception:
        order = list(DEFAULT_ORDER)
    order = [s for s in order if s in DEFAULT_ORDER] + [s for s in DEFAULT_ORDER if s not in order]
    try:
        hidden = set(json.loads(st.hidden_sections or "") or [])
    except Exception:
        hidden = set()

    verified_ach = [a for a in achievements if a.status == "Verified"]
    other_ach = [a for a in achievements if a.status != "Verified"]

    sections: Dict[str, Any] = {
        "personal": {
            "name": stud.name, "email": stud.email,
            "phone": g("phone"), "photo": stud.profile_photo or "",
            "college": g("college_name"), "links": {
                "linkedin": g("linkedin_url"), "github": g("github_url"),
                "portfolio": g("portfolio_url"), "other": g("other_links")},
            "summary": (st.summary_override or g("career_objective") or ""),
        },
        "education": {
            "college": g("college_name"), "course": stud.course,
            "semester": stud.semester, "academic_year": g("academic_year"),
            "performance": g("academic_performance"),
        },
        "skills": _skills(g("skills")),
        "projects": _lines(g("projects")),
        "internships": _lines(g("internships")) + _lines(g("experience")),
        "achievements": {
            "verified": [{"title": a.title, "category": a.category, "date": a.event_date,
                          "organizer": a.organizer} for a in verified_ach],
            "other": [{"title": a.title, "category": a.category, "status": a.status} for a in other_ach],
        },
        "certifications": {
            "verified": [{"title": c.title, "type": c.certificate_type, "issued_by": c.issued_by,
                          "date": c.certificate_date} for c in certs if ver.get(c.id) == "Verified"],
            "pending": [{"title": c.title, "type": c.certificate_type,
                         "status": ver.get(c.id, "Pending")} for c in certs if ver.get(c.id) != "Verified"],
            "documents": [{"title": d.title, "type": d.doc_type} for d in verified_docs],
        },
        "links": {"linkedin": g("linkedin_url"), "github": g("github_url"),
                  "portfolio": g("portfolio_url"), "other": g("other_links")},
    }

    checks = [
        ("Phone number", bool(g("phone"))),
        ("Career objective", bool(sections["personal"]["summary"])),
        ("Professional links", any(sections["links"].values())),
        ("College name", bool(g("college_name"))),
        ("Academic performance", bool(g("academic_performance"))),
        ("Skills (3+)", len(sections["skills"]) >= 3),
        ("Projects", bool(sections["projects"])),
        ("Internships / experience", bool(sections["internships"])),
        ("Verified achievements", bool(verified_ach)),
        ("Verified certifications", bool(sections["certifications"]["verified"])),
        ("Profile photo", bool(stud.profile_photo)),
        ("Academic year", bool(g("academic_year"))),
    ]
    done = sum(1 for _, ok in checks if ok)
    missing = [label for label, ok in checks if not ok]
    # Institution-held items the student cannot fill directly.
    if not verified_ach and other_ach:
        missing.append("Achievement verification pending (faculty)")
    if certs and not sections["certifications"]["verified"]:
        missing.append("Certificate verification pending (faculty)")

    return {"student_id": student_id, "template": st.template, "order": order,
            "hidden": sorted(hidden), "show_unverified": bool(st.show_unverified),
            "sections": sections, "completion": round(done * 100.0 / len(checks), 1),
            "populated": done, "total": len(checks), "missing": missing,
            "updated_at": st.updated_at}


def _check_scope(role: str, user_id: Optional[int], student_id: int):
    if role == "Student" and user_id != student_id:
        raise HTTPException(status_code=403, detail="Can access only own resume.")
    if role == "Warden":
        raise HTTPException(status_code=403, detail="Not authorized for resumes.")
    if role not in ("Student", "Faculty", "Hod", "Admin", "Director", "Placement"):
        raise HTTPException(status_code=403, detail="Not authorized.")


@router.get("/data")
def resume_data(student_id: int = Query(...), role: str = Query(...),
                user_id: Optional[int] = None, db: Session = Depends(get_db)):
    r = _role_or_400(role)
    _check_scope(r, user_id, student_id)
    return {"success": True, "resume": build_resume_data(db, student_id)}


class ProfileUpdate(BaseModel):
    student_id: int
    phone: Optional[str] = None
    college_name: Optional[str] = None
    academic_year: Optional[str] = None
    linkedin_url: Optional[str] = None
    github_url: Optional[str] = None
    portfolio_url: Optional[str] = None
    other_links: Optional[str] = None
    career_objective: Optional[str] = None
    skills: Optional[str] = None
    projects: Optional[str] = None
    internships: Optional[str] = None
    experience: Optional[str] = None
    achievements: Optional[str] = None
    academic_performance: Optional[str] = None
    template: Optional[str] = None
    section_order: Optional[List[str]] = None
    hidden_sections: Optional[List[str]] = None
    show_unverified: Optional[bool] = None
    summary_override: Optional[str] = None


EDITABLE_PROFILE = ("phone", "college_name", "academic_year", "linkedin_url", "github_url",
                    "portfolio_url", "other_links", "career_objective", "skills", "projects",
                    "internships", "experience", "achievements", "academic_performance")


@router.put("/profile")
def update_resume_profile(data: ProfileUpdate, role: str = Query(...),
                          user_id: Optional[int] = None, db: Session = Depends(get_db)):
    from backend.main import StudentPlacementProfile
    r = _role_or_400(role)
    if r != "Student" or (user_id is not None and user_id != data.student_id):
        raise HTTPException(status_code=403, detail="Students can edit only their own resume data.")
    prof = db.query(StudentPlacementProfile).filter(
        StudentPlacementProfile.student_id == data.student_id).first()
    if not prof:
        prof = StudentPlacementProfile(student_id=data.student_id, updated_at=_now())
        db.add(prof)
        db.flush()
    for field in EDITABLE_PROFILE:
        value = getattr(data, field)
        if value is not None:
            if len(value) > 5000:
                raise HTTPException(status_code=400, detail=f"{field} too long.")
            setattr(prof, field, value.strip())
    prof.updated_at = _now()
    st = _settings(db, data.student_id)
    if data.template is not None:
        if data.template not in TEMPLATES:
            raise HTTPException(status_code=400, detail="Invalid template.")
        st.template = data.template
    if data.section_order is not None:
        order = [s for s in data.section_order if s in DEFAULT_ORDER]
        st.section_order = json.dumps(order or DEFAULT_ORDER)
    if data.hidden_sections is not None:
        st.hidden_sections = json.dumps([s for s in data.hidden_sections if s in DEFAULT_ORDER])
    if data.show_unverified is not None:
        st.show_unverified = 1 if data.show_unverified else 0
    if data.summary_override is not None:
        st.summary_override = data.summary_override.strip()[:2000]
    st.updated_at = _now()
    audit(db, r, user_id, "update", "resume_profile", data.student_id, "profile+settings")
    db.commit()
    return {"success": True, "resume": build_resume_data(db, data.student_id)}


class CorrectionIn(BaseModel):
    student_id: int
    record_type: str
    record_id: Optional[int] = None
    message: str


@router.post("/correction-request")
def correction_request(data: CorrectionIn, role: str = Query(...),
                       user_id: Optional[int] = None, db: Session = Depends(get_db)):
    r = _role_or_400(role)
    if r != "Student" or (user_id is not None and user_id != data.student_id):
        raise HTTPException(status_code=403, detail="Can request only for own records.")
    if not data.message.strip():
        raise HTTPException(status_code=400, detail="Message required.")
    row = CorrectionRequest(student_id=data.student_id, record_type=data.record_type[:60],
                            record_id=data.record_id, message=data.message.strip()[:2000],
                            status="Open", created_at=_now())
    db.add(row)
    audit(db, r, user_id, "create", "correction_request", None, f"{data.record_type}: {data.message[:120]}")
    db.commit()
    db.refresh(row)
    return {"success": True, "id": row.id}


@router.get("/correction-requests")
def list_corrections(role: str = Query(...), user_id: Optional[int] = None,
                     status: Optional[str] = None, db: Session = Depends(get_db)):
    r = _role_or_400(role)
    q = db.query(CorrectionRequest)
    if r == "Student":
        q = q.filter(CorrectionRequest.student_id == user_id)
    elif r != "Admin":
        raise HTTPException(status_code=403, detail="Not authorized.")
    if status:
        q = q.filter(CorrectionRequest.status == status)
    rows = q.order_by(CorrectionRequest.id.desc()).limit(200).all()
    return {"success": True, "items": [{"id": x.id, "student_id": x.student_id, "record_type": x.record_type,
                                        "record_id": x.record_id, "message": x.message, "status": x.status,
                                        "created_at": x.created_at} for x in rows]}


@router.patch("/correction-requests/{req_id}")
def resolve_correction(req_id: int, status: str = Query(...), role: str = Query(...),
                       user_id: Optional[int] = None, db: Session = Depends(get_db)):
    r = _role_or_400(role)
    if r != "Admin":
        raise HTTPException(status_code=403, detail="Only admin can resolve.")
    if status not in ("Open", "Resolved"):
        raise HTTPException(status_code=400, detail="Invalid status.")
    row = db.query(CorrectionRequest).filter(CorrectionRequest.id == req_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Not found.")
    prev = row.status
    row.status = status
    audit(db, r, user_id, "update", "correction_request", req_id, f"{prev} -> {status}")
    db.commit()
    return {"success": True}


# ---------------- PDF ----------------

def _safe_filename(name: str) -> str:
    clean = re.sub(r"[^A-Za-z0-9]+", "_", str(name or "Student")).strip("_") or "Student"
    return f"{clean}_Resume.pdf"


def build_resume_pdf_bytes(resume: Dict[str, Any], template: str) -> bytes:
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.units import inch
    from reportlab.lib import colors
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, HRFlowable, Table, TableStyle, PageBreak

    ACCENT = {"ats": colors.HexColor("#1e1b4b"), "modern": colors.HexColor("#6d28d9"),
              "technical": colors.HexColor("#0f766e"), "academic": colors.HexColor("#9a3412")}[template]
    sec = resume["sections"]
    per = sec["personal"]
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("rtitle", parent=styles["Heading1"], fontSize=22,
                                 textColor=ACCENT, spaceAfter=2,
                                 alignment=1 if template in ("ats", "modern") else 0)
    head_style = ParagraphStyle("rhead", parent=styles["Heading2"], fontSize=12,
                                textColor=ACCENT, spaceBefore=10, spaceAfter=4)
    body = ParagraphStyle("rbody", parent=styles["Normal"], fontSize=10, leading=13)
    small = ParagraphStyle("rsmall", parent=styles["Normal"], fontSize=9, leading=11,
                           textColor=colors.HexColor("#4b5563"))

    def esc(x: str) -> str:
        return str(x or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=letter, leftMargin=0.7 * inch, rightMargin=0.7 * inch,
                            topMargin=0.6 * inch, bottomMargin=0.6 * inch,
                            title=f"{per['name']} Resume")
    story = [Paragraph(esc(per["name"]), title_style)]
    contact = " | ".join([c for c in [per["email"], per["phone"]] if c])
    if contact:
        story += [Paragraph(esc(contact), small)]
    linkline = " | ".join([u for u in [sec["links"]["linkedin"], sec["links"]["github"],
                                       sec["links"]["portfolio"]] if u])
    if linkline:
        story += [Paragraph(esc(linkline), small)]
    if template == "modern":
        story += [Spacer(1, 4), HRFlowable(width="100%", thickness=2, color=ACCENT)]
    story += [Spacer(1, 6)]

    order = [s for s in resume.get("order", DEFAULT_ORDER)
             if s not in (resume.get("hidden", []) or []) and s != "personal"]
    if template == "technical":
        order = sorted(order, key=lambda s: {"skills": 0, "projects": 1}.get(s, 9))
    elif template == "academic":
        order = sorted(order, key=lambda s: {"education": 0, "achievements": 1}.get(s, 9))

    def heading(text: str):
        story.append(Paragraph(esc(text).upper(), head_style))
        story.append(HRFlowable(width="100%", thickness=0.7, color=ACCENT))

    if per["summary"]:
        heading("Summary")
        story.append(Paragraph(esc(per["summary"]), body))
    for key in order:
        if key == "education":
            ed = sec["education"]
            heading("Education")
            line = " — ".join([x for x in [ed["college"], ed["course"]] if x]) or "—"
            story.append(Paragraph(esc(line), body))
            sub = ", ".join([x for x in [f"Semester {ed['semester']}" if ed["semester"] else "",
                                         ed["academic_year"]] if x])
            if sub:
                story.append(Paragraph(esc(sub), small))
            if ed["performance"]:
                story.append(Paragraph(esc(ed["performance"]), body))
        elif key == "skills":
            if not sec["skills"]:
                continue
            heading("Skills")
            story.append(Paragraph(esc(", ".join(sec["skills"])), body))
        elif key == "projects":
            if not sec["projects"]:
                continue
            heading("Projects")
            for pr in sec["projects"]:
                story.append(Paragraph(f"• {esc(pr)}", body))
        elif key == "internships":
            if not sec["internships"]:
                continue
            heading("Experience")
            for it in sec["internships"]:
                story.append(Paragraph(f"• {esc(it)}", body))
        elif key == "achievements":
            ach = sec["achievements"]
            items = ach["verified"] + (ach["other"] if resume.get("show_unverified") else [])
            if not items:
                continue
            heading("Achievements")
            for a in items:
                tag = "" if a.get("status", "Verified") == "Verified" else f" ({a.get('status')})"
                extra = f" — {a.get('organizer', '')}" if a.get("organizer") else ""
                story.append(Paragraph(f"• {esc(a['title'])}{esc(extra)}{esc(tag)}", body))
        elif key == "certifications":
            cert = sec["certifications"]
            if not (cert["verified"] or cert["documents"]):
                continue
            heading("Certifications")
            for c in cert["verified"]:
                extra = f" — {c['issued_by']}" if c.get("issued_by") else ""
                story.append(Paragraph(f"• {esc(c['title'])}{esc(extra)} (Verified)", body))
            for d in cert["documents"]:
                story.append(Paragraph(f"• {esc(d['title'])} (Verified document)", body))
        elif key == "links":
            other = sec["links"]["other"]
            if not other:
                continue
            heading("Links")
            story.append(Paragraph(esc(other), body))
    doc.build(story)
    buf.seek(0)
    return buf.getvalue()


@router.get("/pdf")
def resume_pdf(student_id: int = Query(...), role: str = Query(...),
               user_id: Optional[int] = None, template: Optional[str] = None,
               db: Session = Depends(get_db)):
    r = _role_or_400(role)
    _check_scope(r, user_id, student_id)
    if r == "Placement":
        pass  # verified-only view handled below
    resume = build_resume_data(db, student_id)
    tpl = template or resume["template"]
    if tpl not in TEMPLATES:
        raise HTTPException(status_code=400, detail="Invalid template.")
    if r == "Placement":
        # Recruitment view: verified credentials only.
        resume["sections"]["achievements"]["other"] = []
        resume["sections"]["certifications"]["pending"] = []
        resume["show_unverified"] = False
    pdf = build_resume_pdf_bytes(resume, tpl)
    audit(db, r, user_id, "export", "resume_pdf", student_id, tpl)
    db.commit()
    name = _safe_filename(resume["sections"]["personal"]["name"])
    return StreamingResponse(io.BytesIO(pdf), media_type="application/pdf",
                             headers={"Content-Disposition": f"attachment; filename={name}"})

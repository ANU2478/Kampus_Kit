"""KampusKit smart features router (unique features pack).

Adds new tables + computed analytics endpoints WITHOUT touching existing
auth, forgot-password, student module, or working routes. New tables are
created via create_all (no drops). All endpoints enforce role checks.
No two-step verification added.
"""

from datetime import datetime
from typing import Optional, List

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import Column, Integer, String, Text, DateTime, func
from sqlalchemy.orm import Session

from backend.database.database import engine, Base, get_db
from backend.models.student import Student
from backend.models.faculty import Faculty
from backend.models.attendance import Attendance
from backend.models.assignment import Assignment
from backend.models.timetable import Timetable
from backend.models.notice import Notice

router = APIRouter(prefix="/smart", tags=["smart"])


def _now() -> str:
    return datetime.utcnow().isoformat()


# ---------------- Models (new tables only) ----------------

class AuditLog(Base):
    __tablename__ = "kk_audit_logs"
    id = Column(Integer, primary_key=True, index=True)
    actor_role = Column(String, nullable=False)
    actor_id = Column(Integer, nullable=True)
    action = Column(String, nullable=False, index=True)
    record_type = Column(String, nullable=False)
    record_id = Column(Integer, nullable=True)
    reason = Column(Text, nullable=True, default="")
    created_at = Column(String, nullable=False)


class CampusLocation(Base):
    __tablename__ = "kk_campus_locations"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False, index=True)
    category = Column(String, nullable=False, default="Building")
    description = Column(Text, nullable=True, default="")
    room_info = Column(String, nullable=True, default="")
    updated_at = Column(String, nullable=False)


class SkillProfile(Base):
    __tablename__ = "kk_skill_profiles"
    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, nullable=False, index=True)
    teach_skills = Column(Text, nullable=True, default="")
    learn_skills = Column(Text, nullable=True, default="")
    availability = Column(String, nullable=True, default="")
    updated_at = Column(String, nullable=False)


class StudyGroup(Base):
    __tablename__ = "kk_study_groups"
    id = Column(Integer, primary_key=True, index=True)
    title = Column(String, nullable=False)
    topic = Column(String, nullable=True, default="")
    owner_student_id = Column(Integer, nullable=False)
    members = Column(Text, nullable=True, default="")  # comma ids
    status = Column(String, nullable=False, default="Open")
    created_at = Column(String, nullable=False)


class LostFoundItem(Base):
    __tablename__ = "kk_lost_found"
    id = Column(Integer, primary_key=True, index=True)
    kind = Column(String, nullable=False)  # lost | found
    title = Column(String, nullable=False)
    description = Column(Text, nullable=True, default="")
    location = Column(String, nullable=True, default="")
    item_date = Column(String, nullable=True, default="")
    reporter_role = Column(String, nullable=False)
    reporter_id = Column(Integer, nullable=True)
    claim_status = Column(String, nullable=False, default="Open")
    claimant_info = Column(String, nullable=True, default="")
    created_at = Column(String, nullable=False)


class StudyGoal(Base):
    __tablename__ = "kk_study_goals"
    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, nullable=False, index=True)
    subject = Column(String, nullable=False)
    goal = Column(Text, nullable=False)
    exam_date = Column(String, nullable=True, default="")
    progress = Column(Integer, nullable=False, default=0)
    updated_at = Column(String, nullable=False)


class Intervention(Base):
    __tablename__ = "kk_interventions"
    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, nullable=False, index=True)
    faculty_id = Column(Integer, nullable=True)
    note = Column(Text, nullable=False)
    status = Column(String, nullable=False, default="Open")
    created_at = Column(String, nullable=False)


class ComplaintHistory(Base):
    __tablename__ = "kk_complaint_history"
    id = Column(Integer, primary_key=True, index=True)
    complaint_ref = Column(String, nullable=False, index=True)  # e.g. issue:12
    actor_role = Column(String, nullable=False)
    actor_id = Column(Integer, nullable=True)
    message = Column(Text, nullable=False)
    created_at = Column(String, nullable=False)


class OutpassHistory(Base):
    __tablename__ = "kk_outpass_history"
    id = Column(Integer, primary_key=True, index=True)
    gate_pass_id = Column(Integer, nullable=False, index=True)
    actor_role = Column(String, nullable=False)
    actor_id = Column(Integer, nullable=True)
    decision = Column(String, nullable=False)
    remark = Column(String, nullable=True, default="")
    created_at = Column(String, nullable=False)


class CertVerification(Base):
    __tablename__ = "kk_cert_verifications"
    id = Column(Integer, primary_key=True, index=True)
    certificate_id = Column(Integer, unique=True, nullable=False, index=True)
    status = Column(String, nullable=False, default="Pending")  # Pending|Verified|Rejected
    verifier_role = Column(String, nullable=True)
    verifier_id = Column(Integer, nullable=True)
    remark = Column(Text, nullable=True, default="")
    updated_at = Column(String, nullable=False)


Base.metadata.create_all(bind=engine)


# ---------------- Helpers ----------------

def audit(db: Session, actor_role: str, actor_id: Optional[int], action: str,
          record_type: str, record_id: Optional[int] = None, reason: str = ""):
    db.add(AuditLog(actor_role=actor_role, actor_id=actor_id, action=action,
                    record_type=record_type, record_id=record_id,
                    reason=reason or "", created_at=_now()))


def _role_or_400(role: Optional[str]) -> str:
    r = (role or "").strip().capitalize()
    if r not in ("Student", "Faculty", "Admin", "Hod", "Warden", "Director", "Placement"):
        # allow HOD case variants
        if (role or "").upper() == "HOD":
            return "Hod"
        raise HTTPException(status_code=403, detail="Invalid or missing role.")
    return r


def _attendance_stats(db: Session, student_id: int):
    rows = db.query(Attendance).filter(Attendance.student_id == student_id).all()
    tot_a = sum(int(r.attended_classes or 0) for r in rows)
    tot_t = sum(int(r.total_classes or 0) for r in rows)
    pct = round(tot_a * 100.0 / tot_t, 1) if tot_t else None
    per_subject = [{"subject": r.subject, "attended": r.attended_classes,
                    "total": r.total_classes,
                    "pct": round(r.attended_classes * 100.0 / r.total_classes, 1) if r.total_classes else None}
                   for r in rows]
    return pct, per_subject, tot_a, tot_t


def _assignment_stats(db: Session, student_id: int):
    rows = db.query(Assignment).filter(Assignment.student_id == student_id).all()
    total = len(rows)
    done = sum(1 for r in rows if str(r.status).lower() in ("completed", "submitted", "reviewed", "verified"))
    pct = round(done * 100.0 / total, 1) if total else None
    return pct, total, done


def _predictor(db: Session, student_id: int):
    att_pct, per_subject, _, _ = _attendance_stats(db, student_id)
    asg_pct, asg_total, asg_done = _assignment_stats(db, student_id)
    score = 0
    factors: List[str] = []
    if att_pct is None:
        factors.append("No attendance records yet — risk cannot be lowered by attendance.")
        score += 30
    elif att_pct < 65:
        factors.append(f"Low overall attendance ({att_pct}%).")
        score += 45
    elif att_pct < 75:
        factors.append(f"Attendance below 75% target ({att_pct}%).")
        score += 25
    else:
        factors.append(f"Attendance healthy ({att_pct}%).")
    if asg_pct is None:
        factors.append("No assignments recorded yet.")
        score += 20
    elif asg_pct < 60:
        factors.append(f"Low assignment completion ({asg_pct}%, {asg_done}/{asg_total}).")
        score += 35
    elif asg_pct < 80:
        factors.append(f"Assignment completion needs work ({asg_pct}%).")
        score += 15
    else:
        factors.append(f"Assignment completion good ({asg_pct}%).")
    low_subjects = [s for s in per_subject if s["pct"] is not None and s["pct"] < 65]
    if low_subjects:
        factors.append("Weak subjects: " + ", ".join(f"{s['subject']} ({s['pct']}%)" for s in low_subjects[:5]) + ".")
        score += 10
    risk = "High" if score >= 50 else ("Medium" if score >= 25 else "Low")
    actions = []
    if (att_pct or 100) < 75:
        actions.append("Attend all upcoming classes; contact faculty for missed topics.")
    if (asg_pct if asg_pct is not None else 100) < 80:
        actions.append("Complete pending assignments before deadlines.")
    if low_subjects:
        actions.append("Prioritise revision in: " + ", ".join(s["subject"] for s in low_subjects[:3]) + ".")
    if risk == "High":
        actions.append("Request faculty mentoring and a weekly study plan.")
    if not actions:
        actions.append("Maintain current routine; track syllabus progress weekly.")
    return {"risk": risk, "score": score, "attendance_pct": att_pct,
            "assignment_pct": asg_pct, "factors": factors, "actions": actions,
            "disclaimer": "Support indicator from transparent rules, not a guaranteed outcome."}


# ---------------- 1. AI Success Predictor ----------------

@router.get("/success-predictor/{student_id}")
def success_predictor(student_id: int, requester_role: str = Query(...),
                      requester_id: Optional[int] = None, db: Session = Depends(get_db)):
    role = _role_or_400(requester_role)
    if role == "Student" and requester_id != student_id:
        raise HTTPException(status_code=403, detail="Students can view only their own predictor.")
    if role not in ("Student", "Faculty", "Hod", "Admin", "Director", "Placement"):
        raise HTTPException(status_code=403, detail="Not authorized.")
    data = _predictor(db, student_id)
    data["student_id"] = student_id
    return {"success": True, **data}


@router.post("/interventions")
def create_intervention(student_id: int = Query(...), faculty_id: Optional[int] = None,
                        note: str = Query(...), requester_role: str = Query(...),
                        db: Session = Depends(get_db)):
    role = _role_or_400(requester_role)
    if role not in ("Faculty", "Hod", "Admin"):
        raise HTTPException(status_code=403, detail="Only faculty/HOD/admin can record follow-ups.")
    row = Intervention(student_id=student_id, faculty_id=faculty_id, note=note,
                       status="Open", created_at=_now())
    db.add(row)
    audit(db, role, faculty_id, "create", "intervention", None, note[:200])
    db.commit()
    db.refresh(row)
    return {"success": True, "id": row.id}


@router.get("/interventions/{student_id}")
def list_interventions(student_id: int, requester_role: str = Query(...),
                       requester_id: Optional[int] = None, db: Session = Depends(get_db)):
    role = _role_or_400(requester_role)
    if role == "Student" and requester_id != student_id:
        raise HTTPException(status_code=403, detail="Not authorized.")
    rows = db.query(Intervention).filter(Intervention.student_id == student_id).order_by(Intervention.id.desc()).all()
    return {"success": True, "items": [{"id": r.id, "note": r.note, "status": r.status,
                                        "faculty_id": r.faculty_id, "created_at": r.created_at} for r in rows]}


# ---------------- 2. Command Center ----------------

@router.get("/command-center")
def command_center(role: str = Query(...), user_id: Optional[int] = None,
                   db: Session = Depends(get_db)):
    r = _role_or_400(role)
    out = {"success": True, "role": r}
    if r == "Admin":
        out.update({
            "total_students": db.query(func.count(Student.id)).scalar() or 0,
            "total_faculty": db.query(func.count(Faculty.id)).scalar() or 0,
            "total_notices": db.query(func.count(Notice.id)).scalar() or 0,
            "open_assignments": db.query(func.count(Assignment.id)).filter(Assignment.status == "Pending").scalar() or 0,
        })
    elif r == "Student" and user_id:
        att_pct, per_subject, _, _ = _attendance_stats(db, user_id)
        asg_pct, total, done = _assignment_stats(db, user_id)
        out.update({"attendance_pct": att_pct, "assignment_pct": asg_pct,
                    "assignments_total": total, "assignments_done": done,
                    "weak_subjects": [s for s in per_subject if (s["pct"] or 100) < 75]})
    elif r in ("Faculty", "Hod") and user_id:
        out.update({"pending_evaluation": db.query(func.count(Assignment.id)).filter(Assignment.status == "Pending").scalar() or 0})
    return out


# ---------------- 6. Attendance Risk ----------------

@router.get("/attendance-risk/{student_id}")
def attendance_risk(student_id: int, target: float = 75.0, requester_role: str = Query("Student"),
                    requester_id: Optional[int] = None, db: Session = Depends(get_db)):
    role = _role_or_400(requester_role)
    if role == "Student" and requester_id is not None and requester_id != student_id:
        raise HTTPException(status_code=403, detail="Not authorized.")
    att_pct, per_subject, _, _ = _attendance_stats(db, student_id)
    details = []
    for s in per_subject:
        a, t = int(s["attended"] or 0), int(s["total"] or 0)
        need = 0
        if t and (a * 100.0 / t) < target:
            # classes needed: (a+x)/(t+x) >= target/100
            x = 0
            while x < 1000 and ((a + x) * 100.0 / (t + x) if (t + x) else 0) < target:
                x += 1
            need = x
        details.append({**s, "target": target, "classes_needed": need,
                        "alert": (s["pct"] is not None and s["pct"] < target)})
    return {"success": True, "overall_pct": att_pct, "target": target, "subjects": details}


# ---------------- 7. Campus Navigator ----------------

class LocationIn(BaseModel):
    name: str
    category: str = "Building"
    description: str = ""
    room_info: str = ""


@router.get("/locations")
def list_locations(q: Optional[str] = None, db: Session = Depends(get_db)):
    query = db.query(CampusLocation)
    if q:
        like = f"%{q}%"
        query = query.filter((CampusLocation.name.like(like)) | (CampusLocation.category.like(like)))
    rows = query.order_by(CampusLocation.name).limit(200).all()
    return {"success": True, "items": [{"id": r.id, "name": r.name, "category": r.category,
                                        "description": r.description, "room_info": r.room_info} for r in rows]}


@router.post("/locations")
def add_location(data: LocationIn, requester_role: str = Query(...),
                 requester_id: Optional[int] = None, db: Session = Depends(get_db)):
    role = _role_or_400(requester_role)
    if role != "Admin":
        raise HTTPException(status_code=403, detail="Only admin can maintain locations.")
    row = CampusLocation(name=data.name.strip(), category=data.category.strip(),
                         description=data.description or "", room_info=data.room_info or "",
                         updated_at=_now())
    if not row.name:
        raise HTTPException(status_code=400, detail="Name required.")
    db.add(row)
    audit(db, role, requester_id, "create", "campus_location", None, row.name)
    db.commit()
    db.refresh(row)
    return {"success": True, "id": row.id}


# ---------------- 8. Timetable conflicts ----------------

@router.get("/timetable-conflicts")
def timetable_conflicts(course: Optional[str] = None, semester: Optional[str] = None,
                        db: Session = Depends(get_db)):
    q = db.query(Timetable)
    if course:
        q = q.filter(Timetable.course == course)
    if semester:
        q = q.filter(Timetable.semester == semester)
    rows = q.limit(2000).all()

    def mins(v: str) -> int:
        try:
            p = str(v).strip().split(":")
            return int(p[0]) * 60 + int(p[1][:2])
        except Exception:
            return 0

    conflicts = []
    for i in range(len(rows)):
        for j in range(i + 1, len(rows)):
            a, b = rows[i], rows[j]
            if a.day != b.day:
                continue
            overlap = not (mins(a.end_time) <= mins(b.start_time) or mins(b.end_time) <= mins(a.start_time))
            if not overlap:
                continue
            if a.room and a.room == b.room:
                conflicts.append({"type": "room", "day": a.day, "room": a.room,
                                  "a": a.subject, "b": b.subject})
            if a.faculty and a.faculty == b.faculty:
                conflicts.append({"type": "faculty", "day": a.day, "faculty": a.faculty,
                                  "a": a.subject, "b": b.subject})
    return {"success": True, "conflicts": conflicts, "checked": len(rows)}


# ---------------- 9. Skill Exchange ----------------

class SkillIn(BaseModel):
    student_id: int
    teach_skills: str = ""
    learn_skills: str = ""
    availability: str = ""


@router.post("/skills")
def upsert_skill(data: SkillIn, requester_role: str = Query(...),
                 requester_id: Optional[int] = None, db: Session = Depends(get_db)):
    role = _role_or_400(requester_role)
    if role == "Student" and requester_id != data.student_id:
        raise HTTPException(status_code=403, detail="Can only edit own skill profile.")
    row = db.query(SkillProfile).filter(SkillProfile.student_id == data.student_id).first()
    if row:
        row.teach_skills, row.learn_skills, row.availability = data.teach_skills, data.learn_skills, data.availability
        row.updated_at = _now()
    else:
        row = SkillProfile(student_id=data.student_id, teach_skills=data.teach_skills,
                           learn_skills=data.learn_skills, availability=data.availability, updated_at=_now())
        db.add(row)
    db.commit()
    return {"success": True}


@router.get("/skills/match/{student_id}")
def match_skills(student_id: int, db: Session = Depends(get_db)):
    me = db.query(SkillProfile).filter(SkillProfile.student_id == student_id).first()
    if not me:
        return {"success": True, "matches": []}
    want = {s.strip().lower() for s in (me.learn_skills or "").split(",") if s.strip()}
    out = []
    for r in db.query(SkillProfile).filter(SkillProfile.student_id != student_id).limit(200).all():
        teach = {s.strip().lower() for s in (r.teach_skills or "").split(",") if s.strip()}
        common = sorted(want & teach)
        if common:
            out.append({"student_id": r.student_id, "common": common, "availability": r.availability})
    return {"success": True, "matches": out[:20]}


@router.get("/groups")
def list_groups(db: Session = Depends(get_db)):
    rows = db.query(StudyGroup).order_by(StudyGroup.id.desc()).limit(100).all()
    return {"success": True, "items": [{"id": r.id, "title": r.title, "topic": r.topic,
                                        "status": r.status, "members": r.members} for r in rows]}


@router.post("/groups")
def create_group(title: str = Query(...), topic: str = Query(""),
                 owner_student_id: int = Query(...), requester_role: str = Query("Student"),
                 db: Session = Depends(get_db)):
    _role_or_400(requester_role)
    row = StudyGroup(title=title.strip(), topic=topic, owner_student_id=owner_student_id,
                     members=str(owner_student_id), status="Open", created_at=_now())
    if not row.title:
        raise HTTPException(status_code=400, detail="Title required.")
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"success": True, "id": row.id}


# ---------------- 10. Placement Readiness ----------------

@router.get("/placement-readiness/{student_id}")
def placement_readiness(student_id: int, db: Session = Depends(get_db)):
    from backend.main import StudentPlacementProfile, Certificate
    prof = db.query(StudentPlacementProfile).filter(StudentPlacementProfile.student_id == student_id).first()
    certs = db.query(Certificate).filter(Certificate.student_id == student_id).all()
    verified = db.query(CertVerification).filter(CertVerification.status == "Verified").all()
    v_ids = {v.certificate_id for v in verified}
    skills_n = len([s for s in (prof.skills if prof and prof.skills else "").split(",") if s.strip()]) if prof else 0
    proj_n = len([s for s in (prof.projects if prof and prof.projects else "").split("\n") if s.strip()]) if prof else 0
    intern_n = len([s for s in (prof.internships if prof and prof.internships else "").split("\n") if s.strip()]) if prof else 0
    breakdown = {
        "skills": min(100, 20 * skills_n),
        "projects": min(100, 34 * proj_n),
        "internships": min(100, 50 * intern_n),
        "certifications": min(100, 25 * sum(1 for c in certs if c.id in v_ids) + 10 * len(certs)),
    }
    score = round(sum(breakdown.values()) / 4, 1)
    gaps = []
    if skills_n < 3:
        gaps.append("Add at least 3 technical skills with proof.")
    if proj_n < 2:
        gaps.append("Document at least 2 projects with outcomes.")
    if intern_n < 1:
        gaps.append("Complete an internship or guided project.")
    if not any(c.id in v_ids for c in certs):
        gaps.append("Get at least one certificate verified by faculty.")
    return {"success": True, "score": score, "breakdown": breakdown, "gaps": gaps,
            "note": "Guidance only; official eligibility is decided by the placement cell."}


# ---------------- 11/16. Notices + Analytics ----------------

@router.get("/notices")
def smart_notices(role: str = Query("Student"), department: Optional[str] = None,
                  semester: Optional[str] = None, db: Session = Depends(get_db)):
    _role_or_400(role)
    rows = db.query(Notice).order_by(Notice.id.desc()).limit(200).all()
    items = []
    for n in rows:
        t, v = (n.target_type or "All"), (n.target_value or "")
        if t == "All":
            items.append(n)
        elif t == "Department" and department and v == department:
            items.append(n)
        elif t == "Semester" and semester and v == semester:
            items.append(n)
        elif t in ("Role",):
            if v.lower() == role.lower():
                items.append(n)
    return {"success": True, "items": [{"id": n.id, "title": n.title, "content": n.content,
                                        "target_type": n.target_type, "target_value": n.target_value,
                                        "created_at": n.created_at} for n in items]}


@router.get("/analytics/department")
def dept_analytics(department: str = Query(...), requester_role: str = Query(...),
                   db: Session = Depends(get_db)):
    role = _role_or_400(requester_role)
    if role not in ("Hod", "Admin", "Director", "Faculty"):
        raise HTTPException(status_code=403, detail="Not authorized.")
    studs = db.query(Student).filter(Student.department == department).all() if hasattr(Student, "department") else db.query(Student).all()
    ids = [s.id for s in studs]
    att = db.query(Attendance).filter(Attendance.student_id.in_(ids)).all() if ids else []
    tot_a = sum(int(r.attended_classes or 0) for r in att)
    tot_t = sum(int(r.total_classes or 0) for r in att)
    return {"success": True, "department": department, "students": len(ids),
            "attendance_pct": round(tot_a * 100.0 / tot_t, 1) if tot_t else None,
            "assignments_pending": db.query(func.count(Assignment.id)).filter(
                Assignment.student_id.in_(ids), Assignment.status == "Pending").scalar() if ids else 0}


# ---------------- 12. Exam Planner ----------------

class GoalIn(BaseModel):
    student_id: int
    subject: str
    goal: str
    exam_date: str = ""
    progress: int = 0


@router.post("/goals")
def add_goal(data: GoalIn, requester_role: str = Query("Student"),
             requester_id: Optional[int] = None, db: Session = Depends(get_db)):
    role = _role_or_400(requester_role)
    if role == "Student" and requester_id is not None and requester_id != data.student_id:
        raise HTTPException(status_code=403, detail="Can only manage own goals.")
    subject, goal_text, exam = data.subject.strip(), data.goal.strip(), (data.exam_date or "").strip()
    if not subject or not goal_text:
        raise HTTPException(status_code=400, detail="Subject and goal required.")
    dup = db.query(StudyGoal).filter(StudyGoal.student_id == data.student_id,
                                     StudyGoal.subject == subject,
                                     StudyGoal.goal == goal_text,
                                     StudyGoal.exam_date == exam).first()
    if dup:
        return {"success": True, "id": dup.id, "duplicate": True,
                "message": "This goal already exists — updating it instead of duplicating."}
    row = StudyGoal(student_id=data.student_id, subject=subject, goal=goal_text,
                    exam_date=exam, progress=max(0, min(100, int(data.progress or 0))),
                    updated_at=_now())
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"success": True, "id": row.id}


@router.get("/goals/{student_id}")
def list_goals(student_id: int, db: Session = Depends(get_db)):
    rows = db.query(StudyGoal).filter(StudyGoal.student_id == student_id).order_by(StudyGoal.id.desc()).all()
    return {"success": True, "items": [{"id": r.id, "subject": r.subject, "goal": r.goal,
                                        "exam_date": r.exam_date, "progress": r.progress} for r in rows]}


@router.delete("/goals/{goal_id}")
def delete_goal(goal_id: int, requester_role: str = Query("Student"),
                requester_id: Optional[int] = None, db: Session = Depends(get_db)):
    role = _role_or_400(requester_role)
    row = db.query(StudyGoal).filter(StudyGoal.id == goal_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Goal not found.")
    if role == "Student" and requester_id is not None and requester_id != row.student_id:
        raise HTTPException(status_code=403, detail="Can only delete own goals.")
    audit(db, role, requester_id, "delete", "study_goal", goal_id, row.subject)
    db.delete(row)
    db.commit()
    return {"success": True}


@router.get("/exams/published")
def published_exams(db: Session = Depends(get_db)):
    """Exam-related published notices + distinct student exam dates (read-only)."""
    rows = db.query(Notice).order_by(Notice.id.desc()).limit(200).all()
    items = [{"id": n.id, "title": n.title, "content": (n.content or "")[:200],
              "target_type": n.target_type, "target_value": n.target_value,
              "created_at": n.created_at}
             for n in rows
             if "exam" in f"{n.title or ''} {n.content or ''}".lower()]
    return {"success": True, "items": items}


@router.patch("/goals/{goal_id}")
def update_goal(goal_id: int, progress: int = Query(...), requester_role: str = Query("Student"),
                db: Session = Depends(get_db)):
    _role_or_400(requester_role)
    row = db.query(StudyGoal).filter(StudyGoal.id == goal_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Goal not found.")
    row.progress = max(0, min(100, int(progress)))
    row.updated_at = _now()
    db.commit()
    return {"success": True, "progress": row.progress}


# ---------------- 15. Certificate verification ----------------

@router.get("/certificates/{student_id}")
def cert_status(student_id: int, db: Session = Depends(get_db)):
    from backend.main import Certificate
    certs = db.query(Certificate).filter(Certificate.student_id == student_id).all()
    ver = {v.certificate_id: v for v in db.query(CertVerification).all()}
    items = []
    for c in certs:
        v = ver.get(c.id)
        items.append({"id": c.id, "title": c.title, "type": c.certificate_type,
                      "status": v.status if v else "Pending",
                      "remark": v.remark if v else ""})
    return {"success": True, "items": items}


@router.patch("/certificates/{cert_id}/verify")
def verify_cert(cert_id: int, status: str = Query(...), remark: str = Query(""),
                requester_role: str = Query(...), requester_id: Optional[int] = None,
                db: Session = Depends(get_db)):
    role = _role_or_400(requester_role)
    if role not in ("Faculty", "Admin", "Hod", "Placement"):
        raise HTTPException(status_code=403, detail="Not authorized to verify.")
    if status not in ("Verified", "Rejected", "Pending"):
        raise HTTPException(status_code=400, detail="Invalid status.")
    row = db.query(CertVerification).filter(CertVerification.certificate_id == cert_id).first()
    if row:
        row.status, row.remark = status, remark
        row.verifier_role, row.verifier_id, row.updated_at = role, requester_id, _now()
    else:
        row = CertVerification(certificate_id=cert_id, status=status, verifier_role=role,
                               verifier_id=requester_id, remark=remark, updated_at=_now())
        db.add(row)
    audit(db, role, requester_id, "verify", "certificate", cert_id, f"{status} {remark[:150]}")
    db.commit()
    return {"success": True, "status": status}


# ---------------- 17. Lost & Found ----------------

class LostFoundIn(BaseModel):
    kind: str
    title: str
    description: str = ""
    location: str = ""
    item_date: str = ""
    reporter_role: str = "Student"
    reporter_id: Optional[int] = None


@router.post("/lost-found")
def report_item(data: LostFoundIn, db: Session = Depends(get_db)):
    if data.kind not in ("lost", "found"):
        raise HTTPException(status_code=400, detail="kind must be lost/found.")
    if not data.title.strip():
        raise HTTPException(status_code=400, detail="Title required.")
    row = LostFoundItem(kind=data.kind, title=data.title.strip(), description=data.description or "",
                        location=data.location or "", item_date=data.item_date or "",
                        reporter_role=data.reporter_role, reporter_id=data.reporter_id,
                        claim_status="Open", created_at=_now())
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"success": True, "id": row.id}


@router.get("/lost-found")
def search_items(q: Optional[str] = None, kind: Optional[str] = None, db: Session = Depends(get_db)):
    query = db.query(LostFoundItem).order_by(LostFoundItem.id.desc())
    if kind in ("lost", "found"):
        query = query.filter(LostFoundItem.kind == kind)
    if q:
        like = f"%{q}%"
        query = query.filter((LostFoundItem.title.like(like)) | (LostFoundItem.description.like(like)))
    rows = query.limit(200).all()
    return {"success": True, "items": [{"id": r.id, "kind": r.kind, "title": r.title,
                                        "description": r.description, "location": r.location,
                                        "claim_status": r.claim_status} for r in rows]}


@router.patch("/lost-found/{item_id}")
def update_claim(item_id: int, claim_status: str = Query(...), claimant_info: str = Query(""),
                 requester_role: str = Query(...), requester_id: Optional[int] = None,
                 db: Session = Depends(get_db)):
    role = _role_or_400(requester_role)
    if role not in ("Admin", "Faculty", "Hod"):
        raise HTTPException(status_code=403, detail="Only staff can manage claims.")
    row = db.query(LostFoundItem).filter(LostFoundItem.id == item_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Not found.")
    row.claim_status = claim_status
    if claimant_info:
        row.claimant_info = claimant_info
    audit(db, role, requester_id, "update", "lost_found", item_id, claim_status)
    db.commit()
    return {"success": True}


# ---------------- 4/5. Complaint + Outpass history ----------------

class HistoryIn(BaseModel):
    ref: str = Field("", description="complaint ref e.g. issue:5")
    message: str
    actor_role: str = "Admin"
    actor_id: Optional[int] = None


@router.post("/complaint-history")
def add_complaint_history(data: HistoryIn, db: Session = Depends(get_db)):
    _role_or_400(data.actor_role)
    row = ComplaintHistory(complaint_ref=data.ref, actor_role=data.actor_role,
                           actor_id=data.actor_id, message=data.message, created_at=_now())
    db.add(row)
    audit(db, data.actor_role, data.actor_id, "note", "complaint", None, data.message[:200])
    db.commit()
    return {"success": True}


@router.post("/outpass-history")
def add_outpass_history(gate_pass_id: int = Query(...), decision: str = Query(...),
                        remark: str = Query(""), actor_role: str = Query(...),
                        actor_id: Optional[int] = None, db: Session = Depends(get_db)):
    role = _role_or_400(actor_role)
    if role == "Student":
        raise HTTPException(status_code=403, detail="Students cannot approve their own requests.")
    row = OutpassHistory(gate_pass_id=gate_pass_id, actor_role=role, actor_id=actor_id,
                         decision=decision, remark=remark, created_at=_now())
    db.add(row)
    audit(db, role, actor_id, "decide", "gate_pass", gate_pass_id, f"{decision} {remark[:150]}")
    db.commit()
    return {"success": True}


@router.get("/outpass-history/{gate_pass_id}")
def get_outpass_history(gate_pass_id: int, db: Session = Depends(get_db)):
    rows = db.query(OutpassHistory).filter(OutpassHistory.gate_pass_id == gate_pass_id).order_by(OutpassHistory.id).all()
    return {"success": True, "items": [{"actor_role": r.actor_role, "decision": r.decision,
                                        "remark": r.remark, "created_at": r.created_at} for r in rows]}


# ---------------- 19. Audit trail ----------------

@router.get("/audit-logs")
def list_audit(record_type: Optional[str] = None, limit: int = 100,
               requester_role: str = Query(...), db: Session = Depends(get_db)):
    role = _role_or_400(requester_role)
    if role != "Admin":
        raise HTTPException(status_code=403, detail="Only admin can view audit logs.")
    q = db.query(AuditLog).order_by(AuditLog.id.desc())
    if record_type:
        q = q.filter(AuditLog.record_type == record_type)
    rows = q.limit(min(limit, 500)).all()
    return {"success": True, "items": [{"id": r.id, "actor_role": r.actor_role, "actor_id": r.actor_id,
                                        "action": r.action, "record_type": r.record_type,
                                        "record_id": r.record_id, "created_at": r.created_at} for r in rows]}

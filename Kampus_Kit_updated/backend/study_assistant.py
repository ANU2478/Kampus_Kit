"""KampusKit Personal Study Assistance module (additive only).

New tables (kk_study_*) + /study router. Reuses:
- FastAPI app, SQLAlchemy Base/engine/get_db
- smart_features.audit + _role_or_400 for RBAC + audit trail
- engage._add_notif for reminder notifications (dedupe, prefs respected)
- study_ai for server-side AI (keys never leave the server)

RBAC:
- Personal records (conversations, plans, uploads, quiz, reminders, prefs):
  only the owning Student (requester_role=Student, requester_id=student_id).
  Faculty/Admin are denied on detail endpoints (403) to protect privacy.
- Faculty: publish official resources, create practice material, view
  aggregate class analytics only.
- Admin: module usage stats + audit logs (via existing /smart/audit-logs).
"""

import hashlib
import json
import re
import uuid
from datetime import datetime, date, timedelta
from pathlib import Path
from typing import Optional, List

from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, File, Form
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import Column, Integer, String, Text, Boolean, func
from sqlalchemy.orm import Session

from backend.database.database import engine, Base, get_db
from backend.models.student import Student
from backend.models.assignment import Assignment
from backend.models.timetable import Timetable
from backend.models.notice import Notice
from backend.smart_features import audit, _role_or_400
from backend.study_ai import (
    get_study_ai_status, tutor_answer, summarize_notes,
    quiz_from_ai, code_help, AIUnavailableError,
)

router = APIRouter(prefix="/study", tags=["study"])

STUDY_DIR = Path(__file__).resolve().parent / "uploads" / "study"
STUDY_DIR.mkdir(parents=True, exist_ok=True)

MAX_STUDY_FILE = 10 * 1024 * 1024
ALLOWED_STUDY_EXT = {".pdf", ".txt", ".md"}
MODES = ("Beginner", "Detailed", "Exam Answer", "Practical Example")
DIFFICULTIES = ("Easy", "Medium", "Hard")
QTYPES = ("MCQ", "Short Answer", "Long Answer", "Programming")
LANGS = ("C", "C++", "Java", "Python")
AI_SETUP_MSG = ("AI provider not configured. Set OPENAI_API_KEY or start local "
                "Ollama (see .env.example). Non-AI study tools below remain available.")


def _now() -> str:
    return datetime.utcnow().isoformat()


# ---------------- Models ----------------

class SAConversation(Base):
    __tablename__ = "kk_study_conversations"
    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, nullable=False, index=True)
    title = Column(String, nullable=False, default="Study chat")
    mode = Column(String, nullable=False, default="Detailed")
    created_at = Column(String, nullable=False)
    updated_at = Column(String, nullable=False)


class SAMessage(Base):
    __tablename__ = "kk_study_messages"
    id = Column(Integer, primary_key=True, index=True)
    conversation_id = Column(Integer, nullable=False, index=True)
    student_id = Column(Integer, nullable=False, index=True)
    role = Column(String, nullable=False)  # user | assistant
    content = Column(Text, nullable=False)
    created_at = Column(String, nullable=False)


class SAPlan(Base):
    __tablename__ = "kk_study_plans"
    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, nullable=False, index=True)
    subject = Column(String, nullable=False, index=True)
    topic = Column(String, nullable=True, default="")
    exam_date = Column(String, nullable=True, default="")
    daily_minutes = Column(Integer, nullable=False, default=60)
    priority = Column(String, nullable=False, default="Medium")
    status = Column(String, nullable=False, default="planned", index=True)
    scheduled_date = Column(String, nullable=False, default="")
    created_at = Column(String, nullable=False)
    updated_at = Column(String, nullable=False)


class SAResource(Base):
    __tablename__ = "kk_study_resources"
    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, nullable=False, index=True)  # 0 = official/shared
    subject = Column(String, nullable=True, default="")
    filename = Column(String, nullable=False)
    stored_path = Column(String, nullable=False)
    file_size = Column(Integer, nullable=False, default=0)
    extracted_chars = Column(Integer, nullable=False, default=0)
    summary = Column(Text, nullable=True, default="")
    is_official = Column(Boolean, nullable=False, default=False)
    published_by_role = Column(String, nullable=True, default="")
    published_by_id = Column(Integer, nullable=True)
    created_at = Column(String, nullable=False)


class SAQuizAttempt(Base):
    __tablename__ = "kk_study_quiz_attempts"
    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, nullable=False, index=True)
    subject = Column(String, nullable=False, index=True)
    topic = Column(String, nullable=True, default="")
    difficulty = Column(String, nullable=False, default="Medium")
    qtype = Column(String, nullable=False, default="MCQ")
    score = Column(Integer, nullable=False, default=0)
    total = Column(Integer, nullable=False, default=0)
    submitted = Column(Boolean, nullable=False, default=False)
    created_at = Column(String, nullable=False)


class SAQuizQuestion(Base):
    __tablename__ = "kk_study_quiz_questions"
    id = Column(Integer, primary_key=True, index=True)
    attempt_id = Column(Integer, nullable=False, index=True)
    question = Column(Text, nullable=False)
    options_json = Column(Text, nullable=True, default="[]")
    correct_answer = Column(Text, nullable=True, default="")
    student_answer = Column(Text, nullable=True, default="")
    is_correct = Column(Boolean, nullable=False, default=False)
    explanation = Column(Text, nullable=True, default="")


class SATopicProgress(Base):
    __tablename__ = "kk_study_topic_progress"
    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, nullable=False, index=True)
    subject = Column(String, nullable=False, index=True)
    topic = Column(String, nullable=False, default="general", index=True)
    attempts = Column(Integer, nullable=False, default=0)
    correct = Column(Integer, nullable=False, default=0)
    accuracy = Column(Integer, nullable=False, default=0)
    updated_at = Column(String, nullable=False)


class SAReminder(Base):
    __tablename__ = "kk_study_reminders"
    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, nullable=False, index=True)
    title = Column(String, nullable=False)
    kind = Column(String, nullable=False, default="revision")
    remind_at = Column(String, nullable=False, index=True)
    is_done = Column(Boolean, nullable=False, default=False)
    created_at = Column(String, nullable=False)


class SAPreference(Base):
    __tablename__ = "kk_study_prefs"
    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, unique=True, nullable=False, index=True)
    reminders_enabled = Column(Boolean, nullable=False, default=True)
    daily_minutes = Column(Integer, nullable=False, default=60)
    updated_at = Column(String, nullable=False)


Base.metadata.create_all(bind=engine)


# ---------------- Helpers ----------------

def _own_or_403(role: str, requester_id: Optional[int], student_id: int):
    """Personal endpoints: only the owning student. Faculty/Admin denied."""
    r = _role_or_400(role)
    if r != "Student":
        raise HTTPException(status_code=403, detail="Only the owning student can access personal study records.")
    if requester_id is not None and int(requester_id) != int(student_id):
        raise HTTPException(status_code=403, detail="You can access only your own study records.")
    if not role or requester_id is None:
        raise HTTPException(status_code=403, detail="Student identity required.")
    return r


def _get_pref(db: Session, student_id: int) -> SAPreference:
    pref = db.query(SAPreference).filter(SAPreference.student_id == student_id).first()
    if not pref:
        pref = SAPreference(student_id=student_id, reminders_enabled=True,
                            daily_minutes=60, updated_at=_now())
        db.add(pref)
        db.commit()
        db.refresh(pref)
    return pref


def _notify(db: Session, student_id: int, title: str, body: str, ref_type: str,
            ref_id: Optional[int], dedupe_key: str):
    from backend.engagement import _add_notif
    pref = db.query(SAPreference).filter(SAPreference.student_id == student_id).first()
    if pref and not pref.reminders_enabled:
        return None  # respect student's preference; record still stored
    return _add_notif(db, "Student", student_id, "announcement", "normal",
                      title[:200], (body or "")[:500], ref_type, ref_id, dedupe_key)


def _extract_text70(stored: Path, ext: str) -> tuple:
    """Return (text, note). Never raises; explains scanned-PDF limits."""
    if ext in (".txt", ".md"):
        try:
            return stored.read_text(encoding="utf-8", errors="ignore")[:60000], ""
        except Exception:
            return "", "Could not read the text file."
    if ext == ".pdf":
        try:
            from pypdf import PdfReader
            reader = PdfReader(str(stored))
            parts = []
            for i, page in enumerate(reader.pages[:30]):
                try:
                    parts.append(page.extract_text() or "")
                except Exception:
                    parts.append("")
            text = "\n".join(parts).strip()[:60000]
            if len(text) < 50:
                return "", ("No readable text found — this PDF is likely scanned images. "
                           "Re-upload a text PDF or .txt/.md, or use OCR externally; "
                           "the file is saved and its name/summary (if any) remain available.")
            return text, ""
        except Exception:
            return "", "Could not parse this PDF. Try a text-based PDF or .txt/.md file."
    return "", "Unsupported file type."


def _extractive_summary(text: str) -> str:
    sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if len(s.strip()) > 30]
    top = sents[:8]
    words = re.findall(r"[A-Za-z][A-Za-z0-9_+\-]{3,}", text)
    freq: dict = {}
    for w in words:
        lw = w.lower()
        if len(lw) > 4:
            freq[lw] = freq.get(lw, 0) + 1
    stop = {"that", "with", "from", "this", "have", "will", "which", "their", "about",
            "there", "these", "those", "when", "where", "would", "could", "should"}
    terms = [w for w, _ in sorted(freq.items(), key=lambda kv: -kv[1]) if w not in stop][:10]
    out = ["Summary (offline, extractive — AI unavailable):", ""]
    out += [f"- {s[:220]}" for s in top[:5]] or ["- (no clear sentences found)"]
    out += ["", "Key terms: " + (", ".join(terms) if terms else "(none detected)"),
            "", "Try: 1) define the key terms above, 2) explain each summary point in your own words, "
            "3) ask your faculty for the official answer key."]
    return "\n".join(out)


TEMPLATE_QUIZ = {
    "DBMS": [("What does ACID stand for in transactions?",
              ["Atomicity, Consistency, Isolation, Durability", "Accuracy, Consistency, Integrity, Durability",
               "Atomicity, Concurrency, Isolation, Data", "Access, Control, Index, Data"],
              "Atomicity, Consistency, Isolation, Durability",
              "ACID guarantees reliable transaction processing."),
             ("Which normal form removes transitive dependencies?",
              ["1NF", "2NF", "3NF", "BCNF"], "3NF",
              "3NF requires 2NF plus no transitive dependency on the key."),
             ("In DBMS, what is a primary key?",
              ["A unique identifier for each row", "Any indexed column",
               "A foreign reference", "A sorted column"],
              "A unique identifier for each row",
              "Primary keys uniquely identify rows and cannot be null.")],
    "OS": [("What is thrashing in operating systems?",
            ["Excessive paging with little useful work", "CPU overheating",
             "Disk fragmentation", "Deadlock of all processes"],
            "Excessive paging with little useful work",
            "Thrashing happens when the working set exceeds available frames."),
           ("Which scheduling algorithm can cause starvation?",
            ["Round Robin", "Shortest Job First", "FCFS", "Multilevel feedback with aging off"],
            "Shortest Job First",
            "Long jobs may wait indefinitely under pure SJF.")],
}


def _template_quiz(subject: str, topic: str, count: int) -> list:
    bank = TEMPLATE_QUIZ.get((subject or "").upper(),
                             TEMPLATE_QUIZ.get((subject or "").strip().upper(), [])) or []
    if not bank:
        bank = TEMPLATE_QUIZ["DBMS"] + TEMPLATE_QUIZ["OS"]
    out = []
    for i in range(count):
        q, opts, ans, exp = bank[i % len(bank)]
        prefix = f"[{topic}] " if topic else ""
        out.append({"question": prefix + q, "options": opts, "answer": ans, "explanation": exp})
    return out


# ---------------- Schemas ----------------

class ConversationIn(BaseModel):
    student_id: int
    title: str = "Study chat"
    mode: str = "Detailed"


class ChatIn(BaseModel):
    student_id: int
    conversation_id: Optional[int] = None
    question: str
    mode: str = "Detailed"
    subject: str = ""


class PlanGenIn(BaseModel):
    student_id: int
    subjects: List[str]
    exam_dates: Optional[dict] = None
    daily_minutes: int = 60
    priorities: Optional[dict] = None


class QuizGenIn(BaseModel):
    student_id: int
    subject: str
    topic: str = ""
    difficulty: str = "Medium"
    count: int = 5
    qtype: str = "MCQ"


class ReminderIn(BaseModel):
    student_id: int
    title: str
    kind: str = "revision"
    remind_at: str = ""


class PrefIn(BaseModel):
    student_id: int
    reminders_enabled: bool = True
    daily_minutes: int = 60


class CodeHelpIn(BaseModel):
    student_id: int
    language: str = "Python"
    code: str = ""
    question: str = ""


# ---------------- Status ----------------

@router.get("/status")
def study_status():
    s = get_study_ai_status()
    return {"success": True, **s, "setup_hint": None if s["configured"] else AI_SETUP_MSG}


# ---------------- Tutor ----------------

@router.post("/conversations")
def create_conversation(data: ConversationIn, requester_role: str = Query("Student"),
                        requester_id: Optional[int] = Query(None),
                        db: Session = Depends(get_db)):
    _own_or_403(requester_role, requester_id, data.student_id)
    mode = data.mode if data.mode in MODES else "Detailed"
    row = SAConversation(student_id=data.student_id, title=(data.title or "Study chat")[:120],
                         mode=mode, created_at=_now(), updated_at=_now())
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"success": True, "id": row.id}


@router.get("/conversations")
def list_conversations(student_id: int = Query(...), requester_role: str = Query("Student"),
                       requester_id: Optional[int] = Query(None),
                       limit: int = 20, offset: int = 0, db: Session = Depends(get_db)):
    _own_or_403(requester_role, requester_id, student_id)
    q = db.query(SAConversation).filter(SAConversation.student_id == student_id)\
        .order_by(SAConversation.id.desc()).offset(max(offset, 0)).limit(min(limit, 100))
    return {"success": True, "items": [
        {"id": r.id, "title": r.title, "mode": r.mode, "updated_at": r.updated_at} for r in q.all()]}


@router.delete("/conversations/{conv_id}")
def delete_conversation(conv_id: int, requester_role: str = Query("Student"),
                        requester_id: Optional[int] = Query(None),
                        db: Session = Depends(get_db)):
    r = _role_or_400(requester_role)
    if r != "Student" or requester_id is None:
        raise HTTPException(status_code=403, detail="Only the owning student can delete.")
    conv = db.query(SAConversation).filter(SAConversation.id == conv_id).first()
    if not conv or conv.student_id != int(requester_id):
        raise HTTPException(status_code=404 if not conv else 403,
                            detail="Conversation not found.")
    db.query(SAMessage).filter(SAMessage.conversation_id == conv_id).delete()
    db.delete(conv)
    audit(db, r, requester_id, "delete", "study_conversation", conv_id, "")
    db.commit()
    return {"success": True}


@router.get("/conversations/{conv_id}/messages")
def conversation_messages(conv_id: int, requester_role: str = Query("Student"),
                          requester_id: Optional[int] = Query(None),
                          limit: int = 100, db: Session = Depends(get_db)):
    r = _role_or_400(requester_role)
    if r != "Student" or requester_id is None:
        raise HTTPException(status_code=403, detail="Only the owning student can read.")
    conv = db.query(SAConversation).filter(SAConversation.id == conv_id).first()
    if not conv or conv.student_id != int(requester_id):
        raise HTTPException(status_code=404 if not conv else 403, detail="Conversation not found.")
    rows = db.query(SAMessage).filter(SAMessage.conversation_id == conv_id)\
        .order_by(SAMessage.id).limit(min(limit, 200)).all()
    return {"success": True, "items": [
        {"id": m.id, "role": m.role, "content": m.content, "created_at": m.created_at} for m in rows]}


@router.post("/chat")
def study_chat(data: ChatIn, requester_role: str = Query("Student"),
               requester_id: Optional[int] = Query(None), db: Session = Depends(get_db)):
    _own_or_403(requester_role, requester_id, data.student_id)
    question = (data.question or "").strip()
    if not question:
        raise HTTPException(status_code=400, detail="Question is required.")
    if len(question) > 3000:
        raise HTTPException(status_code=400, detail="Question too long (max 3000 chars).")
    # simple rate limit: 60 user messages / hour
    hour_ago = (datetime.utcnow() - timedelta(hours=1)).isoformat()
    recent = db.query(func.count(SAMessage.id)).filter(
        SAMessage.student_id == data.student_id, SAMessage.role == "user",
        SAMessage.created_at >= hour_ago).scalar() or 0
    if recent >= 60:
        raise HTTPException(status_code=429, detail="Rate limit: max 60 tutor questions per hour.")
    mode = data.mode if data.mode in MODES else "Detailed"
    conv = None
    if data.conversation_id:
        conv = db.query(SAConversation).filter(SAConversation.id == data.conversation_id).first()
        if not conv or conv.student_id != int(data.student_id):
            raise HTTPException(status_code=404, detail="Conversation not found.")
        conv.mode = mode
        conv.updated_at = _now()
    else:
        conv = SAConversation(student_id=data.student_id, title=question[:80] or "Study chat",
                              mode=mode, created_at=_now(), updated_at=_now())
        db.add(conv)
        db.flush()
    db.add(SAMessage(conversation_id=conv.id, student_id=data.student_id,
                     role="user", content=question, created_at=_now()))
    db.flush()
    try:
        answer = tutor_answer(question, mode, data.subject)
    except AIUnavailableError as exc:
        db.rollback()
        return {"success": False, "ai_configured": False, "message": str(exc),
                "setup_hint": AI_SETUP_MSG, "conversation_id": None}
    # Never log full chat to audit; store messages only in their own table.
    db.add(SAMessage(conversation_id=conv.id, student_id=data.student_id,
                     role="assistant", content=answer, created_at=_now()))
    conv.updated_at = _now()
    db.commit()
    return {"success": True, "ai_configured": True, "conversation_id": conv.id,
            "answer": answer,
            "disclaimer": "AI-generated — verify against your official course material."}


# ---------------- Planner ----------------

@router.post("/plans/generate")
def generate_plans(data: PlanGenIn, requester_role: str = Query("Student"),
                   requester_id: Optional[int] = Query(None), db: Session = Depends(get_db)):
    _own_or_403(requester_role, requester_id, data.student_id)
    subjects = [s.strip() for s in (data.subjects or []) if s and s.strip()][:10]
    if not subjects:
        raise HTTPException(status_code=400, detail="At least one subject is required.")
    daily = max(15, min(int(data.daily_minutes or 60), 480))
    exam_dates = data.exam_dates or {}
    priorities = data.priorities or {}
    # context: never overwrite timetable; read deadlines for awareness
    asgs = db.query(Assignment).filter(Assignment.student_id == data.student_id).all()
    deadlines = [{"title": a.title, "subject": a.subject, "due": a.due_date} for a in asgs
                 if str(a.status).lower() not in ("completed",)]
    exams = db.query(Notice).order_by(Notice.id.desc()).limit(200).all()
    exam_notes = [n.title for n in exams if "exam" in f"{n.title or ''} {n.content or ''}".lower()][:5]
    # weight by priority
    weights = {"High": 3, "Medium": 2, "Low": 1}
    ordered = sorted(subjects, key=lambda s: -weights.get(str(priorities.get(s, "Medium")), 2))
    today = date.today()
    created = []
    for i in range(14):
        subj = ordered[i % len(ordered)]
        sched = (today + timedelta(days=i)).isoformat()
        # auto-adjust: skip duplicates for same subject+date
        exists = db.query(SAPlan).filter(SAPlan.student_id == data.student_id,
                                         SAPlan.subject == subj,
                                         SAPlan.scheduled_date == sched).first()
        if exists:
            continue
        row = SAPlan(student_id=data.student_id, subject=subj, topic="",
                     exam_date=str(exam_dates.get(subj, "")),
                     daily_minutes=daily, priority=str(priorities.get(subj, "Medium")),
                     status="planned", scheduled_date=sched,
                     created_at=_now(), updated_at=_now())
        db.add(row)
        created.append({"subject": subj, "scheduled_date": sched})
    db.commit()
    return {"success": True, "created": len(created), "sessions": created,
            "assignment_deadlines": deadlines[:10], "exam_announcements": exam_notes,
            "note": "Study sessions only — your college timetable and official exams are never modified."}


@router.get("/plans")
def list_plans(student_id: int = Query(...), requester_role: str = Query("Student"),
               requester_id: Optional[int] = Query(None),
               status: Optional[str] = None, limit: int = 100, offset: int = 0,
               db: Session = Depends(get_db)):
    _own_or_403(requester_role, requester_id, student_id)
    q = db.query(SAPlan).filter(SAPlan.student_id == student_id).order_by(SAPlan.scheduled_date)
    if status:
        q = q.filter(SAPlan.status == status)
    rows = q.offset(max(offset, 0)).limit(min(limit, 200)).all()
    return {"success": True, "items": [
        {"id": r.id, "subject": r.subject, "topic": r.topic, "exam_date": r.exam_date,
         "daily_minutes": r.daily_minutes, "priority": r.priority, "status": r.status,
         "scheduled_date": r.scheduled_date} for r in rows]}


@router.patch("/plans/{plan_id}")
def update_plan(plan_id: int, status: Optional[str] = Query(None),
                scheduled_date: Optional[str] = Query(None),
                requester_role: str = Query("Student"),
                requester_id: Optional[int] = Query(None), db: Session = Depends(get_db)):
    _role_or_400(requester_role)
    if requester_role != "Student" or requester_id is None:
        raise HTTPException(status_code=403, detail="Only the owning student can edit.")
    row = db.query(SAPlan).filter(SAPlan.id == plan_id).first()
    if not row or row.student_id != int(requester_id):
        raise HTTPException(status_code=404 if not row else 403, detail="Session not found.")
    if status:
        if status not in ("planned", "done", "postponed"):
            raise HTTPException(status_code=400, detail="Invalid status.")
        row.status = status
    if scheduled_date:
        try:
            date.fromisoformat(scheduled_date[:10])
        except Exception:
            raise HTTPException(status_code=400, detail="Invalid date (YYYY-MM-DD).")
        row.scheduled_date = scheduled_date[:10]
    row.updated_at = _now()
    db.commit()
    # missed/postponed sessions: future plans stay; student can reschedule individually
    return {"success": True, "status": row.status, "scheduled_date": row.scheduled_date}


@router.delete("/plans/{plan_id}")
def delete_plan(plan_id: int, requester_role: str = Query("Student"),
                requester_id: Optional[int] = Query(None), db: Session = Depends(get_db)):
    if requester_role != "Student" or requester_id is None:
        raise HTTPException(status_code=403, detail="Only the owning student can delete.")
    row = db.query(SAPlan).filter(SAPlan.id == plan_id).first()
    if not row or row.student_id != int(requester_id):
        raise HTTPException(status_code=404 if not row else 403, detail="Session not found.")
    db.delete(row)
    db.commit()
    return {"success": True}


# ---------------- Materials ----------------

@router.post("/resources/upload")
def upload_resource(student_id: int = Form(...), subject: str = Form(""),
                    requester_role: str = Form("Student"),
                    requester_id: Optional[int] = Form(None),
                    file: UploadFile = File(...), db: Session = Depends(get_db)):
    _own_or_403(requester_role, requester_id, student_id)
    ext = Path(file.filename or "").suffix.lower()
    if ext not in ALLOWED_STUDY_EXT:
        raise HTTPException(status_code=400, detail="Only PDF, TXT and MD files are allowed.")
    data = file.file.read()
    if not data:
        raise HTTPException(status_code=400, detail="Empty file.")
    if len(data) > MAX_STUDY_FILE:
        raise HTTPException(status_code=400, detail="File too large (max 10 MB).")
    name = f"{uuid.uuid4().hex}{ext}"
    (STUDY_DIR / name).write_bytes(data)
    text, note = _extract_text70(STUDY_DIR / name, ext)
    summary = ""
    if text:
        try:
            summary = summarize_notes(text)
        except AIUnavailableError:
            summary = _extractive_summary(text)
    elif note:
        summary = note
    row = SAResource(student_id=student_id, subject=(subject or "")[:120],
                     filename=(file.filename or "upload")[:200],
                     stored_path=f"backend/uploads/study/{name}",
                     file_size=len(data), extracted_chars=len(text),
                     summary=summary[:8000], is_official=False,
                     created_at=_now())
    db.add(row)
    db.commit()
    db.refresh(row)
    # persist extracted text alongside (not in DB to keep rows small)
    if text:
        (STUDY_DIR / f"{row.id}.txt").write_text(text[:60000], encoding="utf-8", errors="ignore")
    return {"success": True, "id": row.id, "summary": summary,
            "extracted_chars": len(text), "limit_note": note}


@router.get("/resources")
def list_resources(student_id: int = Query(...), requester_role: str = Query("Student"),
                   requester_id: Optional[int] = Query(None),
                   limit: int = 50, offset: int = 0, db: Session = Depends(get_db)):
    _own_or_403(requester_role, requester_id, student_id)
    own = db.query(SAResource).filter(SAResource.student_id == student_id)\
        .order_by(SAResource.id.desc()).offset(max(offset, 0)).limit(min(limit, 100)).all()
    official = db.query(SAResource).filter(SAResource.is_official == True).order_by(  # noqa: E712
        SAResource.id.desc()).limit(50).all()
    def fmt(r):
        return {"id": r.id, "subject": r.subject, "filename": r.filename,
                "file_size": r.file_size, "extracted_chars": r.extracted_chars,
                "summary": (r.summary or "")[:2000], "is_official": bool(r.is_official),
                "created_at": r.created_at}
    return {"success": True, "own": [fmt(r) for r in own],
            "official": [fmt(r) for r in official]}


@router.get("/resources/{res_id}/download")
def download_resource(res_id: int, role: str = Query(...),
                       user_id: Optional[int] = Query(None), db: Session = Depends(get_db)):
    r = _role_or_400(role)
    row = db.query(SAResource).filter(SAResource.id == res_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Not found.")
    allowed = bool(row.is_official) or r == "Admin"
    if r == "Student" and user_id == row.student_id:
        allowed = True
    if r == "Faculty" and row.is_official:
        allowed = True
    if not allowed:
        raise HTTPException(status_code=403, detail="Not authorized for this document.")
    path = STUDY_DIR / Path(row.stored_path).name
    if not path.exists():
        raise HTTPException(status_code=404, detail="File missing on server.")
    return FileResponse(str(path), filename=row.filename)


@router.delete("/resources/{res_id}")
def delete_resource(res_id: int, requester_role: str = Query("Student"),
                    requester_id: Optional[int] = Query(None), db: Session = Depends(get_db)):
    if requester_role != "Student" or requester_id is None:
        raise HTTPException(status_code=403, detail="Only the owning student can delete.")
    row = db.query(SAResource).filter(SAResource.id == res_id).first()
    if not row or row.student_id != int(requester_id) or row.is_official:
        raise HTTPException(status_code=404 if not row else 403, detail="Document not found.")
    try:
        (STUDY_DIR / Path(row.stored_path).name).unlink(missing_ok=True)
        (STUDY_DIR / f"{row.id}.txt").unlink(missing_ok=True)
    except Exception:
        pass
    db.delete(row)
    db.commit()
    return {"success": True}


@router.post("/resources/{res_id}/ask")
def ask_resource(res_id: int, student_id: int = Query(...), question: str = Query(...),
                 requester_role: str = Query("Student"),
                 requester_id: Optional[int] = Query(None), db: Session = Depends(get_db)):
    _own_or_403(requester_role, requester_id, student_id)
    row = db.query(SAResource).filter(SAResource.id == res_id).first()
    if not row or (row.student_id != int(student_id) and not row.is_official):
        raise HTTPException(status_code=404 if not row else 403, detail="Document not found.")
    txt_path = STUDY_DIR / f"{row.id}.txt"
    text = txt_path.read_text(encoding="utf-8", errors="ignore")[:60000] if txt_path.exists() else ""
    if not text:
        return {"success": False, "ai_configured": True,
                "message": "No extractable text in this document (likely scanned PDF). " + (row.summary or "")}
    # keyword retrieval: pick best sentences
    qwords = {w.lower() for w in re.findall(r"[A-Za-z]{4,}", question)}
    sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]
    scored = sorted(sents, key=lambda s: -len(qwords & {w.lower() for w in re.findall(r"[A-Za-z]{4,}", s)}))
    context = f"Source: {row.filename} (id {row.id})\n" + "\n".join(scored[:6])[:6000]
    try:
        answer = tutor_answer(question, "Detailed", row.subject or "", context)
    except AIUnavailableError as exc:
        return {"success": False, "ai_configured": False, "message": str(exc),
                "setup_hint": AI_SETUP_MSG,
                "extract": context[:2000], "source": row.filename}
    return {"success": True, "answer": answer, "source": row.filename,
            "disclaimer": "Grounded in your upload — verify against official material."}


# ---------------- Quiz ----------------

@router.post("/quiz/generate")
def quiz_generate(data: QuizGenIn, requester_role: str = Query("Student"),
                  requester_id: Optional[int] = Query(None), db: Session = Depends(get_db)):
    _own_or_403(requester_role, requester_id, data.student_id)
    subject = (data.subject or "").strip()
    if not subject:
        raise HTTPException(status_code=400, detail="Subject is required.")
    if data.difficulty not in DIFFICULTIES:
        raise HTTPException(status_code=400, detail="Invalid difficulty.")
    if data.qtype not in QTYPES:
        raise HTTPException(status_code=400, detail="Invalid question type.")
    count = max(1, min(int(data.count or 5), 20))
    ai_used = True
    try:
        items = quiz_from_ai(subject, data.topic, data.difficulty, count, data.qtype)
    except AIUnavailableError:
        ai_used = False
        items = _template_quiz(subject, data.topic, count)
        if data.qtype != "MCQ":
            for it in items:
                it["options"] = []
    att = SAQuizAttempt(student_id=data.student_id, subject=subject, topic=data.topic or "",
                        difficulty=data.difficulty, qtype=data.qtype,
                        score=0, total=len(items), submitted=False, created_at=_now())
    db.add(att)
    db.flush()
    for it in items:
        db.add(SAQuizQuestion(attempt_id=att.id, question=it["question"],
                              options_json=json.dumps(it["options"] or []),
                              correct_answer=it["answer"], explanation=it.get("explanation", "")))
    db.commit()
    # IMPORTANT: no answers leak here
    qs = db.query(SAQuizQuestion).filter(SAQuizQuestion.attempt_id == att.id).all()
    return {"success": True, "attempt_id": att.id, "ai_used": ai_used,
            "setup_hint": None if ai_used else AI_SETUP_MSG,
            "questions": [{"id": q.id, "question": q.question,
                           "options": json.loads(q.options_json or "[]")} for q in qs]}


@router.post("/quiz/{attempt_id}/submit")
def quiz_submit(attempt_id: int, student_id: int = Query(...),
                answers: dict = {}, requester_role: str = Query("Student"),
                requester_id: Optional[int] = Query(None), db: Session = Depends(get_db)):
    _own_or_403(requester_role, requester_id, student_id)
    att = db.query(SAQuizAttempt).filter(SAQuizAttempt.id == attempt_id).first()
    if not att or att.student_id != int(student_id):
        raise HTTPException(status_code=404 if not att else 403, detail="Attempt not found.")
    if att.submitted:
        raise HTTPException(status_code=400, detail="Attempt already submitted.")
    qs = db.query(SAQuizQuestion).filter(SAQuizQuestion.attempt_id == attempt_id).all()
    score = 0
    for q in qs:
        given = str((answers or {}).get(str(q.id), (answers or {}).get(q.id, "")) or "").strip()
        q.student_answer = given
        # MCQ/programming: case-insensitive exact match; text answers: keyword overlap >= 50%
        if q.options_json and json.loads(q.options_json or "[]"):
            q.is_correct = given.strip().lower() == (q.correct_answer or "").strip().lower()
        else:
            need = {w.lower() for w in re.findall(r"[A-Za-z]{4,}", q.correct_answer or "")}
            got = {w.lower() for w in re.findall(r"[A-Za-z]{4,}", given)}
            q.is_correct = bool(need) and len(need & got) / max(len(need), 1) >= 0.5
        score += 1 if q.is_correct else 0
    att.score, att.total, att.submitted = score, len(qs), True
    # topic progress (recorded, not predicted)
    prog = db.query(SATopicProgress).filter(
        SATopicProgress.student_id == student_id, SATopicProgress.subject == att.subject,
        SATopicProgress.topic == (att.topic or "general")).first()
    if not prog:
        prog = SATopicProgress(student_id=student_id, subject=att.subject,
                               topic=att.topic or "general", attempts=0, correct=0,
                               accuracy=0, updated_at=_now())
        db.add(prog)
        db.flush()
    prog.attempts += len(qs)
    prog.correct += score
    prog.accuracy = round(prog.correct * 100.0 / prog.attempts) if prog.attempts else 0
    prog.updated_at = _now()
    db.commit()
    return {"success": True, "score": score, "total": len(qs),
            "review": [{"id": q.id, "question": q.question, "your_answer": q.student_answer,
                        "correct_answer": q.correct_answer, "is_correct": bool(q.is_correct),
                        "explanation": q.explanation} for q in qs]}


@router.get("/quiz/attempts")
def quiz_attempts(student_id: int = Query(...), requester_role: str = Query("Student"),
                  requester_id: Optional[int] = Query(None),
                  limit: int = 20, offset: int = 0, db: Session = Depends(get_db)):
    _own_or_403(requester_role, requester_id, student_id)
    rows = db.query(SAQuizAttempt).filter(SAQuizAttempt.student_id == student_id)\
        .order_by(SAQuizAttempt.id.desc()).offset(max(offset, 0)).limit(min(limit, 100)).all()
    return {"success": True, "items": [
        {"id": r.id, "subject": r.subject, "topic": r.topic, "difficulty": r.difficulty,
         "qtype": r.qtype, "score": r.score, "total": r.total,
         "submitted": bool(r.submitted), "created_at": r.created_at} for r in rows]}


# ---------------- Analytics ----------------

@router.get("/analytics")
def study_analytics(student_id: int = Query(...), requester_role: str = Query("Student"),
                    requester_id: Optional[int] = Query(None), db: Session = Depends(get_db)):
    _own_or_403(requester_role, requester_id, student_id)
    plans = db.query(SAPlan).filter(SAPlan.student_id == student_id).all()
    done = sum(1 for p in plans if p.status == "done")
    attempts = db.query(SAQuizAttempt).filter(
        SAQuizAttempt.student_id == student_id, SAQuizAttempt.submitted == True).all()  # noqa: E712
    tot_q = sum(a.total for a in attempts)
    tot_c = sum(a.score for a in attempts)
    progs = db.query(SATopicProgress).filter(SATopicProgress.student_id == student_id).all()
    weak = [{"subject": p.subject, "topic": p.topic, "accuracy": p.accuracy,
             "attempts": p.attempts}
            for p in progs if p.attempts and p.accuracy < 60]
    weak.sort(key=lambda x: x["accuracy"])
    by_subj: dict = {}
    for p in plans:
        by_subj.setdefault(p.subject, {"sessions": 0, "done": 0})
        by_subj[p.subject]["sessions"] += 1
        by_subj[p.subject]["done"] += 1 if p.status == "done" else 0
    rems = db.query(SAReminder).filter(SAReminder.student_id == student_id,
                                       SAReminder.is_done == False).count()  # noqa: E712
    suggestions = []
    for w in weak[:3]:
        suggestions.append(f"Revise {w['subject']} — {w['topic']} (recorded accuracy {w['accuracy']}%).")
    if any(p.status == "postponed" for p in plans):
        suggestions.append("Reschedule postponed sessions to this week.")
    if not suggestions:
        suggestions.append("Maintain routine: one quiz + one revision session per subject weekly.")
    return {"success": True,
            "recorded": {"sessions_total": len(plans), "sessions_done": done,
                         "quiz_attempts": len(attempts),
                         "quiz_accuracy": round(tot_c * 100.0 / tot_q, 1) if tot_q else None,
                         "pending_reminders": rems, "by_subject": by_subj},
            "weak_topics": weak,
            "suggestions": suggestions,
            "note": "All figures are recorded activity. No grade prediction is made."}


@router.get("/analytics/class")
def class_analytics(requester_role: str = Query(...), subject: Optional[str] = Query(None),
                    db: Session = Depends(get_db)):
    r = _role_or_400(requester_role)
    if r not in ("Faculty", "Admin"):
        raise HTTPException(status_code=403, detail="Only faculty/admin can view aggregate trends.")
    q = db.query(SAQuizAttempt).filter(SAQuizAttempt.submitted == True)  # noqa: E712
    if subject:
        q = q.filter(SAQuizAttempt.subject == subject)
    rows = q.limit(2000).all()
    tot = sum(a.total for a in rows)
    cor = sum(a.score for a in rows)
    progs = db.query(SATopicProgress).limit(2000).all()
    if subject:
        progs = [p for p in progs if p.subject == subject]
    weak = {}
    for p in progs:
        if p.attempts and p.accuracy < 60:
            weak[f"{p.subject}::{p.topic}"] = weak.get(f"{p.subject}::{p.topic}", 0) + 1
    return {"success": True, "attempts": len(rows),
            "avg_accuracy": round(cor * 100.0 / tot, 1) if tot else None,
            "weak_topic_counts": weak,
            "privacy": "Aggregate only — no private tutor conversations are exposed."}


@router.get("/admin/usage")
def admin_usage(requester_role: str = Query(...), db: Session = Depends(get_db)):
    r = _role_or_400(requester_role)
    if r != "Admin":
        raise HTTPException(status_code=403, detail="Only admin can view module usage.")
    return {"success": True, "usage": {
        "conversations": db.query(func.count(SAConversation.id)).scalar() or 0,
        "messages": db.query(func.count(SAMessage.id)).scalar() or 0,
        "plans": db.query(func.count(SAPlan.id)).scalar() or 0,
        "resources": db.query(func.count(SAResource.id)).scalar() or 0,
        "quiz_attempts": db.query(func.count(SAQuizAttempt.id)).scalar() or 0,
        "reminders": db.query(func.count(SAReminder.id)).scalar() or 0,
    }}


# ---------------- Faculty publishing ----------------

@router.post("/faculty/resources")
def publish_official(subject: str = Form(...), title: str = Form(""),
                     requester_role: str = Form("Faculty"),
                     requester_id: Optional[int] = Form(None),
                     file: Optional[UploadFile] = File(None), db: Session = Depends(get_db)):
    r = _role_or_400(requester_role)
    if r not in ("Faculty", "Admin") or requester_id is None:
        raise HTTPException(status_code=403, detail="Only faculty/admin can publish.")
    if not subject.strip():
        raise HTTPException(status_code=400, detail="Subject is required.")
    stored = ""
    size = 0
    if file is not None and (file.filename or ""):
        ext = Path(file.filename or "").suffix.lower()
        if ext not in ALLOWED_STUDY_EXT:
            raise HTTPException(status_code=400, detail="Only PDF, TXT, MD allowed.")
        data = file.file.read()
        if len(data) > MAX_STUDY_FILE:
            raise HTTPException(status_code=400, detail="File too large (max 10 MB).")
        name = f"official_{uuid.uuid4().hex}{ext}"
        (STUDY_DIR / name).write_bytes(data)
        stored = f"backend/uploads/study/{name}"
        size = len(data)
    row = SAResource(student_id=0, subject=subject.strip()[:120],
                     filename=(title or (file.filename if file else "Official resource"))[:200],
                     stored_path=stored, file_size=size, extracted_chars=0,
                     summary=(title or "")[:2000], is_official=True,
                     published_by_role=r, published_by_id=requester_id, created_at=_now())
    db.add(row)
    audit(db, r, requester_id, "publish", "study_resource", None, f"{subject} {title}"[:200])
    db.commit()
    db.refresh(row)
    return {"success": True, "id": row.id}


# ---------------- Reminders ----------------

@router.post("/reminders")
def create_reminder(data: ReminderIn, requester_role: str = Query("Student"),
                    requester_id: Optional[int] = Query(None), db: Session = Depends(get_db)):
    _own_or_403(requester_role, requester_id, data.student_id)
    if not data.title.strip():
        raise HTTPException(status_code=400, detail="Title is required.")
    remind_at = (data.remind_at or datetime.utcnow().isoformat()[:10]).strip()
    dup = db.query(SAReminder).filter(SAReminder.student_id == data.student_id,
                                      SAReminder.title == data.title.strip(),
                                      SAReminder.remind_at == remind_at).first()
    if dup:
        return {"success": True, "id": dup.id, "duplicate": True,
                "message": "Reminder already exists — not duplicated."}
    row = SAReminder(student_id=data.student_id, title=data.title.strip()[:200],
                     kind=(data.kind or "revision")[:40], remind_at=remind_at,
                     is_done=False, created_at=_now())
    db.add(row)
    db.flush()
    _notify(db, data.student_id, f"Study reminder: {row.title}",
            f"{row.kind} on {row.remind_at}", "study_reminder", row.id,
            f"study:{data.student_id}:{row.title}:{row.remind_at}")
    db.commit()
    db.refresh(row)
    return {"success": True, "id": row.id}


@router.get("/reminders")
def list_reminders(student_id: int = Query(...), requester_role: str = Query("Student"),
                   requester_id: Optional[int] = Query(None),
                   include_done: bool = False, db: Session = Depends(get_db)):
    _own_or_403(requester_role, requester_id, student_id)
    q = db.query(SAReminder).filter(SAReminder.student_id == student_id)\
        .order_by(SAReminder.remind_at)
    if not include_done:
        q = q.filter(SAReminder.is_done == False)  # noqa: E712
    return {"success": True, "items": [
        {"id": r.id, "title": r.title, "kind": r.kind, "remind_at": r.remind_at,
         "is_done": bool(r.is_done)} for r in q.limit(200).all()]}


@router.patch("/reminders/{rem_id}")
def update_reminder(rem_id: int, is_done: bool = Query(...),
                    requester_role: str = Query("Student"),
                    requester_id: Optional[int] = Query(None), db: Session = Depends(get_db)):
    if requester_role != "Student" or requester_id is None:
        raise HTTPException(status_code=403, detail="Only the owning student.")
    row = db.query(SAReminder).filter(SAReminder.id == rem_id).first()
    if not row or row.student_id != int(requester_id):
        raise HTTPException(status_code=404 if not row else 403, detail="Reminder not found.")
    row.is_done = bool(is_done)
    db.commit()
    return {"success": True, "is_done": row.is_done}


@router.delete("/reminders/{rem_id}")
def delete_reminder(rem_id: int, requester_role: str = Query("Student"),
                    requester_id: Optional[int] = Query(None), db: Session = Depends(get_db)):
    if requester_role != "Student" or requester_id is None:
        raise HTTPException(status_code=403, detail="Only the owning student.")
    row = db.query(SAReminder).filter(SAReminder.id == rem_id).first()
    if not row or row.student_id != int(requester_id):
        raise HTTPException(status_code=404 if not row else 403, detail="Reminder not found.")
    db.delete(row)
    db.commit()
    return {"success": True}


@router.post("/reminders/sync")
def sync_reminders(student_id: int = Query(...), requester_role: str = Query("Student"),
                   requester_id: Optional[int] = Query(None), db: Session = Depends(get_db)):
    """Create reminders from upcoming sessions + assignment deadlines (deduped)."""
    _own_or_403(requester_role, requester_id, student_id)
    made = 0
    plans = db.query(SAPlan).filter(SAPlan.student_id == student_id,
                                    SAPlan.status == "planned")\
        .order_by(SAPlan.scheduled_date).limit(20).all()
    for p in plans:
        key = f"study:{student_id}:Revise {p.subject}:{p.scheduled_date}"
        from backend.engagement import _add_notif
        exists = db.query(SAReminder).filter(
            SAReminder.student_id == student_id,
            SAReminder.title == f"Revise {p.subject}",
            SAReminder.remind_at == p.scheduled_date).first()
        if exists:
            continue
        db.add(SAReminder(student_id=student_id, title=f"Revise {p.subject}",
                          kind="revision", remind_at=p.scheduled_date,
                          is_done=False, created_at=_now()))
        _notify(db, student_id, f"Study reminder: Revise {p.subject}",
                f"Session on {p.scheduled_date}", "study_reminder", None, key)
        made += 1
    for a in db.query(Assignment).filter(Assignment.student_id == student_id).limit(50).all():
        if str(a.status).lower() in ("completed",) or not (a.due_date or "").strip():
            continue
        t = f"Assignment due: {a.title}"
        d = (a.due_date or "")[:10]
        if db.query(SAReminder).filter(SAReminder.student_id == student_id,
                                       SAReminder.title == t,
                                       SAReminder.remind_at == d).first():
            continue
        db.add(SAReminder(student_id=student_id, title=t, kind="assignment",
                          remind_at=d, is_done=False, created_at=_now()))
        _notify(db, student_id, t, f"{a.subject} due {d}", "study_reminder", None,
                f"study:{student_id}:{t}:{d}")
        made += 1
    db.commit()
    return {"success": True, "created": made}


# ---------------- Prefs ----------------

@router.get("/prefs")
def get_prefs(student_id: int = Query(...), requester_role: str = Query("Student"),
              requester_id: Optional[int] = Query(None), db: Session = Depends(get_db)):
    _own_or_403(requester_role, requester_id, student_id)
    p = _get_pref(db, student_id)
    return {"success": True, "prefs": {"reminders_enabled": bool(p.reminders_enabled),
                                       "daily_minutes": p.daily_minutes}}


@router.put("/prefs")
def put_prefs(data: PrefIn, requester_role: str = Query("Student"),
              requester_id: Optional[int] = Query(None), db: Session = Depends(get_db)):
    _own_or_403(requester_role, requester_id, data.student_id)
    p = _get_pref(db, data.student_id)
    p.reminders_enabled = bool(data.reminders_enabled)
    p.daily_minutes = max(15, min(int(data.daily_minutes or 60), 480))
    p.updated_at = _now()
    db.commit()
    return {"success": True}


# ---------------- Code practice (no execution) ----------------

@router.post("/code/help")
def code_help_route(data: CodeHelpIn, requester_role: str = Query("Student"),
                    requester_id: Optional[int] = Query(None), db: Session = Depends(get_db)):
    _own_or_403(requester_role, requester_id, data.student_id)
    if data.language not in LANGS:
        raise HTTPException(status_code=400, detail=f"Language must be one of {list(LANGS)}.")
    if not (data.question or "").strip() and not (data.code or "").strip():
        raise HTTPException(status_code=400, detail="Provide code and/or a question.")
    # Never execute submitted code on the server.
    try:
        guidance = code_help(data.language, data.code or "", data.question or "Review my code.")
        return {"success": True, "ai_configured": True, "guidance": guidance,
                "sandbox": "Code is never executed on the KampusKit server. Test locally in your own compiler/IDE."}
    except AIUnavailableError as exc:
        fallback = ("AI unavailable — offline checklist:\n"
                    f"1) Read the {data.language} compiler error line number first.\n"
                    "2) Check loop bounds, null/uninitialized variables, and input parsing.\n"
                    "3) Trace with sample input on paper.\n"
                    "4) Ask faculty with the exact error message.\n"
                    "Code is never executed on the KampusKit server.")
        return {"success": False, "ai_configured": False, "message": str(exc),
                "setup_hint": AI_SETUP_MSG, "guidance": fallback}

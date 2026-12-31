"""Study Assistant AI provider abstraction (server-side only).

Provider selection via environment variables (never exposed to frontend):
  STUDY_AI_PROVIDER = auto | ollama | openai | none   (default: auto)
  OLLAMA_URL        (default: http://127.0.0.1:11434/api/chat)
  OLLAMA_MODEL      (default: qwen3:4b)
  OPENAI_API_KEY    (required for openai provider)
  OPENAI_MODEL      (default: gpt-4o-mini)

If no provider is configured/reachable, AI calls raise AIUnavailableError and
callers must fall back to non-AI functionality with a clear setup message.
"""

import json
import os
import urllib.request
import urllib.error

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434/api/chat")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen3:4b")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
PROVIDER_PREF = os.getenv("STUDY_AI_PROVIDER", "auto").strip().lower()


class AIUnavailableError(RuntimeError):
    pass


TUTOR_SYSTEM = """You are a college study tutor for MCA and other degree subjects
(DAA, DBMS, Operating Systems, Computer Networks, AI, programming, mathematics).
Explain in simple language with step-by-step reasoning, examples, and code where relevant.
Offer the requested explanation mode (Beginner / Detailed / Exam Answer / Practical Example).
Do not fabricate syllabus details, citations, or document contents.
End with: "Verify against your official course material."
""".strip()


def _ollama_chat(system: str, user: str, max_tokens: int = 800) -> str:
    payload = {
        "model": OLLAMA_MODEL,
        "stream": False,
        "think": False,
        "options": {"num_predict": max(64, min(max_tokens, 1500)), "temperature": 0.3},
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    }
    req = urllib.request.Request(
        OLLAMA_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except Exception as exc:
        raise AIUnavailableError(
            "Local AI (Ollama) is not reachable. Start Ollama or configure OPENAI_API_KEY."
        ) from exc
    text = (data.get("message", {}) or {}).get("content", "") or ""
    text = text.strip()
    if not text:
        raise AIUnavailableError("Local AI returned an empty answer.")
    return text


def _openai_chat(system: str, user: str, max_tokens: int = 800) -> str:
    if not OPENAI_API_KEY:
        raise AIUnavailableError("OPENAI_API_KEY is not configured.")
    import httpx  # already a backend dependency

    try:
        r = httpx.post(
            "https://api.openai.com/v1/chat/completions",
            headers={"Authorization": f"Bearer {OPENAI_API_KEY}"},
            json={
                "model": OPENAI_MODEL,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                "temperature": 0.3,
                "max_tokens": max(64, min(max_tokens, 1500)),
            },
            timeout=60,
        )
        r.raise_for_status()
        data = r.json()
        text = (data["choices"][0]["message"]["content"] or "").strip()
        if not text:
            raise AIUnavailableError("AI provider returned an empty answer.")
        return text
    except AIUnavailableError:
        raise
    except Exception as exc:
        raise AIUnavailableError(f"OpenAI request failed: {type(exc).__name__}") from exc


def _ollama_reachable() -> bool:
    base = OLLAMA_URL.rsplit("/api/chat", 1)[0].rstrip("/")
    try:
        req = urllib.request.Request(f"{base}/api/tags", method="GET")
        with urllib.request.urlopen(req, timeout=4):
            return True
    except Exception:
        return False


def get_study_ai_status() -> dict:
    """Non-raising status used by GET /study/status."""
    if PROVIDER_PREF == "none":
        return {"provider": "none", "configured": False,
                "message": "AI is disabled (STUDY_AI_PROVIDER=none). Non-AI study tools remain available."}
    if PROVIDER_PREF == "openai":
        ok = bool(OPENAI_API_KEY)
        return {"provider": "openai", "configured": ok,
                "message": "OpenAI configured." if ok else "Set OPENAI_API_KEY to enable AI tutor/quiz."}
    if PROVIDER_PREF == "ollama":
        ok = _ollama_reachable()
        return {"provider": "ollama", "configured": ok,
                "message": f"Ollama reachable ({OLLAMA_MODEL})." if ok else "Start Ollama and pull the model."}
    # auto
    if _ollama_reachable():
        return {"provider": "ollama", "configured": True,
                "message": f"Using local Ollama ({OLLAMA_MODEL})."}
    if OPENAI_API_KEY:
        return {"provider": "openai", "configured": True, "message": "Using OpenAI."}
    return {"provider": "none", "configured": False,
            "message": "No AI provider configured. Set OPENAI_API_KEY or start Ollama. Non-AI study tools remain available."}


def _chat(system: str, user: str, max_tokens: int = 800) -> str:
    pref = PROVIDER_PREF
    if pref == "none":
        raise AIUnavailableError("AI is disabled (STUDY_AI_PROVIDER=none).")
    if pref == "openai":
        return _openai_chat(system, user, max_tokens)
    if pref == "ollama":
        return _ollama_chat(system, user, max_tokens)
    # auto: ollama first, then openai
    if _ollama_reachable():
        try:
            return _ollama_chat(system, user, max_tokens)
        except AIUnavailableError:
            pass
    if OPENAI_API_KEY:
        return _openai_chat(system, user, max_tokens)
    raise AIUnavailableError(
        "No AI provider configured. Set OPENAI_API_KEY or start Ollama (see .env.example).")


def tutor_answer(question: str, mode: str = "Detailed", subject: str = "",
                 doc_context: str = "") -> str:
    mode = (mode or "Detailed").strip() or "Detailed"
    user = f"Subject: {subject or 'General'}\nMode: {mode}\nQuestion: {question}"
    if doc_context:
        user += f"\n\nGrounded document excerpts (answer ONLY from these when relevant, cite the document):\n{doc_context[:6000]}"
    user += "\n\nDo not invent syllabus info or citations."
    return _chat(TUTOR_SYSTEM, user)


def summarize_notes(text: str) -> str:
    user = ("Summarize the study material below into: 1) short summary, "
            "2) key definitions, 3) important exam questions. "
            "Only use the provided text; say what is missing.\n\n" + text[:8000])
    return _chat("You are a study-notes summarizer. Be concise and factual.", user)


def quiz_from_ai(subject: str, topic: str, difficulty: str, count: int,
                 qtype: str) -> list:
    """Ask AI for quiz JSON; raises AIUnavailableError when no provider."""
    user = (f"Create {count} {qtype} practice questions. Subject: {subject}. "
            f"Topic: {topic or 'general'}. Difficulty: {difficulty}. "
            "Return ONLY a JSON array of objects with keys: "
            "question, options (array of 4 for MCQ, else []), answer, explanation.")
    raw = _chat("You are a quiz generator. Return only valid JSON.", user, max_tokens=1200)
    # extract JSON array
    start = raw.find("[")
    end = raw.rfind("]")
    if start == -1 or end == -1:
        raise AIUnavailableError("AI returned an unparseable quiz.")
    try:
        items = json.loads(raw[start:end + 1])
    except Exception as exc:
        raise AIUnavailableError("AI returned an unparseable quiz.") from exc
    out = []
    for it in items[:count]:
        if not isinstance(it, dict) or not it.get("question"):
            continue
        out.append({
            "question": str(it["question"])[:1000],
            "options": list(it.get("options") or [])[:4],
            "answer": str(it.get("answer", ""))[:500],
            "explanation": str(it.get("explanation", ""))[:1000],
        })
    if not out:
        raise AIUnavailableError("AI returned an empty quiz.")
    return out


def code_help(language: str, code: str, question: str) -> str:
    user = (f"Language: {language}\nStudent question: {question}\n"
            f"Student code:\n{code[:4000]}\n\n"
            "Give: 1) hint first, 2) explanation of the bug/concept, "
            "3) sample input/output, 4) one follow-up exercise. "
            "Encourage understanding before a full solution; give full code only if explicitly asked.")
    return _chat("You are a programming practice mentor. Never claim to execute code.", user)

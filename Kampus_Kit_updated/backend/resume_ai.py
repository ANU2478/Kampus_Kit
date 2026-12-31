"""Dedicated prompt and response cleaning for the KampusKit resume builder."""
from __future__ import annotations

import json
import re
import urllib.error
import urllib.request

from backend.ai_service import OLLAMA_URL, OLLAMA_MODEL, OLLAMA_TIMEOUT_SECONDS

RESUME_SYSTEM_PROMPT = """
You are a professional university career-resume editor.
Write one polished, ATS-friendly student resume in Markdown using only the facts in the supplied profile JSON.
Return only the final resume, with no introduction, commentary, analysis, checklist, or code fence.
Never invent or imply qualifications, dates, grades, projects, outcomes, work history, certifications, contact details, or URLs.
Use this structure and order when information is available: candidate name and one contact line; Professional Summary; Education; Technical Skills; Projects; Experience; Certifications; Achievements.
Omit sections that have no useful information. Do not output N/A, None, placeholders, mock labels, or empty headings.
The contact details and URLs must appear only once, directly below the name. Do not repeat URLs inside other sections.
Each fact must appear only once in the resume, even when the same detail appears in multiple profile fields or in summary notes.
Merge duplicate or overlapping profile text; do not repeat a career objective, target roles, interests, preferred locations, projects, skills, or links.
Use clear Markdown headings, short bullets for lists, consistent punctuation, and natural professional wording. Do not include the internal student ID or roll number unless explicitly relevant to the target role.
Academic performance entered by the student must be labeled as self-reported, not official. Recorded certificates may be described as recorded certificates; do not invent issuers or dates.
""".strip()


def clean_resume_markdown(answer: str) -> str:
    """Remove model commentary, duplicate lines and empty headings from resume Markdown."""
    answer = answer or ""
    answer = re.sub(r"<think>.*?</think>", "", answer, flags=re.DOTALL | re.IGNORECASE)
    answer = re.sub(r"<think>.*$", "", answer, flags=re.DOTALL | re.IGNORECASE)
    answer = re.sub(r"```(?:markdown|md)?\s*", "", answer, flags=re.IGNORECASE)
    answer = answer.replace("```", "").replace(r"\*", "*")
    raw_lines = [line.strip() for line in answer.splitlines()]
    lines = []
    for line in raw_lines:
        if not line:
            continue
        line = re.sub(r"^\*{1,2}\s*(#{1,3})\s*(.*?)\s*\*{1,2}$", r"\1 \2", line)
        line = re.sub(r"^\*{4}([^*]+?)\*{4}", r"**\1**", line)
        line = re.sub(r"^\*{2,}(.+?)\*{2,}$", r"**\1**", line)
        if re.match(r"^(?:rules to follow|steps to follow|important:|we are given|the student is asking|according to rule|therefore, the answer is|answer:|final answer:)", line, re.I):
            continue
        if re.match(r"^(?:[-*]\s*)?(?:n/?a|none|not provided|no records(?: available)?)(?:\s*[-:].*)?$", line, re.I):
            continue
        lines.append(line)

    title_index = next((i for i, line in enumerate(lines) if re.match(r"^#\s+\S", line)), None)
    if title_index is not None:
        lines = lines[title_index:]

    unique_lines = []
    seen = set()
    for line in lines:
        normalized = re.sub(r"[^a-z0-9]+", "", re.sub(r"[*_`]", "", line).casefold())
        if normalized and normalized in seen:
            continue
        if normalized:
            seen.add(normalized)
        unique_lines.append(line)

    compact = []
    for i, line in enumerate(unique_lines):
        if re.match(r"^##\s+", line):
            next_line = unique_lines[i + 1] if i + 1 < len(unique_lines) else ""
            if not next_line or re.match(r"^#{1,3}\s+", next_line):
                continue
        compact.append(line)
    return "\n".join(compact).strip()


def ask_omni_ai_direct(question: str, system_prompt: str, max_tokens: int = 900) -> str:
    """Call Ollama directly with the resume-specific prompt (no campus Q&A wrapper)."""
    payload = {
        "model": OLLAMA_MODEL,
        "stream": False,
        "think": False,
        "keep_alive": "10m",
        "options": {
            "num_predict": max(128, min(int(max_tokens or 900), 1600)),
            "num_ctx": 4096,
            "temperature": 0.15,
        },
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": question},
        ],
    }
    request = urllib.request.Request(
        OLLAMA_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=OLLAMA_TIMEOUT_SECONDS) as response:
            data = json.loads(response.read().decode("utf-8"))
    except urllib.error.URLError as exc:
        raise RuntimeError(
            "Ollama is not reachable or timed out. Start Ollama and confirm qwen3:4b is available."
        ) from exc
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise RuntimeError("Ollama returned an invalid response.") from exc
    except Exception as exc:
        raise RuntimeError("The local AI service could not process the request.") from exc

    answer = clean_resume_markdown(data.get("message", {}).get("content", ""))
    if not answer:
        raise RuntimeError("The local AI service returned an empty resume draft.")
    return answer

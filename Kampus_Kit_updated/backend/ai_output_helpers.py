"""Small deterministic helpers for reliable student-facing KampusKit AI responses."""
from __future__ import annotations

import re
from typing import Any


def normalize_ai_question(question: str) -> str:
    """Normalize common spelling mistakes before routing to trusted-data handlers."""
    text = str(question or "").strip().lower()
    corrections = {
        "attendence": "attendance",
        "attendencee": "attendance",
        "attendence percentage": "attendance percentage",
        "percantage": "percentage",
        "percenatge": "percentage",
        "fee stucture": "fee structure",
        "fees stucture": "fees structure",
        "fee struture": "fee structure",
        "fees struture": "fees structure",
    }
    for wrong, correct in corrections.items():
        text = re.sub(rf"\b{re.escape(wrong)}\b", correct, text)
    return re.sub(r"\s+", " ", text).strip()


def is_personal_attendance_question(question: str) -> bool:
    """True for a student's own attendance query, including common typos/synonyms."""
    q = normalize_ai_question(question)
    if not re.search(r"\battendance\b|\battended classes\b", q):
        return False
    personal_reference = bool(re.search(r"\b(my|mine|i|me)\b", q))
    asks_for_value = bool(
        re.search(
            r"\b(what|whats|how|show|tell|calculate|check|give|percentage|percent|details|status)\b",
            q,
        )
    )
    return personal_reference and asks_for_value


def is_course_fee_structure_question(question: str) -> bool:
    """Separate official program/course fee structure from the student's own fee ledger."""
    q = normalize_ai_question(question)
    structure_phrases = (
        "fee structure",
        "fees structure",
        "structure of fee",
        "structure of fees",
        "course fee",
        "course fees",
        "program fee",
        "program fees",
        "programme fee",
        "programme fees",
    )
    personal_ledger_phrases = (
        "my fee",
        "my fees",
        "how much have i paid",
        "how much did i pay",
        "my pending fee",
        "my fee status",
        "my fee balance",
    )
    if any(p in q for p in personal_ledger_phrases):
        return False
    return any(p in q for p in structure_phrases)


def _value(profile: dict[str, Any], key: str) -> str:
    value = profile.get(key, "")
    if value is None:
        return ""
    if isinstance(value, (dict, list)):
        return ""
    return str(value).strip()


def _format_text_block(value: str) -> str:
    """Keep student-provided wording intact while making multi-line entries readable."""
    lines = [line.strip() for line in str(value or "").splitlines() if line.strip()]
    if not lines:
        return ""
    if len(lines) == 1:
        return lines[0]
    return "\n".join(line if line.startswith(("- ", "* ", "• ", "## ")) else f"- {line}" for line in lines)


def build_professional_resume_markdown(profile: dict[str, Any]) -> str:
    """Format recorded/supplied resume facts into a clean template without model leakage."""
    name = _value(profile, "name") or "Student Resume"
    sections: list[str] = [f"# {name}"]

    contact_items = [
        _value(profile, "email"),
        _value(profile, "phone"),
        _value(profile, "linkedin_url"),
        _value(profile, "github_url"),
        _value(profile, "portfolio_url"),
    ]
    contact_line = " | ".join(dict.fromkeys(item for item in contact_items if item))
    if contact_line:
        sections.append(contact_line)

    target_role = _value(profile, "target_role")
    if target_role:
        sections.append(f"**Target Role:** {target_role}")

    objective = _value(profile, "career_objective")
    notes = _value(profile, "summary_notes")
    known_urls = {
        _value(profile, "linkedin_url"),
        _value(profile, "github_url"),
        _value(profile, "portfolio_url"),
    }
    # The frontend may include saved links in summary_notes; avoid repeating them below.
    note_lines = [line.strip() for line in notes.splitlines() if line.strip() and line.strip() not in known_urls]
    if objective or note_lines:
        summary_parts = [objective] if objective else []
        summary_parts.extend(note_lines)
        if summary_parts:
            sections.append("## Profile\n" + "\n\n".join(summary_parts))

    course = _value(profile, "course")
    department = _value(profile, "department")
    semester = _value(profile, "semester")
    college = _value(profile, "college_name")
    academic_year = _value(profile, "academic_year")
    academic_lines: list[str] = []
    degree_line = " — ".join(part for part in (course, department) if part)
    if degree_line:
        academic_lines.append(f"**{degree_line}**")
    if college:
        academic_lines.append(f"College/University: {college}")
    if semester:
        academic_lines.append(f"Semester: {semester}")
    if academic_year:
        academic_lines.append(f"Academic Year: {academic_year}")
    academic_performance = _value(profile, "academic_performance_student_supplied_unverified")
    if academic_performance:
        academic_lines.append(f"Academic Performance (self-reported): {academic_performance}")
    if academic_lines:
        sections.append("## Education\n" + "\n".join(academic_lines))

    skills = _value(profile, "skills")
    if skills:
        skill_items = [item.strip() for item in re.split(r"[,;\n]+", skills) if item.strip()]
        sections.append("## Skills\n" + "\n".join(f"- {item.lstrip('-• ').strip()}" for item in skill_items))

    for key, title in (
        ("projects", "Projects"),
        ("experience", "Experience"),
        ("internships", "Internships"),
        ("recorded_certificates", "Certifications"),
        ("achievements", "Achievements"),
    ):
        value = profile.get(key)
        if key == "recorded_certificates":
            entries = []
            for certificate in value if isinstance(value, list) else []:
                if not isinstance(certificate, dict):
                    continue
                title_value = str(certificate.get("title") or "").strip()
                if not title_value:
                    continue
                line = f"- **{title_value}**"
                detail = " — ".join(
                    piece for piece in (
                        str(certificate.get("issuer") or "").strip(),
                        str(certificate.get("type") or "").strip(),
                        str(certificate.get("date") or "").strip(),
                    ) if piece
                )
                if detail:
                    line += f" — {detail}"
                entries.append(line)
            body = "\n".join(entries)
        else:
            body = _format_text_block(_value(profile, key))
        if body:
            sections.append(f"## {title}\n{body}")

    # A stable, honest fallback when only registered identity/education is available.
    if len(sections) == 1:
        sections.append("Add your skills, projects, experience, and certifications to complete your resume.")
    return "\n\n".join(section.strip() for section in sections if section.strip()).strip() + "\n"

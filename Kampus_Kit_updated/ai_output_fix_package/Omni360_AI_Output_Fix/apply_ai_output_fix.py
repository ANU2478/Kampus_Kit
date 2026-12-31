from __future__ import annotations

import argparse
import shutil
from datetime import datetime
from pathlib import Path

MARKER = "OMNI360_AI_OUTPUT_FIX_V1"

PATCH_BLOCK = '''    # Route factual campus questions to deterministic handlers before calling the LLM.
    # This also corrects common spelling mistakes such as "attendence".
    normalized_question = normalize_ai_question(question)

    if is_course_fee_structure_question(normalized_question):
        answer = (
            "The official course-wise fee structure is not currently available in Omni360. "
            "The current fee records are student-specific; please contact the Accounts Department "
            "or ask Admin to publish the approved MCA/course fee structure."
        )
        return {"success": True, "student_id": data.student_id, "question": question, "answer": answer}

    fee_answer = (
        _deterministic_fee_answer(normalized_question, snapshot["fee_records"], snapshot["fee_totals"])
        if _is_fee_question(normalized_question) else None
    )
    if fee_answer:
        return {"success": True, "student_id": data.student_id, "question": question, "answer": fee_answer}

    gate_answer = _gate_pass_approval_answer(normalized_question, snapshot["gate_pass_records"])
    if gate_answer:
        return {"success": True, "student_id": data.student_id, "question": question, "answer": gate_answer}

    attendance_answer = _attendance_answer(normalized_question, snapshot["attendance_records"])
    if attendance_answer and is_personal_attendance_question(normalized_question):
        return {"success": True, "student_id": data.student_id, "question": question, "answer": attendance_answer}

    assignment_answer = _deterministic_assignment_answer(normalized_question, snapshot["assignment_records"])
    if assignment_answer:
        return {"success": True, "student_id": data.student_id, "question": question, "answer": assignment_answer}
'''


def main() -> None:
    parser = argparse.ArgumentParser(description="Safely patch Omni360 AI output handling.")
    parser.add_argument(
        "--project-root",
        default=".",
        help="Omni360 project root containing backend/main.py (default: current directory)",
    )
    args = parser.parse_args()

    project_root = Path(args.project_root).resolve()
    backend = project_root / "backend"
    main_py = backend / "main.py"
    service_py = backend / "ai_service.py"
    package_root = Path(__file__).resolve().parent
    helper_source = package_root / "backend" / "ai_output_helpers.py"
    service_source = package_root / "backend" / "ai_service.py"
    helper_target = backend / "ai_output_helpers.py"

    for required in (main_py, service_py, helper_source, service_source):
        if not required.is_file():
            raise SystemExit(f"Required file was not found: {required}")

    original_main = main_py.read_text(encoding="utf-8")
    if MARKER in original_main:
        raise SystemExit("The AI output fix appears to be installed already; no files were changed.")

    # Check the expected blocks before making a backup or altering any file.
    expected_import = "from backend.ai_service import ask_omni_ai"
    if expected_import not in original_main:
        raise SystemExit("Could not find the expected AI-service import in backend/main.py. No files were changed.")
    chat_decorator = '@app.post("/ai/student-chat")'
    resume_decorator = '@app.post("/ai/resume")'
    if chat_decorator not in original_main or resume_decorator not in original_main:
        raise SystemExit("Could not find the expected AI routes in backend/main.py. No files were changed.")

    chat_start = original_main.index(chat_decorator)
    try:
        block_start = original_main.index(
            "    # Deterministic answers protect important database-derived values.", chat_start
        )
        llm_call_start = original_main.index(
            "    try:\n        answer = ask_omni_ai(question, trusted_context=context", block_start
        )
    except ValueError as exc:
        raise SystemExit(
            "Could not safely locate the student-chat routing block in backend/main.py. No files were changed."
        ) from exc

    resume_start = original_main.index(resume_decorator)
    prompt_start = original_main.find('    prompt = ("Create a concise, professional, ATS-friendly student resume', resume_start)
    resume_return = original_main.find('    return {"success": True, "resume": resume,', prompt_start)
    if prompt_start < 0 or resume_return < 0:
        raise SystemExit("Could not safely locate the resume generation block in backend/main.py. No files were changed.")
    resume_return_end = original_main.find("\n", resume_return)
    if resume_return_end < 0:
        resume_return_end = len(original_main)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_dir = backend / f"backup_before_ai_output_fix_{timestamp}"
    backup_dir.mkdir(parents=True, exist_ok=False)
    shutil.copy2(main_py, backup_dir / "main.py")
    shutil.copy2(service_py, backup_dir / "ai_service.py")

    updated_main = original_main
    updated_main = updated_main.replace(
        expected_import,
        expected_import + "\nfrom backend.ai_output_helpers import (\n"
        "    normalize_ai_question,\n"
        "    is_personal_attendance_question,\n"
        "    is_course_fee_structure_question,\n"
        "    build_professional_resume_markdown,\n"
        ")",
        1,
    )
    # Offsets changed due to import insertion; re-locate route blocks.
    chat_start = updated_main.index(chat_decorator)
    block_start = updated_main.index(
        "    # Deterministic answers protect important database-derived values.", chat_start
    )
    llm_call_start = updated_main.index(
        "    try:\n        answer = ask_omni_ai(question, trusted_context=context", block_start
    )
    updated_main = updated_main[:block_start] + PATCH_BLOCK + "\n" + updated_main[llm_call_start:]

    resume_start = updated_main.index(resume_decorator)
    prompt_start = updated_main.find('    prompt = ("Create a concise, professional, ATS-friendly student resume', resume_start)
    resume_return = updated_main.find('    return {"success": True, "resume": resume,', prompt_start)
    resume_return_end = updated_main.find("\n", resume_return)
    if resume_return_end < 0:
        resume_return_end = len(updated_main)
    updated_main = (
        updated_main[:prompt_start]
        + "    # Format recorded/supplied facts with a stable template so model analysis can never appear in a resume.\n"
        + "    resume = build_professional_resume_markdown(profile)\n"
        + updated_main[resume_return:resume_return_end].replace(
            '"notice": "AI-generated draft: review all details before applying."',
            '"notice": "Resume formatted from registered and student-supplied details. Review all entries before applying."',
        )
        + updated_main[resume_return_end:]
    )
    updated_main = updated_main.replace(
        'app = FastAPI(',
        f'# {MARKER}: factual routing, safe model output, and template-based resume formatting\napp = FastAPI(',
        1,
    )

    # Install service/helper first, then save the updated route file.
    shutil.copy2(service_source, service_py)
    shutil.copy2(helper_source, helper_target)
    main_py.write_text(updated_main, encoding="utf-8")

    print("Omni360 AI output fix installed.")
    print(f"Backup created at: {backup_dir}")
    print("Updated: backend/main.py, backend/ai_service.py")
    print("Added: backend/ai_output_helpers.py")
    print("No database tables or records were changed.")


if __name__ == "__main__":
    main()

from __future__ import annotations
import argparse
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path

ROUTE_RE = re.compile(r"(?m)^@app\.get\([\"']/?ai/health[\"']\)\s*$")
ANCHOR = '@app.post("/ai/chat")'

HEALTH_ROUTE = r'''@app.get("/ai/health")
def ai_health():
    """Report whether the local Ollama service and configured model are available."""
    # Import inside the endpoint so this diagnostic route does not prevent FastAPI from
    # starting if an older ai_service.py has not yet implemented get_ollama_status().
    try:
        from backend.ai_service import get_ollama_status
        status = get_ollama_status()
        if not isinstance(status, dict):
            status = {"connected": False, "model_available": False, "message": "Ollama status returned an unexpected result."}
    except (ImportError, AttributeError):
        import json as _json
        import os as _os
        import urllib.request as _urlrequest
        from backend.ai_service import OLLAMA_URL, OLLAMA_MODEL
        base_url = _os.getenv("OMNI360_OLLAMA_BASE_URL", OLLAMA_URL.rsplit("/api/chat", 1)[0]).rstrip("/")
        model_name = _os.getenv("OMNI360_OLLAMA_MODEL", OLLAMA_MODEL)
        try:
            request = _urlrequest.Request(base_url + "/api/tags", method="GET")
            with _urlrequest.urlopen(request, timeout=4) as response:
                payload = _json.loads(response.read().decode("utf-8"))
            names = [str(item.get("name", "")) for item in payload.get("models", [])]
            available = any(name == model_name or name.startswith(model_name + "-") for name in names)
            status = {
                "connected": True,
                "model": model_name,
                "model_available": available,
                "available_models": names,
                "message": (f"Ollama is connected and model {model_name} is installed." if available
                            else f"Ollama is running, but model {model_name} is not installed. Run: ollama pull {model_name}"),
            }
        except Exception as exc:
            status = {
                "connected": False,
                "model": model_name,
                "model_available": False,
                "available_models": [],
                "message": f"Cannot connect to Ollama at {base_url}: {type(exc).__name__}. Start Ollama and try again.",
            }
    status["success"] = bool(status.get("connected") and status.get("model_available"))
    return status


'''


def main() -> int:
    parser = argparse.ArgumentParser(description="Repair missing Omni360 /ai/health route")
    parser.add_argument("--project-root", required=True, help="Path to the Omni360 project root")
    args = parser.parse_args()
    root = Path(args.project_root).expanduser().resolve()
    main_path = root / "backend" / "main.py"
    if not main_path.is_file():
        print(f"ERROR: Cannot find {main_path}", file=sys.stderr)
        return 2

    original = main_path.read_text(encoding="utf-8")
    if ROUTE_RE.search(original):
        print("The /ai/health route already exists in this backend/main.py.")
        print("If browser requests still return 404, verify which module Uvicorn imports with:")
        print('python -c "import backend.main; print(backend.main.__file__); print([getattr(r, \'path\', \'\') for r in backend.main.app.routes if \'ai/health\' in getattr(r, \'path\', \'\')])"')
        return 0

    if ANCHOR not in original:
        print(f'ERROR: Could not find {ANCHOR!r} in backend/main.py; no files changed.', file=sys.stderr)
        return 1

    patched = original.replace(ANCHOR, HEALTH_ROUTE + ANCHOR, 1)
    try:
        compile(patched, str(main_path), "exec")
    except SyntaxError as exc:
        print(f"ERROR: Proposed patch failed syntax validation: {exc}; no files changed.", file=sys.stderr)
        return 1

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_dir = root / "backups" / f"before_ai_health_route_fix_{stamp}"
    backup_dir.mkdir(parents=True, exist_ok=False)
    shutil.copy2(main_path, backup_dir / "main.py")
    main_path.write_text(patched, encoding="utf-8", newline="\n")
    print("Added the missing GET /ai/health route to backend/main.py.")
    print(f"Backup: {backup_dir / 'main.py'}")
    print("Python syntax validation passed. No database or frontend files were changed.")
    print("Restart Uvicorn, then open http://127.0.0.1:8000/ai/health .")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())

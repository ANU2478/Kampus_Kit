from __future__ import annotations

import argparse
import shutil
import sys
from datetime import datetime
from pathlib import Path


def replace_once(text: str, old: str, new: str, label: str) -> str:
    count = text.count(old)
    if count != 1:
        raise RuntimeError(f"Could not safely patch {label}: expected one matching block, found {count}.")
    return text.replace(old, new, 1)


def transform_app(source: str) -> str:
    preview_component = r'''function ResumeInlineText({ text }) {
  const parts = String(text || "").replace(/\\\*/g, "*").split(/(\*\*[^*]+?\*\*|\[[^\]]+\]\(https?:\/\/[^)]+\))/g);
  return <>{parts.map((part, index) => {
    if (!part) return null;
    if (part.startsWith("**") && part.endsWith("**")) return <strong key={index}>{part.slice(2, -2)}</strong>;
    const link = part.match(/^\[([^\]]+)\]\((https?:\/\/[^)]+)\)$/);
    if (link) return <a key={index} href={link[2]} target="_blank" rel="noreferrer">{link[1]}</a>;
    return <span key={index}>{part.replace(/`/g, "")}</span>;
  })}</>;
}

function ResumePreview({ markdown }) {
  const lines = String(markdown || "").split(/\r?\n/);
  let foundTitle = false;
  return <div style={{ maxWidth: "820px", margin: "18px auto 0", padding: "28px 34px", background: "#fff", color: "#28303a", border: "1px solid #d9e0e8", borderRadius: "8px", boxShadow: "0 8px 24px rgba(15, 23, 42, .06)", fontFamily: "Arial, Helvetica, sans-serif", fontSize: "14px", lineHeight: 1.55 }}>
    {lines.map((rawLine, index) => {
      const line = rawLine.trim();
      if (!line) return null;
      if (line.startsWith("# ")) {
        foundTitle = true;
        return <h1 key={index} style={{ textAlign: "center", fontSize: "28px", lineHeight: 1.2, color: "#18395c", margin: "0 0 9px", letterSpacing: ".2px" }}><ResumeInlineText text={line.slice(2)} /></h1>;
      }
      if (line.startsWith("## ")) return <h2 key={index} style={{ margin: "20px 0 8px", paddingBottom: "4px", borderBottom: "1px solid #cbd5e1", fontSize: "15px", lineHeight: 1.3, color: "#18395c", letterSpacing: ".4px", textTransform: "uppercase" }}><ResumeInlineText text={line.slice(3)} /></h2>;
      if (line.startsWith("### ")) return <h3 key={index} style={{ margin: "11px 0 4px", fontSize: "14px", color: "#243b53" }}><ResumeInlineText text={line.slice(4)} /></h3>;
      if (/^[-*]\s+/.test(line) || /^\d+[.)]\s+/.test(line)) return <div key={index} style={{ display: "flex", gap: "9px", paddingLeft: "10px", margin: "3px 0" }}><span style={{ color: "#18395c" }}>•</span><div><ResumeInlineText text={line.replace(/^(?:[-*]|\d+[.)])\s+/, "")} /></div></div>;
      const isTopContact = foundTitle && !lines.slice(0, index).some((previous) => /^##\s+/.test(previous.trim()));
      return <p key={index} style={{ margin: isTopContact ? "0 0 7px" : "4px 0", textAlign: isTopContact ? "center" : "left", color: isTopContact ? "#4b5563" : "inherit", fontSize: isTopContact ? "12px" : "14px" }}><ResumeInlineText text={line} /></p>;
    })}
  </div>;
}

'''
    # Insert resume visual components.
    source = replace_once(source, "function App() {", preview_component + "function App() {", "resume preview component")

    source = replace_once(
        source,
        '  const [resumeDraft, setResumeDraft] = useState("");\n  const [resumeBusy, setResumeBusy] = useState(false);\n  const [resumeError, setResumeError] = useState("");',
        '  const [resumeDraft, setResumeDraft] = useState("");\n  const [resumeBusy, setResumeBusy] = useState(false);\n  const [resumeError, setResumeError] = useState("");\n  const [resumeDownloadBusy, setResumeDownloadBusy] = useState("");',
        "resume export state",
    )
    source = replace_once(
        source,
        '  const [adminFacultyHostelRoleSavingId, setAdminFacultyHostelRoleSavingId] = useState(null);\n  const [adminFacultyHostelRoleDrafts, setAdminFacultyHostelRoleDrafts] = useState({});',
        '  const [adminFacultyHostelRoleSavingId, setAdminFacultyHostelRoleSavingId] = useState(null);\n  const [adminFacultyHostelRoleDrafts, setAdminFacultyHostelRoleDrafts] = useState({});\n  const [adminFacultyDepartmentDrafts, setAdminFacultyDepartmentDrafts] = useState({});\n  const [adminFacultyDepartmentSavingId, setAdminFacultyDepartmentSavingId] = useState(null);',
        "faculty department editor state",
    )
    source = replace_once(
        source,
        '        setResumeNotes([profile.career_objective, profile.linkedin_url, profile.github_url, profile.portfolio_url, profile.other_links].filter(Boolean).join("\\n"));',
        '        setResumeNotes("");',
        "resume additional details initialization",
    )
    source = replace_once(source, '        setResumeExperience(profile.experience || profile.internships || "");', '        setResumeExperience(profile.experience || "");', "resume experience load deduplication")
    source = replace_once(source, '        setResumeExperience(placementProfile.experience || placementProfile.internships || "");', '        setResumeExperience(placementProfile.experience || "");', "resume experience save deduplication")
    source = replace_once(source, '          experience: resumeExperience || placementProfile.experience || placementProfile.internships,', '          experience: resumeExperience || placementProfile.experience,', "resume experience payload deduplication")
    source = replace_once(
        source,
        '          summary_notes: [resumeNotes, placementProfile.career_objective, placementProfile.linkedin_url,\n            placementProfile.github_url, placementProfile.portfolio_url, placementProfile.other_links].filter(Boolean).join("\\n"),',
        '          // Profile links/objective are already stored in placementProfile and are sent separately by the backend.\n          // Only send the separate Additional details field here to avoid repeating facts.\n          summary_notes: resumeNotes,',
        "resume duplicate profile notes fix",
    )

    download_anchor = '''  const downloadResume = () => {
    if (!resumeDraft) return;
    const blob = new Blob([resumeDraft], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a"); anchor.href = url; anchor.download = `${(studentData?.name || "student").toLowerCase().replace(/[^a-z0-9]+/g, "-")}-resume.md`;
    document.body.appendChild(anchor); anchor.click(); anchor.remove(); URL.revokeObjectURL(url);
  };
'''
    export_handler = download_anchor + '''
  const downloadResumeFile = async (format) => {
    if (!resumeDraft || !studentData?.id) return;
    setResumeDownloadBusy(format);
    setResumeError("");
    try {
      const response = await fetch(`${API_BASE_URL}/ai/resume/export/${format}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ student_id: Number(studentData.id), resume: resumeDraft }),
      });
      if (!response.ok) {
        const errorData = await readResponse(response);
        throw new Error(errorData.detail || errorData.message || `Unable to export ${format.toUpperCase()}.`);
      }
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      const safeName = (studentData?.name || "student").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "student";
      anchor.href = url;
      anchor.download = `${safeName}-resume.${format}`;
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (error) {
      setResumeError(error.message || `Unable to export ${format.toUpperCase()} resume.`);
    } finally {
      setResumeDownloadBusy("");
    }
  };
'''
    source = replace_once(source, download_anchor, export_handler, "Word/PDF download handler")

    hostel_handler = '''  const handleAdminFacultyHostelRoleUpdate = async (facultyId) => {
    const hostelRole = adminFacultyHostelRoleDrafts[facultyId] || "Faculty";
    setAdminFacultyHostelRoleSavingId(facultyId);
    const { response, data } = await apiRequest(`/admin/faculty/${facultyId}?hostel_role=${encodeURIComponent(hostelRole)}`, { method: "PUT" });
    if (response?.ok && data.success !== false) {
      await loadAdminUsers();
    } else {
      setAdminUsersError(data.message || "Unable to update hostel authority role.");
    }
    setAdminFacultyHostelRoleSavingId(null);
  };
'''
    department_handler = hostel_handler + '''
  const handleAdminFacultyDepartmentUpdate = async (facultyId) => {
    const department = String(adminFacultyDepartmentDrafts[facultyId] ?? "").trim();
    if (!department) {
      setAdminUsersError("Enter the exact department name configured in Admin → Academic Structure.");
      return;
    }
    setAdminUsersError("");
    setAdminFacultyDepartmentSavingId(facultyId);
    const { response, data } = await apiRequest(`/admin/faculty/${facultyId}?department=${encodeURIComponent(department)}`, { method: "PUT" });
    if (response?.ok && data.success !== false) {
      await loadAdminUsers();
    } else {
      setAdminUsersError(data.message || "Unable to update faculty department.");
    }
    setAdminFacultyDepartmentSavingId(null);
  };
'''
    source = replace_once(source, hostel_handler, department_handler, "faculty department update handler")

    faculty_load_old = '''    if (facultyResult.response?.ok) {
      setAdminFaculty(Array.isArray(facultyResult.data.faculty) ? facultyResult.data.faculty : []);
    } else {
      errors.push(facultyResult.data.message || "Unable to load faculty.");
    }
'''
    faculty_load_new = '''    if (facultyResult.response?.ok) {
      const facultyRecords = Array.isArray(facultyResult.data.faculty) ? facultyResult.data.faculty : [];
      setAdminFaculty(facultyRecords);
      setAdminFacultyDepartmentDrafts(Object.fromEntries(facultyRecords.map((item) => [item.id, item.department || ""])));
      setAdminFacultyHostelRoleDrafts(Object.fromEntries(facultyRecords.map((item) => [item.id, item.hostel_role || "Faculty"])));
    } else {
      errors.push(facultyResult.data.message || "Unable to load faculty.");
    }
'''
    source = replace_once(source, faculty_load_old, faculty_load_new, "faculty departments load")

    faculty_ui_old = '''                                  <div className="form-group">
                                    <label>Hostel Authority Role</label>
                                    <div style={{ display: "flex", gap: "8px", flexWrap: "wrap" }}>
'''
    faculty_ui_new = '''                                  <div className="form-group">
                                    <label>Faculty Department (must match Academic Structure)</label>
                                    <div style={{ display: "flex", gap: "8px", flexWrap: "wrap" }}>
                                      <input value={adminFacultyDepartmentDrafts[faculty.id] ?? faculty.department ?? ""} onChange={(e) => setAdminFacultyDepartmentDrafts((current) => ({ ...current, [faculty.id]: e.target.value }))} placeholder="e.g. Computer Applications" />
                                      <button type="button" disabled={adminFacultyDepartmentSavingId === faculty.id} onClick={() => handleAdminFacultyDepartmentUpdate(faculty.id)}>{adminFacultyDepartmentSavingId === faculty.id ? "Saving..." : "Save Department"}</button>
                                    </div>
                                    <small>Use the exact Department name from Academic Structure. Course names such as MCA are not department names.</small>
                                  </div>
                                  <div className="form-group">
                                    <label>Hostel Authority Role</label>
                                    <div style={{ display: "flex", gap: "8px", flexWrap: "wrap" }}>
'''
    source = replace_once(source, faculty_ui_old, faculty_ui_new, "faculty department editor UI")

    resume_ui_old = '''            {resumeError && <div className="error-box">{resumeError}</div>}
            {resumeDraft && <div className="data-card"><h3>Your resume draft</h3><p>Review all details and replace any placeholders before using it.</p><pre style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere", fontFamily: "inherit" }}>{resumeDraft}</pre><button type="button" onClick={downloadResume}>⬇ Download resume (.md)</button></div>}
'''
    resume_ui_new = '''            {resumeError && <div className="error-box">{resumeError}</div>}
            {resumeDraft && <div className="data-card"><h3>Your resume draft</h3><p>Review your details carefully. Repeated lines are removed, missing information is omitted, and no achievements should be invented.</p><ResumePreview markdown={resumeDraft} /><div style={{ display: "flex", gap: "10px", flexWrap: "wrap", marginTop: "16px" }}><button type="button" disabled={Boolean(resumeDownloadBusy)} onClick={() => downloadResumeFile("docx")}>{resumeDownloadBusy === "docx" ? "Preparing Word file..." : "⬇ Download Word (.docx)"}</button><button type="button" disabled={Boolean(resumeDownloadBusy)} onClick={() => downloadResumeFile("pdf")}>{resumeDownloadBusy === "pdf" ? "Preparing PDF..." : "⬇ Download PDF (.pdf)"}</button><button type="button" onClick={downloadResume}>Download Markdown (.md)</button></div></div>}
'''
    source = replace_once(source, resume_ui_old, resume_ui_new, "resume preview and export buttons")
    return source


def transform_timetable_panel(source: str) -> str:
    old = '      {!loading && !department && <div className="error-box">Your Faculty department does not match a configured Academic Structure department. Ask Admin to align the department names.</div>}\n'
    new = '''      {!loading && !department && <div className="error-box">
        <strong>Faculty department mismatch.</strong>
        <p style={{ marginBottom: 6 }}>This Faculty profile is assigned to <strong>{faculty?.department || "no department"}</strong>, but timetable management is configured by Academic Structure departments.</p>
        <p style={{ marginBottom: 6 }}>Configured departments: <strong>{departments.length ? departments.map((item) => item.name).filter(Boolean).join(", ") : "none yet"}</strong>.</p>
        <p style={{ marginBottom: 0 }}>Ask Admin to open <strong>User Management → Faculty</strong> and change this Faculty Department to the exact configured department name. Course names such as MCA are not a substitute for the department. Admin must still explicitly appoint a Timetable Coordinator; other faculty remain read-only.</p>
      </div>}
'''
    return replace_once(source, old, new, "faculty timetable department warning")


def transform_main(source: str, payload_dir: Path) -> str:
    source = replace_once(source, 'from pathlib import Path\n', 'from pathlib import Path\nfrom io import BytesIO\n', "main bytes import")
    source = replace_once(source, 'from fastapi.staticfiles import StaticFiles\n', 'from fastapi.staticfiles import StaticFiles\nfrom fastapi.responses import StreamingResponse\n', "streaming response import")
    source = replace_once(source, 'from backend.ai_service import ask_omni_ai\n', 'from backend.ai_service import ask_omni_ai\nfrom backend.resume_ai import ask_omni_ai_direct, clean_resume_markdown, RESUME_SYSTEM_PROMPT\nfrom backend.resume_export import build_resume_docx, build_resume_pdf\n', "resume helper imports")
    old_model = '''class AIResumeRequest(BaseModel):
    student_id: int
    target_role: Optional[str] = "Entry-level role / internship"
    skills: Optional[str] = ""
    projects: Optional[str] = ""
    experience: Optional[str] = ""
    achievements: Optional[str] = ""
    summary_notes: Optional[str] = ""
'''
    new_model = old_model + '''

class ResumeExportRequest(BaseModel):
    student_id: int
    resume: str
'''
    source = replace_once(source, old_model, new_model, "resume export request model")
    route_marker = '@app.post("/ai/resume")\ndef ai_resume_builder('
    if source.count(route_marker) != 1:
        raise RuntimeError("Could not safely patch resume endpoint: expected one existing /ai/resume endpoint.")
    route_start = source.index(route_marker)
    tail = (payload_dir / "backend" / "ai_resume_tail.txt").read_text(encoding="utf-8")
    source = source[:route_start] + tail
    return source


def main() -> int:
    parser = argparse.ArgumentParser(description="Install Omni360 timetable-department and resume quality/export improvements.")
    parser.add_argument("--project-root", default=".", help="Path to the Omni360_2 project root")
    args = parser.parse_args()
    root = Path(args.project_root).resolve()
    payload_dir = Path(__file__).resolve().parent / "payload"
    targets = {
        "app": root / "frontend" / "src" / "App.jsx",
        "timetable": root / "frontend" / "src" / "FacultyTimetablePanel.jsx",
        "main": root / "backend" / "main.py",
        "requirements": root / "requirements.txt",
    }
    required = [targets["app"], targets["timetable"], targets["main"], targets["requirements"]]
    missing = [str(path) for path in required if not path.exists()]
    if missing:
        print("ERROR: This does not look like your Omni360_2 project. Missing:\n  " + "\n  ".join(missing), file=sys.stderr)
        return 2

    try:
        # Transform content in memory before writing, so a failed match doesn't partially patch the app.
        updated_app = transform_app(targets["app"].read_text(encoding="utf-8"))
        updated_panel = transform_timetable_panel(targets["timetable"].read_text(encoding="utf-8"))
        updated_main = transform_main(targets["main"].read_text(encoding="utf-8"), payload_dir)
        requirements = targets["requirements"].read_text(encoding="utf-8")
        if "python-docx" not in requirements.lower():
            requirements = requirements.rstrip() + "\npython-docx>=1.1.2\n"
        if "reportlab" not in requirements.lower():
            requirements = requirements.rstrip() + "\nreportlab>=4.2.0\n"
    except Exception as exc:
        print(f"ERROR: No project files were changed. {exc}", file=sys.stderr)
        print("If your files have changed since the supplied project ZIP, share the current files so the patch can be adapted safely.", file=sys.stderr)
        return 3

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup = root / f"backup_before_resume_timetable_fix_{timestamp}"
    backup.mkdir(parents=True, exist_ok=False)
    for key, path in targets.items():
        shutil.copy2(path, backup / path.name)
    for helper_name in ("resume_ai.py", "resume_export.py"):
        existing_helper = root / "backend" / helper_name
        if existing_helper.exists():
            shutil.copy2(existing_helper, backup / f"{helper_name}.before_patch")

    # Add the two helper modules after the original backend files are backed up.
    shutil.copy2(payload_dir / "backend" / "resume_ai.py", root / "backend" / "resume_ai.py")
    shutil.copy2(payload_dir / "backend" / "resume_export.py", root / "backend" / "resume_export.py")
    targets["app"].write_text(updated_app, encoding="utf-8")
    targets["timetable"].write_text(updated_panel, encoding="utf-8")
    targets["main"].write_text(updated_main, encoding="utf-8")
    targets["requirements"].write_text(requirements, encoding="utf-8")

    print("Omni360 patch applied successfully.")
    print(f"Backups saved at: {backup}")
    print("Changes: more specific Faculty department mismatch help; Admin can correct Faculty department; resume prompt/output de-duplication; professional resume preview; real .docx and .pdf downloads.")
    print("Next: activate your existing venv, run `pip install -r requirements.txt`, and restart FastAPI. Then refresh the website with Ctrl+F5.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

from __future__ import annotations

import argparse
import datetime as dt
import shutil
from pathlib import Path


def replace_once(text: str, old: str, new: str, label: str) -> str:
    count = text.count(old)
    if count != 1:
        raise RuntimeError(f"Could not safely patch {label}: expected one matching code block, found {count}. No project files have been changed yet.")
    return text.replace(old, new, 1)


def ensure_replace(text: str, marker: str, old: str, new: str, label: str) -> str:
    if marker in text:
        return text
    return replace_once(text, old, new, label)


def patch_main(text: str) -> str:
    text = ensure_replace(
        text,
        "from backend.directory_lifecycle_routes import (",
        '''from backend.academic_routes import (\n    router as academic_router,\n    assert_timetable_coordinator,\n)\n''',
        '''from backend.academic_routes import (\n    router as academic_router,\n    assert_timetable_coordinator,\n)\nfrom backend.directory_lifecycle_routes import (\n    router as directory_lifecycle_router,\n    is_account_active,\n)\n''',
        "backend/main.py route imports",
    )
    text = ensure_replace(text, "app.include_router(directory_lifecycle_router)", "app.include_router(academic_router)\n", "app.include_router(academic_router)\napp.include_router(directory_lifecycle_router)\n", "backend/main.py router registration")

    text = ensure_replace(
        text,
        'return ("Student", student) if is_account_active',
        '''    student = db.query(Student).filter(Student.email == email).first()\n    if student:\n        return "Student", student\n\n    faculty = db.query(Faculty).filter(Faculty.email == email).first()\n    if faculty:\n        return "Faculty", faculty\n''',
        '''    student = db.query(Student).filter(Student.email == email).first()\n    if student:\n        return ("Student", student) if is_account_active(db, "Student", student.id) else (None, None)\n\n    faculty = db.query(Faculty).filter(Faculty.email == email).first()\n    if faculty:\n        return ("Faculty", faculty) if is_account_active(db, "Faculty", faculty.id) else (None, None)\n''',
        "registered-user active status checks",
    )

    text = ensure_replace(
        text,
        'if not student or not is_account_active(db, "Student", student.id):',
        '''    if not student:\n        return {\n            "success": False,\n            "message": "Invalid email or password"\n        }\n\n    if not student.password_hash:\n''',
        '''    if not student or not is_account_active(db, "Student", student.id):\n        return {\n            "success": False,\n            "message": "Invalid email or password, or this account has been removed from active campus access."\n        }\n\n    if not student.password_hash:\n''',
        "legacy Student login deactivation guard",
    )
    text = ensure_replace(
        text,
        'if not faculty or not is_account_active(db, "Faculty", faculty.id):',
        '''    if not faculty:\n        raise HTTPException(\n            status_code=401,\n            detail="Invalid faculty email or password."\n        )\n\n    if not faculty.password_hash:\n''',
        '''    if not faculty or not is_account_active(db, "Faculty", faculty.id):\n        raise HTTPException(\n            status_code=401,\n            detail="Invalid faculty email or password, or this account has been removed from active campus access."\n        )\n\n    if not faculty.password_hash:\n''',
        "legacy Faculty login deactivation guard",
    )

    text = ensure_replace(
        text,
        "include_inactive: bool = False,",
        '''def admin_get_students(\n    search: Optional[str] = None,\n    db: Session = Depends(get_db)\n):\n    """Return all registered students for Admin User Management."""\n    query = db.query(Student).order_by(Student.id.desc())\n    students = query.all()\n''',
        '''def admin_get_students(\n    search: Optional[str] = None,\n    include_inactive: bool = False,\n    db: Session = Depends(get_db)\n):\n    """Return active students by default; Admin can include former students."""\n    query = db.query(Student).order_by(Student.id.desc())\n    students = [student for student in query.all() if include_inactive or is_account_active(db, "Student", student.id)]\n''',
        "Admin student listing",
    )
    text = ensure_replace(
        text,
        'return {"success": True, "count": len(records), "students": records}',
        '''    return {\n        "success": True,\n        "count": len(students),\n        "students": [admin_student_record(student) for student in students]\n    }\n''',
        '''    records = []\n    for student in students:\n        record = admin_student_record(student)\n        if not is_account_active(db, "Student", student.id):\n            record["account_status"] = "Inactive (Removed)"\n        records.append(record)\n    return {"success": True, "count": len(records), "students": records}\n''',
        "Admin student statuses",
    )
    text = ensure_replace(
        text,
        'faculty_members = [faculty for faculty in query.all() if include_inactive or is_account_active',
        '''def admin_get_faculty(\n    search: Optional[str] = None,\n    db: Session = Depends(get_db)\n):\n    """Return all registered faculty members for Admin User Management."""\n    query = db.query(Faculty).order_by(Faculty.id.desc())\n    faculty_members = query.all()\n''',
        '''def admin_get_faculty(\n    search: Optional[str] = None,\n    include_inactive: bool = False,\n    db: Session = Depends(get_db)\n):\n    """Return active faculty by default; Admin can include former staff."""\n    query = db.query(Faculty).order_by(Faculty.id.desc())\n    faculty_members = [faculty for faculty in query.all() if include_inactive or is_account_active(db, "Faculty", faculty.id)]\n''',
        "Admin faculty listing",
    )
    text = ensure_replace(
        text,
        'return {"success": True, "count": len(records), "faculty": records}',
        '''    return {\n        "success": True,\n        "count": len(faculty_members),\n        "faculty": [admin_faculty_record(faculty) for faculty in faculty_members]\n    }\n''',
        '''    records = []\n    for faculty in faculty_members:\n        record = admin_faculty_record(faculty)\n        if not is_account_active(db, "Faculty", faculty.id):\n            record["account_status"] = "Inactive (Removed)"\n        records.append(record)\n    return {"success": True, "count": len(records), "faculty": records}\n''',
        "Admin faculty statuses",
    )
    text = ensure_replace(
        text,
        "# Release timetable responsibility when a Faculty member changes department.",
        "    if department is not None:\n        faculty.department = department.strip()\n    if hostel_role is not None:\n        set_faculty_hostel_role(faculty.id, hostel_role)\n",
        "    if department is not None:\n        new_department = department.strip()\n        if new_department.casefold() != (faculty.department or \"\").strip().casefold():\n            # Release timetable responsibility when a Faculty member changes department.\n            db.execute(text(\"DELETE FROM timetable_coordinators WHERE faculty_id = :fid\"), {\"fid\": faculty.id})\n            db.execute(text(\"UPDATE academic_subjects SET assigned_faculty_id = NULL WHERE assigned_faculty_id = :fid\"), {\"fid\": faculty.id})\n        faculty.department = new_department\n    if hostel_role is not None:\n        set_faculty_hostel_role(faculty.id, hostel_role)\n",
        "Faculty department-change academic cleanup",
    )
    return text


def patch_academic_routes(text: str) -> str:
    text = ensure_replace(
        text,
        "from backend.directory_lifecycle_routes import is_account_active, verify_admin_credentials",
        "from backend.models.faculty import Faculty\n",
        "from backend.models.faculty import Faculty\nfrom backend.directory_lifecycle_routes import is_account_active, verify_admin_credentials\n",
        "academic active-account helper import",
    )
    text = ensure_replace(
        text,
        "admin_password: str = Field(min_length=1, max_length=200)",
        "class CoordinatorAssign(BaseModel):\n    faculty_id: int",
        "class CoordinatorAssign(BaseModel):\n    faculty_id: int\n    admin_email: str = Field(min_length=3, max_length=255)\n    admin_password: str = Field(min_length=1, max_length=200)",
        "coordinator assignment admin verification schema",
    )
    text = ensure_replace(
        text,
        "    verify_admin_credentials(db, data.admin_email, data.admin_password)",
        "def assign_timetable_coordinator(department_id: int, data: CoordinatorAssign, db: Session = Depends(get_db)):\n    department = _department_or_404(db, department_id)",
        "def assign_timetable_coordinator(department_id: int, data: CoordinatorAssign, db: Session = Depends(get_db)):\n    verify_admin_credentials(db, data.admin_email, data.admin_password)\n    department = _department_or_404(db, department_id)",
        "coordinator reassignment requires verified Admin credentials",
    )
    text = ensure_replace(
        text,
        "inactive and cannot manage timetable entries.",
        "    faculty = _faculty_or_404(db, faculty_id)\n    department_name = (faculty.department or \"\").strip().casefold()\n",
        "    faculty = _faculty_or_404(db, faculty_id)\n    if not is_account_active(db, \"Faculty\", faculty.id):\n        raise HTTPException(status_code=403, detail=\"This Faculty account is inactive and cannot manage timetable entries.\")\n    department_name = (faculty.department or \"\").strip().casefold()\n",
        "inactive timetable coordinator check",
    )
    text = ensure_replace(
        text,
        "is_account_active(db, \"Faculty\", f.id) and",
        "    matched = [f for f in faculty_members if (f.department or \"\").strip().casefold() == department.name.casefold()]\n",
        "    matched = [f for f in faculty_members if is_account_active(db, \"Faculty\", f.id) and (f.department or \"\").strip().casefold() == department.name.casefold()]\n",
        "active faculty directory filtering",
    )
    text = ensure_replace(
        text,
        "An inactive Faculty account cannot be appointed as Timetable Coordinator.",
        "    faculty = _faculty_or_404(db, data.faculty_id)\n    if (faculty.department or \"\").strip().casefold() != department.name.casefold():\n",
        "    faculty = _faculty_or_404(db, data.faculty_id)\n    if not is_account_active(db, \"Faculty\", faculty.id):\n        raise HTTPException(status_code=400, detail=\"An inactive Faculty account cannot be appointed as Timetable Coordinator.\")\n    if (faculty.department or \"\").strip().casefold() != department.name.casefold():\n",
        "inactive coordinator appointment validation",
    )
    return text


def patch_app(text: str) -> str:
    text = ensure_replace(text, 'import FacultyDirectory from "./FacultyDirectory";', 'import FacultyTimetablePanel from "./FacultyTimetablePanel";\n', 'import FacultyTimetablePanel from "./FacultyTimetablePanel";\nimport FacultyDirectory from "./FacultyDirectory";\n', "frontend directory import")

    text = ensure_replace(
        text, '<AcademicStructureAdmin adminEmail={adminData?.email || ""} />',
        '<AcademicStructureAdmin />',
        '<AcademicStructureAdmin adminEmail={adminData?.email || ""} />',
        "Admin email for coordinator reassignment verification",
    )

    text = ensure_replace(
        text, "const [adminIncludeInactive, setAdminIncludeInactive] = useState(false);",
        '  const [adminUserTab, setAdminUserTab] = useState("students");\n',
        '  const [adminUserTab, setAdminUserTab] = useState("students");\n  const [adminIncludeInactive, setAdminIncludeInactive] = useState(false);\n  const [adminFacultyDepartmentDrafts, setAdminFacultyDepartmentDrafts] = useState({});\n  const [adminFacultyDepartmentSavingId, setAdminFacultyDepartmentSavingId] = useState(null);\n  const [facultyDirectoryOpen, setFacultyDirectoryOpen] = useState(false);\n',
        "Admin directory/lifecycle state",
    )

    text = ensure_replace(
        text, "const loadAdminUsers = async (includeInactiveOverride = adminIncludeInactive) => {",
        '''  const loadAdminUsers = async () => {\n    setAdminUsersLoading(true);\n    setAdminUsersError("");\n\n    const search = adminUserSearch.trim();\n    const query = search ? `?search=${encodeURIComponent(search)}` : "";\n\n    const [studentsResult, facultyResult] = await Promise.all([\n''',
        '''  const loadAdminUsers = async (includeInactiveOverride = adminIncludeInactive) => {\n    setAdminUsersLoading(true);\n    setAdminUsersError("");\n\n    const params = new URLSearchParams();\n    const search = adminUserSearch.trim();\n    if (search) params.set("search", search);\n    if (includeInactiveOverride) params.set("include_inactive", "true");\n    const query = params.toString() ? `?${params.toString()}` : "";\n\n    const [studentsResult, facultyResult] = await Promise.all([\n''',
        "Admin user list query parameters",
    )

    after_role = '''  const handleAdminFacultyHostelRoleUpdate = async (facultyId) => {\n    const hostelRole = adminFacultyHostelRoleDrafts[facultyId] || "Faculty";\n    setAdminFacultyHostelRoleSavingId(facultyId);\n    const { response, data } = await apiRequest(`/admin/faculty/${facultyId}?hostel_role=${encodeURIComponent(hostelRole)}`, { method: "PUT" });\n    if (response?.ok && data.success !== false) {\n      await loadAdminUsers();\n    } else {\n      setAdminUsersError(data.message || "Unable to update hostel authority role.");\n    }\n    setAdminFacultyHostelRoleSavingId(null);\n  };\n'''
    appended_handlers = after_role + '''\n  const handleAdminFacultyDepartmentUpdate = async (facultyId) => {\n    const facultyRecord = adminFaculty.find((item) => item.id === facultyId);\n    const department = String(adminFacultyDepartmentDrafts[facultyId] ?? facultyRecord?.department ?? "").trim();\n    if (!department) { setAdminUsersError("Department is required. Use the exact Academic Structure department name."); return; }\n    setAdminFacultyDepartmentSavingId(facultyId);\n    const { response, data } = await apiRequest(`/admin/faculty/${facultyId}?department=${encodeURIComponent(department)}`, { method: "PUT" });\n    if (response?.ok && data.success !== false) {\n      await loadAdminUsers();\n      setAdminUsersError("");\n    } else setAdminUsersError(data.detail || data.message || "Unable to update faculty department.");\n    setAdminFacultyDepartmentSavingId(null);\n  };\n\n  const handleAdminAccountLifecycle = async (role, recordId, personName, restore = false) => {\n    const actionLabel = restore ? "restore access for" : "remove";\n    if (!window.confirm(`Are you sure you want to ${actionLabel} ${personName}? ${restore ? "The account will be returned to active management." : "Their login will be blocked and historical campus records will be retained."}`)) return;\n    const adminPassword = window.prompt(`Enter your current Admin password to ${restore ? "restore" : "remove"} ${personName}:`);\n    if (adminPassword === null || !adminPassword) return;\n    let reason = "";\n    if (!restore) { reason = window.prompt("Reason (for example: graduated, left the college, employment ended):", "Account removed by Admin") || "Account removed by Admin"; }\n    setAdminUsersError("");\n    const { response, data } = await apiRequest(restore ? "/admin/accounts/reactivate" : "/admin/accounts/deactivate", {\n      method: "POST", headers: { "Content-Type": "application/json" },\n      body: JSON.stringify({ role, record_id: recordId, reason, admin_email: adminData?.email || "", admin_password: adminPassword }),\n    });\n    if (response?.ok && data.success !== false) { await loadAdminUsers(); await loadAdminDashboardSummary(); }\n    else setAdminUsersError(data.detail || data.message || `Unable to ${actionLabel} ${personName}.`);\n  };\n'''
    lifecycle_handler = '''  const handleAdminAccountLifecycle = async (role, recordId, personName, restore = false) => {
    const actionLabel = restore ? "restore access for" : "remove";
    if (!window.confirm(`Are you sure you want to ${actionLabel} ${personName}? ${restore ? "The account will be returned to active management." : "Their login will be blocked and historical campus records will be retained."}`)) return;
    const adminPassword = window.prompt(`Enter your current Admin password to ${restore ? "restore" : "remove"} ${personName}:`);
    if (adminPassword === null || !adminPassword) return;
    let reason = "";
    if (!restore) { reason = window.prompt("Reason (for example: graduated, left the college, employment ended):", "Account removed by Admin") || "Account removed by Admin"; }
    setAdminUsersError("");
    const { response, data } = await apiRequest(restore ? "/admin/accounts/reactivate" : "/admin/accounts/deactivate", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ role, record_id: recordId, reason, admin_email: adminData?.email || "", admin_password: adminPassword }),
    });
    if (response?.ok && data.success !== false) { await loadAdminUsers(); await loadAdminDashboardSummary(); }
    else setAdminUsersError(data.detail || data.message || `Unable to ${actionLabel} ${personName}.`);
  };
'''
    if "const handleAdminAccountLifecycle = async" not in text:
        if "const handleAdminFacultyDepartmentUpdate = async" in text:
            lifecycle_anchor = "  const loadAdminFacultyComplaints = async () => {"
            text = replace_once(text, lifecycle_anchor, lifecycle_handler + "\n\n" + lifecycle_anchor, "Admin account lifecycle handler")
        else:
            text = replace_once(text, after_role, appended_handlers, "Admin department and lifecycle handlers")

    text = ensure_replace(text, 'setFacultyDirectoryOpen(true)', '          <button onClick={() => { setMenuOpen(false); openAuth("login"); }}>👨‍🏫 Faculty</button>\n', '          <button onClick={() => { setMenuOpen(false); openAuth("login"); }}>👨‍🏫 Faculty</button>\n          <button onClick={() => { setMenuOpen(false); setFacultyDirectoryOpen(true); }}>📚 Faculty Directory</button>\n', "public directory navigation link")
    text = ensure_replace(text, '<FacultyDirectory onClose={() => setFacultyDirectoryOpen(false)} />', '      {menuOpen && <div className="menu-overlay" onClick={() => setMenuOpen(false)} />}\n', '      {menuOpen && <div className="menu-overlay" onClick={() => setMenuOpen(false)} />}\n      {facultyDirectoryOpen && <FacultyDirectory onClose={() => setFacultyDirectoryOpen(false)} />}\n', "public directory modal")

    text = ensure_replace(text, 'onClick={() => openAdminSection("directory")}><span>👨‍🏫</span><strong>Faculty Directory</strong>', '              <button className="module-button" type="button" onClick={() => openAdminSection("academic")}><span>📚</span><strong>Academic Structure</strong><small>Departments, courses, subjects, rooms & timetable coordinator</small></button>\n', '              <button className="module-button" type="button" onClick={() => openAdminSection("academic")}><span>📚</span><strong>Academic Structure</strong><small>Departments, courses, subjects, rooms & timetable coordinator</small></button>\n              <button className="module-button" type="button" onClick={() => openAdminSection("directory")}><span>👨‍🏫</span><strong>Faculty Directory</strong><small>Verified public staff profiles, contact details & research areas</small></button>\n', "Admin Faculty Directory card")
    text = ensure_replace(text, '{adminSection === "directory" && <FacultyDirectory isAdmin', '          {adminSection === "academic" && <AcademicStructureAdmin adminEmail={adminData?.email || ""} />}\n', '          {adminSection === "academic" && <AcademicStructureAdmin adminEmail={adminData?.email || ""} />}\n          {adminSection === "directory" && <FacultyDirectory isAdmin adminEmail={adminData?.email || ""} />}\n', "Admin Faculty Directory page")

    user_buttons = '''                <button type="button" onClick={() => { setAdminFacultyFormOpen(!adminFacultyFormOpen); setAdminStudentFormOpen(false); }}>{adminFacultyFormOpen ? "Close Faculty Form" : "➕ Add Faculty"}</button>\n              </div>\n'''
    user_buttons_new = '''                <button type="button" onClick={() => { setAdminFacultyFormOpen(!adminFacultyFormOpen); setAdminStudentFormOpen(false); }}>{adminFacultyFormOpen ? "Close Faculty Form" : "➕ Add Faculty"}</button>\n                <label style={{ display: "inline-flex", alignItems: "center", gap: 8, padding: "8px 10px", border: "1px solid #cbd5e1", borderRadius: 9, cursor: "pointer" }}><input type="checkbox" checked={adminIncludeInactive} onChange={(e) => { const next = e.target.checked; setAdminIncludeInactive(next); loadAdminUsers(next); }} /> Include former / inactive accounts</label>\n                <button type="button" onClick={() => openAdminSection("directory")}>👨‍🏫 Manage Faculty Directory</button>\n              </div>\n'''
    text = ensure_replace(text, "Include former / inactive accounts", user_buttons, user_buttons_new, "User Management former-member toggle")

    student_chip = '''                                    <span className={`status-pill ${statusClass(student.account_status)}`}>{student.account_status}</span>\n'''
    student_chip_new = '''                                    <div style={{ display: "grid", justifyItems: "end", alignContent: "start", gap: 8 }}>\n                                      <span className={`status-pill ${statusClass(student.account_status)}`}>{student.account_status}</span>\n                                      {student.account_status === "Inactive (Removed)"\n                                        ? <button type="button" onClick={() => handleAdminAccountLifecycle("Student", student.id, student.name, true)}>Restore Access</button>\n                                        : <button type="button" onClick={() => handleAdminAccountLifecycle("Student", student.id, student.name, false)} style={{ background: "#b91c1c", color: "#fff" }}>Deactivate / Remove</button>}\n                                    </div>\n'''
    text = ensure_replace(text, 'handleAdminAccountLifecycle("Student"', student_chip, student_chip_new, "Student deactivate/restore buttons")

    dept_editor = '''                                  <div className="form-group" style={{ marginTop: 8 }}>\n                                    <label>Department (must match Academic Structure)</label>\n                                    <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>\n                                      <input value={adminFacultyDepartmentDrafts[faculty.id] ?? faculty.department ?? ""} onChange={(e) => setAdminFacultyDepartmentDrafts((current) => ({ ...current, [faculty.id]: e.target.value }))} />\n                                      <button type="button" disabled={adminFacultyDepartmentSavingId === faculty.id} onClick={() => handleAdminFacultyDepartmentUpdate(faculty.id)}>{adminFacultyDepartmentSavingId === faculty.id ? "Saving..." : "Save Department"}</button>\n                                    </div>\n                                  </div>\n'''
    email_anchor = '''                                  <p><strong>Email:</strong> {faculty.email}</p>\n                                  <div className="form-group">\n                                    <label>Hostel Authority Role</label>\n'''
    email_new = '''                                  <p><strong>Email:</strong> {faculty.email}</p>\n''' + dept_editor + '''                                  <div className="form-group">\n                                    <label>Hostel Authority Role</label>\n'''
    if "label>Faculty Department (must match Academic Structure)" not in text and "label>Department (must match Academic Structure)" not in text:
        text = replace_once(text, email_anchor, email_new, "Faculty department alignment control")

    faculty_chip = '''                              <span className={`status-pill ${statusClass(faculty.account_status)}`}>{faculty.account_status}</span>\n'''
    faculty_chip_new = '''                              <div style={{ display: "grid", justifyItems: "end", alignContent: "start", gap: 8 }}>\n                                <span className={`status-pill ${statusClass(faculty.account_status)}`}>{faculty.account_status}</span>\n                                {faculty.account_status === "Inactive (Removed)"\n                                  ? <button type="button" onClick={() => handleAdminAccountLifecycle("Faculty", faculty.id, faculty.name, true)}>Restore Access</button>\n                                  : <button type="button" onClick={() => handleAdminAccountLifecycle("Faculty", faculty.id, faculty.name, false)} style={{ background: "#b91c1c", color: "#fff" }}>Deactivate / Remove</button>}\n                              </div>\n'''
    text = ensure_replace(text, 'handleAdminAccountLifecycle("Faculty"', faculty_chip, faculty_chip_new, "Faculty deactivate/restore buttons")
    return text


def patch_academic_admin(text: str) -> str:
    text = ensure_replace(
        text,
        'export default function AcademicStructureAdmin({ adminEmail = "" })',
        'export default function AcademicStructureAdmin() {',
        'export default function AcademicStructureAdmin({ adminEmail = "" }) {',
        "Admin email prop for coordinator verification",
    )
    text = ensure_replace(
        text,
        "previous coordinator automatically loses editing permission.",
        '''        <p>Only the assigned coordinator may create timetable entries. Warden status is separate from timetable permission.</p>''',
        '''        <p>Only the currently assigned coordinator may create timetable entries. To change responsibility, select another active Faculty member in the same department and save; the previous coordinator automatically loses editing permission. Warden status is separate from timetable permission.</p>''',
        "coordinator reassignment guidance",
    )
    text = ensure_replace(
        text,
        "admin_email: adminEmail, admin_password: adminPassword",
        '''  const assignCoordinator = async (departmentId) => {
    const facultyId = selectedCoordinators[departmentId];
    if (!facultyId) { setError("Select a Faculty member before saving the coordinator."); return; }
    await runSave(() => request(`/admin/academic/departments/${departmentId}/coordinator`, {
      method: "PUT", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ faculty_id: Number(facultyId) }),
    }));
  };''',
        '''  const assignCoordinator = async (departmentId) => {
    const facultyId = selectedCoordinators[departmentId];
    if (!facultyId) { setError("Select a Faculty member before saving the coordinator."); return; }
    const adminPassword = window.prompt("Confirm your current Admin password to assign or reassign the Timetable Coordinator:");
    if (adminPassword === null || !adminPassword) return;
    await runSave(() => request(`/admin/academic/departments/${departmentId}/coordinator`, {
      method: "PUT", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ faculty_id: Number(facultyId), admin_email: adminEmail, admin_password: adminPassword }),
    }));
  };''',
        "coordinator reassignment requires Admin password",
    )
    text = ensure_replace(
        text,
        '{current ? "Reassign Coordinator" : "Assign Coordinator"}',
        '''            <button type="button" disabled={saving || !departmentFaculty.length} onClick={() => assignCoordinator(d.id)}>Save Coordinator</button>''',
        '''            <button type="button" disabled={saving || !departmentFaculty.length || !selectedCoordinators[d.id] || String(selectedCoordinators[d.id]) === String(current?.id || "")} onClick={() => assignCoordinator(d.id)}>{current ? "Reassign Coordinator" : "Assign Coordinator"}</button>''',
        "coordinator assign/reassign button",
    )
    return text


def main() -> None:
    parser = argparse.ArgumentParser(description="Apply Omni360 Faculty Directory, coordinator reassignment and safe account removal features.")
    parser.add_argument("--project-root", required=True, help="Path to the existing Omni360_2 project folder")
    args = parser.parse_args()
    root = Path(args.project_root).resolve()
    required = [root / "backend" / "main.py", root / "backend" / "academic_routes.py", root / "frontend" / "src" / "App.jsx", root / "frontend" / "src" / "AcademicStructureAdmin.jsx"]
    missing = [str(p) for p in required if not p.is_file()]
    if missing:
        raise SystemExit("Omni360 files were not found. Run this script with --project-root pointing to the Omni360_2 folder. Missing: " + ", ".join(missing))

    source_main = required[0].read_text(encoding="utf-8")
    source_academic_routes = required[1].read_text(encoding="utf-8")
    source_app = required[2].read_text(encoding="utf-8")
    source_academic_admin = required[3].read_text(encoding="utf-8")
    # Prepare all text changes before writing anything, so a mismatched source tree is untouched.
    patched_main = patch_main(source_main)
    patched_academic_routes = patch_academic_routes(source_academic_routes)
    patched_app = patch_app(source_app)
    patched_academic_admin = patch_academic_admin(source_academic_admin)

    payload_root = Path(__file__).resolve().parent
    new_backend = payload_root / "backend" / "directory_lifecycle_routes.py"
    new_frontend = payload_root / "frontend" / "src" / "FacultyDirectory.jsx"
    if not new_backend.is_file() or not new_frontend.is_file():
        raise SystemExit("Patch payload is incomplete. Re-extract the full patch ZIP and run the included installer.")

    stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    backup_root = root / f"backup_before_directory_admin_{stamp}"
    backup_paths = [*required, root / "backend" / "directory_lifecycle_routes.py", root / "frontend" / "src" / "FacultyDirectory.jsx"]
    existing_paths = [path for path in backup_paths if path.exists()]
    for path in existing_paths:
        relative = path.relative_to(root)
        backup_path = backup_root / relative
        backup_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, backup_path)

    required[0].write_text(patched_main, encoding="utf-8")
    required[1].write_text(patched_academic_routes, encoding="utf-8")
    required[2].write_text(patched_app, encoding="utf-8")
    required[3].write_text(patched_academic_admin, encoding="utf-8")
    shutil.copy2(new_backend, root / "backend" / "directory_lifecycle_routes.py")
    shutil.copy2(new_frontend, root / "frontend" / "src" / "FacultyDirectory.jsx")

    print("Omni360 patch applied successfully.")
    print(f"Backup folder: {backup_root}")
    print("Added: public Faculty Directory; Admin profile editor; timetable-coordinator reassignment guidance; Admin department correction; student/faculty deactivation and restoration.")
    print("Account removal is a reversible deactivation: historical campus records are retained; a removed Faculty member's coordinator role is released and subject assignments are cleared.")
    print("Next: restart FastAPI, run the frontend dev server, and test each feature as described in README.txt.")

if __name__ == "__main__":
    main()

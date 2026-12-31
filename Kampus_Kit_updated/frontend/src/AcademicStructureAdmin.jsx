import { useEffect, useMemo, useState } from "react";

const API_BASE_URL = "http://127.0.0.1:8000";

async function request(path, options = {}) {
  const response = await fetch(`${API_BASE_URL}${path}`, options);
  const raw = await response.text();
  let data = {};
  try { data = raw ? JSON.parse(raw) : {}; } catch { data = { message: raw }; }
  if (!response.ok) {
    throw new Error(data.detail || data.message || `Request failed (${response.status})`);
  }
  if (data.success === false) throw new Error(data.detail || data.message || "The request could not be completed.");
  return data;
}

const inputStyle = { width: "100%", boxSizing: "border-box" };
const formStyle = { border: "1px solid rgba(99,102,241,.16)", borderRadius: "14px", padding: "16px", margin: "14px 0" };

export default function AcademicStructureAdmin({ adminEmail = "", adminToken = "" }) {
  const [departments, setDepartments] = useState([]);
  const [rooms, setRooms] = useState([]);
  const [faculty, setFaculty] = useState([]);
  const [coordinators, setCoordinators] = useState({});
  const [selectedCoordinators, setSelectedCoordinators] = useState({});
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  const [departmentName, setDepartmentName] = useState("");
  const [departmentCode, setDepartmentCode] = useState("");
  const [courseDepartmentId, setCourseDepartmentId] = useState("");
  const [courseName, setCourseName] = useState("");
  const [courseCode, setCourseCode] = useState("");
  const [courseDuration, setCourseDuration] = useState("4");
  const [subjectDepartmentId, setSubjectDepartmentId] = useState("");
  const [subjectCourseId, setSubjectCourseId] = useState("");
  const [subjectSemesterId, setSubjectSemesterId] = useState("");
  const [subjectName, setSubjectName] = useState("");
  const [subjectCode, setSubjectCode] = useState("");
  const [subjectFacultyId, setSubjectFacultyId] = useState("");
  const [roomCode, setRoomCode] = useState("");
  const [roomBuilding, setRoomBuilding] = useState("");
  const [roomCapacity, setRoomCapacity] = useState("60");

  const adminRequest = (path, options = {}) => request(path, { ...options, headers: { Authorization: `Bearer ${adminToken}`, ...(options.headers || {}) } });

  const courseDepartment = departments.find((d) => String(d.id) === String(courseDepartmentId));
  const subjectDepartment = departments.find((d) => String(d.id) === String(subjectDepartmentId));
  const subjectCourse = subjectDepartment?.courses?.find((c) => String(c.id) === String(subjectCourseId));
  const subjectSemester = subjectCourse?.semesters?.find((s) => String(s.id) === String(subjectSemesterId));
  const facultyForSubjectDepartment = useMemo(
    () => faculty.filter((f) => (f.department || "").trim().toLowerCase() === (subjectDepartment?.name || "").trim().toLowerCase()),
    [faculty, subjectDepartment]
  );

  const loadAll = async () => {
    setLoading(true);
    setError("");
    try {
      const [structureData, roomData, facultyData] = await Promise.all([
        request("/academic/structure"),
        request("/academic/rooms"),
        request("/admin/faculty"),
      ]);
      const nextDepartments = Array.isArray(structureData.departments) ? structureData.departments : [];
      setDepartments(nextDepartments);
      setRooms(Array.isArray(roomData.rooms) ? roomData.rooms : []);
      setFaculty(Array.isArray(facultyData.faculty) ? facultyData.faculty : []);

      const coordinatorResults = await Promise.all(nextDepartments.map(async (department) => {
        try {
          const data = await request(`/academic/departments/${department.id}/coordinator`);
          return [department.id, data.coordinator || null];
        } catch {
          return [department.id, null];
        }
      }));
      const coordinatorMap = Object.fromEntries(coordinatorResults);
      setCoordinators(coordinatorMap);
      setSelectedCoordinators((current) => {
        const next = { ...current };
        for (const department of nextDepartments) {
          if (next[department.id] === undefined) next[department.id] = coordinatorMap[department.id]?.id ? String(coordinatorMap[department.id].id) : "";
        }
        return next;
      });
      if (!courseDepartmentId && nextDepartments.length) setCourseDepartmentId(String(nextDepartments[0].id));
      if (!subjectDepartmentId && nextDepartments.length) setSubjectDepartmentId(String(nextDepartments[0].id));
    } catch (err) {
      setError(err.message || "Unable to load academic structure. Ensure Stage 1 backend routes are enabled.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { loadAll(); /* initial load only */ }, []);

  const runSave = async (operation) => {
    setError("");
    setMessage("");
    setSaving(true);
    try {
      const result = await operation();
      setMessage(result.message || "Saved successfully.");
      await loadAll();
      return true;
    } catch (err) {
      setError(err.message || "Unable to save the record.");
      return false;
    } finally {
      setSaving(false);
    }
  };

  const submitDepartment = async (event) => {
    event.preventDefault();
    const ok = await runSave(() => adminRequest("/admin/academic/departments", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name: departmentName.trim(), code: departmentCode.trim() }),
    }));
    if (ok) { setDepartmentName(""); setDepartmentCode(""); }
  };

  const submitCourse = async (event) => {
    event.preventDefault();
    const ok = await runSave(() => adminRequest("/admin/academic/courses", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ department_id: Number(courseDepartmentId), name: courseName.trim(), code: courseCode.trim(), duration_semesters: Number(courseDuration) }),
    }));
    if (ok) { setCourseName(""); setCourseCode(""); }
  };

  const submitSubject = async (event) => {
    event.preventDefault();
    const ok = await runSave(() => adminRequest("/admin/academic/subjects", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ semester_id: Number(subjectSemesterId), name: subjectName.trim(), code: subjectCode.trim() || null, assigned_faculty_id: subjectFacultyId ? Number(subjectFacultyId) : null }),
    }));
    if (ok) { setSubjectName(""); setSubjectCode(""); setSubjectFacultyId(""); }
  };

  const submitRoom = async (event) => {
    event.preventDefault();
    const ok = await runSave(() => request("/admin/academic/rooms", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ room_code: roomCode.trim(), building: roomBuilding.trim() || null, capacity: roomCapacity ? Number(roomCapacity) : null }),
    }));
    if (ok) { setRoomCode(""); setRoomBuilding(""); }
  };

  const assignCoordinator = async (departmentId) => {
    const facultyId = selectedCoordinators[departmentId];
    if (!facultyId) { setError("Select a Faculty member before saving the coordinator."); return; }
    const adminPassword = window.prompt("Confirm your current Admin password to assign or reassign the Timetable Coordinator:");
    if (adminPassword === null || !adminPassword) return;
    await runSave(() => request(`/admin/academic/departments/${departmentId}/coordinator`, {
      method: "PUT", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ faculty_id: Number(facultyId), admin_email: adminEmail, admin_password: adminPassword }),
    }));
  };

  const removeCourse = async (course) => {
    if (!window.confirm(`Remove ${course.name} and its semesters from active choices? Existing records will be retained.`)) return;
    await runSave(() => adminRequest(`/admin/academic/courses/${course.id}`, { method: "DELETE" }));
  };

  const removeSemester = async (semester) => {
    if (!window.confirm(`Remove ${semester.name} from active choices? Existing records will be retained.`)) return;
    await runSave(() => adminRequest(`/admin/academic/semesters/${semester.id}`, { method: "DELETE" }));
  };

  const renameDepartment = async (department) => {
    const name = window.prompt("Department name", department.name); if (!name || name.trim() === department.name) return;
    const code = window.prompt("Department code", department.code); if (!code) return;
    await runSave(() => adminRequest(`/admin/academic/departments/${department.id}`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ name: name.trim(), code: code.trim() }) }));
  };
  const removeDepartment = async (department) => {
    if (!window.confirm(`Deactivate ${department.name}? Its courses, subjects and attendance history will be retained, but it will no longer be available for new academic work.`)) return;
    await runSave(() => adminRequest(`/admin/academic/departments/${department.id}`, { method: "DELETE" }));
  };
  const renameCourse = async (course) => {
    const name = window.prompt("Course name", course.name); if (!name || name.trim() === course.name) return;
    const code = window.prompt("Course code", course.code); if (!code) return;
    await runSave(() => adminRequest(`/admin/academic/courses/${course.id}`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ name: name.trim(), code: code.trim() }) }));
  };
  const renameSemester = async (semester) => {
    const name = window.prompt("Semester name", semester.name); if (!name || name.trim() === semester.name) return;
    await runSave(() => adminRequest(`/admin/academic/semesters/${semester.id}`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ name: name.trim() }) }));
  };
  const updateSubject = async (semester, subject) => {
    const name = window.prompt("Subject name", subject.name); if (!name) return;
    const code = window.prompt("Subject code (leave blank for none)", subject.code || ""); if (code === null) return;
    const currentFaculty = subject.assigned_faculty_id || subject.assigned_faculty?.id || null;
    await runSave(() => adminRequest(`/admin/academic/subjects/${subject.id}`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ name: name.trim(), code: code.trim() || null, assigned_faculty_id: currentFaculty }) }));
  };
  const assignSubjectFaculty = async (subject, facultyId) => {
    await runSave(() => adminRequest(`/admin/academic/subjects/${subject.id}`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ name: subject.name, code: subject.code || null, assigned_faculty_id: facultyId ? Number(facultyId) : null }) }));
  };
  const removeSubject = async (subject) => {
    if (!window.confirm(`Remove ${subject.name} from active choices? Historical sessions will be retained.`)) return;
    await runSave(() => adminRequest(`/admin/academic/subjects/${subject.id}`, { method: "DELETE" }));
  };

  return (
    <div className="admin-module-page" style={{ padding: "20px" }}>
      <div className="module-page-header">
        <div><span className="module-kicker">ADMIN • ACADEMIC CONFIGURATION</span><h2>📚 Academic Structure</h2><p>Configure the real departments, programs, semesters, subjects, rooms and timetable coordinators.</p></div>
        <button type="button" onClick={loadAll} disabled={loading}>{loading ? "Refreshing..." : "↻ Refresh"}</button>
      </div>
      {error && <div className="error-box" role="alert">{error}</div>}
      {message && <div className="success-box" role="status">{message}</div>}
      <div className="data-card" style={{ marginBottom: "18px" }}><strong>Important:</strong> configure the actual academic information supplied by your college. A course automatically creates its semester labels; subjects and rooms are managed separately.</div>

      <div style={formStyle}>
        <h3>1. Add Department</h3>
        <form onSubmit={submitDepartment}>
          <div className="form-group"><label>Department Name</label><input style={inputStyle} value={departmentName} onChange={(e) => setDepartmentName(e.target.value)} placeholder="e.g. Computer Applications" required /></div>
          <div className="form-group"><label>Department Code</label><input style={inputStyle} value={departmentCode} onChange={(e) => setDepartmentCode(e.target.value.toUpperCase())} placeholder="e.g. CA" required /></div>
          <button disabled={saving}>Add Department</button>
        </form>
      </div>

      <div style={formStyle}>
        <h3>2. Add Course / Program</h3>
        <form onSubmit={submitCourse}>
          <div className="form-group"><label>Department</label><select style={inputStyle} value={courseDepartmentId} onChange={(e) => setCourseDepartmentId(e.target.value)} required><option value="">Select department</option>{departments.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}</select></div>
          <div className="form-group"><label>Course Name</label><input style={inputStyle} value={courseName} onChange={(e) => setCourseName(e.target.value)} placeholder="e.g. MCA" required /></div>
          <div className="form-group"><label>Course Code</label><input style={inputStyle} value={courseCode} onChange={(e) => setCourseCode(e.target.value.toUpperCase())} placeholder="e.g. MCA" required /></div>
          <div className="form-group"><label>Duration (semesters)</label><input style={inputStyle} type="number" min="1" max="12" value={courseDuration} onChange={(e) => setCourseDuration(e.target.value)} required /></div>
          <button disabled={saving || !departments.length}>Add Course and Generate Semesters</button>
        </form>
      </div>

      <div style={formStyle}>
        <h3>3. Add Subject and Assign Teaching Faculty</h3>
        <form onSubmit={submitSubject}>
          <div className="form-group"><label>Department</label><select style={inputStyle} value={subjectDepartmentId} onChange={(e) => { setSubjectDepartmentId(e.target.value); setSubjectCourseId(""); setSubjectSemesterId(""); setSubjectFacultyId(""); }} required><option value="">Select department</option>{departments.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}</select></div>
          <div className="form-group"><label>Course</label><select style={inputStyle} value={subjectCourseId} onChange={(e) => { setSubjectCourseId(e.target.value); setSubjectSemesterId(""); }} required><option value="">Select course</option>{(subjectDepartment?.courses || []).map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</select></div>
          <div className="form-group"><label>Semester</label><select style={inputStyle} value={subjectSemesterId} onChange={(e) => setSubjectSemesterId(e.target.value)} required disabled={!subjectCourse}><option value="">Select semester</option>{(subjectCourse?.semesters || []).map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}</select></div>
          <div className="form-group"><label>Subject Name</label><input style={inputStyle} value={subjectName} onChange={(e) => setSubjectName(e.target.value)} placeholder="e.g. Database Management System" required /></div>
          <div className="form-group"><label>Subject Code (optional)</label><input style={inputStyle} value={subjectCode} onChange={(e) => setSubjectCode(e.target.value.toUpperCase())} placeholder="e.g. MCA301" /></div>
          <div className="form-group"><label>Assigned Teaching Faculty</label><select style={inputStyle} value={subjectFacultyId} onChange={(e) => setSubjectFacultyId(e.target.value)}><option value="">Not assigned yet</option>{facultyForSubjectDepartment.map((f) => <option key={f.id} value={f.id}>{f.name} · {f.employee_id}</option>)}</select></div>
          <button disabled={saving || !subjectSemesterId}>Add Subject</button>
        </form>
      </div>

      <div style={formStyle}>
        <h3>4. Add Classroom / Room</h3>
        <form onSubmit={submitRoom}>
          <div className="form-group"><label>Room Code / Number</label><input style={inputStyle} value={roomCode} onChange={(e) => setRoomCode(e.target.value)} placeholder="e.g. 201" required /></div>
          <div className="form-group"><label>Building (optional)</label><input style={inputStyle} value={roomBuilding} onChange={(e) => setRoomBuilding(e.target.value)} placeholder="e.g. Academic Block" /></div>
          <div className="form-group"><label>Capacity (optional)</label><input style={inputStyle} type="number" min="1" value={roomCapacity} onChange={(e) => setRoomCapacity(e.target.value)} /></div>
          <button disabled={saving}>Add Room</button>
        </form>
        <p><strong>Configured rooms:</strong> {rooms.length ? rooms.map((r) => `${r.room_code}${r.building ? ` · ${r.building}` : ""}`).join(", ") : "No rooms configured yet."}</p>
      </div>

      <div style={formStyle}>
        <h3>5. Appoint One Timetable Coordinator per Department</h3>
        <p>Only the currently assigned coordinator may create timetable entries. To change responsibility, select another active Faculty member in the same department and save; the previous coordinator automatically loses editing permission. Warden status is separate from timetable permission.</p>
        {departments.map((d) => {
          const departmentFaculty = faculty.filter((f) => (f.department || "").trim().toLowerCase() === d.name.trim().toLowerCase());
          const current = coordinators[d.id];
          return <div className="data-card" key={d.id} style={{ margin: "12px 0" }}>
            <h4>{d.name} ({d.code})</h4>
            <p>Current coordinator: <strong>{current?.name || "Not assigned"}</strong></p>
            <div className="form-group"><label>Choose Coordinator</label><select style={inputStyle} value={selectedCoordinators[d.id] || ""} onChange={(e) => setSelectedCoordinators((prev) => ({ ...prev, [d.id]: e.target.value }))}><option value="">Select Faculty</option>{departmentFaculty.map((f) => <option key={f.id} value={f.id}>{f.name} · {f.employee_id}</option>)}</select></div>
            <button type="button" disabled={saving || !departmentFaculty.length || !selectedCoordinators[d.id] || String(selectedCoordinators[d.id]) === String(current?.id || "")} onClick={() => assignCoordinator(d.id)}>{current ? "Reassign Coordinator" : "Assign Coordinator"}</button>
          </div>;
        })}
      </div>

      <div className="academic-structure-configured" style={formStyle}>
        <h3>Configured Academic Structure</h3>
        {loading && <p>Loading academic data...</p>}
        {!loading && !departments.length && <p>No departments configured yet.</p>}
        {departments.map((d) => <div className="data-card academic-structure-department" key={d.id} style={{ margin: "12px 0" }}>
          <h4>{d.name} · {d.code} <button type="button" disabled={saving} onClick={() => renameDepartment(d)}>Rename</button> <button type="button" disabled={saving} onClick={() => removeDepartment(d)}>Deactivate department</button></h4>
          {!d.courses?.length && <p>No courses configured yet.</p>}
          {(d.courses || []).map((c) => <div className="academic-structure-course" key={c.id}>
            <strong>{c.name} ({c.code})</strong> <button type="button" disabled={saving} onClick={() => renameCourse(c)}>Rename course</button> <button type="button" disabled={saving} onClick={() => removeCourse(c)}>Remove course</button>
            {(c.semesters || []).map((s) => <div className="academic-structure-semester" key={s.id}>
              <div>{s.name} <button type="button" disabled={saving} onClick={() => renameSemester(s)}>Rename semester</button> <button type="button" disabled={saving} onClick={() => removeSemester(s)}>Remove semester</button></div>
              {(s.subjects || []).length ? s.subjects.map((sub) => <div key={sub.id} className="profile-list-row academic-structure-subject"><span><strong>{sub.name}{sub.code ? ` · ${sub.code}` : ""}</strong><small>{sub.assigned_faculty?.name || "No teaching faculty assigned"}</small><select aria-label={`Assign teaching faculty for ${sub.name}`} value={sub.assigned_faculty_id || ""} disabled={saving} onChange={(e) => assignSubjectFaculty(sub, e.target.value)}><option value="">No assigned teacher</option>{faculty.filter((member) => (member.department || "").trim().toLowerCase() === d.name.trim().toLowerCase()).map((member) => <option key={member.id} value={member.id}>{member.name} · {member.employee_id}</option>)}</select></span><span><button type="button" disabled={saving} onClick={() => updateSubject(s, sub)}>Edit subject</button> <button type="button" disabled={saving} onClick={() => removeSubject(sub)}>Remove subject</button></span></div>) : <small>No subjects registered</small>}
            </div>)}
          </div>)}
        </div>)}
      </div>
    </div>
  );
}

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

export default function AcademicStructureAdmin() {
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
    const ok = await runSave(() => request("/admin/academic/departments", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name: departmentName.trim(), code: departmentCode.trim() }),
    }));
    if (ok) { setDepartmentName(""); setDepartmentCode(""); }
  };

  const submitCourse = async (event) => {
    event.preventDefault();
    const ok = await runSave(() => request("/admin/academic/courses", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ department_id: Number(courseDepartmentId), name: courseName.trim(), code: courseCode.trim(), duration_semesters: Number(courseDuration) }),
    }));
    if (ok) { setCourseName(""); setCourseCode(""); }
  };

  const submitSubject = async (event) => {
    event.preventDefault();
    const ok = await runSave(() => request("/admin/academic/subjects", {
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
    await runSave(() => request(`/admin/academic/departments/${departmentId}/coordinator`, {
      method: "PUT", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ faculty_id: Number(facultyId) }),
    }));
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
        <p>Only the assigned coordinator may create timetable entries. Warden status is separate from timetable permission.</p>
        {departments.map((d) => {
          const departmentFaculty = faculty.filter((f) => (f.department || "").trim().toLowerCase() === d.name.trim().toLowerCase());
          const current = coordinators[d.id];
          return <div className="data-card" key={d.id} style={{ margin: "12px 0" }}>
            <h4>{d.name} ({d.code})</h4>
            <p>Current coordinator: <strong>{current?.name || "Not assigned"}</strong></p>
            <div className="form-group"><label>Choose Coordinator</label><select style={inputStyle} value={selectedCoordinators[d.id] || ""} onChange={(e) => setSelectedCoordinators((prev) => ({ ...prev, [d.id]: e.target.value }))}><option value="">Select Faculty</option>{departmentFaculty.map((f) => <option key={f.id} value={f.id}>{f.name} · {f.employee_id}</option>)}</select></div>
            <button type="button" disabled={saving || !departmentFaculty.length} onClick={() => assignCoordinator(d.id)}>Save Coordinator</button>
          </div>;
        })}
      </div>

      <div style={formStyle}>
        <h3>Configured Academic Structure</h3>
        {loading && <p>Loading academic data...</p>}
        {!loading && !departments.length && <p>No departments configured yet.</p>}
        {departments.map((d) => <div className="data-card" key={d.id} style={{ margin: "12px 0" }}>
          <h4>{d.name} · {d.code}</h4>
          {!d.courses?.length && <p>No courses configured yet.</p>}
          {(d.courses || []).map((c) => <div key={c.id} style={{ marginLeft: "12px" }}>
            <strong>{c.name} ({c.code})</strong>
            {(c.semesters || []).map((s) => <div key={s.id} style={{ margin: "8px 0 8px 12px" }}>
              <div>{s.name}</div>
              <small>{(s.subjects || []).length ? s.subjects.map((sub) => `${sub.name}${sub.assigned_faculty ? ` — ${sub.assigned_faculty.name}` : ""}`).join(", ") : "No subjects registered"}</small>
            </div>)}
          </div>)}
        </div>)}
      </div>
    </div>
  );
}

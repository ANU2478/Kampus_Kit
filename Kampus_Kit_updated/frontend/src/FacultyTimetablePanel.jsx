import { useEffect, useMemo, useState } from "react";

const API_BASE_URL = "http://127.0.0.1:8000";
const DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];

async function request(path, options = {}) {
  const response = await fetch(`${API_BASE_URL}${path}`, options);
  const raw = await response.text();
  let data = {};
  try { data = raw ? JSON.parse(raw) : {}; } catch { data = { message: raw }; }
  if (!response.ok) throw new Error(data.detail || data.message || `Request failed (${response.status})`);
  if (data.success === false) throw new Error(data.detail || data.message || "Request could not be completed.");
  return data;
}

const inputStyle = { width: "100%", boxSizing: "border-box" };

export default function FacultyTimetablePanel({ faculty }) {
  const [departments, setDepartments] = useState([]);
  const [rooms, setRooms] = useState([]);
  const [permission, setPermission] = useState(null);
  const [records, setRecords] = useState([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [courseId, setCourseId] = useState("");
  const [semesterId, setSemesterId] = useState("");
  const [subjectId, setSubjectId] = useState("");
  const [roomId, setRoomId] = useState("");
  const [day, setDay] = useState("Monday");
  const [startTime, setStartTime] = useState("");
  const [endTime, setEndTime] = useState("");

  const department = useMemo(() => departments.find((d) => (d.name || "").trim().toLowerCase() === (faculty?.department || "").trim().toLowerCase()), [departments, faculty?.department]);
  const courses = department?.courses || [];
  const selectedCourse = courses.find((c) => String(c.id) === String(courseId));
  const semesters = selectedCourse?.semesters || [];
  const selectedSemester = semesters.find((s) => String(s.id) === String(semesterId));
  const subjects = selectedSemester?.subjects || [];
  const selectedSubject = subjects.find((s) => String(s.id) === String(subjectId));
  const selectedRoom = rooms.find((r) => String(r.id) === String(roomId));

  const loadData = async () => {
    if (!faculty?.id) return;
    setLoading(true);
    setError("");
    try {
      const [structureData, roomData, permissionData, timetableData] = await Promise.all([
        request("/academic/structure"),
        request("/academic/rooms"),
        request(`/faculty/${faculty.id}/timetable-permission`),
        request(`/faculty/${faculty.id}/timetable`),
      ]);
      const nextDepartments = Array.isArray(structureData.departments) ? structureData.departments : [];
      setDepartments(nextDepartments);
      setRooms(Array.isArray(roomData.rooms) ? roomData.rooms : []);
      setPermission(permissionData);
      setRecords(Array.isArray(timetableData.timetable) ? timetableData.timetable : []);
      const ownDepartment = nextDepartments.find((d) => (d.name || "").trim().toLowerCase() === (faculty.department || "").trim().toLowerCase());
      if (ownDepartment?.courses?.length) {
        setCourseId((current) => current || String(ownDepartment.courses[0].id));
        const firstCourse = ownDepartment.courses.find((c) => String(c.id) === String(courseId)) || ownDepartment.courses[0];
        if (firstCourse?.semesters?.length) {
          setSemesterId((current) => current || String(firstCourse.semesters[0].id));
          const firstSemester = firstCourse.semesters.find((s) => String(s.id) === String(semesterId)) || firstCourse.semesters[0];
          if (firstSemester?.subjects?.length) setSubjectId((current) => current || String(firstSemester.subjects[0].id));
        }
      }
      if (roomData.rooms?.length) setRoomId((current) => current || String(roomData.rooms[0].id));
    } catch (err) {
      setError(err.message || "Unable to load timetable or academic data.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
    const interval = window.setInterval(loadData, 30000);
    window.addEventListener("focus", loadData);
    return () => { window.clearInterval(interval); window.removeEventListener("focus", loadData); };
  }, [faculty?.id]);

  const uniqueRecords = useMemo(() => {
    const seen = new Set();
    return records.filter((r) => {
      const key = [r.course || "", r.semester || "", r.day || "", r.subject || "", r.start_time || "", r.end_time || "", r.room || "", r.faculty || ""].join("|");
      if (seen.has(key)) return false;
      seen.add(key);
      return true;
    });
  }, [records]);

  const submit = async (event) => {
    event.preventDefault();
    setError(""); setMessage("");
    if (!permission?.can_manage_timetable) {
      setError("You are not the appointed Timetable Coordinator for this department.");
      return;
    }
    if (!selectedCourse || !selectedSemester || !selectedSubject || !selectedRoom) {
      setError("Select a course, semester, registered subject and registered room.");
      return;
    }
    if (!startTime || !endTime || endTime <= startTime) {
      setError("End time must be later than start time.");
      return;
    }
    setSaving(true);
    try {
      const data = await request(`/faculty/${faculty.id}/timetable`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          course: selectedCourse.name,
          semester: selectedSemester.name,
          day,
          subject: selectedSubject.name,
          start_time: startTime,
          end_time: endTime,
          room: selectedRoom.room_code,
        }),
      });
      setMessage(data.message || "Timetable entry created successfully.");
      setStartTime(""); setEndTime("");
      await loadData();
    } catch (err) {
      setError(err.message || "Unable to create timetable entry.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div>
      <div className="data-card" style={{ marginBottom: "16px" }}>
        <h2>📅 Department Timetable</h2>
        <p><strong>Department:</strong> {faculty?.department || "Not assigned"}</p>
        {permission?.can_manage_timetable ? <p className="success-box">You are the appointed Timetable Coordinator for this department and may manage its timetable.</p> : <p>View the department timetable below. Only its appointed Timetable Coordinator can create entries{permission?.coordinator?.name ? `; coordinator: ${permission.coordinator.name}.` : ". An Admin must assign a coordinator first."}</p>}
      </div>

      {error && <div className="error-box" role="alert">{error}</div>}
      {message && <div className="success-box" role="status">{message}</div>}
      {loading && <p>Loading academic structure and timetable...</p>}
      {!loading && !department && <div className="error-box">
        <strong>Faculty department mismatch.</strong>
        <p style={{ marginBottom: 6 }}>This Faculty profile is assigned to <strong>{faculty?.department || "no department"}</strong>, but timetable management is configured by Academic Structure departments.</p>
        <p style={{ marginBottom: 6 }}>Configured departments: <strong>{departments.length ? departments.map((item) => item.name).filter(Boolean).join(", ") : "none yet"}</strong>.</p>
        <p style={{ marginBottom: 0 }}>Ask Admin to open <strong>User Management → Faculty</strong> and change this Faculty Department to the exact configured department name. Course names such as MCA are not a substitute for the department. Admin must still explicitly appoint a Timetable Coordinator; other faculty remain read-only.</p>
      </div>}

      {!loading && permission?.can_manage_timetable && department && <div className="data-card" style={{ marginBottom: "18px" }}>
        <h3>➕ Create Timetable Entry</h3>
        <form onSubmit={submit}>
          <div className="form-group"><label>Course / Program</label><select style={inputStyle} value={courseId} onChange={(e) => { setCourseId(e.target.value); setSemesterId(""); setSubjectId(""); }} required><option value="">Select course</option>{courses.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</select></div>
          <div className="form-group"><label>Semester</label><select style={inputStyle} value={semesterId} onChange={(e) => { setSemesterId(e.target.value); setSubjectId(""); }} required disabled={!selectedCourse}><option value="">Select semester</option>{semesters.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}</select></div>
          <div className="form-group"><label>Subject</label><select style={inputStyle} value={subjectId} onChange={(e) => setSubjectId(e.target.value)} required disabled={!selectedSemester}><option value="">Select subject</option>{subjects.map((s) => <option key={s.id} value={s.id}>{s.name}{s.code ? ` (${s.code})` : ""}{s.assigned_faculty?.name ? ` — ${s.assigned_faculty.name}` : ""}</option>)}</select></div>
          {selectedSubject && <p><strong>Teaching Faculty:</strong> {selectedSubject.assigned_faculty?.name || "Not assigned — coordinator will be recorded for this entry"}</p>}
          <div className="form-group"><label>Day</label><select style={inputStyle} value={day} onChange={(e) => setDay(e.target.value)}>{DAYS.map((d) => <option key={d} value={d}>{d}</option>)}</select></div>
          <div className="form-group"><label>Start Time</label><input style={inputStyle} type="time" value={startTime} onChange={(e) => setStartTime(e.target.value)} required /></div>
          <div className="form-group"><label>End Time</label><input style={inputStyle} type="time" value={endTime} onChange={(e) => setEndTime(e.target.value)} required /></div>
          <div className="form-group"><label>Room</label><select style={inputStyle} value={roomId} onChange={(e) => setRoomId(e.target.value)} required><option value="">Select room</option>{rooms.map((r) => <option key={r.id} value={r.id}>{r.room_code}{r.building ? ` · ${r.building}` : ""}{r.capacity ? ` · capacity ${r.capacity}` : ""}</option>)}</select></div>
          <button disabled={saving || !courses.length || !rooms.length}>{saving ? "Saving..." : "Create Timetable Entry"}</button>
        </form>
      </div>}

      {!loading && !permission?.can_manage_timetable && <div className="data-card" style={{ marginBottom: "18px" }}><h3>Read-only timetable</h3><p>This account can view the timetable but cannot create or modify entries. Contact Admin if you need coordinator access.</p></div>}

      <div className="data-card">
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", flexWrap: "wrap", gap: "10px" }}><h3>Existing Weekly Timetable</h3><button type="button" onClick={loadData} disabled={loading}>↻ Refresh</button></div>
        {!loading && !uniqueRecords.length && <p>No timetable records found. Add a timetable entry as the coordinator after the relevant students, subjects and rooms are configured.</p>}
        {!loading && uniqueRecords.length > 0 && <div className="timetable-grid">{DAYS.map((weekday) => {
          const dayRecords = uniqueRecords.filter((r) => (r.day || "").toLowerCase() === weekday.toLowerCase()).sort((a, b) => (a.start_time || "").localeCompare(b.start_time || ""));
          return <div className="timetable-day" key={weekday}><div className="timetable-day-header">{weekday}</div>{!dayRecords.length ? <p>No classes</p> : dayRecords.map((item, index) => <div className="timetable-class" key={`${weekday}-${item.id || index}-${item.subject}`}><div className="timetable-time">🕘 {item.start_time} - {item.end_time}</div><h3>{item.subject}</h3>{item.course && <p>Course: {item.course}</p>}{item.semester && <p>Semester: {item.semester}</p>}{item.room && <p>🏫 Room: {item.room}</p>}{item.faculty && <p>👨‍🏫 Faculty: {item.faculty}</p>}</div>)}</div>;
        })}</div>}
      </div>
    </div>
  );
}

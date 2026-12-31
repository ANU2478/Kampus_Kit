import { useCallback, useEffect, useMemo, useState } from "react";

const API = "http://127.0.0.1:8000";
async function call(path, token, options = {}) {
  const response = await fetch(`${API}${path}`, { ...options, headers: { Authorization: `Bearer ${token}`, ...(options.headers || {}) } });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.detail || data.message || "Attendance request failed.");
  return data;
}

export default function AdminAttendanceReports({ admin }) {
  const [departments, setDepartments] = useState([]);
  const [faculty, setFaculty] = useState([]);
  const [sessions, setSessions] = useState([]);
  const [lowAttendance, setLowAttendance] = useState([]);
  const [filters, setFilters] = useState({ department_id: "", course_id: "", semester_id: "", subject_id: "", faculty_id: "", from_date: "", to_date: "" });
  const [selectedCorrection, setSelectedCorrection] = useState(null);
  const [correctionReason, setCorrectionReason] = useState("");
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);

  const loadStructure = useCallback(async () => {
    if (!admin?._attendanceToken) return;
    try { const [data, teachers] = await Promise.all([call("/academic/structure", admin._attendanceToken), call("/admin/faculty", admin._attendanceToken)]); setDepartments(data.departments || []); setFaculty(teachers.faculty || []); }
    catch (err) { setError(err.message); }
  }, [admin?._attendanceToken]);
  const loadReport = useCallback(async () => {
    if (!admin?._attendanceToken) return;
    setLoading(true); setError("");
    try {
      const query = new URLSearchParams(Object.entries(filters).filter(([, value]) => Boolean(value)));
      const data = await call(`/attendance/admin/report?${query}`, admin._attendanceToken);
      setSessions(data.sessions || []); setLowAttendance(data.low_attendance || []);
    } catch (err) { setError(err.message || "Unable to load attendance reports."); }
    finally { setLoading(false); }
  }, [admin?._attendanceToken, filters]);
  useEffect(() => { loadStructure(); loadReport(); }, [loadStructure]);

  const department = departments.find((item) => String(item.id) === String(filters.department_id));
  const courses = department?.courses || [];
  const course = courses.find((item) => String(item.id) === String(filters.course_id));
  const semesters = course?.semesters || [];
  const semester = semesters.find((item) => String(item.id) === String(filters.semester_id));
  const subjects = semester?.subjects || [];
  const selectedSession = sessions.find((item) => String(item.id) === String(selectedCorrection));
  const reportCounts = useMemo(() => sessions.reduce((acc, item) => { acc.sessions += 1; acc.present += item.counts?.present || 0; acc.absent += item.counts?.absent || 0; acc.late += item.counts?.late || 0; return acc; }, { sessions: 0, present: 0, absent: 0, late: 0 }), [sessions]);

  const changeFilter = (key, value) => setFilters((old) => {
    const next = { ...old, [key]: value };
    if (key === "department_id") { next.course_id = ""; next.semester_id = ""; next.subject_id = ""; }
    if (key === "course_id") { next.semester_id = ""; next.subject_id = ""; }
    if (key === "semester_id") next.subject_id = "";
    return next;
  });
  const startCorrection = (session) => { setSelectedCorrection(session.id); setCorrectionReason(""); setMessage(""); };
  const updateMark = (studentId, key, value) => setSessions((old) => old.map((session) => session.id !== selectedCorrection ? session : ({ ...session, entries: session.entries.map((entry) => entry.student_id !== studentId ? entry : ({ ...entry, [key]: value })) })));
  const saveCorrection = async () => {
    if (!selectedSession || correctionReason.trim().length < 3) { setError("Enter a reason of at least 3 characters for the correction."); return; }
    setSaving(true); setError(""); setMessage("");
    try {
      const data = await call(`/attendance/admin/sessions/${selectedSession.id}/corrections`, admin._attendanceToken, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ reason: correctionReason.trim(), entries: selectedSession.entries.map((entry) => ({ student_id: entry.student_id, status: entry.status, remarks: entry.remarks || "" })) }) });
      setMessage(data.message || "Correction saved."); setSelectedCorrection(null); setCorrectionReason(""); await loadReport();
    } catch (err) { setError(err.message || "Unable to save this correction."); }
    finally { setSaving(false); }
  };

  if (!admin?._attendanceToken) return <div className="error-box">Your Admin attendance sign-in has expired. Please sign out and sign in again.</div>;
  return <div className="attendance-workspace"><div className="module-page-header"><div><span className="module-kicker">ADMIN • ACADEMIC OVERSIGHT</span><h2>📈 Attendance Reports</h2><p>Monitor submitted classes, identify students below 75%, and audit corrections.</p></div><button type="button" onClick={() => { loadStructure(); loadReport(); }} disabled={loading}>↻ Refresh</button></div>
    {error && <div className="error-box" role="alert">{error}</div>}{message && <div className="success-box" role="status">{message}</div>}
    <section className="data-card"><h3>Report filters</h3><div className="attendance-filter-grid"><label>Department<select value={filters.department_id} onChange={(e) => changeFilter("department_id", e.target.value)}><option value="">All departments</option>{departments.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label><label>Course<select value={filters.course_id} disabled={!department} onChange={(e) => changeFilter("course_id", e.target.value)}><option value="">All courses</option>{courses.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label><label>Semester<select value={filters.semester_id} disabled={!course} onChange={(e) => changeFilter("semester_id", e.target.value)}><option value="">All semesters</option>{semesters.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label><label>Subject<select value={filters.subject_id} disabled={!semester} onChange={(e) => changeFilter("subject_id", e.target.value)}><option value="">All subjects</option>{subjects.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label><label>Teacher<select value={filters.faculty_id} onChange={(e) => changeFilter("faculty_id", e.target.value)}><option value="">All teachers</option>{faculty.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label><label>From<input type="date" value={filters.from_date} onChange={(e) => changeFilter("from_date", e.target.value)} /></label><label>To<input type="date" value={filters.to_date} onChange={(e) => changeFilter("to_date", e.target.value)} /></label></div><button type="button" onClick={loadReport} disabled={loading}>{loading ? "Loading…" : "Apply filters"}</button></section>
    <div className="attendance-summary-grid"><div><strong>{reportCounts.sessions}</strong><span>Finalized sessions</span></div><div><strong>{reportCounts.present}</strong><span>Present marks</span></div><div><strong>{reportCounts.absent}</strong><span>Absent marks</span></div><div><strong>{reportCounts.late}</strong><span>Late marks</span></div></div>
    <section className="data-card"><h3>Students below 75%</h3><p>Attendance percentage uses Present sessions / finalized sessions. Late is not counted as Present.</p>{!lowAttendance.length ? <p>No students below 75% in the selected finalized sessions.</p> : <div className="attendance-table-wrap"><table className="attendance-table"><thead><tr><th>Roll number</th><th>Student</th><th>Sessions present</th><th>Attendance</th></tr></thead><tbody>{lowAttendance.map((item, index) => <tr key={`${item.student_id}-${item.subject_id}-${index}`}><td data-label="Roll number">{item.roll_number}</td><td data-label="Student">{item.student_name}</td><td data-label="Sessions present">{item.present}/{item.total}</td><td data-label="Attendance">{item.percentage}%</td></tr>)}</tbody></table></div>}</section>
    <section className="data-card"><h3>Submitted session history</h3>{loading && <p>Loading sessions…</p>}{!loading && !sessions.length && <p>No submitted sessions match these filters.</p>}{sessions.map((item) => <article className="data-card attendance-history-session" key={item.id}><div className="section-heading-row"><div><strong>{item.department} · {item.course} · {item.semester}</strong><p>{item.subject} · {item.class_session} · {item.session_date} · Recorded by {item.recorded_by_faculty}</p></div><button type="button" onClick={() => startCorrection(item)}>Inspect / correct</button></div><p>{item.counts.present} Present · {item.counts.absent} Absent · {item.counts.late} Late · {item.percentage}% present rate</p>{item.entries?.map((entry) => <p key={entry.student_id}>{entry.roll_number} · {entry.name}: <strong>{entry.status}</strong>{entry.remarks ? ` · ${entry.remarks}` : ""}</p>)}{item.corrections?.length > 0 && <details><summary>Correction audit ({item.corrections.length})</summary>{item.corrections.map((entry, index) => <p key={`${entry.student_id}-${entry.created_at}-${index}`}>Student #{entry.student_id}: {entry.old_status} → {entry.new_status} · {entry.reason} · {entry.created_at}</p>)}</details>}</article>)}</section>
    {selectedSession && <div className="attendance-review" role="dialog" aria-modal="true" aria-label="Correct attendance session"><h3>Inspect / correct submitted session</h3><p>{selectedSession.course} · {selectedSession.semester} · {selectedSession.subject} · {selectedSession.session_date} · {selectedSession.class_session}</p><div className="attendance-table-wrap"><table className="attendance-table"><thead><tr><th>Roll</th><th>Student</th><th>Status</th><th>Remarks</th></tr></thead><tbody>{selectedSession.entries.map((entry) => <tr key={entry.student_id}><td>{entry.roll_number}</td><td>{entry.name}</td><td><select value={entry.status} onChange={(e) => updateMark(entry.student_id, "status", e.target.value)}>{["present", "absent", "late", "unmarked"].map((status) => <option key={status} value={status}>{status[0].toUpperCase() + status.slice(1)}</option>)}</select></td><td><input value={entry.remarks || ""} onChange={(e) => updateMark(entry.student_id, "remarks", e.target.value)} /></td></tr>)}</tbody></table></div><label>Correction reason<textarea value={correctionReason} onChange={(e) => setCorrectionReason(e.target.value)} maxLength={1000} /></label><div className="button-row"><button type="button" onClick={saveCorrection} disabled={saving}>{saving ? "Saving…" : "Save audited correction"}</button><button type="button" onClick={() => setSelectedCorrection(null)}>Close</button></div></div>}
  </div>;
}

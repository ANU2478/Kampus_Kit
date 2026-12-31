import { useCallback, useEffect, useMemo, useState } from "react";

const API = "http://127.0.0.1:8000";
const statusOptions = ["present", "absent", "late", "unmarked"];
const dateToday = () => { const date = new Date(); return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`; };

async function request(path, token, options = {}) {
  const response = await fetch(`${API}${path}`, { ...options, headers: { Authorization: `Bearer ${token}`, ...(options.headers || {}) } });
  const raw = await response.text(); let data = {};
  try { data = raw ? JSON.parse(raw) : {}; } catch { data = { detail: raw }; }
  if (!response.ok) throw new Error(data.detail || data.message || `Request failed (${response.status})`);
  return data;
}

const json = (body) => ({ method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
const statusLabel = (value) => value ? value[0].toUpperCase() + value.slice(1) : "Unmarked";

export default function FacultyAttendance({ faculty }) {
  const [assignments, setAssignments] = useState([]);
  const [loading, setLoading] = useState(true);
  const [working, setWorking] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [departmentId, setDepartmentId] = useState("");
  const [courseId, setCourseId] = useState("");
  const [semesterId, setSemesterId] = useState("");
  const [subjectId, setSubjectId] = useState("");
  const [sessionDate, setSessionDate] = useState(dateToday());
  const [classSession, setClassSession] = useState("");
  const [customSession, setCustomSession] = useState("");
  const [roster, setRoster] = useState([]);
  const [marks, setMarks] = useState({});
  const [session, setSession] = useState(null);
  const [search, setSearch] = useState("");
  const [reviewing, setReviewing] = useState(false);
  const [fromDate, setFromDate] = useState("");
  const [toDate, setToDate] = useState("");
  const [history, setHistory] = useState([]);

  const loadWorkspace = useCallback(async () => {
    if (!faculty?.id || !faculty?._attendanceToken) return;
    setLoading(true); setError("");
    try {
      const data = await request(`/attendance/faculty/${faculty.id}/assignments`, faculty._attendanceToken);
      setAssignments(Array.isArray(data.assignments) ? data.assignments : []);
    } catch (err) { setError(err.message || "Could not load your attendance assignments."); }
    finally { setLoading(false); }
  }, [faculty?.id, faculty?._attendanceToken]);

  const loadHistory = useCallback(async () => {
    if (!faculty?.id || !faculty?._attendanceToken) return;
    const query = new URLSearchParams();
    if (fromDate) query.set("from_date", fromDate);
    if (toDate) query.set("to_date", toDate);
    if (departmentId) query.set("department_id", departmentId);
    if (courseId) query.set("course_id", courseId);
    if (semesterId) query.set("semester_id", semesterId);
    if (subjectId) query.set("subject_id", subjectId);
    try { const data = await request(`/attendance/faculty/${faculty.id}/history?${query}`, faculty._attendanceToken); setHistory(data.sessions || []); }
    catch (err) { setError(err.message || "Could not load attendance history."); }
  }, [faculty?.id, faculty?._attendanceToken, fromDate, toDate, departmentId, courseId, semesterId, subjectId]);

  useEffect(() => {
    loadWorkspace();
    const timer = window.setInterval(loadWorkspace, 30000);
    const onFocus = () => loadWorkspace();
    window.addEventListener("focus", onFocus);
    return () => { window.clearInterval(timer); window.removeEventListener("focus", onFocus); };
  }, [loadWorkspace]);
  useEffect(() => { loadHistory(); }, [loadHistory]);
  useEffect(() => {
    if (departmentId && !assignments.some((item) => String(item.department_id) === String(departmentId))) {
      setDepartmentId(""); setCourseId(""); setSemesterId(""); setSubjectId(""); setClassSession(""); setCustomSession(""); clearSheet(); return;
    }
    const hasCourse = assignments.some((item) => String(item.department_id) === String(departmentId) && String(item.course_id) === String(courseId));
    if (courseId && !hasCourse) { setCourseId(""); setSemesterId(""); setSubjectId(""); setClassSession(""); setCustomSession(""); clearSheet(); return; }
    const hasSemester = assignments.some((item) => String(item.department_id) === String(departmentId) && String(item.course_id) === String(courseId) && String(item.semester_id) === String(semesterId));
    if (semesterId && !hasSemester) { setSemesterId(""); setSubjectId(""); setClassSession(""); setCustomSession(""); clearSheet(); return; }
    const hasSubject = assignments.some((item) => String(item.department_id) === String(departmentId) && String(item.course_id) === String(courseId) && String(item.semester_id) === String(semesterId) && String(item.subject_id) === String(subjectId));
    if (subjectId && !hasSubject) { setSubjectId(""); setClassSession(""); clearSheet(); }
  }, [assignments, departmentId, courseId, semesterId, subjectId]);

  const departments = useMemo(() => [...new Map(assignments.map((item) => [item.department_id, { id: item.department_id, name: item.department }])).values()], [assignments]);
  const courses = useMemo(() => [...new Map(assignments.filter((item) => !departmentId || String(item.department_id) === String(departmentId)).map((item) => [item.course_id, { id: item.course_id, name: item.course }])).values()], [assignments, departmentId]);
  const semesters = useMemo(() => [...new Map(assignments.filter((item) => (!departmentId || String(item.department_id) === String(departmentId)) && (!courseId || String(item.course_id) === String(courseId))).map((item) => [item.semester_id, { id: item.semester_id, name: item.semester }])).values()], [assignments, departmentId, courseId]);
  const subjects = assignments.filter((item) => (!departmentId || String(item.department_id) === String(departmentId)) && (!courseId || String(item.course_id) === String(courseId)) && (!semesterId || String(item.semester_id) === String(semesterId)));
  const selected = subjects.find((item) => String(item.subject_id) === String(subjectId));
  const matchingSlots = (selected?.sessions || []).filter((slot) => !slot.day || !sessionDate || new Date(`${sessionDate}T12:00:00`).toLocaleDateString("en-US", { weekday: "long" }).toLowerCase() === String(slot.day).toLowerCase());
  const resolvedSession = classSession === "__custom__" ? customSession.trim() : classSession;
  const visibleRoster = roster.filter((student) => `${student.name} ${student.roll_number}`.toLowerCase().includes(search.trim().toLowerCase()));
  const counts = statusOptions.reduce((result, key) => { result[key] = Object.values(marks).filter((mark) => mark.status === key).length; return result; }, {});
  const allMarked = roster.length > 0 && counts.unmarked === 0;
  const finalized = session?.status === "finalized";

  const clearSheet = () => { setRoster([]); setMarks({}); setSession(null); setReviewing(false); };
  const chooseDepartment = (value) => { setDepartmentId(value); setCourseId(""); setSemesterId(""); setSubjectId(""); setClassSession(""); setCustomSession(""); clearSheet(); };
  const chooseCourse = (value) => { setCourseId(value); setSemesterId(""); setSubjectId(""); setClassSession(""); setCustomSession(""); clearSheet(); };
  const chooseSemester = (value) => { setSemesterId(value); setSubjectId(""); setClassSession(""); setCustomSession(""); clearSheet(); };
  const chooseSubject = (value) => { setSubjectId(value); setClassSession(""); setCustomSession(""); clearSheet(); };

  const loadRoster = async () => {
    if (!selected || !resolvedSession || !sessionDate) { setError("Select a subject, class session, and date first."); return; }
    setWorking(true); setError(""); setMessage("");
    try {
      const query = new URLSearchParams({ department_id: String(selected.department_id), course_id: String(selected.course_id), semester_id: String(selected.semester_id), subject_id: String(selected.subject_id), session_date: sessionDate, class_session: resolvedSession });
      const data = await request(`/attendance/faculty/${faculty.id}/roster?${query}`, faculty._attendanceToken);
      setRoster(data.students || []);
      const saved = data.session;
      setSession(saved || null);
      setMarks(Object.fromEntries((data.students || []).map((student) => {
        const previous = saved?.entries?.find((entry) => entry.student_id === student.id);
        return [student.id, { status: previous?.status || "unmarked", remarks: previous?.remarks || "" }];
      })));
      setMessage(saved?.status === "finalized" ? "Submitted attendance loaded in read-only mode." : saved ? "Draft loaded. Continue marking or submit it." : "Class roster loaded from current enrolment.");
      setReviewing(false);
      await loadHistory();
    } catch (err) { clearSheet(); setError(err.message || "Could not load this class roster."); }
    finally { setWorking(false); }
  };

  const setStatus = (studentId, status) => setMarks((old) => ({ ...old, [studentId]: { ...(old[studentId] || {}), status } }));
  const setRemark = (studentId, remarks) => setMarks((old) => ({ ...old, [studentId]: { ...(old[studentId] || {}), remarks } }));
  const sessionBody = () => ({ department_id: selected.department_id, course_id: selected.course_id, semester_id: selected.semester_id, subject_id: selected.subject_id,
    session_date: sessionDate, class_session: resolvedSession, entries: roster.map((student) => ({ student_id: student.id, status: marks[student.id]?.status || "unmarked", remarks: marks[student.id]?.remarks || "" })) });

  const saveDraft = async () => {
    setWorking(true); setError(""); setMessage("");
    try { const data = await request(`/attendance/faculty/${faculty.id}/sessions/draft`, faculty._attendanceToken, json(sessionBody())); setSession(data.session); setMarks(Object.fromEntries((data.session.entries || []).map((entry) => [entry.student_id, { status: entry.status, remarks: entry.remarks }]))); setMessage(data.message); await loadHistory(); }
    catch (err) { setError(err.message || "Could not save this draft."); }
    finally { setWorking(false); }
  };
  const submitAttendance = async () => {
    if (!allMarked) { setError("Mark every student as Present, Absent, or Late before submission."); setReviewing(false); return; }
    setWorking(true); setError("");
    try { const data = await request(`/attendance/faculty/${faculty.id}/sessions/submit`, faculty._attendanceToken, json(sessionBody())); setSession(data.session); setMarks(Object.fromEntries((data.session.entries || []).map((entry) => [entry.student_id, { status: entry.status, remarks: entry.remarks }]))); setMessage(data.message); setReviewing(false); await loadHistory(); }
    catch (err) { setError(err.message || "Could not submit attendance."); }
    finally { setWorking(false); }
  };

  if (!faculty?._attendanceToken) return <div className="error-box">Your attendance sign-in has expired. Please sign out and sign in again.</div>;
  return <div className="attendance-workspace">
    <div className="module-page-header"><div><span className="module-kicker">FACULTY • ATTENDANCE</span><h2>📊 Attendance Management</h2><p>Take a class register, save an unfinished draft, and review finalized attendance history.</p></div><button type="button" onClick={() => { loadWorkspace(); loadHistory(); }} disabled={loading}>↻ Refresh</button></div>
    {error && <div className="error-box" role="alert">{error}</div>}{message && <div className="success-box" role="status">{message}</div>}
    <section className="data-card attendance-selection"><h3>1. Select an assigned class</h3><div className="attendance-filter-grid">
      <label>Department<select value={departmentId} onChange={(e) => chooseDepartment(e.target.value)} disabled={loading}><option value="">Select department</option>{departments.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
      <label>Course / program<select value={courseId} onChange={(e) => chooseCourse(e.target.value)} disabled={!departmentId}><option value="">Select course</option>{courses.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
      <label>Semester<select value={semesterId} onChange={(e) => chooseSemester(e.target.value)} disabled={!courseId}><option value="">Select semester</option>{semesters.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
      <label>Subject<select value={subjectId} onChange={(e) => chooseSubject(e.target.value)} disabled={!semesterId}><option value="">Select subject</option>{subjects.map((item) => <option key={item.subject_id} value={item.subject_id}>{item.subject}{item.subject_code ? ` · ${item.subject_code}` : ""}</option>)}</select></label>
      <label>Lecture / class session<select value={classSession} onChange={(e) => { setClassSession(e.target.value); setCustomSession(""); clearSheet(); }} disabled={!selected}><option value="">Select session</option>{matchingSlots.map((slot) => <option key={slot.label} value={slot.label}>{slot.label}{slot.day ? ` · ${slot.day}` : ""}</option>)}<option value="__custom__">Other / extra class</option></select></label>
      {classSession === "__custom__" && <label>Session label<input value={customSession} onChange={(e) => { setCustomSession(e.target.value); clearSheet(); }} placeholder="e.g. Lecture 4" maxLength={160} /></label>}
      <label>Attendance date<input type="date" value={sessionDate} onChange={(e) => { setSessionDate(e.target.value); setClassSession(""); setCustomSession(""); clearSheet(); }} /></label>
    </div><div className="button-row"><button type="button" onClick={loadRoster} disabled={working || loading || !selected || !resolvedSession || !sessionDate}>{working ? "Loading…" : "Load enrolled students"}</button></div>
      {!loading && !assignments.length && <p>No active subjects are assigned to your faculty account. Ask Admin to assign you to a subject in Academic Structure.</p>}
    </section>

    {!!roster.length && <section className="data-card attendance-sheet"><div className="section-heading-row"><div><h3>2. Attendance sheet</h3><p>{selected?.department} · {selected?.course} · {selected?.semester} · {selected?.subject}<br />{resolvedSession} · {sessionDate}</p></div><span className={`status-pill ${finalized ? "completed" : "pending"}`}>{finalized ? "Submitted" : session ? "Draft" : "Not saved"}</span></div>
      <div className="attendance-summary-grid"><div><strong>{roster.length}</strong><span>Students</span></div><div><strong>{counts.present}</strong><span>Present</span></div><div><strong>{counts.absent}</strong><span>Absent</span></div><div><strong>{counts.late}</strong><span>Late</span></div><div><strong>{counts.unmarked}</strong><span>Unmarked</span></div><div><strong>{roster.length ? ((counts.present / roster.length) * 100).toFixed(1) : "0.0"}%</strong><span>Session present rate</span></div></div>
      <div className="attendance-toolbar"><label>Find student<input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Name or roll number" /></label><div className="button-row"><button type="button" disabled={finalized} onClick={() => setMarks(Object.fromEntries(roster.map((student) => [student.id, { ...(marks[student.id] || {}), status: "present" }])))}>Select All Present</button><button type="button" disabled={finalized} onClick={() => setMarks(Object.fromEntries(roster.map((student) => [student.id, { ...(marks[student.id] || {}), status: "absent" }])))}>Mark All Absent</button></div></div>
      <div className="attendance-table-wrap"><table className="attendance-table"><thead><tr><th>Roll number</th><th>Student name</th><th>Status</th><th>Remarks (optional)</th></tr></thead><tbody>{visibleRoster.map((student) => <tr key={student.id}><td data-label="Roll number">{student.roll_number}</td><td data-label="Student name">{student.name}</td><td data-label="Status"><select aria-label={`Attendance status for ${student.name}`} value={marks[student.id]?.status || "unmarked"} disabled={finalized} onChange={(e) => setStatus(student.id, e.target.value)}>{statusOptions.map((value) => <option key={value} value={value}>{statusLabel(value)}</option>)}</select></td><td data-label="Remarks"><input aria-label={`Remarks for ${student.name}`} value={marks[student.id]?.remarks || ""} disabled={finalized} maxLength={1000} onChange={(e) => setRemark(student.id, e.target.value)} placeholder="Optional note" /></td></tr>)}</tbody></table>{!visibleRoster.length && <p>No enrolled students match the search.</p>}</div>
      {!finalized && <div className="button-row attendance-actions"><button type="button" onClick={saveDraft} disabled={working}>{working ? "Saving…" : "Save Draft"}</button><button type="button" onClick={() => { if (!allMarked) { setError("Mark every student before reviewing attendance for submission."); return; } setError(""); setReviewing(true); }}>Review Attendance</button></div>}
      {reviewing && <div className="attendance-review" role="region" aria-label="Review attendance before submission"><h4>Confirm attendance submission</h4><p><strong>{selected?.department} · {selected?.course} · {selected?.semester}</strong></p><p>{selected?.subject} · {resolvedSession} · {sessionDate}</p><p>{counts.present} Present · {counts.absent} Absent · {counts.late} Late · {counts.unmarked} Unmarked</p><p>Once submitted, only Admin can correct this session. Late and Absent do not count as Present.</p><div className="button-row"><button type="button" disabled={working} onClick={submitAttendance}>{working ? "Submitting…" : "Confirm & Submit"}</button><button type="button" onClick={() => setReviewing(false)}>Back to sheet</button></div></div>}
    </section>}

    <section className="data-card attendance-history"><div className="section-heading-row"><div><h3>3. Attendance history</h3><p>Drafts are visible to you but excluded from attendance percentages.</p></div><button type="button" onClick={loadHistory}>Refresh history</button></div>
      <div className="attendance-filter-grid attendance-history-filters"><label>From date<input type="date" value={fromDate} onChange={(e) => setFromDate(e.target.value)} /></label><label>To date<input type="date" value={toDate} onChange={(e) => setToDate(e.target.value)} /></label></div>
      {!history.length ? <p>No attendance sessions match these filters.</p> : history.map((item) => <article className="data-card attendance-history-session" key={item.id}><div className="section-heading-row"><div><strong>{item.subject} · {item.class_session}</strong><p>{item.department} · {item.course} · {item.semester} · {item.session_date}</p></div><span className={`status-pill ${item.status === "finalized" ? "completed" : "pending"}`}>{item.status}</span></div><p>{item.counts.present} Present · {item.counts.absent} Absent · {item.counts.late} Late · {item.counts.unmarked} Unmarked{item.status === "finalized" ? ` · ${item.percentage}% present rate` : ""}</p></article>)}
    </section>
  </div>;
}

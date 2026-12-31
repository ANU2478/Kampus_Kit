import { useCallback, useEffect, useState } from "react";

const API = "http://127.0.0.1:8000";
async function getHistory(studentId, token) {
  const response = await fetch(`${API}/attendance/students/${studentId}/history`, { headers: { Authorization: `Bearer ${token}` } });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.detail || "Unable to load your attendance history.");
  return data;
}

export default function StudentAttendance({ student }) {
  const [history, setHistory] = useState({ sessions: [], subjects: [], legacy_totals: [] });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const load = useCallback(async () => {
    if (!student?.id || !student?._attendanceToken) return;
    setLoading(true); setError("");
    try { setHistory(await getHistory(student.id, student._attendanceToken)); }
    catch (err) { setError(err.message || "Unable to load attendance."); }
    finally { setLoading(false); }
  }, [student?.id, student?._attendanceToken]);
  useEffect(() => { load(); }, [load]);
  if (!student?._attendanceToken) return <div className="error-box">Your attendance sign-in has expired. Please sign out and sign in again.</div>;
  return <div className="attendance-workspace">
    <div className="module-page-header"><div><span className="module-kicker">STUDENT • ATTENDANCE</span><h2>📊 My Attendance</h2><p>Review your finalized attendance by subject. Late sessions are not counted as Present.</p></div><button type="button" onClick={load} disabled={loading}>↻ Refresh</button></div>
    {error && <div className="error-box" role="alert">{error}</div>}{loading && <p>Loading your attendance history…</p>}
    {!loading && <><section className="data-card"><h3>Subject-wise attendance</h3>{!history.subjects.length ? <p>No finalized session attendance has been recorded yet.</p> : <div className="attendance-summary-grid">{history.subjects.map((item) => <div key={item.subject_id}><strong>{item.percentage}%</strong><span>{item.subject} · {item.present}/{item.total} present</span></div>)}</div>}</section>
      <section className="data-card"><h3>Session history</h3>{!history.sessions.length ? <p>No finalized sessions found.</p> : <div className="attendance-table-wrap"><table className="attendance-table"><thead><tr><th>Date</th><th>Course / semester</th><th>Subject / session</th><th>Your status</th><th>Remarks</th></tr></thead><tbody>{history.sessions.map((item) => <tr key={item.id}><td data-label="Date">{item.session_date}</td><td data-label="Class">{item.course} · {item.semester}</td><td data-label="Subject / session">{item.subject} · {item.class_session}</td><td data-label="Your status">{item.status_for_student}</td><td data-label="Remarks">{item.remarks || "—"}</td></tr>)}</tbody></table></div>}</section>
      {!!history.legacy_totals.length && <section className="data-card"><h3>Previous attendance totals</h3><p>These older records predate dated attendance sessions and remain preserved separately.</p>{history.legacy_totals.map((item, index) => <p key={`${item.subject}-${index}`}><strong>{item.subject}</strong> · {item.attended_classes}/{item.total_classes} classes · {item.percentage}%</p>)}</section>}
    </>}
  </div>;
}

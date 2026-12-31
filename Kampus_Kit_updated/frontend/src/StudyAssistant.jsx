import { useCallback, useEffect, useMemo, useState } from "react";

const API = "http://127.0.0.1:8000";
const read = async (res) => { const text = await res.text(); try { return text ? JSON.parse(text) : {}; } catch { return { detail: text }; } };
const call = async (path, options = {}) => { try { const response = await fetch(`${API}${path}`, options); return { response, data: await read(response) }; } catch { return { response: null, data: { detail: "Cannot connect to Omni360 backend." } }; } };
const fileUrl = (path) => path ? `${API}/${String(path).replace(/^\//, "")}` : "#";
const styles = { panel: { background: "#12173a", border: "1px solid rgba(139,92,246,.22)", borderRadius: 15, padding: 18, marginTop: 14, boxShadow: "0 12px 30px rgba(0,0,0,.2)" }, grid: { display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(220px,1fr))", gap: 12 }, field: { display: "grid", gap: 6, marginBottom: 12 }, input: { width: "100%", boxSizing: "border-box", padding: "10px 12px", borderRadius: 9, border: "1px solid rgba(139,92,246,.3)", background: "#0d1330", color: "#eef0ff", font: "inherit" }, row: { display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap" }, button: { cursor: "pointer", padding: "9px 13px", borderRadius: 9, border: "1px solid rgba(139,92,246,.3)", background: "#3b368f", color: "#fff", fontWeight: 700 }, small: { color: "#a3acc9", fontSize: 13 } };

function Field({ label, children }) { return <label style={styles.field}><span>{label}</span>{children}</label>; }
function Input(props) { return <input {...props} style={{ ...styles.input, ...(props.style || {}) }} />; }
function Select({ children, ...props }) { return <select {...props} style={{ ...styles.input, ...(props.style || {}) }}>{children}</select>; }
function Notice({ error, message }) { return <>{error && <p role="alert" style={{ color: "#b91c1c", background: "#fef2f2", padding: 10, borderRadius: 8 }}>{error}</p>}{message && <p role="status" style={{ color: "#166534", background: "#f0fdf4", padding: 10, borderRadius: 8 }}>{message}</p>}</>; }

export default function StudyAssistant({ role, user, userId, student, onBack }) {
  user = user || student || { id: userId };
  const isStudent = String(role).toLowerCase() === "student";
  const isAdmin = String(role).toLowerCase() === "admin";
  const [structure, setStructure] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [overview, setOverview] = useState(null);
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState("");
  const [asking, setAsking] = useState(false);
  const [activeTest, setActiveTest] = useState(null);
  const [testAnswers, setTestAnswers] = useState({});
  const [submittingTest, setSubmittingTest] = useState(false);
  const [result, setResult] = useState(null);
  const [activityTopic, setActivityTopic] = useState("");
  const [activityType, setActivityType] = useState("read_syllabus");
  const [activityMinutes, setActivityMinutes] = useState("25");
  const [activityNotes, setActivityNotes] = useState("");
  const [actorPassword, setActorPassword] = useState("");
  const [adminEmail, setAdminEmail] = useState(user?.email || "");
  const [facultyList, setFacultyList] = useState([]);
  const [permissions, setPermissions] = useState([]);
  const [adminContent, setAdminContent] = useState({ syllabi: [], resources: [], tests: [] });
  const [studyResults, setStudyResults] = useState([]);
  const [gradingDrafts, setGradingDrafts] = useState({});
  const [selectedFaculty, setSelectedFaculty] = useState("");
  const [selectedScope, setSelectedScope] = useState("");
  const [permFlags, setPermFlags] = useState({ can_manage_syllabus: true, can_manage_resources: true, can_manage_tests: true, can_view_results: true });
  const [selectedFile, setSelectedFile] = useState(null);
  const [contentType, setContentType] = useState("syllabus");
  const [title, setTitle] = useState("");
  const [syllabusText, setSyllabusText] = useState("");
  const [resourceType, setResourceType] = useState("previous_year_question");
  const [academicYear, setAcademicYear] = useState("");
  const [examType, setExamType] = useState("End Semester");
  const [description, setDescription] = useState("");
  const [publishStatus, setPublishStatus] = useState("published");
  const [testTitle, setTestTitle] = useState("");
  const [testDescription, setTestDescription] = useState("");
  const [testDuration, setTestDuration] = useState("20");
  const [testStatus, setTestStatus] = useState("draft");
  const [questionsJson, setQuestionsJson] = useState('[\n  {"topic":"Arrays","prompt":"Which index does the first element of a zero-indexed array use?","question_type":"mcq","options":["0","1","-1","2"],"correct_answer":"0","explanation":"Zero-indexed arrays begin at index 0.","difficulty":"easy","marks":1}\n]');
  const [saving, setSaving] = useState(false);

  const scopes = useMemo(() => structure.flatMap((row) => (row.subjects || []).map((subject) => ({ ...row, subject_id: subject.id, subject_name: subject.name, subject_code: subject.code }))), [structure]);
  const managedScopes = useMemo(() => isAdmin ? scopes : scopes.filter((scope) => permissions.some((permission) =>
    Number(permission.course_id) === Number(scope.course_id)
    && (permission.semester_id == null || Number(permission.semester_id) === Number(scope.semester_id))
    && (permission.subject_id == null || Number(permission.subject_id) === Number(scope.subject_id))
  )), [isAdmin, scopes, permissions]);
  const scopeKey = (scope) => `${scope.course_id}:${scope.semester_id}:${scope.subject_id}`;
  const currentScope = managedScopes.find((s) => scopeKey(s) === selectedScope) || managedScopes[0];
  const currentActorRole = isAdmin ? "Admin" : "Faculty";

  useEffect(() => {
    if (managedScopes.length && !managedScopes.some((scope) => scopeKey(scope) === selectedScope)) {
      setSelectedScope(scopeKey(managedScopes[0]));
    }
  }, [managedScopes, selectedScope]);

  useEffect(() => {
    if (!isAdmin || !selectedFaculty || !currentScope) return;
    const existing = permissions.find((p) => Number(p.faculty_id) === Number(selectedFaculty) && Number(p.course_id) === Number(currentScope.course_id) && Number(p.semester_id) === Number(currentScope.semester_id) && Number(p.subject_id) === Number(currentScope.subject_id));
    if (existing) setPermFlags({ can_manage_syllabus: !!existing.can_manage_syllabus, can_manage_resources: !!existing.can_manage_resources, can_manage_tests: !!existing.can_manage_tests, can_view_results: !!existing.can_view_results });
    else setPermFlags({ can_manage_syllabus: true, can_manage_resources: true, can_manage_tests: true, can_view_results: true });
  }, [isAdmin, selectedFaculty, selectedScope, currentScope, permissions]);

  const loadStructure = useCallback(async () => {
    const { response, data } = await call("/study/structure");
    if (!response?.ok || !data.success) throw new Error(data.detail || data.message || "Unable to load academic structure.");
    setStructure(data.structure || []);
    if ((data.structure || []).length) {
      const first = data.structure.find((r) => r.subjects?.length);
      if (first?.subjects?.length) setSelectedScope((prev) => prev || `${first.course_id}:${first.semester_id}:${first.subjects[0].id}`);
    }
  }, []);

  const loadStudentOverview = useCallback(async () => {
    if (!user?.id) return;
    const { response, data } = await call(`/study/students/${Number(user.id)}/overview`);
    if (!response?.ok || !data.success) throw new Error(data.detail || data.message || "Unable to load your study dashboard.");
    setOverview(data);
  }, [user?.id]);

  useEffect(() => {
    let alive = true;
    (async () => {
      setLoading(true); setError("");
      try {
        await loadStructure();
        if (isStudent) await loadStudentOverview();
        if (!isStudent && !isAdmin && user?.id) {
          const [{ response: permResponse, data: permData }, { response: contentResponse, data: contentData }] = await Promise.all([
            call(`/study/faculty/${Number(user.id)}/permissions`),
            call(`/study/faculty/${Number(user.id)}/content`),
          ]);
          if (permResponse?.ok && permData.success) setPermissions(permData.permissions || []);
          if (contentResponse?.ok && contentData.success) setAdminContent({ syllabi: contentData.syllabi || [], resources: contentData.resources || [], tests: contentData.tests || [] });
        }
        if (isAdmin) {
          const { response, data } = await call("/admin/faculty");
          if (response?.ok) setFacultyList(data.faculty || data || []);
        }
      } catch (e) { if (alive) setError(e.message || "Unable to load study assistant."); }
      finally { if (alive) setLoading(false); }
    })();
    return () => { alive = false; };
  }, [isStudent, isAdmin, user?.id, loadStructure, loadStudentOverview]);

  useEffect(() => {
    const refresh = () => loadStructure().catch(() => {});
    const interval = window.setInterval(refresh, 30000);
    window.addEventListener("focus", refresh);
    return () => { window.clearInterval(interval); window.removeEventListener("focus", refresh); };
  }, [loadStructure]);

  const ask = async (e) => {
    e.preventDefault(); if (!question.trim()) return;
    setAsking(true); setError(""); setAnswer("");
    const { response, data } = await call(`/study/students/${Number(user.id)}/ask`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ question: question.trim() }) });
    if (!response?.ok || !data.success) setError(data.detail || "The study assistant could not answer right now.");
    else setAnswer(data.answer || "No answer was returned.");
    setAsking(false);
  };

  const saveActivity = async (e) => {
    e.preventDefault(); if (!activityTopic.trim()) return;
    setSaving(true); setError(""); setMessage("");
    const { response, data } = await call(`/study/students/${Number(user.id)}/activities`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ topic: activityTopic.trim(), activity_type: activityType, minutes_spent: Number(activityMinutes), notes: activityNotes.trim() }) });
    if (!response?.ok || !data.success) setError(data.detail || "Unable to save study session.");
    else { setMessage(data.message); setActivityTopic(""); setActivityNotes(""); try { await loadStudentOverview(); } catch {} }
    setSaving(false);
  };

  const startTest = async (test) => {
    setError(""); setMessage(""); setResult(null); setTestAnswers({});
    const { response, data } = await call(`/study/students/${Number(user.id)}/tests/${test.id}`);
    if (!response?.ok || !data.success) { setError(data.detail || "Unable to open this test."); return; }
    setActiveTest(data.test);
  };
  const submitTest = async (e) => {
    e.preventDefault(); if (!activeTest) return;
    setSubmittingTest(true); setError("");
    const { response, data } = await call(`/study/students/${Number(user.id)}/tests/${activeTest.id}/submit`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ answers: testAnswers }) });
    if (!response?.ok || !data.success) setError(data.detail || "Unable to submit test.");
    else { setResult(data.result); setMessage(data.message || "Test submitted."); setActiveTest(null); try { await loadStudentOverview(); } catch {} }
    setSubmittingTest(false);
  };

  const refreshPermissions = async () => {
    if (!actorPassword) { setError("Enter your current Admin password to verify this action."); return; }
    setError("");
    const { response, data } = await call("/study/admin/permissions/list", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ admin_email: adminEmail, admin_password: actorPassword }) });
    if (!response?.ok || !data.success) setError(data.detail || "Unable to load permissions."); else setPermissions(data.permissions || []);
  };
  const refreshAdminContent = async () => {
    if (!actorPassword) { setError("Enter your current Admin password to verify this action."); return; }
    const { response, data } = await call("/study/admin/content", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ admin_email: adminEmail, admin_password: actorPassword }) });
    if (!response?.ok || !data.success) setError(data.detail || "Unable to load study content."); else setAdminContent({ syllabi: data.syllabi || [], resources: data.resources || [], tests: data.tests || [] });
  };
  const archiveContent = async (kind, id) => {
    if (!actorPassword) { setError("Enter your current Admin password first."); return; }
    if (!window.confirm("Archive this item? Existing attempts and uploaded files will be retained for history.")) return;
    const { response, data } = await call(`/study/${kind}/${id}/archive`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ actor_role: currentActorRole, actor_id: Number(user.id), actor_email: isAdmin ? adminEmail : user.email, actor_password: actorPassword }) });
    if (!response?.ok || !data.success) setError(data.detail || "Unable to archive this item."); else {
      setMessage(data.message);
      if (isAdmin) await refreshAdminContent();
      else { const refreshed = await call(`/study/faculty/${Number(user.id)}/content`); if (refreshed.response?.ok && refreshed.data.success) setAdminContent({ syllabi: refreshed.data.syllabi || [], resources: refreshed.data.resources || [], tests: refreshed.data.tests || [] }); }
    }
  };
  const savePermission = async (e) => {
    e.preventDefault(); if (!currentScope || !selectedFaculty) { setError("Choose a teacher and a subject scope."); return; }
    setSaving(true); setError(""); setMessage("");
    const payload = { admin_email: adminEmail, admin_password: actorPassword, faculty_id: Number(selectedFaculty), course_id: currentScope.course_id, semester_id: currentScope.semester_id, subject_id: currentScope.subject_id, ...permFlags, is_active: true };
    const { response, data } = await call("/study/admin/permissions", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
    if (!response?.ok || !data.success) setError(data.detail || "Could not save permissions.");
    else { setMessage(data.message); await refreshPermissions(); }
    setSaving(false);
  };
  const revokePermission = async (id) => {
    if (!window.confirm("Revoke this teacher's permission? Existing content remains available to students if published.")) return;
    const { response, data } = await call(`/study/admin/permissions/${id}`, { method: "DELETE", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ admin_email: adminEmail, admin_password: actorPassword }) });
    if (!response?.ok || !data.success) setError(data.detail || "Unable to revoke permission."); else { setMessage(data.message); await refreshPermissions(); }
  };

  const uploadContent = async (e) => {
    e.preventDefault(); if (!currentScope) { setError("No subject is configured in Academic Structure."); return; }
    if (contentType === "resource" && !selectedFile) { setError("Choose a resource file to upload."); return; }
    setSaving(true); setError(""); setMessage("");
    const form = new FormData();
    Object.entries({ actor_role: currentActorRole, actor_id: user.id, actor_email: isAdmin ? adminEmail : user.email, actor_password: actorPassword, course_id: currentScope.course_id, semester_id: currentScope.semester_id, subject_id: currentScope.subject_id, title, status: publishStatus }).forEach(([k,v]) => form.append(k, String(v ?? "")));
    let endpoint = "/study/syllabi";
    if (contentType === "syllabus") { form.append("syllabus_text", syllabusText); if (selectedFile) form.append("upload", selectedFile); }
    else { endpoint = "/study/resources"; form.append("resource_type", resourceType); form.append("academic_year", academicYear); form.append("exam_type", examType); form.append("description", description); form.append("upload", selectedFile); }
    const { response, data } = await call(endpoint, { method: "POST", body: form });
    if (!response?.ok || !data.success) setError(data.detail || "Upload failed.");
    else { setMessage(data.message); setTitle(""); setSyllabusText(""); setDescription(""); setSelectedFile(null); if (isStudent) await loadStudentOverview(); }
    setSaving(false);
  };

  const loadStudyResults = async () => {
    if (!currentScope) { setError("Choose a subject first."); return; }
    if (!actorPassword) { setError("Enter your current password to verify access."); return; }
    const query = new URLSearchParams({ course_id: String(currentScope.course_id), semester_id: String(currentScope.semester_id), subject_id: String(currentScope.subject_id) });
    const { response, data } = await call(`/study/results?${query.toString()}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ actor_role: currentActorRole, actor_id: Number(user.id), actor_email: isAdmin ? adminEmail : user.email, actor_password: actorPassword, grades: {} }) });
    if (!response?.ok || !data.success) setError(data.detail || "Unable to load results."); else setStudyResults(data.results || []);
  };
  const submitGrades = async (attemptId) => {
    let grades;
    try { grades = JSON.parse(gradingDrafts[attemptId] || "{}"); if (!grades || typeof grades !== "object" || Array.isArray(grades)) throw new Error(); }
    catch { setError("Enter grading JSON as {\"question_id\": {\"marks\": 2, \"feedback\": \"Good explanation\"}}."); return; }
    const { response, data } = await call(`/study/attempts/${attemptId}/grade`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ actor_role: currentActorRole, actor_id: Number(user.id), actor_email: isAdmin ? adminEmail : user.email, actor_password: actorPassword, grades }) });
    if (!response?.ok || !data.success) setError(data.detail || "Unable to grade this attempt."); else { setMessage(data.message); await loadStudyResults(); }
  };

  const createTest = async (e) => {
    e.preventDefault(); if (!currentScope) { setError("Choose a subject."); return; }
    let questions; try { questions = JSON.parse(questionsJson); if (!Array.isArray(questions) || !questions.length) throw new Error(); } catch { setError("Questions must be a valid JSON array. Use the example and edit it."); return; }
    setSaving(true); setError(""); setMessage("");
    const { response, data } = await call("/study/tests", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ actor_role: currentActorRole, actor_id: Number(user.id), actor_email: isAdmin ? adminEmail : user.email, actor_password: actorPassword, course_id: currentScope.course_id, semester_id: currentScope.semester_id, subject_id: currentScope.subject_id, title: testTitle, description: testDescription, duration_minutes: Number(testDuration), status: testStatus, questions }) });
    if (!response?.ok || !data.success) setError(data.detail || "Unable to create test."); else { setMessage(data.message); setTestTitle(""); }
    setSaving(false);
  };

  if (loading) return <div style={styles.panel}><h2>📘 Omni360 Personal Study Assistant</h2><p>Loading your academic learning workspace…</p></div>;
  return <div style={{ paddingBottom: 24 }}>
    <div style={styles.panel}>
      <div style={styles.row}><div style={{ flex: 1 }}><h2 style={{ margin: "0 0 6px" }}>📘 Personal Study Assistant</h2><p style={styles.small}>Syllabus-aware learning, previous-year papers, weekly tests and evidence-based study recommendations.</p></div>{onBack && <button type="button" style={styles.button} onClick={onBack}>← Back</button>}</div>
      <Notice error={error} message={message} />
      {!isStudent && <div style={{ ...styles.grid, marginTop: 12 }}>
        <Field label={isAdmin ? "Admin email" : "Teacher email"}><Input type="email" value={isAdmin ? adminEmail : (user?.email || "")} onChange={e => isAdmin && setAdminEmail(e.target.value)} readOnly={!isAdmin} /></Field>
        <Field label={isAdmin ? "Verify Admin password for changes" : "Verify your teacher password for changes"}><Input type="password" value={actorPassword} onChange={e => setActorPassword(e.target.value)} autoComplete="current-password" /></Field>
      </div>}
    </div>

    {isStudent && <>
      {!overview?.course_match && <div style={styles.panel}><h3>Course setup needed</h3><p>{overview?.message || "Your course and semester must match the central Academic Structure before course-specific study content can be shown."}</p></div>}
      <div style={styles.panel}><h3>⏱️ Log what you studied</h3><p style={styles.small}>Record the topic and time you spent studying. These logs are self-reported, while test results provide assessment evidence. Together they help the study coach recommend what to do next.</p><form onSubmit={saveActivity}><div style={styles.grid}><Field label="Topic studied"><Input value={activityTopic} onChange={e => setActivityTopic(e.target.value)} required maxLength={200} placeholder="e.g. Arrays, recursion, database normalization" /></Field><Field label="Activity"><Select value={activityType} onChange={e => setActivityType(e.target.value)}><option value="read_syllabus">Read syllabus / textbook</option><option value="practice">Practice questions</option><option value="video_lecture">Video lecture</option><option value="revision">Revision</option><option value="assignment">Assignment work</option><option value="other">Other</option></Select></Field><Field label="Minutes spent"><Input type="number" min="1" max="480" value={activityMinutes} onChange={e => setActivityMinutes(e.target.value)} required /></Field></div><Field label="Notes (optional)"><Input value={activityNotes} onChange={e => setActivityNotes(e.target.value)} maxLength={2000} placeholder="What did you cover or find difficult?" /></Field><button style={styles.button} disabled={saving}>{saving ? "Saving…" : "Save study session"}</button></form><h4>Recent study activity</h4>{!overview?.activities?.length ? <p>No study sessions logged yet.</p> : <div style={styles.grid}>{overview.activities.slice(0,8).map(a => <div className="data-card" key={a.id}><strong>{a.topic}</strong><p>{a.activity_type.replaceAll("_", " ")} · {a.minutes_spent} min</p>{a.notes && <p>{a.notes}</p>}<p style={styles.small}>{a.created_at ? new Date(a.created_at).toLocaleString() : ""}</p></div>)}</div>}{overview?.study_time_by_topic?.length > 0 && <p style={styles.small}>Most logged study time: {overview.study_time_by_topic.slice(0,3).map(x => `${x.topic} (${x.minutes} min)`).join(" · ")}</p>}</div>
      <div style={styles.panel}><h3>🧭 Your topic knowledge</h3><p style={styles.small}>Strengths and weak areas are estimated from saved test answers. Topics without enough assessment evidence are not labelled as mastered.</p>
        {!overview?.mastery?.length ? <p>No assessment evidence yet. Take a published weekly test to begin building your topic profile.</p> : <div style={styles.grid}>{overview.mastery.map(m => <div className="data-card" key={m.topic}><h4 style={{ margin: "0 0 6px" }}>{m.topic}</h4><strong>{m.accuracy_percent}%</strong><p>{m.level} · {m.evidence_count} question(s)</p><div style={{ height: 7, background: "#e2e8f0", borderRadius: 8, overflow: "hidden" }}><div style={{ height: "100%", width: `${Math.max(0, Math.min(100,m.accuracy_percent))}%`, background: m.accuracy_percent >= 80 ? "#16a34a" : m.accuracy_percent >= 55 ? "#d97706" : "#dc2626" }} /></div></div>)}</div>}
      </div>
      <div style={styles.panel}><h3>🤖 Ask your personal study coach</h3><p style={styles.small}>Ask what to study next, request a revision plan, or ask for help understanding a syllabus topic.</p><form onSubmit={ask}><Field label="Your question"><textarea value={question} onChange={e => setQuestion(e.target.value)} rows={3} required maxLength={2000} style={styles.input} placeholder="e.g. I scored poorly in arrays. Make me a 5-day revision plan." /></Field><button style={styles.button} disabled={asking || !question.trim()}>{asking ? "Building recommendation…" : "Get study recommendation"}</button></form>{answer && <div className="data-card" style={{ marginTop: 12, whiteSpace: "pre-wrap" }}>{answer}</div>}</div>
      <div style={styles.panel}><h3>📚 Syllabus</h3>{!overview?.syllabi?.length ? <p>No syllabus has been published for your matched subjects yet.</p> : overview.syllabi.map(s => <div className="data-card" key={s.id}><strong>{s.subject} · {s.title}</strong><p>{s.course} · Semester {s.semester} · Version {s.version}</p>{s.syllabus_text && <p style={{ whiteSpace: "pre-wrap" }}>{s.syllabus_text}</p>}{s.file_path && <a href={fileUrl(s.file_path)} target="_blank" rel="noreferrer" download>⬇ View / Download syllabus</a>}</div>)}</div>
      <div style={styles.panel}><h3>🗂️ Previous-year questions & study materials</h3>{!overview?.resources?.length ? <p>No published resources are available for your course yet.</p> : overview.resources.map(r => <div className="data-card" key={r.id}><strong>{r.title}</strong><p>{r.subject} · {r.resource_type.replaceAll("_", " ")} {r.academic_year ? `· ${r.academic_year}` : ""} {r.exam_type ? `· ${r.exam_type}` : ""}</p>{r.description && <p>{r.description}</p>}<a href={fileUrl(r.file_path)} target="_blank" rel="noreferrer" download>⬇ Download file</a></div>)}</div>
      <div style={styles.panel}><h3>📝 Weekly tests</h3>{!overview?.tests?.length ? <p>No published weekly tests are available yet.</p> : overview.tests.map(t => <div className="data-card" key={t.id}><strong>{t.title}</strong><p>{t.subject} · Semester {t.semester} · {t.questions.length} questions · {t.duration_minutes} minutes</p><p>{t.description}</p><button style={styles.button} onClick={() => startTest(t)}>Start test</button></div>)}
        {activeTest && <form onSubmit={submitTest} className="data-card" style={{ marginTop: 12 }}><h3>{activeTest.title}</h3><p>Duration: {activeTest.duration_minutes} minutes. Submit once; answers are saved for your results.</p>{activeTest.questions.map((q, index) => <div key={q.id} style={{ borderTop: "1px solid #e2e8f0", padding: "12px 0" }}><strong>{index+1}. {q.prompt}</strong><p style={styles.small}>{q.topic} · {q.marks} mark(s)</p>{q.question_type === "mcq" ? q.options.map(opt => <label key={opt} style={{ display: "block", margin: "8px 0" }}><input type="radio" name={`q-${q.id}`} value={opt} checked={testAnswers[String(q.id)] === opt} onChange={e => setTestAnswers(p => ({ ...p, [String(q.id)]: e.target.value }))} /> {opt}</label>) : <textarea rows={3} style={styles.input} value={testAnswers[String(q.id)] || ""} onChange={e => setTestAnswers(p => ({ ...p, [String(q.id)]: e.target.value }))} placeholder="Type your answer" />}</div>)}<div style={styles.row}><button style={styles.button} disabled={submittingTest}>{submittingTest ? "Submitting…" : "Submit test"}</button><button type="button" style={styles.button} onClick={() => setActiveTest(null)}>Cancel</button></div></form>}
        {result && <div className="data-card" style={{ marginTop: 12 }}><h4>Latest result: {result.score}/{result.total_marks}</h4>{result.pending_review && <p>Some descriptive answers are awaiting teacher review.</p>}{result.feedback.map(f => <p key={f.question_id}><strong>{f.topic}:</strong> {f.feedback}</p>)}</div>}
      </div>
      <div style={styles.panel}><h3>📈 Your recent test results</h3>{!overview?.attempts?.length ? <p>No submitted tests yet.</p> : overview.attempts.map(a => <div className="data-card" key={a.id}><strong>{a.test_title}</strong><p>Score: {a.score}/{a.total_marks} {a.pending_review ? "· Descriptive answers pending teacher review" : ""}</p><p style={styles.small}>{new Date(a.submitted_at).toLocaleString()}</p></div>)}</div>
    </>}

    {!isStudent && <>
      {isAdmin && <div style={styles.panel}><h3>🛡️ Delegate study content permissions</h3><p style={styles.small}>Choose a teacher and a specific subject scope. Re-enter your Admin password to grant or revoke authority. Admin retains override access.</p><form onSubmit={savePermission}><div style={styles.grid}><Field label="Teacher"><Select required value={selectedFaculty} onChange={e => setSelectedFaculty(e.target.value)}><option value="">Choose teacher</option>{facultyList.map(f => <option key={f.id} value={f.id}>{f.name} · {f.department} · {f.email}</option>)}</Select></Field><Field label="Course / semester / subject scope"><Select required value={selectedScope} onChange={e => setSelectedScope(e.target.value)}><option value="">Choose scope</option>{managedScopes.map(s => <option key={scopeKey(s)} value={scopeKey(s)}>{s.course_name} · {s.semester_name} · {s.subject_name}</option>)}</Select></Field></div><div style={styles.grid}>{[["can_manage_syllabus","Manage syllabus"],["can_manage_resources","Manage PYQs / resources"],["can_manage_tests","Create and publish tests"],["can_view_results","View assigned-subject results"]].map(([key,label]) => <label key={key} style={{ display: "flex", gap: 8, alignItems: "center" }}><input type="checkbox" checked={!!permFlags[key]} onChange={e => setPermFlags(p => ({ ...p, [key]: e.target.checked }))} />{label}</label>)}</div><div style={{ marginTop: 12 }}><button style={styles.button} disabled={saving || !actorPassword}>{saving ? "Saving…" : "Grant / Update permissions"}</button> <button type="button" style={styles.button} onClick={refreshPermissions}>Refresh permissions</button></div></form><h4>Current permissions</h4>{permissions.map(p => <div className="data-card" key={p.id}><strong>{p.faculty_name}</strong><p>{p.course_name} · {p.semester_name} · {p.subject_name}</p><p>{[p.can_manage_syllabus && "Syllabus",p.can_manage_resources && "Resources",p.can_manage_tests && "Tests",p.can_view_results && "Results"].filter(Boolean).join(" · ") || "No capabilities"} · {p.is_active ? "Active" : "Revoked"}</p>{p.is_active && <button style={styles.button} type="button" onClick={() => revokePermission(p.id)} disabled={!actorPassword}>Revoke permission</button>}</div>)}</div>}
      {!isStudent && <div style={styles.panel}><h3>🗃️ Review / archive study content</h3><p style={styles.small}>Archiving removes published content from the student library while retaining files and test attempts for history. Teachers can archive only content within their assigned scope and permission.</p><button style={styles.button} type="button" onClick={isAdmin ? refreshAdminContent : async () => { const r = await call(`/study/faculty/${Number(user.id)}/content`); if (r.response?.ok && r.data.success) setAdminContent({ syllabi: r.data.syllabi || [], resources: r.data.resources || [], tests: r.data.tests || [] }); }} disabled={!actorPassword}>{isAdmin ? "Load all study content" : "Refresh my assigned content"}</button><h4>Syllabus</h4>{adminContent.syllabi.map(item => <div className="data-card" key={`s-${item.id}`}><strong>{item.title}</strong><p>{item.course} · Semester {item.semester} · {item.subject} · {item.status}</p>{item.status !== "archived" && <button style={styles.button} type="button" onClick={() => archiveContent("syllabi", item.id)}>Archive syllabus</button>}</div>)}<h4>Resources</h4>{adminContent.resources.map(item => <div className="data-card" key={`r-${item.id}`}><strong>{item.title}</strong><p>{item.course} · Semester {item.semester} · {item.subject} · {item.status}</p>{item.status !== "archived" && <button style={styles.button} type="button" onClick={() => archiveContent("resources", item.id)}>Archive resource</button>}</div>)}<h4>Weekly tests</h4>{adminContent.tests.map(item => <div className="data-card" key={`t-${item.id}`}><strong>{item.title}</strong><p>{item.course} · Semester {item.semester} · {item.subject} · {item.status}</p>{item.status !== "archived" && <button style={styles.button} type="button" onClick={() => archiveContent("tests", item.id)}>Archive test</button>}</div>)}</div>}
      <div style={styles.panel}><h3>📂 Manage syllabus and resources</h3><p style={styles.small}>{isAdmin ? "Admin override: manage any configured course subject." : "Only subjects covered by your active permissions can be changed. Your password is re-verified by the backend."}</p><form onSubmit={uploadContent}><Field label="Subject scope"><Select value={selectedScope} onChange={e => setSelectedScope(e.target.value)} required><option value="">Choose scope</option>{managedScopes.map(s => <option key={scopeKey(s)} value={scopeKey(s)}>{s.course_name} · {s.semester_name} · {s.subject_name}</option>)}</Select></Field><Field label="Content type"><Select value={contentType} onChange={e => { setContentType(e.target.value); setSelectedFile(null); }}><option value="syllabus">Syllabus</option><option value="resource">Previous-year question / study resource</option></Select></Field><Field label="Title"><Input value={title} onChange={e => setTitle(e.target.value)} required minLength={2} /></Field>{contentType === "syllabus" ? <Field label="Syllabus topics / learning outcomes (optional if uploading a file)"><textarea rows={5} style={styles.input} value={syllabusText} onChange={e => setSyllabusText(e.target.value)} placeholder="Unit 1: ...&#10;Unit 2: ..." /></Field> : <><Field label="Resource category"><Select value={resourceType} onChange={e => setResourceType(e.target.value)}><option value="previous_year_question">Previous-year question paper</option><option value="notes">Lecture / revision notes</option><option value="reference">Reference material</option><option value="assignment_resource">Assignment resource</option></Select></Field><div style={styles.grid}><Field label="Academic year"><Input value={academicYear} onChange={e => setAcademicYear(e.target.value)} placeholder="2024-2025" /></Field><Field label="Exam type"><Input value={examType} onChange={e => setExamType(e.target.value)} /></Field></div><Field label="Description"><textarea rows={2} style={styles.input} value={description} onChange={e => setDescription(e.target.value)} /></Field></>}<Field label="File (PDF/DOCX/PPTX/TXT/MD; max 20 MB)"><Input type="file" accept=".pdf,.doc,.docx,.ppt,.pptx,.txt,.md" onChange={e => setSelectedFile(e.target.files?.[0] || null)} required={contentType === "resource"} /></Field><Field label="Publish status"><Select value={publishStatus} onChange={e => setPublishStatus(e.target.value)}><option value="published">Published (visible to students)</option><option value="draft">Draft (not visible to students)</option></Select></Field><button style={styles.button} disabled={saving || !actorPassword}>{saving ? "Saving…" : contentType === "syllabus" ? "Save syllabus" : "Upload resource"}</button></form></div>
      <div style={styles.panel}><h3>📝 Create a weekly test</h3><p style={styles.small}>Use MCQ, short-answer, or descriptive questions. MCQs and short answers are auto-graded by exact match; descriptive answers are saved as pending review. For MCQs, correct_answer must exactly match one option.</p><form onSubmit={createTest}><Field label="Subject scope"><Select value={selectedScope} onChange={e => setSelectedScope(e.target.value)} required><option value="">Choose scope</option>{managedScopes.map(s => <option key={scopeKey(s)} value={scopeKey(s)}>{s.course_name} · {s.semester_name} · {s.subject_name}</option>)}</Select></Field><Field label="Test title"><Input value={testTitle} onChange={e => setTestTitle(e.target.value)} required /></Field><Field label="Instructions / description"><Input value={testDescription} onChange={e => setTestDescription(e.target.value)} /></Field><div style={styles.grid}><Field label="Duration (minutes)"><Input type="number" min="5" max="240" value={testDuration} onChange={e => setTestDuration(e.target.value)} /></Field><Field label="Status"><Select value={testStatus} onChange={e => setTestStatus(e.target.value)}><option value="draft">Save as draft</option><option value="published">Publish now</option></Select></Field></div><Field label="Questions JSON"><textarea rows={10} style={{ ...styles.input, fontFamily: "monospace", fontSize: 12 }} value={questionsJson} onChange={e => setQuestionsJson(e.target.value)} /></Field><button style={styles.button} disabled={saving || !actorPassword}>{saving ? "Creating…" : "Create weekly test"}</button></form></div>
      <div style={styles.panel}><h3>📊 Weekly test results & descriptive grading</h3><p style={styles.small}>Select a subject, load its submitted attempts, and review descriptive answers. Only authorized teachers and Admin can access results.</p><Field label="Subject scope"><Select value={selectedScope} onChange={e => setSelectedScope(e.target.value)} required><option value="">Choose scope</option>{managedScopes.map(s => <option key={scopeKey(s)} value={scopeKey(s)}>{s.course_name} · {s.semester_name} · {s.subject_name}</option>)}</Select></Field><button style={styles.button} type="button" onClick={loadStudyResults} disabled={!actorPassword}>Load results for this subject</button>{studyResults.map(attempt => <div className="data-card" key={attempt.id} style={{ marginTop: 12 }}><strong>{attempt.student_name} · {attempt.roll_number}</strong><p>{attempt.test_title} · Score {attempt.score}/{attempt.total_marks} {attempt.pending_review ? "· Review pending" : "· Reviewed"}</p><p style={styles.small}>Submitted: {attempt.submitted_at ? new Date(attempt.submitted_at).toLocaleString() : "N/A"}</p>{attempt.feedback.map(f => <div key={f.question_id} style={{ borderTop: "1px solid #e2e8f0", padding: "8px 0" }}><strong>{f.topic}: {f.prompt}</strong><p>Answer: {attempt.answers[String(f.question_id)] || "(No answer)"}</p><p>{f.earned_marks}/{f.marks} marks · {f.feedback}</p></div>)}{attempt.pending_review && <><Field label="Grade descriptive answers (JSON: question ID → marks and feedback)"><textarea rows={4} style={{ ...styles.input, fontFamily: "monospace", fontSize: 12 }} value={gradingDrafts[attempt.id] ?? JSON.stringify(Object.fromEntries(attempt.feedback.filter(f => f.question_type === "descriptive" && !f.reviewed_by_id).map(f => [String(f.question_id), { marks: 0, feedback: "Reviewed by teacher" }])), null, 2)} onChange={e => setGradingDrafts(p => ({ ...p, [attempt.id]: e.target.value }))} /></Field><button style={styles.button} type="button" onClick={() => submitGrades(attempt.id)} disabled={!actorPassword}>Save grades</button></>}</div>)}</div>
      {!isAdmin && <div style={styles.panel}><h3>📋 Your assigned permissions</h3>{!permissions.length ? <p>No active Study Assistant permissions are assigned to your account. Ask the Admin to grant course/subject authority.</p> : permissions.map(p => <div className="data-card" key={p.id}><strong>{p.course_name}</strong><p>{p.semester_name} · {p.subject_name}</p><p>{[p.can_manage_syllabus && "Syllabus",p.can_manage_resources && "Resources",p.can_manage_tests && "Tests",p.can_view_results && "Results"].filter(Boolean).join(" · ")}</p></div>)}</div>}
    </>}
    <p style={{ ...styles.small, margin: "14px 4px" }}>Learning analytics are estimates from recorded answers. They are not a permanent label of a student's ability. For production, Omni360 should use server-issued authentication sessions/tokens for every role.</p>
  </div>;
}

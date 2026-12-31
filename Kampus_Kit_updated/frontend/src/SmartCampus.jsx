// KampusOrbit.jsx — KampusKit unique-features hub (additive, existing logic untouched).
// Props: role ("Student"|"Faculty"|"Admin"|...), userId (number).
// Home grid -> click a feature -> dedicated page with Back. Live backend data only.
import { useEffect, useState } from "react";

const API = "http://127.0.0.1:8000";

const STR = {
  en: { title: "Kampus Orbit", sub: "Alerts, passport, documents, analytics & campus services — live data.", back: "← All features", predictor: "Success Predictor", risk: "Attendance Risk", planner: "Exam Planner", skills: "Skills & Groups", projects: "Projects & Internships", alerts: "Deadline Alerts", passport: "Achievement Passport", docs: "Document Verification", analytics: "Dept Analytics", settings: "Access & Language", lost: "Lost & Found", nav: "Campus Navigator", readiness: "Placement Readiness", notices: "Smart Notices", load: "Load", lang: "Language", textSize: "Text size" },
  hi: { title: "कैंपस ऑर्बिट", sub: "अलर्ट, पासपोर्ट, दस्तावेज़, एनालिटिक्स — लाइव डेटा।", back: "← सभी सुविधाएँ", predictor: "सफलता भविष्यवक्ता", risk: "उपस्थिति जोखिम", planner: "परीक्षा योजनाकार", skills: "कौशल और समूह", projects: "प्रोजेक्ट और इंटर्नशिप", alerts: "समय-सीमा अलर्ट", passport: "उपलब्धि पासपोर्ट", docs: "दस्तावेज़ सत्यापन", analytics: "विभाग एनालिटिक्स", settings: "सुगमता व भाषा", lost: "खोया-पाया", nav: "कैंपस नेविगेटर", readiness: "प्लेसमेंट तैयारी", notices: "स्मार्ट नोटिस", load: "लोड करें", lang: "भाषा", textSize: "अक्षर आकार" },
  ta: { title: "கேம்பஸ் ஆர்பிட்", sub: "எச்சரிக்கைகள், சாதனை கடவுச்சீட்டு, ஆவண சரிபார்ப்பு.", back: "← அனைத்து அம்சங்கள்", predictor: "வெற்றி முன்கணிப்பு", risk: "வருகை இடர்", planner: "தேர்வு திட்டம்", skills: "திறன்கள்", projects: "திட்டங்கள் மற்றும் பயிற்சிகள்", alerts: "காலக்கெடு எச்சரிக்கை", passport: "சாதனை கடவுச்சீட்டு", docs: "ஆவண சரிபார்ப்பு", analytics: "துறை பகுப்பாய்வு", settings: "அணுகல் & மொழி", lost: "காணாமல்-கண்டுபிடிப்பு", nav: "வளாக வழிகாட்டி", readiness: "வேலை தயார்நிலை", notices: "அறிவிப்புகள்", load: "ஏற்று", lang: "மொழி", textSize: "எழுத்து அளவு" },
};

const FEATURES = [
  { key: "alerts", icon: "🔔" },
  { key: "passport", icon: "🏅" },
  { key: "docs", icon: "📄" },
  { key: "analytics", icon: "📊" },
  { key: "predictor", icon: "🔮" },
  { key: "risk", icon: "⚠️" },
  { key: "planner", icon: "📝" },
  { key: "skills", icon: "🤝" },
  { key: "projects", icon: "🚀" },
  { key: "lost", icon: "🧳" },
  { key: "nav", icon: "🗺️" },
  { key: "readiness", icon: "💼" },
  { key: "notices", icon: "📢" },
  { key: "settings", icon: "♿" },
];

async function get(path) {
  const r = await fetch(`${API}${path}`);
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(d.detail || d.message || "Request failed.");
  return d;
}
async function post(path, body) {
  const r = await fetch(`${API}${path}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: body ? JSON.stringify(body) : undefined });
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(d.detail || d.message || "Request failed.");
  return d;
}

function Box({ title, children }) {
  return <div className="data-card"><h3>{title}</h3>{children}</div>;
}

export default function SmartCampus({ role = "Student", userId = null }) {
  const [lang, setLang] = useState("en");
  const [big, setBig] = useState(false);
  const [page, setPage] = useState(null); // null = home grid, else feature key
  const [academicDepartments, setAcademicDepartments] = useState([]);
  const t = STR[lang] || STR.en;

  useEffect(() => {
    let alive = true;
    const refresh = async () => {
      try { const data = await get("/academic/structure"); if (alive) setAcademicDepartments(data.departments || []); } catch { /* retain the last loaded choices */ }
    };
    refresh();
    const interval = window.setInterval(refresh, 30000);
    window.addEventListener("focus", refresh);
    return () => { alive = false; window.clearInterval(interval); window.removeEventListener("focus", refresh); };
  }, []);

  // Re-apply saved accessibility preferences between sessions.
  useEffect(() => {
    try {
      const p = JSON.parse(localStorage.getItem("kk-pref") || "{}");
      if (p.language && STR[p.language]) setLang(p.language);
      if (p.text_size === "large") setBig(true);
      document.body.classList.toggle("a11y-large", p.text_size === "large");
      document.body.classList.toggle("contrast-high", p.contrast === "high");
    } catch { /* private mode */ }
  }, []);

  // Dept Analytics is visible to faculty and admin only — never in the student orbit.
  const visible = FEATURES.filter((f) => !(role === "Student" && f.key === "analytics") && !(role !== "Student" && f.key === "projects"));

  return (
    <div style={big ? { fontSize: "18px" } : undefined}>
      <div className="button-row" role="toolbar" aria-label="accessibility">
        <label>{t.lang}: <select value={lang} onChange={(e) => setLang(e.target.value)} aria-label="language"><option value="en">English</option><option value="hi">हिन्दी</option><option value="ta">தமிழ்</option></select></label>
        <button type="button" onClick={() => setBig((v) => { document.body.classList.toggle("a11y-large", !v); return !v; })} aria-pressed={big}>{t.textSize}: {big ? "A+" : "A"}</button>
      </div>
      <h2>🪐 {t.title}</h2>
      <p>{t.sub}</p>

      {!page && (
        <div className="orbit-grid">
          {visible.map((f) => (
            <button key={f.key} type="button" className="orbit-tile" onClick={() => setPage(f.key)}>
              <span className="orbit-icon" aria-hidden="true">{f.icon}</span>
              <strong>{t[f.key]}</strong>
              <small>Open →</small>
            </button>
          ))}
        </div>
      )}

      {page && (
        <div className="orbit-page">
          <div className="module-page-header">
            <div><span className="module-kicker">KAMPUS ORBIT</span><h2>{FEATURES.find((f) => f.key === page)?.icon} {t[page]}</h2></div>
            <button type="button" className="module-back" onClick={() => setPage(null)}>{t.back}</button>
          </div>
          {page === "predictor" && <PredictorPage t={t} role={role} userId={userId} />}
          {page === "risk" && <RiskPage t={t} role={role} userId={userId} />}
          {page === "planner" && <Planner t={t} userId={userId} />}
          {page === "skills" && <Skills t={t} userId={userId} />}
          {page === "projects" && <ProjectsPage userId={userId} role={role} />}
          {page === "alerts" && <AlertsPage t={t} role={role} userId={userId} />}
          {page === "passport" && <PassportPage t={t} role={role} userId={userId} />}
          {page === "docs" && <DocsPage t={t} role={role} userId={userId} />}
          {page === "analytics" && role !== "Student" && <AnalyticsPage t={t} role={role} userId={userId} departments={academicDepartments} />}
          {page === "analytics" && role === "Student" && <div className="error-box">Dept Analytics is available to faculty and admin only.</div>}
          {page === "settings" && <SettingsPage t={t} role={role} userId={userId} onLang={setLang} onBig={setBig} />}
          {page === "lost" && <Lost t={t} />}
          {page === "nav" && <Nav t={t} />}
          {page === "readiness" && <ReadinessPage t={t} userId={userId} />}
          {page === "notices" && <Notices t={t} role={role} />}
        </div>
      )}
    </div>
  );
}

function useLoader() {
  const [out, setOut] = useState(null);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const run = async (fn) => {
    setBusy(true); setErr("");
    try { const d = await fn(); setOut(d); return d; } catch (e) { setErr(e.message); return null; }
    finally { setBusy(false); }
  };
  return { out, err, busy, run, setOut };
}

function PredictorPage({ t, role, userId }) {
  const { out, err, busy, run } = useLoader();
  const [sid, setSid] = useState(userId || "");
  return (
    <Box title={t.predictor}>
      <div className="form-group"><label>Student ID</label><input value={sid} onChange={(e) => setSid(e.target.value)} inputMode="numeric" /></div>
      <button type="button" disabled={busy || !sid} onClick={() => run(() => get(`/smart/success-predictor/${sid}?requester_role=${role}&requester_id=${userId || ""}`))}>{busy ? "…" : t.load}</button>
      {busy && <p>Loading…</p>}
      {err && <div className="error-box">{err}</div>}
      {out && <><p><strong>Risk: {out.risk}</strong> (score {out.score})</p>{out.factors?.map((f, i) => <p key={i}>• {f}</p>)}{out.actions?.map((a, i) => <p key={"a" + i}>→ {a}</p>)}<p><small>{out.disclaimer}</small></p></>}
    </Box>
  );
}

function RiskPage({ t, role, userId }) {
  const { out, err, busy, run } = useLoader();
  const [sid, setSid] = useState(userId || "");
  return (
    <Box title={t.risk}>
      <div className="form-group"><label>Student ID</label><input value={sid} onChange={(e) => setSid(e.target.value)} inputMode="numeric" /></div>
      <button type="button" disabled={busy || !sid} onClick={() => run(() => get(`/smart/attendance-risk/${sid}?requester_role=${role}&requester_id=${userId || ""}`))}>{busy ? "…" : t.load}</button>
      {busy && <p>Loading…</p>}
      {err && <div className="error-box">{err}</div>}
      {out && <><p><strong>Overall: {out.overall_pct ?? "n/a"}%</strong> (target {out.target}%)</p>{out.subjects?.map((s, i) => <p key={i}>{s.subject}: {s.pct ?? "n/a"}% {s.alert && <strong>— needs {s.classes_needed} more class(es)</strong>}</p>)}</>}
    </Box>
  );
}

function ReadinessPage({ t, userId }) {
  const { out, err, busy, run } = useLoader();
  const [sid, setSid] = useState(userId || "");
  return (
    <Box title={t.readiness}>
      <div className="form-group"><label>Student ID</label><input value={sid} onChange={(e) => setSid(e.target.value)} inputMode="numeric" /></div>
      <button type="button" disabled={busy || !sid} onClick={() => run(() => get(`/smart/placement-readiness/${sid}`))}>{busy ? "…" : t.load}</button>
      {busy && <p>Loading…</p>}
      {err && <div className="error-box">{err}</div>}
      {out && <><p><strong>Score: {out.score}%</strong></p>{Object.entries(out.breakdown || {}).map(([k, v]) => <p key={k}>{k}: {v}%</p>)}{out.gaps?.map((g, i) => <p key={i}>→ {g}</p>)}<p><small>{out.note}</small></p></>}
    </Box>
  );
}

function Planner({ t, userId }) {
  const { err, busy, run } = useLoader();
  const [subject, setSubject] = useState("");
  const [goal, setGoal] = useState("");
  const [exam, setExam] = useState("");
  const [items, setItems] = useState(null);
  const [published, setPublished] = useState(null);
  const [msg, setMsg] = useState("");

  const refresh = async () => {
    const d = await get(`/smart/goals/${userId}`);
    setItems(d.items || []);
    try {
      const p = await get(`/smart/exams/published`);
      setPublished(p.items || []);
    } catch { setPublished([]); }
  };

  const save = () =>
    run(async () => {
      const r = await post(`/smart/goals?requester_role=Student&requester_id=${userId || ""}`, { student_id: Number(userId), subject, goal, exam_date: exam });
      setMsg(r.duplicate ? (r.message || "Goal already exists.") : "Goal saved.");
      setSubject(""); setGoal(""); setExam("");
      await refresh();
    });

  const setProgress = (id, progress) =>
    run(async () => {
      await fetch(`${API}/smart/goals/${id}?progress=${progress}&requester_role=Student`, { method: "PATCH" }).then((r) => r.json());
      await refresh();
    });

  const removeGoal = (id) =>
    run(async () => {
      await fetch(`${API}/smart/goals/${id}?requester_role=Student&requester_id=${userId}`, { method: "DELETE" }).then((r) => r.json());
      await refresh();
    });

  const daysLeft = (d) => {
    if (!d) return null;
    const ms = new Date(d + "T00:00:00") - new Date(new Date().toDateString());
    return Math.round(ms / 86400000);
  };

  const withDates = (items || []).filter((g) => g.exam_date);
  const nearest = withDates
    .map((g) => ({ ...g, left: daysLeft(g.exam_date) }))
    .filter((g) => g.left !== null && g.left >= 0)
    .sort((a, b) => a.left - b.left)[0];
  const overall = items?.length ? Math.round(items.reduce((s, g) => s + (g.progress || 0), 0) / items.length) : 0;

  // Revision calendar: next 14 days with exams due + daily focus topics.
  const cal = [];
  for (let i = 0; i < 14; i++) {
    const d = new Date(); d.setDate(d.getDate() + i);
    const iso = d.toISOString().slice(0, 10);
    const due = (items || []).filter((g) => g.exam_date === iso);
    cal.push({ iso, label: d.toLocaleDateString(undefined, { weekday: "short", day: "numeric", month: "short" }), due, today: i === 0 });
  }
  const focus = [...(items || [])].sort((a, b) => (a.progress || 0) - (b.progress || 0)).slice(0, 3);

  return (
    <div>
      <Box title={`⏳ ${t.planner}`}>
        <div className="button-row"><button type="button" disabled={busy || !userId} onClick={() => run(refresh)}>Load my planner</button></div>
        {nearest && <p><strong>Next exam: {nearest.subject} — {nearest.left === 0 ? "today!" : `${nearest.left} day(s) left`} ({nearest.exam_date})</strong></p>}
        {items && !items.length && <p>No study goals yet. Add your first one below.</p>}
      </Box>

      <Box title="📊 Syllabus completion">
        <div className="ring" style={{ "--p": `${overall}%` }}><span>{overall}%</span></div>
        {(items || []).map((g) => (
          <div key={g.id} className="data-card">
            <p><strong>{g.subject}</strong>: {g.goal} {g.exam_date && <span>— exam {g.exam_date}{daysLeft(g.exam_date) !== null && daysLeft(g.exam_date) >= 0 ? ` (${daysLeft(g.exam_date)}d left)` : " (past)"}</span>}</p>
            <label>Progress: {g.progress}% <input type="range" min="0" max="100" value={g.progress || 0} onChange={(e) => setProgress(g.id, Number(e.target.value))} style={{ width: "100%" }} /></label>
            <div className="button-row"><button type="button" onClick={() => removeGoal(g.id)}>Delete</button></div>
          </div>
        ))}
      </Box>

      <Box title="🗓️ 14-day revision calendar">
        <div className="orbit-grid">
          {cal.map((c) => (
            <div key={c.iso} className="data-card" style={c.today ? { borderColor: "#8b5cf6" } : undefined}>
              <p><strong>{c.label}</strong>{c.today && " (today)"}</p>
              {c.due.length ? c.due.map((g) => <p key={g.id}>📝 Exam: {g.subject}</p>) : <p><small>Focus: {focus.map((f) => f.subject).join(", ") || "—"}</small></p>}
            </div>
          ))}
        </div>
      </Box>

      {!!(published && published.length) && (
        <Box title="📢 Published exam dates">
          {published.map((n) => <p key={n.id}>• <strong>{n.title}</strong> — {(n.content || "").slice(0, 140)}</p>)}
        </Box>
      )}

      <Box title="➕ New study goal">
        <div className="form-group"><label>Subject</label><input value={subject} onChange={(e) => setSubject(e.target.value)} placeholder="e.g. Operating Systems" /></div>
        <div className="form-group"><label>Goal</label><input value={goal} onChange={(e) => setGoal(e.target.value)} placeholder="e.g. Finish chapters 1-4" /></div>
        <div className="form-group"><label>Exam date</label><input value={exam} onChange={(e) => setExam(e.target.value)} placeholder="YYYY-MM-DD" /></div>
        <button type="button" disabled={busy || !subject || !goal} onClick={save}>Save goal</button>
        {msg && <p>{msg}</p>}
      </Box>
      {busy && <p>Loading…</p>}
      {err && <div className="error-box">{err}</div>}
    </div>
  );
}

function Skills({ t, userId }) {
  const { err, busy, run } = useLoader();
  const [teach, setTeach] = useState("");
  const [learn, setLearn] = useState("");
  const [res, setRes] = useState(null);
  return (
    <Box title={t.skills}>
      <div className="form-group"><label>Skills I can teach (comma separated)</label><input value={teach} onChange={(e) => setTeach(e.target.value)} /></div>
      <div className="form-group"><label>Skills I want to learn</label><input value={learn} onChange={(e) => setLearn(e.target.value)} /></div>
      <div className="button-row">
        <button type="button" disabled={busy} onClick={() => run(() => post(`/smart/skills?requester_role=Student&requester_id=${userId || ""}`, { student_id: Number(userId), teach_skills: teach, learn_skills: learn }))}>Save</button>
        <button type="button" disabled={busy || !userId} onClick={() => run(() => get(`/smart/skills/match/${userId}`)).then((d) => d && setRes(d))}>Find matches</button>
        <button type="button" disabled={busy} onClick={() => run(() => get(`/smart/groups`)).then((d) => d && setRes(d))}>Groups</button>
      </div>
      {busy && <p>Loading…</p>}
      {err && <div className="error-box">{err}</div>}
      {res?.matches?.map((m) => <p key={m.student_id}>Student {m.student_id}: {m.common?.join(", ")} ({m.availability})</p>)}
      {res?.items?.map((g) => <p key={g.id}>• {g.title} — {g.topic} [{g.status}]</p>)}
    </Box>
  );
}

function Lost({ t }) {
  const { err, busy, run } = useLoader();
  const [q, setQ] = useState("");
  const [items, setItems] = useState(null);
  return (
    <Box title={t.lost}>
      <div className="form-group"><label>Search</label><input value={q} onChange={(e) => setQ(e.target.value)} placeholder="e.g. bottle, ID card" /></div>
      <button type="button" disabled={busy} onClick={() => run(() => get(`/smart/lost-found${q ? `?q=${encodeURIComponent(q)}` : ""}`)).then((d) => d && setItems(d.items))}>{t.load}</button>
      {busy && <p>Loading…</p>}
      {err && <div className="error-box">{err}</div>}
      {items?.map((i) => <p key={i.id}>[{i.kind}] {i.title} — {i.location} ({i.claim_status})</p>)}
      {items && !items.length && <p>No items found.</p>}
    </Box>
  );
}

function Nav({ t }) {
  const { err, busy, run } = useLoader();
  const [q, setQ] = useState("");
  const [items, setItems] = useState(null);
  return (
    <Box title={t.nav}>
      <div className="form-group"><label>Search rooms & facilities</label><input value={q} onChange={(e) => setQ(e.target.value)} placeholder="e.g. library, lab" /></div>
      <button type="button" disabled={busy} onClick={() => run(() => get(`/smart/locations${q ? `?q=${encodeURIComponent(q)}` : ""}`)).then((d) => d && setItems(d.items))}>{t.load}</button>
      {busy && <p>Loading…</p>}
      {err && <div className="error-box">{err}</div>}
      {items?.map((l) => <p key={l.id}>• {l.name} ({l.category}) {l.room_info && `— ${l.room_info}`}</p>)}
      {items && !items.length && <p>No locations yet. Admin can add them.</p>}
    </Box>
  );
}

function Notices({ t, role }) {
  const { err, busy, run } = useLoader();
  const [items, setItems] = useState(null);
  return (
    <Box title={t.notices}>
      <button type="button" disabled={busy} onClick={() => run(() => get(`/smart/notices?role=${role}`)).then((d) => d && setItems(d.items))}>{t.load}</button>
      {busy && <p>Loading…</p>}
      {err && <div className="error-box">{err}</div>}
      {items?.map((n) => <p key={n.id}>• {n.title} — {n.content?.slice(0, 120)}</p>)}
    </Box>
  );
}

/* ---------- 1. Deadline & Change Alerts ---------- */
function AlertsPage({ t, role, userId }) {
  const { err, busy, run } = useLoader();
  const [items, setItems] = useState(null);
  const [cat, setCat] = useState("");
  const [q, setQ] = useState("");
  const [unreadOnly, setUnreadOnly] = useState(false);
  const [muted, setMuted] = useState([]);
  const [bTitle, setBTitle] = useState("");
  const [bBody, setBBody] = useState("");
  const [bCat, setBCat] = useState("announcement");
  const canBroadcast = ["Admin", "Director", "Hod", "Warden", "Placement", "Faculty"].includes(role);

  const load = () => run(() => get(`/engage/notifications?role=${role}&user_id=${userId || ""}${cat ? `&category=${cat}` : ""}${q ? `&q=${encodeURIComponent(q)}` : ""}${unreadOnly ? "&unread_only=true" : ""}`)).then((d) => d && setItems(d.items));
  const loadPrefs = () => get(`/engage/notifications/prefs?role=${role}&user_id=${userId}`).then((d) => setMuted(d.muted || [])).catch(() => {});
  const toggleRead = (n) => run(() => fetch(`${API}/engage/notifications/${n.id}/read?read=${!n.read}&role=${role}&user_id=${userId || ""}`, { method: "PATCH" }).then((r) => r.json())).then(load);
  const saveMuted = (list) => run(() => fetch(`${API}/engage/notifications/prefs?role=${role}&user_id=${userId}${list.map((c) => `&muted=${c}`).join("")}`, { method: "PUT" }).then((r) => r.json())).then(() => { loadPrefs(); load(); });
  const send = () => run(() => post(`/engage/notifications/broadcast?requester_role=${role}&requester_id=${userId || ""}`, { audience_role: "All", category: bCat, priority: "normal", title: bTitle, body: bBody })).then(() => { setBTitle(""); setBBody(""); load(); });

  return (
    <div>
      <Box title={`🔔 ${t.alerts}`}>
        <div className="button-row">
          <button type="button" disabled={busy} onClick={() => { load(); loadPrefs(); }}>{t.load}</button>
          <label><input type="checkbox" checked={unreadOnly} onChange={(e) => setUnreadOnly(e.target.checked)} /> Unread only</label>
        </div>
        <div className="form-group"><label>Search</label><input value={q} onChange={(e) => setQ(e.target.value)} placeholder="e.g. fee, exam" /></div>
        <div className="form-group"><label>Category</label><select value={cat} onChange={(e) => setCat(e.target.value)}><option value="">All</option>{["assignment", "class", "fee", "exam", "event", "emergency", "verification", "placement", "hostel", "announcement"].map((c) => <option key={c} value={c}>{c}</option>)}</select></div>
        {busy && <p>Loading…</p>}
        {err && <div className="error-box">{err}</div>}
        {items?.map((n) => (
          <div key={n.id} className="data-card" style={n.read ? { opacity: 0.65 } : undefined}>
            <p><strong>[{n.priority}] {n.title}</strong> <small>({n.category} · {n.created_at})</small></p>
            <p>{n.body}</p>
            <button type="button" onClick={() => toggleRead(n)}>{n.read ? "Mark unread" : "Mark read"}</button>
          </div>
        ))}
        {items && !items.length && <p>No notifications.</p>}
      </Box>
      <Box title="🔕 Mute categories">
        {["assignment", "class", "fee", "exam", "event", "verification", "placement", "hostel", "announcement"].map((c) => (
          <label key={c} style={{ display: "block" }}><input type="checkbox" checked={muted.includes(c)} onChange={(e) => { const next = e.target.checked ? [...muted, c] : muted.filter((x) => x !== c); setMuted(next); saveMuted(next); }} /> {c}</label>
        ))}
      </Box>
      {canBroadcast && (
        <Box title="📣 New announcement">
          <div className="form-group"><label>Title</label><input value={bTitle} onChange={(e) => setBTitle(e.target.value)} /></div>
          <div className="form-group"><label>Message</label><textarea value={bBody} onChange={(e) => setBBody(e.target.value)} rows="3" /></div>
          <div className="form-group"><label>Category</label><select value={bCat} onChange={(e) => setBCat(e.target.value)}><option value="announcement">announcement</option><option value="event">event</option><option value="exam">exam</option><option value="placement">placement</option><option value="hostel">hostel</option><option value="emergency">emergency</option></select></div>
          <button type="button" disabled={busy || !bTitle.trim()} onClick={send}>Send</button>
        </Box>
      )}
    </div>
  );
}

/* ---------- 2. Achievement Passport ---------- */
const ACH_CATS = ["Hackathon", "Coding Competition", "Seminar", "Workshop", "Conference", "Sports", "Cultural", "Volunteering", "Internship", "Research", "Project", "Publication", "Leadership", "Award", "Other"];
function PassportPage({ t, role, userId }) {
  const { err, busy, run } = useLoader();
  const [items, setItems] = useState(null);
  const [status, setStatus] = useState("");
  const [f, setF] = useState({ category: "Hackathon", title: "", description: "", event_date: "", organizer: "" });
  const [file, setFile] = useState(null);
  const [remark, setRemark] = useState("");
  const staff = ["Faculty", "Hod", "Admin", "Director", "Placement"].includes(role);
  // Only faculty and admin can edit verification status; everyone else is read-only.
  const canVerify = ["Faculty", "Admin"].includes(role);

  const load = () => run(() => get(`/engage/achievements?role=${role}&user_id=${userId || ""}${status ? `&status=${encodeURIComponent(status)}` : ""}`)).then((d) => d && setItems(d.items));
  const submit = () => {
    const fd = new FormData();
    fd.append("student_id", userId); fd.append("category", f.category); fd.append("title", f.title);
    fd.append("description", f.description); fd.append("event_date", f.event_date); fd.append("organizer", f.organizer);
    fd.append("requester_role", role); if (userId) fd.append("requester_id", userId);
    if (file) fd.append("file", file);
    return run(() => fetch(`${API}/engage/achievements`, { method: "POST", body: fd }).then(async (r) => { const d = await r.json(); if (!r.ok) throw new Error(d.detail || "Failed"); return d; })).then(() => { setF({ category: "Hackathon", title: "", description: "", event_date: "", organizer: "" }); setFile(null); load(); });
  };
  const decide = (id, st) => run(() => fetch(`${API}/engage/achievements/${id}/verify?status=${encodeURIComponent(st)}&remark=${encodeURIComponent(remark)}&requester_role=${role}&requester_id=${userId || ""}`, { method: "PATCH" }).then(async (r) => { const d = await r.json(); if (!r.ok) throw new Error(d.detail || "Failed"); return d; })).then(load);
  const pdf = () => { window.open(`${API}/engage/achievements/${userId}/report?role=${role}&user_id=${userId}`, "_blank"); };

  return (
    <div>
      <Box title={`🏅 ${t.passport}`}>
        <div className="button-row"><button type="button" onClick={load}>Refresh</button><button type="button" onClick={pdf}>Download PDF report</button></div>
        <div className="form-group"><label>Status filter</label><select value={status} onChange={(e) => setStatus(e.target.value)}><option value="">All</option>{["Pending", "Verified", "Rejected", "Resubmission Required"].map((s) => <option key={s} value={s}>{s}</option>)}</select></div>
        {busy && <p>Loading…</p>}
        {err && <div className="error-box">{err}</div>}
        {items?.map((a) => (
          <div key={a.id} className="data-card">
            <p><strong>{a.title}</strong> <small>({a.category} · {a.event_date || "no date"})</small></p>
            <p>{a.description} — {a.organizer}</p>
            <p>Status: <strong>{a.status}</strong>{a.has_file ? " · 📎 certificate attached" : ""}</p>
            {canVerify && a.status !== "Verified" && (
              <div className="button-row">
                <button type="button" onClick={() => decide(a.id, "Verified")}>Verify</button>
                <button type="button" onClick={() => decide(a.id, "Rejected")}>Reject</button>
                <button type="button" onClick={() => decide(a.id, "Resubmission Required")}>Request correction</button>
              </div>
            )}
            {canVerify && a.status === "Verified" && role === "Admin" && (
              <div className="button-row"><button type="button" onClick={() => decide(a.id, "Rejected")}>Correct (admin, needs remark)</button></div>
            )}
          </div>
        ))}
        {items && !items.length && <p>No achievements yet.</p>}
      </Box>
      {(role === "Student" || role === "Admin") && (
        <Box title="➕ Submit achievement">
          <div className="form-group"><label>Category</label><select value={f.category} onChange={(e) => setF({ ...f, category: e.target.value })}>{ACH_CATS.map((c) => <option key={c} value={c}>{c}</option>)}</select></div>
          <div className="form-group"><label>Title</label><input value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} /></div>
          <div className="form-group"><label>Description</label><textarea value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} rows="3" /></div>
          <div className="form-group"><label>Event date</label><input value={f.event_date} onChange={(e) => setF({ ...f, event_date: e.target.value })} placeholder="YYYY-MM-DD" /></div>
          <div className="form-group"><label>Organizer</label><input value={f.organizer} onChange={(e) => setF({ ...f, organizer: e.target.value })} /></div>
          <div className="form-group"><label>Certificate (pdf/jpg/png/docx, ≤10MB)</label><input type="file" accept=".pdf,.jpg,.jpeg,.png,.docx" onChange={(e) => setFile(e.target.files?.[0] || null)} /></div>
          <button type="button" disabled={busy || !f.title.trim()} onClick={submit}>Submit</button>
        </Box>
      )}
      {canVerify && <Box title="✍️ Verifier remark (used by buttons above)"><div className="form-group"><label>Remark</label><input value={remark} onChange={(e) => setRemark(e.target.value)} placeholder="e.g. verified with organizer" /></div></Box>}
    </div>
  );
}

function ProjectsPage({ role, userId }) {
  const [items, setItems] = useState([]);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [editing, setEditing] = useState(null);
  const [file, setFile] = useState(null);
  const empty = { kind: "Project", title: "", organization: "", role_title: "", start_date: "", end_date: "", technologies: "", description: "", contribution: "", outcome: "", project_url: "" };
  const [form, setForm] = useState(empty);
  const load = async () => {
    setBusy(true); setErr("");
    try { const d = await get(`/engage/projects?role=${encodeURIComponent(role)}&user_id=${userId || ""}`); setItems(d.items || []); }
    catch (e) { setErr(e.message); } finally { setBusy(false); }
  };
  useEffect(() => { if (userId && role === "Student") load(); }, [userId, role]);
  const beginEdit = (item) => {
    setEditing(item.id);
    setForm({ kind: item.kind, title: item.title || "", organization: item.organization || "", role_title: item.role || "", start_date: item.start_date || "", end_date: item.end_date || "", technologies: item.technologies || "", description: item.description || "", contribution: item.contribution || "", outcome: item.outcome || "", project_url: item.project_url || "" });
    setFile(null);
  };
  const submit = async (e) => {
    e.preventDefault(); setBusy(true); setErr("");
    const fd = new FormData();
    Object.entries(form).forEach(([key, value]) => fd.append(key, value));
    fd.append("requester_role", role); fd.append("requester_id", userId);
    if (!editing) fd.append("student_id", userId);
    if (file) fd.append("file", file);
    try {
      const response = await fetch(`${API}/engage/projects${editing ? `/${editing}` : ""}`, { method: editing ? "PUT" : "POST", body: fd });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Could not save portfolio item.");
      setForm(empty); setEditing(null); setFile(null); await load();
    } catch (error) { setErr(error.message); } finally { setBusy(false); }
  };
  const remove = async (id) => {
    setBusy(true); setErr("");
    try {
      const response = await fetch(`${API}/engage/projects/${id}?requester_role=${encodeURIComponent(role)}&requester_id=${userId}`, { method: "DELETE" });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Could not remove portfolio item.");
      await load();
    } catch (error) { setErr(error.message); } finally { setBusy(false); }
  };
  if (role !== "Student") return <div className="error-box">This portfolio workspace is available to students.</div>;
  return <div>
    <Box title="🚀 My projects & internships">
      <p>Add the work you want considered for your resume. Share what you built, your contribution, the tools used, and any outcome you can support.</p>
      <div className="button-row"><button type="button" onClick={load} disabled={busy}>Refresh</button><small>Resume generation turns these details into concise, role-ready bullet points.</small></div>
      {busy && <p>Loading…</p>}{err && <div className="error-box">{err}</div>}
      {!busy && !items.length && <p>No projects or internships yet. Add one below.</p>}
      {items.map((item) => <div className="data-card" key={item.id}>
        <p><strong>{item.title}</strong> <small>· {item.kind}{item.organization ? ` · ${item.organization}` : ""}</small></p>
        {item.role && <p>{item.role}{item.start_date || item.end_date ? ` · ${item.start_date || "—"} – ${item.end_date || "Present"}` : ""}</p>}
        {item.technologies && <p><strong>Tools:</strong> {item.technologies}</p>}
        {item.description && <p>{item.description}</p>}
        {item.contribution && <p><strong>Contribution:</strong> {item.contribution}</p>}
        {item.outcome && <p><strong>Outcome:</strong> {item.outcome}</p>}
        <div className="button-row">{item.project_url && <a href={item.project_url} target="_blank" rel="noreferrer">Open project link</a>}{item.file_url && <a href={`${API}${item.file_url}`} target="_blank" rel="noreferrer">Open {item.file_name || "attachment"}</a>}<button type="button" onClick={() => beginEdit(item)}>Edit</button><button type="button" onClick={() => remove(item.id)} disabled={busy}>Delete</button></div>
      </div>)}
    </Box>
    <Box title={editing ? "✏️ Update portfolio item" : "➕ Add a project or internship"}>
      <form onSubmit={submit}>
        <div className="form-group"><label>Type</label><select value={form.kind} onChange={(e) => setForm({ ...form, kind: e.target.value })}><option>Project</option><option>Internship</option></select></div>
        <div className="form-group"><label>Title</label><input required maxLength="200" value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} placeholder="Project or internship title" /></div>
        <div className="form-group"><label>Organization / client</label><input value={form.organization} onChange={(e) => setForm({ ...form, organization: e.target.value })} /></div>
        <div className="form-group"><label>Your role</label><input value={form.role_title} onChange={(e) => setForm({ ...form, role_title: e.target.value })} placeholder="e.g. Frontend Developer" /></div>
        <div className="form-group"><label>Dates</label><div className="button-row"><input type="month" aria-label="Start month" value={form.start_date} onChange={(e) => setForm({ ...form, start_date: e.target.value })} /><input type="month" aria-label="End month" value={form.end_date} onChange={(e) => setForm({ ...form, end_date: e.target.value })} /></div></div>
        <div className="form-group"><label>Technologies / skills used</label><input value={form.technologies} onChange={(e) => setForm({ ...form, technologies: e.target.value })} placeholder="e.g. Python, React, PostgreSQL" /></div>
        <div className="form-group"><label>What was the goal or problem?</label><textarea rows="2" value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} /></div>
        <div className="form-group"><label>What did you personally do?</label><textarea rows="3" value={form.contribution} onChange={(e) => setForm({ ...form, contribution: e.target.value })} /></div>
        <div className="form-group"><label>Outcome (include numbers only if you know them)</label><textarea rows="2" value={form.outcome} onChange={(e) => setForm({ ...form, outcome: e.target.value })} /></div>
        <div className="form-group"><label>Project / professional link</label><input type="url" value={form.project_url} onChange={(e) => setForm({ ...form, project_url: e.target.value })} placeholder="https://" /></div>
        <div className="form-group"><label>Supporting file (PDF, image, or DOCX, up to 10 MB)</label><input type="file" accept=".pdf,.jpg,.jpeg,.png,.docx" onChange={(e) => setFile(e.target.files?.[0] || null)} /></div>
        <div className="button-row"><button type="submit" disabled={busy || !userId}>{busy ? "Saving…" : editing ? "Save changes" : "Save to my portfolio"}</button>{editing && <button type="button" onClick={() => { setEditing(null); setForm(empty); }}>Cancel edit</button>}</div>
      </form>
    </Box>
  </div>;
}

/* ---------- 3. Document Verification ---------- */
const DOC_TYPES = ["Academic Certificate", "Mark Sheet", "Internship Certificate", "Achievement Certificate", "Placement Credential", "Other"];
function DocsPage({ t, role, userId }) {
  const { err, busy, run } = useLoader();
  const [items, setItems] = useState(null);
  const [status, setStatus] = useState("");
  const [dtype, setDtype] = useState("Academic Certificate");
  const [title, setTitle] = useState("");
  const [meta, setMeta] = useState("");
  const [file, setFile] = useState(null);
  const [remark, setRemark] = useState("");
  const staff = ["Faculty", "Hod", "Admin", "Director"].includes(role);
  // Only faculty and admin can edit verification status; everyone else is read-only.
  const canVerify = ["Faculty", "Admin"].includes(role);

  const load = () => run(() => get(`/engage/documents?role=${role}&user_id=${userId || ""}${status ? `&status=${encodeURIComponent(status)}` : ""}`)).then((d) => d && setItems(d.items));
  const upload = () => {
    const fd = new FormData();
    fd.append("student_id", userId); fd.append("doc_type", dtype); fd.append("title", title); fd.append("meta", meta);
    fd.append("requester_role", role); if (userId) fd.append("requester_id", userId);
    fd.append("file", file);
    return run(() => fetch(`${API}/engage/documents`, { method: "POST", body: fd }).then(async (r) => { const d = await r.json(); if (!r.ok) throw new Error(d.detail || "Failed"); return d; })).then((d) => { setTitle(""); setMeta(""); setFile(null); load(); return d; });
  };
  const decide = (id, st) => run(() => fetch(`${API}/engage/documents/${id}/verify?status=${encodeURIComponent(st)}&remark=${encodeURIComponent(remark)}&requester_role=${role}&requester_id=${userId || ""}`, { method: "PATCH" }).then(async (r) => { const d = await r.json(); if (!r.ok) throw new Error(d.detail || "Failed"); return d; })).then(load);
  const dl = (id) => { window.open(`${API}/engage/documents/${id}/download?role=${role}&user_id=${userId || ""}`, "_blank"); };

  return (
    <div>
      <Box title={`📄 ${t.docs}`}>
        <div className="button-row"><button type="button" onClick={load}>Refresh queue</button></div>
        {["Faculty", "Admin"].includes(role) && (
          <div className="form-group"><label>Status filter</label><select value={status} onChange={(e) => setStatus(e.target.value)}><option value="">All</option>{["Pending", "Under Review", "Verified", "Rejected", "Flagged for Review"].map((s) => <option key={s} value={s}>{s}</option>)}</select></div>
        )}
        {busy && <p>Loading…</p>}
        {err && <div className="error-box">{err}</div>}
        {items?.map((d) => (
          <div key={d.id} className="data-card">
            <p><strong>{d.title}</strong> <small>({d.doc_type} · hash {d.hash})</small></p>
            <p>{d.meta}</p>
            <p>Status: <strong>{d.status}</strong></p>
            <div className="button-row">
              <button type="button" onClick={() => dl(d.id)}>Download</button>
              {canVerify && d.status !== "Verified" && <>
                <button type="button" onClick={() => decide(d.id, "Under Review")}>Under review</button>
                <button type="button" onClick={() => decide(d.id, "Verified")}>Verify</button>
                <button type="button" onClick={() => decide(d.id, "Rejected")}>Reject</button>
              </>}
            </div>
          </div>
        ))}
        {items && !items.length && <p>No documents.</p>}
      </Box>
      {(role === "Student" || role === "Admin") && (
        <Box title="⬆️ Upload document">
          <div className="form-group"><label>Type</label><select value={dtype} onChange={(e) => setDtype(e.target.value)}>{DOC_TYPES.map((x) => <option key={x} value={x}>{x}</option>)}</select></div>
          <div className="form-group"><label>Title</label><input value={title} onChange={(e) => setTitle(e.target.value)} /></div>
          <div className="form-group"><label>Details (issuer, year, roll no…)</label><input value={meta} onChange={(e) => setMeta(e.target.value)} /></div>
          <div className="form-group"><label>File (pdf/jpg/png/docx, ≤10MB)</label><input type="file" accept=".pdf,.jpg,.jpeg,.png,.docx" onChange={(e) => setFile(e.target.files?.[0] || null)} /></div>
          <button type="button" disabled={busy || !title.trim() || !file} onClick={upload}>Upload</button>
        </Box>
      )}
      {canVerify && <Box title="✍️ Verifier remark"><div className="form-group"><label>Remark</label><input value={remark} onChange={(e) => setRemark(e.target.value)} /></div></Box>}
    </div>
  );
}

/* ---------- 4. Department Analytics ---------- */
function AnalyticsPage({ t, role, userId, departments = [] }) {
  const { err, busy, run } = useLoader();
  const [data, setData] = useState(null);
  const [course, setCourse] = useState("");
  const [sem, setSem] = useState("");
  const [subject, setSubject] = useState("");
  const courses = departments.flatMap((department) => department.courses || []);
  const semesters = courses.flatMap((item) => item.semesters || []);
  const load = () => run(() => get(`/engage/analytics/overview?role=${role}&user_id=${userId || ""}${course ? `&course=${encodeURIComponent(course)}` : ""}${sem ? `&semester=${encodeURIComponent(sem)}` : ""}${subject ? `&subject=${encodeURIComponent(subject)}` : ""}`)).then((d) => d && setData(d));
  const csv = (rep) => { window.open(`${API}/engage/analytics/export?report=${rep}&role=${role}&user_id=${userId || ""}${course ? `&course=${encodeURIComponent(course)}` : ""}${sem ? `&semester=${encodeURIComponent(sem)}` : ""}`, "_blank"); };
  return (
    <div>
      <Box title={`📊 ${t.analytics}`}>
        <div className="form-group"><label>Course filter</label><select value={course} onChange={(e) => { setCourse(e.target.value); setSem(""); }}><option value="">All courses</option>{courses.map((item) => <option key={item.id} value={item.name}>{item.name}</option>)}</select></div>
        <div className="form-group"><label>Semester filter</label><select value={sem} onChange={(e) => setSem(e.target.value)}><option value="">All semesters</option>{semesters.map((item) => <option key={item.id} value={item.name}>{item.name}</option>)}</select></div>
        <div className="form-group"><label>Subject filter</label><input value={subject} onChange={(e) => setSubject(e.target.value)} /></div>
        <div className="button-row"><button type="button" disabled={busy} onClick={load}>Run analytics</button></div>
        {busy && <p>Loading…</p>}
        {err && <div className="error-box">{err}</div>}
        {data && <>
          <p><small>Scope: {data.scope} · {data.meta?.period} · {data.meta?.definitions}</small></p>
          {!!data.meta?.missing?.length && <p><small>Missing: {data.meta.missing.join("; ")}</small></p>}
          {"students" in data && <p>Students: <strong>{data.students}</strong></p>}
          {"attendance_pct" in data && <p>Attendance: <strong>{data.attendance_pct ?? "n/a"}%</strong></p>}
          {!!data.assignments_by_status && Object.entries(data.assignments_by_status).map(([k, v]) => <p key={k}>{k}: <strong>{v}</strong></p>)}
          {"overdue" in data && <p>Overdue assignments: <strong>{data.overdue}</strong></p>}
          {!!data.risk_distribution && <p>Risk — {Object.entries(data.risk_distribution).map(([k, v]) => `${k}: ${v}`).join(" · ")}</p>}
          {!!data.verification && Object.entries(data.verification).map(([grp, m]) => <p key={grp}>{grp} — {Object.entries(m).map(([k, v]) => `${k}: ${v}`).join(" · ") || "none"}</p>)}
          {"residents" in data && <p>Hostel residents: <strong>{data.residents}</strong></p>}
          {!!data.gate_passes_by_status && Object.entries(data.gate_passes_by_status).map(([k, v]) => <p key={k}>{k}: <strong>{v}</strong></p>)}
          {["Hod", "Admin", "Director", "Placement", "Faculty"].includes(role) && (
            <div className="button-row">
              <button type="button" onClick={() => csv("attendance")}>Export attendance CSV</button>
              <button type="button" onClick={() => csv("assignments")}>Export assignments CSV</button>
              <button type="button" onClick={() => csv("verification")}>Export verification CSV</button>
            </div>
          )}
        </>}
      </Box>
    </div>
  );
}

/* ---------- 5. Access & Language ---------- */
function SettingsPage({ t, role, userId, onLang, onBig }) {
  const { err, busy, run } = useLoader();
  const [lang, setLang] = useState("en");
  const [size, setSize] = useState("normal");
  const [contrast, setContrast] = useState("normal");
  const [avail, setAvail] = useState(["en", "hi", "ta"]);
  const [adminLangs, setAdminLangs] = useState("");
  const [msg, setMsg] = useState("");

  const apply = (l, s, c) => {
    document.body.classList.toggle("a11y-large", s === "large");
    document.body.classList.toggle("contrast-high", c === "high");
    try { localStorage.setItem("kk-pref", JSON.stringify({ language: l, text_size: s, contrast: c })); } catch { /* private mode */ }
    onLang(l); onBig(s === "large");
  };
  const load = () => run(() => get(`/engage/prefs?role=${role}&user_id=${userId}`).then((d) => {
    const p = d.prefs || {}; setAvail(d.available || ["en"]);
    setLang(p.language || "en"); setSize(p.text_size || "normal"); setContrast(p.contrast || "normal");
    apply(p.language || "en", p.text_size || "normal", p.contrast || "normal");
    return d;
  }));
  const save = () => run(() => fetch(`${API}/engage/prefs?role=${role}&user_id=${userId}`, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ language: lang, text_size: size, contrast }) }).then(async (r) => { const d = await r.json(); if (!r.ok) throw new Error(d.detail || "Failed"); return d; })).then(() => { apply(lang, size, contrast); setMsg("Preferences saved."); });
  const saveLangs = () => run(() => fetch(`${API}/engage/config?available_languages=${encodeURIComponent(adminLangs)}&requester_role=${role}&requester_id=${userId || ""}`, { method: "PUT" }).then(async (r) => { const d = await r.json(); if (!r.ok) throw new Error(d.detail || "Failed"); return d; })).then((d) => { setAvail(d.available_languages || []); setMsg("Languages updated."); });

  return (
    <div>
      <Box title={`♿ ${t.settings}`}>
        <div className="button-row"><button type="button" onClick={load}>Load my preferences</button></div>
        <div className="form-group"><label>Language ({t.lang})</label><select value={lang} onChange={(e) => setLang(e.target.value)}>{avail.map((l) => <option key={l} value={l}>{l === "en" ? "English" : l === "hi" ? "हिन्दी" : "தமிழ்"}</option>)}</select></div>
        <div className="form-group"><label>Text size</label><select value={size} onChange={(e) => setSize(e.target.value)}><option value="normal">Normal</option><option value="large">Large</option></select></div>
        <div className="form-group"><label>Contrast</label><select value={contrast} onChange={(e) => setContrast(e.target.value)}><option value="normal">Normal</option><option value="high">High</option></select></div>
        <button type="button" disabled={busy} onClick={save}>Save preferences</button>
        {msg && <p>{msg}</p>}
        {busy && <p>Loading…</p>}
        {err && <div className="error-box">{err}</div>}
      </Box>
      {role === "Admin" && (
        <Box title="🌐 Language configuration (Admin)">
          <p>Enabled: {avail.join(", ")}. Only fully translated languages (en/hi/ta) can be enabled.</p>
          <div className="form-group"><label>Available languages (comma separated)</label><input value={adminLangs} onChange={(e) => setAdminLangs(e.target.value)} placeholder="en,hi,ta" /></div>
          <button type="button" disabled={busy || !adminLangs} onClick={saveLangs}>Update languages</button>
        </Box>
      )}
    </div>
  );
}

// ResumeAuto.jsx — automatic resume generator (aggregated live DB data only).
// Props: studentId (number). Student-owned edits save to the placement profile.
import { useEffect, useState } from "react";

const API = "http://127.0.0.1:8000";
const TPLS = [
  { id: "ats", name: "ATS-Friendly", hint: "Single column, standard sections" },
  { id: "modern", name: "Modern Professional", hint: "Accent band, balanced spacing" },
  { id: "technical", name: "Technical", hint: "Skills & projects first" },
  { id: "academic", name: "Academic", hint: "Education & achievements first" },
];
const ORDER_LABEL = { personal: "Personal", education: "Education", skills: "Skills", projects: "Projects", internships: "Experience", achievements: "Achievements", certifications: "Certifications", links: "Links" };

export default function ResumeAuto({ studentId }) {
  const [data, setData] = useState(null);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");
  const [open, setOpen] = useState("overview");
  const [draft, setDraft] = useState({});
  const [corr, setCorr] = useState({ record_type: "marks", message: "" });

  const load = async () => {
    setBusy(true); setErr("");
    try {
      const r = await fetch(`${API}/resume/data?student_id=${studentId}&role=Student&user_id=${studentId}`);
      const d = await r.json();
      if (!r.ok) throw new Error(d.detail || "Failed to load resume data.");
      setData(d.resume);
      setDraft({});
    } catch (e) { setErr(e.message); }
    setBusy(false);
  };
  useEffect(() => { if (studentId) load(); }, [studentId]);

  const save = async (patch) => {
    setBusy(true); setErr(""); setMsg("");
    try {
      const r = await fetch(`${API}/resume/profile?role=Student&user_id=${studentId}`, {
        method: "PUT", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ student_id: studentId, ...patch }),
      });
      const d = await r.json();
      if (!r.ok) throw new Error(d.detail || "Save failed.");
      setData(d.resume); setDraft({}); setMsg("Saved — preview refreshed.");
    } catch (e) { setErr(e.message); }
    setBusy(false);
  };
  const sendCorrection = async () => {
    setBusy(true); setErr(""); setMsg("");
    try {
      const r = await fetch(`${API}/resume/correction-request?role=Student&user_id=${studentId}`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ student_id: studentId, record_type: corr.record_type, message: corr.message }),
      });
      const d = await r.json();
      if (!r.ok) throw new Error(d.detail || "Failed.");
      setCorr({ record_type: "marks", message: "" }); setMsg(`Correction request #${d.id} sent to admin.`);
    } catch (e) { setErr(e.message); }
    setBusy(false);
  };

  if (!data && !err) return <p>Loading resume…</p>;
  if (err && !data) return <><div className="error-box">{err}</div><button type="button" onClick={load}>Retry</button></>;
  const sec = data.sections;
  const move = (i, dir) => {
    const o = [...data.order]; const j = i + dir;
    if (j < 0 || j >= o.length) return;
    [o[i], o[j]] = [o[j], o[i]];
    save({ section_order: o });
  };
  const toggleHide = (k) => {
    const h = data.hidden.includes(k) ? data.hidden.filter((x) => x !== k) : [...data.hidden, k];
    save({ hidden_sections: h });
  };
  const Tab = ({ id, label }) => (
    <button type="button" onClick={() => setOpen(id)} aria-pressed={open === id}>{label}</button>
  );
  const EditBox = ({ id, title, children }) => (
    <div className="data-card"><h3>{title}</h3>
      {open === id ? <>{children}</> : <button type="button" onClick={() => setOpen(id)}>Edit</button>}
    </div>
  );

  return (
    <div>
      <div className="button-row" role="tablist">
        {["overview", ...data.order.filter((k) => k !== "personal"), "preview", "correction"].map((k) => (
          <Tab key={k} id={k} label={k === "overview" ? "Overview" : k === "preview" ? "Preview & Download" : k === "correction" ? "Request Correction" : ORDER_LABEL[k]} />
        ))}
      </div>
      {busy && <p>Working…</p>}
      {err && <div className="error-box">{err}</div>}
      {msg && <div className="success-box">{msg}</div>}

      {open === "overview" && (
        <div className="data-card">
          <h3>Resume Overview</h3>
          <div className="ring" style={{ "--p": `${data.completion}%` }}><span>{data.completion}%</span></div>
          <p>{data.populated}/{data.total} sections populated · Updated {data.updated_at}</p>
          {!!data.missing.length && <><p><strong>Missing / to improve:</strong></p>{data.missing.map((m) => <p key={m}>• {m}</p>)}</>}
          <div className="form-group"><label>Template</label>
            <select value={data.template} onChange={(e) => save({ template: e.target.value })}>
              {TPLS.map((x) => <option key={x.id} value={x.id}>{x.name} — {x.hint}</option>)}
            </select>
          </div>
          <label><input type="checkbox" checked={data.show_unverified} onChange={(e) => save({ show_unverified: e.target.checked })} /> Include unverified entries (marked, never as verified)</label>
          <p><strong>Section order & visibility</strong></p>
          {data.order.filter((k) => k !== "personal").map((k, i) => (
            <p key={k}>
              <button type="button" onClick={() => move(i + 1, -1)} aria-label={`move ${k} up`}>↑</button>
              <button type="button" onClick={() => move(i + 1, 1)} aria-label={`move ${k} down`}>↓</button>
              {" "}{ORDER_LABEL[k]} <button type="button" onClick={() => toggleHide(k)}>{data.hidden.includes(k) ? "Show" : "Hide"}</button>
            </p>
          ))}
        </div>
      )}

      {open === "personal" && (
        <EditBox id="personal" title="Personal Information">
          <div className="form-group"><label>Full name (official record — request correction below to change)</label><input value={sec.personal.name} disabled /></div>
          <div className="form-group"><label>Email (official record)</label><input value={sec.personal.email} disabled /></div>
          <div className="form-group"><label>Phone</label><input value={draft.phone ?? sec.personal.phone} onChange={(e) => setDraft({ ...draft, phone: e.target.value })} /></div>
          <div className="form-group"><label>Career objective / summary</label><textarea rows="3" value={draft.summary_override ?? sec.personal.summary} onChange={(e) => setDraft({ ...draft, summary_override: e.target.value })} /></div>
          <div className="form-group"><label>LinkedIn</label><input value={draft.linkedin_url ?? sec.links.linkedin} onChange={(e) => setDraft({ ...draft, linkedin_url: e.target.value })} /></div>
          <div className="form-group"><label>GitHub</label><input value={draft.github_url ?? sec.links.github} onChange={(e) => setDraft({ ...draft, github_url: e.target.value })} /></div>
          <div className="form-group"><label>Portfolio</label><input value={draft.portfolio_url ?? sec.links.portfolio} onChange={(e) => setDraft({ ...draft, portfolio_url: e.target.value })} /></div>
          <button type="button" disabled={busy} onClick={() => save(draft)}>Save personal info</button>
        </EditBox>
      )}

      {open === "education" && (
        <EditBox id="education" title="Education (course/semester are official records)">
          <p><strong>{sec.education.college || "College not set"}</strong> — {sec.education.course}, Semester {sec.education.semester}</p>
          <div className="form-group"><label>College / university name</label><input value={draft.college_name ?? sec.education.college} onChange={(e) => setDraft({ ...draft, college_name: e.target.value })} /></div>
          <div className="form-group"><label>Academic year</label><input value={draft.academic_year ?? sec.education.academic_year} onChange={(e) => setDraft({ ...draft, academic_year: e.target.value })} /></div>
          <div className="form-group"><label>Academic performance (CGPA / % as per institution rules)</label><textarea rows="2" value={draft.academic_performance ?? sec.education.performance} onChange={(e) => setDraft({ ...draft, academic_performance: e.target.value })} /></div>
          <button type="button" disabled={busy} onClick={() => save(draft)}>Save education</button>
        </EditBox>
      )}

      {(open === "skills" || open === "projects" || open === "internships") && (
        <div className="data-card">
          <h3>{ORDER_LABEL[open]}</h3>
          <div className="form-group"><label>{open === "skills" ? "Skills (comma separated)" : "One entry per line"}</label>
            <textarea rows="6" value={draft[open] ?? (open === "skills" ? sec.skills.join(", ") : open === "projects" ? sec.projects.join("\n") : sec.internships.join("\n"))} onChange={(e) => setDraft({ ...draft, [open]: e.target.value })} />
          </div>
          <button type="button" disabled={busy} onClick={() => save(draft)}>Save {ORDER_LABEL[open]}</button>
        </div>
      )}

      {open === "achievements" && (
        <div className="data-card"><h3>Achievements (from passport — edit in Kampus Orbit)</h3>
          <p><strong>Verified ✓</strong></p>
          {sec.achievements.verified.map((a, i) => <p key={i}>• {a.title} ({a.category}){a.organizer && ` — ${a.organizer}`}</p>)}
          {!sec.achievements.verified.length && <p>No verified achievements yet.</p>}
          {!!sec.achievements.other.length && <><p><strong>Pending / unverified</strong> (included only if enabled in Overview)</p>
            {sec.achievements.other.map((a, i) => <p key={i}>• {a.title} [{a.status}]</p>)}</>}
        </div>
      )}

      {open === "certifications" && (
        <div className="data-card"><h3>Certifications (verified only by default)</h3>
          {sec.certifications.verified.map((c, i) => <p key={i}>• {c.title} — {c.type} ✓ Verified{c.issued_by && ` (${c.issued_by})`}</p>)}
          {sec.certifications.documents.map((d, i) => <p key={`d${i}`}>• {d.title} — {d.type} ✓ Verified document</p>)}
          {!sec.certifications.verified.length && !sec.certifications.documents.length && <p>No verified certifications yet — upload in Kampus Orbit → Document Verification.</p>}
          {!!sec.certifications.pending.length && <><p><strong>Awaiting verification</strong></p>
            {sec.certifications.pending.map((c, i) => <p key={i}>• {c.title} [{c.status}]</p>)}</>}
        </div>
      )}

      {open === "links" && (
        <div className="data-card"><h3>Professional links</h3>
          <p>LinkedIn: {sec.links.linkedin || "—"}</p><p>GitHub: {sec.links.github || "—"}</p>
          <p>Portfolio: {sec.links.portfolio || "—"}</p><p>Other: {sec.links.other || "—"}</p>
          <p>Edit these in Personal Information.</p>
        </div>
      )}

      {open === "preview" && (
        <div>
          <div className="resume-paper">
            <h1 style={{ textAlign: "center" }}>{sec.personal.name}</h1>
            <p style={{ textAlign: "center" }}>{[sec.personal.email, sec.personal.phone].filter(Boolean).join(" | ")}</p>
            {[sec.links.linkedin, sec.links.github, sec.links.portfolio].filter(Boolean).length > 0 && (
              <p style={{ textAlign: "center" }}>{[sec.links.linkedin, sec.links.github, sec.links.portfolio].filter(Boolean).join(" | ")}</p>
            )}
            {sec.personal.summary && <><h2>Summary</h2><p>{sec.personal.summary}</p></>}
            {data.order.filter((k) => k !== "personal" && !data.hidden.includes(k)).map((k) => (
              <div key={k}>
                {k === "education" && <><h2>Education</h2><p><strong>{sec.education.college} — {sec.education.course}</strong></p><p>Semester {sec.education.semester} {sec.education.academic_year && `· ${sec.education.academic_year}`}</p>{sec.education.performance && <p>{sec.education.performance}</p>}</>}
                {k === "skills" && !!sec.skills.length && <><h2>Skills</h2><p>{sec.skills.join(", ")}</p></>}
                {k === "projects" && !!sec.projects.length && <><h2>Projects</h2>{sec.projects.map((p, i) => <p key={i}>• {p}</p>)}</>}
                {k === "internships" && !!sec.internships.length && <><h2>Experience</h2>{sec.internships.map((p, i) => <p key={i}>• {p}</p>)}</>}
                {k === "achievements" && !!(sec.achievements.verified.length || (data.show_unverified && sec.achievements.other.length)) && (
                  <><h2>Achievements</h2>
                    {sec.achievements.verified.map((a, i) => <p key={i}>• {a.title} ✓</p>)}
                    {data.show_unverified && sec.achievements.other.map((a, i) => <p key={`u${i}`}>• {a.title} [{a.status} — not verified]</p>)}
                  </>)}
                {k === "certifications" && !!(sec.certifications.verified.length || sec.certifications.documents.length) && (
                  <><h2>Certifications</h2>
                    {sec.certifications.verified.map((c, i) => <p key={i}>• {c.title} ✓</p>)}
                    {sec.certifications.documents.map((d, i) => <p key={`d${i}`}>• {d.title} ✓</p>)}
                  </>)}
              </div>
            ))}
          </div>
          <div className="button-row">
            <button type="button" onClick={() => window.open(`${API}/resume/pdf?student_id=${studentId}&role=Student&user_id=${studentId}`, "_blank")}>⬇ Download PDF ({data.template})</button>
          </div>
        </div>
      )}

      {open === "correction" && (
        <div className="data-card"><h3>Request correction (official records)</h3>
          <p>Verified marks, certificates, attendance and official profile fields can only change through the institution. Describe the issue and an admin will review it.</p>
          <div className="form-group"><label>Record type</label>
            <select value={corr.record_type} onChange={(e) => setCorr({ ...corr, record_type: e.target.value })}>
              {["marks", "certificate", "attendance", "profile", "other"].map((x) => <option key={x} value={x}>{x}</option>)}
            </select>
          </div>
          <div className="form-group"><label>What is wrong?</label><textarea rows="3" value={corr.message} onChange={(e) => setCorr({ ...corr, message: e.target.value })} /></div>
          <button type="button" disabled={busy || !corr.message.trim()} onClick={sendCorrection}>Send request</button>
        </div>
      )}
    </div>
  );
}

import { useEffect, useMemo, useState } from "react";

const API_BASE_URL = "http://127.0.0.1:8000";
const profileFields = [
  { key: "official_phone", label: "Official contact number", type: "tel", placeholder: "+91-..." },
  { key: "office_location", label: "Office / cabin location", placeholder: "Block, room number" },
  { key: "office_hours", label: "Office hours", placeholder: "Mon–Fri, 2:00–4:00 PM" },
  { key: "qualifications", label: "Qualifications", multiline: true, placeholder: "PhD ..., M.Tech ..." },
  { key: "specialization", label: "Teaching areas / specialization", multiline: true, placeholder: "Database systems, software engineering..." },
  { key: "research_interests", label: "Research interests", multiline: true, placeholder: "Research areas published/confirmed by the faculty member" },
  { key: "courses_taught", label: "Courses taught", multiline: true, placeholder: "Courses/programs taught" },
  { key: "biography", label: "Professional biography", multiline: true, placeholder: "A short, verified professional profile" },
  { key: "publications", label: "Selected publications", multiline: true, placeholder: "Publication title, journal/conference, year" },
  { key: "personal_website", label: "Professional website URL", type: "url", placeholder: "https://..." },
  { key: "google_scholar_url", label: "Google Scholar URL", type: "url", placeholder: "https://scholar.google.com/..." },
  { key: "orcid_url", label: "ORCID URL", type: "url", placeholder: "https://orcid.org/..." },
];

async function request(path, options = {}) {
  const response = await fetch(`${API_BASE_URL}${path}`, options);
  const raw = await response.text();
  let data = {};
  try { data = raw ? JSON.parse(raw) : {}; } catch { data = { message: raw }; }
  if (!response.ok || data.success === false) throw new Error(data.detail || data.message || `Request failed (${response.status})`);
  return data;
}

function PublicProfileCard({ faculty, isAdmin, editing, onEdit, onSave, onCancel, draft, onDraftChange, saving }) {
  const publicDetails = [
    ["Qualifications", faculty.qualifications],
    ["Teaching / specialization", faculty.specialization],
    ["Research interests", faculty.research_interests],
    ["Courses taught", faculty.courses_taught],
    ["Office", faculty.office_location],
    ["Office hours", faculty.office_hours],
    ["Professional biography", faculty.biography],
    ["Selected publications", faculty.publications],
  ].filter(([, value]) => String(value || "").trim());

  return (
    <article className="faculty-directory-card" style={{ border: "1px solid #dfe5ef", borderRadius: 16, padding: 18, background: "#fff", boxShadow: "0 5px 20px rgba(15,23,42,.05)", display: "grid", gap: 12 }}>
      <div style={{ display: "flex", alignItems: "flex-start", gap: 14 }}>
        {faculty.profile_photo
          ? <img src={faculty.profile_photo.startsWith("http") ? faculty.profile_photo : `${API_BASE_URL}/${faculty.profile_photo.replace(/^\//, "")}`} alt={faculty.name} style={{ width: 76, height: 76, borderRadius: "50%", objectFit: "cover", border: "2px solid #e5e7eb" }} />
          : <div aria-hidden="true" style={{ width: 76, height: 76, borderRadius: "50%", display: "grid", placeItems: "center", background: "#eef2ff", fontSize: 34 }}>👨‍🏫</div>}
        <div style={{ flex: 1, minWidth: 0 }}>
          <h3 style={{ margin: "2px 0 5px", fontSize: 20 }}>{faculty.name}</h3>
          <div style={{ fontWeight: 700 }}>{faculty.designation || "Faculty"}</div>
          <div style={{ color: "#5b6474", marginTop: 4 }}>{faculty.department || "Department not listed"}</div>
          <div style={{ fontSize: 13, color: "#6b7280", marginTop: 4 }}>{faculty.employee_id || ""}</div>
        </div>
      </div>
      <div style={{ display: "grid", gap: 6, fontSize: 14 }}>
        {faculty.email && <div><strong>Email: </strong><a href={`mailto:${faculty.email}`}>{faculty.email}</a></div>}
        {faculty.official_phone && <div><strong>Contact: </strong><a href={`tel:${faculty.official_phone}`}>{faculty.official_phone}</a></div>}
        {faculty.personal_website && <div><strong>Website: </strong><a href={faculty.personal_website} target="_blank" rel="noreferrer">Professional website</a></div>}
        {faculty.google_scholar_url && <div><strong>Publications: </strong><a href={faculty.google_scholar_url} target="_blank" rel="noreferrer">Google Scholar</a></div>}
        {faculty.orcid_url && <div><strong>Research ID: </strong><a href={faculty.orcid_url} target="_blank" rel="noreferrer">ORCID</a></div>}
      </div>
      {publicDetails.map(([label, value]) => (
        <div key={label} style={{ borderTop: "1px solid #eef1f6", paddingTop: 9 }}>
          <div style={{ fontSize: 12, fontWeight: 800, color: "#566176", textTransform: "uppercase", letterSpacing: ".04em", marginBottom: 4 }}>{label}</div>
          <div style={{ whiteSpace: "pre-line", lineHeight: 1.5 }}>{value}</div>
        </div>
      ))}
      {!publicDetails.length && !faculty.official_phone && (
        <p style={{ margin: 0, fontSize: 13, color: "#6b7280" }}>Professional details have not been published yet. The Admin can add verified public information.</p>
      )}
      {isAdmin && !editing && <div><button type="button" onClick={onEdit}>Edit Public Profile</button></div>}
      {isAdmin && editing && (
        <form onSubmit={onSave} style={{ borderTop: "1px solid #e5e7eb", paddingTop: 14, display: "grid", gap: 10 }}>
          <h4 style={{ margin: 0 }}>Edit public professional details</h4>
          <p style={{ fontSize: 13, margin: 0, color: "#6b7280" }}>Enter verified, approved professional information only. Leave a field blank if the college has not confirmed it. Do not publish a personal phone number without permission.</p>
          {profileFields.map((field) => (
            <label key={field.key} style={{ display: "grid", gap: 5, fontSize: 13, fontWeight: 700 }}>
              {field.label}
              {field.multiline
                ? <textarea rows={field.key === "biography" ? 4 : 3} value={draft[field.key] || ""} placeholder={field.placeholder} onChange={(e) => onDraftChange(field.key, e.target.value)} style={{ width: "100%", boxSizing: "border-box", border: "1px solid #cbd5e1", borderRadius: 8, padding: 9, font: "inherit", fontWeight: 400 }} />
                : <input type={field.type || "text"} value={draft[field.key] || ""} placeholder={field.placeholder} onChange={(e) => onDraftChange(field.key, e.target.value)} style={{ width: "100%", boxSizing: "border-box", border: "1px solid #cbd5e1", borderRadius: 8, padding: 9, font: "inherit", fontWeight: 400 }} />}
            </label>
          ))}
          <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
            <button type="submit" disabled={saving}>{saving ? "Saving..." : "Save Public Profile"}</button>
            <button type="button" onClick={onCancel} disabled={saving}>Cancel</button>
          </div>
        </form>
      )}
    </article>
  );
}

export default function FacultyDirectory({ isAdmin = false, adminEmail = "", onClose = null }) {
  const [faculty, setFaculty] = useState([]);
  const [search, setSearch] = useState("");
  const [department, setDepartment] = useState("All Departments");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [editingId, setEditingId] = useState(null);
  const [draft, setDraft] = useState({});
  const [savingId, setSavingId] = useState(null);

  const loadDirectory = async () => {
    setLoading(true);
    setError("");
    try {
      const data = await request("/directory/faculty");
      setFaculty(Array.isArray(data.faculty) ? data.faculty : []);
    } catch (err) {
      setError(err.message || "Unable to load the Faculty Directory.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { loadDirectory(); }, []);

  const departments = useMemo(() => ["All Departments", ...new Set(faculty.map((f) => String(f.department || "").trim()).filter(Boolean).sort((a, b) => a.localeCompare(b)))], [faculty]);
  const filteredFaculty = useMemo(() => faculty.filter((f) => {
    const query = search.trim().toLowerCase();
    const matchesSearch = !query || [f.name, f.department, f.designation, f.email, f.qualifications, f.specialization, f.research_interests].some((v) => String(v || "").toLowerCase().includes(query));
    const matchesDepartment = department === "All Departments" || f.department === department;
    return matchesSearch && matchesDepartment;
  }), [faculty, search, department]);

  const startEdit = (item) => {
    setMessage("");
    setError("");
    const next = {};
    profileFields.forEach(({ key }) => { next[key] = item[key] || ""; });
    setDraft(next);
    setEditingId(item.id);
  };

  const saveProfile = async (event, item) => {
    event.preventDefault();
    const password = window.prompt(`Confirm your Admin password to update ${item.name}'s public profile:`);
    if (password === null || !password) return;
    setSavingId(item.id);
    setError("");
    setMessage("");
    try {
      const data = await request(`/admin/faculty/${item.id}/directory-profile`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ...draft, admin_email: adminEmail, admin_password: password }),
      });
      setMessage(data.message || "Faculty profile saved.");
      setEditingId(null);
      await loadDirectory();
    } catch (err) {
      setError(err.message || "Unable to save the public profile.");
    } finally {
      setSavingId(null);
    }
  };

  const content = (
    <div className="faculty-directory-content" style={{ display: "grid", gap: 20 }}>
      <div className="faculty-directory-header" style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 12, flexWrap: "wrap" }}>
        <div><div className="faculty-directory-kicker">KAMPUSKIT • CAMPUS DIRECTORY</div><h2 className="faculty-directory-title">👨‍🏫 Faculty Directory</h2><p className="faculty-directory-description">{isAdmin ? "Manage verified, public professional profiles for current faculty." : "Find faculty by name, department, teaching area or research interest."}</p></div>
        <div className="faculty-directory-actions"><button type="button" onClick={loadDirectory} disabled={loading}>{loading ? "Refreshing…" : "↻ Refresh"}</button>{onClose && <button type="button" className="faculty-directory-close" onClick={onClose}>Close</button>}</div>
      </div>
      {isAdmin && <div style={{ border: "1px solid #e3e8f0", borderRadius: 10, padding: 12, fontSize: 13, background: "#f8fafc" }}>Only currently active Faculty appear here. Add official contact details, office hours, qualifications, specialization, research interests, selected publications and verified academic links. Blank fields are not displayed to readers.</div>}
      {error && <div role="alert" style={{ padding: 12, borderRadius: 10, background: "#fef2f2", color: "#991b1b" }}>{error}</div>}
      {message && <div role="status" style={{ padding: 12, borderRadius: 10, background: "#f0fdf4", color: "#166534" }}>{message}</div>}
      <div className="faculty-directory-filters" style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))", gap: 10 }}>
        <input aria-label="Search faculty" value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search name, qualification, expertise..." style={{ boxSizing: "border-box", width: "100%", border: "1px solid #cbd5e1", borderRadius: 9, padding: 11 }} />
        <select value={department} onChange={(e) => setDepartment(e.target.value)} style={{ boxSizing: "border-box", width: "100%", border: "1px solid #cbd5e1", borderRadius: 9, padding: 11 }}><option>All Departments</option>{departments.filter((d) => d !== "All Departments").map((d) => <option key={d}>{d}</option>)}</select>
      </div>
      {!loading && !error && <div className="faculty-directory-result-count">Showing <strong>{filteredFaculty.length}</strong> of {faculty.length} faculty profiles</div>}
      {loading ? <p className="faculty-directory-status">Loading faculty profiles...</p> : !filteredFaculty.length ? <div className="faculty-directory-empty">No active faculty profiles match your search. Admin can complete the public details from the Faculty Directory management page.</div> : (
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(min(100%, 340px), 1fr))", gap: 14 }}>
          {filteredFaculty.map((item) => <PublicProfileCard key={item.id} faculty={item} isAdmin={isAdmin} editing={editingId === item.id} onEdit={() => startEdit(item)} onCancel={() => setEditingId(null)} onSave={(event) => saveProfile(event, item)} draft={draft} onDraftChange={(key, value) => setDraft((current) => ({ ...current, [key]: value }))} saving={savingId === item.id} />)}
        </div>
      )}
      <p style={{ color: "#64748b", fontSize: 12, margin: 0 }}>Public information is displayed only when supplied and approved by Admin; KampusKit does not generate qualifications, contact numbers or publications.</p>
    </div>
  );

  if (isAdmin) return <div className="faculty-directory-admin">{content}</div>;
  return <div className="faculty-directory-overlay" role="dialog" aria-modal="true" aria-label="Faculty Directory">
    <div className="faculty-directory-shell">{content}</div>
  </div>;
}

import { useCallback, useEffect, useMemo, useState } from "react";

const API = "http://127.0.0.1:8000";
const parse = async (response) => { const text = await response.text(); try { return text ? JSON.parse(text) : {}; } catch { return { detail: text }; } };
const request = async (path, options = {}) => { try { const response = await fetch(`${API}${path}`, options); return { response, data: await parse(response) }; } catch { return { response: null, data: { detail: "Cannot connect to the campus server." } }; } };
const card = { border: "1px solid rgba(139,92,246,.22)", borderRadius: 15, padding: 18, marginTop: 14, background: "#12173a", boxShadow: "0 12px 30px rgba(0,0,0,.2)" };
const grid = { display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(230px,1fr))", gap: 14 };
const field = { display: "grid", gap: 6, marginBottom: 12 };
const button = { border: 0, borderRadius: 10, padding: "10px 14px", background: "#3b368f", color: "white", fontWeight: 750, cursor: "pointer" };
const input = { width: "100%", boxSizing: "border-box", padding: "11px 12px", border: "1px solid rgba(139,92,246,.3)", borderRadius: 10, background: "#0d1330", color: "#eef0ff", font: "inherit" };
const fileUrl = (bookId, download = false) => `${API}/library/ebooks/${bookId}${download ? "?download=true" : ""}`;

export default function Library({ role = "Student", user = {} }) {
  const isStudent = role === "Student";
  const isAdmin = role === "Admin";
  const [books, setBooks] = useState([]);
  const [updates, setUpdates] = useState([]);
  const [loans, setLoans] = useState([]);
  const [staffLoans, setStaffLoans] = useState([]);
  const [managers, setManagers] = useState([]);
  const [faculty, setFaculty] = useState([]);
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState("");
  const [appliedSearch, setAppliedSearch] = useState("");
  const [appliedCategory, setAppliedCategory] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [newFaculty, setNewFaculty] = useState("");
  const [bookForm, setBookForm] = useState({ title: "", author: "", isbn: "", publisher: "", category: "", description: "", total_copies: 1, ebook: null });
  const [staffBooks, setStaffBooks] = useState([]);
  const [staffVerified, setStaffVerified] = useState(false);
  const [staffLoading, setStaffLoading] = useState(false);
  const [catalogueLoading, setCatalogueLoading] = useState(false);
  const [editingBookId, setEditingBookId] = useState(null);
  const [inventorySearch, setInventorySearch] = useState("");
  const [editForm, setEditForm] = useState({ title: "", author: "", isbn: "", publisher: "", category: "", description: "", total_copies: 0, ebook: null, remove_ebook: false });

  const actor = useMemo(() => ({ actor_role: role, actor_id: Number(user?.id), actor_email: user?.email || "", actor_password: password }), [role, user?.id, user?.email, password]);
  const loadPublic = useCallback(async (searchTerm = appliedSearch, categoryTerm = appliedCategory) => {
    setCatalogueLoading(true);
    const params = new URLSearchParams(); if (searchTerm.trim()) params.set("search", searchTerm.trim()); if (categoryTerm.trim()) params.set("category", categoryTerm.trim());
    const [bookResult, updateResult] = await Promise.all([request(`/library/books?${params}`), request("/library/updates")]);
    if (bookResult.response?.ok) setBooks(bookResult.data.books || []); else setError(bookResult.data.detail || "Unable to load library catalogue.");
    if (updateResult.response?.ok) setUpdates(updateResult.data.updates || []);
    setCatalogueLoading(false);
  }, [appliedSearch, appliedCategory]);
  const loadLoans = useCallback(async () => {
    if (isStudent && user?.id) { const r = await request(`/library/students/${Number(user.id)}/loans`); if (r.response?.ok) setLoans(r.data.loans || []); }
  }, [isStudent, user?.id]);
  const staffPayload = useMemo(() => ({ ...actor }), [actor]);
  const loadStaff = useCallback(async () => {
    if (isStudent || !password) return;
    setError(""); setMessage(""); setStaffVerified(false); setStaffLoading(true); setStaffBooks([]); setStaffLoans([]);
    const [bookResult, loanResult] = await Promise.all([
      request("/library/staff/books", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(staffPayload) }),
      request("/library/staff/loans", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(staffPayload) }),
    ]);
    if (!bookResult.response?.ok || !loanResult.response?.ok) { setError(bookResult.data.detail || loanResult.data.detail || "Library access could not be verified. Check your role and password."); setStaffLoading(false); return; }
    setStaffVerified(true);
    setStaffBooks(bookResult.data.books || []); setStaffLoans(loanResult.data.loans || []);
    if (isAdmin) {
      const [managerResult, facultyResult] = await Promise.all([
        request("/library/admin/managers/list", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ admin_email: user?.email || "", admin_password: password }) }),
        request("/admin/faculty"),
      ]);
      if (managerResult.response?.ok) setManagers(managerResult.data.managers || []);
      if (facultyResult.response?.ok) setFaculty(facultyResult.data.faculty || []);
    }
    setMessage("Library workspace verified. Student requests are now loaded."); setStaffLoading(false);
  }, [isStudent, isAdmin, password, staffPayload, user?.email]);

  useEffect(() => { loadPublic("", ""); }, []);
  useEffect(() => { loadLoans(); }, [loadLoans]);

  const doBookRequest = async (bookId) => {
    setError(""); setMessage("");
    const r = await request("/library/loans/request", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ student_id: Number(user.id), book_id: bookId }) });
    if (!r.response?.ok) setError(r.data.detail || "Book request failed."); else { setMessage(r.data.message); await loadLoans(); }
  };
  const addBook = async (event) => {
    event.preventDefault(); setBusy(true); setError(""); setMessage("");
    const body = new FormData(); Object.entries({ ...actor, ...bookForm }).forEach(([key, value]) => { if (key === "ebook" && value) body.append(key, value); else if (key !== "ebook") body.append(key, String(value ?? "")); });
    const r = await request("/library/books", { method: "POST", body });
    if (!r.response?.ok) setError(r.data.detail || "Could not add this book."); else { setMessage("Book added. A new-arrival update was published."); setBookForm({ title: "", author: "", isbn: "", publisher: "", category: "", description: "", total_copies: 1, ebook: null }); await loadStaff(); await loadPublic(); }
    setBusy(false);
  };
  const beginEditBook = (book) => {
    setEditingBookId(book.id);
    setEditForm({ title: book.title || "", author: book.author || "", isbn: book.isbn || "", publisher: book.publisher || "", category: book.category || "", description: book.description || "", total_copies: book.total_copies ?? 0, ebook: null, remove_ebook: false });
  };
  const saveBook = async (event) => {
    event.preventDefault();
    if (!editingBookId) return;
    setBusy(true); setError(""); setMessage("");
    const body = new FormData();
    Object.entries({ ...actor, ...editForm }).forEach(([key, value]) => {
      if (key === "ebook") { if (value) body.append(key, value); }
      else body.append(key, String(value ?? ""));
    });
    const r = await request(`/library/books/${editingBookId}`, { method: "PATCH", body });
    if (!r.response?.ok) setError(r.data.detail || "Could not update this book.");
    else { setMessage(r.data.message || "Book updated."); setEditingBookId(null); await loadStaff(); await loadPublic(); }
    setBusy(false);
  };
  const updateLoan = async (loanId, action) => {
    const due = action === "issue" ? window.prompt("Return deadline (YYYY-MM-DD)", new Date(Date.now() + 14 * 86400000).toISOString().slice(0, 10)) : null;
    if (action === "issue" && !due) return;
    const r = await request(`/library/loans/${loanId}/action`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ ...actor, action, due_date: due || undefined }) });
    if (!r.response?.ok) setError(r.data.detail || "Unable to update this loan."); else { setMessage(r.data.message); await loadStaff(); await loadPublic(); }
  };
  const removeBook = async (id) => {
    if (!window.confirm("Remove this book from the active catalogue? Its loan history will be kept.")) return;
    const r = await request(`/library/books/${id}`, { method: "DELETE", headers: { "Content-Type": "application/json" }, body: JSON.stringify(actor) });
    if (!r.response?.ok) setError(r.data.detail || "Could not remove this book."); else { setMessage(r.data.message); await loadStaff(); await loadPublic(); }
  };
  const publishUpdate = async (event) => {
    event.preventDefault(); const formNode = event.currentTarget; const form = new FormData(formNode);
    const r = await request("/library/updates", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ ...actor, title: form.get("title"), message: form.get("message") }) });
    if (!r.response?.ok) setError(r.data.detail || "Could not publish update."); else { setMessage(r.data.message); formNode.reset(); await loadPublic(); }
  };
  const removeUpdate = async (id) => { const r = await request(`/library/updates/${id}`, { method: "DELETE", headers: { "Content-Type": "application/json" }, body: JSON.stringify(actor) }); if (!r.response?.ok) setError(r.data.detail || "Could not remove update."); else await loadPublic(); };
  const assignManager = async (facultyId, active) => {
    const r = await request("/library/admin/managers", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ admin_email: user?.email || "", admin_password: password, faculty_id: Number(facultyId), is_active: active }) });
    if (!r.response?.ok) setError(r.data.detail || "Could not update librarian authority."); else { setMessage(r.data.message); await loadStaff(); }
  };
  const visibleStaffBooks = staffBooks.filter((book) => `${book.title} ${book.author} ${book.isbn} ${book.category}`.toLowerCase().includes(inventorySearch.trim().toLowerCase()));
  const pendingRequestCount = staffLoans.filter((loan) => loan.status === "requested").length;
  const activeLoanCount = staffLoans.filter((loan) => loan.status === "issued").length;
  const totalCopyCount = staffBooks.reduce((sum, book) => sum + Number(book.total_copies || 0), 0);
  const availableCopyCount = staffBooks.reduce((sum, book) => sum + Number(book.available_copies || 0), 0);

  return <div className="dashboard-info-card library-module">
    <div className="module-page-header"><div><span className="module-kicker">{role.toUpperCase()} • LIBRARY</span><h2>📚 Online Library</h2><p>Search the catalogue, check hard-copy availability, read e-books and follow your loans.</p></div><button type="button" onClick={() => { loadPublic(); loadLoans(); if (!isStudent && password) loadStaff(); }}>↻ Refresh</button></div>
    {error && <div className="error-box" role="alert">{error}</div>}{message && <div className="success-box" role="status">{message}</div>}
    <section style={card}><h3>🔎 Find a book</h3><form onSubmit={(e) => { e.preventDefault(); setAppliedSearch(search); setAppliedCategory(category); loadPublic(search, category); }} className="form-group"><div style={grid}><label>Title, author or ISBN<input style={input} value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search books" /></label><label>Category<input style={input} value={category} onChange={(e) => setCategory(e.target.value)} placeholder="e.g. Computer Science" /></label></div><div className="button-row"><button type="submit" style={button} disabled={catalogueLoading}>{catalogueLoading ? "Searching…" : "Search catalogue"}</button><button type="button" onClick={() => { setSearch(""); setCategory(""); setAppliedSearch(""); setAppliedCategory(""); loadPublic("", ""); }}>Clear</button></div></form>
      {catalogueLoading ? <p>Searching the catalogue…</p> : !books.length ? <p>No matching books in the catalogue yet.</p> : <><p>{books.length} book{books.length === 1 ? "" : "s"} found</p><div style={grid}>{books.map((book) => <article className="data-card" key={book.id}><h3>{book.title}</h3><p>By {book.author || "Unknown author"}{book.category ? ` · ${book.category}` : ""}</p>{book.isbn && <p>ISBN: {book.isbn}</p>}<p><strong>{book.hard_copy_available ? `${book.available_copies} hard copy/copies available` : "Hard copy currently unavailable"}</strong></p>{book.has_ebook && <p>📖 E-book available</p>}{book.description && <p>{book.description}</p>}<div className="button-row">{book.has_ebook && <a href={fileUrl(book.id)} target="_blank" rel="noreferrer"><button type="button">Read e-book</button></a>}{isStudent && book.hard_copy_available && <button type="button" onClick={() => doBookRequest(book.id)}>Request hard copy</button>}</div></article>)}</div></>}
    </section>
    <section style={card}><h3>📢 Library updates & new arrivals</h3>{!updates.length ? <p>No library updates yet.</p> : updates.map((item) => <div className="data-card" key={item.id}><strong>{item.title}</strong><p>{item.message}</p><small>{new Date(item.created_at).toLocaleString()}</small>{!isStudent && <button type="button" onClick={() => removeUpdate(item.id)}>Remove update</button>}</div>)}</section>
    {isStudent && <section style={card}><h3>📋 My book requests and loans</h3>{!loans.length ? <p>You have no book requests or active loans.</p> : loans.map((loan) => <div className="data-card" key={loan.id}><strong>{loan.book_title}</strong><p>Status: <b>{loan.status}</b>{loan.due_date ? ` · Return by ${loan.due_date}` : ""}</p>{loan.status === "issued" && loan.due_date && new Date(`${loan.due_date}T23:59:59`) < new Date() && <p className="error-box">This book is overdue. Please return it to the library.</p>}{loan.requested_at && <small>Requested {new Date(loan.requested_at).toLocaleDateString()}</small>}</div>)}</section>}
    {!isStudent && <section style={card}><h3>🔐 Library staff access</h3><p>Library Manager access is assigned by Admin. Re-enter your campus password to manage books and circulation.</p><div className="form-group"><label>{isAdmin ? "Admin email" : "Teacher email"}<input style={input} type="email" value={user?.email || ""} readOnly /></label><label>Current password<input style={input} type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" /></label><button type="button" style={button} onClick={loadStaff} disabled={!password || staffLoading}>{staffLoading ? "Verifying…" : "Verify & load library workspace"}</button></div></section>}
    {!isStudent && staffVerified && <>
      <section style={card}><div className="module-page-header"><div><span className="module-kicker">LIBRARY DESK</span><h3>📦 Catalogue & inventory</h3><p>Maintain book records, physical copy counts, e-book files, and availability.</p></div><button type="button" onClick={loadStaff}>↻ Refresh inventory</button></div>
        <div style={grid}><div className="data-card"><strong>{staffBooks.length}</strong><p>Active titles</p></div><div className="data-card"><strong>{availableCopyCount} / {totalCopyCount}</strong><p>Copies available</p></div><div className="data-card"><strong>{activeLoanCount}</strong><p>Currently issued</p></div><div className="data-card"><strong>{pendingRequestCount}</strong><p>Requests awaiting review</p></div></div>
        <h4>Add a title</h4><form onSubmit={addBook} className="form-group"><div style={grid}>{[["title","Book title"],["author","Author"],["isbn","ISBN / accession number"],["publisher","Publisher"],["category","Category / shelf" ]].map(([key,label]) => <label key={key}>{label}<input style={input} required={key === "title"} value={bookForm[key]} onChange={(e) => setBookForm((old) => ({ ...old, [key]: e.target.value }))} /></label>)}<label>Total physical copies<input style={input} type="number" min="0" value={bookForm.total_copies} onChange={(e) => setBookForm((old) => ({ ...old, total_copies: e.target.value }))} /></label><label>E-book PDF, TXT, or Markdown<input style={input} type="file" accept=".pdf,.txt,.md" onChange={(e) => setBookForm((old) => ({ ...old, ebook: e.target.files?.[0] || null }))} /></label></div><label>Description<textarea style={input} rows="2" value={bookForm.description} onChange={(e) => setBookForm((old) => ({ ...old, description: e.target.value }))} /></label><button style={button} disabled={busy || !password}>{busy ? "Saving…" : "Add book & announce arrival"}</button></form>
        <div className="module-page-header"><div><h4>Manage active catalogue</h4><p>Edit book information, adjust total copies, replace/remove an e-book, or retire a title.</p></div><input aria-label="Filter inventory" style={{ ...input, maxWidth: 310 }} value={inventorySearch} onChange={(e) => setInventorySearch(e.target.value)} placeholder="Filter by title, author, ISBN…" /></div>
        {!visibleStaffBooks.length && <p>{staffBooks.length ? "No inventory records match this filter." : "No active books in the catalogue yet."}</p>}
        {visibleStaffBooks.map((book) => <div className="data-card" key={book.id}>
          {editingBookId === book.id ? <form onSubmit={saveBook} className="form-group"><h4>Edit {book.title}</h4><div style={grid}>{[["title","Book title"],["author","Author"],["isbn","ISBN / accession number"],["publisher","Publisher"],["category","Category / shelf"]].map(([key,label]) => <label key={key}>{label}<input style={input} required={key === "title"} value={editForm[key]} onChange={(e) => setEditForm((old) => ({ ...old, [key]: e.target.value }))} /></label>)}<label>Total physical copies<input style={input} type="number" min="0" value={editForm.total_copies} onChange={(e) => setEditForm((old) => ({ ...old, total_copies: e.target.value }))} /></label><label>Replace e-book<input style={input} type="file" accept=".pdf,.txt,.md" onChange={(e) => setEditForm((old) => ({ ...old, ebook: e.target.files?.[0] || null, remove_ebook: false }))} /></label></div><label>Description<textarea style={input} rows="2" value={editForm.description} onChange={(e) => setEditForm((old) => ({ ...old, description: e.target.value }))} /></label>{book.has_ebook && <label style={{ display: "flex", gap: 8, alignItems: "center" }}><input type="checkbox" checked={editForm.remove_ebook} onChange={(e) => setEditForm((old) => ({ ...old, remove_ebook: e.target.checked, ebook: e.target.checked ? null : old.ebook }))} />Remove the current e-book</label>}<div className="button-row"><button type="submit" disabled={busy || !password}>{busy ? "Saving…" : "Save changes"}</button><button type="button" onClick={() => setEditingBookId(null)}>Cancel</button></div></form> : <><div className="module-page-header"><div><strong>{book.title}</strong><p>{book.author || "Author not listed"} · {book.category || "Uncategorized"}</p></div><strong>{book.available_copies} available / {book.total_copies} total</strong></div><p>{book.isbn ? `ISBN: ${book.isbn} · ` : ""}{book.has_ebook ? "E-book on file" : "No e-book"}{book.description ? ` · ${book.description}` : ""}</p><div className="button-row"><button type="button" onClick={() => beginEditBook(book)}>Edit details & copies</button>{book.has_ebook && <a href={fileUrl(book.id, true)}><button type="button">Download e-book</button></a>}<button type="button" onClick={() => removeBook(book.id)}>Retire title</button></div></>}
        </div>)}
      </section>
      <section style={card}><h3>📬 Student book requests & loans</h3><p>Requests submitted by students appear here for library staff to issue or decline.</p><div style={grid}>{staffLoans.map((loan) => <div className="data-card" key={loan.id}><strong>{loan.book_title}</strong><p>{loan.student_name} · {loan.roll_number || "No roll number"}</p><p>Requested {loan.requested_at ? new Date(loan.requested_at).toLocaleString() : "date unavailable"}</p><p>Status: {loan.status}{loan.due_date ? ` · Due ${loan.due_date}` : ""}</p><div className="button-row">{loan.status === "requested" && <><button type="button" onClick={() => updateLoan(loan.id,"issue")}>Issue book</button><button type="button" onClick={() => updateLoan(loan.id,"reject")}>Decline</button></>}{loan.status === "issued" && <button type="button" onClick={() => updateLoan(loan.id,"return")}>Mark returned</button>}</div></div>)}</div>{!staffLoans.length && <p>No student requests or loans to manage.</p>}</section>
      <section style={card}><h3>📣 Publish a library update</h3><form onSubmit={publishUpdate} className="form-group"><label>Update title<input style={input} name="title" required minLength="2" /></label><label>Message<textarea style={input} name="message" rows="3" required minLength="2" /></label><button style={button}>Publish update</button></form></section>
    </>}
    {isAdmin && <section style={card}><h3>🛡️ Assign Library Manager authority</h3><p>Admins keep full control. Assign or revoke the library role for a faculty member; assigned Library Managers can add and remove books, publish updates, and manage loans.</p><div className="form-group"><label>Faculty member<select style={input} value={newFaculty} onChange={(e) => setNewFaculty(e.target.value)}><option value="">Select faculty</option>{faculty.map((item) => <option key={item.id} value={item.id}>{item.name} · {item.department}</option>)}</select></label><button type="button" style={button} disabled={!newFaculty || !password} onClick={() => assignManager(newFaculty,true)}>Assign Library Manager</button></div>{managers.map((manager) => <div className="data-card" key={manager.id}><strong>{manager.name}</strong><p>{manager.email} · {manager.department} · {manager.is_active ? "Active Library Manager" : "Authority revoked"}</p><button type="button" onClick={() => assignManager(manager.faculty_id,!manager.is_active)}>{manager.is_active ? "Revoke authority" : "Restore authority"}</button></div>)}</section>}
  </div>;
}

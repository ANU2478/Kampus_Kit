// Notification bell, live unread count, and in-app alerts.
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";

const API = "http://127.0.0.1:8000";
const POLL_INTERVAL = 30000;

export default function NotifyCenter({ role, userId }) {
  const [open, setOpen] = useState(false);
  const [unread, setUnread] = useState(0);
  const [items, setItems] = useState([]);
  const [q, setQ] = useState("");
  const [err, setErr] = useState("");
  const [toast, setToast] = useState(null);
  const openRef = useRef(open);
  const seenRef = useRef({ key: "", ids: new Set(), initialized: false });
  openRef.current = open;

  const refresh = useCallback(async ({ announce = false } = {}) => {
    if (!userId) return;
    const key = `${role}:${userId}`;
    if (seenRef.current.key !== key) seenRef.current = { key, ids: new Set(), initialized: false };

    try {
      const params = new URLSearchParams({ role, user_id: String(userId) });
      const listResponse = await fetch(`${API}/engage/notifications?${params}&limit=50`);
      if (!listResponse.ok) throw new Error("Unable to load notifications.");
      const listData = await listResponse.json();
      const nextItems = Array.isArray(listData.items) ? listData.items : [];
      const countResponse = await fetch(`${API}/engage/notifications/unread-count?${params}`);
      if (!countResponse.ok) throw new Error("Unable to load notification count.");
      const countData = await countResponse.json();
      const tracker = seenRef.current;
      const wasInitialized = tracker.initialized;
      const unseen = nextItems.filter((item) => !item.read && !tracker.ids.has(item.id));
      nextItems.forEach((item) => tracker.ids.add(item.id));
      tracker.initialized = true;

      setItems(nextItems);
      setUnread(Number(countData.unread) || 0);
      setErr("");
      const alertItem = unseen[0];
      if (announce && wasInitialized && alertItem && !openRef.current) setToast(alertItem);
    } catch {
      setErr("Unable to update notifications. Check your connection and try again.");
    }
  }, [role, userId]);

  useEffect(() => {
    if (!userId) return undefined;
    refresh({ announce: true });
    const timer = window.setInterval(() => refresh({ announce: true }), POLL_INTERVAL);
    const onVisibilityChange = () => {
      if (document.visibilityState === "visible") refresh({ announce: true });
    };
    document.addEventListener("visibilitychange", onVisibilityChange);
    return () => {
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", onVisibilityChange);
    };
  }, [refresh, userId]);

  useEffect(() => {
    if (!toast) return undefined;
    const timer = window.setTimeout(() => setToast(null), 8000);
    return () => window.clearTimeout(timer);
  }, [toast]);

  const toggleRead = async (item) => {
    try {
      const params = new URLSearchParams({ read: String(!item.read), role, user_id: String(userId) });
      const response = await fetch(`${API}/engage/notifications/${item.id}/read?${params}`, { method: "PATCH" });
      if (!response.ok) throw new Error("Unable to update notification.");
      await refresh();
    } catch {
      setErr("Unable to update this notification. Please try again.");
    }
  };

  const filteredItems = useMemo(() => {
    const query = q.trim().toLowerCase();
    if (!query) return items;
    return items.filter((item) => [item.title, item.body, item.category, item.priority].some((value) => String(value || "").toLowerCase().includes(query)));
  }, [items, q]);

  if (!userId) return null;
  return (
    <>
      <button type="button" className={`notif-bell${toast ? " has-new-notification" : ""}`} aria-label={`Notifications, ${unread} unread`} title={unread ? `${unread} unread notification${unread === 1 ? "" : "s"}` : "Notifications"}
        onClick={() => { setOpen(true); setToast(null); refresh(); }}>
        <span aria-hidden="true">🔔</span>{unread > 0 && <span className="notif-badge">{unread > 99 ? "99+" : unread}</span>}
      </button>
      {toast && createPortal((
        <div className="notification-toast" role="status" aria-live="polite">
          <button type="button" className="notification-toast-content" onClick={() => { setOpen(true); setToast(null); }}>
            <span className="notification-toast-icon" aria-hidden="true">🔔</span>
            <span className="notification-toast-copy"><strong>New notification{toast.priority ? ` · ${toast.priority}` : ""}</strong><span>{toast.title}</span><small>{toast.body}</small></span>
          </button>
          <button type="button" className="notification-toast-dismiss" aria-label="Dismiss notification" onClick={() => setToast(null)}>×</button>
        </div>
      ), document.body)}
      {open && createPortal((
        <div className="login-overlay notification-overlay" onClick={() => setOpen(false)}>
          <div className="login-card notification-center" onClick={(e) => e.stopPropagation()} role="dialog" aria-modal="true" aria-label="Notification center">
            <button className="login-close" aria-label="Close notifications" onClick={() => setOpen(false)}>×</button>
            <h2>🔔 Notifications <span className="notification-unread-total">{unread} unread</span></h2>
            <div className="form-group"><label htmlFor="notification-search">Search notifications</label><input id="notification-search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search title, message or category" /></div>
            <div className="button-row"><button type="button" onClick={() => refresh()} disabled={false}>↻ Refresh</button></div>
            {err && <div className="error-box" role="alert">{err}</div>}
            {filteredItems.map((item) => (
              <div key={item.id} className={`data-card notification-item${item.read ? " is-read" : " is-unread"}`}>
                <p><strong>[{item.priority}] {item.title}</strong> <small>({item.category})</small></p>
                <p>{item.body}</p>
                <small>{item.created_at || ""}</small>
                <button type="button" onClick={() => toggleRead(item)}>{item.read ? "Mark unread" : "Mark read"}</button>
              </div>
            ))}
            {!filteredItems.length && <p className="notification-empty">{items.length ? "No notifications match your search." : "No notifications yet. New alerts will appear here automatically."}</p>}
          </div>
        </div>
      ), document.body)}
    </>
  );
}

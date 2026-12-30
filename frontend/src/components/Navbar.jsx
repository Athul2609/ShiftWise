import { useEffect, useRef, useState } from "react";
import { Link, NavLink, useLocation, useNavigate } from "react-router-dom";
import { api } from "../api";
import { ROLES, useAuth } from "../auth";
import { formatTime } from "../utils/utils";

const linkStyle = ({ isActive }) =>
  `px-3 py-2 rounded-lg transition-colors ${isActive ? "bg-brand-soft text-brand-dark font-medium" : "text-muted hover:text-ink hover:bg-page"}`;

const BellIcon = () => (
  <svg viewBox="0 0 24 24" className="w-6 h-6" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d="M6 9a6 6 0 1 1 12 0c0 6 2.5 7 2.5 7h-17S6 15 6 9" /><path d="M10 20a2.2 2.2 0 0 0 4 0" />
  </svg>
);

const Notifications = () => {
  const [data, setData] = useState({ unread: 0, items: [] });
  const [open, setOpen] = useState(false);
  const box = useRef(null);
  const { pathname } = useLocation();

  useEffect(() => {
    const load = () => api("notifications/").then(setData).catch(() => {});
    load();
    setOpen(false);
    const timer = setInterval(load, 60000);
    return () => clearInterval(timer);
  }, [pathname]);

  useEffect(() => {
    if (!open) return undefined;
    const close = (event) => {
      if (event.key === "Escape" || (event.type === "mousedown" && !box.current.contains(event.target))) setOpen(false);
    };
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", close);
    return () => {
      document.removeEventListener("mousedown", close);
      document.removeEventListener("keydown", close);
    };
  }, [open]);

  const toggle = () => {
    setOpen(!open);
    if (!open && data.unread) api("notifications/", { method: "POST" }).then(() => setData((d) => ({ ...d, unread: 0 }))).catch(() => {});
  };

  return (
    <div className="relative" ref={box}>
      <button type="button" onClick={toggle} className="relative p-2 rounded-lg text-muted hover:text-ink hover:bg-page" aria-expanded={open} aria-label={`Notifications, ${data.unread} unread`}>
        <BellIcon />
        {data.unread > 0 && (
          <span className="absolute top-0 right-0 min-w-5 px-1 rounded-full bg-red-700 text-white text-xs leading-5 text-center">{data.unread > 9 ? "9+" : data.unread}</span>
        )}
      </button>
      {open && (
        <div className="absolute right-0 mt-2 w-80 max-w-[85vw] bg-white border border-line rounded-xl shadow-lg z-10">
          <h2 className="px-4 py-3 font-semibold border-b border-line">Notifications</h2>
          <ul className="max-h-96 overflow-y-auto divide-y divide-line">
            {data.items.length === 0 && <li className="p-4 text-muted">Nothing yet.</li>}
            {data.items.map((item) => (
              <li key={item.id} className={`px-4 py-3 text-sm ${item.read ? "" : "bg-brand-soft"}`}>
                {item.message}
                <p className="text-xs text-muted mt-1">{formatTime(item.created_at)}</p>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
};

export default function Navbar() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [menuOpen, setMenuOpen] = useState(false);
  if (!user) return null;

  const links = [
    ["/", "Roster"],
    ...(user.role === ROLES.ADMIN ? [] : [["/request", "Time off"], ["/swaps", "Swaps"]]),
    ...(user.role >= ROLES.MANAGER ? [["/manage-team", "Manage"]] : []),
    ...(user.role === ROLES.ADMIN ? [["/admin", "Doctors"]] : []),
  ];
  const items = (
    <>
      {links.map(([to, label]) => <NavLink key={to} to={to} className={linkStyle} onClick={() => setMenuOpen(false)}>{label}</NavLink>)}
      <button type="button" className={`${linkStyle({})} text-left`} onClick={() => { logout(); navigate("/login"); }}>Sign out</button>
    </>
  );

  return (
    <header className="bg-white border-b border-line sticky top-0 z-10">
      <nav className="max-w-6xl mx-auto px-4 h-16 flex justify-between items-center">
        <Link to="/" className="text-2xl font-semibold text-brand">ShiftWise</Link>
        <div className="flex items-center gap-1">
          <div className="hidden md:flex items-center gap-1">{items}</div>
          <Notifications />
          <button type="button" onClick={() => setMenuOpen(!menuOpen)} className="p-2 w-10 text-2xl leading-none text-muted md:hidden" aria-label="Menu" aria-expanded={menuOpen}>
            {menuOpen ? "✕" : "☰"}
          </button>
        </div>
      </nav>
      {menuOpen && <div className="md:hidden border-t border-line px-4 py-3 flex flex-col gap-1">{items}</div>}
    </header>
  );
}

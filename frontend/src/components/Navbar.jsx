import { useEffect, useRef, useState } from "react";
import { Link, NavLink, useLocation, useNavigate } from "react-router-dom";
import { api } from "../api";
import { ROLES, useAuth } from "../auth";
import { formatTime } from "../utils/utils";
import { BellIcon, Logo, ManageIcon, PeopleIcon, RosterIcon, SwapIcon, TimeOffIcon } from "./icons";

const linkStyle = ({ isActive }) =>
  `px-3 py-2 rounded-lg transition-colors ${isActive ? "bg-brand-soft text-brand-dark font-semibold" : "text-muted hover:text-ink hover:bg-page"}`;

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
          <span className="absolute top-0 right-0 min-w-5 px-1 rounded-full bg-bad text-white text-xs leading-5 text-center">{data.unread > 9 ? "9+" : data.unread}</span>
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
  if (!user) return null;

  const links = [
    ["/", "Roster", RosterIcon],
    ...(user.role === ROLES.ADMIN ? [] : [["/request", "Time off", TimeOffIcon], ["/swaps", "Swaps", SwapIcon]]),
    ...(user.role >= ROLES.MANAGER ? [["/manage-team", "Manage", ManageIcon]] : []),
    ...(user.role === ROLES.ADMIN ? [["/admin", "Doctors", PeopleIcon]] : []),
  ];

  return (
    <>
      <header className="bg-white border-b border-line sticky top-0 z-10">
        <div className="max-w-7xl mx-auto px-4 h-16 flex items-center gap-1">
          <Link to="/" className="flex text-2xl mr-auto"><Logo /></Link>
          <nav aria-label="Main" className="hidden md:flex items-center gap-1">
            {links.map(([to, label]) => <NavLink key={to} to={to} className={linkStyle}>{label}</NavLink>)}
          </nav>
          <Notifications />
          <button type="button" className={linkStyle({})} onClick={() => { logout(); navigate("/login"); }}>Sign out</button>
        </div>
      </header>
      {/* On phones the pages sit within reach of a thumb, always visible */}
      <nav aria-label="Main" className="md:hidden fixed bottom-0 inset-x-0 z-10 bg-white border-t border-line flex pb-[env(safe-area-inset-bottom)]">
        {links.map(([to, label, Icon]) => (
          <NavLink key={to} to={to} className={({ isActive }) => `flex-1 py-2 flex flex-col items-center gap-0.5 text-xs ${isActive ? "text-brand font-bold" : "text-muted"}`}>
            {({ isActive }) => <><span className={`px-4 py-0.5 rounded-full ${isActive ? "bg-brand-soft" : ""}`}><Icon /></span>{label}</>}
          </NavLink>
        ))}
      </nav>
    </>
  );
}

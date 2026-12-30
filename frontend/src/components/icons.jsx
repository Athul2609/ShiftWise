const Icon = ({ children, className = "w-6 h-6" }) => (
  <svg viewBox="0 0 24 24" className={className} fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{children}</svg>
);

export const BellIcon = () => <Icon><path d="M6 9a6 6 0 1 1 12 0c0 6 2.5 7 2.5 7h-17S6 15 6 9" /><path d="M10 20a2.2 2.2 0 0 0 4 0" /></Icon>;
export const RosterIcon = () => <Icon><rect x="4" y="5" width="16" height="15" rx="2" /><path d="M4 10h16M9 3v4M15 3v4" /></Icon>;
export const TimeOffIcon = () => <Icon><path d="M3 12a9 9 0 0 1 18 0ZM12 12v6a2 2 0 0 0 4 0M12 3v1" /></Icon>;
export const SwapIcon = () => <Icon><path d="M4 8h15l-4-4M20 16H5l4 4" /></Icon>;
export const ManageIcon = () => <Icon><path d="M4 7h9M17 7h3M4 17h3M11 17h9" /><circle cx="15" cy="7" r="2" /><circle cx="9" cy="17" r="2" /></Icon>;
export const PeopleIcon = () => <Icon><circle cx="9" cy="8" r="3.5" /><path d="M2.5 20a6.5 6.5 0 0 1 13 0M16 5a3.500 3.500 0 0 1 0 6.500M18 14.500a6.500 6.500 0 0 1 3.500 5.500" /></Icon>;

// The same sun and moon everywhere a shift is shown. The words are always next to it.
export const ShiftMark = ({ shift, className = "w-5 h-5" }) => (
  <span className={`inline-flex items-center justify-center rounded-full shrink-0 ${className} ${shift === "day" ? "bg-day text-day-ink" : "bg-night text-white"}`}>
    <Icon className="w-[70%] h-[70%]">
      {shift === "day"
        ? <><circle cx="12" cy="12" r="4" /><path d="M12 3v1.500M12 19.500V21M3 12h1.500M19.500 12H21M5.600 5.600l1 1M17.400 17.400l1 1M5.600 18.400l1-1M17.400 6.600l1-1" /></>
        : <path d="M19 14.500A8 8 0 0 1 9.500 5a7.500 7.500 0 1 0 9.500 9.500Z" />}
    </Icon>
  </span>
);

export const Logo = () => (
  <span className="inline-flex items-center gap-2 font-bold text-ink">
    <img src="/icon.svg" alt="" className="w-[1.15em] h-[1.15em]" />ShiftWise
  </span>
);

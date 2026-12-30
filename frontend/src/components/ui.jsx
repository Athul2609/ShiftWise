import { useEffect, useRef } from "react";

const BUTTON_STYLES = {
  primary: "bg-brand text-white hover:bg-brand-dark",
  light: "border border-line bg-white text-brand hover:bg-brand-soft",
  danger: "bg-red-700 text-white hover:bg-red-800",
  quiet: "text-brand hover:bg-brand-soft",
};
const focusRing = "focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand";

export const Button = ({ variant = "primary", small, className = "", ...props }) => (
  <button
    type="button"
    className={`rounded-lg font-medium transition-colors disabled:opacity-50 disabled:cursor-not-allowed ${focusRing} ${
      small ? "px-3 py-1.5 text-sm" : "px-4 py-2"
    } ${BUTTON_STYLES[variant]} ${className}`}
    {...props}
  />
);

export const Page = ({ title, children }) => (
  <main className="max-w-6xl mx-auto px-4 py-6 sm:py-8 space-y-6">
    {title && <h1 className="text-2xl sm:text-3xl font-semibold">{title}</h1>}
    {children}
  </main>
);

export const Section = ({ title, hint, actions, children }) => (
  <section className="bg-white border border-line rounded-xl p-4 sm:p-6">
    <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
      <div>
        <h2 className="text-xl font-semibold">{title}</h2>
        {hint && <p className="text-sm text-muted">{hint}</p>}
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </div>
    {children}
  </section>
);

export const Table = ({ head, children }) => (
  <div className="overflow-x-auto rounded-lg border border-line">
    <table className="w-full text-left">
      <thead className="bg-page text-sm text-muted">{head}</thead>
      <tbody className="divide-y divide-line">{children}</tbody>
    </table>
  </div>
);

export const Th = ({ className = "", ...props }) => <th className={`px-3 py-2 font-medium ${className}`} {...props} />;
export const Td = ({ className = "", ...props }) => <td className={`px-3 py-2 ${className}`} {...props} />;

export const Empty = ({ children }) => <p className="text-muted">{children}</p>;

const field = `px-3 py-2 border border-line rounded-lg bg-white text-ink disabled:opacity-50 ${focusRing}`;
export const Select = ({ className = "", ...props }) => <select className={`${field} ${className}`} {...props} />;
export const Input = ({ className = "", ...props }) => <input className={`${field} ${className}`} {...props} />;

export const Field = ({ label, className = "", children }) => (
  <label className={`flex flex-col gap-1 text-sm text-muted ${className}`}>{label}{children}</label>
);

export const RemoveButton = ({ label, ...props }) => (
  <button type="button" aria-label={label} title={label} className={`px-1 text-muted hover:text-red-700 rounded ${focusRing}`} {...props}>✕</button>
);

const FOCUSABLE = "button:not([disabled]), select, input, a[href]";

export const Modal = ({ title, children, actions, onClose }) => {
  const box = useRef(null);
  const close = useRef(onClose);
  close.current = onClose;

  useEffect(() => {
    const previous = document.activeElement;
    box.current.focus();
    const onKeyDown = (event) => {
      if (event.key === "Escape") close.current();
      if (event.key !== "Tab") return;
      // Keep the keyboard inside the dialog
      const items = [...box.current.querySelectorAll(FOCUSABLE)];
      const [first, last] = [items[0], items[items.length - 1]];
      const atStart = [first, box.current].includes(document.activeElement);
      if (event.shiftKey ? atStart : document.activeElement === last) {
        event.preventDefault();
        (event.shiftKey ? last : first)?.focus();
      }
    };
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("keydown", onKeyDown);
      previous?.focus?.();
    };
  }, []);

  return (
    <div className="fixed inset-0 !m-0 z-20 bg-ink/50 flex justify-center items-center p-4" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div
        ref={box} tabIndex={-1} role="dialog" aria-modal="true" aria-label={title}
        className="bg-white rounded-xl shadow-xl max-w-lg w-full max-h-[85vh] flex flex-col focus:outline-none"
      >
        <h2 className="text-xl font-semibold px-6 pt-6 pb-2">{title}</h2>
        <div className="overflow-y-auto px-6">{children}</div>
        <div className="p-6 pt-4 flex justify-end gap-2">{actions}</div>
      </div>
    </div>
  );
};

const ISSUE_STYLES = { error: ["text-red-800", "✕"], warning: ["text-amber-800", "⚠"], info: ["text-muted", ""] };

// With `onPick`, issues about a certain day can be clicked
export const IssueList = ({ issues, onPick }) => (
  <ul className="space-y-1 text-sm">
    {issues.map((issue, index) => {
      const [colour, icon] = ISSUE_STYLES[issue.severity];
      const text = `${icon} ${issue.message}`.trim();
      return (
        <li key={index} className={colour}>
          {onPick && issue.date
            ? <button type="button" className={`text-left underline decoration-dotted underline-offset-2 hover:decoration-solid rounded ${focusRing}`} onClick={() => onPick(issue)}>{text}</button>
            : text}
        </li>
      );
    })}
  </ul>
);

export const DependentTag = ({ children = "dependent" }) => (
  <>{" "}<span className="px-1.5 py-0.5 rounded bg-amber-100 text-amber-900 text-xs font-medium whitespace-nowrap">{children}</span></>
);

const GOOD = "bg-green-100 text-green-800";
const BAD = "bg-red-100 text-red-800";
const STATUS_STYLES = {
  approved: GOOD, published: GOOD, rejected: BAD, declined: BAD, cancelled: "bg-gray-200 text-gray-700",
};

export const Status = ({ value, label = value }) => (
  <span className={`inline-block px-2 py-0.5 rounded-full text-sm font-medium first-letter:uppercase whitespace-nowrap ${STATUS_STYLES[value] || "bg-amber-100 text-amber-900"}`}>
    {label}
  </span>
);

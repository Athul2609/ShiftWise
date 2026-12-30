import { useEffect, useRef } from "react";

const BUTTON_STYLES = {
  primary: "bg-brand text-white hover:bg-brand-dark",
  light: "border border-line bg-white text-brand hover:bg-brand-soft",
  danger: "bg-bad text-white hover:bg-bad-ink",
  quiet: "text-brand hover:bg-brand-soft",
};
const focusRing = "focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand";

export const Button = ({ variant = "primary", small, className = "", ...props }) => (
  <button
    type="button"
    className={`rounded-lg font-semibold transition-colors disabled:opacity-50 disabled:cursor-not-allowed ${focusRing} ${
      small ? "px-3 py-1.5 min-h-11 sm:min-h-9 text-sm" : "px-4 py-2 min-h-11"
    } ${BUTTON_STYLES[variant]} ${className}`}
    {...props}
  />
);

export const Page = ({ title, children }) => (
  <main className="max-w-7xl mx-auto px-4 pt-6 pb-28 sm:pt-8 md:pb-12 space-y-6">
    {title && <h1 className="text-2xl sm:text-3xl font-bold">{title}</h1>}
    {children}
  </main>
);

export const Section = ({ title, hint, actions, children }) => (
  <section className="bg-white border border-line rounded-xl p-4 sm:p-6">
    <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
      <div>
        <h2 className="text-xl font-bold">{title}</h2>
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

const field = `px-3 py-2 min-h-11 border border-muted/40 rounded-lg bg-white text-ink disabled:opacity-50 ${focusRing}`;
export const Select = ({ className = "", ...props }) => <select className={`${field} ${className}`} {...props} />;
export const Input = ({ className = "", ...props }) => <input className={`${field} ${className}`} {...props} />;

export const Field = ({ label, className = "", children }) => (
  <label className={`flex flex-col gap-1 text-sm text-muted ${className}`}>{label}{children}</label>
);

export const RemoveButton = ({ label, ...props }) => (
  <button type="button" aria-label={label} title={label} className={`px-1.5 py-1 sm:py-0 text-muted hover:text-bad rounded ${focusRing}`} {...props}>✕</button>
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
        <h2 className="text-xl font-bold px-6 pt-6 pb-2">{title}</h2>
        <div className="overflow-y-auto px-6">{children}</div>
        <div className="p-6 pt-4 flex justify-end gap-2">{actions}</div>
      </div>
    </div>
  );
};

const ISSUE_STYLES = { error: ["text-bad-ink", "✕"], warning: ["text-warn-ink", "⚠"], info: ["text-muted", ""] };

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
  <>{" "}<span className="px-1.5 py-0.5 rounded bg-warn-soft text-warn-ink text-xs font-medium whitespace-nowrap">{children}</span></>
);

const GOOD = "bg-brand-soft text-brand-dark";
const BAD = "bg-bad-soft text-bad-ink";
const STATUS_STYLES = {
  approved: GOOD, published: GOOD, rejected: BAD, declined: BAD, cancelled: "bg-line text-muted", draft: "bg-line text-ink",
};

export const Status = ({ value, label = value }) => (
  <span className={`inline-block px-2 py-0.5 rounded-full text-sm font-medium first-letter:uppercase whitespace-nowrap ${STATUS_STYLES[value] || "bg-warn-soft text-warn-ink"}`}>
    {label}
  </span>
);

import { getLastDayOfMonth, months, range } from "../utils/utils";
import { Button } from "./ui";

const inPast = (date) => date < new Date().setHours(0, 0, 0, 0);

const Arrow = ({ children, ...props }) => (
  <Button small variant="quiet" {...props}><span aria-hidden="true" className="text-2xl leading-none">{children}</span></Button>
);

// `month` is 1-12. Weeks start on Sunday. `onMove` gets the month and year to
// show next; without it the month is fixed.
export default function Calendar({ month, year, selected, onToggle, onMove, onPreview, isDisabled = inPast }) {
  const today = new Date();
  const firstWeekday = new Date(year, month - 1, 1).getDay();
  const move = (step) => {
    const next = new Date(year, month - 1 + step, 1);
    onMove({ month: next.getMonth() + 1, year: next.getFullYear() });
  };

  return (
    <div className="space-y-3 w-fit">
      <div className="flex items-center justify-between">
        {onMove && <Arrow aria-label="Previous month" disabled={new Date(year, month - 1) <= new Date(today.getFullYear(), today.getMonth())} onClick={() => move(-1)}>‹</Arrow>}
        <h3 className="font-semibold" aria-live="polite">{months[month - 1]} {year}</h3>
        {onMove && <Arrow aria-label="Next month" onClick={() => move(1)}>›</Arrow>}
      </div>
      <div className="grid grid-cols-7 gap-1 sm:gap-2">
        {["Su", "Mo", "Tu", "We", "Th", "Fr", "Sa"].map((name) => <span key={name} className="text-center text-sm text-muted">{name}</span>)}
        {range(1, getLastDayOfMonth(month, year)).map((day) => (
          <button
            key={day}
            type="button"
            style={day === 1 ? { gridColumnStart: firstWeekday + 1 } : undefined}
            disabled={isDisabled(new Date(year, month - 1, day))}
            aria-pressed={selected.includes(day)}
            className={`w-10 h-10 sm:w-11 sm:h-11 rounded-lg disabled:text-muted/50 transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-brand ${
              selected.includes(day) ? "bg-brand text-white font-semibold" : "enabled:bg-page enabled:hover:bg-brand-soft"
            }`}
            onClick={() => onToggle(day)}
            onMouseEnter={() => onPreview?.(day)}
            onFocus={() => onPreview?.(day)}
          >
            {day}
          </button>
        ))}
      </div>
    </div>
  );
}

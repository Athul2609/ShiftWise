import { useState } from "react";
import { planTitle, range } from "../utils/utils";
import Calendar from "./Calendar";

// Pick a run of days within one month: click the first, then the last.
// `start` is the month to open on; `selected` and what `onChange` gets are { month, year, from, to }.
export default function RangeCalendar({ start, selected, isDisabled, onChange, fixedMonth }) {
  const [shown, setShown] = useState({ month: start.month, year: start.year });
  const [first, setFirst] = useState(null); // set between clicking the first and the last day

  const pick = (day) => {
    const days = first && range(Math.min(first, day), Math.max(first, day));
    if (!days || days.some((d) => isDisabled(new Date(shown.year, shown.month - 1, d)))) {
      setFirst(day);
      onChange({ ...shown, from: day, to: day });
    } else {
      setFirst(null);
      onChange({ ...shown, from: days[0], to: days[days.length - 1] });
    }
  };

  const isShown = selected && selected.month === shown.month && selected.year === shown.year;
  return (
    <div>
      <Calendar
        {...shown} selected={isShown ? range(selected.from, selected.to) : []} isDisabled={isDisabled} onToggle={pick}
        onMove={fixedMonth ? undefined : (next) => { setShown(next); setFirst(null); }}
      />
      {selected && <p className="mt-3 font-medium" aria-live="polite">{planTitle({ ...selected, start_date: selected.from, end_date: selected.to })}</p>}
      <p className="mt-1 text-sm text-muted">{first ? "Now choose the last day." : "Choose the first day, then the last."}</p>
    </div>
  );
}

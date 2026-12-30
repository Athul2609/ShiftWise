import { useEffect, useRef, useSyncExternalStore } from "react";
import { ShiftMark } from "./icons";
import { dayName, isToday, isWeekend, SHIFTS, shiftLabel, teamIds } from "../utils/utils";

const MINE = { day: "bg-day text-day-ink font-bold", night: "bg-night text-white font-bold" };

const Name = ({ children, mine, shift }) => (
  <span className={`inline-block px-2 py-0.5 rounded-md whitespace-nowrap ${mine ? MINE[shift] : ""}`}>{children}</span>
);

const phone = window.matchMedia("(max-width: 639px)");
const watchPhone = (onChange) => {
  phone.addEventListener("change", onChange);
  return () => phone.removeEventListener("change", onChange);
};

const DayLabel = ({ plan, day }) => (
  <>
    <span className="font-bold tabular-nums inline-block w-8">{day}</span>
    <span className="text-muted">{dayName(plan, day)}</span>
    {isToday(plan, day) && <span className="ml-2 px-2 py-0.5 rounded-full bg-brand text-white text-xs font-bold">Today</span>}
  </>
);

// A roster with a column per team and shift. `renderCell` replaces the names, for editing.
// On phones each day is a block instead, so night shifts are not hidden off to the side.
// `focus` ({ date, shift, team }) scrolls to a cell and outlines it, or the whole day without a shift.
export default function RosterTable({ plan, roster, highlight, renderCell, focus }) {
  const container = useRef(null);
  useEffect(() => {
    if (focus) container.current.querySelector("[data-focused]")?.scrollIntoView({ block: "center", inline: "nearest" });
  }, [focus]);
  const focused = (day, shift, team) => {
    const isFocused = focus?.date === day && (focus.shift ? focus.shift === shift && focus.team === team : !shift);
    return isFocused ? { "data-focused": true } : {};
  };
  const teams = teamIds(plan.teams);
  const isPhone = useSyncExternalStore(watchPhone, () => phone.matches);
  const workingOn = (row, shift, teamId) => plan.teams.filter((m) => m.team_id === teamId && row[shift].includes(m.doctor));

  const cell = (row, shift, teamId) => {
    const working = workingOn(row, shift, teamId);
    return (
      <>
        {working.length === 0 && <span className="px-2 text-bad-ink text-sm font-semibold">Uncovered </span>}
        {renderCell
          ? renderCell({ day: row.date, shift, teamId, working })
          : working.map((m) => <Name key={m.doctor} shift={shift} mine={m.doctor === highlight}>{m.name}</Name>)}
      </>
    );
  };

  if (isPhone) {
    return (
      <ul ref={container} className="rounded-lg border border-line divide-y divide-line">
        {roster.map((row) => (
          <li key={row.date} {...focused(row.date)} className={`p-3 ${isWeekend(plan, row.date) ? "bg-page" : ""}`}>
            <p><DayLabel plan={plan} day={row.date} /></p>
            {SHIFTS.map((shift) => (
              <div key={shift} className="mt-2 flex gap-2">
                <span className="w-[4.25rem] shrink-0 py-0.5 text-sm font-medium flex items-start gap-1.5"><ShiftMark shift={shift} />{shiftLabel[shift]}</span>
                <div className="min-w-0 flex-1 space-y-1">
                  {teams.map((teamId) => (
                    <div key={teamId} {...focused(row.date, shift, teamId)} className={`flex rounded-md ${workingOn(row, shift, teamId).length ? "" : "bg-bad-soft"}`}>
                      {teams.length > 1 && <span className="w-14 shrink-0 py-1 text-xs text-muted break-words">{teamId}</span>}
                      <div className="min-w-0">{cell(row, shift, teamId)}</div>
                    </div>
                  ))}
                </div>
              </div>
            ))}
          </li>
        ))}
      </ul>
    );
  }

  const nightEdge = (index) => (index === 0 ? "border-l border-line" : "");

  return (
    <div ref={container} className="overflow-x-auto rounded-lg border border-line">
      <table className="w-full text-left">
        <thead className="bg-page text-sm text-muted">
          <tr>
            <th rowSpan={teams.length > 1 ? 2 : 1} className="px-3 py-2 font-medium sticky left-0 bg-page">Date</th>
            {SHIFTS.map((shift) => (
              <th key={shift} colSpan={teams.length} className={`px-3 py-2 font-bold text-ink border-l border-line ${shift === "day" ? "bg-day-soft" : "bg-night-soft"}`}>
                <span className="flex items-center gap-2"><ShiftMark shift={shift} />{shiftLabel[shift]} shift</span>
              </th>
            ))}
          </tr>
          {teams.length > 1 && (
            <tr>
              {SHIFTS.flatMap((shift) => teams.map((id, i) => <th key={shift + id} className={`px-3 pb-2 font-normal ${nightEdge(i)}`}>{id}</th>))}
            </tr>
          )}
        </thead>
        <tbody className="divide-y divide-line">
          {roster.map((row) => {
            const tint = isWeekend(plan, row.date) ? "bg-page" : "bg-white";
            return (
              <tr key={row.date} {...focused(row.date)} className={tint}>
                <th scope="row" className={`px-3 py-2 font-normal whitespace-nowrap sticky left-0 ${tint}`}>
                  <DayLabel plan={plan} day={row.date} />
                </th>
                {SHIFTS.flatMap((shift) => teams.map((teamId, i) => (
                  <td key={shift + teamId} {...focused(row.date, shift, teamId)} className={`px-2 py-2 ${nightEdge(i)} ${workingOn(row, shift, teamId).length ? "" : "bg-bad-soft"}`}>
                    {cell(row, shift, teamId)}
                  </td>
                )))}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

import { daysAway, fullDate, shiftLabel, teamIds } from "../utils/utils";
import CalendarLink from "./CalendarLink";
import { ShiftMark } from "./icons";
import { Section } from "./ui";

const when = (days) => (days === 0 ? "Today" : days === 1 ? "Tomorrow" : `In ${days} days`);

const colleagues = ({ plan, day, shift }, doctorId) =>
  plan.teams.filter((t) => t.doctor !== doctorId && plan.roster.find((row) => row.date === day)[shift].includes(t.doctor));

export default function NextShifts({ shifts, doctorId }) {
  const [next, ...later] = shifts;
  if (!next) return <Section title="Your next shift"><p className="text-muted">You have no upcoming shifts on a published roster.</p></Section>;

  const others = colleagues(next, doctorId);
  const isDay = next.shift === "day";
  const manyTeams = teamIds(next.plan.teams).length > 1;

  return (
    <section className="grid lg:grid-cols-2 gap-6">
      <div className={`rounded-xl p-6 ${isDay ? "bg-day text-day-ink" : "bg-night text-white"}`}>
        <h2>Your next shift</h2>
        <p className="text-4xl font-bold mt-1">{when(daysAway(next.plan, next.day))}</p>
        <p className="text-xl font-semibold mt-3 flex items-center gap-2">
          <ShiftMark shift={next.shift} className={`w-7 h-7 ${isDay ? "!bg-white/60" : "!bg-white/20"}`} />{shiftLabel[next.shift]} shift
        </p>
        <p className="text-lg mt-1">{fullDate(next.plan, next.day)}</p>
        <p className="mt-4">
          {others.length ? `With ${others.map((t) => (manyTeams ? `${t.name} (${t.team_id})` : t.name)).join(", ")}` : "You are the only doctor on this shift."}
        </p>
      </div>
      <div className="bg-white border border-line rounded-xl p-6">
        <div className="flex items-center justify-between gap-2 mb-2">
          <h2 className="text-xl font-bold">After that</h2>
          <CalendarLink />
        </div>
        {later.length === 0 ? <p className="text-muted">Nothing else yet.</p> : (
          <ul className="divide-y divide-line">
            {later.slice(0, 4).map((s) => (
              <li key={s.key} className="py-2 flex justify-between">
                <span>{fullDate(s.plan, s.day)}</span>
                <span className="flex items-center gap-2">{shiftLabel[s.shift]} <ShiftMark shift={s.shift} /></span>
              </li>
            ))}
          </ul>
        )}
      </div>
    </section>
  );
}

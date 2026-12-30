import { daysAway, fullDate, shiftLabel, teamIds } from "../utils/utils";
import CalendarLink from "./CalendarLink";
import { Section } from "./ui";

const when = (days) => (days === 0 ? "Today" : days === 1 ? "Tomorrow" : `In ${days} days`);

const colleagues = ({ plan, day, shift }, doctorId) =>
  plan.teams.filter((t) => t.doctor !== doctorId && plan.roster.find((row) => row.date === day)[shift].includes(t.doctor));

export default function NextShifts({ shifts, doctorId }) {
  const [next, ...later] = shifts;
  if (!next) return <Section title="Your next shift"><p className="text-muted">You have no upcoming shifts on a published roster.</p></Section>;

  const others = colleagues(next, doctorId);
  const manyTeams = teamIds(next.plan.teams).length > 1;

  return (
    <section className="grid lg:grid-cols-2 gap-6">
      <div className="bg-brand text-white rounded-xl p-6">
        <h2 className="text-white/90">Your next shift</h2>
        <p className="text-3xl font-semibold mt-1">{shiftLabel[next.shift]} shift</p>
        <p className="text-xl mt-1">{fullDate(next.plan, next.day)}</p>
        <p className="mt-4 inline-block rounded-full bg-white/20 px-3 py-1 font-medium">{when(daysAway(next.plan, next.day))}</p>
        <p className="mt-4 text-white/90">
          {others.length ? `With ${others.map((t) => (manyTeams ? `${t.name} (${t.team_id})` : t.name)).join(", ")}` : "You are the only doctor on this shift."}
        </p>
      </div>
      <div className="bg-white border border-line rounded-xl p-6">
        <div className="flex items-center justify-between gap-2 mb-2">
          <h2 className="text-xl font-semibold">After that</h2>
          <CalendarLink />
        </div>
        {later.length === 0 ? <p className="text-muted">Nothing else yet.</p> : (
          <ul className="divide-y divide-line">
            {later.slice(0, 4).map((s) => (
              <li key={s.key} className="py-2 flex justify-between">
                <span>{fullDate(s.plan, s.day)}</span>
                <span className="text-muted">{shiftLabel[s.shift]}</span>
              </li>
            ))}
          </ul>
        )}
      </div>
    </section>
  );
}

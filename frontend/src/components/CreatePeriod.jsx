import { useState } from "react";
import { api } from "../api";
import { useFeedback } from "../feedback";
import { getLastDayOfMonth, isWholePeriod, planTitle, teamsBody } from "../utils/utils";
import RangeCalendar from "./RangeCalendar";
import TeamsEditor from "./TeamsEditor";
import { Button, Section } from "./ui";

// Half a month, or the rest of it, starting where the latest period ends.
// If that was long ago, starting from the next half month instead.
const suggestDates = (latest) => {
  const now = new Date();
  const [year, month] = [now.getFullYear(), now.getMonth()];
  const secondHalf = now.getDate() > 15;
  const following = latest && new Date(latest.year, latest.month - 1, latest.end_date + 1);
  const isRecent = following >= new Date(year, month, secondHalf ? 16 : 1);
  const from = isRecent ? following : new Date(year, secondHalf ? month + 1 : month, secondHalf ? 1 : 16);

  const start = { month: from.getMonth() + 1, year: from.getFullYear(), start_date: from.getDate() };
  const lastDay = getLastDayOfMonth(start.month, start.year);
  return (start.start_date < 15 ? [15, lastDay] : [lastDay]).map((end_date) => ({ ...start, end_date }));
};

export default function CreatePeriod({ latest, plans, previousTeams, previousDependents, doctors, onCreated }) {
  const { run } = useFeedback();
  const [suggestions] = useState(() => suggestDates(latest));
  const [dates, setDates] = useState(suggestions[0]);
  const [choosing, setChoosing] = useState(false); // dates from the calendar
  const [teams, setTeams] = useState(() => previousTeams || { "Team 1": [] });
  const [dependents, setDependents] = useState(() => previousDependents.map((doctor) => ({ doctor, dep_start: suggestions[0].start_date, dep_end: suggestions[0].end_date })));
  const members = Object.values(teams).flat();

  const changeDates = (next) => {
    // Keep chosen days if they still fit, otherwise cover the whole period
    const fits = (d) => !isWholePeriod(d, dates) && next.month === dates.month && next.year === dates.year
      && next.start_date <= d.dep_start && d.dep_end <= next.end_date;
    setDates(next);
    setDependents(dependents.map((d) => (fits(d) ? d : { ...d, dep_start: next.start_date, dep_end: next.end_date })));
  };

  const isTaken = (date) => plans.some((p) => (
    p.month === date.getMonth() + 1 && p.year === date.getFullYear() && p.start_date <= date.getDate() && date.getDate() <= p.end_date
  ));

  const create = () => api("plans/", {
    method: "POST",
    body: { ...dates, ...teamsBody(teams, dependents) },
  });
  const createOnly = () => run(create, { success: "The period was created as a draft. Generate its roster when you're ready.", done: onCreated });
  const createAndGenerate = () => run(async () => {
    const plan = await create();
    try {
      await api(`plans/${plan.roster_id}/generate/`, { method: "POST", body: { version: plan.version } });
      return plan;
    } catch (error) {
      return { ...plan, problem: error.message }; // the period exists, so still show it
    }
  }, {
    success: "The draft roster is ready to check.",
    warning: ({ problem }) => problem && `The period was created, but not its roster. ${problem}`,
    done: onCreated,
  });

  return (
    <Section title="New period" hint="It starts as a draft that only managers can see.">
      <div className="space-y-8">
        <div>
          <h3 className="font-semibold mb-2">Dates</h3>
          <div className="flex flex-wrap gap-2" role="group" aria-label="Dates">
            {suggestions.map((option) => {
              const chosen = !choosing && option.end_date === dates.end_date;
              return (
                <Button key={option.end_date} variant={chosen ? "primary" : "light"} aria-pressed={chosen} onClick={() => { setChoosing(false); changeDates(option); }}>
                  {planTitle(option)}
                </Button>
              );
            })}
            <Button variant={choosing ? "primary" : "light"} aria-pressed={choosing} onClick={() => setChoosing(true)}>
              Other dates
            </Button>
          </div>
          {choosing && (
            <div className="mt-4">
              <RangeCalendar
                start={dates} isDisabled={isTaken} selected={{ ...dates, from: dates.start_date, to: dates.end_date }}
                onChange={({ month, year, from, to }) => changeDates({ month, year, start_date: from, end_date: to })}
              />
              <p className="mt-1 text-sm text-muted">Greyed out days already have a period.</p>
            </div>
          )}
        </div>
        <div>
          <h3 className="font-semibold">Teams</h3>
          <p className="mb-3 text-sm text-muted">{previousTeams ? "The same as last time. Change anything that's different." : "Put each doctor on a team."}</p>
          <TeamsEditor teams={teams} dependents={dependents} period={dates} doctors={doctors} onTeams={setTeams} onDependents={setDependents} />
        </div>
        <div className="flex flex-wrap gap-2">
          <Button disabled={!members.length} onClick={createAndGenerate}>Create and generate roster</Button>
          <Button variant="quiet" disabled={!members.length} onClick={createOnly}>Create without a roster</Button>
        </div>
      </div>
    </Section>
  );
}

export const months = [
  "January", "February", "March", "April", "May", "June",
  "July", "August", "September", "October", "November", "December",
];

export const getLastDayOfMonth = (month, year) => new Date(year, month, 0).getDate();

export const range = (start, end) => Array.from({ length: Math.max(0, end - start + 1) }, (_, i) => start + i);

export const planTitle = (plan) =>
  `${plan.start_date} to ${plan.end_date} ${months[plan.month - 1]} ${plan.year}`;

export const dateOf = (plan, day) => new Date(plan.year, plan.month - 1, day);

export const dayName = (plan, day, style = "short") => dateOf(plan, day).toLocaleDateString("en-GB", { weekday: style });

export const fullDate = (plan, day) => `${dayName(plan, day, "long")}, ${day} ${months[plan.month - 1]}`;

export const formatTime = (value) => new Date(value).toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" });

export const isWeekend = (plan, day) => [0, 6].includes(dateOf(plan, day).getDay());

// Whole days from today: 0 is today, 1 tomorrow, negative in the past
export const daysAway = (plan, day) => Math.round((dateOf(plan, day) - new Date().setHours(0, 0, 0, 0)) / 86400000);

export const isToday = (plan, day) => daysAway(plan, day) === 0;

export const teamIds = (teams) => [...new Set(teams.map((t) => t.team_id))];

// `dependents` is [{ doctor, dep_start, dep_end }]: who needs a colleague alongside them, and when
export const isDependentOn = (dependents, doctor, day) =>
  dependents.some((d) => d.doctor === doctor && d.dep_start <= day && day <= d.dep_end);

export const isWholePeriod = (row, period) => row.dep_start === period.start_date && row.dep_end === period.end_date;

export const dependentLabel = (dependents, doctor, period) => {
  const row = dependents.find((d) => d.doctor === doctor);
  if (!row) return "";
  if (isWholePeriod(row, period)) return "dependent";
  return row.dep_start === row.dep_end ? `dependent on ${row.dep_start}` : `dependent ${row.dep_start} to ${row.dep_end}`;
};

export const SHIFTS = ["day", "night"];
export const shiftLabel = { day: "Day", night: "Night" };

export const swapShiftLabel = (plan, day, shift) => `${dayName(plan, day)} ${day} ${months[plan.month - 1].slice(0, 3)}, ${shiftLabel[shift].toLowerCase()}`;

// Shifts a doctor still has to work in a plan, soonest first
export const upcomingShifts = (plan, doctorId) =>
  plan.roster.filter((row) => daysAway(plan, row.date) >= 0).flatMap((row) =>
    SHIFTS.filter((shift) => row[shift].includes(doctorId)).map((shift) => ({
      plan, day: row.date, shift, key: `${plan.roster_id}-${row.date}-${shift}`,
      label: swapShiftLabel(plan, row.date, shift),
    })));

// What the server expects for { teamName: [doctorId] }, leaving out dependents who are on no team
export const teamsBody = (teams, dependents) => ({
  teams: Object.entries(teams).flatMap(([team_id, ids]) => ids.map((doctor) => ({ doctor, team_id }))),
  dependents: dependents.filter((d) => Object.values(teams).flat().includes(d.doctor)),
});

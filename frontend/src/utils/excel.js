import { months, SHIFTS, shiftLabel, teamIds } from "./utils";

export const downloadExcel = async (plan) => {
  const XLSX = await import("xlsx"); // large, so only loaded when needed
  const teams = teamIds(plan.teams);
  const names = (row, shift, teamId) =>
    plan.teams.filter((t) => t.team_id === teamId && row[shift].includes(t.doctor)).map((t) => t.name).join(", ");

  const sheet = XLSX.utils.aoa_to_sheet([
    ["Date", ...SHIFTS.flatMap((shift) => teams.map((_, i) => (i === 0 ? `${shiftLabel[shift]} Shift` : "")))],
    ["", ...SHIFTS.flatMap(() => teams)],
    ...plan.roster.map((row) => [row.date, ...SHIFTS.flatMap((shift) => teams.map((id) => names(row, shift, id)))]),
  ]);
  sheet["!merges"] = SHIFTS.map((_, i) => ({
    s: { r: 0, c: 1 + i * teams.length },
    e: { r: 0, c: (i + 1) * teams.length },
  }));
  const book = XLSX.utils.book_new();
  XLSX.utils.book_append_sheet(book, sheet, "Roster");
  XLSX.writeFile(book, `roster ${plan.start_date}-${plan.end_date} ${months[plan.month - 1]} ${plan.year}.xlsx`);
};

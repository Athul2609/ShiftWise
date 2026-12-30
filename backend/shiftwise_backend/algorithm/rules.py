"""
Shift rules, the per-doctor inputs they apply to, and the roster checker.

A roster is {day_of_month: {"day": [doctor_id, ...], "night": [doctor_id, ...]}}.
The generator and the checker both use the rules defined here.
"""
import calendar
import datetime
import math
from dataclasses import dataclass, field

SHIFTS = ("day", "night")


@dataclass(frozen=True)
class Rules:
    min_shifts_per_month: int = 17
    max_shifts_per_month: int = 19
    max_day_shifts_per_month: int = 10
    max_night_shifts_per_month: int = 10
    max_consecutive_days: int = 5
    max_consecutive_nights: int = 2
    max_consecutive_offs: int = 4
    max_saturdays_per_month: int = 2
    max_sundays_per_month: int = 2


@dataclass
class DoctorInput:
    """What the scheduler needs to know about a doctor before a period starts."""
    id: int
    name: str
    team: str
    # Totals so far this month, before this period
    month_day_shifts: int = 0
    month_night_shifts: int = 0
    month_saturdays: int = 0
    month_sundays: int = 0
    month_leaves: int = 0
    # Streaks running into the first day of this period
    consecutive_days: int = 0
    consecutive_nights: int = 0
    consecutive_offs: int = 0
    worked_last_night: bool = False
    # Nights and weekend days worked recently, compared with the team's average
    recent_nights: float = 0
    recent_weekends: float = 0
    # Within this period
    blocked: frozenset = field(default_factory=frozenset)  # approved off + leave dates
    period_leaves: int = 0  # approved leave only
    dependent: tuple = None  # (first_day, last_day) needing another doctor on shift


@dataclass(frozen=True)
class Period:
    year: int
    month: int
    start: int
    end: int

    @property
    def length(self):
        return self.end - self.start + 1

    @property
    def days(self):
        return range(self.start, self.end + 1)

    @property
    def ends_month(self):
        return self.end == calendar.monthrange(self.year, self.month)[1]

    def name(self, day):
        return f"{datetime.date(self.year, self.month, day):%a} {day} {calendar.month_name[self.month]}"

    def weekday(self, day):
        return datetime.date(self.year, self.month, day).weekday()

    def is_saturday(self, day):
        return self.weekday(day) == 5

    def is_sunday(self, day):
        return self.weekday(day) == 6

    def share(self, monthly_limit):
        """A monthly limit scaled down to the length of this period."""
        return math.ceil(monthly_limit / 30 * self.length)


def is_dependent(doctor, day):
    return doctor.dependent is not None and doctor.dependent[0] <= day <= doctor.dependent[1]


def minimum_shifts_missing(doctor, worked, period, rules):
    """
    How many more shifts the doctor needs to reach the minimum. The monthly
    minimum applies to the last period of a month, a pro-rata one otherwise.
    More than two leaves lower the minimum.
    """
    def reduction(leaves):
        return math.ceil(leaves / 2) - 1 if leaves > 2 else 0

    if period.ends_month:
        minimum = rules.min_shifts_per_month - reduction(doctor.month_leaves + doctor.period_leaves)
        worked += doctor.month_day_shifts + doctor.month_night_shifts
    else:
        minimum = period.share(rules.min_shifts_per_month) - reduction(doctor.period_leaves)
    return max(0, minimum - worked)


def check_roster(roster, doctors, period, rules):
    """
    Return a list of issues: {severity, code, message, doctor, date, shift, team}.

    Errors are uncovered shifts and broken limits. Warnings are things the
    generator itself may have to accept, such as extra weekends.
    """
    issues = []

    def add(severity, code, message, doctor=None, date=None, shift=None, team=None):
        issues.append({
            "severity": severity, "code": code, "message": message,
            "doctor": doctor, "date": date, "shift": shift, "team": team,
        })

    by_id = {doctor.id: doctor for doctor in doctors}
    teams = {}
    for doctor in doctors:
        teams.setdefault(doctor.team, []).append(doctor)

    # Coverage
    for day in period.days:
        for shift in SHIFTS:
            assigned = roster.get(day, {}).get(shift, [])
            for doctor_id in assigned:
                if doctor_id not in by_id:
                    add("error", "not_on_team", f"A doctor on the {shift} shift on {period.name(day)} is not on any team.",
                        doctor=doctor_id, date=day, shift=shift)
            for team, members in teams.items():
                working = [d for d in members if d.id in assigned]
                if not working:
                    add("error", "uncovered", f"Nobody from {team} is covering the {shift} shift on {period.name(day)}.",
                        date=day, shift=shift, team=team)
                elif all(is_dependent(d, day) for d in working):
                    add("warning", "only_dependents", f"Only dependent doctors from {team} are on the {shift} shift on {period.name(day)}.",
                        date=day, shift=shift, team=team)

    # Each doctor's limits
    for doctor in doctors:
        def flag(severity, code, message, day=None, shift=None):
            add(severity, code, f"{doctor.name} {message}", doctor=doctor.id, date=day, shift=shift, team=doctor.team)

        run_days, run_nights, run_offs = doctor.consecutive_days, doctor.consecutive_nights, doctor.consecutive_offs
        worked_previous = doctor.worked_last_night
        totals = {"day": 0, "night": 0}
        saturdays, sundays = doctor.month_saturdays, doctor.month_sundays

        for day in period.days:
            on = {shift: doctor.id in roster.get(day, {}).get(shift, []) for shift in SHIFTS}
            for shift in SHIFTS:
                if on[shift] and worked_previous:
                    flag("error", "back_to_back", f"works back-to-back shifts into the {shift} shift on {period.name(day)}.", day, shift)
                worked_previous = on[shift]
                totals[shift] += on[shift]

            if on["day"] or on["night"]:
                run_days, run_offs = run_days + 1, 0
                if run_days == rules.max_consecutive_days + 1:
                    flag("error", "consecutive_days", f"works more than {rules.max_consecutive_days} days in a row by {period.name(day)}.", day)
                if day in doctor.blocked:
                    flag("error", "blocked", f"has approved time off on {period.name(day)} but is working.", day)
                if period.is_saturday(day):
                    saturdays += 1
                    if saturdays > rules.max_saturdays_per_month:
                        flag("warning", "saturdays", f"works more than {rules.max_saturdays_per_month} Saturdays this month ({period.name(day)}).", day)
                if period.is_sunday(day):
                    sundays += 1
                    if sundays > rules.max_sundays_per_month:
                        flag("warning", "sundays", f"works more than {rules.max_sundays_per_month} Sundays this month ({period.name(day)}).", day)
            else:
                run_days = 0
                if day not in doctor.blocked:  # requested time off doesn't count towards the streak
                    run_offs += 1
                    if run_offs == rules.max_consecutive_offs + 1:
                        flag("warning", "consecutive_offs", f"has more than {rules.max_consecutive_offs} days off in a row by {period.name(day)}.", day)

            run_nights = run_nights + 1 if on["night"] else 0
            if run_nights == rules.max_consecutive_nights + 1:
                flag("error", "consecutive_nights", f"works more than {rules.max_consecutive_nights} nights in a row by {period.name(day)}.", day, "night")

        worked = totals["day"] + totals["night"]
        for label, before, during, limit in (
            ("shifts", doctor.month_day_shifts + doctor.month_night_shifts, worked, rules.max_shifts_per_month),
            ("day shifts", doctor.month_day_shifts, totals["day"], rules.max_day_shifts_per_month),
            ("night shifts", doctor.month_night_shifts, totals["night"], rules.max_night_shifts_per_month),
        ):
            if before + during > limit:
                flag("error", "month_limit", f"works {before + during} {label} this month (limit {limit}).")
            elif during > period.share(limit):
                flag("warning", "period_limit", f"works {during} {label} in this period (limit {period.share(limit)}).")

        missing = minimum_shifts_missing(doctor, worked, period, rules)
        if missing:
            flag("warning", "below_minimum", f"is {missing} shift{'s' if missing > 1 else ''} below the minimum.")

    issues.sort(key=lambda issue: (issue["severity"] != "error", issue["date"] or 0))
    return issues

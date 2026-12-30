"""
Roster generation.

`generate_roster` makes a quick roster here, then hands it to the solver to improve.

For the quick roster, each attempt fills every shift day by day, repairs shifts left empty by moving
doctors around, then adds extra shifts for doctors below their minimum. Every
placement goes through `Schedule.can_work`, so no step can break a hard limit.
Several attempts are made and the best one is kept.
"""
import logging
import random

from .rules import SHIFTS, is_dependent, minimum_shifts_missing

ATTEMPTS = 25

logger = logging.getLogger(__name__)


class Schedule:
    """The shifts given to each doctor so far, and whether they can take another."""

    def __init__(self, doctors, period, rules):
        self.doctors = doctors
        self.period = period
        self.rules = rules
        self.shifts = {doctor.id: {} for doctor in doctors}  # id -> {day: shift}

    def assign(self, doctor, day, shift):
        self.shifts[doctor.id][day] = shift

    def unassign(self, doctor, day):
        return self.shifts[doctor.id].pop(day)

    def working(self, team, day, shift):
        return [d for d in team if self.shifts[d.id].get(day) == shift]

    def count(self, doctor, shift):
        return sum(1 for s in self.shifts[doctor.id].values() if s == shift)

    def weekend_count(self, doctor, is_weekend_day):
        return sum(1 for day in self.shifts[doctor.id] if is_weekend_day(day))

    def _run_length(self, doctor, day, counts, carried):
        """Length of the unbroken run around `day`, if `day` itself were included."""
        mine, length = self.shifts[doctor.id], 1
        cursor = day + 1
        while cursor <= self.period.end and counts(mine.get(cursor)):
            length, cursor = length + 1, cursor + 1
        cursor = day - 1
        while cursor >= self.period.start and counts(mine.get(cursor)):
            length, cursor = length + 1, cursor - 1
        return length + carried if cursor < self.period.start else length

    def can_work(self, doctor, day, shift, relax_weekends=False):
        mine, period, rules = self.shifts[doctor.id], self.period, self.rules

        if day in mine or day in doctor.blocked:
            return False

        # No back-to-back shifts
        if shift == "day":
            previous_night = doctor.worked_last_night if day == period.start else mine.get(day - 1) == "night"
            if previous_night:
                return False
        elif mine.get(day + 1) == "day":
            return False

        # Totals for the month and this period's share of them
        days, nights = self.count(doctor, "day"), self.count(doctor, "night")
        month_days, month_nights = doctor.month_day_shifts, doctor.month_night_shifts
        limits = [(month_days + month_nights, days + nights, rules.max_shifts_per_month)]
        if shift == "day":
            limits.append((month_days, days, rules.max_day_shifts_per_month))
        else:
            limits.append((month_nights, nights, rules.max_night_shifts_per_month))
        for before, during, limit in limits:
            if before + during >= limit or during >= period.share(limit):
                return False

        # Streaks, looking both ways
        if self._run_length(doctor, day, bool, doctor.consecutive_days) > rules.max_consecutive_days:
            return False
        if shift == "night" and self._run_length(
            doctor, day, lambda s: s == "night", doctor.consecutive_nights
        ) > rules.max_consecutive_nights:
            return False

        if not relax_weekends:
            if period.is_saturday(day) and (
                doctor.month_saturdays + self.weekend_count(doctor, period.is_saturday) >= rules.max_saturdays_per_month
            ):
                return False
            if period.is_sunday(day) and (
                doctor.month_sundays + self.weekend_count(doctor, period.is_sunday) >= rules.max_sundays_per_month
            ):
                return False
        return True

    def days_off_before(self, doctor, day):
        """Consecutive unrequested days off leading up to `day`."""
        off = 0
        for cursor in range(day - 1, self.period.start - 1, -1):
            if cursor in self.shifts[doctor.id]:
                return off
            off += cursor not in doctor.blocked
        return off + doctor.consecutive_offs

    def as_roster(self):
        return {
            day: {shift: [d.id for d in self.working(self.doctors, day, shift)] for shift in SHIFTS}
            for day in self.period.days
        }


def _score(schedule, doctor, day, shift):
    """Higher means a better pick for this shift; favours whoever has worked least."""
    period = schedule.period
    days = doctor.month_day_shifts + schedule.count(doctor, "day")
    nights = doctor.month_night_shifts + schedule.count(doctor, "night")

    score = schedule.days_off_before(doctor, day) - (days + nights)
    score -= nights if shift == "night" else days
    if period.is_saturday(day):
        score -= doctor.month_saturdays + schedule.weekend_count(doctor, period.is_saturday)
    if period.is_sunday(day):
        score -= doctor.month_sundays + schedule.weekend_count(doctor, period.is_sunday)

    # Use doctors shortly before their time off, when they can't be used later
    if day + 1 in doctor.blocked:
        score += 3
    elif day + 2 in doctor.blocked or day + 3 in doctor.blocked:
        score += 1
    return score


def _fill_shifts(schedule, teams, rng, noise):
    max_offs = schedule.rules.max_consecutive_offs

    def pick(candidates, day, shift):
        return max(candidates, key=lambda d: _score(schedule, d, day, shift) + rng.uniform(0, noise))

    for day in schedule.period.days:
        for shift in SHIFTS:
            for team in teams:
                main = [d for d in team if not is_dependent(d, day)]
                chosen = [
                    d for d in main
                    if schedule.days_off_before(d, day) >= max_offs and schedule.can_work(d, day, shift, relax_weekends=True)
                ]
                if not chosen:
                    for relax_weekends in (False, True):
                        eligible = [d for d in main if schedule.can_work(d, day, shift, relax_weekends)]
                        if eligible:
                            chosen = [pick(eligible, day, shift)]
                            break
                for doctor in chosen:
                    schedule.assign(doctor, day, shift)

                # Dependent doctors work alongside someone else, never instead of them
                if chosen:
                    eligible = [d for d in team if is_dependent(d, day) and schedule.can_work(d, day, shift, relax_weekends=True)]
                    if eligible:
                        schedule.assign(pick(eligible, day, shift), day, shift)


def _covering(schedule, team, day, shift):
    return [d for d in schedule.working(team, day, shift) if not is_dependent(d, day)]


def _repair_empty_shifts(schedule, teams):
    """Cover empty shifts by freeing a doctor from a shift someone else can take."""
    for team in teams:
        for day in schedule.period.days:
            for shift in SHIFTS:
                if not _covering(schedule, team, day, shift):
                    _cover(schedule, team, day, shift)


def _cover(schedule, team, day, shift):
    candidates = [d for d in team if not is_dependent(d, day)]
    for doctor in candidates:
        if schedule.can_work(doctor, day, shift, relax_weekends=True):
            schedule.assign(doctor, day, shift)
            return

    for doctor in candidates:
        for other_day in list(schedule.shifts[doctor.id]):
            other_shift = schedule.unassign(doctor, other_day)
            if schedule.can_work(doctor, day, shift, relax_weekends=True):
                schedule.assign(doctor, day, shift)
                if _covering(schedule, team, other_day, other_shift):
                    return
                for replacement in team:
                    if (
                        replacement is not doctor
                        and not is_dependent(replacement, other_day)
                        and schedule.can_work(replacement, other_day, other_shift, relax_weekends=True)
                    ):
                        schedule.assign(replacement, other_day, other_shift)
                        return
                schedule.unassign(doctor, day)
            schedule.assign(doctor, other_day, other_shift)


def _missing(schedule, doctor):
    return minimum_shifts_missing(doctor, len(schedule.shifts[doctor.id]), schedule.period, schedule.rules)


def _top_up(schedule, teams, rng):
    """Give doctors below their minimum extra shifts, on the least-staffed shifts first."""
    for team in teams:
        for doctor in team:
            while _missing(schedule, doctor):
                options = [
                    (day, shift)
                    for day in schedule.period.days for shift in SHIFTS
                    if schedule.can_work(doctor, day, shift)
                    and (not is_dependent(doctor, day) or _covering(schedule, team, day, shift))
                ]
                if not options:
                    break
                day, shift = min(options, key=lambda o: (len(schedule.working(team, *o)), rng.random()))
                schedule.assign(doctor, day, shift)


def _penalty(schedule, teams):
    """Lower is better: uncovered shifts first, then missing minimums, then extra weekends."""
    period, rules = schedule.period, schedule.rules
    uncovered = sum(
        1 for team in teams for day in period.days for shift in SHIFTS
        if not _covering(schedule, team, day, shift)
    )
    missing = sum(_missing(schedule, d) for d in schedule.doctors)
    weekends = sum(
        max(0, d.month_saturdays + schedule.weekend_count(d, period.is_saturday) - rules.max_saturdays_per_month)
        + max(0, d.month_sundays + schedule.weekend_count(d, period.is_sunday) - rules.max_sundays_per_month)
        for d in schedule.doctors
    )
    return uncovered, missing, weekends


def generate_roster(doctors, period, rules, seed=0):
    """
    Build a roster. Shifts nobody can cover without breaking a hard limit are
    left empty; `check_roster` reports them.
    """
    roster = quick_roster(doctors, period, rules, seed)
    try:
        from .solver import improve_roster  # loaded on first use, as it needs a lot of memory
        return improve_roster(roster, doctors, period, rules, seed) or roster
    except ImportError:
        logger.warning('OR-Tools is not available, so rosters will be less balanced.')
        return roster


def quick_roster(doctors, period, rules, seed=0):
    grouped = {}
    for doctor in doctors:
        grouped.setdefault(doctor.team, []).append(doctor)
    teams = list(grouped.values())

    rng = random.Random(seed)
    best, best_penalty = None, None
    for attempt in range(ATTEMPTS):
        schedule = Schedule(doctors, period, rules)
        _fill_shifts(schedule, teams, rng, noise=0 if attempt == 0 else 3)
        _repair_empty_shifts(schedule, teams)
        _top_up(schedule, teams, rng)
        penalty = _penalty(schedule, teams)
        if best is None or penalty < best_penalty:
            best, best_penalty = schedule, penalty
        if best_penalty == (0, 0, 0):
            break
    return best.as_roster()

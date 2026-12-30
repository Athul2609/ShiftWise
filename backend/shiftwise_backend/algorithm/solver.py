"""
Finds the best roster with a constraint solver (OR-Tools CP-SAT).

Hard limits are constraints, so they can't be broken. Everything else is a cost,
weighted so that covering shifts always matters most:

    uncovered shifts > missing minimum shifts > extra weekends, long gaps
    > an uneven split of nights and weekends > stacking doctors on one shift

The roster from `scheduler` is the starting point, so the result is never worse.
"""
from ortools.sat.python import cp_model

from .rules import SHIFTS, is_dependent, minimum_shifts_missing

UNCOVERED, BELOW_MINIMUM, EXTRA_WEEKEND, LONG_GAP, UNEVEN, STACKED = 100_000, 2_000, 300, 200, 20, 6


def improve_roster(roster, doctors, period, rules, seed=0, seconds=8, workers=4):
    """Return the best roster found within the time limit, or None if there isn't one."""
    model = cp_model.CpModel()
    days = list(period.days)
    teams = {}
    for doctor in doctors:
        teams.setdefault(doctor.team, []).append(doctor)

    works = {
        (doctor.id, day, shift): model.new_bool_var("")
        for doctor in doctors for day in days for shift in SHIFTS
    }
    costs = []

    def add_cost(weight, amount, limit):
        """Charge `weight` for each unit `amount` is above zero."""
        excess = model.new_int_var(0, max(0, limit), "")
        model.add(excess >= amount)
        costs.append(weight * excess)

    for doctor in doctors:
        on = {(day, shift): works[doctor.id, day, shift] for day in days for shift in SHIFTS}
        working = {day: on[day, "day"] + on[day, "night"] for day in days}
        nights = {day: on[day, "night"] for day in days}

        for day in days:
            model.add(working[day] <= (0 if day in doctor.blocked else 1))
            if day > period.start:
                model.add(on[day, "day"] + on[day - 1, "night"] <= 1)
        if doctor.worked_last_night:
            model.add(on[period.start, "day"] == 0)

        # Totals
        day_total, night_total = sum(on[d, "day"] for d in days), sum(nights.values())
        for before, total, limit in (
            (doctor.month_day_shifts + doctor.month_night_shifts, day_total + night_total, rules.max_shifts_per_month),
            (doctor.month_day_shifts, day_total, rules.max_day_shifts_per_month),
            (doctor.month_night_shifts, night_total, rules.max_night_shifts_per_month),
        ):
            model.add(total <= max(0, min(limit - before, period.share(limit))))

        # Streaks, including the one carried in from the previous period
        for daily, limit, carried in (
            (working, rules.max_consecutive_days, doctor.consecutive_days),
            (nights, rules.max_consecutive_nights, doctor.consecutive_nights),
        ):
            for i in range(len(days) - limit):
                model.add(sum(daily[d] for d in days[i:i + limit + 1]) <= limit)
            if carried:
                left = max(0, limit - carried)
                if left < len(days):
                    model.add(sum(daily[d] for d in days[:left + 1]) <= left)

        # Softer goals
        minimum = minimum_shifts_missing(doctor, 0, period, rules)
        add_cost(BELOW_MINIMUM, minimum - day_total - night_total, minimum)
        for before, is_weekend_day, limit in (
            (doctor.month_saturdays, period.is_saturday, rules.max_saturdays_per_month),
            (doctor.month_sundays, period.is_sunday, rules.max_sundays_per_month),
        ):
            weekend = [working[d] for d in days if is_weekend_day(d)]
            add_cost(EXTRA_WEEKEND, sum(weekend) - max(0, limit - before), len(weekend))
        free = [d for d in days if d not in doctor.blocked]  # requested days don't count as a gap
        limit = rules.max_consecutive_offs
        for i in range(len(free) - limit):
            add_cost(LONG_GAP, 1 - sum(working[d] for d in free[i:i + limit + 1]), 1)
        left = max(0, limit - doctor.consecutive_offs)
        if doctor.consecutive_offs and left < len(free):
            add_cost(LONG_GAP, 1 - sum(working[d] for d in free[:left + 1]), 1)

    for members in teams.values():
        for day in days:
            full = [d for d in members if not is_dependent(d, day)]
            dependents = [d for d in members if is_dependent(d, day)]
            for shift in SHIFTS:
                covering = sum(works[d.id, day, shift] for d in full)
                add_cost(UNCOVERED, 1 - covering, 1)
                for d in dependents:
                    model.add(works[d.id, day, shift] <= covering)
                # Each further doctor on a shift costs more, which spreads the extra ones out
                staff = covering + sum(works[d.id, day, shift] for d in dependents)
                for spare in range(1, len(members)):
                    add_cost(STACKED, staff - spare, len(members))

        # Share nights and weekends out evenly, making up for recent months
        weekend_days = [d for d in days if period.is_saturday(d) or period.is_sunday(d)]
        for owed, total in (
            (lambda d: d.recent_nights, lambda d: sum(works[d.id, day, "night"] for day in days)),
            (lambda d: d.recent_weekends, lambda d: sum(works[d.id, day, s] for day in weekend_days for s in SHIFTS)),
        ):
            low, high = model.new_int_var(-50, 50, ""), model.new_int_var(-50, 50, "")
            for d in members:
                # Someone away for much of the period shouldn't be loaded up when they return
                if len(d.blocked) * 3 <= len(days):
                    model.add(total(d) + round(owed(d)) >= low)
                    model.add(total(d) + round(owed(d)) <= high)
            model.add(high >= low)
            costs.append(UNEVEN * (high - low))

    model.minimize(sum(costs))
    for (doctor_id, day, shift), variable in works.items():
        model.add_hint(variable, doctor_id in roster[day][shift])

    solved = (cp_model.OPTIMAL, cp_model.FEASIBLE)

    # Work out the cost of the starting roster. Running out of time can leave the
    # solver with something worse, and then the starting roster is kept.
    start = cp_model.CpSolver()
    start.parameters.fix_variables_to_their_hinted_value = True
    start.parameters.num_workers = 1
    start.parameters.max_time_in_seconds = seconds
    has_start = start.solve(model) in solved
    if has_start:
        values = [start.value(model.get_int_var_from_proto_index(i)) for i in range(len(model.proto.variables))]
        model.clear_hints()
        for i, value in enumerate(values):
            model.add_hint(model.get_int_var_from_proto_index(i), value)

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = seconds
    solver.parameters.num_workers = workers
    solver.parameters.random_seed = seed % 2**31
    # Close enough to the best possible to stop
    solver.parameters.absolute_gap_limit = STACKED - 1
    if solver.solve(model) not in solved or (has_start and solver.objective_value >= start.objective_value):
        return roster if has_start else None
    return {
        day: {shift: [d.id for d in doctors if solver.value(works[d.id, day, shift])] for shift in SHIFTS}
        for day in days
    }

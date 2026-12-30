"""Roster operations. Shift and leave history is always calculated from saved rosters."""
import datetime

from django.utils import timezone
from rest_framework.exceptions import APIException, ValidationError

from algorithm.rules import SHIFTS, DoctorInput, Period, check_roster, is_dependent
from algorithm.scheduler import generate_roster

from .models import AlgoPlan, Dependents, Doctor, OffRequest, Roster, RosterChange, SchedulingRules, Team
from .notifications import notify


BALANCE_WINDOW = datetime.timedelta(days=92)


class PlanChanged(APIException):
    status_code = 409
    default_detail = 'Someone else has changed this period since you opened it. Cancel your changes to load the latest version.'


class RosterHasErrors(APIException):
    """Raised instead of saving a roster that breaks rules, unless the manager forces it."""
    status_code = 409

    def __init__(self, issues):
        super().__init__({'detail': 'This roster breaks some rules.', 'issues': issues})


def period_of(plan):
    return Period(plan.year, plan.month, plan.start_date, plan.end_date)


def read_roster(plan):
    return {
        row.date: {'day': list(row.day_shift_doctors), 'night': list(row.night_shift_doctors)}
        for row in Roster.objects.filter(roster_id=plan)
    }


def approved_requests(plan):
    return OffRequest.objects.filter(
        year=plan.year, month=plan.month, date__range=(plan.start_date, plan.end_date), status=OffRequest.APPROVED,
    )


class _GeneratedPlan:
    """An earlier plan with everything needed to work out each doctor's history."""

    def __init__(self, plan, roster):
        self.plan = plan
        self.roster = roster
        self.period = period_of(plan)
        self.members = dict(Team.objects.filter(roster_id=plan).values_list('doctor_id', 'team_id'))
        self.blocked, self.leaves = {}, {}
        for request in approved_requests(plan):
            self.blocked.setdefault(request.doctor_id, set()).add(request.date)
            if request.type == 'leave':
                self.leaves[request.doctor_id] = self.leaves.get(request.doctor_id, 0) + 1

    def shifts(self, doctor_id, day):
        return {shift for shift in SHIFTS if doctor_id in self.roster.get(day, {}).get(shift, [])}


def _earlier_generated_plans(plan):
    """Generated plans before this one, newest first."""
    plans = [p for p in AlgoPlan.objects.all() if p.sort_key < plan.sort_key]
    generated = [(p, read_roster(p)) for p in sorted(plans, key=lambda p: p.sort_key, reverse=True)[:12]]
    return [_GeneratedPlan(p, roster) for p, roster in generated if roster]


def _month_totals(doctor, plan, earlier):
    totals = dict.fromkeys(('month_day_shifts', 'month_night_shifts', 'month_saturdays', 'month_sundays', 'month_leaves'), 0)
    for past in earlier:
        if (past.plan.year, past.plan.month) != (plan.year, plan.month):
            continue
        if doctor.pk not in past.members:
            totals['month_leaves'] += past.period.length  # away for the whole period
            continue
        totals['month_leaves'] += past.leaves.get(doctor.pk, 0)
        for day in past.period.days:
            shifts = past.shifts(doctor.pk, day)
            totals['month_day_shifts'] += 'day' in shifts
            totals['month_night_shifts'] += 'night' in shifts
            if shifts:
                totals['month_saturdays'] += past.period.is_saturday(day)
                totals['month_sundays'] += past.period.is_sunday(day)
    return totals


def _streaks(doctor, plan, earlier):
    """Consecutive days, nights and days off running into the first day of the plan."""
    if not any(doctor.pk in past.members for past in earlier):
        return {
            'consecutive_days': doctor.no_of_consecutive_working_days,
            'consecutive_nights': doctor.no_of_consecutive_night_shifts,
            'consecutive_offs': doctor.no_of_consecutive_offs,
            'worked_last_night': doctor.worked_last_shift,
        }

    history = []  # (shifts, requested off), newest day first, with no gaps
    next_start = plan.date(plan.start_date)
    for past in earlier:
        if past.plan.date(past.plan.end_date) != next_start - datetime.timedelta(days=1) or doctor.pk not in past.members:
            break
        blocked = past.blocked.get(doctor.pk, ())
        history += [(past.shifts(doctor.pk, day), day in blocked) for day in reversed(past.period.days)]
        next_start = past.plan.date(past.plan.start_date)

    def run(matches):
        length = 0
        for shifts, _ in history:
            if not matches(shifts):
                break
            length += 1
        return length

    offs = run(lambda shifts: not shifts)
    return {
        'consecutive_days': run(bool),
        'consecutive_nights': run(lambda shifts: 'night' in shifts),
        'consecutive_offs': sum(1 for _, requested in history[:offs] if not requested),
        'worked_last_night': bool(history) and 'night' in history[0][0],
    }


def _work_counts(roster, period, doctor_id):
    worked = [(day, shift) for day in period.days for shift in SHIFTS if doctor_id in roster.get(day, {}).get(shift, [])]
    return {
        'shifts': len(worked),
        'nights': sum(1 for _, shift in worked if shift == 'night'),
        'weekends': len({day for day, _ in worked if period.is_saturday(day) or period.is_sunday(day)}),
    }


def _recent_balance(doctor, plan, earlier):
    """
    How many more (or fewer) nights and weekend days a doctor has worked than
    their team's average over the last three months. Periods they weren't in, or
    were mostly away for, are left out so nobody has to make up for time off.
    """
    since = plan.date(plan.start_date) - BALANCE_WINDOW
    balance = {'nights': 0, 'weekends': 0}
    for past in earlier:
        if past.plan.date(past.plan.end_date) < since:
            continue
        present = [i for i in past.members if len(past.blocked.get(i, ())) * 3 <= past.period.length]
        if doctor.pk not in present:
            continue
        team = [i for i in present if past.members[i] == past.members[doctor.pk]]
        counts = {i: _work_counts(past.roster, past.period, i) for i in team}
        for kind in balance:
            balance[kind] += counts[doctor.pk][kind] - sum(c[kind] for c in counts.values()) / len(team)
    # Limited, so a big difference is evened out over several rosters
    return {f'recent_{kind}': max(-5, min(5, round(value, 1))) for kind, value in balance.items()}


def doctor_inputs(plan):
    earlier = _earlier_generated_plans(plan)
    blocked, leaves = {}, {}
    for request in approved_requests(plan):
        blocked.setdefault(request.doctor_id, set()).add(request.date)
        if request.type == 'leave':
            leaves[request.doctor_id] = leaves.get(request.doctor_id, 0) + 1
    dependents = {d.doctor_id: (d.dep_start, d.dep_end) for d in Dependents.objects.filter(roster_id=plan)}

    return [
        DoctorInput(
            id=member.doctor_id, name=member.doctor.name, team=member.team_id,
            blocked=frozenset(blocked.get(member.doctor_id, ())),
            period_leaves=leaves.get(member.doctor_id, 0),
            dependent=dependents.get(member.doctor_id),
            **_month_totals(member.doctor, plan, earlier),
            **_streaks(member.doctor, plan, earlier),
            **_recent_balance(member.doctor, plan, earlier),
        )
        for member in Team.objects.filter(roster_id=plan).select_related('doctor').order_by('team_id', 'doctor_id')
    ]


def find_issues(plan, roster):
    return check_roster(roster, doctor_inputs(plan), period_of(plan), SchedulingRules.load().as_rules())


def require_valid(plan, roster, force):
    issues = find_issues(plan, roster)
    if not force and any(issue['severity'] == 'error' for issue in issues):
        raise RosterHasErrors(issues)


def parse_roster(plan, data):
    """Turn {"1": {"day": [ids], "night": [ids]}} from a request into a roster, or raise."""
    try:
        roster = {
            int(day): {shift: list(dict.fromkeys(int(i) for i in shifts.get(shift, []))) for shift in SHIFTS}
            for day, shifts in data.items()
        }
    except (AttributeError, TypeError, ValueError):
        raise ValidationError({'detail': 'The roster is not in the expected format.'})
    if set(roster) != set(period_of(plan).days):
        raise ValidationError({'detail': 'The roster must cover every day of the period.'})
    members = set(Team.objects.filter(roster_id=plan).values_list('doctor_id', flat=True))
    if any(i not in members for shifts in roster.values() for ids in shifts.values() for i in ids):
        raise ValidationError({'detail': 'The roster includes a doctor who is not on a team for this period.'})
    return roster


def save_roster(plan, roster, actor, action):
    """Replace a plan's roster, record the change, and tell affected doctors if it is published."""
    before = read_roster(plan)
    details, affected = [], set()
    ids = {i for r in (before, roster) for shifts in r.values() for shift in SHIFTS for i in shifts.get(shift, [])}
    doctors = Doctor.objects.in_bulk(ids)
    for day in sorted(roster):
        for shift in SHIFTS:
            old, new = set(before.get(day, {}).get(shift, [])), set(roster[day][shift])
            if before and old != new:
                names = [f'+{doctors[i].name}' for i in sorted(new - old) if i in doctors]
                names += [f'-{doctors[i].name}' for i in sorted(old - new) if i in doctors]
                details.append(f'{day} {shift}: ' + ', '.join(names))
                affected |= old ^ new
    if before and not details:
        return

    Roster.objects.filter(roster_id=plan).delete()
    Roster.objects.bulk_create(
        Roster(roster_id=plan, date=day, day_shift_doctors=shifts['day'], night_shift_doctors=shifts['night'])
        for day, shifts in sorted(roster.items())
    )
    RosterChange.objects.create(plan=plan, actor=actor, action=action, details=details, roster=roster)
    if plan.is_published:
        notify([doctors[i] for i in affected if i in doctors], f'Your shifts for {plan} have changed. {action}.')


def generate(plan, actor):
    doctors = doctor_inputs(plan)
    if not doctors:
        raise ValidationError({'detail': 'Add at least one doctor to a team first.'})
    # A new seed each time, so regenerating gives a different option
    seed = plan.pk * 1000 + plan.changes.count()
    roster = generate_roster(doctors, period_of(plan), SchedulingRules.load().as_rules(), seed=seed)
    save_roster(plan, roster, actor, 'Roster generated')


def set_teams(plan, assignments, actor, dependents=None, force=False):
    """
    Replace a plan's teams, and its dependents unless they are None. Doctors who
    are dropped also come off the roster.
    """
    known_errors = _error_keys(find_issues(plan, read_roster(plan))) if plan.is_published else set()
    kept = {a['doctor'].pk for a in assignments}
    Team.objects.filter(roster_id=plan).delete()
    Team.objects.bulk_create(Team(roster_id=plan, doctor=a['doctor'], team_id=a['team_id']) for a in assignments)
    if dependents is None:
        Dependents.objects.filter(roster_id=plan).exclude(doctor_id__in=kept).delete()
    else:
        Dependents.objects.filter(roster_id=plan).delete()
        Dependents.objects.bulk_create(Dependents(roster_id=plan, **row) for row in dependents)
    roster = read_roster(plan)
    if roster:
        trimmed = {
            day: {shift: [i for i in shifts[shift] if i in kept] for shift in SHIFTS} for day, shifts in roster.items()
        }
        if plan.is_published and not force:
            _refuse_new_errors(plan, trimmed, known_errors)
        save_roster(plan, trimmed, actor, 'Teams changed')


def swapped_roster(swap):
    """The plan's roster with the swap applied, or a ValidationError if it no longer fits."""
    roster = read_roster(swap.plan)

    def move(day, shift, leaving, joining):
        ids = roster.get(day, {}).get(shift, [])
        if leaving.pk not in ids:
            raise ValidationError({'detail': f'{leaving.name} is no longer on the {shift} shift on {period_of(swap.plan).name(day)}.'})
        if joining.pk in ids:
            raise ValidationError({'detail': f'{joining.name} is already on the {shift} shift on {period_of(swap.plan).name(day)}.'})
        ids[ids.index(leaving.pk)] = joining.pk

    teams = dict(Team.objects.filter(roster_id=swap.plan, doctor__in=[swap.requester, swap.target]).values_list('doctor_id', 'team_id'))
    if len(teams) != 2 or len(set(teams.values())) != 1:
        raise ValidationError({'detail': 'Both doctors must be on the same team for this period.'})
    move(swap.requester_date, swap.requester_shift, swap.requester, swap.target)
    if swap.target_date:
        move(swap.target_date, swap.target_shift, swap.target, swap.requester)
    return roster


def _error_keys(issues):
    return {(i['code'], i['doctor'], i['date'], i['shift'], i['team']) for i in issues if i['severity'] == 'error'}


def _refuse_new_errors(plan, roster, known_errors):
    new = [i for i in find_issues(plan, roster) if _error_keys([i]) - known_errors]
    if new:
        raise RosterHasErrors(new)


def approve_swap(swap, roster, actor, force):
    if not force:
        _refuse_new_errors(swap.plan, roster, _error_keys(find_issues(swap.plan, read_roster(swap.plan))))
    save_roster(swap.plan, roster, actor, f'Swap between {swap.requester.name} and {swap.target.name}')


def find_swaps(plan, requester, day, shift, today):
    """
    Teammates who could take the requester's shift without breaking a rule, and
    which of their shifts the requester could take in return.
    """
    roster, doctors = read_roster(plan), doctor_inputs(plan)
    period, rules = period_of(plan), SchedulingRules.load().as_rules()
    team = {d.id: d.team for d in doctors}
    if requester.pk not in roster.get(day, {}).get(shift, []):
        raise ValidationError({'detail': 'You are not on that shift.'})
    known_errors = _error_keys(check_roster(roster, doctors, period, rules))

    def works(*moves):
        """Whether these (day, shift, leaving, joining) moves fit together and break nothing new."""
        changed = {d: {s: list(ids) for s, ids in shifts.items()} for d, shifts in roster.items()}
        for on, which, leaving, joining in moves:
            ids = changed[on][which]
            if joining in ids:
                return False
            ids[ids.index(leaving)] = joining
        return not _error_keys(check_roster(changed, doctors, period, rules)) - known_errors

    options = []
    for colleague in doctors:
        if colleague.id == requester.pk or colleague.team != team[requester.pk]:
            continue
        give = (day, shift, requester.pk, colleague.id)
        returns = [
            {'date': other_day, 'shift': other_shift}
            for other_day, shifts in sorted(roster.items()) if plan.date(other_day) >= today
            for other_shift in SHIFTS
            if colleague.id in shifts[other_shift] and (other_day, other_shift) != (day, shift)
            and works(give, (other_day, other_shift, colleague.id, requester.pk))
        ]
        can_cover = works(give)
        if can_cover or returns:
            options.append({'doctor': colleague.id, 'name': colleague.name, 'can_cover': can_cover, 'returns': returns})
    return sorted(options, key=lambda option: option['name'])


def time_off_effects(requests):
    """
    What approving each request would mean for the team that day, as
    {request id: [{severity, message}]}. Severity is error, warning or info.
    """
    plans = list(AlgoPlan.objects.all())
    details = {}

    def plan_info(plan):
        if plan.pk not in details:
            members = Team.objects.filter(roster_id=plan).select_related('doctor')
            dependents = Dependents.objects.filter(roster_id=plan)
            details[plan.pk] = (
                {m.doctor_id: (m.team_id, m.doctor.name) for m in members}, read_roster(plan),
                {d.doctor_id: (d.dep_start, d.dep_end) for d in dependents},
            )
        return details[plan.pk]

    effects = {}
    for request in requests:
        covering = next((
            p for p in plans
            if (p.year, p.month) == (request.year, request.month) and p.start_date <= request.date <= p.end_date
        ), None)
        plan = covering or (plans[-1] if plans else None)  # the latest teams, if that period doesn't exist yet
        members, roster, dependents = plan_info(plan) if plan else ({}, {}, {})
        if request.doctor_id not in members:
            effects[request.pk] = []
            continue
        team = members[request.doctor_id][0]
        teammates = {pk: name for pk, (team_id, name) in members.items() if team_id == team and pk != request.doctor_id}

        found = []
        shifts = roster.get(request.date, {}) if covering else {}
        for shift in SHIFTS:
            ids = shifts.get(shift, [])
            if request.doctor_id not in ids:
                continue
            left = [pk for pk in teammates if pk in ids]
            independent = [
                pk for pk in left if not (pk in dependents and dependents[pk][0] <= request.date <= dependents[pk][1])
            ]
            if not left:
                found.append({'severity': 'error', 'message': f'They are the only one from {team} on the {shift} shift that day.'})
            elif not independent:
                found.append({'severity': 'warning', 'message': f'Only dependent doctors from {team} would be left on the {shift} shift that day.'})
            else:
                names = ', '.join(teammates[pk] for pk in left)
                found.append({'severity': 'warning', 'message': f'They are on the {shift} shift that day, with {names}.'})

        others = OffRequest.objects.filter(
            year=request.year, month=request.month, date=request.date, doctor_id__in=teammates,
        ).exclude(status=OffRequest.REJECTED).order_by('doctor__name')
        if others:
            names = ', '.join(teammates[o.doctor_id] + ('' if o.status == OffRequest.APPROVED else ' (not approved yet)') for o in others)
            found.append({'severity': 'info', 'message': f'Also off from {team}: {names}.'})
        else:
            found.append({'severity': 'info', 'message': f'Nobody else from {team} has asked for that day.'})
        effects[request.pk] = found
    return effects


def find_cover(plan, roster, day, shift, team):
    """
    Everyone on the team who isn't already on the shift, best choice first, with
    the rules each would break by taking it.
    """
    period, rules = period_of(plan), SchedulingRules.load().as_rules()
    options = []
    doctors = doctor_inputs(plan)
    accompanied = any(d.team == team and d.id in roster[day][shift] and not is_dependent(d, day) for d in doctors)
    for doctor in doctors:
        if doctor.team != team or doctor.id in roster[day][shift]:
            continue

        def problems(roster):
            # The doctor on their own, leaving out what depends on colleagues or having too little work
            return [
                i for i in check_roster(roster, [doctor], period, rules)
                if i['doctor'] == doctor.id and i['code'] not in ('below_minimum', 'not_on_team', 'consecutive_offs')
            ]

        before = {i['message'] for i in problems(roster)}
        added = {**roster, day: {**roster[day], shift: [*roster[day][shift], doctor.id]}}
        new = [i for i in problems(added) if i['message'] not in before]
        dependent = is_dependent(doctor, day)
        if dependent and not accompanied:
            new.append({'severity': 'warning', 'message': f'{doctor.name} is dependent and would have nobody from {team} to work alongside.'})
        counts = _work_counts(roster, period, doctor.id)
        options.append({
            'doctor': doctor.id, 'name': doctor.name, 'dependent': dependent, **counts,
            'problems': [{'severity': i['severity'], 'message': i['message']} for i in new],
            '_rank': (
                sum(i['severity'] == 'error' for i in new), len(new),
                counts['nights'] + doctor.recent_nights if shift == 'night' else 0, counts['shifts'],
            ),
        })
    options.sort(key=lambda option: option.pop('_rank'))
    return options


def shift_balance(plan, roster):
    """Shifts, nights and weekend days per doctor, for managers to see how fair a roster is."""
    period = period_of(plan)
    return [
        {
            'doctor': d.id, 'name': d.name, 'team': d.team, **_work_counts(roster, period, d.id),
            'recent_nights': d.recent_nights, 'recent_weekends': d.recent_weekends,
        }
        for d in doctor_inputs(plan)
    ]


def calendar_for(doctor, today):
    """
    A doctor's published shifts from the last two months onwards, as an iCalendar
    file. Shifts are all-day events, since the app doesn't know their hours.
    """
    stamp = timezone.now().astimezone(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    lines = [
        'BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//ShiftWise//Shifts//EN', 'METHOD:PUBLISH',
        'X-WR-CALNAME:ShiftWise shifts', 'REFRESH-INTERVAL;VALUE=DURATION:PT1H', 'X-PUBLISHED-TTL:PT1H',
    ]
    since = today - datetime.timedelta(days=60)
    for row in Roster.objects.filter(roster_id__status=AlgoPlan.PUBLISHED).select_related('roster_id').order_by('id'):
        date = row.roster_id.date(row.date)
        if date < since:
            continue
        for shift, ids in (('day', row.day_shift_doctors), ('night', row.night_shift_doctors)):
            if doctor.pk in ids:
                lines += [
                    'BEGIN:VEVENT', f'UID:{date:%Y%m%d}-{shift}-{doctor.pk}@shiftwise', f'DTSTAMP:{stamp}',
                    f'DTSTART;VALUE=DATE:{date:%Y%m%d}', f'DTEND;VALUE=DATE:{date + datetime.timedelta(days=1):%Y%m%d}',
                    f'SUMMARY:{shift.capitalize()} shift', 'TRANSP:TRANSPARENT', 'END:VEVENT',
                ]
    return '\r\n'.join([*lines, 'END:VCALENDAR', ''])

import random
from unittest import TestCase
from unittest.mock import patch

from algorithm.rules import DoctorInput, Period, Rules, check_roster
from algorithm.scheduler import generate_roster, quick_roster
from algorithm.solver import improve_roster

RULES = Rules()
PERIOD = Period(2025, 6, 1, 15)


def team(size, name='T1', **kwargs):
    return [DoctorInput(id=i, name=f'Dr. {i}', team=name, **kwargs) for i in range(1, size + 1)]


def empty_roster(period=PERIOD):
    return {day: {'day': [], 'night': []} for day in period.days}


class GeneratorTests(TestCase):
    def test_generated_rosters_never_break_a_limit(self):
        """Random teams, time off and history: the only error allowed is an uncovered shift."""
        for seed in range(40):
            rng = random.Random(seed)
            period = Period(2025, 6, *rng.choice([(1, 15), (16, 30), (1, 30)]))
            doctors = []
            for number in range(rng.randint(4, 8) * 2):
                worked_last_night = rng.random() < 0.3
                doctors.append(DoctorInput(
                    id=number, name=f'Dr. {number}', team=f'T{number % 2}',
                    blocked=frozenset(rng.sample(period.days, rng.randint(0, 4))),
                    consecutive_days=rng.randint(int(worked_last_night), 5),
                    consecutive_nights=int(worked_last_night), worked_last_night=worked_last_night,
                    dependent=(period.start, period.start + 5) if number == 0 and seed % 3 == 0 else None,
                ))
            quick = quick_roster(doctors, period, RULES, seed)
            best = improve_roster(quick, doctors, period, RULES, seed, seconds=0.5) or quick
            gaps = []
            for roster in (quick, best):
                codes = [i['code'] for i in check_roster(roster, doctors, period, RULES) if i['severity'] == 'error']
                self.assertLessEqual(set(codes), {'uncovered'}, f'seed {seed}')
                gaps.append(len(codes))
            self.assertLessEqual(gaps[1], gaps[0], f'seed {seed}')

    def test_normal_team_is_fully_covered(self):
        doctors = team(5)
        issues = check_roster(generate_roster(doctors, PERIOD, RULES), doctors, PERIOD, RULES)
        self.assertEqual([i for i in issues if i['severity'] == 'error'], [])

    def test_nights_and_weekends_even_out_over_time(self):
        doctors = team(6)
        doctors[0].recent_nights, doctors[0].recent_weekends = 2, 1
        roster = generate_roster(doctors, PERIOD, RULES)
        nights = [sum(d.id in shifts['night'] for shifts in roster.values()) for d in doctors]
        self.assertLess(nights[0], min(nights[1:]))
        self.assertLessEqual(max(nights[1:]) - min(nights[1:]), 1)

    def test_running_out_of_time_never_makes_a_roster_worse(self):
        doctors = team(8) + [DoctorInput(id=i, name=str(i), team='T2') for i in range(20, 28)]
        period = Period(2025, 6, 1, 30)
        quick = quick_roster(doctors, period, RULES)
        for seconds in (0.01, 0.05, 0.1, 0.2):
            best = improve_roster(quick, doctors, period, RULES, seconds=seconds, workers=1) or quick
            before, after = (len(check_roster(r, doctors, period, RULES)) for r in (quick, best))
            self.assertLessEqual(after, before)

    def test_works_without_the_solver(self):
        doctors = team(5)
        with patch.dict('sys.modules', {'algorithm.solver': None}), self.assertLogs('algorithm.scheduler', 'WARNING'):
            roster = generate_roster(doctors, PERIOD, RULES)
        self.assertEqual(roster, quick_roster(doctors, PERIOD, RULES))

    def test_custom_rules_are_respected(self):
        rules = Rules(max_consecutive_nights=1, max_consecutive_days=3)
        doctors = team(6)
        issues = check_roster(generate_roster(doctors, PERIOD, rules), doctors, PERIOD, rules)
        self.assertEqual([i for i in issues if i['severity'] == 'error'], [])

    def test_too_small_a_team_leaves_reported_gaps(self):
        doctors = team(1)
        issues = check_roster(generate_roster(doctors, PERIOD, RULES), doctors, PERIOD, RULES)
        self.assertEqual({i['code'] for i in issues if i['severity'] == 'error'}, {'uncovered'})


class CheckerTests(TestCase):
    def codes(self, shifts, doctor=None):
        """Issue codes for one doctor working the given {day: shift or shifts}."""
        doctor = doctor or team(1)[0]
        roster = empty_roster()
        for day, names in shifts.items():
            for shift in ([names] if isinstance(names, str) else names):
                roster[day][shift].append(doctor.id)
        return {i['code'] for i in check_roster(roster, [doctor], PERIOD, RULES)}

    def test_back_to_back(self):
        self.assertIn('back_to_back', self.codes({3: 'night', 4: 'day'}))
        self.assertIn('back_to_back', self.codes({3: ['day', 'night']}))
        self.assertIn('back_to_back', self.codes({1: 'day'}, team(1, worked_last_night=True)[0]))
        self.assertNotIn('back_to_back', self.codes({3: 'day', 4: 'night'}))

    def test_streaks_include_the_previous_period(self):
        three_days = {1: 'day', 2: 'day', 3: 'day'}
        self.assertNotIn('consecutive_days', self.codes(three_days, team(1, consecutive_days=2)[0]))
        self.assertIn('consecutive_days', self.codes(three_days, team(1, consecutive_days=3)[0]))
        self.assertIn('consecutive_nights', self.codes({1: 'night', 2: 'night'}, team(1, consecutive_nights=1)[0]))

    def test_time_off_and_month_limits(self):
        self.assertIn('blocked', self.codes({3: 'day'}, team(1, blocked=frozenset({3}))[0]))
        self.assertIn('month_limit', self.codes({3: 'day'}, team(1, month_day_shifts=10)[0]))

    def test_dependents_need_someone_with_them(self):
        self.assertIn('only_dependents', self.codes({3: 'day'}, team(1, dependent=(1, 5))[0]))

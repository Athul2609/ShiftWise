import datetime
import importlib
from unittest.mock import patch

import jwt
from django.apps import apps
from django.core import mail
from django.core.cache import cache
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APIClient, APITestCase

from shiftwise_backend_app import services
from shiftwise_backend_app.models import (
    OTP, AlgoPlan, Doctor, Notification, OffRequest, Roster, SchedulingRules, ShiftSwap, Team,
)
from shiftwise_backend_app.utils import generate_jwt

# Everything happens on 1 June 2030, a Saturday, unless a test says otherwise
TODAY = datetime.date(2030, 6, 1)


class BaseTest(APITestCase):
    def setUp(self):
        cache.clear()  # throttle counts
        self.set_today(TODAY)
        self.admin = Doctor.objects.create(name='Admin', email='admin@example.com', role=Doctor.ADMIN)
        self.manager = Doctor.objects.create(name='Manager', email='manager@example.com', role=Doctor.MANAGER)
        self.doctors = [Doctor.objects.create(name=f'Dr. {c}', email=f'{c}@example.com') for c in 'ABCDE']
        self.a, self.b = self.doctors[:2]

    def set_today(self, today):
        patcher = patch('django.utils.timezone.localdate', return_value=today)
        patcher.start()
        self.addCleanup(patcher.stop)

    def as_(self, doctor):
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f'Bearer {generate_jwt(doctor)}')
        return client

    def post(self, doctor, url, data=None, expect=200):
        response = self.as_(doctor).post(f'/api/{url}', data or {}, format='json')
        self.assertEqual(response.status_code, expect, getattr(response, 'data', None))
        return response.data

    def get(self, doctor, url, expect=200):
        response = self.as_(doctor).get(f'/api/{url}')
        self.assertEqual(response.status_code, expect, response.data)
        return response.data

    def make_plan(self, start=1, end=15, month=6, year=2030, publish=False, **kwargs):
        data = {
            'year': year, 'month': month, 'start_date': start, 'end_date': end,
            'teams': [{'doctor': d.pk, 'team_id': 'T1'} for d in self.doctors], **kwargs,
        }
        plan = AlgoPlan.objects.get(pk=self.post(self.manager, 'plans/', data, 201)['roster_id'])
        if publish:
            self.post(self.manager, f'plans/{plan.pk}/generate/')
            self.post(self.manager, f'plans/{plan.pk}/publish/')
            plan.refresh_from_db()
        return plan

    def set_roster(self, plan, shifts):
        """Store a roster directly: {day: (day ids, night ids)}, other days empty."""
        Roster.objects.filter(roster_id=plan).delete()
        for day in range(plan.start_date, plan.end_date + 1):
            on_day, on_night = shifts.get(day, ([], []))
            Roster.objects.create(roster_id=plan, date=day, day_shift_doctors=on_day, night_shift_doctors=on_night)

    def body(self, plan):
        return {str(day): shifts for day, shifts in services.read_roster(plan).items()}


class SignInTests(BaseTest):
    def request_code(self):
        self.client.post('/api/send-otp/', {'email': self.a.email}, format='json')
        return OTP.objects.filter(doctor=self.a).latest('id').otp

    def verify(self, code):
        return self.client.post('/api/verify-otp/', {'email': self.a.email, 'otp': code}, format='json')

    def test_code_signs_in_once(self):
        code = self.request_code()
        self.assertIn(code, mail.outbox[0].body)
        response = self.verify(code)
        self.assertEqual(response.status_code, 200)
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {response.data['token']}")
        self.assertEqual(client.get('/api/plans/').status_code, 200)
        self.assertEqual(self.verify(code).status_code, 400)

    def test_guesses_are_limited(self):
        code = self.request_code()
        wrong = '000000' if code != '000000' else '111111'
        for _ in range(5):
            self.assertEqual(self.verify(wrong).status_code, 400)
        self.assertEqual(self.verify(code).status_code, 400)

    def test_new_codes_do_not_give_more_guesses(self):
        for _ in range(2):
            self.request_code()
            for _ in range(5):
                self.verify('wrong')
            OTP.objects.update(timestamp=timezone.now() - datetime.timedelta(minutes=1))
        self.assertEqual(self.verify(self.request_code()).status_code, 400)
        OTP.objects.update(timestamp=timezone.now() - datetime.timedelta(hours=2))
        self.assertEqual(self.verify(self.request_code()).status_code, 200)

    def test_unknown_email_gets_the_same_answer(self):
        known = self.client.post('/api/send-otp/', {'email': self.a.email}, format='json')
        unknown = self.client.post('/api/send-otp/', {'email': 'nobody@example.com'}, format='json')
        self.assertEqual((known.status_code, known.data), (unknown.status_code, unknown.data))
        self.assertEqual(len(mail.outbox), 1)


class SessionLengthTests(BaseTest):
    def test_staying_signed_in_is_a_choice(self):
        def days(**extra):
            self.client.post('/api/send-otp/', {'email': self.a.email}, format='json')
            code = OTP.objects.get(doctor=self.a).otp
            token = self.client.post('/api/verify-otp/', {'email': self.a.email, 'otp': code, **extra}, format='json').data['token']
            payload = jwt.decode(token, options={'verify_signature': False})
            return (payload['exp'] - payload['iat']) / 86400
        self.assertEqual(days(), 0.5)
        self.assertEqual(days(remember=True), 30)


class PermissionTests(BaseTest):
    def test_every_endpoint_needs_a_sign_in(self):
        for url in ('doctors/', 'rules/', 'plans/', 'plans/1/', 'plans/1/history/', 'off-requests/', 'swaps/', 'swaps/options/', 'calendar/', 'notifications/'):
            self.assertEqual(self.client.get(f'/api/{url}').status_code, 401, url)
        for url in ('doctors/', 'plans/', 'plans/1/generate/', 'plans/1/publish/', 'off-requests/1/review/', 'swaps/1/approve/'):
            self.assertEqual(self.client.post(f'/api/{url}', {}, format='json').status_code, 401, url)

    def test_doctors_cannot_manage(self):
        plan = self.make_plan()
        for url in ('plans/', *(f'plans/{plan.pk}/{x}/' for x in ('generate', 'roster', 'publish', 'teams', 'check')),
                    'off-requests/1/review/', 'doctors/'):
            self.post(self.a, url, expect=403)
        self.get(self.a, 'rules/', 403)
        self.get(self.a, 'off-requests/?everyone=true', 403)

    def test_only_admins_change_roles(self):
        for doctor, expected in ((self.a, 403), (self.manager, 403), (self.admin, 200)):
            response = self.as_(doctor).patch(f'/api/doctors/{self.a.pk}/', {'role': 1}, format='json')
            self.assertEqual(response.status_code, expected)

    def test_role_changes_apply_to_existing_sessions(self):
        client = self.as_(self.manager)
        self.assertEqual(client.get('/api/rules/').status_code, 200)
        Doctor.objects.filter(pk=self.manager.pk).update(role=Doctor.DOCTOR)
        self.assertEqual(client.get('/api/rules/').status_code, 403)

    def test_last_admin_stays(self):
        response = self.as_(self.admin).patch(f'/api/doctors/{self.admin.pk}/', {'role': 0}, format='json')
        self.assertEqual(response.status_code, 400)

    def test_emails_are_only_for_admins(self):
        self.assertNotIn('email', self.get(self.a, 'doctors/')[0])
        self.assertIn('email', self.get(self.admin, 'doctors/')[0])

    def test_removed_doctor_is_signed_out_and_can_return(self):
        client = self.as_(self.a)
        self.assertEqual(self.as_(self.admin).delete(f'/api/doctors/{self.a.pk}/').status_code, 204)
        self.assertEqual(client.get('/api/plans/').status_code, 401)
        self.post(self.admin, 'doctors/', {'name': 'Dr. A', 'email': self.a.email}, 201)
        self.a.refresh_from_db()
        self.assertTrue(self.a.is_active)

    def test_doctor_on_an_upcoming_roster_cannot_be_removed(self):
        self.make_plan()
        self.assertEqual(self.as_(self.admin).delete(f'/api/doctors/{self.a.pk}/').status_code, 400)


class PlanTests(BaseTest):
    def test_create_is_all_or_nothing(self):
        base = {'year': 2030, 'month': 6, 'start_date': 1, 'end_date': 15, 'teams': [{'doctor': self.a.pk, 'team_id': 'T1'}]}
        bad = [
            {'start_date': 16}, {'end_date': 31}, {'teams': []}, {'teams': base['teams'] * 2},
            {'dependents': [{'doctor': self.b.pk, 'dep_start': 1, 'dep_end': 3}]},
            {'dependents': [{'doctor': self.a.pk, 'dep_start': 1, 'dep_end': 20}]},
        ]
        for change in bad:
            self.post(self.manager, 'plans/', {**base, **change}, 400)
        self.assertFalse(AlgoPlan.objects.exists())
        self.post(self.manager, 'plans/', base, 201)
        self.post(self.manager, 'plans/', {**base, 'start_date': 15, 'end_date': 20}, 400)  # overlaps

    def test_draft_is_hidden_until_published(self):
        plan = self.make_plan()
        self.post(self.manager, f'plans/{plan.pk}/generate/')
        self.assertEqual(self.get(self.a, 'plans/?drafts=true')['plans'], [])
        self.get(self.a, f'plans/{plan.pk}/', 404)
        self.post(self.manager, f'plans/{plan.pk}/publish/')
        self.assertEqual(len(self.get(self.a, 'plans/')['plans']), 1)
        details = self.get(self.a, f'plans/{plan.pk}/')
        self.assertEqual(len(details['roster']), 15)
        self.assertNotIn('issues', details)
        self.assertEqual(self.get(self.a, 'notifications/')['unread'], 1)
        self.post(self.manager, f'plans/{plan.pk}/generate/', expect=400)

    def test_month_end_shows_current_and_next_rosters(self):
        for month, start, end, year in ((12, 16, 31, 2030), (1, 1, 15, 2031)):
            self.make_plan(start, end, month, year, publish=True)
        for day in (29, 30, 31):
            self.set_today(datetime.date(2030, 12, day))
            self.assertEqual(len(self.get(self.a, 'plans/')['plans']), 2, day)

    def test_publishing_with_errors_needs_force(self):
        plan = self.make_plan()
        self.set_roster(plan, {})
        data = self.post(self.manager, f'plans/{plan.pk}/publish/', expect=409)
        self.assertEqual(sum(i['code'] == 'uncovered' for i in data['issues']), 30)
        self.post(self.manager, f'plans/{plan.pk}/publish/', {'force': True})

    def test_doctors_with_the_same_name_stay_separate(self):
        Doctor.objects.filter(pk__in=[d.pk for d in self.doctors]).update(name='Dr. Same')
        plan = self.make_plan()
        self.post(self.manager, f'plans/{plan.pk}/generate/')
        rostered = {i for shifts in services.read_roster(plan).values() for ids in shifts.values() for i in ids}
        self.assertEqual(rostered, {d.pk for d in self.doctors})

    def test_edit_history_and_restore(self):
        plan = self.make_plan(publish=True)
        original = services.read_roster(plan)
        first = plan.changes.first()
        Notification.objects.all().delete()

        body = self.body(plan)
        removed = body['1']['day'].pop()
        self.post(self.manager, f'plans/{plan.pk}/roster/', {'roster': body}, 409)
        self.assertEqual(services.read_roster(plan), original)
        self.post(self.manager, f'plans/{plan.pk}/roster/', {'roster': body, 'force': True})
        self.assertNotEqual(services.read_roster(plan), original)
        self.assertEqual(list(Notification.objects.values_list('doctor', flat=True)), [removed])

        history = self.get(self.manager, f'plans/{plan.pk}/history/')
        self.assertEqual(history[0]['actor'], 'Manager')
        self.assertIn(f'-{Doctor.objects.get(pk=removed).name}', history[0]['details'][0])
        self.post(self.manager, f'plans/{plan.pk}/history/{first.pk}/restore/')
        self.assertEqual(services.read_roster(plan), original)

    def test_an_old_copy_cannot_overwrite_newer_changes(self):
        plan = self.make_plan(publish=True)
        opened = self.get(self.manager, f'plans/{plan.pk}/')['version']
        change = {'teams': self.everyone(), 'version': opened}
        self.post(self.manager, f'plans/{plan.pk}/teams/', change)
        self.post(self.manager, f'plans/{plan.pk}/teams/', change, 409)

    def test_past_rosters(self):
        self.make_plan(publish=True)
        self.make_plan(16, 30)
        self.assertEqual(self.get(self.a, 'plans/?past=true')['plans'], [])
        self.set_today(datetime.date(2030, 7, 1))
        self.assertEqual([p['start_date'] for p in self.get(self.a, 'plans/?past=true')['plans']], [1])

    def test_find_cover_ranks_people_and_explains_problems(self):
        plan = self.make_plan()
        a, b, c, d, e = (x.pk for x in self.doctors)
        self.set_roster(plan, {2: ([a], [b]), 3: ([], []), 5: ([c], [])})
        OffRequest.objects.create(doctor=self.a, date=3, month=6, year=2030, status='approved')
        data = {'roster': self.body(plan), 'date': 3, 'shift': 'day', 'team': 'T1'}
        options = self.post(self.manager, f'plans/{plan.pk}/cover/', data)['options']
        self.assertEqual([o['doctor'] for o in options][:3], [d, e, c])
        problems = {o['doctor']: ' '.join(p['message'] for p in o['problems']) for o in options}
        self.assertEqual(problems[d], '')
        self.assertIn('approved time off', problems[a])
        self.assertIn('back-to-back', problems[b])
        self.post(self.a, f'plans/{plan.pk}/cover/', data, 403)
        self.post(self.manager, f'plans/{plan.pk}/cover/', {**data, 'date': 20}, 400)

    def everyone(self):
        return [{'doctor': d.pk, 'team_id': 'T1'} for d in self.doctors]

    def test_dependents_are_saved_with_the_teams(self):
        plan = self.make_plan()
        url, some_days = f'plans/{plan.pk}/teams/', {'doctor': self.b.pk, 'dep_start': 2, 'dep_end': 5}
        saved = self.post(self.manager, url, {'teams': self.everyone(), 'dependents': [some_days]})
        self.assertEqual([dict(d) for d in saved['dependents']], [some_days])
        # Leaving them out changes nothing, and neither does a refused save
        self.assertEqual(len(self.post(self.manager, url, {'teams': self.everyone()})['dependents']), 1)
        without_b = [t for t in self.everyone() if t['doctor'] != self.b.pk]
        self.post(self.manager, url, {'teams': without_b, 'dependents': [some_days]}, 400)
        self.post(self.manager, url, {'teams': self.everyone(), 'dependents': [{**some_days, 'dep_end': 16}]}, 400)
        self.assertEqual(Team.objects.filter(roster_id=plan).count(), 5)
        self.assertEqual(self.post(self.manager, url, {'teams': self.everyone(), 'dependents': []})['dependents'], [])

    def test_find_cover_warns_before_leaving_a_dependent_alone(self):
        plan = self.make_plan()
        self.post(self.manager, f'plans/{plan.pk}/teams/', {
            'teams': self.everyone(), 'dependents': [{'doctor': self.b.pk, 'dep_start': 1, 'dep_end': 5}],
        })

        def option(day, working):
            self.set_roster(plan, {day: (working, [])})
            data = {'roster': self.body(plan), 'date': day, 'shift': 'day', 'team': 'T1'}
            options = self.post(self.manager, f'plans/{plan.pk}/cover/', data)['options']
            return next(o for o in options if o['doctor'] == self.b.pk)

        alone = option(3, [])
        self.assertTrue(alone['dependent'])
        self.assertIn('nobody from T1', alone['problems'][0]['message'])
        self.assertEqual(option(3, [self.a.pk])['problems'], [])
        self.assertFalse(option(8, [])['dependent'])

    def test_roster_must_match_the_plan(self):
        plan = self.make_plan(publish=True)
        body = self.body(plan)
        self.post(self.manager, f'plans/{plan.pk}/roster/', {'roster': {'1': body['1']}}, 400)
        body['1']['day'] = [self.admin.pk]
        self.post(self.manager, f'plans/{plan.pk}/roster/', {'roster': body}, 400)
        self.post(self.manager, f'plans/{plan.pk}/roster/', {}, 400)

    def test_dropping_a_doctor_takes_them_off_the_roster(self):
        plan = self.make_plan(publish=True)
        teams = [{'doctor': d.pk, 'team_id': 'T1'} for d in self.doctors if d != self.a]
        data = self.post(self.manager, f'plans/{plan.pk}/teams/', {'teams': teams}, 409)
        self.assertEqual({i['code'] for i in data['issues']}, {'uncovered'})
        self.assertEqual(Team.objects.filter(roster_id=plan).count(), 5)
        self.post(self.manager, f'plans/{plan.pk}/teams/', {'teams': teams, 'force': True})
        self.assertFalse(any(self.a.pk in ids for s in services.read_roster(plan).values() for ids in s.values()))

    @override_settings(EMAIL_HOST='smtp.example.com', EMAIL_IN_BACKGROUND=False)
    def test_publishing_emails_each_doctor_separately(self):
        with self.captureOnCommitCallbacks(execute=True):
            self.make_plan(publish=True)
        self.assertEqual(sorted(m.to[0] for m in mail.outbox), sorted(d.email for d in self.doctors))


class HistoryTests(BaseTest):
    """Totals and streaks carried from one period into the next."""

    def input_for(self, plan, doctor):
        return next(i for i in services.doctor_inputs(plan) if i.id == doctor.pk)

    def test_carried_over_from_the_previous_period(self):
        first = self.make_plan(1, 15)
        second = self.make_plan(16, 30)
        a = self.a.pk
        # 1 June is a Saturday and 2 June a Sunday
        self.set_roster(first, {1: ([a], []), 2: ([a], []), 13: ([a], []), 14: ([], [a]), 15: ([], [a])})
        got = self.input_for(second, self.a)
        self.assertEqual((got.month_day_shifts, got.month_night_shifts), (3, 2))
        self.assertEqual((got.month_saturdays, got.month_sundays), (2, 1))
        self.assertEqual((got.consecutive_days, got.consecutive_nights, got.worked_last_night), (3, 2, True))
        self.assertEqual(self.input_for(second, self.b).consecutive_offs, 15)

        # Editing the first period is picked up straight away
        self.set_roster(first, {})
        self.assertEqual(self.input_for(second, self.a).month_day_shifts, 0)

    def test_leaves_count_once(self):
        first, second = self.make_plan(1, 15), self.make_plan(16, 30)
        self.set_roster(first, {})
        for day, kind, state in ((3, 'leave', 'approved'), (4, 'off', 'approved'), (5, 'leave', 'pending')):
            OffRequest.objects.create(doctor=self.a, date=day, month=6, year=2030, type=kind, status=state)
        self.assertEqual(self.input_for(second, self.a).month_leaves, 1)
        Team.objects.filter(roster_id=first, doctor=self.a).delete()
        self.assertEqual(self.input_for(second, self.a).month_leaves, 15)

    def test_totals_reset_each_month_but_streaks_do_not(self):
        june, july = self.make_plan(16, 30), self.make_plan(1, 15, month=7)
        self.set_roster(june, {29: ([self.a.pk], []), 30: ([self.a.pk], [])})
        got = self.input_for(july, self.a)
        self.assertEqual((got.month_day_shifts, got.consecutive_days), (0, 2))

    def test_starting_values_only_apply_before_a_doctors_first_roster(self):
        Doctor.objects.filter(pk=self.a.pk).update(no_of_consecutive_working_days=4, worked_last_shift=True)
        first, second = self.make_plan(1, 15), self.make_plan(16, 30)
        self.assertEqual(self.input_for(first, self.a).consecutive_days, 4)
        self.set_roster(first, {})
        self.assertEqual(self.input_for(second, self.a).consecutive_days, 0)

    def test_recent_nights_are_compared_with_the_team(self):
        first, second = self.make_plan(1, 15), self.make_plan(16, 30)
        a, b = self.a.pk, self.b.pk
        self.set_roster(first, {3: ([], [a]), 5: ([], [a]), 7: ([], [a]), 9: ([], [a]), 11: ([], [b])})
        self.assertEqual(self.input_for(second, self.a).recent_nights, 3)  # 4, when the average is 1
        self.assertEqual(self.input_for(second, self.b).recent_nights, 0)
        # Someone who was away isn't owed nights, and doesn't lower the average
        for day in range(1, 11):
            OffRequest.objects.create(doctor=self.doctors[2], date=day, month=6, year=2030, status='approved')
        self.assertEqual(self.input_for(second, self.doctors[2]).recent_nights, 0)
        self.assertEqual(self.input_for(second, self.a).recent_nights, 2.8)
        balance = self.get(self.manager, f'plans/{first.pk}/')['balance']
        self.assertEqual(next(x['nights'] for x in balance if x['doctor'] == a), 4)

    def test_only_approved_requests_block_dates(self):
        plan = self.make_plan()
        for day, kind, state in ((3, 'leave', 'approved'), (4, 'off', 'approved'), (5, 'off', 'pending'), (6, 'off', 'rejected')):
            OffRequest.objects.create(doctor=self.a, date=day, month=6, year=2030, type=kind, status=state)
        got = self.input_for(plan, self.a)
        self.assertEqual((got.blocked, got.period_leaves), ({3, 4}, 1))


class OffRequestTests(BaseTest):
    def ask(self, doctor=None, expect=201, **kwargs):
        data = {'dates': [3, 4], 'month': 6, 'year': 2030, 'type': 'leave', 'reason': 'Family', **kwargs}
        return self.post(doctor or self.a, 'off-requests/', data, expect)

    def test_request_and_review(self):
        self.ask()
        self.assertEqual(self.get(self.manager, 'notifications/')['unread'], 1)
        pending = self.get(self.manager, 'off-requests/?everyone=true')
        self.assertEqual([r['status'] for r in pending], ['pending', 'pending'])
        self.post(self.manager, f"off-requests/{pending[0]['id']}/review/", {'status': 'approved'})
        self.post(self.manager, f"off-requests/{pending[1]['id']}/review/", {'status': 'rejected'})
        self.assertEqual([r['status'] for r in self.get(self.a, 'off-requests/')], ['approved', 'rejected'])
        self.assertEqual(self.get(self.a, 'off-requests/on/2030/6/3/'), ['Dr. A'])
        self.assertEqual(self.get(self.a, 'off-requests/on/2030/6/4/'), [])
        self.assertEqual(self.get(self.a, 'off-requests/on/2030/7/3/'), [])

    def test_invalid_requests_change_nothing(self):
        self.ask()
        self.ask(dates=[4, 5], expect=400)
        self.ask(dates=[31], expect=400)
        self.ask(dates=[1], month=5, expect=400)
        self.assertEqual(OffRequest.objects.count(), 2)

    def test_rejected_dates_can_be_asked_for_again(self):
        self.ask()
        OffRequest.objects.update(status='rejected')
        self.ask()
        self.assertEqual(OffRequest.objects.filter(status='pending').count(), 2)

    def test_only_your_own_can_be_cancelled(self):
        self.ask()
        request_id = OffRequest.objects.first().pk
        self.assertEqual(self.as_(self.b).delete(f'/api/off-requests/{request_id}/').status_code, 403)
        self.assertEqual(self.as_(self.a).delete(f'/api/off-requests/{request_id}/').status_code, 204)

    def test_managers_hear_about_cancelled_approved_time_off(self):
        self.ask(dates=[3])
        OffRequest.objects.update(status='approved')
        Notification.objects.all().delete()
        self.as_(self.a).delete(f'/api/off-requests/{OffRequest.objects.get().pk}/')
        self.assertIn('cancelled', self.get(self.manager, 'notifications/')['items'][0]['message'])

    def test_approving_a_rostered_day_warns(self):
        plan = self.make_plan()
        self.set_roster(plan, {3: ([self.a.pk], [])})
        self.ask(dates=[3])
        data = self.post(self.manager, f'off-requests/{OffRequest.objects.get().pk}/review/', {'status': 'approved'})
        self.assertIn('already on the roster', data['warning'])


class SwapTests(BaseTest):
    def setUp(self):
        super().setUp()
        self.plan = self.make_plan()
        self.set_roster(self.plan, {3: ([self.a.pk], []), 6: ([], [self.b.pk])})
        AlgoPlan.objects.update(status='published')

    def ask(self, expect=201, **kwargs):
        data = {
            'plan': self.plan.pk, 'requester_date': 3, 'requester_shift': 'day',
            'target': self.b.pk, 'target_date': 6, 'target_shift': 'night', **kwargs,
        }
        return self.post(self.a, 'swaps/', data, expect)

    def test_full_swap(self):
        swap = self.ask()['id']
        self.post(self.a, f'swaps/{swap}/accept/', expect=403)
        self.post(self.manager, f'swaps/{swap}/approve/', expect=400)  # colleague first
        self.post(self.b, f'swaps/{swap}/accept/')
        self.assertEqual(len(self.get(self.manager, 'swaps/?review=true')), 1)
        self.post(self.b, f'swaps/{swap}/approve/', expect=403)
        self.post(self.manager, f'swaps/{swap}/approve/')
        roster = services.read_roster(self.plan)
        self.assertEqual((roster[3]['day'], roster[6]['night']), ([self.b.pk], [self.a.pk]))
        self.assertEqual(self.plan.changes.first().action, 'Swap between Dr. A and Dr. B')
        self.post(self.manager, f'swaps/{swap}/approve/', expect=400)

    def test_giving_a_shift_away(self):
        swap = self.ask(target_date=None, target_shift=None)['id']
        self.post(self.b, f'swaps/{swap}/accept/')
        self.post(self.manager, f'swaps/{swap}/approve/')
        self.assertEqual(services.read_roster(self.plan)[3]['day'], [self.b.pk])

    def test_swap_that_breaks_a_rule_needs_force(self):
        OffRequest.objects.create(doctor=self.b, date=3, month=6, year=2030, type='off', status='approved')
        swap = self.ask()['id']
        self.post(self.b, f'swaps/{swap}/accept/')
        data = self.post(self.manager, f'swaps/{swap}/approve/', expect=409)
        self.assertEqual([i['code'] for i in data['issues']], ['blocked'])
        self.post(self.manager, f'swaps/{swap}/approve/', {'force': True})

    def options(self, doctor, day, shift, expect=200):
        return self.get(doctor, f'swaps/options/?plan={self.plan.pk}&date={day}&shift={shift}', expect)

    def test_options_only_include_swaps_that_work(self):
        a, b, c, d, e = (x.pk for x in self.doctors)
        # B works the night before, and A can't take that night in return because they work that day
        self.set_roster(self.plan, {5: ([a], [b]), 6: ([a], []), 9: ([b], [c])})
        OffRequest.objects.create(doctor=self.doctors[3], date=6, month=6, year=2030, status='approved')
        options = {o['doctor']: o for o in self.options(self.a, 6, 'day')['options']}
        self.assertNotIn(d, options)  # approved time off
        self.assertTrue(options[c]['can_cover'] and options[e]['can_cover'])
        self.assertEqual(options[c]['returns'], [{'date': 9, 'shift': 'night'}])
        self.assertFalse(options.get(b, {}).get('can_cover', False))
        self.assertNotIn({'date': 5, 'shift': 'night'}, options.get(b, {}).get('returns', []))
        # Everything offered is accepted
        for option in options.values():
            for back in option['returns']:
                swap = self.post(self.a, 'swaps/', {
                    'plan': self.plan.pk, 'requester_date': 6, 'requester_shift': 'day',
                    'target': option['doctor'], 'target_date': back['date'], 'target_shift': back['shift'],
                }, 201)['id']
                self.post(self.a, f'swaps/{swap}/cancel/')

    def test_options_are_only_for_your_own_shifts(self):
        self.set_roster(self.plan, {5: ([self.a.pk], [])})
        self.options(self.b, 5, 'day', 400)
        self.options(self.a, 40, 'day', 400)
        self.options(self.a, 5, 'evening', 400)
        self.get(self.a, 'swaps/options/', 400)

    def test_invalid_swaps(self):
        self.ask(400, requester_date=4)  # not their shift
        self.ask(400, target=self.a.pk)
        self.ask(400, target_date=None)
        Team.objects.filter(doctor=self.b).update(team_id='T2')
        self.ask(400)
        Team.objects.update(team_id='T1')
        self.set_today(datetime.date(2030, 6, 4))
        self.ask(400)

    def test_stale_swap_cannot_be_approved(self):
        swap = self.ask()['id']
        self.post(self.b, f'swaps/{swap}/accept/')
        self.set_roster(self.plan, {})
        self.post(self.manager, f'swaps/{swap}/approve/', expect=400)
        self.assertEqual(ShiftSwap.objects.get().status, 'accepted')


class RulesTests(BaseTest):
    def test_managers_can_change_rules(self):
        response = self.as_(self.manager).patch('/api/rules/', {'max_consecutive_nights': 1}, format='json')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(SchedulingRules.load().as_rules().max_consecutive_nights, 1)
        response = self.as_(self.manager).patch('/api/rules/', {'min_shifts_per_month': 25}, format='json')
        self.assertEqual(response.status_code, 400)


class MigrationTests(BaseTest):
    def test_existing_data_stays_live(self):
        generated, empty = self.make_plan(1, 15), self.make_plan(16, 30)
        self.set_roster(generated, {})
        OffRequest.objects.create(doctor=self.a, date=3, month=6, year=2030)
        module = importlib.import_module('shiftwise_backend_app.migrations.0003_drafts_approvals_swaps')
        module.keep_existing_data_live(apps, None)
        self.assertEqual(AlgoPlan.objects.get(pk=generated.pk).status, 'published')
        self.assertEqual(AlgoPlan.objects.get(pk=empty.pk).status, 'draft')
        self.assertEqual(OffRequest.objects.get().status, 'approved')


class CalendarTests(BaseTest):
    def feed(self, token):
        return self.client.get(f'/api/calendar/{token}.ics', HTTP_ACCEPT='text/calendar')

    def test_feed_has_only_your_published_shifts(self):
        plan = self.make_plan(publish=True)
        self.set_roster(plan, {3: ([self.a.pk], [self.b.pk]), 8: ([], [self.a.pk])})
        draft = self.make_plan(16, 30)
        self.set_roster(draft, {20: ([self.a.pk], [])})
        self.assertIsNone(self.get(self.a, 'calendar/')['token'])
        token = self.post(self.a, 'calendar/')['token']
        response = self.feed(token)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response['Content-Type'].startswith('text/calendar'))
        text = response.content.decode()
        self.assertEqual(text.count('BEGIN:VEVENT'), 2)
        self.assertIn('DTSTART;VALUE=DATE:20300603\r\nDTEND;VALUE=DATE:20300604\r\nSUMMARY:Day shift\r\n', text)
        self.assertIn('SUMMARY:Night shift', text)
        self.assertNotIn('Dr.', text)

    def test_old_links_stop_working(self):
        old = self.post(self.a, 'calendar/')['token']
        new = self.post(self.a, 'calendar/')['token']
        self.assertEqual((self.feed(old).status_code, self.feed(new).status_code), (404, 200))
        Doctor.objects.filter(pk=self.a.pk).update(is_active=False)
        self.assertEqual(self.feed(new).status_code, 404)
        Doctor.objects.filter(pk=self.a.pk).update(is_active=True)
        self.assertEqual(self.as_(self.a).delete('/api/calendar/').status_code, 200)
        self.assertEqual((self.feed(new).status_code, self.feed('None').status_code), (404, 404))

    def test_link_is_not_shown_to_admins(self):
        token = self.post(self.a, 'calendar/')['token']
        self.assertNotIn(token, str(self.get(self.admin, 'doctors/')))


class TimeOffEffectsTests(BaseTest):
    def effects(self, doctor, day):
        request = OffRequest.objects.create(doctor=doctor, date=day, month=6, year=2030)
        rows = self.get(self.manager, 'off-requests/?everyone=true')
        return next(r['effects'] for r in rows if r['id'] == request.pk)

    def test_effects_on_the_team(self):
        plan = self.make_plan()
        a, b, c = (d.pk for d in self.doctors[:3])
        self.set_roster(plan, {3: ([a], [b, c])})
        OffRequest.objects.create(doctor=self.doctors[3], date=3, month=6, year=2030, status='approved')
        alone = self.effects(self.a, 3)
        self.assertEqual([e['severity'] for e in alone], ['error', 'info'])
        self.assertIn('Dr. D', alone[1]['message'])
        shared = self.effects(self.b, 3)
        self.assertEqual(shared[0]['severity'], 'warning')
        self.assertIn('Dr. C', shared[0]['message'])
        self.assertEqual([e['severity'] for e in self.effects(self.a, 9)], ['info'])

    def test_no_roster_yet(self):
        self.assertEqual(self.effects(self.a, 9), [])  # no teams at all
        self.make_plan()
        self.assertEqual(len(self.effects(self.a, 20)), 1)  # uses the latest teams
        self.assertEqual(self.get(self.a, 'off-requests/')[0]['effects'], [])

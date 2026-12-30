from unittest.mock import patch

from rest_framework.test import APITestCase

from .models import AlgoPlan, Doctor, OffRequest, Roster, Team, WorkHistory


class LeaveAccountingTests(APITestCase):
    """Two generated periods in one month; leave changes in the first must reach the second."""

    def setUp(self):
        self.doctor = Doctor.objects.create(name='Dr. A', email='a@example.com', no_of_leaves=5)
        self.first = AlgoPlan.objects.create(month=6, year=2030, start_date=1, end_date=10)
        self.second = AlgoPlan.objects.create(month=6, year=2030, start_date=11, end_date=20)
        for plan in (self.first, self.second):
            WorkHistory.objects.create(doctor=self.doctor, roster_id=plan, no_of_leaves=5)
            Roster.objects.create(
                roster_id=plan, date=plan.start_date,
                day_shift_doctors=[self.doctor.doctor_id], night_shift_doctors=[],
            )
        self.team = Team.objects.create(doctor=self.doctor, roster_id=self.first, team_id='1')

    def request_body(self, req_type='leave'):
        return {'doctor': self.doctor.doctor_id, 'date': 3, 'month': 6, 'year': 2030, 'type': req_type}

    def team_body(self):
        return {'doctor_id': self.doctor.doctor_id, 'roster_id': self.first.roster_id}

    def assertLeaves(self, expected):
        self.doctor.refresh_from_db()
        self.assertEqual(self.doctor.no_of_leaves, expected)
        history = WorkHistory.objects.get(doctor=self.doctor, roster_id=self.second)
        self.assertEqual(history.no_of_leaves, expected)
        # The period itself stores the count going in, so it never changes
        history = WorkHistory.objects.get(doctor=self.doctor, roster_id=self.first)
        self.assertEqual(history.no_of_leaves, 5)

    def test_leave_create_and_delete_adjust_counts(self):
        res = self.client.post('/api/off-requests/smart-create/', self.request_body(), format='json')
        self.assertEqual(res.status_code, 201)
        self.assertLeaves(6)
        res = self.client.delete('/api/off-requests/smart-delete/', self.request_body(), format='json')
        self.assertEqual(res.status_code, 200)
        self.assertLeaves(5)
        self.assertFalse(OffRequest.objects.exists())

    def test_off_request_does_not_change_counts(self):
        self.client.post('/api/off-requests/smart-create/', self.request_body('off'), format='json')
        self.assertEqual(OffRequest.objects.count(), 1)
        self.assertLeaves(5)

    def test_duplicate_request_is_rejected_without_adjusting(self):
        self.client.post('/api/off-requests/smart-create/', self.request_body(), format='json')
        res = self.client.post('/api/off-requests/smart-create/', self.request_body(), format='json')
        self.assertEqual(res.status_code, 400)
        self.assertLeaves(6)

    def test_leave_not_double_counted_for_doctor_off_the_team(self):
        self.team.delete()
        self.client.post('/api/off-requests/smart-create/', self.request_body(), format='json')
        self.assertLeaves(5)

    def test_remove_then_add_doctor_round_trips(self):
        self.client.post('/api/off-requests/smart-create/', self.request_body(), format='json')
        res = self.client.post('/api/delete-doctor-from-team/', self.team_body(), format='json')
        self.assertEqual(res.status_code, 200)
        self.assertLeaves(15)  # 5 before the period + all 10 days of it
        self.assertEqual(Roster.objects.get(roster_id=self.first).day_shift_doctors, [])
        self.client.post('/api/add-doctor-later/', self.team_body(), format='json')
        self.assertLeaves(6)

    def test_scheduler_blocks_off_and_leave_but_counts_only_leave(self):
        OffRequest.objects.create(doctor=self.doctor, date=3, month=6, year=2030, type='off')
        OffRequest.objects.create(doctor=self.doctor, date=4, month=6, year=2030, type='leave')
        body = {'roster_id': self.first.roster_id, 'roster': {'1': {'day': [], 'night': []}}}

        def assert_details(details):
            self.assertEqual(sorted(details['off_requested']), [3, 4])
            self.assertEqual(details['period_no_of_leaves'], 1)

        for url in ('/api/roster/check/', '/api/roster/update/'):
            with patch('shiftwise_backend_app.views.check_roster', return_value=('', {})) as check:
                res = self.client.post(url, body, format='json')
            self.assertEqual(res.status_code, 200)
            assert_details(check.call_args.args[2]['Dr. A'])

        WorkHistory.objects.all().delete()
        with patch('shiftwise_backend_app.views.generate_roster', return_value=({}, {})) as generate:
            res = self.client.post('/api/roster/generate/', body, format='json')
        self.assertEqual(res.status_code, 200)
        assert_details(generate.call_args.args[5]['Dr. A'])

import calendar
import datetime

from rest_framework import serializers

from .models import (
    AlgoPlan, Dependents, Doctor, Notification, OffRequest, RosterChange, SchedulingRules, ShiftSwap, Team,
)


class DoctorNameSerializer(serializers.ModelSerializer):
    """What every signed-in doctor may see about colleagues."""
    class Meta:
        model = Doctor
        fields = ['doctor_id', 'name', 'role']


class DoctorSerializer(serializers.ModelSerializer):
    class Meta:
        model = Doctor
        fields = [
            'doctor_id', 'name', 'email', 'role', 'no_of_consecutive_working_days',
            'no_of_consecutive_night_shifts', 'no_of_consecutive_offs', 'worked_last_shift',
        ]
        extra_kwargs = {
            name: {'min_value': 0}
            for name in ('no_of_consecutive_working_days', 'no_of_consecutive_night_shifts', 'no_of_consecutive_offs')
        }

    def validate_role(self, role):
        if self.instance and self.instance.is_admin and role != Doctor.ADMIN:
            if not Doctor.objects.filter(role=Doctor.ADMIN, is_active=True).exclude(pk=self.instance.pk).exists():
                raise serializers.ValidationError('There must be at least one admin.')
        return role


class SchedulingRulesSerializer(serializers.ModelSerializer):
    class Meta:
        model = SchedulingRules
        exclude = ['id']

    def validate(self, data):
        def value(name):
            return data.get(name, getattr(self.instance, name))
        if value('min_shifts_per_month') > value('max_shifts_per_month'):
            raise serializers.ValidationError('The minimum number of shifts cannot be above the maximum.')
        return data


class TeamAssignmentSerializer(serializers.ModelSerializer):
    doctor = serializers.PrimaryKeyRelatedField(queryset=Doctor.objects.filter(is_active=True).exclude(role=Doctor.ADMIN))

    class Meta:
        model = Team
        fields = ['doctor', 'team_id']


class DependentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Dependents
        fields = ['doctor', 'dep_start', 'dep_end']


def check_no_repeats(rows):
    doctors = [row['doctor'].pk for row in rows]
    if len(doctors) != len(set(doctors)):
        raise serializers.ValidationError({'detail': 'Each doctor can only be listed once.'})


def check_dependents(rows, start, end, member_ids):
    check_no_repeats(rows)
    for row in rows:
        if row['doctor'].pk not in member_ids:
            raise serializers.ValidationError({'detail': f"{row['doctor'].name} is not on a team for this period."})
        if not start <= row['dep_start'] <= row['dep_end'] <= end:
            raise serializers.ValidationError({'detail': f"The dependent dates for {row['doctor'].name} must fall within the period."})


class PlanSerializer(serializers.ModelSerializer):
    class Meta:
        model = AlgoPlan
        fields = ['roster_id', 'month', 'year', 'start_date', 'end_date', 'status', 'version']


class PlanCreateSerializer(serializers.ModelSerializer):
    teams = TeamAssignmentSerializer(many=True, allow_empty=False)
    dependents = DependentSerializer(many=True, required=False)

    class Meta:
        model = AlgoPlan
        fields = ['month', 'year', 'start_date', 'end_date', 'teams', 'dependents']

    def validate(self, data):
        if not 1 <= data['month'] <= 12 or not 2000 <= data['year'] <= 2100:
            raise serializers.ValidationError({'detail': 'Choose a valid month and year.'})
        last_day = calendar.monthrange(data['year'], data['month'])[1]
        if not 1 <= data['start_date'] <= data['end_date'] <= last_day:
            raise serializers.ValidationError({'detail': 'The dates must be in order and within the month.'})
        if AlgoPlan.objects.filter(
            year=data['year'], month=data['month'], start_date__lte=data['end_date'], end_date__gte=data['start_date'],
        ).exists():
            raise serializers.ValidationError({'detail': 'These dates overlap an existing period.'})
        check_no_repeats(data['teams'])
        check_dependents(
            data.get('dependents', []), data['start_date'], data['end_date'], {t['doctor'].pk for t in data['teams']},
        )
        return data


class RosterChangeSerializer(serializers.ModelSerializer):
    actor = serializers.CharField(source='actor.name', default='Unknown')

    class Meta:
        model = RosterChange
        fields = ['id', 'actor', 'action', 'details', 'created_at']


class OffRequestSerializer(serializers.ModelSerializer):
    doctor_name = serializers.CharField(source='doctor.name', read_only=True)

    class Meta:
        model = OffRequest
        fields = ['id', 'doctor', 'doctor_name', 'date', 'month', 'year', 'type', 'status', 'reason']


class OffRequestCreateSerializer(serializers.Serializer):
    dates = serializers.ListField(child=serializers.IntegerField(min_value=1, max_value=31), allow_empty=False)
    month = serializers.IntegerField(min_value=1, max_value=12)
    year = serializers.IntegerField(min_value=2000, max_value=2100)
    type = serializers.ChoiceField(choices=OffRequest.TYPE_CHOICES)
    reason = serializers.CharField(max_length=300, allow_blank=True, default='')

    def validate(self, data):
        data['dates'] = sorted(set(data['dates']))
        if data['dates'][-1] > calendar.monthrange(data['year'], data['month'])[1]:
            raise serializers.ValidationError({'detail': 'That date does not exist in this month.'})
        if datetime.date(data['year'], data['month'], data['dates'][0]) < self.context['today']:
            raise serializers.ValidationError({'detail': 'You can only request dates from today onwards.'})
        return data


class ShiftSwapSerializer(serializers.ModelSerializer):
    requester_name = serializers.CharField(source='requester.name', read_only=True)
    target_name = serializers.CharField(source='target.name', read_only=True)
    status_label = serializers.CharField(source='get_status_display', read_only=True)
    plan_details = PlanSerializer(source='plan', read_only=True)

    class Meta:
        model = ShiftSwap
        fields = [
            'id', 'plan', 'plan_details', 'requester', 'requester_name', 'requester_date', 'requester_shift',
            'target', 'target_name', 'target_date', 'target_shift', 'status', 'status_label',
        ]
        read_only_fields = ['requester', 'status']

    def validate(self, data):
        if bool(data.get('target_date')) != bool(data.get('target_shift')):
            raise serializers.ValidationError({'detail': 'Choose both a date and a shift to take in return, or neither.'})
        return data


class NotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notification
        fields = ['id', 'message', 'read', 'created_at']

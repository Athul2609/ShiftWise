# scheduler/models.py

import calendar
import datetime

from django.db import models
from django.core.validators import MinValueValidator
from django.utils import timezone

from algorithm.rules import Rules


class Doctor(models.Model):
    DOCTOR, MANAGER, ADMIN = 0, 1, 2
    ROLE_CHOICES = [(DOCTOR, 'Doctor'), (MANAGER, 'Team manager'), (ADMIN, 'Admin')]

    doctor_id = models.AutoField(primary_key=True)
    role = models.IntegerField(default=DOCTOR, choices=ROLE_CHOICES)
    name = models.CharField(max_length=100)
    email = models.EmailField(unique=True)
    is_active = models.BooleanField(default=True)
    # The secret in the address of their calendar feed. Empty until they turn it on.
    calendar_token = models.CharField(max_length=64, unique=True, null=True, blank=True)

    # Streaks a doctor arrives with. Only used until they appear on a generated roster.
    no_of_consecutive_working_days = models.IntegerField(default=0)
    no_of_consecutive_night_shifts = models.IntegerField(default=0)  
    no_of_consecutive_offs = models.IntegerField(default=0)  
    worked_last_shift = models.BooleanField(default=False)

    # Unused: totals are now calculated from rosters. Kept so no stored data is lost.
    total_no_of_shifts = models.IntegerField(default=0)
    no_of_night_shifts = models.IntegerField(default=0)
    no_of_day_shifts = models.IntegerField(default=0)
    no_of_leaves = models.IntegerField(default=0)
    no_of_working_sundays = models.IntegerField(default=0)
    no_of_working_saturday = models.IntegerField(default=0)

    # Lets Django REST Framework treat a Doctor as the request's user
    is_authenticated = True

    @property
    def is_manager(self):
        return self.role in (self.MANAGER, self.ADMIN)

    @property
    def is_admin(self):
        return self.role == self.ADMIN

    def __str__(self):
        return self.name


class SchedulingRules(models.Model):
    """The limits used to build and check rosters. There is only ever one row."""
    min_shifts_per_month = models.PositiveSmallIntegerField(default=Rules.min_shifts_per_month)
    max_shifts_per_month = models.PositiveSmallIntegerField(default=Rules.max_shifts_per_month)
    max_day_shifts_per_month = models.PositiveSmallIntegerField(default=Rules.max_day_shifts_per_month)
    max_night_shifts_per_month = models.PositiveSmallIntegerField(default=Rules.max_night_shifts_per_month)
    max_consecutive_days = models.PositiveSmallIntegerField(default=Rules.max_consecutive_days, validators=[MinValueValidator(1)])
    max_consecutive_nights = models.PositiveSmallIntegerField(default=Rules.max_consecutive_nights, validators=[MinValueValidator(1)])
    max_consecutive_offs = models.PositiveSmallIntegerField(default=Rules.max_consecutive_offs, validators=[MinValueValidator(1)])
    max_saturdays_per_month = models.PositiveSmallIntegerField(default=Rules.max_saturdays_per_month)
    max_sundays_per_month = models.PositiveSmallIntegerField(default=Rules.max_sundays_per_month)

    @classmethod
    def load(cls):
        return cls.objects.get_or_create(pk=1)[0]

    def as_rules(self):
        return Rules(**{name: getattr(self, name) for name in Rules.__dataclass_fields__})


class AlgoPlan(models.Model):
    roster_id = models.AutoField(primary_key=True)
    month = models.PositiveSmallIntegerField()
    year = models.PositiveIntegerField()
    start_date = models.PositiveSmallIntegerField()
    end_date = models.PositiveSmallIntegerField()

    DRAFT, PUBLISHED = 'draft', 'published'
    status = models.CharField(max_length=10, choices=[(DRAFT, 'Draft'), (PUBLISHED, 'Published')], default=DRAFT)
    # Goes up with every change, so someone working from an old copy can't overwrite a newer one
    version = models.PositiveIntegerField(default=1)

    class Meta:
        ordering = ['year', 'month', 'start_date']

    @property
    def is_published(self):
        return self.status == self.PUBLISHED

    @property
    def sort_key(self):
        return (self.year, self.month, self.start_date)

    def date(self, day):
        return datetime.date(self.year, self.month, day)

    def __str__(self):
        return f'{self.start_date}-{self.end_date} {calendar.month_abbr[self.month]} {self.year}'

class OTP(models.Model):
    doctor = models.ForeignKey(Doctor, on_delete=models.CASCADE)
    otp = models.CharField(max_length=6)
    timestamp = models.DateTimeField(default=timezone.now)
    attempts = models.PositiveSmallIntegerField(default=0)

    def __str__(self):
        return f"OTP for {self.doctor.email}"

class Team(models.Model):
    doctor = models.ForeignKey(Doctor, on_delete=models.CASCADE)
    roster_id = models.ForeignKey(AlgoPlan, on_delete=models.CASCADE)
    team_id = models.CharField(max_length=50)

    class Meta:
        unique_together = ('doctor', 'roster_id')

class OffRequest(models.Model):
    TYPE_CHOICES = [
        ('off', 'Off'),
        ('leave', 'Leave'),
    ]
    PENDING, APPROVED, REJECTED = 'pending', 'approved', 'rejected'
    STATUS_CHOICES = [(PENDING, 'Pending'), (APPROVED, 'Approved'), (REJECTED, 'Rejected')]

    doctor = models.ForeignKey(Doctor, on_delete=models.CASCADE)
    date = models.IntegerField()
    month = models.PositiveSmallIntegerField()
    year = models.PositiveIntegerField()
    type = models.CharField(max_length=10, choices=TYPE_CHOICES, default='off')
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default=PENDING)
    reason = models.CharField(max_length=300, blank=True)
    reviewed_by = models.ForeignKey(Doctor, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')

    class Meta:
        unique_together = ('doctor', 'date', 'month', 'year')

    
class Roster(models.Model):
    roster_id = models.ForeignKey(AlgoPlan, on_delete=models.CASCADE)
    date = models.IntegerField()
    day_shift_doctors = models.JSONField(default=list)
    night_shift_doctors = models.JSONField(default=list)

class WorkHistory(models.Model):
    """Unused: history is now calculated from rosters. Kept so no stored data is lost."""
    doctor = models.ForeignKey(Doctor, on_delete=models.CASCADE)
    roster_id = models.ForeignKey(AlgoPlan, on_delete=models.CASCADE)
    no_of_consecutive_working_days = models.IntegerField(default=0)
    no_of_consecutive_night_shifts = models.IntegerField(default=0)  
    no_of_consecutive_offs = models.IntegerField(default=0)  
    worked_last_shift = models.BooleanField(default=False)
    total_no_of_shifts = models.IntegerField(default=0)
    no_of_night_shifts = models.IntegerField(default=0)
    no_of_day_shifts = models.IntegerField(default=0)
    no_of_leaves = models.IntegerField(default=0)
    no_of_working_sundays = models.IntegerField(default=0)
    no_of_working_saturday = models.IntegerField(default=0)

    class Meta:
        unique_together = ('doctor', 'roster_id')

class Dependents(models.Model):
    roster_id = models.ForeignKey(AlgoPlan, on_delete=models.CASCADE)
    doctor = models.ForeignKey(Doctor, on_delete=models.CASCADE)
    dep_start = models.IntegerField()
    dep_end = models.IntegerField()

    class Meta:
        unique_together = ('doctor', 'roster_id')


class RosterChange(models.Model):
    """One saved version of a roster, with who made it and what moved."""
    plan = models.ForeignKey(AlgoPlan, on_delete=models.CASCADE, related_name='changes')
    actor = models.ForeignKey(Doctor, null=True, on_delete=models.SET_NULL, related_name='+')
    action = models.CharField(max_length=100)
    details = models.JSONField(default=list)  # readable lines, e.g. "3 day: +Dr. A, -Dr. B"
    roster = models.JSONField(default=dict)  # the whole roster after this change
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-id']


class ShiftSwap(models.Model):
    """A doctor asking a teammate to take a shift, optionally in exchange for one of theirs."""
    PENDING, ACCEPTED, APPROVED = 'pending', 'accepted', 'approved'
    DECLINED, REJECTED, CANCELLED = 'declined', 'rejected', 'cancelled'
    STATUS_CHOICES = [
        (PENDING, 'Waiting for colleague'), (ACCEPTED, 'Waiting for manager'), (APPROVED, 'Approved'),
        (DECLINED, 'Declined'), (REJECTED, 'Rejected'), (CANCELLED, 'Cancelled'),
    ]
    SHIFT_CHOICES = [('day', 'Day'), ('night', 'Night')]

    plan = models.ForeignKey(AlgoPlan, on_delete=models.CASCADE)
    requester = models.ForeignKey(Doctor, on_delete=models.CASCADE, related_name='swaps_requested')
    requester_date = models.PositiveSmallIntegerField()
    requester_shift = models.CharField(max_length=5, choices=SHIFT_CHOICES)
    target = models.ForeignKey(Doctor, on_delete=models.CASCADE, related_name='swaps_received')
    target_date = models.PositiveSmallIntegerField(null=True, blank=True)
    target_shift = models.CharField(max_length=5, choices=SHIFT_CHOICES, null=True, blank=True)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default=PENDING)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-id']


class Notification(models.Model):
    doctor = models.ForeignKey(Doctor, on_delete=models.CASCADE, related_name='notifications')
    message = models.CharField(max_length=500)
    read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-id']

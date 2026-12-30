import datetime
import logging
import secrets

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.decorators.http import require_safe
from rest_framework import generics, status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from . import services
from .authentication import IsAdmin, IsManager
from .models import (
    OTP, AlgoPlan, Dependents, Doctor, OffRequest, RosterChange, SchedulingRules, ShiftSwap, Team,
)
from .notifications import notify, notify_managers
from .serializers import (
    DependentSerializer, DoctorNameSerializer, DoctorSerializer, NotificationSerializer, OffRequestCreateSerializer,
    OffRequestSerializer, PlanCreateSerializer, PlanSerializer, RosterChangeSerializer, SchedulingRulesSerializer,
    ShiftSwapSerializer, TeamAssignmentSerializer, check_dependents, check_no_repeats,
)
from .utils import generate_jwt, generate_otp

logger = logging.getLogger(__name__)

OTP_LIFETIME = datetime.timedelta(minutes=10)
OTP_RESEND_AFTER = datetime.timedelta(seconds=30)
OTP_MAX_ATTEMPTS = 5
# Per account over an hour, however many codes are requested
OTP_MAX_ATTEMPTS_PER_HOUR = 10


def wants_force(request):
    return request.data.get('force') is True


# Signing in

class SendOTPView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = 'otp'

    def post(self, request):
        # The same answer whether or not the email exists, so it can't be used to look up staff
        response = Response({'message': 'If that email is registered, a code is on its way.'})
        doctor = Doctor.objects.filter(email__iexact=str(request.data.get('email', '')).strip(), is_active=True).first()
        if doctor is None:
            return response
        if OTP.objects.filter(doctor=doctor, timestamp__gt=timezone.now() - OTP_RESEND_AFTER).exists():
            return response

        # Recent codes are kept, though only the newest works, to count wrong tries across them
        OTP.objects.filter(doctor=doctor, timestamp__lt=timezone.now() - datetime.timedelta(hours=1)).delete()
        otp = OTP.objects.create(doctor=doctor, otp=generate_otp())
        try:
            send_mail('ShiftWise OTP Code', f'Your OTP for ShiftWise is {otp.otp}', settings.DEFAULT_FROM_EMAIL, [doctor.email])
        except Exception:
            logger.exception('Could not send an OTP email')
            otp.delete()
            return Response({'detail': 'The code could not be sent. Please try again.'}, status=status.HTTP_502_BAD_GATEWAY)
        return response


class VerifyOTPView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = 'otp'

    def post(self, request):
        invalid = Response(
            {'detail': 'That code is wrong or has expired. After too many wrong tries you need to wait an hour.'},
            status=status.HTTP_400_BAD_REQUEST,
        )
        with transaction.atomic():
            doctor = Doctor.objects.select_for_update().filter(
                email__iexact=str(request.data.get('email', '')).strip(), is_active=True,
            ).first()
            now = timezone.now()
            recent = list(OTP.objects.filter(doctor=doctor, timestamp__gt=now - datetime.timedelta(hours=1)).order_by('-id'))
            if not doctor or not recent or sum(otp.attempts for otp in recent) >= OTP_MAX_ATTEMPTS_PER_HOUR:
                return invalid
            otp = recent[0]
            if otp.timestamp < now - OTP_LIFETIME or otp.attempts >= OTP_MAX_ATTEMPTS:
                return invalid
            if not secrets.compare_digest(otp.otp.encode(), str(request.data.get('otp', '')).encode()):
                otp.attempts += 1
                otp.save()
                return invalid
            OTP.objects.filter(doctor=doctor).delete()  # codes work once
        return Response({'token': generate_jwt(doctor, remember=request.data.get('remember') is True)})


# Doctors and rules

class DoctorListView(APIView):
    def get_permissions(self):
        return [IsAuthenticated()] if self.request.method == 'GET' else [IsAdmin()]

    def get(self, request):
        # Former doctors are only included for old rosters that still name them
        doctors = Doctor.objects.order_by('name')
        if request.query_params.get('all') != 'true':
            doctors = doctors.filter(is_active=True)
        serializer = DoctorSerializer if request.user.is_admin else DoctorNameSerializer
        return Response(serializer(doctors, many=True).data)

    def post(self, request):
        # Adding someone who left before brings their account back
        former = Doctor.objects.filter(email__iexact=str(request.data.get('email', '')).strip(), is_active=False).first()
        serializer = DoctorSerializer(former, data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(DoctorSerializer(serializer.save(is_active=True)).data, status=status.HTTP_201_CREATED)


class DoctorDetailView(APIView):
    permission_classes = [IsAdmin]

    def patch(self, request, doctor_id):
        doctor = get_object_or_404(Doctor, pk=doctor_id, is_active=True)
        serializer = DoctorSerializer(doctor, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)

    @transaction.atomic
    def delete(self, request, doctor_id):
        """Deactivate rather than delete, so past rosters keep their names."""
        doctor = get_object_or_404(Doctor, pk=doctor_id, is_active=True)
        if doctor == request.user:
            raise ValidationError({'detail': 'You cannot remove your own account.'})
        today = timezone.localdate()
        upcoming = [
            team.roster_id for team in Team.objects.filter(doctor=doctor).select_related('roster_id')
            if team.roster_id.date(team.roster_id.end_date) >= today
        ]
        if upcoming:
            names = ', '.join(str(plan) for plan in upcoming)
            raise ValidationError({'detail': f'{doctor.name} is on a team for {names}. Take them off it first.'})
        doctor.is_active = False
        doctor.role = Doctor.DOCTOR
        doctor.save()
        return Response(status=status.HTTP_204_NO_CONTENT)


class SchedulingRulesView(generics.RetrieveUpdateAPIView):
    serializer_class = SchedulingRulesSerializer
    permission_classes = [IsManager]

    def get_object(self):
        return SchedulingRules.load()


# Periods and rosters

class PlanListView(APIView):
    def get_permissions(self):
        return [IsAuthenticated()] if self.request.method == 'GET' else [IsManager()]

    def get(self, request):
        """Current and upcoming periods, or finished ones with ?past=true. Doctors only see published ones."""
        plans = AlgoPlan.objects.all()
        if not (request.user.is_manager and request.query_params.get('drafts') == 'true'):
            plans = plans.filter(status=AlgoPlan.PUBLISHED)
        today = timezone.localdate()
        if request.query_params.get('past') == 'true':
            past = [plan for plan in plans if plan.date(plan.end_date) < today]
            return Response({'plans': PlanSerializer(reversed(past), many=True).data})
        current = [plan for plan in plans if plan.date(plan.end_date) >= today]
        latest = AlgoPlan.objects.last()
        return Response({
            'plans': PlanSerializer(current, many=True).data,
            'latest': PlanSerializer(latest).data if latest else None,
        })

    @transaction.atomic
    def post(self, request):
        serializer = PlanCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        teams, dependents = data.pop('teams'), data.pop('dependents', [])
        plan = AlgoPlan.objects.create(**data)
        services.set_teams(plan, teams, request.user, dependents=dependents)
        return Response(PlanSerializer(plan).data, status=status.HTTP_201_CREATED)


def plan_details(plan, user):
    roster = services.read_roster(plan)
    members = Team.objects.filter(roster_id=plan).select_related('doctor').order_by('team_id', 'doctor__name')
    details = {
        **PlanSerializer(plan).data,
        'teams': [{'doctor': m.doctor_id, 'name': m.doctor.name, 'team_id': m.team_id} for m in members],
        'roster': [{'date': day, **shifts} for day, shifts in sorted(roster.items())],
    }
    if user.is_manager:
        details['dependents'] = DependentSerializer(Dependents.objects.filter(roster_id=plan), many=True).data
        details['issues'] = services.find_issues(plan, roster) if roster else []
        details['balance'] = services.shift_balance(plan, roster) if roster else []
        details['pending_requests'] = OffRequest.objects.filter(
            year=plan.year, month=plan.month, date__range=(plan.start_date, plan.end_date), status=OffRequest.PENDING,
        ).count()
    return details


class PlanDetailView(APIView):
    def get_permissions(self):
        return [IsAuthenticated()] if self.request.method == 'GET' else [IsManager()]

    def get(self, request, plan_id):
        plans = AlgoPlan.objects.all() if request.user.is_manager else AlgoPlan.objects.filter(status=AlgoPlan.PUBLISHED)
        return Response(plan_details(get_object_or_404(plans, pk=plan_id), request.user))

    def delete(self, request, plan_id):
        plan = get_object_or_404(AlgoPlan, pk=plan_id)
        if plan.is_published:
            raise ValidationError({'detail': 'A published period cannot be deleted.'})
        plan.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class PlanActionView(APIView):
    """Base for manager actions on one plan: one transaction, with the plan locked."""
    permission_classes = [IsManager]

    def act(self, request, plan):
        raise NotImplementedError

    @transaction.atomic
    def post(self, request, plan_id, **kwargs):
        plan = get_object_or_404(AlgoPlan.objects.select_for_update(), pk=plan_id)
        if request.data.get('version', plan.version) != plan.version:
            raise services.PlanChanged()
        self.act(request, plan, **kwargs)
        plan.version += 1
        plan.save()
        return Response(plan_details(plan, request.user))


class GenerateView(PlanActionView):
    def act(self, request, plan):
        if plan.is_published:
            raise ValidationError({'detail': 'This roster is published. Edit it instead of generating a new one.'})
        services.generate(plan, request.user)


class RosterCheckView(APIView):
    """Check an unsaved roster."""
    permission_classes = [IsManager]

    def post(self, request, plan_id):
        plan = get_object_or_404(AlgoPlan, pk=plan_id)
        return Response({'issues': services.find_issues(plan, services.parse_roster(plan, request.data.get('roster')))})


class FindCoverView(APIView):
    """Who could take a shift in an unsaved roster."""
    permission_classes = [IsManager]

    def post(self, request, plan_id):
        plan = get_object_or_404(AlgoPlan, pk=plan_id)
        roster = services.parse_roster(plan, request.data.get('roster'))
        day, shift = request.data.get('date'), request.data.get('shift')
        if day not in roster or shift not in roster[day]:
            raise ValidationError({'detail': 'Choose a shift within the period.'})
        return Response({'options': services.find_cover(plan, roster, day, shift, request.data.get('team'))})


class RosterSaveView(PlanActionView):
    def act(self, request, plan):
        roster = services.parse_roster(plan, request.data.get('roster'))
        if plan.is_published:  # drafts can be saved half-finished
            services.require_valid(plan, roster, wants_force(request))
        services.save_roster(plan, roster, request.user, 'Edited by hand')


class PublishView(PlanActionView):
    def act(self, request, plan):
        if plan.is_published:
            raise ValidationError({'detail': 'This roster is already published.'})
        roster = services.read_roster(plan)
        if not roster:
            raise ValidationError({'detail': 'Generate a roster first.'})
        services.require_valid(plan, roster, wants_force(request))
        plan.status = AlgoPlan.PUBLISHED
        RosterChange.objects.create(plan=plan, actor=request.user, action='Published', roster=roster)
        members = [m.doctor for m in Team.objects.filter(roster_id=plan).select_related('doctor')]
        notify(members, f'The roster for {plan} is ready.')


class PlanTeamsView(PlanActionView):
    def act(self, request, plan):
        """Replace the teams and, if given, who on them is dependent."""
        teams = TeamAssignmentSerializer(data=request.data.get('teams'), many=True, allow_empty=False)
        teams.is_valid(raise_exception=True)
        check_no_repeats(teams.validated_data)
        dependents = None
        if 'dependents' in request.data:
            serializer = DependentSerializer(data=request.data['dependents'], many=True)
            serializer.is_valid(raise_exception=True)
            dependents = serializer.validated_data
            check_dependents(dependents, plan.start_date, plan.end_date, {t['doctor'].pk for t in teams.validated_data})
        services.set_teams(plan, teams.validated_data, request.user, dependents=dependents, force=wants_force(request))


class PlanHistoryView(generics.ListAPIView):
    serializer_class = RosterChangeSerializer
    permission_classes = [IsManager]

    def get_queryset(self):
        return RosterChange.objects.filter(plan_id=self.kwargs['plan_id']).select_related('actor')


class RestoreView(PlanActionView):
    def act(self, request, plan, change_id):
        change = get_object_or_404(RosterChange, pk=change_id, plan=plan)
        # Anyone who has left the teams since then stays off the roster
        members = set(Team.objects.filter(roster_id=plan).values_list('doctor_id', flat=True))
        roster = {
            int(day): {shift: [i for i in ids if i in members] for shift, ids in shifts.items()}
            for day, shifts in change.roster.items()
        }
        if plan.is_published:
            services.require_valid(plan, roster, wants_force(request))
        when = timezone.localtime(change.created_at).strftime('%d %b %H:%M')
        services.save_roster(plan, roster, request.user, f'Restored the version from {when}')


# Time off

class OffRequestListView(APIView):
    def get(self, request):
        """Your own requests, or everyone's current and upcoming ones for managers with ?everyone=true."""
        requests = OffRequest.objects.select_related('doctor')
        if request.query_params.get('everyone') == 'true':
            if not request.user.is_manager:
                raise PermissionDenied()
            today = timezone.localdate()
            requests = [r for r in requests if (r.year, r.month, r.date) >= (today.year, today.month, today.day)]
            effects = services.time_off_effects([r for r in requests if r.status == OffRequest.PENDING])
        else:
            requests = requests.filter(doctor=request.user)
            effects = {}
        requests = sorted(requests, key=lambda r: (r.year, r.month, r.date))
        data = OffRequestSerializer(requests, many=True).data
        return Response([{**row, 'effects': effects.get(row['id'], [])} for row in data])

    @transaction.atomic
    def post(self, request):
        serializer = OffRequestCreateSerializer(data=request.data, context={'today': timezone.localdate()})
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        when = {'month': data['month'], 'year': data['year']}

        existing = OffRequest.objects.filter(doctor=request.user, date__in=data['dates'], **when)
        existing.filter(status=OffRequest.REJECTED).delete()  # a rejected date can be asked for again
        taken = sorted(existing.values_list('date', flat=True))
        if taken:
            raise ValidationError({'detail': f"You already have a request for: {', '.join(map(str, taken))}."})

        OffRequest.objects.bulk_create(
            OffRequest(doctor=request.user, date=day, type=data['type'], reason=data['reason'], **when)
            for day in data['dates']
        )
        days = ', '.join(map(str, data['dates']))
        notify_managers(f"{request.user.name} requested {data['type']} on {days}/{data['month']}/{data['year']}.")
        return Response({'message': 'Request sent for approval.'}, status=status.HTTP_201_CREATED)


class OffRequestsOnDateView(APIView):
    """Who has asked for a given date, so doctors can avoid clashes. Reasons stay private."""

    def get(self, request, year, month, day):
        requests = OffRequest.objects.filter(year=year, month=month, date=day).exclude(status=OffRequest.REJECTED)
        return Response(list(requests.order_by('doctor__name').values_list('doctor__name', flat=True)))


class OffRequestDetailView(APIView):
    def delete(self, request, request_id):
        off_request = get_object_or_404(OffRequest, pk=request_id)
        if not request.user.is_manager:
            if off_request.doctor != request.user:
                raise PermissionDenied()
            if datetime.date(off_request.year, off_request.month, off_request.date) < timezone.localdate():
                raise ValidationError({'detail': 'Past requests cannot be cancelled.'})
        day = f'{off_request.date}/{off_request.month}/{off_request.year}'
        if off_request.doctor == request.user:
            if off_request.status == OffRequest.APPROVED:
                notify_managers(f'{request.user.name} cancelled their approved {off_request.type} on {day}.')
        else:
            notify([off_request.doctor], f'Your {off_request.type} request for {day} was removed.')
        off_request.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class OffRequestReviewView(APIView):
    permission_classes = [IsManager]

    @transaction.atomic
    def post(self, request, request_id):
        new_status = request.data.get('status')
        if new_status not in (OffRequest.APPROVED, OffRequest.REJECTED):
            raise ValidationError({'detail': 'Choose approved or rejected.'})
        off_request = get_object_or_404(OffRequest.objects.select_for_update(), pk=request_id)
        off_request.status = new_status
        off_request.reviewed_by = request.user
        off_request.save()
        day = f'{off_request.date}/{off_request.month}/{off_request.year}'
        notify([off_request.doctor], f'Your {off_request.type} request for {day} was {new_status}.')

        # Approving time off doesn't change a roster that already exists, so point out any clash
        warning = None
        plan = AlgoPlan.objects.filter(
            year=off_request.year, month=off_request.month,
            start_date__lte=off_request.date, end_date__gte=off_request.date,
        ).first()
        if plan and new_status == OffRequest.APPROVED:
            shifts = services.read_roster(plan).get(off_request.date, {})
            if any(off_request.doctor_id in ids for ids in shifts.values()):
                warning = f'{off_request.doctor.name} is already on the roster for {day}. Please edit it.'
        return Response({**OffRequestSerializer(off_request).data, 'warning': warning})


# Swaps

class SwapListView(APIView):
    def get(self, request):
        """Your swaps, or for managers with ?review=true the ones waiting for approval."""
        swaps = ShiftSwap.objects.select_related('plan', 'requester', 'target')
        if request.query_params.get('review') == 'true':
            if not request.user.is_manager:
                raise PermissionDenied()
            swaps = swaps.filter(status=ShiftSwap.ACCEPTED)
        else:
            swaps = swaps.filter(requester=request.user) | swaps.filter(target=request.user)
        return Response(ShiftSwapSerializer(swaps[:50], many=True).data)

    @transaction.atomic
    def post(self, request):
        serializer = ShiftSwapSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        swap = ShiftSwap(requester=request.user, **serializer.validated_data)
        check_swap_is_open(swap)
        if swap.target == swap.requester:
            raise ValidationError({'detail': 'Choose a colleague to swap with.'})
        services.swapped_roster(swap)
        if ShiftSwap.objects.filter(
            plan=swap.plan, requester=swap.requester, requester_date=swap.requester_date,
            status__in=(ShiftSwap.PENDING, ShiftSwap.ACCEPTED),
        ).exists():
            raise ValidationError({'detail': 'You already have an open swap for this shift.'})
        swap.save()
        notify([swap.target], f'{swap.requester.name} asked you to {describe_swap(swap)}.')
        return Response(ShiftSwapSerializer(swap).data, status=status.HTTP_201_CREATED)


class SwapOptionsView(APIView):
    """Who could take one of your shifts, for ?plan=&date=&shift=."""

    def get(self, request):
        try:
            plan_id, day = int(request.query_params.get('plan')), int(request.query_params.get('date'))
        except (TypeError, ValueError):
            raise ValidationError({'detail': 'Choose a shift to swap.'})
        plan = get_object_or_404(AlgoPlan, pk=plan_id, status=AlgoPlan.PUBLISHED)
        shift = request.query_params.get('shift')
        check_swap_is_open(ShiftSwap(plan=plan, requester=request.user, requester_date=day, requester_shift=shift))
        return Response({'options': services.find_swaps(plan, request.user, day, shift, timezone.localdate())})


def describe_swap(swap):
    text = f'take their {swap.requester_shift} shift on {swap.requester_date}/{swap.plan.month}'
    if swap.target_date:
        text += f' in return for your {swap.target_shift} shift on {swap.target_date}/{swap.plan.month}'
    return text


def check_swap_is_open(swap):
    if not swap.plan.is_published:
        raise ValidationError({'detail': 'Shifts can only be swapped once the roster is published.'})
    dates = [swap.requester_date] + ([swap.target_date] if swap.target_date else [])
    if any(not swap.plan.start_date <= day <= swap.plan.end_date for day in dates):
        raise ValidationError({'detail': 'Choose dates within the period.'})
    if any(swap.plan.date(day) < timezone.localdate() for day in dates):
        raise ValidationError({'detail': 'Past shifts cannot be swapped.'})


class SwapActionView(APIView):
    """
    accept / decline: the colleague. cancel: the requester.
    approve / reject: a manager, once the colleague has accepted.
    """
    TRANSITIONS = {
        'accept': (ShiftSwap.PENDING, ShiftSwap.ACCEPTED),
        'decline': (ShiftSwap.PENDING, ShiftSwap.DECLINED),
        'approve': (ShiftSwap.ACCEPTED, ShiftSwap.APPROVED),
        'reject': (ShiftSwap.ACCEPTED, ShiftSwap.REJECTED),
    }

    @transaction.atomic
    def post(self, request, swap_id, action):
        swap = get_object_or_404(ShiftSwap.objects.select_for_update(), pk=swap_id)
        allowed = {
            'accept': request.user == swap.target, 'decline': request.user == swap.target,
            'cancel': request.user == swap.requester,
            'approve': request.user.is_manager, 'reject': request.user.is_manager,
        }
        if not allowed[action]:
            raise PermissionDenied()

        if action == 'cancel':
            valid, swap_status = swap.status in (ShiftSwap.PENDING, ShiftSwap.ACCEPTED), ShiftSwap.CANCELLED
        else:
            needed, swap_status = self.TRANSITIONS[action]
            valid = swap.status == needed
        if not valid:
            raise ValidationError({'detail': f'This swap is already {swap.status}.'})

        if action in ('accept', 'approve'):
            check_swap_is_open(swap)
            plan = AlgoPlan.objects.select_for_update().get(pk=swap.plan_id)
            roster = services.swapped_roster(swap)
        if action == 'approve':
            # Tells both doctors about their changed shifts
            services.approve_swap(swap, roster, request.user, wants_force(request))
            plan.version += 1
            plan.save()

        swap.status = swap_status
        swap.save()

        if action == 'accept':
            notify([swap.requester], f'{swap.target.name} accepted your swap. It now needs a manager to approve it.')
            notify_managers(f'{swap.requester.name} and {swap.target.name} want to swap shifts.')
        elif action == 'decline':
            notify([swap.requester], f'{swap.target.name} declined your swap.')
        elif action == 'reject':
            notify([swap.requester, swap.target], f'The swap between {swap.requester.name} and {swap.target.name} was rejected.')
        return Response(ShiftSwapSerializer(swap).data)


# Calendar

class CalendarLinkView(APIView):
    """Your private calendar feed. POST makes a new address, which stops the old one working."""

    def get(self, request):
        return Response({'token': request.user.calendar_token})

    def post(self, request):
        return self.save(request.user, secrets.token_urlsafe(32))

    def delete(self, request):
        return self.save(request.user, None)

    def save(self, doctor, token):
        doctor.calendar_token = token
        doctor.save(update_fields=['calendar_token'])
        return Response({'token': token})


@require_safe
def calendar_feed(request, token):
    """Read by calendar apps, which can't sign in: the secret in the address is the only check."""
    doctor = get_object_or_404(Doctor, calendar_token=token, is_active=True)
    response = HttpResponse(services.calendar_for(doctor, timezone.localdate()), content_type='text/calendar; charset=utf-8')
    response['Cache-Control'] = 'private, no-cache'
    return response


# Notifications

class NotificationListView(APIView):
    def get(self, request):
        notifications = request.user.notifications.all()
        return Response({
            'unread': notifications.filter(read=False).count(),
            'items': NotificationSerializer(notifications[:20], many=True).data,
        })

    def post(self, request):
        """Mark everything as read."""
        request.user.notifications.filter(read=False).update(read=True)
        return Response({'unread': 0})

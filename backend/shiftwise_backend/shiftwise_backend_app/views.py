# shiftwise_backend_app/views.py

import os
import sys
import calendar


from django.conf import settings
from django.core.mail import send_mail
from django.http import Http404, JsonResponse
from django.utils import timezone
from rest_framework import generics, status
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.views import APIView
from django.shortcuts import get_object_or_404
from django.db import transaction
from django.db.models import F

from .authentication import verify_jwt
from .models import Doctor, Team, OffRequest, OTP, Roster, AlgoPlan, WorkHistory, Dependents
from .serializers import DoctorSerializer, TeamSerializer, OffRequestSerializer, RosterSerializer, AlgoPlanSerializer, DependentsSerializer, WorkHistorySerializer
from .utils import generate_jwt,generate_otp

from datetime import date, datetime, timedelta
from calendar import monthrange

# Adjusting the system path for algorithm imports
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '../algorithm')))
from main import generate_roster, check_roster

from rest_framework import generics
from datetime import datetime, timedelta
from .models import AlgoPlan
from .serializers import AlgoPlanSerializer
from django.db.models import Q

def get_period_requests(doctor, plan):
    """
    Return (blocked_dates, no_of_leaves) for a doctor within a plan's period.

    Both 'off' and 'leave' requests block a date from being scheduled, but only
    'leave' requests count towards the doctor's leave total.
    """
    requests = list(OffRequest.objects.filter(
        doctor=doctor,
        year=plan.year,
        month=plan.month,
        date__gte=plan.start_date,
        date__lte=plan.end_date,
    ))
    blocked_dates = [req.date for req in requests]
    no_of_leaves = sum(1 for req in requests if req.type == 'leave')
    return blocked_dates, no_of_leaves


def adjust_leaves(doctor, plan, delta):
    """
    Propagate a change in leaves taken during `plan` to the doctor's later
    WorkHistory rows in the same month, and to the doctor's running total if
    their latest plan is still in that month.
    """
    later_histories = WorkHistory.objects.filter(
        doctor=doctor,
        roster_id__year=plan.year,
        roster_id__month=plan.month,
        roster_id__roster_id__gt=plan.roster_id,
    )
    for history in later_histories:
        history.no_of_leaves = max(0, history.no_of_leaves + delta)
        history.save()

    latest_history = WorkHistory.objects.filter(doctor=doctor).order_by('-roster_id').first()
    if latest_history:
        latest_plan = latest_history.roster_id
        if latest_plan.month == plan.month and latest_plan.year == plan.year:
            doctor.no_of_leaves = max(0, doctor.no_of_leaves + delta)
            doctor.save()


def off_team_leaves(doctor, plan):
    """
    Extra leaves a doctor is charged for being off the team for a whole period,
    on top of the leave requests already counted for that period.
    """
    _, no_of_leaves = get_period_requests(doctor, plan)
    return plan.end_date - plan.start_date + 1 - no_of_leaves


def leave_request_affects_history(doctor, date, month, year):
    """
    Return the generated plan whose leave counts depend on this leave date, or
    None. Doctors not on the plan's team are already charged the full period.
    """
    plan = AlgoPlan.objects.filter(
        month=month, year=year, start_date__lte=date, end_date__gte=date,
    ).first()
    if (
        plan
        and Roster.objects.filter(roster_id=plan).exists()
        and WorkHistory.objects.filter(doctor=doctor, roster_id=plan).exists()
        and Team.objects.filter(doctor=doctor, roster_id=plan).exists()
    ):
        return plan
    return None


class AlgoPlanManagerView(generics.ListAPIView):
    serializer_class = AlgoPlanSerializer

    def get_queryset(self):
        current_date = datetime.now().date()

        current_day = current_date.day
        current_month = current_date.month
        current_year = current_date.year
        filtered_plans = AlgoPlan.objects.filter(
                    Q(
                        year__gt=current_year,
                    ) |
                    Q(
                        month__gt=current_month,
                        year=current_year,
                    ) |
                    Q(
                        year = current_year,
                        month = current_month,
                        end_date__gte = current_day,
                    )
                )

        return filtered_plans
    
class AlgoPlanFilterView(generics.ListAPIView):
    serializer_class = AlgoPlanSerializer

    def get_queryset(self):
        current_date = datetime.now().date()
        three_days_after = current_date + timedelta(days=3)

        current_day = current_date.day
        end_day = three_days_after.day
        current_month = current_date.month
        end_month = three_days_after.month
        current_year = current_date.year
        end_year = three_days_after.year

        # Handle single month/year or cross-month/year filtering
        if current_year == end_year:
            if current_month == end_month:
                # Same month and year
                filtered_plans = AlgoPlan.objects.filter(
                    start_date__lte=end_day,
                    end_date__gte=current_day,
                    month=current_month,
                    year=current_year
                )
            else:
                # Cross month within the same year
                filtered_plans = AlgoPlan.objects.filter(
                    Q(
                        month=current_month,
                        year=current_year,
                        start_date__lte=end_day,
                        end_date__gte=current_day,
                    ) |
                    Q(
                        month=end_month,
                        year=current_year,
                        start_date__lte=end_day,
                        end_date__gte=current_day,
                    )
                )
        else:   
            # Cross into a new year
            filtered_plans = AlgoPlan.objects.filter(
                Q(
                    month=current_month,
                    start_date__lte=end_day,
                    end_date__gte=current_day,
                    year=current_year,
                ) |
                Q(
                    month=end_month,
                    start_date__lte=end_day,
                    end_date__gte=current_day,
                    year=end_year,
                )
            )

        return filtered_plans
    
class AlgoPlanCreateView(generics.CreateAPIView):
    queryset = AlgoPlan.objects.all()
    serializer_class = AlgoPlanSerializer

    def perform_create(self, serializer):
        algo_plan = serializer.save()

        if algo_plan.start_date == 1:
            doctors = Doctor.objects.all()

            for doctor in doctors:
                # Reset doctor's shift data
                doctor.total_no_of_shifts = 0
                doctor.no_of_night_shifts = 0
                doctor.no_of_day_shifts = 0
                doctor.no_of_leaves = 0
                doctor.no_of_working_sundays = 0
                doctor.no_of_working_saturday = 0
                doctor.save()

class AlgoPlanListView(generics.ListAPIView):
    queryset = AlgoPlan.objects.all()
    serializer_class = AlgoPlanSerializer

class AlgoPlanListByIDView(generics.ListAPIView):
    serializer_class = AlgoPlanSerializer

    def get_queryset(self):
        roster_id = self.kwargs['roster_id']
        return AlgoPlan.objects.filter(roster_id=roster_id)

class DependentsCreateView(generics.CreateAPIView):
    queryset = Dependents.objects.all()
    serializer_class = DependentsSerializer

    def create(self, request, *args, **kwargs):
        # Handle multiple dependent objects
        serializer = self.get_serializer(data=request.data, many=True)
        serializer.is_valid(raise_exception=True)
        self.perform_create(serializer)
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    def perform_create(self, serializer):
        serializer.save()

class DependentsByRosterAPIView(generics.ListAPIView):
    serializer_class = DependentsSerializer

    def get_queryset(self):
        roster_id = self.kwargs['roster_id']
        return Dependents.objects.filter(roster_id=roster_id)

class DeleteAllDependentsByRosterAPIView(APIView):
    def delete(self, request, roster_id):
        deleted_count, _ = Dependents.objects.filter(roster_id=roster_id).delete()
        return Response(
            {"message": f"Deleted {deleted_count} dependents for roster_id {roster_id}."},
            status=status.HTTP_200_OK
        )

# API to create a new doctor
class DoctorCreateView(generics.CreateAPIView):
    queryset = Doctor.objects.all()
    serializer_class = DoctorSerializer

class DoctorCreateWithWorkHistoryView(generics.CreateAPIView):
    serializer_class = DoctorSerializer

    def create(self, request, *args, **kwargs):
        # Step 1: Create the doctor as usual
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        new_doctor = serializer.save()

        # Step 2: Reuse AlgoPlanManagerView logic to get relevant plans
        current_date = datetime.now().date()
        current_day = current_date.day
        current_month = current_date.month
        current_year = current_date.year

        relevant_plans = AlgoPlan.objects.filter(
            Q(year__gt=current_year) |
            Q(month__gt=current_month, year=current_year) |
            Q(year=current_year, month=current_month, end_date__gte=current_day)
        )

        created_workhistories = []

        for plan in relevant_plans:
            roster_exists = Roster.objects.filter(roster_id=plan).exists()

            if roster_exists:
                workhistory, created = WorkHistory.objects.get_or_create(
                    doctor=new_doctor,
                    roster_id=plan,
                    defaults={
                        'no_of_consecutive_working_days': new_doctor.no_of_consecutive_working_days,
                        'no_of_consecutive_night_shifts': new_doctor.no_of_consecutive_night_shifts,
                        'no_of_consecutive_offs': new_doctor.no_of_consecutive_offs,
                        'worked_last_shift': new_doctor.worked_last_shift,
                        'total_no_of_shifts': new_doctor.total_no_of_shifts,
                        'no_of_night_shifts': new_doctor.no_of_night_shifts,
                        'no_of_day_shifts': new_doctor.no_of_day_shifts,
                        'no_of_leaves': new_doctor.no_of_leaves,
                        'no_of_working_sundays': new_doctor.no_of_working_sundays,
                        'no_of_working_saturday': new_doctor.no_of_working_saturday,
                    }
                )
                if created:
                    created_workhistories.append(workhistory.roster_id.roster_id)

        return Response({
            'doctor': DoctorSerializer(new_doctor).data,
            'created_workhistories': created_workhistories
        }, status=status.HTTP_201_CREATED)

# API to get all doctors
class DoctorListView(generics.ListAPIView):
    queryset = Doctor.objects.all()
    serializer_class = DoctorSerializer

# API to update doctor information
class DoctorUpdateView(generics.UpdateAPIView):
    queryset = Doctor.objects.all()
    serializer_class = DoctorSerializer
    lookup_field = 'doctor_id' 

# API to delete a doctor
class DoctorDeleteView(generics.DestroyAPIView):
    queryset = Doctor.objects.all()
    serializer_class = DoctorSerializer
    lookup_field = 'doctor_id' 

class DoctorDetailView(generics.RetrieveAPIView):
    queryset = Doctor.objects.all()
    serializer_class = DoctorSerializer
    lookup_field = 'doctor_id'

# API to create multiple teams
class TeamCreateView(generics.CreateAPIView):
    queryset = Team.objects.all()
    serializer_class = TeamSerializer

    def create(self, request, *args, **kwargs):
        # Validate the input data
        serializer = self.get_serializer(data=request.data, many=True)
        serializer.is_valid(raise_exception=True)
        self.perform_create(serializer)
        return Response(serializer.data, status=status.HTTP_201_CREATED)

# API to get all teams
class TeamListView(generics.ListAPIView):
    queryset = Team.objects.all()
    serializer_class = TeamSerializer

class TeamsByRosterView(generics.ListAPIView):
    serializer_class = TeamSerializer

    def get_queryset(self):
        roster_id = self.kwargs['roster_id']
        return Team.objects.filter(roster_id=roster_id)

class TeamUpdateByCompositeKeyAPIView(generics.UpdateAPIView):
    serializer_class = TeamSerializer

    def get_queryset(self):
        return Team.objects.all()

    def get_object(self):
        doctor_id = self.kwargs['doctor_id']
        roster_id = self.kwargs['roster_id']
        return Team.objects.get(doctor_id=doctor_id, roster_id=roster_id)

class TeamDeleteByCompositeKeyAPIView(generics.DestroyAPIView):
    serializer_class = TeamSerializer

    def get_queryset(self):
        return Team.objects.all()

    def get_object(self):
        doctor_id = self.kwargs['doctor_id']
        roster_id = self.kwargs['roster_id']
        try:
            return Team.objects.get(doctor_id=doctor_id, roster_id=roster_id)
        except Team.DoesNotExist:
            raise NotFound(detail="Team not found for given doctor and roster.")

class DeleteTeamsByRosterView(APIView):
    def delete(self, request, roster_id):
        teams_to_delete = Team.objects.filter(roster_id=roster_id)
        deleted_count = teams_to_delete.count()
        teams_to_delete.delete()
        return Response(
            {"message": f"{deleted_count} team(s) deleted for roster_id {roster_id}."},
            status=status.HTTP_200_OK
        )

# API to create off request
class OffRequestCreateView(generics.CreateAPIView):
    queryset = OffRequest.objects.all()
    serializer_class = OffRequestSerializer

# API to view off request
class OffRequestListView(generics.ListAPIView):
    queryset = OffRequest.objects.all()
    serializer_class = OffRequestSerializer

# API to view off request by date
class OffRequestByDateView(generics.ListAPIView):
    serializer_class = OffRequestSerializer

    def get_queryset(self):
        date = self.kwargs['date']
        return OffRequest.objects.filter(date=date)
    
class OffRequestByDoctorView(generics.ListAPIView):
    serializer_class = OffRequestSerializer

    def get_queryset(self):
        doctor_id = self.kwargs['doctor_id']
        return OffRequest.objects.filter(doctor_id=doctor_id)

# API to delete off request
class OffRequestDeleteView(generics.DestroyAPIView):
    queryset = OffRequest.objects.all()
    serializer_class = OffRequestSerializer

    def get_object(self):
        doctor_id = self.kwargs.get('doctor_id')
        date = self.kwargs.get('date')
        
        try:
            return OffRequest.objects.get(doctor_id=doctor_id, date=date)
        except OffRequest.DoesNotExist:
            raise Http404("Off request not found.")

class OffRequestsByDateRangeView(APIView):
    def get(self, request):
        try:
            start_year = int(request.query_params.get('start_year'))
            start_month = int(request.query_params.get('start_month'))
            start_day = int(request.query_params.get('start_day'))

            end_year = int(request.query_params.get('end_year'))
            end_month = int(request.query_params.get('end_month'))
            end_day = int(request.query_params.get('end_day'))

            start_date = date(start_year, start_month, start_day)
            end_date = date(end_year, end_month, end_day)

            all_requests = OffRequest.objects.all()

            filtered = [
                req for req in all_requests
                if start_date <= date(req.year, req.month, req.date) <= end_date
            ]

            serializer = OffRequestSerializer(filtered, many=True)
            return Response(serializer.data, status=status.HTTP_200_OK)

        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)

# API to generate roster
class RosterView(APIView):
    def post(self, request):
        roster_id = request.data.get('roster_id')
        
        if not roster_id:
            return Response({"error": "roster_id is required"}, status=status.HTTP_400_BAD_REQUEST)
        
        # 1. Fetch AlgoPlan
        algo_plan = get_object_or_404(AlgoPlan, roster_id=roster_id)
        scheduling_month = algo_plan.month
        scheduling_year = algo_plan.year
        start_date = algo_plan.start_date
        end_date = algo_plan.end_date
        
        # 2. Fetch Teams
        team_objs = Team.objects.filter(roster_id=roster_id)
        teams_dict = {}
        for team in team_objs:
            teams_dict.setdefault(team.team_id, []).append(team.doctor.name)
        
        teams = list(teams_dict.values())
        
        # 3. Build doctor_input_details
        doctors = Doctor.objects.filter(doctor_id__in=[team.doctor.doctor_id for team in team_objs])
        
        # Fetch dependents
        dependent_objs = Dependents.objects.filter(roster_id=roster_id)
        dependent_map = {dep.doctor.doctor_id: dep for dep in dependent_objs}
        
        doctor_input_details = {}

        for doctor in doctors:
            off_requested_dates, period_no_of_leaves = get_period_requests(doctor, algo_plan)

            dep = dependent_map.get(doctor.doctor_id)

            doctor_input_details[doctor.name] = {
                "total_no_of_shifts": doctor.total_no_of_shifts,
                "no_of_night_shifts": doctor.no_of_night_shifts,
                "no_of_day_shifts": doctor.no_of_day_shifts,
                "no_of_working_sundays": doctor.no_of_working_sundays,
                "no_of_working_saturday": doctor.no_of_working_saturday,
                "no_of_leaves": doctor.no_of_leaves,
                "period_no_of_leaves": period_no_of_leaves,
                "no_of_consecutive_working_days": doctor.no_of_consecutive_working_days,
                "no_of_consecutive_night_shifts": doctor.no_of_consecutive_night_shifts,
                "no_of_consecutive_offs": doctor.no_of_consecutive_offs,
                "worked_last_shift": doctor.worked_last_shift,
                "off_requested": off_requested_dates,
                "dependent": bool(dep),
                "dep_start": dep.dep_start if dep else 0,
                "dep_end": dep.dep_end if dep else 0,
            }
        # 4. Call generate_roster
        try:
            roster_result, doctor_result = generate_roster(
                scheduling_month,
                scheduling_year,
                start_date,
                end_date,
                teams,
                doctor_input_details
            )
            for doctor in Doctor.objects.all():
                WorkHistory.objects.create(
                    doctor=doctor,
                    roster_id=algo_plan,
                    no_of_consecutive_working_days = doctor.no_of_consecutive_working_days,
                    no_of_consecutive_night_shifts = doctor.no_of_consecutive_night_shifts,
                    no_of_consecutive_offs = doctor.no_of_consecutive_offs,
                    worked_last_shift = doctor.worked_last_shift,
                    total_no_of_shifts=doctor.total_no_of_shifts,
                    no_of_night_shifts=doctor.no_of_night_shifts,
                    no_of_day_shifts=doctor.no_of_day_shifts,
                    no_of_leaves=doctor.no_of_leaves,
                    no_of_working_sundays=doctor.no_of_working_sundays,
                    no_of_working_saturday=doctor.no_of_working_saturday,
                )
            
            # 5. Save the roster into Roster model
            for day, shifts in roster_result.items():
                day_shift_doctors = []
                night_shift_doctors = []

                # Names are given — map back to IDs
                for doctor_name in shifts.get('day', []):
                    doc_obj = Doctor.objects.filter(name=doctor_name).first()
                    if doc_obj:
                        day_shift_doctors.append(doc_obj.doctor_id)
                for doctor_name in shifts.get('night', []):
                    doc_obj = Doctor.objects.filter(name=doctor_name).first()
                    if doc_obj:
                        night_shift_doctors.append(doc_obj.doctor_id)
                
                Roster.objects.create(
                    roster_id=algo_plan,
                    date=day,
                    day_shift_doctors=day_shift_doctors,
                    night_shift_doctors=night_shift_doctors,
                )
            
            # 6. Update each doctor model
            for doctor_obj in Doctor.objects.all():
                if doctor_obj.name in doctor_result:
                    updated_data = doctor_result[doctor_obj.name]
                    doctor_obj.total_no_of_shifts = updated_data.get('total_no_of_shifts', doctor_obj.total_no_of_shifts)
                    doctor_obj.no_of_night_shifts = updated_data.get('no_of_night_shifts', doctor_obj.no_of_night_shifts)
                    doctor_obj.no_of_day_shifts = updated_data.get('no_of_day_shifts', doctor_obj.no_of_day_shifts)
                    doctor_obj.no_of_working_sundays = updated_data.get('no_of_working_sundays', doctor_obj.no_of_working_sundays)
                    doctor_obj.no_of_working_saturday = updated_data.get('no_of_working_saturday', doctor_obj.no_of_working_saturday)
                    doctor_obj.no_of_leaves = updated_data.get('no_of_leaves', doctor_obj.no_of_leaves) + updated_data.get('period_no_of_leaves', 0)
                    doctor_obj.no_of_consecutive_working_days = updated_data.get('no_of_consecutive_working_days', doctor_obj.no_of_consecutive_working_days)
                    doctor_obj.no_of_consecutive_night_shifts = updated_data.get('no_of_consecutive_night_shifts', doctor_obj.no_of_consecutive_night_shifts)
                    doctor_obj.no_of_consecutive_offs = updated_data.get('no_of_consecutive_offs', doctor_obj.no_of_consecutive_offs)
                    doctor_obj.worked_last_shift = updated_data.get('worked_last_shift', doctor_obj.worked_last_shift)
                    doctor_obj.save()
                else:
                    doctor_obj.no_of_leaves += (end_date - start_date + 1)
                    doctor_obj.save()
            
            return Response({"message": "Roster generation completed successfully!"}, status=status.HTTP_200_OK)

        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

class RosterListView(APIView):
    """
    API to get the roster data.
    """

    def get(self, request):
        # Fetch all roster entries from the database
        rosters = Roster.objects.all()

        # Serialize the roster data
        serializer = RosterSerializer(rosters, many=True)

        # Return the serialized data
        return Response(serializer.data, status=status.HTTP_200_OK)

class RosterGenerationCheckView(APIView):
    def post(self, request):
        roster_id = request.data.get('roster_id')
        roster = roster = {int(k): v for k, v in request.data.get('roster', {}).items()}

        if not roster_id:
            return Response({"error": "roster_id is required"}, status=status.HTTP_400_BAD_REQUEST)
        
        # 1. Fetch AlgoPlan
        algo_plan = get_object_or_404(AlgoPlan, roster_id=roster_id)
        scheduling_month = algo_plan.month
        scheduling_year = algo_plan.year
        start_date = algo_plan.start_date
        end_date = algo_plan.end_date
        
        # 2. Fetch Teams
        team_objs = Team.objects.filter(roster_id=roster_id)
        teams_dict = {}
        for team in team_objs:
            teams_dict.setdefault(team.team_id, []).append(team.doctor.name)
        
        teams = list(teams_dict.values())

        print([type(team.doctor) for team in team_objs])

        # 3. Build doctor_input_details
        doctors = WorkHistory.objects.filter(
            roster_id=algo_plan,
            doctor__in=[team.doctor for team in team_objs]
        )

        # Fetch dependents
        dependent_objs = Dependents.objects.filter(roster_id=roster_id)
        dependent_map = {dep.doctor.doctor_id: dep for dep in dependent_objs}
        
        doctor_input_details = {}

        for doctor in doctors:
            off_requested_dates, period_no_of_leaves = get_period_requests(doctor.doctor, algo_plan)

            dep = dependent_map.get(doctor.doctor.doctor_id)

            doctor_input_details[doctor.doctor.name] = {
                "total_no_of_shifts": doctor.total_no_of_shifts,
                "no_of_night_shifts": doctor.no_of_night_shifts,
                "no_of_day_shifts": doctor.no_of_day_shifts,
                "no_of_working_sundays": doctor.no_of_working_sundays,
                "no_of_working_saturday": doctor.no_of_working_saturday,
                "no_of_leaves": doctor.no_of_leaves,
                "period_no_of_leaves": period_no_of_leaves,
                "no_of_consecutive_working_days": doctor.no_of_consecutive_working_days,
                "no_of_consecutive_night_shifts": doctor.no_of_consecutive_night_shifts,
                "no_of_consecutive_offs": doctor.no_of_consecutive_offs,
                "worked_last_shift": doctor.worked_last_shift,
                "off_requested": off_requested_dates,
                "dependent": bool(dep),
                "dep_start": dep.dep_start if dep else 0,
                "dep_end": dep.dep_end if dep else 0,
            }
        print(
                roster,
                teams,
                doctor_input_details,
                scheduling_month,
                scheduling_year,
                start_date,
                end_date
            )

        try:
            message,_ = check_roster(
                roster,
                teams,
                doctor_input_details,
                scheduling_month,
                scheduling_year,
                start_date,
                end_date
            )
            
            return Response({"message": message}, status=status.HTTP_200_OK)

        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class RosterByRosterIDView(generics.ListAPIView):
    serializer_class = RosterSerializer

    def get_queryset(self):
        roster_id = self.kwargs['roster_id']
        return Roster.objects.filter(roster_id=roster_id)

class RosterUpdateView(APIView):
    def post(self, request):
        roster_id = request.data.get('roster_id')
        roster = roster = {int(k): v for k, v in request.data.get('roster', {}).items()}

        if not roster_id:
            return Response({"error": "roster_id is required"}, status=status.HTTP_400_BAD_REQUEST)
        
        if not roster:
            return Response({"error": "roster is required"}, status=status.HTTP_400_BAD_REQUEST)
        
        # 1. Fetch AlgoPlan
        algo_plan = get_object_or_404(AlgoPlan, roster_id=roster_id)
        scheduling_month = algo_plan.month
        scheduling_year = algo_plan.year
        start_date = algo_plan.start_date
        end_date = algo_plan.end_date
        
        # 2. Fetch Teams
        team_objs = Team.objects.filter(roster_id=roster_id)
        teams_dict = {}
        for team in team_objs:
            teams_dict.setdefault(team.team_id, []).append(team.doctor.name)
        
        teams = list(teams_dict.values())


        # 3. Build doctor_input_details
        doctors = WorkHistory.objects.filter(
            roster_id=algo_plan,
            doctor__in=[team.doctor for team in team_objs]
        ) # Plan : fetch from Doctor if not present and also add it WorkHistory or we can do that when teams are edited
        # Fetch dependents
        dependent_objs = Dependents.objects.filter(roster_id=roster_id)
        dependent_map = {dep.doctor.doctor_id: dep for dep in dependent_objs}
        
        doctor_input_details = {}

        for doctor in doctors:
            off_requested_dates, period_no_of_leaves = get_period_requests(doctor.doctor, algo_plan)

            dep = dependent_map.get(doctor.doctor.doctor_id)

            doctor_input_details[doctor.doctor.name] = {
                "total_no_of_shifts": doctor.total_no_of_shifts,
                "no_of_night_shifts": doctor.no_of_night_shifts,
                "no_of_day_shifts": doctor.no_of_day_shifts,
                "no_of_working_sundays": doctor.no_of_working_sundays,
                "no_of_working_saturday": doctor.no_of_working_saturday,
                "no_of_leaves": doctor.no_of_leaves,
                "period_no_of_leaves": period_no_of_leaves,
                "no_of_consecutive_working_days": doctor.no_of_consecutive_working_days,
                "no_of_consecutive_night_shifts": doctor.no_of_consecutive_night_shifts,
                "no_of_consecutive_offs": doctor.no_of_consecutive_offs,
                "worked_last_shift": doctor.worked_last_shift,
                "off_requested": off_requested_dates,
                "dependent": bool(dep),
                "dep_start": dep.dep_start if dep else 0,
                "dep_end": dep.dep_end if dep else 0,
            }

        try:
            _,doctor_result = check_roster(
                roster,
                teams,
                doctor_input_details,
                scheduling_month,
                scheduling_year,
                start_date,
                end_date
            )
            
            Roster.objects.filter(roster_id=algo_plan).delete()

            for day, shifts in roster.items():
                day_shift_doctors = []
                night_shift_doctors = []

                # Names are given — map back to IDs
                for doctor_name in shifts.get('day', []):
                    doc_obj = Doctor.objects.filter(name=doctor_name).first()
                    if doc_obj:
                        day_shift_doctors.append(doc_obj.doctor_id)
                for doctor_name in shifts.get('night', []):
                    doc_obj = Doctor.objects.filter(name=doctor_name).first()
                    if doc_obj:
                        night_shift_doctors.append(doc_obj.doctor_id)
                
                Roster.objects.create(
                    roster_id=algo_plan,
                    date=day,
                    day_shift_doctors=day_shift_doctors,
                    night_shift_doctors=night_shift_doctors,
                )
            
            # 6. Update each doctor model(need to think about this a little bit)
            latest_plan = WorkHistory.objects.order_by('-roster_id').first()
            if latest_plan:
                max_id = latest_plan.roster_id
            else:
                max_id = None  # or handle as needed
            if max_id and roster_id+1<=max_id.roster_id:
                for doctor_name, updated_data in doctor_result.items(): # Plan : doctor_reulst only has docots who are ina team so in case of a doctor bein delted you need to prpagate the leave update so, we will add doctors who arent in a team to the result which jus their existing workhistory
                    doc = Doctor.objects.filter(name=doctor_name).first()
                    algo_plan_1_gt = AlgoPlan.objects.filter(roster_id=roster_id+1).first()
                    doctor_obj = WorkHistory.objects.filter(roster_id=algo_plan_1_gt).filter(doctor=doc).first()
                    if doctor_obj:
                        # update the consecutive values
                        # doctor_obj.no_of_leaves = updated_data.get('no_of_leaves', doctor_obj.no_of_leaves) # Plan : why is this here, does this value ever change to need an update, but regardless it's a delta based one not a continuous one
                        doctor_obj.no_of_consecutive_working_days = updated_data.get('no_of_consecutive_working_days', doctor_obj.no_of_consecutive_working_days)
                        doctor_obj.no_of_consecutive_night_shifts = updated_data.get('no_of_consecutive_night_shifts', doctor_obj.no_of_consecutive_night_shifts)
                        doctor_obj.no_of_consecutive_offs = updated_data.get('no_of_consecutive_offs', doctor_obj.no_of_consecutive_offs)
                        doctor_obj.worked_last_shift = updated_data.get('worked_last_shift', doctor_obj.worked_last_shift)
                        
                        # Calculate deltas for each attribute
                        delta_total_no_of_shifts = updated_data.get('total_no_of_shifts', doctor_obj.total_no_of_shifts) - doctor_obj.total_no_of_shifts
                        delta_no_of_night_shifts = updated_data.get('no_of_night_shifts', doctor_obj.no_of_night_shifts) - doctor_obj.no_of_night_shifts
                        delta_no_of_day_shifts = updated_data.get('no_of_day_shifts', doctor_obj.no_of_day_shifts) - doctor_obj.no_of_day_shifts
                        delta_no_of_working_sundays = updated_data.get('no_of_working_sundays', doctor_obj.no_of_working_sundays) - doctor_obj.no_of_working_sundays
                        delta_no_of_working_saturday = updated_data.get('no_of_working_saturday', doctor_obj.no_of_working_saturday) - doctor_obj.no_of_working_saturday

                        # Apply deltas - add a check to make sure it's not the last period of the month
                        if algo_plan_1_gt.end_date!=monthrange(scheduling_year, scheduling_month)[1]:
                            doctor_obj.total_no_of_shifts += delta_total_no_of_shifts
                            doctor_obj.no_of_night_shifts += delta_no_of_night_shifts
                            doctor_obj.no_of_day_shifts += delta_no_of_day_shifts
                            doctor_obj.no_of_working_sundays += delta_no_of_working_sundays
                            doctor_obj.no_of_working_saturday += delta_no_of_working_saturday

                        doctor_obj.save()

                        last_day_of_month = monthrange(scheduling_year, scheduling_month)[1]

                        if algo_plan_1_gt.end_date!=monthrange(scheduling_year, scheduling_month)[1]:
                            WorkHistory.objects.filter(
                                roster_id__month=scheduling_month,
                                roster_id__year=scheduling_year,
                                roster_id__roster_id__gt=roster_id + 1,
                                doctor=doc
                            ).update(
                                total_no_of_shifts=F('total_no_of_shifts') + delta_total_no_of_shifts,
                                no_of_night_shifts=F('no_of_night_shifts') + delta_no_of_night_shifts,
                                no_of_day_shifts=F('no_of_day_shifts') + delta_no_of_day_shifts,
                                no_of_working_sundays=F('no_of_working_sundays') + delta_no_of_working_sundays,
                                no_of_working_saturday=F('no_of_working_saturday') + delta_no_of_working_saturday,
                            )

                            latest_algo_plan = AlgoPlan.objects.order_by('-roster_id').first()

                            if latest_algo_plan.month == scheduling_month:
                                doc.total_no_of_shifts += delta_total_no_of_shifts
                                doc.no_of_night_shifts += delta_no_of_night_shifts
                                doc.no_of_day_shifts += delta_no_of_day_shifts
                                doc.no_of_working_sundays += delta_no_of_working_sundays
                                doc.no_of_working_saturday += delta_no_of_working_saturday
                                doc.save()
                    else:
                        # Plan : need to write the logic where if it's not the gt WH and no entry in WH+1 then we need to create a row for that doctor, with default values over there 
                        pass       


            elif max_id:
                for doctor_name, updated_data in doctor_result.items():
                    latest_algo_plan = AlgoPlan.objects.order_by('-roster_id').first()
                    doctor_obj = Doctor.objects.filter(name=doctor_name).first()
                    if doctor_obj:
                        if latest_algo_plan.month == scheduling_month:
                            doctor_obj.total_no_of_shifts = updated_data.get('total_no_of_shifts', doctor_obj.total_no_of_shifts)
                            doctor_obj.no_of_night_shifts = updated_data.get('no_of_night_shifts', doctor_obj.no_of_night_shifts)
                            doctor_obj.no_of_day_shifts = updated_data.get('no_of_day_shifts', doctor_obj.no_of_day_shifts)
                            doctor_obj.no_of_working_sundays = updated_data.get('no_of_working_sundays', doctor_obj.no_of_working_sundays)
                            doctor_obj.no_of_working_saturday = updated_data.get('no_of_working_saturday', doctor_obj.no_of_working_saturday)
                            # doctor_obj.no_of_leaves = updated_data.get('no_of_leaves', doctor_obj.no_of_leaves)  # Plan : why is this here
                        doctor_obj.no_of_consecutive_working_days = updated_data.get('no_of_consecutive_working_days', doctor_obj.no_of_consecutive_working_days)
                        doctor_obj.no_of_consecutive_night_shifts = updated_data.get('no_of_consecutive_night_shifts', doctor_obj.no_of_consecutive_night_shifts)
                        doctor_obj.no_of_consecutive_offs = updated_data.get('no_of_consecutive_offs', doctor_obj.no_of_consecutive_offs)
                        doctor_obj.worked_last_shift = updated_data.get('worked_last_shift', doctor_obj.worked_last_shift)
                        doctor_obj.save()
            
            return Response({"message": "Roster update completed successfully!"}, status=status.HTTP_200_OK)

        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

class WorkHistoryByRosterIDView(generics.ListAPIView):
    serializer_class = WorkHistorySerializer

    def get_queryset(self):
        roster_id = self.kwargs['roster_id']
        return WorkHistory.objects.filter(roster_id=roster_id)

@api_view(['POST'])
def send_otp(request):
    email = request.data.get('email')
    
    # Check if doctor exists
    try:
        doctor = Doctor.objects.get(email=email)
    except Doctor.DoesNotExist:
        return JsonResponse({'error': 'Doctor with this email not found'}, status=404)
    
    # Generate OTP
    otp = generate_otp()

    # Remove any previous OTPs for this doctor
    OTP.objects.filter(doctor=doctor).delete()

    # Save the new OTP with timestamp
    OTP.objects.create(doctor=doctor, otp=otp, timestamp=timezone.now())

    # Send the OTP via email (configure email settings in settings.py)
    send_mail(
        'ShiftWise OTP Code',
        f'Your OTP for ShiftWise is {otp}',
        'shiftwise.johns@gmail.com',  # sender's email
        [doctor.email],  # receiver's email
        fail_silently=False,
    )

    return JsonResponse({'message': 'OTP sent to your email'}, status=200)

@api_view(['POST'])
def verify_otp(request):
    email = request.data.get('email')
    otp_input = request.data.get('otp')

    # Check if doctor exists
    try:
        doctor = Doctor.objects.get(email=email)
    except Doctor.DoesNotExist:
        return JsonResponse({'error': 'Doctor with this email not found'}, status=404)
    
    # Check if OTP exists and is valid
    try:
        otp_record = OTP.objects.get(doctor=doctor)
    except OTP.DoesNotExist:
        return JsonResponse({'error': 'OTP not found'}, status=400)

    # Check OTP validity and expiration (e.g., OTP valid for 10 minutes)
    if otp_record.otp != otp_input:
        return JsonResponse({'error': 'Invalid OTP'}, status=400)

    otp_age = timezone.now() - otp_record.timestamp
    if otp_age.total_seconds() > 600:  # 600 seconds = 10 minutes
        return JsonResponse({'error': 'OTP expired'}, status=400)

    # OTP is valid, generate JWT token
    token = generate_jwt(doctor)

    # Set the cookie with the JWT token
    response = JsonResponse({'message': 'OTP verified successfully', 'token': token}, status=200)
    response.set_cookie(
        key='jwt',          # Name of the cookie
        value=token,       # The JWT token to be stored
        httponly=True,     # Prevents JavaScript access
        secure=True,       # Use this in production to ensure it’s sent over HTTPS
        samesite='Lax',    # Adjust according to your CSRF policy
        expires=timezone.now() + timezone.timedelta(days=1)  # Optional expiration
    )

    return response

def get_doctor_and_plan(request):
    doctor_id = request.data.get('doctor_id')
    roster_id = request.data.get('roster_id')
    if not doctor_id or not roster_id:
        raise ValidationError({'error': 'doctor_id and roster_id are required'})
    return get_object_or_404(Doctor, pk=doctor_id), get_object_or_404(AlgoPlan, pk=roster_id)


class AddDoctorLater(APIView):
    @transaction.atomic
    def post(self, request):
        doctor, plan = get_doctor_and_plan(request)

        if not WorkHistory.objects.filter(doctor=doctor, roster_id=plan).exists():
            return Response({'message': 'No WorkHistory entry for the given roster_id. No changes made.'}, status=status.HTTP_200_OK)

        adjust_leaves(doctor, plan, -off_team_leaves(doctor, plan))
        return Response({'message': 'Leave adjustments completed successfully.'}, status=status.HTTP_200_OK)


class DeleteDoctorFromTeam(APIView):
    @transaction.atomic
    def post(self, request):
        doctor, plan = get_doctor_and_plan(request)

        # Remove the doctor from every shift in the roster
        for roster in Roster.objects.filter(roster_id=plan):
            if doctor.doctor_id in roster.day_shift_doctors or doctor.doctor_id in roster.night_shift_doctors:
                roster.day_shift_doctors = [d for d in roster.day_shift_doctors if d != doctor.doctor_id]
                roster.night_shift_doctors = [d for d in roster.night_shift_doctors if d != doctor.doctor_id]
                roster.save()

        if not WorkHistory.objects.filter(doctor=doctor, roster_id=plan).exists():
            return Response({'message': 'Roster entries updated. No WorkHistory to adjust.'}, status=status.HTTP_200_OK)

        adjust_leaves(doctor, plan, off_team_leaves(doctor, plan))
        return Response({'message': 'Doctor removed from roster and leaves adjusted.'}, status=status.HTTP_200_OK)


class CreateSmartOffRequestView(APIView):
    @transaction.atomic
    def post(self, request):
        serializer = OffRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        off_request = serializer.save()

        if off_request.type == 'leave':
            plan = leave_request_affects_history(
                off_request.doctor, off_request.date, off_request.month, off_request.year
            )
            if plan:
                adjust_leaves(off_request.doctor, plan, 1)

        return Response(serializer.data, status=status.HTTP_201_CREATED)


class DeleteSmartOffRequestView(APIView):
    @transaction.atomic
    def delete(self, request):
        doctor_id = request.data.get('doctor')
        date = request.data.get('date')
        month = request.data.get('month')
        year = request.data.get('year')

        if not all([doctor_id, date, month, year]):
            return Response({'error': 'doctor, date, month, and year are required'}, status=status.HTTP_400_BAD_REQUEST)

        off_request = get_object_or_404(
            OffRequest, doctor_id=doctor_id, date=date, month=month, year=year
        )

        if off_request.type == 'leave':
            plan = leave_request_affects_history(off_request.doctor, date, month, year)
            if plan:
                adjust_leaves(off_request.doctor, plan, -1)

        off_request.delete()
        return Response({'message': 'Off request deleted.'}, status=status.HTTP_200_OK)

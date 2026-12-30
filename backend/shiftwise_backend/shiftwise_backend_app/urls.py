# shiftwise_backend_app/urls.py

from django.urls import path
from .views import (
    DoctorCreateView,
    DoctorCreateWithWorkHistoryView,
    DoctorListView,
    DoctorUpdateView,
    DoctorDeleteView,
    DoctorDetailView,
    DependentsCreateView,
    DependentsByRosterAPIView,
    DeleteAllDependentsByRosterAPIView,
    TeamCreateView,
    TeamListView,
    TeamsByRosterView,
    TeamUpdateByCompositeKeyAPIView,
    TeamDeleteByCompositeKeyAPIView,
    DeleteTeamsByRosterView,
    OffRequestCreateView, 
    OffRequestListView, 
    OffRequestByDateView,
    OffRequestByDoctorView, 
    OffRequestDeleteView,
    OffRequestsByDateRangeView,
    RosterView,
    RosterListView,
    RosterGenerationCheckView,
    RosterByRosterIDView,
    RosterUpdateView,
    AlgoPlanListView,
    AlgoPlanCreateView,
    AlgoPlanFilterView,
    AlgoPlanManagerView,
    AlgoPlanListByIDView,
    WorkHistoryByRosterIDView,
    send_otp, 
    verify_otp,
    AddDoctorLater,
    DeleteDoctorFromTeam,
    CreateSmartOffRequestView,
    DeleteSmartOffRequestView
)

urlpatterns = [
    path('algoplan/<int:roster_id>/', AlgoPlanListByIDView.as_view(), name='algoplan-by-id'),
    path('algoplan/create/', AlgoPlanCreateView.as_view(), name='algoplan-create'), #checked
    path('algoplan/filter/', AlgoPlanFilterView.as_view(), name='algoplan-filter'),
    path('algoplan/filter-manager/', AlgoPlanManagerView.as_view(), name='algoplan-filter-manager'),
    path('algoplan/', AlgoPlanListView.as_view(), name='algoplan-list'), #checked
    path('doctors/', DoctorListView.as_view(), name='doctor-list'), #checked
    path('doctors/create/', DoctorCreateView.as_view(), name='doctor-create'), #checked
    path('doctor-create-with-history/', DoctorCreateWithWorkHistoryView.as_view(), name='doctor-create-with-history'),
    path('doctors/<int:doctor_id>/', DoctorUpdateView.as_view(), name='doctor-update'), #checked
    path('doctors/delete/<int:doctor_id>/', DoctorDeleteView.as_view(), name='doctor-delete'), #checked
    path('doctor/<int:doctor_id>/', DoctorDetailView.as_view(), name='doctor-detail'), #checked
    path('dependents/bulk-create/', DependentsCreateView.as_view(), name='dependents-bulk-create'), #checked
    path('dependents/<int:roster_id>/', DependentsByRosterAPIView.as_view(), name='dependents-by-roster'),
    path('dependents/<int:roster_id>/delete-all/', DeleteAllDependentsByRosterAPIView.as_view(), name='delete-all-dependents-by-roster'),
    path('teams/create/', TeamCreateView.as_view(), name='team-create'), #checked
    path('teams/update/<int:roster_id>/<int:doctor_id>/', TeamUpdateByCompositeKeyAPIView.as_view(), name='team-update'),
    path('teams/delete/<int:roster_id>/<int:doctor_id>/', TeamDeleteByCompositeKeyAPIView.as_view(), name='team-delete'),
    path('teams/delete/<int:roster_id>/', DeleteTeamsByRosterView.as_view(), name='delete-teams-by-roster'), #checked
    path('teams/<int:roster_id>/', TeamsByRosterView.as_view(), name='teams-by-roster'), #checked
    path('teams/', TeamListView.as_view(), name='team-list'), #checked
    path('off-requests/create/', OffRequestCreateView.as_view(), name='create-off-request'), #checked
    path('off-requests/smart-create/', CreateSmartOffRequestView.as_view(), name='smart-create-off-request'),
    path('off-requests/smart-delete/', DeleteSmartOffRequestView.as_view(), name='smart-delete-off-request'),
    path('off-requests/', OffRequestListView.as_view(), name='list-off-requests'), #checked
    path('off-requests/date/<int:date>/', OffRequestByDateView.as_view(), name='off-requests-by-date'), #checked
    path('off-requests/<int:doctor_id>/<int:date>/', OffRequestDeleteView.as_view(), name='offrequest-delete'),
    path('off-requests/<int:doctor_id>/', OffRequestByDoctorView.as_view(), name='off-requests-by-doctor'), #checked
    path('off-requests/range/', OffRequestsByDateRangeView.as_view(), name='off-requests-range'), #checked
    path('roster/generate/', RosterView.as_view(), name='roster-view'), 
    path('roster/list/', RosterListView.as_view(), name='roster-list'), #checked
    path('roster/check/', RosterGenerationCheckView.as_view(), name='roster-check'),
    path('roster/update/', RosterUpdateView.as_view(), name='roster-update'),
    path('roster/<int:roster_id>/', RosterByRosterIDView.as_view(), name='rosters-by-roster-id'), #checked
    path('work-history/<int:roster_id>/',WorkHistoryByRosterIDView.as_view(),name='work-history-by-roster-id'),
    path('send-otp/', send_otp, name='send_otp'),
    path('verify-otp/', verify_otp, name='verify_otp'),
    path('add-doctor-later/', AddDoctorLater.as_view(), name='add-doctor-later'),
    path('delete-doctor-from-team/', DeleteDoctorFromTeam.as_view(), name='delete-doctor-from-team'),
]

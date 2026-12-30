from django.urls import path, re_path

from . import views

urlpatterns = [
    path('send-otp/', views.SendOTPView.as_view()),
    path('verify-otp/', views.VerifyOTPView.as_view()),

    path('doctors/', views.DoctorListView.as_view()),
    path('doctors/<int:doctor_id>/', views.DoctorDetailView.as_view()),
    path('rules/', views.SchedulingRulesView.as_view()),

    path('plans/', views.PlanListView.as_view()),
    path('plans/<int:plan_id>/', views.PlanDetailView.as_view()),
    path('plans/<int:plan_id>/generate/', views.GenerateView.as_view()),
    path('plans/<int:plan_id>/check/', views.RosterCheckView.as_view()),
    path('plans/<int:plan_id>/cover/', views.FindCoverView.as_view()),
    path('plans/<int:plan_id>/roster/', views.RosterSaveView.as_view()),
    path('plans/<int:plan_id>/publish/', views.PublishView.as_view()),
    path('plans/<int:plan_id>/teams/', views.PlanTeamsView.as_view()),
    path('plans/<int:plan_id>/history/', views.PlanHistoryView.as_view()),
    path('plans/<int:plan_id>/history/<int:change_id>/restore/', views.RestoreView.as_view()),

    path('off-requests/', views.OffRequestListView.as_view()),
    path('off-requests/<int:request_id>/', views.OffRequestDetailView.as_view()),
    path('off-requests/<int:request_id>/review/', views.OffRequestReviewView.as_view()),
    path('off-requests/on/<int:year>/<int:month>/<int:day>/', views.OffRequestsOnDateView.as_view()),

    path('swaps/', views.SwapListView.as_view()),
    path('swaps/options/', views.SwapOptionsView.as_view()),
    re_path(r'^swaps/(?P<swap_id>\d+)/(?P<action>accept|decline|cancel|approve|reject)/$', views.SwapActionView.as_view()),

    path('calendar/', views.CalendarLinkView.as_view()),
    path('calendar/<str:token>.ics', views.calendar_feed),

    path('notifications/', views.NotificationListView.as_view()),
]

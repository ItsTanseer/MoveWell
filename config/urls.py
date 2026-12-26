from django.contrib import admin
from django.contrib.auth import views as auth
from django.urls import path
from moves import views
from moves import task_views
from moves import provider_views
from moves import quotes
from moves import travel
from moves import calendar_views
from moves import replan_views
from moves import location
from django.views.generic import TemplateView
urlpatterns=[path('admin/',admin.site.urls),path('accounts/login/',auth.LoginView.as_view(),name='login'),path('accounts/logout/',auth.LogoutView.as_view(),name='logout'),path('accounts/register/',views.register,name='register'),path('',views.dashboard,name='dashboard'),path('moves/new/',views.edit_move,name='move_create'),path('moves/<int:pk>/',views.detail,name='move_detail'),path('moves/<int:pk>/edit/',views.edit_move,name='move_edit')]
urlpatterns += [path('moves/location/reverse/', location.reverse_address, name='reverse_address')]
urlpatterns += [
    path('moves/<int:pk>/replan/', replan_views.replan_start, name='replan_start'),
    path('moves/<int:pk>/replan/<int:draft_id>/', replan_views.replan_preview, name='replan_preview'),
    path('moves/<int:pk>/replan/<int:draft_id>/apply/', replan_views.replan_apply, name='replan_apply'),
    path('moves/<int:pk>/travel/', travel.travel_list, name='travel_list'),
    path('moves/<int:pk>/travel/search/', travel.travel_search, name='travel_search'),
    path('moves/<int:pk>/travel/stations/', travel.station_suggestions, name='travel_station_suggestions'),
    path('moves/<int:pk>/calendar/', calendar_views.calendar_home, name='move_calendar'),
    path('moves/<int:pk>/calendar/new/', calendar_views.appointment_edit, name='appointment_create'),
    path('moves/<int:pk>/calendar/<int:appointment_id>/edit/', calendar_views.appointment_edit, name='appointment_edit'),
    path('moves/<int:pk>/calendar/connect/', calendar_views.google_connect, name='calendar_connect'),
    path('calendar/google/callback/', calendar_views.google_callback, name='calendar_callback'),
    path('moves/<int:pk>/calendar/disconnect/', calendar_views.google_disconnect, name='calendar_disconnect'),
    path('moves/<int:pk>/calendar/sync/', calendar_views.calendar_sync, name='calendar_sync'),
    path('moves/<int:pk>/travel/flights/options/', travel.flight_options, name='travel_flight_options'),
    path('moves/<int:pk>/travel/new/', travel.travel_edit, name='travel_create'),
    path('moves/<int:pk>/travel/<int:trip_id>/edit/', travel.travel_edit, name='travel_edit'),
    path('moves/<int:pk>/travel/<int:trip_id>/archive/', travel.travel_archive, name='travel_archive'),
    path('moves/<int:pk>/providers/<int:provider_id>/booking/', provider_views.booking, name='provider_booking'),
    path('moves/<int:pk>/requests/', quotes.request_list, name='request_list'),
    path('moves/<int:pk>/providers/<int:provider_id>/request/', quotes.request_edit, name='request_create'),
    path('moves/<int:pk>/providers/<int:provider_id>/request/<int:request_id>/', quotes.request_edit, name='request_edit'),
    path('moves/<int:pk>/requests/<int:request_id>/sent/', quotes.request_sent, name='request_sent'),
    path('moves/<int:pk>/replies/', quotes.reply_list, name='reply_list'),
    path('moves/<int:pk>/replies/new/', quotes.reply_add, name='reply_add'),
    path('moves/<int:pk>/replies/<int:reply_id>/file/', quotes.reply_file, name='reply_file'),
    path('privacy/', TemplateView.as_view(template_name='privacy.html'), name='privacy'),
    path('terms/', TemplateView.as_view(template_name='terms.html'), name='terms'),
    path('moves/<int:pk>/tasks/', task_views.timeline, name='task_timeline'),
    path('moves/<int:pk>/providers/', provider_views.providers, name='provider_list'),
    path('moves/<int:pk>/providers/search/', provider_views.search, name='provider_search'),
    path('moves/<int:pk>/providers/shortlist/', provider_views.shortlist, name='provider_shortlist'),
    path('moves/<int:pk>/providers/new/', provider_views.edit, name='provider_create'),
    path('moves/<int:pk>/providers/<int:provider_id>/edit/', provider_views.edit, name='provider_edit'),
    path('moves/<int:pk>/providers/<int:provider_id>/live/', provider_views.live_details, name='provider_live'),
    path('moves/<int:pk>/providers/<int:provider_id>/archive/', provider_views.archive, name='provider_archive'),
    path('moves/<int:pk>/plan/', task_views.generate_plan, name='plan_generate'),
    path('moves/<int:pk>/plan/<int:draft_id>/', task_views.plan_preview, name='plan_preview'),
    path('moves/<int:pk>/plan/<int:draft_id>/save/', task_views.save_plan, name='plan_save'),
    path('moves/<int:pk>/tasks/new/', task_views.edit_task, name='task_create'),
    path('moves/<int:pk>/tasks/<int:task_id>/edit/', task_views.edit_task, name='task_edit'),
    path('moves/<int:pk>/tasks/<int:task_id>/status/', task_views.task_status, name='task_status'),
    path('moves/<int:pk>/tasks/<int:task_id>/archive/', task_views.task_archive, name='task_archive'),
]

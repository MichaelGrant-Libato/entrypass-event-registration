from django.urls import path
from . import views

app_name = 'operations'

urlpatterns = [
    path('', views.overview, name='overview'),
    path('events/', views.events_list, name='events'),
    path('registrations/', views.registrations_list, name='registrations'),
    path('registrations/export/', views.export_registrations, name='export_registrations'),
    path('registrations/<int:pk>/', views.registration_detail, name='registration'),
    path('staff/', views.staff_list, name='staff'),
    path('staff/new/', views.staff_create, name='staff_create'),
    path('staff/<int:pk>/toggle/', views.staff_toggle, name='staff_toggle'),
    path('attendees/', views.attendees_list, name='attendees'),
    path('attendees/<int:pk>/', views.attendee_detail, name='attendee'),
]

from django.contrib.auth import views as auth_views
from django.urls import path
from django.views.generic import RedirectView

from attendance import views

urlpatterns = [
    path('', RedirectView.as_view(pattern_name='dashboard', permanent=False), name='home'),
    path('login/', auth_views.LoginView.as_view(template_name='attendance/login.html'), name='login'),
    path('logout/', auth_views.LogoutView.as_view(), name='logout'),
    path('manager/', views.index, name='dashboard'),
    path('manager/attendance/', views.index, name='attendance'),
    path('manager/attendance/export.csv', views.export_csv, name='export_csv'),
    path('manager/detections/', views.index, name='detections'),
]

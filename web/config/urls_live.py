from django.contrib.auth import views as auth_views
from django.urls import path

from attendance import views
from attendance.forms import EmployeeAuthenticationForm

urlpatterns = [
    path('', views.home, name='home'),
    path('login/', auth_views.LoginView.as_view(template_name='frontend/sign_in.html',
                                               authentication_form=EmployeeAuthenticationForm), name='login'),
    path('logout/', auth_views.LogoutView.as_view(), name='logout'),
    path('manager/', views.index, name='dashboard'),
    path('manager/attendance/', views.index, name='attendance'),
    path('manager/attendance/export.csv', views.export_csv, name='export_csv'),
    path('manager/attendance/<str:employee_id>/<str:work_date>/', views.detail, name='attendance_detail'),
    path('manager/attendance/<str:employee_id>/<str:work_date>/edit/', views.edit, name='attendance_edit'),
    path('manager/detections/', views.index, name='detections'),
    path('manager/detections/<str:record_id>/image/', views.detection_image, name='detection_image'),
    path('manager/corrections/', views.corrections, name='corrections'),
    path('manager/corrections/<int:record_id>/', views.correction_detail, name='correction_detail'),
    path('manager/corrections/<int:record_id>/decision/', views.decision, name='decision'),
    path('me/attendance/', views.index, name='my_attendance'),
    path('me/corrections/', views.corrections, name='my_corrections'),
    path('me/corrections/new/', views.correction_new, name='correction_new'),
    path('password/change/', views.password, name='password'),
]

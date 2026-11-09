from django.urls import path
from frontend import preview

urlpatterns = [
    path("", preview.home, name="home"),
    path("login/", preview.login, name="login"),
    path("logout/", preview.logout, name="logout"),
    path("password/change/", preview.password, name="password"),
    path("me/attendance/", preview.attendance, name="my_attendance"),
    path("me/corrections/", preview.corrections, name="my_corrections"),
    path("me/corrections/new/", preview.correction_new, name="correction_new"),
    path("manager/", preview.dashboard, name="dashboard"),
    path("manager/attendance/", preview.attendance, name="attendance"),
    path("manager/attendance/export.csv", preview.export_csv, name="export_csv"),
    path("manager/attendance/<str:employee_id>/<str:work_date>/", preview.detail, name="attendance_detail"),
    path("manager/attendance/<str:employee_id>/<str:work_date>/edit/", preview.edit, name="attendance_edit"),
    path("manager/corrections/", preview.corrections, name="corrections"),
    path("manager/corrections/<int:record_id>/", preview.correction_detail, name="correction_detail"),
    path("manager/corrections/<int:record_id>/decision/", preview.decision, name="decision"),
    path("manager/detections/", preview.detections, name="detections"),
    path("manager/detections/<int:record_id>/image/", preview.image, name="detection_image"),
]

from django.core.exceptions import PermissionDenied

from .models import Employee


def actor_employee(request, manager=False):
    if not request.user.is_authenticated or not request.user.is_active:
        raise PermissionDenied('Tài khoản chưa được xác thực hoặc đã ngừng hoạt động.')
    try:
        actor = Employee.objects.select_related('user').get(user=request.user, is_active=True)
    except Employee.DoesNotExist as exc:
        raise PermissionDenied('Tài khoản chưa liên kết với nhân viên đang hoạt động. Liên hệ Manager.') from exc
    if manager and actor.role != Employee.Role.MANAGER:
        raise PermissionDenied('Chỉ Manager được truy cập chức năng này.')
    return actor

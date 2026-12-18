from django.core.exceptions import PermissionDenied
from django.db.models import Q

from .models import Employee


def account_identities(user):
    return Employee.objects.filter(
        Q(user=user, role=Employee.Role.EMPLOYEE) |
        Q(manager_account__user=user, role=Employee.Role.MANAGER),
        is_active=True,
    )


def actor_employee(request, manager=False):
    if not request.user.is_authenticated or not request.user.is_active:
        raise PermissionDenied('Tài khoản chưa được xác thực hoặc đã ngừng hoạt động.')
    try:
        actor = account_identities(request.user).get()
    except Employee.DoesNotExist as exc:
        raise PermissionDenied('Tài khoản chưa liên kết với nhân viên đang hoạt động. Liên hệ Manager.') from exc
    if manager and actor.role != Employee.Role.MANAGER:
        raise PermissionDenied('Chỉ Manager được truy cập chức năng này.')
    return actor

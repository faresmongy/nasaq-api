"""Role and centre-level permissions."""

from rest_framework.permissions import BasePermission

from accounts.models import Role


class IsAdminRole(BasePermission):
    """Only an admin (or a Django superuser) may pass."""

    message = "Only an admin can perform this action."

    def has_permission(self, request, view):
        user = getattr(request, "user", None)
        if not user or not user.is_authenticated:
            return False
        return user.is_superuser or user.role == Role.ADMIN


class IsSameCentre(BasePermission):
    """Object-level guard, applied after the queryset has been scoped.

    Queryset filtering keeps other centres' rows out of lists and detail
    lookups. This class is the second line of defence for objects that reach a
    view by another route (a custom action, an admin, a future import).
    """

    message = "This object belongs to another centre."

    def has_object_permission(self, request, view, obj):
        user = getattr(request, "user", None)
        if not user or not user.is_authenticated:
            return False
        if user.is_superuser or user.role == Role.ADMIN:
            return True
        centre_id = getattr(obj, "centre_id", None)
        if centre_id is None:
            return False
        return centre_id == user.centre_id

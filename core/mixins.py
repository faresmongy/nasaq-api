"""Reusable view and serializer helpers for centre scoping."""

from accounts.models import Role


class CentreScopedQuerysetMixin:
    """Filter every queryset to the requester's centre before DRF sees it.

    A teacher can never fetch another centre's row: the object is not in the
    queryset, so the detail route answers 404 rather than leaking its existence.
    """

    centre_lookup = "centre"

    def get_queryset(self):
        queryset = super().get_queryset()
        user = self.request.user
        if not user.is_authenticated:
            return queryset.none()
        if user.is_superuser or user.role == Role.ADMIN:
            return queryset
        if user.centre_id is None:
            return queryset.none()
        return queryset.filter(**{self.centre_lookup: user.centre_id})

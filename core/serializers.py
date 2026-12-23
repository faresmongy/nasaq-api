"""Serializer mixins that keep writable relations inside the requester's centre."""

from accounts.models import Role


class CentreScopedRelationMixin:
    """Restrict writable foreign keys to the requester's centre.

    Without this, a teacher could post a session whose ``group`` belongs to
    another centre: the model would accept it and the row would then be
    invisible to everyone. ``scoped_relations`` maps a serializer field name to
    the lookup used to filter its queryset.
    """

    scoped_relations: dict[str, str] = {}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        request = self.context.get("request")
        user = getattr(request, "user", None)
        if not user or not user.is_authenticated:
            return
        if user.is_superuser or user.role == Role.ADMIN:
            return
        for field_name, lookup in self.scoped_relations.items():
            field = self.fields.get(field_name)
            if field is None or not hasattr(field, "queryset"):
                continue
            field.queryset = field.queryset.filter(**{lookup: user.centre_id})

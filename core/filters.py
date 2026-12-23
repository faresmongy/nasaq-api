"""Filter backends."""

from rest_framework.exceptions import ValidationError
from rest_framework.filters import OrderingFilter


class StrictOrderingFilter(OrderingFilter):
    """Reject unknown ``?ordering=`` fields instead of silently ignoring them.

    DRF's stock filter drops a field it does not know, which turns a typo into
    a quietly unsorted list. A 400 is easier to debug than a wrong page order.
    """

    def filter_queryset(self, request, queryset, view):
        raw = request.query_params.get(self.ordering_param)
        if raw:
            allowed = {
                name for name, _ in self.get_valid_fields(queryset, view, {"request": request})
            }
            requested = [item.strip() for item in raw.split(",") if item.strip()]
            invalid = [item for item in requested if item.lstrip("-") not in allowed]
            if invalid:
                raise ValidationError(
                    {"ordering": f"Unknown ordering field(s): {', '.join(invalid)}."}
                )
        return super().filter_queryset(request, queryset, view)

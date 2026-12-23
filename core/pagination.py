"""One pagination contract for every list endpoint."""

from rest_framework.pagination import PageNumberPagination


class StandardResultsSetPagination(PageNumberPagination):
    """Page-number pagination where the client may ask for a smaller page.

    ``page_size`` is capped by ``max_page_size`` so a client cannot ask the
    database for the whole table in one request.
    """

    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 100

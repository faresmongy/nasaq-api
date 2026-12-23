"""Uniform error bodies: {"detail": str, "errors": {field: [messages]}}."""

from rest_framework.views import exception_handler


def api_exception_handler(exc, context):
    response = exception_handler(exc, context)
    if response is None:
        return None

    data = response.data
    if isinstance(data, dict) and set(data.keys()) == {"detail"}:
        response.data = {"detail": str(data["detail"]), "errors": {}}
    elif isinstance(data, dict):
        detail = "Validation failed." if response.status_code == 400 else "Request rejected."
        response.data = {"detail": detail, "errors": data}
    elif isinstance(data, list):
        response.data = {"detail": "Request rejected.", "errors": {"non_field_errors": data}}
    return response

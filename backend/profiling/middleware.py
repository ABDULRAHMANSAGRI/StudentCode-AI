
from django.conf import settings
from django.db import connection
from django.test.utils import CaptureQueriesContext


class DjangoQueryCountMiddleware:
    """
    Measures database queries executed during an HTTP request.

    Adds:
        X-Django-Query-Count

    In DEBUG mode, also adds:
        X-Django-Query-Time-ms
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        with CaptureQueriesContext(connection) as queries:
            response = self.get_response(request)

        query_count = len(queries)
        response["X-Django-Query-Count"] = str(query_count)

        if settings.DEBUG:
            total_time = sum(
                float(query.get("time", 0))
                for query in queries
            )

            response["X-Django-Query-Time-ms"] = (
                f"{total_time * 1000:.3f}"
            )

        return response


from django.db import connection
from django.test.utils import CaptureQueriesContext


def measure_database_queries(callback):
    """
    Execute a trusted Django callback and capture its SQL queries.
    """

    try:
        with CaptureQueriesContext(connection) as captured:
            result = callback()

        queries = []

        for item in captured.captured_queries:
            queries.append({
                "sql": item["sql"],
                "execution_time_seconds": float(item.get("time", 0)),
            })

        total_time = sum(
            query["execution_time_seconds"]
            for query in queries
        )

        return {
            "status": "success",
            "query_count": len(queries),
            "total_query_time_ms": round(total_time * 1000, 3),
            "queries": queries,
            "callback_result": result,
        }

    except Exception as error:
        return {
            "status": "error",
            "message": str(error),
        }

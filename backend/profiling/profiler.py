
import json
import os
import subprocess
import sys
import tempfile


MAX_CODE_LENGTH = 20_000
DEFAULT_TIMEOUT = 5
MAX_TIMEOUT = 10

WORKER_CODE = r'''
import contextlib
import cProfile
import io
import json
import pstats
import sys
import time
import traceback
import tracemalloc


class LimitedOutput(io.StringIO):
    MAX_OUTPUT = 10000

    def write(self, value):
        remaining = self.MAX_OUTPUT - self.tell()

        if remaining > 0:
            super().write(value[:remaining])

        return len(value)


def main():
    payload = json.loads(sys.stdin.read())
    source_code = payload["code"]

    namespace = {
        "__name__": "__main__",
        "__builtins__": __builtins__,
    }

    captured_output = LimitedOutput()
    profiler = cProfile.Profile()

    tracemalloc.start()
    start_time = time.perf_counter()

    try:
        with contextlib.redirect_stdout(captured_output):
            profiler.enable()

            exec(
                compile(source_code, "<profiled_code>", "exec"),
                namespace,
            )

            profiler.disable()

        execution_time = time.perf_counter() - start_time

        current_memory, peak_memory = tracemalloc.get_traced_memory()

        stats = pstats.Stats(profiler)

        function_results = []

        for key, values in stats.stats.items():
            filename, line_number, function_name = key
            primitive_calls, total_calls, self_time, cumulative_time, callers = values

            function_results.append({
                "function": function_name,
                "filename": filename,
                "line": line_number,
                "calls": total_calls,
                "self_time_seconds": round(self_time, 6),
                "cumulative_time_seconds": round(cumulative_time, 6),
            })

        function_results.sort(
            key=lambda item: item["cumulative_time_seconds"],
            reverse=True,
        )

        result = {
            "status": "success",
            "execution_time_seconds": round(execution_time, 6),
            "execution_time_ms": round(execution_time * 1000, 3),
            "memory": {
                "current_bytes": current_memory,
                "peak_bytes": peak_memory,
                "peak_kilobytes": round(peak_memory / 1024, 3),
                "measurement": "Python allocations tracked by tracemalloc",
            },
            "functions": function_results[:20],
            "stdout": captured_output.getvalue(),
            "limitations": [
                "This measures trusted code only; it is not a secure sandbox.",
                "Timing includes profiling and instrumentation overhead.",
                "tracemalloc measures Python-traced allocations, not all process memory.",
                "Results depend on input data and machine conditions.",
            ],
        }

    except Exception as error:
        profiler.disable()

        result = {
            "status": "error",
            "error": str(error),
            "error_type": type(error).__name__,
            "traceback": traceback.format_exc(limit=8),
        }

    finally:
        if tracemalloc.is_tracing():
            tracemalloc.stop()

    print(json.dumps(result))


main()
'''


def profile_python_code(source_code, timeout_seconds=DEFAULT_TIMEOUT):
    """
    Profile trusted Python source code in a separate process.

    WARNING:
    A subprocess and timeout do not provide a security sandbox.
    Never use this function to execute untrusted student submissions.
    """

    if not isinstance(source_code, str):
        return {
            "status": "error",
            "message": "Source code must be a string.",
        }

    if not source_code.strip():
        return {
            "status": "error",
            "message": "Python code cannot be empty.",
        }

    if len(source_code) > MAX_CODE_LENGTH:
        return {
            "status": "error",
            "message": (
                f"Code exceeds the maximum allowed length "
                f"of {MAX_CODE_LENGTH} characters."
            ),
        }

    if (
        not isinstance(timeout_seconds, (int, float))
        or isinstance(timeout_seconds, bool)
        or timeout_seconds <= 0
        or timeout_seconds > MAX_TIMEOUT
    ):
        return {
            "status": "error",
            "message": f"Timeout must be between 0 and {MAX_TIMEOUT} seconds.",
        }

    payload = json.dumps({
        "code": source_code,
    })

    environment = {
        "PATH": os.environ.get("PATH", ""),
    }

    for variable in ("SYSTEMROOT", "WINDIR", "TEMP", "TMP"):
        if variable in os.environ:
            environment[variable] = os.environ[variable]

    try:
        completed = subprocess.run(
            [
                sys.executable,
                "-I",
                "-S",
                "-c",
                WORKER_CODE,
            ],
            input=payload,
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            cwd=tempfile.gettempdir(),
            env=environment,
            check=False,
        )

    except subprocess.TimeoutExpired:
        return {
            "status": "error",
            "error": "Execution timed out.",
            "timeout_seconds": timeout_seconds,
        }

    except OSError as error:
        return {
            "status": "error",
            "message": "Could not start the profiling process.",
            "detail": str(error),
        }

    if completed.returncode != 0:
        return {
            "status": "error",
            "message": "Profiling worker failed.",
            "detail": completed.stderr[-3000:],
            "return_code": completed.returncode,
        }

    try:
        return json.loads(completed.stdout)

    except json.JSONDecodeError:
        return {
            "status": "error",
            "message": "Profiling worker returned invalid JSON.",
            "detail": completed.stdout[-3000:],
        }

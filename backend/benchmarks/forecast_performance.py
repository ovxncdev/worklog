"""Forecast performance benchmark: response times before and after M5.

Measures ``GET /api/forecast`` over real HTTP against a real server and a
real PostgreSQL, in four configurations:

    python, no index   the M4 implementation: every task row is loaded
                       and counted in Python (the baseline)
    sql, no index      PostgreSQL counts completions per day
    sql, index         the same, plus the (owner_id, completed_at) index
    python, index      control: the index should not help the baseline

Every configuration is measured on the identical dataset, with the
identical requests, warm-up and number of samples. The only things that
change are the WORKLOG_FORECAST_AGGREGATION setting and whether the index
migration is applied. Nothing is cached anywhere.

Before any timing is reported, every configuration's responses are
compared: if they are not identical, the benchmark fails.

Run inside the benchmark stack (see compose.bench.yaml):

    python -m benchmarks.forecast_performance

Methodology and limitations: docs/forecast-performance.md
"""

import argparse
import http.client
import json
import os
import platform
import subprocess  # noqa: S404  (starts the API server under test)
import sys
import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

from sqlalchemy import Engine, text
from sqlalchemy.dialects import postgresql

from benchmarks import database
from benchmarks.dataset import (
    ANCHOR_NOW,
    BACKGROUND_USERS,
    DEFAULT_SEED,
    MEASURED_PROFILES,
    GeneratedUser,
    generate,
    performance_profiles,
)
from benchmarks.stats import summarize_latencies
from worklog.core.config import Settings, get_settings
from worklog.core.database import create_db_engine
from worklog.core.dates import day_boundaries, local_date
from worklog.modules.auth.security import create_access_token
from worklog.modules.forecasting.forecast import HISTORY_WINDOW_DAYS
from worklog.modules.tasks.repository import completion_counts_statement

FORECAST_PATH = "/api/forecast"
LIVENESS_PATH = "/api/health/live"
HOST = "127.0.0.1"

# The zone used for the timed requests.
TIMED_ZONE = "America/Toronto"
# Zones whose responses are compared between implementations. They put
# "today" on different calendar days and include half-hour offsets.
COMPARED_ZONES = (
    "UTC",
    "America/Toronto",
    "Asia/Kolkata",
    "Pacific/Auckland",
    "Pacific/Honolulu",
)


@dataclass(frozen=True)
class Configuration:
    key: str
    label: str
    aggregation: str
    index: bool


BASELINE = Configuration("python_no_index", "Python, no index (M4)", "python", False)
SQL_ONLY = Configuration("sql_no_index", "SQL, no index", "sql", False)
OPTIMIZED = Configuration("sql_index", "SQL + index (M5)", "sql", True)
CONTROL = Configuration("python_index", "Python + index (control)", "python", True)

# Run order inside one round. The two without the index come first, then
# the index is created once and the other two follow.
CONFIGURATIONS = (BASELINE, SQL_ONLY, OPTIMIZED, CONTROL)


def log(message: str) -> None:
    print(message, flush=True)


# --- the server under test ----------------------------------------------------


class Server:
    """One uvicorn process serving ``benchmarks.server`` on a local port."""

    def __init__(self, aggregation: str, port: int) -> None:
        self.port = port
        environment = {**os.environ, "WORKLOG_FORECAST_AGGREGATION": aggregation}
        self._process = subprocess.Popen(  # noqa: S603  (fixed arguments)
            [
                sys.executable,
                "-m",
                "uvicorn",
                "--factory",
                "benchmarks.server:create_app",
                "--host",
                HOST,
                "--port",
                str(port),
                "--no-proxy-headers",
                "--log-level",
                "warning",
                "--no-access-log",
            ],
            env=environment,
        )

    def wait_until_ready(self, timeout_seconds: float = 30.0) -> None:
        deadline = time.monotonic() + timeout_seconds
        while time.monotonic() < deadline:
            if self._process.poll() is not None:
                raise RuntimeError("the API server exited during start-up")
            try:
                connection = http.client.HTTPConnection(HOST, self.port, timeout=2)
                connection.request("GET", LIVENESS_PATH)
                if connection.getresponse().status == 200:
                    connection.close()
                    return
            except OSError:
                time.sleep(0.1)
        raise RuntimeError("the API server did not become ready in time")

    def stop(self) -> None:
        self._process.terminate()
        try:
            self._process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self._process.kill()
            self._process.wait()

    def __enter__(self) -> "Server":
        self.wait_until_ready()
        return self

    def __exit__(self, *_: object) -> None:
        self.stop()


class ForecastClient:
    """A keep-alive HTTP connection that requests one user's forecast."""

    def __init__(self, port: int, token: str) -> None:
        self._connection = http.client.HTTPConnection(HOST, port, timeout=120)
        self._headers = {"Authorization": f"Bearer {token}"}

    def get(self, zone: str) -> bytes:
        self._connection.request(
            "GET", f"{FORECAST_PATH}?{urlencode({'tz': zone})}", headers=self._headers
        )
        response = self._connection.getresponse()
        body = response.read()
        if response.status != 200:
            raise RuntimeError(
                f"forecast request failed with HTTP {response.status}: {body[:200]!r}"
            )
        return body

    def timed_get(self, zone: str) -> float:
        """One request; the time until the whole response is read, in ms."""
        started = time.perf_counter_ns()
        self.get(zone)
        return (time.perf_counter_ns() - started) / 1_000_000

    def close(self) -> None:
        self._connection.close()


# --- measuring ----------------------------------------------------------------


def measure_configuration(
    configuration: Configuration,
    users: list[GeneratedUser],
    settings: Settings,
    *,
    port: int,
    warmup: int,
    requests: int,
) -> tuple[dict[str, list[float]], dict[str, dict[str, object]]]:
    """Latencies (ms) per user, and the parsed responses per user and zone."""
    latencies: dict[str, list[float]] = {}
    responses: dict[str, dict[str, object]] = {}
    with Server(configuration.aggregation, port) as server:
        for user in users:
            # A fresh token per block: tokens last 30 minutes, a long run
            # must not outlive one.
            client = ForecastClient(server.port, create_access_token(user.id, settings))
            try:
                responses[user.profile.name] = {
                    zone: json.loads(client.get(zone)) for zone in COMPARED_ZONES
                }
                for _ in range(warmup):
                    client.get(TIMED_ZONE)
                latencies[user.profile.name] = [
                    client.timed_get(TIMED_ZONE) for _ in range(requests)
                ]
            finally:
                client.close()
    return latencies, responses


def explain_counting_query(engine: Engine, user: GeneratedUser) -> list[str]:
    """PostgreSQL's executed plan for the SQL aggregation's counting query."""
    zone = ZoneInfo(TIMED_ZONE)
    today = local_date(ANCHOR_NOW, zone)
    boundaries = day_boundaries(
        today - timedelta(days=HISTORY_WINDOW_DAYS), today, zone
    )
    compiled = completion_counts_statement(user.id, boundaries).compile(
        dialect=postgresql.dialect(paramstyle="pyformat")
    )
    with engine.connect() as connection:
        rows = connection.exec_driver_sql(
            f"EXPLAIN (ANALYZE, BUFFERS) {compiled}", compiled.params
        )
        return [row[0] for row in rows]


def describe_environment(engine: Engine) -> dict[str, object]:
    with engine.connect() as connection:
        postgres_version = connection.execute(text("SHOW server_version")).scalar_one()
        shared_buffers = connection.execute(text("SHOW shared_buffers")).scalar_one()
    return {
        "python": platform.python_version(),
        "postgresql": postgres_version,
        "postgresql_shared_buffers": shared_buffers,
        "platform": platform.platform(),
        "machine": platform.machine(),
        "cpu_count": os.cpu_count(),
    }


def row_counts(engine: Engine, users: list[GeneratedUser]) -> dict[str, object]:
    with engine.connect() as connection:
        per_user = {
            user.profile.name: {
                "tasks": connection.execute(
                    text("SELECT count(*) FROM tasks WHERE owner_id = :id"),
                    {"id": user.id},
                ).scalar_one(),
                "completed": connection.execute(
                    text(
                        "SELECT count(*) FROM tasks WHERE owner_id = :id "
                        "AND completed_at IS NOT NULL"
                    ),
                    {"id": user.id},
                ).scalar_one(),
            }
            for user in users
        }
        return {
            "users": connection.execute(
                text("SELECT count(*) FROM users")
            ).scalar_one(),
            "tasks": connection.execute(
                text("SELECT count(*) FROM tasks")
            ).scalar_one(),
            "measured_users": per_user,
        }


# --- the report ---------------------------------------------------------------


def _ratio(before: float, after: float) -> str:
    return f"{before / after:.1f}x" if after > 0 else "n/a"


def _shorten(line: str, limit: int = 220) -> str:
    return line if len(line) <= limit else f"{line[:limit]} ... (shortened)"


def render_markdown(result: dict) -> str:
    lines: list[str] = []
    add = lines.append
    parameters = result["parameters"]
    dataset = result["dataset"]
    environment = result["environment"]

    add("# Forecast performance: measured results")
    add("")
    add(
        "Generated by `python -m benchmarks.forecast_performance`. Do not edit "
        "by hand: rerun the benchmark instead. Method: "
        "[../forecast-performance.md](../forecast-performance.md)."
    )
    add("")
    add(f"- Measured at: {result['measured_at']}")
    add(
        f"- Machine: {environment['platform']}, {environment['machine']}, "
        f"{environment['cpu_count']} logical CPUs"
    )
    add(
        f"- Python {environment['python']}, PostgreSQL {environment['postgresql']} "
        f"(shared_buffers {environment['postgresql_shared_buffers']})"
    )
    add(
        f"- Dataset: seed {dataset['seed']}, {dataset['users']:,} users, "
        f"{dataset['tasks']:,} tasks, fingerprint `{dataset['fingerprint']}`"
    )
    add(
        f"- Per configuration and user: {parameters['rounds']} rounds, each "
        f"{parameters['warmup']} warm-up requests (discarded) then "
        f"{parameters['requests']} timed requests, one at a time"
    )
    add(
        "- Responses identical across all configurations: "
        f"**{'yes' if result['responses_identical'] else 'NO'}**"
    )
    add("")
    add(
        "Times are for the whole HTTP request as the client sees it, in "
        "milliseconds. They describe this machine at this moment and will "
        "differ elsewhere."
    )

    for name, user in result["users"].items():
        counts = dataset["measured_users"][name]
        add("")
        add(
            f"## User `{name}`: {counts['tasks']:,} tasks, "
            f"{counts['completed']:,} completed"
        )
        add("")
        add("| Configuration | Requests | Median (ms) | p95 (ms) | Mean (ms) |")
        add("| --- | ---: | ---: | ---: | ---: |")
        for configuration in CONFIGURATIONS:
            summary = user[configuration.key]
            add(
                f"| {configuration.label} | {summary['requests']} | "
                f"{summary['median_ms']:.2f} | {summary['p95_ms']:.2f} | "
                f"{summary['mean_ms']:.2f} |"
            )
        baseline, sql_only, optimized = (
            user[BASELINE.key],
            user[SQL_ONLY.key],
            user[OPTIMIZED.key],
        )
        add("")
        add("| Comparison | Median | p95 |")
        add("| --- | ---: | ---: |")
        add(
            "| SQL aggregation alone (Python, no index -> SQL, no index) | "
            f"{_ratio(baseline['median_ms'], sql_only['median_ms'])} | "
            f"{_ratio(baseline['p95_ms'], sql_only['p95_ms'])} |"
        )
        add(
            "| Index on top of SQL (SQL, no index -> SQL + index) | "
            f"{_ratio(sql_only['median_ms'], optimized['median_ms'])} | "
            f"{_ratio(sql_only['p95_ms'], optimized['p95_ms'])} |"
        )
        add(
            "| Both together (Python, no index -> SQL + index) | "
            f"{_ratio(baseline['median_ms'], optimized['median_ms'])} | "
            f"{_ratio(baseline['p95_ms'], optimized['p95_ms'])} |"
        )
        add("")
        add(
            "A ratio above 1x means the second configuration was faster; "
            "below 1x means it was slower."
        )

    add("")
    add("## Query plans")
    add("")
    add(
        "`EXPLAIN (ANALYZE, BUFFERS)` of the counting query for user `large`, "
        "as executed during this run."
    )
    for key, title in (
        ("without_index", "Without the index"),
        ("with_index", "With the index"),
    ):
        add("")
        add(f"### {title}")
        add("")
        add("```")
        # The list of 58 day boundaries is cut short here; the JSON file
        # has every plan line in full.
        lines.extend(_shorten(line) for line in result["query_plans"][key])
        add("```")
    add("")
    return "\n".join(lines)


# --- main ---------------------------------------------------------------------


def run(arguments: argparse.Namespace) -> int:
    settings = get_settings()
    database.require_benchmark_settings(settings)
    engine = create_db_engine(settings)

    log("Preparing the schema (without the index) ...")
    database.migrate_without_index(engine)

    log(f"Generating and loading the dataset (seed {arguments.seed}) ...")
    profiles = performance_profiles(arguments.seed, arguments.background_users)
    measured: list[GeneratedUser] = []

    def dataset():
        for user, tasks in generate(profiles, seed=arguments.seed):
            if user.index < len(MEASURED_PROFILES):
                measured.append(user)
            yield user, tasks

    fingerprint = database.load_dataset(engine, dataset())
    counts = row_counts(engine, measured)
    log(f"Loaded {counts['users']:,} users and {counts['tasks']:,} tasks.")
    log(f"Dataset fingerprint: {fingerprint.hexdigest()}")

    latencies: dict[str, dict[str, list[float]]] = {
        user.profile.name: {configuration.key: [] for configuration in CONFIGURATIONS}
        for user in measured
    }
    responses: dict[str, dict[str, dict[str, object]]] = {}
    query_plans: dict[str, list[str]] = {}
    large_user = measured[-1]

    for round_number in range(1, arguments.rounds + 1):
        for configuration in CONFIGURATIONS:
            if configuration.index != database.index_exists(engine):
                if configuration.index:
                    database.migrate_with_index(engine)
                else:
                    database.migrate_without_index(engine)
            if configuration.aggregation == "sql":
                plan_key = "with_index" if configuration.index else "without_index"
                query_plans.setdefault(
                    plan_key, explain_counting_query(engine, large_user)
                )
            log(f"Round {round_number}/{arguments.rounds}: {configuration.label} ...")
            measured_latencies, measured_responses = measure_configuration(
                configuration,
                measured,
                settings,
                port=arguments.port,
                warmup=arguments.warmup,
                requests=arguments.requests,
            )
            for name, values in measured_latencies.items():
                latencies[name][configuration.key].extend(values)
            responses.setdefault(configuration.key, measured_responses)

    # Leave the database at the current schema.
    database.migrate_with_index(engine)
    environment = describe_environment(engine)
    engine.dispose()

    reference = responses[BASELINE.key]
    mismatches = [
        f"{configuration.key} / {name} / {zone}"
        for configuration in CONFIGURATIONS
        for name, by_zone in responses[configuration.key].items()
        for zone, body in by_zone.items()
        if body != reference[name][zone]
    ]

    result = {
        "measured_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "environment": environment,
        "parameters": {
            "rounds": arguments.rounds,
            "warmup": arguments.warmup,
            "requests": arguments.requests,
            "timed_zone": TIMED_ZONE,
            "compared_zones": list(COMPARED_ZONES),
            "pinned_now": ANCHOR_NOW.isoformat(),
        },
        "dataset": {
            "seed": arguments.seed,
            "background_users": arguments.background_users,
            "fingerprint": fingerprint.hexdigest(),
            **counts,
        },
        "responses_identical": not mismatches,
        "response_mismatches": mismatches,
        "reference_forecast": {
            name: {
                "method": by_zone[TIMED_ZONE]["method"],
                "history_days": by_zone[TIMED_ZONE]["history_days"],
                "predicted_total": by_zone[TIMED_ZONE]["predicted_total"],
            }
            for name, by_zone in reference.items()
        },
        "users": {
            name: {
                key: summarize_latencies(values)
                for key, values in by_configuration.items()
            }
            for name, by_configuration in latencies.items()
        },
        "query_plans": query_plans,
    }

    if mismatches:
        log("FAILED: the implementations returned different forecasts:")
        for mismatch in mismatches:
            log(f"  {mismatch}")
        log("No results were written.")
        return 1

    output = Path(arguments.output_dir)
    output.mkdir(parents=True, exist_ok=True)
    (output / "forecast-performance.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf-8"
    )
    markdown = render_markdown(result)
    (output / "forecast-performance.md").write_text(markdown, encoding="utf-8")
    log("")
    log(markdown)
    log(f"Written to {output}/forecast-performance.md and .json")
    return 0


def parse_arguments(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--background-users", type=int, default=BACKGROUND_USERS)
    parser.add_argument("--rounds", type=int, default=3)
    parser.add_argument("--warmup", type=int, default=20)
    parser.add_argument("--requests", type=int, default=100)
    parser.add_argument("--port", type=int, default=8900)
    parser.add_argument("--output-dir", default="/results")
    return parser.parse_args(argv)


if __name__ == "__main__":
    sys.exit(run(parse_arguments()))

"""The synthetic dataset: reproducible, and valid for the real schema."""

from collections import Counter
from datetime import UTC, date, datetime, timedelta
from statistics import fmean
from zoneinfo import ZoneInfo

from benchmarks.dataset import (
    ANCHOR_NOW,
    DEFAULT_SEED,
    FLAT_WEEK,
    MEASURED_PROFILES,
    OFFICE_WEEK,
    UserProfile,
    daily_completions,
    fingerprint,
    generate,
    generate_user,
    performance_profiles,
)

from worklog.modules.tasks.models import TaskPriority, TaskStatus
from worklog.modules.tasks.schemas import TITLE_MAX_LENGTH

TORONTO = ZoneInfo("America/Toronto")
PROFILE = UserProfile("test", tasks_per_day=6.0, days=200)
SMALL = [
    UserProfile("a", tasks_per_day=3.0, days=120),
    UserProfile("b", tasks_per_day=1.0, days=60, weekday_activity=FLAT_WEEK),
]

# Pins the generator's output. If this changes, previously published
# benchmark results no longer describe the data the code generates: either
# the change was a mistake, or the results must be measured again.
SMALL_FINGERPRINT = "ff5eaffccb2532d44168de585469516132d3739cd76458d52cc52855f9cddfc0"


def test_the_same_seed_gives_exactly_the_same_dataset():
    first = generate_user(PROFILE, seed=1, index=0)
    second = generate_user(PROFILE, seed=1, index=0)

    assert first == second


def test_the_fingerprint_is_pinned():
    assert fingerprint(generate(SMALL, seed=DEFAULT_SEED)) == SMALL_FINGERPRINT


def test_a_different_seed_gives_different_data():
    assert fingerprint(generate(SMALL, seed=1)) != fingerprint(generate(SMALL, seed=2))


def test_a_user_does_not_depend_on_the_users_before_them():
    alone = list(generate([SMALL[0]], seed=5))[0]
    followed = list(generate([SMALL[0], SMALL[1], PROFILE], seed=5))[0]

    assert alone == followed


def test_users_with_the_same_profile_still_differ():
    (_, first), (_, second) = generate([PROFILE, PROFILE], seed=3)

    assert [task.created_at for task in first] != [task.created_at for task in second]


def test_every_task_satisfies_the_database_constraints():
    user, tasks = generate_user(PROFILE, seed=DEFAULT_SEED, index=0)
    statuses = {status.value for status in TaskStatus}
    priorities = {priority.value for priority in TaskPriority}

    assert tasks
    for task in tasks:
        assert task.owner_id == user.id
        assert task.title.strip() and len(task.title) <= TITLE_MAX_LENGTH
        assert task.status in statuses
        assert task.priority in priorities
        assert task.created_at.tzinfo is UTC
        # A completion date exists exactly when the task is done ...
        assert (task.status == TaskStatus.DONE.value) == (task.completed_at is not None)
        # ... and is never before creation.
        if task.completed_at is not None:
            assert task.completed_at >= task.created_at


def test_task_ids_are_unique():
    tasks = [task for _, tasks in generate(SMALL, seed=DEFAULT_SEED) for task in tasks]

    assert len({task.id for task in tasks}) == len(tasks)


def test_nothing_happens_after_the_anchor_instant():
    _, tasks = generate_user(PROFILE, seed=DEFAULT_SEED, index=0)

    assert max(task.created_at for task in tasks) <= ANCHOR_NOW
    assert all(task.completed_at <= ANCHOR_NOW for task in tasks if task.completed_at)


def test_changing_now_only_removes_the_future():
    # Tasks that exist at an earlier "now" are the same tasks, created at
    # the same instants, as in the full dataset.
    earlier = ANCHOR_NOW - timedelta(days=30)
    _, full = generate_user(PROFILE, seed=9, index=0)
    _, cut = generate_user(
        UserProfile("test", tasks_per_day=6.0, days=170), seed=9, index=0, now=earlier
    )

    full_by_id = {task.id: task for task in full}
    assert cut
    assert all(task.created_at <= earlier for task in cut)
    assert all(full_by_id[task.id].created_at == task.created_at for task in cut)


def test_the_daily_rate_is_about_what_the_profile_asks_for():
    profile = UserProfile(
        "flat", tasks_per_day=5.0, days=400, weekday_activity=FLAT_WEEK
    )
    _, tasks = generate_user(profile, seed=DEFAULT_SEED, index=0)

    assert 4.5 < len(tasks) / 400 < 5.5


def test_office_profiles_complete_little_at_the_weekend():
    profile = UserProfile(
        "office", tasks_per_day=8.0, days=400, weekday_activity=OFFICE_WEEK
    )
    _, tasks = generate_user(profile, seed=DEFAULT_SEED, index=0)
    by_weekday = Counter(
        task.completed_at.astimezone(TORONTO).weekday()
        for task in tasks
        if task.completed_at
    )

    weekdays = fmean(by_weekday[day] for day in range(5))
    weekend = fmean(by_weekday[day] for day in (5, 6))
    assert weekend < weekdays / 3


def test_some_tasks_stay_open():
    _, tasks = generate_user(PROFILE, seed=DEFAULT_SEED, index=0)
    statuses = Counter(task.status for task in tasks)

    assert statuses["todo"] > 0
    assert statuses["in-progress"] > 0
    assert statuses["done"] > statuses["todo"] + statuses["in-progress"]


def test_daily_completions_counts_local_days_including_empty_ones():
    _, tasks = generate_user(PROFILE, seed=DEFAULT_SEED, index=0)
    first, last = date(2026, 11, 1), date(2026, 11, 30)

    counts = daily_completions(tasks, TORONTO, first, last)

    assert len(counts) == 30
    expected = Counter(
        task.completed_at.astimezone(TORONTO).date()
        for task in tasks
        if task.completed_at
    )
    assert counts == [expected[first + timedelta(days=offset)] for offset in range(30)]


def test_the_performance_dataset_has_three_measured_users_of_growing_size():
    profiles = performance_profiles(DEFAULT_SEED, background_users=4)

    assert [profile.name for profile in profiles[:3]] == ["small", "medium", "large"]
    assert tuple(profiles[:3]) == MEASURED_PROFILES
    assert len(profiles) == 3 + 4
    sizes = [
        len(generate_user(profile, seed=DEFAULT_SEED, index=index)[1])
        for index, profile in enumerate(MEASURED_PROFILES[:2])
    ]
    assert sizes[0] * 5 < sizes[1]


def test_background_profiles_are_reproducible():
    assert performance_profiles(7, 10) == performance_profiles(7, 10)
    assert performance_profiles(7, 10) != performance_profiles(8, 10)


def test_the_anchor_is_a_fixed_instant_not_the_clock():
    assert datetime(2026, 12, 1, 17, 0, tzinfo=UTC) == ANCHOR_NOW

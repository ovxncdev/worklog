"""Analytics module: overall statistics and windowed analytics.

- ``calculations.py``  The figures themselves, as pure functions.
- ``schemas.py``       Query parameters and response bodies.
- ``router.py``        ``/stats`` and ``/analytics``.
- ``service.py``       Fetches the user's task snapshots and applies the calculations.

Task data is read only through ``tasks.service.get_task_snapshots``, which is
always scoped to one owner. See ``docs/analytics-and-forecasting.md``.
"""

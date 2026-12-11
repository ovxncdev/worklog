"""Forecasting module: the seven-day task completion forecast.

- ``forecast.py``  The forecasting method, as pure functions. No HTTP,
                   database or clock, so it can be replaced or tested alone.
- ``schemas.py``   Query parameters and the response body.
- ``router.py``    ``/forecast``.
- ``service.py``   Fetches the user's task snapshots and applies the method.

See ``docs/analytics-and-forecasting.md`` for assumptions and limitations.
"""

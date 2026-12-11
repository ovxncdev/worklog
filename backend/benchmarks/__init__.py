"""Benchmarks and evaluations. Not part of the application.

Nothing in ``src/worklog`` imports from here, and this package is not
installed into the runtime image. It is present only in the ``test`` image
stage, which ``compose.bench.yaml`` uses.

- ``dataset.py``               Reproducible synthetic users and tasks.
- ``database.py``              Loads a dataset into the benchmark database.
- ``server.py``                The API with its clock pinned to the dataset.
- ``stats.py``                 Median, p95 and mean absolute error.
- ``forecast_performance.py``  Forecast response times, before and after.
- ``forecast_accuracy.py``     Forecast error against simple baselines.

See docs/forecast-performance.md and docs/forecast-accuracy.md.
"""

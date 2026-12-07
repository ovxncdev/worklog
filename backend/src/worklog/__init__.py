"""Worklog backend: a layered modular monolith.

Layout
------
- ``worklog.core``    Infrastructure shared by every module: settings, the
                      database engine and sessions, the Redis client.
- ``worklog.api``     HTTP wiring: the root router and the health endpoints.
- ``worklog.modules`` One package per business module (auth, tasks,
                      analytics, forecasting). Modules own their own layers
                      and do not import each other's internals.
"""

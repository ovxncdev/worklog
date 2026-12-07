"""Tasks module: task CRUD, search, filtering, sorting and pagination.

- ``models.py``      The ``Task`` table, ``TaskStatus`` and ``TaskPriority``.
- ``schemas.py``     Request and response bodies, and the list query parameters.
- ``router.py``      ``/tasks`` and ``/tasks/{id}``.
- ``service.py``     The rules, including how ``completed_at`` follows status.
- ``repository.py``  Queries. Every one is scoped to an owner.

See ``worklog.modules`` for the layer structure.
"""

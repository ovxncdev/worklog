"""Business modules of the monolith.

Each module is a package with the same internal layers, added as the
module is implemented:

- ``router.py``      HTTP layer: request parsing, status codes. No logic.
- ``schemas.py``     Pydantic request and response models.
- ``service.py``     Business rules. Knows nothing about HTTP.
- ``repository.py``  Database queries through SQLAlchemy.
- ``models.py``      ORM models (subclasses of ``worklog.core.database.Base``).

Dependencies point one way: router -> service -> repository -> models.
A module's code may call another module's service, never its repository.

The one place modules meet below the service layer is the schema itself: a
model may declare a foreign key and a relationship to another module's
model, by name (``Task.owner`` -> ``"User"``). ``worklog.models`` imports
every model so those names resolve.
"""

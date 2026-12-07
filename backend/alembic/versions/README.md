Migration scripts live here. There are none yet: the first one is added
with the first database entities.

Create a migration (inside the backend container, see the root README):

    alembic revision --autogenerate -m "describe the change"

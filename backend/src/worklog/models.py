"""Imports every ORM model so they are all registered on ``Base.metadata``.

SQLAlchemy resolves relationships by class name (for example ``"Task"`` in
``User.tasks``), which only works once every model class has been imported.
Anything that needs the complete schema imports this module: the
application factory and the Alembic environment.

When a module gains a model, add its import here.
"""

from worklog.modules.auth.models import User
from worklog.modules.tasks.models import Task

__all__ = ["Task", "User"]

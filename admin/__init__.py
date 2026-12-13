from flask import Blueprint

# Blueprint админки - /admin и /admin/items
admin_bp = Blueprint("admin", __name__, url_prefix="/admin")

from . import items  # noqa
from . import dashboard  # noqa
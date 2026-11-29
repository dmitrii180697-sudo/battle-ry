from flask import Blueprint
game_bp = Blueprint("game", __name__)

# ВАЖНО: импорт в конце, чтобы не было кругового импорта
from . import auth, battle, shop
from .helpers import init_db
init_db()
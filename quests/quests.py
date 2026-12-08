# ДОБАВЛЯЕШЬ КВЕСТЫ ТОЛЬКО ТУТ
# Скопируй блок, поменяй id, title, need, награды, min_level
# gold - золото, silver - серебро, rubin - рубины, exp - опыт
# Если награда не нужна - ставь 0, она не покажется

QUESTS_DEFS = [
    {"id": 1, "title": "Победи 3 монстра", "loc": "Промысел", "icon": "⚔️",
     "desc": "Победи 3 монстра на промысле.",
     "need": 3, "type": "wins",
     "gold": 10, "silver": 0, "rubin": 0, "exp": 50,
     "cooldown_hours": 0, "min_level": 1},

    {"id": 2, "title": "Дойди до 5 уровня", "loc": "Промысел", "icon": "🏆",
     "desc": "Прокачайся до 5 уровня.",
     "need": 5, "type": "level",
     "gold": 0, "silver": 100, "rubin": 5, "exp": 0,
     "cooldown_hours": 0, "min_level": 1},

    {"id": 5, "title": "Волки в лесу", "loc": "Лес", "icon": "🐺",
     "desc": "Победи 10 волков в лесу.",
     "need": 10, "type": "wins",
     "gold": 30, "silver": 0, "rubin": 0, "exp": 100,
     "cooldown_hours": 24, "min_level": 1},

    {"id": 6, "title": "Вожак стаи", "loc": "Лес", "icon": "🐺",
     "desc": "Победи вожака стаи.",
     "need": 15, "type": "wins",
     "gold": 300, "silver": 0, "rubin": 20, "exp": 5000,
     "cooldown_hours": 24, "min_level": 10},

    {"id": 7, "title": "Вожак стаи", "loc": "Лес", "icon": "🐺",
     "desc": "Победи 3 волка.",
     "need": 15, "type": "wins",
     "gold": 300, "silver": 0, "rubin": 20, "exp": 5000,
     "cooldown_hours": 24, "min_level": 20},
]
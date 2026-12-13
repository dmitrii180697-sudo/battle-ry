import os, json, time
from flask import request, session, redirect, render_template_string
from . import admin_bp

# ================= БАЗА =================
def _load_json(name):
    p = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", f"{name}.json")
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except:
        return {}

def _save_json(name, data):
    p = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", f"{name}.json")
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

def _get_db():
    import psycopg2
    from psycopg2.extras import RealDictCursor
    DATABASE_URL = os.environ.get("DATABASE_URL")
    if DATABASE_URL and DATABASE_URL.startswith("postgres://"):
        DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)
    if DATABASE_URL:
        return psycopg2.connect(DATABASE_URL, cursor_factory=RealDictCursor), True
    else:
        import sqlite3
        conn = sqlite3.connect('/tmp/battle.db')
        conn.row_factory = sqlite3.Row
        return conn, False

def _is_admin():
    if "uid" not in session:
        return False
    try:
        conn, is_pg = _get_db()
        cur = conn.cursor()
        q = "SELECT login FROM players WHERE id=%s" if is_pg else "SELECT login FROM players WHERE id=?"
        cur.execute(q, (session["uid"],))
        row = cur.fetchone()
        cur.close(); conn.close()
        if not row:
            return False
        login = row["login"] if isinstance(row, dict) else row[0]
        return login == "admin"
    except Exception as e:
        print(f"admin check error: {e}")
        return False

def _get_player_by_login(login):
    conn, is_pg = _get_db()
    cur = conn.cursor()
    q = "SELECT * FROM players WHERE login=%s" if is_pg else "SELECT * FROM players WHERE login=?"
    cur.execute(q, (login,))
    row = cur.fetchone()
    cur.close(); conn.close()
    if not row:
        return None
    return dict(row)

def _get_all_players():
    try:
        conn, is_pg = _get_db()
        cur = conn.cursor()
        cur.execute("SELECT * FROM players ORDER BY id")
        rows = cur.fetchall()
        cur.close(); conn.close()
        return [dict(r) for r in rows]
    except:
        return []

# ================= КАТЕГОРИИ =================
CATS = {
    "weapon": "⚔️ Оружие",
    "shield": "🛡️ Щит",
    "helmet": "🪖 Шлем",
    "gloves": "🧤 Перчатки",
    "armor": "👕 Доспехи",
    "boots": "🥾 Обувь",
    "amulet": "📿 Амулет",
    "ring": "💍 Кольцо",
    "potion": "🧪 Эликсир",
    "misc": "📦 Разное",
}

LOCATIONS = {
    "lager": "🏕️ Лагерь",
    "oboz": "🚛 Обоз",
    "les": "🌲 Лес",
    "promysel": "🌲 Промысел",
    "peshera": "🕳️ Пещера",
    "zastava": "🛡️ Застава",
    "hram voina": "⛪ Храм Войны",
}

CSS = """
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
*{box-sizing:border-box} body{margin:0;background:#0f2118;font-family:Arial}
.wrap{max-width:520px;margin:0 auto;background:#e8d6a8;min-height:100vh;padding:15px;padding-bottom:80px}
.card{background:#fdf6c8;border:2px solid #8a6a3d;border-radius:12px;padding:12px;margin:10px 0}
.card-green{background:#e8ffd6;border:2px solid green;border-radius:12px;padding:12px;margin:10px 0}
.card-blue{background:#e8f5ff;border:2px solid #3aa0ff;border-radius:12px;padding:12px;margin:10px 0}
.card-red{background:#ffe8e8;border:2px solid #c92a2a;border-radius:12px;padding:12px;margin:10px 0}
input,select{width:100%;padding:10px;margin:5px 0;border:2px solid #8a6a3d;border-radius:8px;background:#fff}
.btn{width:100%;padding:12px;border:0;border-radius:8px;font-weight:900;font-size:16px;cursor:pointer;margin-top:8px}
.btn-orange{background:linear-gradient(#ffb84d,#ff7a00);color:#fff}
.btn-green{background:#2e7d32;color:#fff}
.btn-red{background:#c92a2a;color:#fff}
.btn-dark{background:#111;color:#ffd700;border:2px solid #ffd700}
.btn-blue{background:#1a5fb4;color:#fff}
.small{font-size:12px;color:#555}
.flex{display:flex;gap:8px}
.flex>*{flex:1}
.top-nav{display:flex;gap:6px;flex-wrap:wrap;margin-bottom:10px}
.top-nav a{flex:1;text-align:center;background:#0a2642;color:#fff;text-decoration:none;padding:10px;border-radius:8px;font-size:13px;font-weight:900}
h2,h3{text-align:center}
</style>
"""

def _nav():
    return f"""
    <div class="top-nav">
        <a href="/admin">👑 Админка</a>
        <a href="/admin/items">🛒 Вещи</a>
        <a href="/admin/players">👥 Игроки</a>
        <a href="/admin/monsters">👹 Монстры</a>
        <a href="/game">🎮 В игру</a>
    </div>
    """

# ================= ГЛАВНАЯ АДМИНКИ / ВЕЩИ =================
@admin_bp.route("/items", methods=["GET", "POST"])
def admin_items():
    if not _is_admin():
        return "⛔ Нет доступа! <a href='/game'>На главную</a>"
    msg = ""
    shop = _load_json("shop")
    if not isinstance(shop, dict):
        shop = {}

    # ---------- POST ----------
    if request.method == "POST":
        action = request.form.get("action")

        def _int(n):
            try:
                return int(request.form.get(n) or 0)
            except:
                return 0

        # 1. СОЗДАТЬ ВЕЩЬ
        if action == "create":
            cat = request.form.get("cat", "weapon")
            new_item = {
                "id": request.form.get("item_id", "").strip() or f"item_{int(time.time())}",
                "name": request.form.get("name", "Новая вещь"),
                "icon": request.form.get("icon", "📦"),
                "damage": _int("damage"),
                "accuracy": _int("accuracy"),
                "armor": _int("armor"),
                "dodge": _int("dodge"),
                "block": _int("block"),
                "hp": _int("hp"),
                "stun": _int("stun"),
                "gold": _int("gold"),
                "silver": _int("silver"),
                "rubin": _int("rubin"),
                "level": _int("level") or 1,
                "location": request.form.get("location") or None,
                "desc": request.form.get("desc", ""),
            }
            if cat not in shop:
                shop[cat] = []
            shop[cat].append(new_item)
            _save_json("shop", shop)
            msg = f"✅ Создано: {new_item['name']} (ID: {new_item['id']})"

        # 2. ВЫДАТЬ ВЕЩЬ ИГРОКУ
        elif action == "give":
            login = request.form.get("target_login", "").strip()
            cat = request.form.get("cat")
            item_id = request.form.get("item_id")
            p = _get_player_by_login(login)
            if not p:
                msg = "❌ Игрок не найден"
            else:
                try:
                    conn, is_pg = _get_db()
                    cur = conn.cursor()
                    q = "SELECT inventory, equipped FROM players WHERE id=%s" if is_pg else "SELECT inventory, equipped FROM players WHERE id=?"
                    cur.execute(q, (p["id"],))
                    r = cur.fetchone()
                    inv = []
                    eq = {}
                    if r:
                        try: inv = json.loads(r["inventory"] or "[]")
                        except: inv = []
                        try: eq = json.loads(r["equipped"] or "{}")
                        except: eq = {}
                    inv.append({"id": item_id, "cat": cat})
                    q2 = "UPDATE players SET inventory=%s, equipped=%s WHERE id=%s" if is_pg else "UPDATE players SET inventory=?, equipped=? WHERE id=?"
                    cur.execute(q2, (json.dumps(inv), json.dumps(eq), p["id"]))
                    conn.commit(); cur.close(); conn.close()
                    msg = f"✅ Выдано {login}: {item_id} ({cat})"
                except Exception as e:
                    msg = f"❌ Ошибка выдачи: {e}"

        # 3. ВЫДАТЬ ВАЛЮТУ / ПРЕМИУМ / УРОВЕНЬ
        elif action == "give_currency":
            login = request.form.get("target_login", "").strip()
            p = _get_player_by_login(login)
            if not p:
                msg = "❌ Игрок не найден"
            else:
                try:
                    add_gold = _int("add_gold"); add_silver = _int("add_silver"); add_rubin = _int("add_rubin"); add_exp = _int("add_exp")
                    prem_days = _int("premium_days")
                    conn, is_pg = _get_db()
                    cur = conn.cursor()
                    q = "UPDATE players SET gold=gold+%s, silver=silver+%s, rubin=rubin+%s, exp=exp+%s WHERE id=%s" if is_pg else "UPDATE players SET gold=gold+?, silver=silver+?, rubin=rubin+?, exp=exp+? WHERE id=?"
                    cur.execute(q, (add_gold, add_silver, add_rubin, add_exp, p["id"]))
                    conn.commit()
                    prem_txt = ""
                    if prem_days > 0:
                        secs = prem_days * 86400 if prem_days < 9999 else 365*10*86400
                        new_until = int(time.time()) + secs
                        q2 = "UPDATE players SET premium_until=%s WHERE id=%s" if is_pg else "UPDATE players SET premium_until=? WHERE id=?"
                        cur.execute(q2, (new_until, p["id"]))
                        conn.commit()
                        prem_txt = f" | 👑 Премиум {prem_days} дн."
                    cur.close(); conn.close()
                    msg = f"✅ Выдано {login}: +{add_gold}🪙 +{add_silver}⚪ +{add_rubin}💎 +{add_exp} XP{prem_txt}"
                except Exception as e:
                    msg = f"❌ Ошибка: {e}"

        # 4. УДАЛИТЬ ВЕЩЬ
        elif action == "delete":
            cat = request.form.get("cat"); item_id = request.form.get("item_id")
            if cat in shop:
                shop[cat] = [x for x in shop[cat] if str(x.get("id")) != str(item_id)]
                _save_json("shop", shop)
                msg = f"🗑️ Удалено {item_id}"

        # 5. РЕДАКТИРОВАТЬ ВЕЩЬ
        elif action == "edit":
            cat = request.form.get("cat"); item_id = request.form.get("item_id")
            if cat in shop:
                for it in shop[cat]:
                    if str(it.get("id")) == str(item_id):
                        it["name"] = request.form.get("name", it.get("name"))
                        it["icon"] = request.form.get("icon", it.get("icon"))
                        it["damage"] = _int("damage"); it["accuracy"] = _int("accuracy"); it["armor"] = _int("armor")
                        it["dodge"] = _int("dodge"); it["block"] = _int("block"); it["hp"] = _int("hp"); it["stun"] = _int("stun")
                        it["gold"] = _int("gold"); it["silver"] = _int("silver"); it["rubin"] = _int("rubin")
                        it["level"] = _int("level") or 1
                        it["desc"] = request.form.get("desc", it.get("desc", ""))
                        break
                _save_json("shop", shop)
                msg = f"✅ Отредактировано: {item_id}"
        shop = _load_json("shop")

    # ---------- HTML СПИСОК ВЕЩЕЙ ----------
    items_html = ""
    total = 0
    for cat, lst in shop.items():
        total += len(lst)
        items_html += f"<h3>{CATS.get(cat, cat)} — {len(lst)} шт.</h3>"
        for it in lst:
            stats = f"⚔️{it.get('damage',0)} 🎯{it.get('accuracy',0)} 🛡️{it.get('armor',0)} 💨{it.get('dodge',0)} 🧱{it.get('block',0)} ❤️{it.get('hp',it.get('health',0))} 💫{it.get('stun',0)}"
            price = f"{it.get('gold',0)}🪙 {it.get('silver',0)}⚪ {it.get('rubin',0)}💎"
            loc = it.get('location') or "везде"
            items_html += f"""
            <div class="card">
                <div style="display:flex;gap:10px;align-items:center">
                    <div style="font-size:36px">{it.get('icon','📦')}</div>
                    <div style="flex:1">
                        <b>{it.get('name')}</b> <span class="small">ID: {it.get('id')}</span><br>
                        <span class="small">{stats}</span><br>
                        <span class="small">Цена: {price} | Ур. {it.get('level',1)} | Локация: {loc}</span><br>
                        <span class="small">{it.get('desc','')}</span>
                    </div>
                </div>
                <form method="post" class="card-green" style="margin-top:8px">
                    <input type="hidden" name="action" value="give">
                    <input type="hidden" name="cat" value="{cat}">
                    <input type="hidden" name="item_id" value="{it.get('id')}">
                    <b>🎁 Выдать игроку</b>
                    <input name="target_login" placeholder="Логин игрока, напр. warrior123" required>
                    <button class="btn btn-green">🎁 ВЫДАТЬ ЭТУ ВЕЩЬ</button>
                </form>
                <details style="margin-top:6px">
                    <summary>✏️ Редактировать</summary>
                    <form method="post">
                        <input type="hidden" name="action" value="edit">
                        <input type="hidden" name="cat" value="{cat}">
                        <input type="hidden" name="item_id" value="{it.get('id')}">
                        Название: <input name="name" value="{it.get('name','')}">
                        Иконка: <input name="icon" value="{it.get('icon','📦')}">
                        <div class="flex"><div>Урон <input name="damage" type="number" value="{it.get('damage',0)}"></div><div>Точность <input name="accuracy" type="number" value="{it.get('accuracy',0)}"></div></div>
                        <div class="flex"><div>Броня <input name="armor" type="number" value="{it.get('armor',0)}"></div><div>Уворот <input name="dodge" type="number" value="{it.get('dodge',0)}"></div></div>
                        <div class="flex"><div>Блок <input name="block" type="number" value="{it.get('block',0)}"></div><div>ХП <input name="hp" type="number" value="{it.get('hp',0)}"></div></div>
                        Оглушение: <input name="stun" type="number" value="{it.get('stun',0)}">
                        <div class="flex"><div>Золото <input name="gold" type="number" value="{it.get('gold',0)}"></div><div>Серебро <input name="silver" type="number" value="{it.get('silver',0)}"></div><div>Рубины <input name="rubin" type="number" value="{it.get('rubin',0)}"></div></div>
                        Уровень: <input name="level" type="number" value="{it.get('level',1)}">
                        Описание: <input name="desc" value="{it.get('desc','')}">
                        <button class="btn btn-blue">💾 Сохранить изменения</button>
                    </form>
                </details>
                <form method="post" onsubmit="return confirm('Удалить вещь {it.get('name')}?')">
                    <input type="hidden" name="action" value="delete">
                    <input type="hidden" name="cat" value="{cat}">
                    <input type="hidden" name="item_id" value="{it.get('id')}">
                    <button class="btn btn-red">🗑️ Удалить вещь</button>
                </form>
            </div>
            """

    cat_options = "".join([f'<option value="{k}">{v}</option>' for k, v in CATS.items()])
    loc_options = '<option value="">Везде</option>' + "".join([f'<option value="{k}">{v}</option>' for k, v in LOCATIONS.items()])

    html = f"""
    {CSS}
    <div class="wrap">
        {_nav()}
        <h2>🛒 АДМИН: ВЕЩИ</h2>
        <p style="text-align:center">Всего вещей: <b>{total}</b> | Игроков: <b>{len(_get_all_players())}</b></p>
        <p style="text-align:center;color:green;font-weight:900">{msg}</p>

        <div class="card-green">
            <h3>🎁 Быстрая выдача валюты + Премиум</h3>
            <form method="post">
                <input type="hidden" name="action" value="give_currency">
                Логин игрока: <input name="target_login" placeholder="warrior123" required>
                <div class="flex"><div>+ Золото <input name="add_gold" type="number" value="0"></div><div>+ Серебро <input name="add_silver" type="number" value="0"></div></div>
                <div class="flex"><div>+ Рубины <input name="add_rubin" type="number" value="0"></div><div>+ Опыт <input name="add_exp" type="number" value="0"></div></div>
                <b>👑 Премиум:</b>
                <select name="premium_days">
                    <option value="0">Не выдавать</option>
                    <option value="7">7 дней</option>
                    <option value="30">30 дней</option>
                    <option value="9999">Навсегда</option>
                </select>
                <button class="btn btn-green">🎁 ВЫДАТЬ ВАЛЮТУ + ПРЕМИУМ</button>
            </form>
        </div>

        <div class="card-blue">
            <h3>➕ Создать новую вещь</h3>
            <form method="post">
                <input type="hidden" name="action" value="create">
                <b>Тип вещи:</b> <select name="cat">{cat_options}</select>
                ID (латиницей, без пробелов): <input name="item_id" placeholder="mech_topor" required>
                Название: <input name="name" placeholder="Меч Топор" required>
                Иконка (эмодзи): <input name="icon" value="🗡️">
                <h4>⚔️ Характеристики — 7 статов</h4>
                <div class="flex"><div>Урон <input name="damage" type="number" value="0"></div><div>Точность <input name="accuracy" type="number" value="0"></div></div>
                <div class="flex"><div>Броня <input name="armor" type="number" value="0"></div><div>Уворот <input name="dodge" type="number" value="0"></div></div>
                <div class="flex"><div>Блок <input name="block" type="number" value="0"></div><div>Здоровье <input name="hp" type="number" value="0"></div></div>
                Оглушение: <input name="stun" type="number" value="0">
                <h4>💰 Цена в магазине</h4>
                <div class="flex"><div>Золото <input name="gold" type="number" value="0"></div><div>Серебро <input name="silver" type="number" value="0"></div><div>Рубины <input name="rubin" type="number" value="0"></div></div>
                Уровень для покупки: <input name="level" type="number" value="1">
                Локация магазина: <select name="location">{loc_options}</select>
                Описание: <input name="desc" placeholder="Крутой меч, даёт +10 урона">
                <button class="btn btn-orange">➕ СОЗДАТЬ ВЕЩЬ</button>
            </form>
        </div>

        <h3>📦 Все вещи в игре — {total}</h3>
        {items_html if items_html else "<p style='text-align:center'>Пока нет вещей. Создай первую выше 👆</p>"}

        <a href="/admin" style="display:block;text-align:center;margin-top:16px">← Назад в админку</a>
        <a href="/game" style="display:block;text-align:center;margin-top:8px">🎮 В игру</a>
    </div>
    """
    return render_template_string(html)
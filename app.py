import os, random, json, time, re
from flask import Flask, request, send_from_directory, session, redirect, jsonify, render_template_string, render_template
try:
    import psycopg2
    from psycopg2.extras import RealDictCursor
except ImportError:
    psycopg2 = None
    RealDictCursor = None
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime, timezone
from engine import calc_hit

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "battle2026_long_key_123")
DATABASE_URL = os.environ.get("DATABASE_URL")
if DATABASE_URL and DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)

XP_TABLE = [0, 0, 100, 300, 700, 1400, 2600, 4600, 7900, 13300, 22100, 36400, 59600, 97200, 158100, 256700, 416300, 674600, 1092600, 1769000, 2863500, 4634500]
MAX_LVL = 21
ADMIN_LOGIN = "admin"

try:
    from admin import admin_bp
    app.register_blueprint(admin_bp)
    print("ADMIN OK")
except Exception as e:
    print(f"Admin blueprint NOT loaded: {e}")

def get_lvl_by_xp(xp):
    lvl = 1
    for i in range(1, MAX_LVL + 1):
        if xp >= XP_TABLE[i]: lvl = i
        else: break
    return lvl

def load_json(name):
    path = os.path.join(os.path.dirname(__file__), "data", f"{name}.json")
    try:
        with open(path, encoding="utf-8") as f: return json.load(f)
    except: return {}

def save_json(name, data):
    path = os.path.join(os.path.dirname(__file__), "data", f"{name}.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f: json.dump(data, f, ensure_ascii=False, indent=2)

LOCATIONS = load_json("locations") or {
  "lager": {"name": "🏕️ Лагерь", "desc": "Безопасное место", "theme": "lager", "min_level": 1},
  "oboz": {"name": "🚛 Обоз", "desc": "Торговый обоз", "theme": "oboz", "min_level": 1},
  "les": {"name": "🌲 Лес", "desc": "Тёмный лес", "theme": "les", "min_level": 5},
  "promysel": {"name": "🌲 Промысел", "desc": "Охота", "theme": "forest", "min_level": 1},
  "peshera": {"name": "🕳️ Пещера", "desc": "Тёмная пещера", "theme": "cave", "min_level": 10},
  "zastava": {"name": "🛡️ Застава", "desc": "Граница", "theme": "zastava", "min_level": 1},
  "hram voina": {"name": "⛪ Храм Войны", "desc": "Святилище", "theme": "hram", "min_level": 15}
}
DEFAULT_MONSTERS = load_json("monsters") or {
    "warrior": {"name": "Древний воин", "img": "ancient_warrior.png", "hp": 200, "damage": 12, "accuracy": 100, "armor": 5, "evasion": 8, "stun": 5, "gold": 2, "silver": 10, "rubin": 0, "exp": 50, "location": "lager"},
    "wolf": {"name": "Волк", "img": "spirit_wolf_left.png", "hp": 150, "damage": 10, "accuracy": 110, "armor": 3, "evasion": 15, "stun": 5, "gold": 4, "silver": 15, "rubin": 0, "exp": 40, "location": "les"},
}
SHOP = load_json("shop") or {}

def get_db():
    if DATABASE_URL:
        return psycopg2.connect(DATABASE_URL, cursor_factory=RealDictCursor)
    else:
        import sqlite3
        conn = sqlite3.connect('/tmp/battle.db'); conn.row_factory = sqlite3.Row; return conn

def premium_left(premium_until):
    if not premium_until: return None
    if isinstance(premium_until, str):
        try: premium_until = datetime.fromisoformat(premium_until)
        except: return None
    now = datetime.now(timezone.utc)
    if premium_until.tzinfo is None: premium_until = premium_until.replace(tzinfo=timezone.utc)
    diff = int((premium_until - now).total_seconds())
    if diff <= 0: return None
    d = diff // 86400; h = (diff % 86400) // 3600; m = (diff % 3600) // 60; s = diff % 60
    return d, h, m, s, int(premium_until.timestamp() * 1000)

def _premium_ts(v):
    if v is None: return 0
    if isinstance(v, (int, float)): return int(v)
    if isinstance(v, datetime):
        if v.tzinfo is None: v = v.replace(tzinfo=timezone.utc)
        return int(v.timestamp())
    try: return int(float(str(v)))
    except: return 0

def is_premium(p):
    if not p: return False
    try: return _premium_ts(p.get("premium_until", 0)) > int(time.time())
    except: return False

@app.context_processor
def inject_premium():
    try:
        uid = session.get("uid") or session.get("user_id")
        if not uid: return {"PREMIUM_UNTIL_MS": 0}
        conn = get_db(); cur = conn.cursor()
        if DATABASE_URL: cur.execute("SELECT premium_until FROM players WHERE id=%s", (uid,))
        else: cur.execute("SELECT premium_until FROM players WHERE id=?", (uid,))
        row = cur.fetchone(); cur.close(); conn.close()
        if row and row["premium_until"]:
            dt = row["premium_until"]
            if isinstance(dt, str): dt = datetime.fromisoformat(dt)
            if dt.tzinfo is None: dt = dt.replace(tzinfo=timezone.utc)
            return {"PREMIUM_UNTIL_MS": int(dt.timestamp()*1000)}
    except: pass
    return {"PREMIUM_UNTIL_MS": 0}

def init_db():
    try:
        conn = get_db(); cur = conn.cursor()
        if DATABASE_URL:
            cur.execute("CREATE TABLE IF NOT EXISTS players (id SERIAL PRIMARY KEY, name TEXT, login TEXT UNIQUE, password TEXT, gold INT DEFAULT 15, silver INT DEFAULT 50, rubin INT DEFAULT 0, exp INT DEFAULT 0, level INT DEFAULT 1, hp INT DEFAULT 20, wins INT DEFAULT 1, losses INT DEFAULT 0, premium_until BIGINT DEFAULT 0, inventory TEXT DEFAULT '[]', equipped TEXT DEFAULT '{}')")
            cur.execute("CREATE TABLE IF NOT EXISTS chat_messages (id SERIAL PRIMARY KEY, uid INT, tab TEXT DEFAULT 'all', text TEXT, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
            cur.execute("CREATE TABLE IF NOT EXISTS fights (uid INT PRIMARY KEY, enemy TEXT, enemy_hp INT, enemy_max INT, enemy_dmg_min INT, enemy_dmg_max INT, enemy_img TEXT, enemy_name TEXT, my_hp INT, hit_count INT DEFAULT 0, super_used INT DEFAULT 0, super_hits INT DEFAULT 0, shield_active BOOLEAN DEFAULT FALSE, reward_g INT DEFAULT 0, reward_s INT DEFAULT 0, reward_r INT DEFAULT 0, last_seen BIGINT DEFAULT 0)")
        else:
            cur.execute("CREATE TABLE IF NOT EXISTS players (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, login TEXT UNIQUE, password TEXT, gold INT DEFAULT 15, silver INT DEFAULT 50, rubin INT DEFAULT 0, exp INT DEFAULT 0, level INT DEFAULT 1, hp INTEGER DEFAULT 20, wins INT DEFAULT 1, losses INT DEFAULT 0, premium_until INTEGER DEFAULT 0, inventory TEXT DEFAULT '[]', equipped TEXT DEFAULT '{}')")
            cur.execute("CREATE TABLE IF NOT EXISTS chat_messages (id INTEGER PRIMARY KEY AUTOINCREMENT, uid INT, tab TEXT DEFAULT 'all', text TEXT, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
            cur.execute("CREATE TABLE IF NOT EXISTS fights (uid INTEGER PRIMARY KEY, enemy TEXT, enemy_hp INTEGER, enemy_max INTEGER, enemy_dmg_min INTEGER, enemy_dmg_max INTEGER, enemy_img TEXT, enemy_name TEXT, my_hp INTEGER, hit_count INTEGER DEFAULT 0, super_used INTEGER DEFAULT 0, super_hits INTEGER DEFAULT 0, shield_active INTEGER DEFAULT 0, reward_g INTEGER DEFAULT 0, reward_s INTEGER DEFAULT 0, reward_r INTEGER DEFAULT 0, last_seen INTEGER DEFAULT 0)")
        conn.commit(); cur.close(); conn.close()
    except Exception as e: print(f"DB INIT ERROR: {e}")
init_db()

def get_fight_db(uid):
    if not uid: return None
    try:
        conn = get_db(); cur = conn.cursor()
        q = "SELECT * FROM fights WHERE uid=%s" if DATABASE_URL else "SELECT * FROM fights WHERE uid=?"
        cur.execute(q, (uid,)); row = cur.fetchone(); cur.close(); conn.close()
        if not row: return None
        return dict(row)
    except Exception as e: print(f"get_fight error {e}"); return None

def save_fight_db(uid, data):
    try:
        conn = get_db(); cur = conn.cursor()
        if DATABASE_URL:
            cur.execute("INSERT INTO fights (uid, enemy, enemy_hp, enemy_max, enemy_dmg_min, enemy_dmg_max, enemy_img, enemy_name, my_hp, hit_count, super_used, super_hits, shield_active, reward_g, reward_s, reward_r, last_seen) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (uid) DO UPDATE SET enemy=EXCLUDED.enemy, enemy_hp=EXCLUDED.enemy_hp, enemy_max=EXCLUDED.enemy_max, enemy_dmg_min=EXCLUDED.enemy_dmg_min, enemy_dmg_max=EXCLUDED.enemy_dmg_max, enemy_img=EXCLUDED.enemy_img, enemy_name=EXCLUDED.enemy_name, my_hp=EXCLUDED.my_hp, hit_count=EXCLUDED.hit_count, super_used=EXCLUDED.super_used, super_hits=EXCLUDED.super_hits, shield_active=EXCLUDED.shield_active, reward_g=EXCLUDED.reward_g, reward_s=EXCLUDED.reward_s, reward_r=EXCLUDED.reward_r, last_seen=EXCLUDED.last_seen", (uid, data.get("enemy"), data.get("enemy_hp"), data.get("enemy_max"), data.get("enemy_dmg_min",2), data.get("enemy_dmg_max",4), data.get("enemy_img"), data.get("enemy_name"), data.get("my_hp"), data.get("hit_count",0), data.get("super_used",0), data.get("super_hits",0), bool(data.get("shield_active", False)), data.get("reward_g",0), data.get("reward_s",0), data.get("reward_r",0), int(data.get("last_seen", time.time()))))
        else:
            cur.execute("INSERT OR REPLACE INTO fights (uid, enemy, enemy_hp, enemy_max, enemy_dmg_min, enemy_dmg_max, enemy_img, enemy_name, my_hp, hit_count, super_used, super_hits, shield_active, reward_g, reward_s, reward_r, last_seen) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (uid, data.get("enemy"), data.get("enemy_hp"), data.get("enemy_max"), data.get("enemy_dmg_min",2), data.get("enemy_dmg_max",4), data.get("enemy_img"), data.get("enemy_name"), data.get("my_hp"), data.get("hit_count",0), data.get("super_used",0), data.get("super_hits",0), 1 if data.get("shield_active") else 0, data.get("reward_g",0), data.get("reward_s",0), data.get("reward_r",0), int(data.get("last_seen", time.time()))))
        conn.commit(); cur.close(); conn.close()
    except Exception as e: print(f"save_fight error {e}")

def clear_fight_db(uid):
    try:
        conn = get_db(); cur = conn.cursor()
        q = "DELETE FROM fights WHERE uid=%s" if DATABASE_URL else "DELETE FROM fights WHERE uid=?"
        cur.execute(q, (uid,)); conn.commit(); cur.close(); conn.close()
    except: pass
    session.pop("battle_state", None); session.pop("enemy_hp", None); session.modified = True

def apply_offline_damage(uid, fight):
    if not fight: return fight
    now = int(time.time()); last = int(fight.get("last_seen") or now); passed = now - last
    if passed < 8: return fight
    hits = min(passed // 8, 5); dmg_total = 0
    for _ in range(hits): dmg_total += random.randint(int(fight.get("enemy_dmg_min",2)), int(fight.get("enemy_dmg_max",4)))
    if fight.get("shield_active"):
        dmg_total = max(0, dmg_total - random.randint(int(fight.get("enemy_dmg_min",2)), int(fight.get("enemy_dmg_max",4)))); fight["shield_active"] = False
    fight["my_hp"] = max(0, int(fight.get("my_hp",20)) - dmg_total); fight["last_seen"] = now
    fight["_offline_dmg"] = dmg_total; fight["_offline_hits"] = hits
    return fight

# ===== ИСПРАВЛЕННЫЙ before_request — НЕ БЛОКИРУЕТ КНОПКИ =====
@app.before_request
def block_exit_during_fight():
    if request.path.startswith("/static/"): return None
    if request.path.startswith("/admin"): return None
    if request.path.startswith("/api/"): return None
    if request.path in ["/", "/login", "/reg", "/logout", "/fight", "/fight_battle", "/battle_result", "/battle"]:
        return None
    if "uid" not in session: return None
    # ВАЖНО: POST никогда не блокируем — иначе Купить / Надеть / Выдать не работают
    if request.method == "POST": return None
    # Только GET-переходы во время живого боя
    if request.endpoint in ["game", "map_page", "promysel", "go_loc", "shop", "shop_cat", "hero", "hero_equipment", "hero_equipment_slot", "top", "online", "quests", "chat_page", "bank", "pvp", "clan", "alliance", "premium", "player_view"]:
        f = get_fight_db(session.get("uid"))
        if f and int(f.get("enemy_hp", 1)) > 0 and int(f.get("my_hp", 1)) > 0:
            return redirect("/fight_battle")
    return None

def get_monsters():
    data = load_json("monsters")
    if not data: return DEFAULT_MONSTERS
    for kk in data:
        if "location" not in data[kk]: data[kk]["location"] = "promysel"
    return data

def save_monster(key, data):
    monsters = get_monsters(); monsters[key] = data; save_json("monsters", monsters)

def delete_monster(key):
    monsters = get_monsters()
    if key in monsters: del monsters[key]; save_json("monsters", monsters)

def convert_silver(uid):
    try:
        conn = get_db(); cur = conn.cursor()
        if DATABASE_URL: cur.execute("SELECT silver, gold FROM players WHERE id=%s",(uid,))
        else: cur.execute("SELECT silver, gold FROM players WHERE id=?",(uid,))
        row = cur.fetchone()
        if not row: cur.close(); conn.close(); return
        s = int(row["silver"] or 0); g = int(row["gold"] or 0)
        if s >= 100:
            if DATABASE_URL: cur.execute("UPDATE players SET gold=%s, silver=%s WHERE id=%s",(g+s//100, s%100, uid))
            else: cur.execute("UPDATE players SET gold=?, silver=? WHERE id=?",(g+s//100, s%100, uid))
            conn.commit()
        cur.close(); conn.close()
    except: pass

def get_player(uid):
    try:
        convert_silver(uid)
        conn = get_db(); cur = conn.cursor()
        if DATABASE_URL: cur.execute("SELECT * FROM players WHERE id=%s",(uid,))
        else: cur.execute("SELECT * FROM players WHERE id=?",(uid,))
        row = cur.fetchone(); cur.close(); conn.close()
        if not row: return None
        return dict(row)
    except: return None

def get_inv(p):
    if not p: return []
    try: return json.loads(p.get("inventory") or "[]")
    except: return []

def get_eq(p):
    if not p: return {}
    try: return json.loads(p.get("equipped") or "{}")
    except: return {}

def save_inv(uid, inv, eq):
    conn = get_db(); cur = conn.cursor()
    if DATABASE_URL: cur.execute("UPDATE players SET inventory=%s, equipped=%s WHERE id=%s", (json.dumps(inv), json.dumps(eq), uid))
    else: cur.execute("UPDATE players SET inventory=?, equipped=? WHERE id=?", (json.dumps(inv), json.dumps(eq), uid))
    conn.commit(); cur.close(); conn.close()

def find_item_by_id(item_id):
    data = load_json("shop")
    for cat, lst in data.items():
        if not isinstance(lst, list): continue
        for it in lst:
            if str(it.get("id")) == str(item_id):
                it = dict(it); it["cat"] = cat; return it
    return None

def get_slot(it):
    if it.get("slot"): return it["slot"]
    cat = it.get("cat",""); name = it.get("name","").lower()
    if cat == "weapon": return "weapon"
    if cat == "shield": return "shield"
    if "щит" in name: return "shield"
    if "шлем" in name or "каска" in name: return "helmet"
    if "перчат" in name: return "gloves"
    if cat == "armor": return "armor"
    if "ботин" in name or "сапог" in name or "обув" in name: return "boots"
    if cat == "amulet": return "amulet"
    if "кольцо" in name: return "ring"
    if cat == "ring": return "ring"
    if cat == "potion": return "elixir"
    if "зелье" in name or "эликсир" in name: return "elixir"
    return "misc"

def total_stats(p):
    eq = get_eq(p)
    bonus = {"damage":0, "accuracy":0, "armor":0, "dodge":0, "block":0, "hp":0, "stun":0}
    for slot, item_id in eq.items():
        it = find_item_by_id(item_id)
        if it:
            bonus["damage"] += int(it.get("damage") or 0)
            bonus["accuracy"] += int(it.get("accuracy") or 0)
            bonus["armor"] += int(it.get("armor") or 0)
            bonus["dodge"] += int(it.get("dodge") or 0)
            bonus["block"] += int(it.get("block") or 0)
            bonus["hp"] += int(it.get("hp") or it.get("health") or 0)
            bonus["stun"] += int(it.get("stun") or 0)
    return bonus

def is_admin():
    if "uid" not in session: return False
    p = get_player(session["uid"])
    if not p: return False
    return p.get("login") == ADMIN_LOGIN

def vals(p):
    if not p: return (1, 20, 0, 15, 50)
    try: return int(p.get("level",1)), int(p.get("hp",20)), int(p.get("rubin",0)), int(p.get("gold",15)), int(p.get("silver",50))
    except: return (1, 20, 0, 15, 50)

def add_win(uid):
    try:
        rg = session.get("reward_g", 0); rs = session.get("reward_s", 0); rr = session.get("reward_r", 0)
        f = get_fight_db(uid)
        if f:
            rg = int(f.get("reward_g", rg or 0)); rs = int(f.get("reward_s", rs or 0)); rr = int(f.get("reward_r", rr or 0))
        p = get_player(uid)
        base_exp = 10
        try:
            MONS = get_monsters(); m_cfg = MONS.get(f.get("enemy", "warrior") if f else "warrior", {}); base_exp = int(m_cfg.get("exp", m_cfg.get("xp", 10)) or 10)
        except: pass
        add_exp = base_exp; add_g, add_s, add_r = int(rg), int(rs), int(rr)
        session["last_reward_text"] = f"Опыт: {base_exp}<br>Рубины: {add_r} 💎<br>Золото: {add_g} 🪙"
        if p and is_premium(p):
            bonus_exp = int(base_exp * 0.25); bonus_r = int(add_r * 0.5); bonus_g = int(add_g * 0.5)
            add_exp = base_exp + bonus_exp; add_r = add_r + bonus_r; add_g = add_g + bonus_g
            session["last_reward_text"] = f"👑 Премиум бонус!<br>Опыт: {base_exp}+{bonus_exp}<br>Рубины: {int(rr)}+{bonus_r} 💎<br>Золото: {int(rg)}+{bonus_g} 🪙"
        try:
            pname = (p.get("name") if p else "Герой") or "Герой"
            ename = (f.get("enemy_name") if f else "Враг") or "Враг"
            session["battle_result"] = {"winners": [{"name": pname, "damage": int(f.get("player_damage", 0) or 0), "exp": int(add_exp)}], "losers": [{"name": ename, "damage": int(f.get("enemy_damage", 0) or 0), "exp": 0}], "silver": int(add_s), "gold": int(add_g), "rubin": int(add_r), "drop": ""}
        except: pass
        conn = get_db(); cur = conn.cursor()
        if DATABASE_URL: cur.execute("UPDATE players SET wins=COALESCE(wins,0)+1, gold=COALESCE(gold,0)+%s, silver=COALESCE(silver,0)+%s, rubin=COALESCE(rubin,0)+%s, exp=COALESCE(exp,0)+%s WHERE id=%s",(add_g, add_s, add_r, add_exp, uid))
        else: cur.execute("UPDATE players SET wins=COALESCE(wins,0)+1, gold=COALESCE(gold,0)+?, silver=COALESCE(silver,0)+?, rubin=COALESCE(rubin,0)+?, exp=COALESCE(exp,0)+? WHERE id=?",(add_g, add_s, add_r, add_exp, uid))
        conn.commit()
        if DATABASE_URL: cur.execute("SELECT exp FROM players WHERE id=%s",(uid,))
        else: cur.execute("SELECT exp FROM players WHERE id=?",(uid,))
        row = cur.fetchone(); exp_now = int(row["exp"] if isinstance(row,dict) else row[0] or 0)
        new_lvl = min(get_lvl_by_xp(exp_now), MAX_LVL)
        if DATABASE_URL: cur.execute("UPDATE players SET level=%s WHERE id=%s",(new_lvl, uid))
        else: cur.execute("UPDATE players SET level=? WHERE id=?",(new_lvl, uid))
        conn.commit(); cur.close(); conn.close(); convert_silver(uid); clear_fight_db(uid)
    except Exception as e: print(f"add_win error {e}")

def add_loss(uid):
    try:
        conn = get_db(); cur = conn.cursor()
        if DATABASE_URL: cur.execute("UPDATE players SET losses=COALESCE(losses,0)+1 WHERE id=%s",(uid,))
        else: cur.execute("UPDATE players SET losses=COALESCE(losses,0)+1 WHERE id=?",(uid,))
        conn.commit(); cur.close(); conn.close(); clear_fight_db(uid)
    except: pass

BASE_CSS = """<meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1, user-scalable=no"><style>*{box-sizing:border-box}body{margin:0;background:#0f2118;font-family:Arial}.wrap{width:100%;max-width:480px;margin:0 auto;min-height:100dvh;background:#12261a;padding-bottom:90px}.btn-orange{display:block;width:90%;margin:10px auto;background:linear-gradient(#ffb84d,#ff8c00);border:2px solid #5a3e22;border-radius:6px;padding:12px;text-align:center;font-weight:bold;font-size:18px;color:#3d2817;text-decoration:none;cursor:pointer}input,select{width:100%;padding:10px;margin:5px 0;border:2px solid #8a6a3d;border-radius:8px;background:#fdf6c8}.player-card{display:flex;gap:12px;align-items:center;background:#fdf6c8;border:2px solid #8a6a3d;border-radius:12px;padding:10px;margin:8px 0;color:#3d2817;text-decoration:none}.player-card img{width:52px;height:52px;object-fit:cover;border-radius:50%;border:2px solid #c9a45c;background:#fff}</style>"""
MENU_HTML = """<div style="text-align:center;padding:10px"><a href="/game" style="color:#fceabb">← На главную</a></div>"""
def render_page(inner_html, show_menu=True):
    return render_template_string(BASE_CSS + inner_html + (MENU_HTML if show_menu else ""))

@app.route("/static/<path:filename>")
def static_files(filename): return send_from_directory('static', filename)

@app.route("/")
def root():
    if "uid" in session: return redirect("/game")
    html = '''<div class="wrap" style="padding:20px">
    <div style="background:#0a1e35;border:2px solid gold;border-radius:12px;padding:14px;text-align:center;color:#fff"><h2 style="color:#ffd700;margin:0">⚔️ БИТВА ГЕРОЕВ</h2><form method="post" action="/login"><input name="login" placeholder="Логин" required><input name="password" type="password" placeholder="Пароль" required><button class="btn-orange">Войти в игру</button></form></div>
    <div style="background:#0a1e35;border:2px solid gold;border-radius:12px;padding:14px;text-align:center;color:#fff;margin-top:12px"><h2 style="color:#ffd700;margin:0">🛡️ НОВЫЙ ГЕРОЙ</h2><form method="post" action="/reg"><input name="name" placeholder="Имя героя" required><input name="login" placeholder="Логин" required><input name="password" type="password" placeholder="Пароль" required><button class="btn-orange">Создать персонажа</button></form></div></div>'''
    return render_template_string(BASE_CSS+html)

@app.route("/login", methods=["POST"])
def login():
    lg = request.form.get("login","").strip(); pw = request.form.get("password","")
    conn = get_db(); cur = conn.cursor()
    if DATABASE_URL: cur.execute("SELECT * FROM players WHERE login=%s",(lg,))
    else: cur.execute("SELECT * FROM players WHERE login=?",(lg,))
    row = cur.fetchone(); cur.close(); conn.close()
    if row and check_password_hash(row["password"], pw):
        session["uid"] = row["id"]; session["my_hp"] = 20; session["current_loc"] = "lager"
        if get_fight_db(row["id"]): return redirect("/fight_battle")
        return redirect("/game")
    return "Неверный пароль <a href='/'>назад</a>"

@app.route("/reg", methods=["GET","POST"])
def reg():
    if request.method == "POST":
        name = request.form.get("name","").strip(); lg = request.form.get("login","").strip(); pw = request.form.get("password","")
        try:
            conn = get_db(); cur = conn.cursor(); h = generate_password_hash(pw)
            if DATABASE_URL:
                cur.execute("INSERT INTO players (name,login,password,gold,silver,rubin) VALUES (%s,%s,%s,15,50,0) RETURNING id",(name,lg,h)); uid = cur.fetchone()["id"]
            else:
                cur.execute("INSERT INTO players (name,login,password,gold,silver,rubin) VALUES (?,?,?,15,50,0)",(name,lg,h)); uid = cur.lastrowid
            conn.commit(); cur.close(); conn.close()
            session["uid"] = uid; session["my_hp"] = 20; session["current_loc"] = "lager"
            return redirect("/game")
        except Exception as e: return f"Логин занят {e} <a href='/reg'>назад</a>"
    html = '<div class="wrap" style="padding:20px"><h2>Регистрация</h2><form method="post"><input name="name" placeholder="Имя" required><input name="login" placeholder="Логин" required><input name="password" type="password" placeholder="Пароль" required><button class="btn-orange">Создать</button></form></div>'
    return render_template_string(BASE_CSS+html)

@app.route("/logout")
def logout(): session.clear(); return redirect("/")

@app.route("/map")
def map_page():
    if "uid" not in session: return redirect("/")
    links = ""
    for code, info in LOCATIONS.items():
        if code == "promysel": continue
        links += f'<a href="/loc/{code}" style="display:block;background:rgba(8,30,55,.92);border:2px solid #3aa0ff;padding:16px;color:#fff;text-decoration:none;font-size:20px;font-weight:bold;border-radius:8px;margin-bottom:10px">{info["name"]}</a>'
    return render_page(f'<div style="max-width:480px;margin:0 auto;padding:10px"><h3 style="color:#fff;text-align:center">📍 КАРТА МИРА</h3>{links}<a href="/game" class="btn-orange">← Вернуться</a></div>', True)

# ===== ГЛАВНАЯ — ВСЕ КНОПКИ ВОССТАНОВЛЕНЫ =====
@app.route("/game")
def game():
    if "uid" not in session: return redirect("/")
    p = get_player(session["uid"]); l, h, r, g, s = vals(p)
    exp = int(p.get("exp",0)); nick = p.get("name","Воин")
    current = request.args.get("loc") or session.get("current_loc") or "lager"; session["current_loc"] = current
    loc_title = LOCATIONS.get(current, {}).get("name", "🏕️ Лагерь")
    lvl_exp = XP_TABLE[MAX_LVL] if l >= MAX_LVL else XP_TABLE[l+1]
    exp_per = 100 if l >= MAX_LVL else max(0, min(100, int((exp - XP_TABLE[l]) * 100 / max(1, (XP_TABLE[l+1] - XP_TABLE[l])))))
    admin_btn = '<a href="/admin" style="display:block;background:linear-gradient(#ff0000,#8b0000);color:#fff;text-align:center;padding:12px;text-decoration:none;font-weight:900;border-radius:8px;margin:8px 0;border:2px solid gold">👑 АДМИН ПАНЕЛЬ</a><a href="/admin/items" style="display:block;background:#111;color:#ffd700;text-align:center;padding:10px;text-decoration:none;font-weight:900;border-radius:8px;margin:8px 0;border:2px solid #ffd700">🛒 АДМИН: ВЕЩИ</a><a href="/admin/players" style="display:block;background:#111;color:#fff;text-align:center;padding:10px;text-decoration:none;font-weight:900;border-radius:8px;margin:8px 0;border:2px solid #fff">👥 АДМИН: ИГРОКИ</a><a href="/admin/monsters" style="display:block;background:#111;color:#ff9c9c;text-align:center;padding:10px;text-decoration:none;font-weight:900;border-radius:8px;margin:8px 0;border:2px solid #ff9c9c">👹 АДМИН: МОНСТРЫ</a>' if is_admin() else ""
    html = f'''<div style="max-width:480px;margin:0 auto;min-height:100vh;padding:10px"><div style="background:rgba(8,30,55,.9);border:2px solid #4a7ba6;padding:8px;text-align:center;color:#fff;font-weight:900;font-size:22px;border-radius:8px">BATTLE</div>{admin_btn}
    <div style="margin-top:8px;background:rgba(8,30,55,.88);border:2px solid #4a7ba6;padding:8px;display:flex;justify-content:space-around;font-weight:900;color:#fff;font-size:18px;border-radius:8px"><span>💎 {r}</span><span>🪙 {s}</span><span>🟡 {g}</span></div>
    <div style="margin-top:8px;background:rgba(8,30,55,.88);border:2px solid #4a7ba6;padding:8px 12px;display:flex;align-items:center;gap:10px;color:#fff;border-radius:8px"><div style="background:linear-gradient(#e8c268,#9a741f);width:42px;height:48px;display:flex;align-items:center;justify-content:center;font-weight:900;font-size:22px">{l}</div><div style="flex:1"><div style="font-weight:800">{nick} • {exp}/{lvl_exp}</div><div style="height:8px;background:#0a1a2a;border-radius:10px;margin-top:4px;overflow:hidden"><div style="width:{exp_per}%;height:100%;background:#7ab8ff"></div></div></div></div>
    <div style="flex:1;display:flex;justify-content:space-between;gap:8px;margin:14px 0">
    <div style="display:flex;flex-direction:column;gap:10px;width:104px">
        <a href="/top" style="background:#0a2642;border:2px solid #4a7ba6;color:#fff;text-decoration:none;text-align:center;padding:10px;border-radius:6px">🏆<br>Топ</a>
        <a href="/clan" style="background:#0a2642;border:2px solid #4a7ba6;color:#fff;text-decoration:none;text-align:center;padding:10px;border-radius:6px">👥<br>Клан</a>
        <a href="/alliance" style="background:#0a2642;border:2px solid #4a7ba6;color:#fff;text-decoration:none;text-align:center;padding:10px;border-radius:6px">🤝<br>Альянс</a>
        <a href="/shop" style="background:#0a2642;border:2px solid #4a7ba6;color:#fff;text-decoration:none;text-align:center;padding:10px;border-radius:6px">🛒<br>Магазин</a>
        <a href="/bank" style="background:#0a2642;border:2px solid #4a7ba6;color:#fff;text-decoration:none;text-align:center;padding:10px;border-radius:6px">🏦<br>Банк</a>
    </div>
    <div style="flex:1;text-align:center"><div style="background:rgba(8,30,55,.92);border:2px solid #4a7ba6;padding:14px;border-radius:12px"><b style="color:#f5d98a">Текущая зона</b><div style="font-size:24px;font-weight:bold;color:#fff;margin:10px 0">{loc_title}</div></div></div>
    <div style="display:flex;flex-direction:column;gap:10px;width:104px">
        <a href="/quests" style="background:#0a2642;border:2px solid #4a7ba6;color:#fff;text-decoration:none;text-align:center;padding:10px;border-radius:6px">📜<br>Квесты</a>
        <a href="/online" style="background:#0a2642;border:2px solid #4a7ba6;color:#fff;text-decoration:none;text-align:center;padding:10px;border-radius:6px">🟢<br>Онлайн</a>
        <a href="/premium" style="background:#0a2642;border:2px solid #4a7ba6;color:#fff;text-decoration:none;text-align:center;padding:10px;border-radius:6px">⭐<br>Премиум</a>
        <a href="/chat" style="background:#0a2642;border:2px solid #4a7ba6;color:#fff;text-decoration:none;text-align:center;padding:10px;border-radius:6px">💬<br>Чат</a>
        <a href="/logout" style="background:#0a2642;border:2px solid #4a7ba6;color:#fff;text-decoration:none;text-align:center;padding:10px;border-radius:6px">🚪<br>Выход</a>
        <a href="/pvp" style="background:#0a2642;border:2px solid #4a7ba6;color:#fff;text-decoration:none;text-align:center;padding:10px;border-radius:6px">⚔️<br>PVP</a>
    </div></div>
    <div style="display:flex;gap:10px"><a href="/promysel" style="flex:1;background:#0a2642;border:2px solid #4a7ba6;color:#fff;text-decoration:none;text-align:center;padding:12px;border-radius:8px">🌲<br>Промысел</a><a href="/map" style="flex:2;background:linear-gradient(#1a3a5a,#0a1e35);border:2px solid #e8c268;color:#f5e6b0;text-decoration:none;text-align:center;padding:12px;font-weight:900;font-size:22px;border-radius:8px">📍 КАРТА</a><a href="/hero" style="flex:1;background:#0a2642;border:2px solid #4a7ba6;color:#fff;text-decoration:none;text-align:center;padding:12px;border-radius:8px">👤<br>Герой</a></div></div>'''
    return render_page(html, False)

def _monster_cards(monsters, loc_code):
    cards = ""
    for key, cfg in monsters.items():
        if cfg.get("location", "promysel") != loc_code: continue
        dmg = cfg.get("damage", 10)
        cards += f'<div style="background:#3d2817;padding:6px;border-radius:6px;margin:10px 0"><div style="background:#f5e6c0;border:2px solid #5a3e22;border-radius:6px;padding:12px;display:flex;gap:12px;align-items:center"><img src="/static/{cfg["img"]}" style="width:55px;height:55px;object-fit:contain"><div style="flex:1"><b>{cfg["name"]}</b><br><small>HP: {cfg["hp"]} | Урон: {dmg} | Награда: {cfg.get("gold",0)}🪙 {cfg.get("silver",0)}⚪ {cfg.get("rubin",0)}💎</small></div><a href="/fight/{key}" style="background:linear-gradient(#ff6b6b,#c92a2a);border:2px solid #5a3e22;border-radius:6px;padding:8px 16px;color:white;font-weight:bold;text-decoration:none">Атаковать</a></div></div>'
    return cards

@app.route("/promysel")
def promysel():
    if "uid" not in session: return redirect("/")
    if request.args.get("loc"): session["current_loc"] = request.args.get("loc")
    cur = session.get("current_loc", "lager"); cards = _monster_cards(get_monsters(), cur)
    if not cards: cards = '<p style="text-align:center">В этой локации пока нет монстров.</p>'
    return render_page(f'<div class="wrap" style="padding:10px"><h3 style="text-align:center">🌲 Промысел - {LOCATIONS.get(cur, {}).get("name", cur)}</h3>{cards}<a href="/game" class="btn-orange">← На главную</a></div>', True)

@app.route("/loc/<code>")
def go_loc(code):
    if "uid" not in session: return redirect("/")
    if code == "promysel": return redirect("/promysel")
    if code not in LOCATIONS: return redirect("/game")
    session["current_loc"] = code
    return render_page(f'<div class="wrap" style="padding:10px"><h3 style="text-align:center">{LOCATIONS[code]["name"]}</h3><a href="/promysel?loc={code}" class="btn-orange">🌲 Промысел</a><a href="/game" class="btn-orange">← На главную</a><a href="/map" class="btn-orange">📍 Карта</a></div>', True)

@app.route("/fight/<monster>")
def fight(monster):
    if "uid" not in session: return redirect("/")
    existing = get_fight_db(session["uid"])
    if existing and int(existing.get("enemy_hp", 0)) > 0 and int(existing.get("my_hp", 0)) > 0: return redirect("/fight_battle")
    MONSTERS = get_monsters(); p = get_player(session["uid"]); l, h, r, g, s_ = vals(p)
    cfg = MONSTERS.get(monster, MONSTERS["warrior"])
    save_fight_db(session["uid"], {"enemy": monster, "enemy_hp": cfg.get("hp", 20), "enemy_max": cfg.get("hp", 20), "enemy_dmg_min": cfg.get("damage", 10), "enemy_dmg_max": cfg.get("damage", 10), "enemy_img": cfg.get("img", "ancient_warrior.png"), "enemy_name": cfg["name"], "my_hp": h, "hit_count": 0, "super_used": 0, "super_hits": 0, "shield_active": False, "reward_g": cfg.get("gold", 2), "reward_s": cfg.get("silver", 10), "reward_r": cfg.get("rubin", 0), "last_seen": int(time.time())})
    session["battle_state"] = {"razgon": 1.0, "hits": 0, "armor_broken": 0, "armor_broken_turns": 0}
    session["enemy_type"] = cfg["name"]; session["enemy_hp"] = cfg.get("hp", 20); session["enemy_max"] = cfg.get("hp", 20)
    session["my_hp"] = h; session["hit_count"] = 0; session["rewarded"] = False; session["super_used"] = 0; session["super_hits"] = 0; session["shield_active"] = False
    session["reward_g"] = cfg.get("gold", 2); session["reward_s"] = cfg.get("silver", 10); session["reward_r"] = cfg.get("rubin", 0); session.modified = True
    return redirect("/fight_battle")

@app.route("/fight_battle", methods=["GET", "POST"])
def fight_battle():
    if "uid" not in session: return redirect("/")
    uid = session["uid"]; f = get_fight_db(uid)
    if not f:
        if "enemy_hp" not in session: return redirect("/promysel")
        f = {"enemy": "warrior", "enemy_hp": session.get("enemy_hp", 20), "enemy_max": session.get("enemy_max", 20), "enemy_dmg_min": 10, "enemy_dmg_max": 10, "enemy_img": session.get("enemy_img", "ancient_warrior.png"), "enemy_name": session.get("enemy_type", "Враг"), "my_hp": session.get("my_hp", 20), "hit_count": 0, "super_used": 0, "super_hits": 0, "shield_active": False, "reward_g": 0, "reward_s": 0, "reward_r": 0, "last_seen": int(time.time())}
        save_fight_db(uid, f)
    f = apply_offline_damage(uid, f)
    if int(f.get("my_hp", 1)) <= 0: add_loss(uid); return redirect("/game")
    f["last_seen"] = int(time.time()); save_fight_db(uid, f)
    p = get_player(uid); lvl, my_max_hp, rubin, gold, silver = vals(p)
    if request.method == "POST":
        data = request.get_json(silent=True) or {}; m = data.get("m") or request.form.get("m", "hit")
        if m == "run": return jsonify({"status": "blocked", "msg": "⛔ Из боя нельзя выйти!", "enemy_hp": int(f["enemy_hp"]), "my_hp": int(f["my_hp"]), "finished": False})
        cur_my = int(f["my_hp"]); cur_en = int(f["enemy_hp"]); hit_cnt = int(f.get("hit_count",0)); super_used = int(f.get("super_used",0)); super_hits = int(f.get("super_hits",0))
        st = total_stats(p)
        p_toch = 100 + int(st.get("accuracy", 0)); p_block = int(st.get("block", 0)) + 5; p_uron = 10 + int(st.get("damage", 0)); p_bron = int(st.get("armor", 0)); p_glush = int(st.get("stun", 0)) + 5; p_uvorot = 10 + int(st.get("dodge", 0))
        MONS = get_monsters(); mcfg = MONS.get(f.get("enemy", "warrior"), {})
        e_toch = int(mcfg.get("accuracy", 100)); e_uron = int(mcfg.get("damage", 10)); e_bron = int(mcfg.get("armor", 0)); e_glush = int(mcfg.get("stun", 5)); e_uvorot = int(mcfg.get("evasion", 10))
        missed = False; blocked = False; is_crit = False; stunned = False; dmg = 0; edmg = 0
        state = session.get("battle_state", {"razgon": 1.0, "hits": 0, "armor_broken": 0, "armor_broken_turns": 0})
        def enemy_hit():
            nonlocal cur_my
            if f.get("shield_active"): f["shield_active"] = False; return 0
            a = {"damage": e_uron, "accuracy": e_toch, "armor": e_bron, "evasion": e_uvorot, "stun": e_glush, "hp": cur_en}
            d = {"damage": p_uron, "accuracy": p_toch, "armor": p_bron, "evasion": p_uvorot, "stun": p_glush, "block": p_block, "hp": cur_my}
            s2 = {"razgon": 1.0, "hits": 0, "armor_broken": 0}
            r = calc_hit(a, d, s2)
            if r["result"] == "miss": return 0
            cur_my = max(0, cur_my - r["dmg"]); return r["dmg"]
        if m == "shield" and cur_my > 0 and cur_en > 0:
            f["shield_active"] = True; edmg = enemy_hit()
        elif m == "enemy_turn" and cur_my > 0 and cur_en > 0:
            if f.get("shield_active"): edmg = 0; f["shield_active"] = False
            else: edmg = enemy_hit()
        elif m == "hit" and cur_my > 0 and cur_en > 0:
            a = {"damage": p_uron, "accuracy": p_toch, "armor": p_bron, "evasion": p_uvorot, "stun": p_glush, "block": p_block, "hp": cur_my}
            d = {"damage": e_uron, "accuracy": e_toch, "armor": e_bron, "evasion": e_uvorot, "stun": e_glush, "hp": cur_en}
            r = calc_hit(a, d, state)
            dmg = r["dmg"]; missed = r["result"]=="miss"; blocked = r["result"]=="block"; stunned = r["stunned"]; cur_en = d["hp"]
            hit_cnt += 1; super_hits += 1
        elif m == "super" and cur_my > 0 and cur_en > 0 and super_used < 4 and super_hits >= 5:
            dmg = max(1, (p_uron - e_bron) * 2); cur_en = max(0, cur_en - dmg); super_used += 1; super_hits = 0; is_crit = True
        session["battle_state"] = state; session.modified = True
        f["enemy_hp"] = cur_en; f["my_hp"] = cur_my; f["hit_count"] = hit_cnt; f["super_used"] = super_used; f["super_hits"] = super_hits; f["last_seen"] = int(time.time())
        save_fight_db(uid, f)
        finished = cur_en <= 0 or cur_my <= 0; won = cur_en <= 0 and cur_my > 0
        base_g = int(f.get("reward_g", 0) or 0); base_s = int(f.get("reward_s", 0) or 0); base_r = int(f.get("reward_r", 0) or 0)
        base_exp = int(mcfg.get("exp", mcfg.get("xp", 100)) or 100)
        rg_f, rs_f, rr_f, re_f = base_g, base_s, base_r, base_exp
        reward_text = f"Опыт: {base_exp}<br>Рубины: {base_r} 💎<br>Золото: {base_g} 🪙"
        if won and is_premium(p):
            be = int(base_exp*0.5); br = int(base_r*0.5); bg = int(base_g*0.7); re_f = base_exp+be; rr_f = base_r+br; rg_f = base_g+bg
            reward_text = f"👑 Премиум бонус!<br>Опыт: {base_exp}+{be}<br>Рубины: {base_r}+{br} 💎<br>Золото: {base_g}+{bg} 🪙"
        if finished:
            if won: add_win(uid)
            else: add_loss(uid)
        return jsonify({"enemy_hp": cur_en, "enemy_max": int(f.get("enemy_max",20)), "my_hp": cur_my, "my_max": my_max_hp, "dmg": dmg, "last_dmg": dmg, "edmg": edmg, "hit_count": hit_cnt, "hit_cnt": hit_cnt, "super_used": super_used, "super_hits": super_hits, "need_for_next": max(0, 5-super_hits), "missed": missed, "blocked": blocked, "stunned": stunned, "crit": is_crit, "finished": finished, "won": won, "is_win": won, "enemy_name": f.get("enemy_name"), "enemy_img": f.get("enemy_img"), "reward_g": rg_f, "reward_s": rs_f, "reward_r": rr_f, "reward_exp": re_f, "reward_text": reward_text, "razgon": state.get("razgon", 1.0)})
    return render_template("battle.html", lvl=lvl, enemy_type=f.get("enemy_name", "Враг"), enemy_img=f.get("enemy_img", "ancient_warrior.png"), player_img="barbarian_game_size.png", my_hp=int(f.get("my_hp",20)), my_max_hp=my_max_hp, my_per=int(int(f.get("my_hp",20))*100/max(1,my_max_hp)), enemy_hp=int(f.get("enemy_hp",20)), enemy_max=int(f.get("enemy_max",20)), enemy_per=int(int(f.get("enemy_hp",20))*100/max(1,int(f.get("enemy_max",20)))), super_used=int(f.get("super_used",0)), need_for_next=max(0,5-int(f.get("super_hits",0))), hit_cnt=int(f.get("hit_count",0)))

@app.route('/battle_result')
def battle_result():
    if "uid" not in session: return redirect('/game')
    d = session.get("battle_result")
    if not d: return redirect('/game')
    return render_template('battle_result.html', winners=d.get("winners", []), losers=d.get("losers", []), silver_reward=d.get("silver", 0), gold_reward=d.get("gold", 0), rubin_reward=d.get("rubin", 0), drop_item=d.get("drop", ""), next_url='/game')

@app.route("/premium")
def premium():
    if "uid" not in session: return redirect("/")
    p = get_player(session["uid"]); left = premium_left(p.get("premium_until") if p else None)
    return render_page(f'<div class="wrap" style="padding:20px;text-align:center"><h2>⭐ Премиум</h2><p>{"Активен: "+str(left[0])+" дн. "+str(left[1])+" ч." if left else "Не активен"}</p><p>1000 💎 — 30 дней</p><a href="/buy_premium" class="btn-orange">Купить за 1000 💎</a><a href="/game" class="btn-orange">← Назад</a></div>', True)

@app.route("/buy_premium")
def buy_premium():
    if "uid" not in session: return redirect("/")
    p = get_player(session["uid"])
    if not p: return redirect("/")
    rubin = int(p.get("rubin", 0) or 0)
    if rubin < 1000: return render_page('<div class="wrap"><p style="text-align:center">Не хватает 💎! Нужно 1000.</p><a href="/premium" class="btn-orange">← Назад</a></div>', True)
    now = int(time.time()); old_until = int(p.get("premium_until", 0) or 0); new_until = max(old_until, now) + 30*86400
    conn = get_db(); cur = conn.cursor()
    if DATABASE_URL: cur.execute("UPDATE players SET rubin=%s, premium_until=%s WHERE id=%s", (rubin-1000, new_until, session["uid"]))
    else: cur.execute("UPDATE players SET rubin=?, premium_until=? WHERE id=?", (rubin-1000, new_until, session["uid"]))
    conn.commit(); cur.close(); conn.close(); return redirect("/premium")

# --- ЧАТ ---
BAD_WORDS = ["бля", "хуй", "пизд", "сука", "ебан", "нахуй", "fuck", "shit"]; CHAT_SPAM = {}
def chat_check(uid, text):
    if "http://" in text or "https://" in text or "t.me/" in text or "www." in text: return False, "Ссылки запрещены!"
    low = text.lower()
    for w in BAD_WORDS:
        if w in low: return False, "Мат запрещён!"
    now = time.time(); lst = [t for t in CHAT_SPAM.get(uid, []) if now-t < 10]; lst.append(now); CHAT_SPAM[uid] = lst
    if len(lst) >= 5: return False, "Спам!"
    return True, "ok"
@app.route("/chat")
def chat_page():
    if "uid" not in session: return redirect("/")
    p = get_player(session["uid"]); nick = p.get("name","Воин")
    html = f'''<div class="wrap" style="padding:10px"><h2 style="text-align:center;color:#fff">💬 ЧАТ — {nick}</h2><div style="display:flex;gap:6px"><button onclick="setTab('all')" style="flex:1;padding:8px">Все</button><button onclick="setTab('clan')" style="flex:1;padding:8px">Клан</button><button onclick="setTab('trade')" style="flex:1;padding:8px">Торговля</button></div><div id="chatBox" style="background:#fdf6c8;border-radius:10px;padding:10px;min-height:320px;margin-top:8px">Загрузка...</div><div style="display:flex;gap:6px;margin-top:8px"><input id="chatInput" placeholder="Написать..." style="flex:1"><button onclick="sendChat()" style="padding:12px">➤</button></div><a href="/game" class="btn-orange">← На главную</a></div>
    <script>let curTab='all';function setTab(t){{curTab=t;loadChat();}}async function loadChat(){{let r=await fetch('/api/chat?tab='+curTab);let d=await r.json();let b=document.getElementById('chatBox');b.innerHTML=d.length?d.map(m=>`<div><b>${{m.name}}</b> <small>${{m.time}}</small><br>${{m.text}}</div>`).join(''):'<p>Пока пусто</p>';}}async function sendChat(){{let i=document.getElementById('chatInput');let t=i.value.trim();if(!t)return;let r=await fetch('/api/chat',{{method:'POST',headers:{{'Content-Type':'application/json'}},body:JSON.stringify({{tab:curTab,text:t}})}});let d=await r.json();if(!d.ok){{alert(d.msg);return;}}i.value='';loadChat();}}setInterval(loadChat,3000);loadChat();</script>'''
    return render_page(html, False)
@app.route("/api/chat", methods=["GET","POST"])
def api_chat():
    if "uid" not in session: return jsonify([])
    if request.method == "GET":
        tab = request.args.get("tab","all")
        try:
            conn=get_db(); cur=conn.cursor(); ph = "%s" if DATABASE_URL else "?"
            if tab=="all": cur.execute("SELECT c.text, c.created_at, p.name, p.level FROM chat_messages c JOIN players p ON p.id=c.uid ORDER BY c.id DESC LIMIT 50")
            else: cur.execute(f"SELECT c.text, c.created_at, p.name, p.level FROM chat_messages c JOIN players p ON p.id=c.uid WHERE c.tab={ph} ORDER BY c.id DESC LIMIT 50",(tab,))
            rows=cur.fetchall(); cur.close(); conn.close()
            out=[]
            for row in reversed(rows): out.append({"text":row["text"],"time":str(row["created_at"])[:16],"name":row["name"],"lvl":row["level"]})
            return jsonify(out)
        except: return jsonify([])
    data = request.get_json(silent=True) or {}; text = str(data.get("text","")).strip()[:200]; tab = data.get("tab","all")
    if not text: return jsonify({"ok":False,"msg":"Пустое сообщение"})
    ok, msg = chat_check(session["uid"], text)
    if not ok: return jsonify({"ok":False,"msg":msg})
    try:
        conn=get_db(); cur=conn.cursor()
        if DATABASE_URL: cur.execute("INSERT INTO chat_messages (uid, tab, text) VALUES (%s,%s,%s)",(session["uid"],tab,text))
        else: cur.execute("INSERT INTO chat_messages (uid, tab, text) VALUES (?,?,?)",(session["uid"],tab,text))
        conn.commit(); cur.close(); conn.close(); return jsonify({"ok":True})
    except Exception as e: return jsonify({"ok":False,"msg":str(e)})

# --- МАГАЗИН — ВСЕ 8 КАТЕГОРИЙ ВОССТАНОВЛЕНО ---
@app.route("/shop")
def shop():
    if "uid" not in session: return redirect("/")
    p = get_player(session["uid"]); l, h, r, g, s = vals(p); cur_loc = session.get("current_loc", "lager"); cur_loc_name = LOCATIONS.get(cur_loc, {}).get("name", "Лагерь")
    return render_page(f'<div class="wrap" style="padding:12px;text-align:center"><h2 style="color:#fff">🛒 МАГАЗИН — {cur_loc_name}</h2><p style="color:#fff">💎 {r} 🪙 {g} ⚪ {s}</p><a href="/shop/weapon" class="btn-orange">🗡️ Оружие</a><a href="/shop/armor" class="btn-orange">🛡️ Броня</a><a href="/shop/potion" class="btn-orange">🧪 Зелья</a><a href="/shop/amulet" class="btn-orange">🔮 Амулеты</a><a href="/shop/misc" class="btn-orange">📦 Разное</a><a href="/shop/auction" class="btn-orange">🏆 Аукцион</a><a href="/shop/sell" class="btn-orange">💰 Продать</a><a href="/shop/chars" class="btn-orange">🧝 Персонажи</a><a href="/game" class="btn-orange">← На главную</a></div>', False)
@app.route("/shop/<cat>")
def shop_cat(cat):
    if "uid" not in session: return redirect("/")
    p = get_player(session["uid"]); l, h, r, g, s = vals(p)
    names={"weapon":"🗡️ Оружие","armor":"🛡️ Броня","potion":"🧪 Зелья","amulet":"🔮 Амулеты","misc":"📦 Разное","auction":"🏆 Аукцион","sell":"💰 Продать","chars":"🧝 Персонажи"}
    title=names.get(cat,"Магазин"); cur_loc = session.get("current_loc","lager"); shop_data = load_json("shop"); items = [it for it in shop_data.get(cat, []) if not it.get("location") or it.get("location")==cur_loc]
    cards = ""
    if cat in ["auction","sell","chars"]:
        cards = '<div style="background:#fdf6c8;border-radius:10px;padding:20px">Раздел скоро откроется! Скоро тут будет аукцион, продажа и персонажи.</div>'
    else:
        for it in items:
            price = f'{it.get("gold",0)} 🪙 {it.get("silver",0)} ⚪ {it.get("rubin",0)} 💎'
            stats = f'⚔️{it.get("damage",0)} 🎯{it.get("accuracy",0)} 🛡️{it.get("armor",0)} 💨{it.get("dodge",0)} 🧱{it.get("block",0)} ❤️{it.get("hp",it.get("health",0))} 💫{it.get("stun",0)}'
            locked = int(it.get("level",1) or 1) > int(l or 1)
            btn = f'<button disabled>Нужен {it.get("level")} ур.</button>' if locked else f'<form method="POST" action="/shop/buy/{cat}/{it.get("id")}"><button style="width:100%;padding:10px;background:#ff8c00;color:#fff;border:0;border-radius:8px;font-weight:900">Купить</button></form>'
            cards += f'<div style="background:#fdf6c8;border:2px solid #8a6a3d;border-radius:10px;padding:10px;margin:8px;text-align:left"><b>{it.get("name")}</b><br><small>{it.get("desc","")}</small><br><small>{stats}</small><br><b>{price}</b><br>{btn}</div>'
    if not cards: cards = '<p style="color:#fff">В этой локации нет товаров.</p>'
    msg = request.args.get("msg","")
    return render_page(f'<div class="wrap" style="padding:15px;text-align:center"><h2 style="color:#fff">{title}</h2><p style="color:#fff">📍 {LOCATIONS.get(cur_loc,{}).get("name",cur_loc)} • 💎 {r} 🪙 {g} ⚪ {s}</p><p style="color:green">{msg}</p>{cards}<a href="/shop" class="btn-orange">← К магазину</a></div>', True)
@app.route("/shop/buy/<cat>/<item_id>", methods=["POST"])
def shop_buy(cat, item_id):
    if "uid" not in session: return redirect("/")
    shop_data = load_json("shop"); items = shop_data.get(cat, []); item = next((x for x in items if str(x.get("id"))==str(item_id)), None)
    if not item: return redirect(f"/shop/{cat}?msg=Товар не найден")
    cur_loc = session.get("current_loc","lager")
    if item.get("location") and item.get("location") != cur_loc: return redirect(f"/shop/{cat}?msg=Не в этой локации!")
    p = get_player(session["uid"]); l, h, r, g, s = vals(p)
    if int(l or 1) < int(item.get("level",1) or 1): return redirect(f"/shop/{cat}?msg=Нужен уровень!")
    need_g=int(item.get("gold") or 0); need_s=int(item.get("silver") or 0); need_r=int(item.get("rubin") or 0)
    if g < need_g or s < need_s or r < need_r: return redirect(f"/shop/{cat}?msg=Не хватает денег!")
    try:
        conn=get_db(); cur=conn.cursor()
        if DATABASE_URL: cur.execute("UPDATE players SET gold=gold-%s, silver=silver-%s, rubin=rubin-%s WHERE id=%s",(need_g,need_s,need_r,session["uid"]))
        else: cur.execute("UPDATE players SET gold=gold-?, silver=silver-?, rubin=rubin-? WHERE id=?",(need_g,need_s,need_r,session["uid"]))
        conn.commit(); cur.close(); conn.close(); p2=get_player(session["uid"]); inv=get_inv(p2); eq=get_eq(p2); inv.append({"id":item.get("id"),"cat":cat}); save_inv(session["uid"],inv,eq)
    except Exception as e: return redirect(f"/shop/{cat}?msg=Ошибка: {e}")
    return redirect(f"/shop/{cat}?msg=✅ Куплено: {item.get('name','')}")

# --- ГЕРОЙ — ВСЕ СЛОТЫ ВОССТАНОВЛЕНО ---
@app.route("/hero")
def hero():
    if "uid" not in session: return redirect("/")
    p=get_player(session["uid"]); l,hr,r,g,s=vals(p); bonus=total_stats(p); nick=p.get("name","Воин"); exp=int(p.get("exp",0)); wins=int(p.get("wins",0)); losses=int(p.get("losses",0))
    hp = 20 + l*10 + bonus.get("hp",0); dmg = 10 + bonus.get("damage",0); armor = bonus.get("armor",0); dodge = 10 + bonus.get("dodge",0); acc = 100 + bonus.get("accuracy",0); block = bonus.get("block",0); stun = 5 + bonus.get("stun",0)
    return render_page(f'''<div class="wrap" style="padding:15px"><h2 style="text-align:center;color:#fff">🧝 Герой {nick}</h2><p style="text-align:center;color:#fff">Уровень {l} / 21 | Опыт {exp} | Победы {wins} / Поражения {losses}</p><div style="background:#e8d5a3;color:#000;padding:15px;border-radius:10px;font-size:18px;line-height:2">
    <div style="display:flex;justify-content:space-between"><span>❤️ ХП:</span><span>{hp}</span></div>
    <div style="display:flex;justify-content:space-between"><span>⚔️ Урон:</span><span>{dmg} (+{bonus.get("damage",0)})</span></div>
    <div style="display:flex;justify-content:space-between"><span>🎯 Точность:</span><span>{acc}</span></div>
    <div style="display:flex;justify-content:space-between"><span>🛡️ Броня:</span><span>{armor} (+{bonus.get("armor",0)})</span></div>
    <div style="display:flex;justify-content:space-between"><span>💨 Уворот:</span><span>{dodge}</span></div>
    <div style="display:flex;justify-content:space-between"><span>💥 Оглушение:</span><span>{stun}</span></div>
    <div style="display:flex;justify-content:space-between"><span>🧱 Блок:</span><span>{block}</span></div></div>
    <a href="/hero/equipment" style="display:block;background:linear-gradient(#ffb84d,#ff7a00);color:#fff;text-decoration:none;font-weight:900;font-size:20px;padding:16px;border-radius:12px;text-align:center;margin:12px 0">🧥 СНАРЯЖЕНИЕ</a><a href="/game" class="btn-orange">⬅ Назад</a></div>''')
SLOTS = [("weapon","🗡️","Оружие"),("shield","🛡️","Щиты"),("helmet","🪖","Шлемы"),("gloves","🧤","Перчатки"),("armor","🦺","Доспехи"),("boots","🥾","Обувь"),("amulet","🔮","Амулеты"),("ring","💍","Кольца"),("elixir","🧪","Эликсиры"),]
@app.route("/hero/equipment")
def hero_equipment():
    if "uid" not in session: return redirect("/")
    p=get_player(session["uid"]); inv=get_inv(p); eq=get_eq(p)
    rows=""
    for slot, icon, name in SLOTS:
        worn=eq.get(slot); worn_it=find_item_by_id(worn) if worn else None
        cnt=sum(1 for e in inv if find_item_by_id(e.get("id") if isinstance(e,dict) else e) and get_slot(find_item_by_id(e.get("id") if isinstance(e,dict) else e))==slot)
        rows+=f'<a href="/hero/equipment/{slot}" style="text-decoration:none"><div style="display:flex;gap:12px;background:#162c46;border:2px solid #4a7ba6;border-radius:12px;padding:14px;margin-bottom:8px"><div style="font-size:26px">{icon}</div><div style="flex:1;color:#fff"><b>[{cnt}] {name}</b><br><small>{worn_it.get("name") if worn_it else "пусто — нажми чтобы надеть"}</small></div><div style="color:#e8c268">›</div></div></a>'
    return render_page(f'<div style="max-width:480px;margin:0 auto;padding:12px"><h2 style="color:#fff;text-align:center">🧥 СНАРЯЖЕНИЕ</h2>{rows}<a href="/hero" class="btn-orange">← К герою</a></div>', False)
@app.route("/hero/equipment/<slot>")
def hero_equipment_slot(slot):
    if "uid" not in session: return redirect("/")
    p=get_player(session["uid"]); inv=get_inv(p); eq=get_eq(p)
    cards=""; found=False
    for e in inv:
        iid=e.get("id") if isinstance(e,dict) else e; it=find_item_by_id(iid)
        if not it or get_slot(it)!=slot: continue
        found=True; is_worn=eq.get(slot)==str(iid)
        cards+=f'<div style="background:#e8d6a8;border-radius:12px;padding:10px;text-align:center"><div style="font-size:36px">{it.get("icon","📦")}</div><b>{it.get("name")}</b><br><small>⚔️{it.get("damage",0)} 🛡️{it.get("armor",0)} 💨{it.get("dodge",0)} 🧱{it.get("block",0)}</small><form method="post" action="{"/unequip/"+slot if is_worn else f"/equip/{slot}/{iid}"}"><button style="width:100%;padding:8px;margin-top:6px;background:{"#c92a2a;color:#fff" if is_worn else "#2e7d32;color:#fff"};border:0;border-radius:8px;font-weight:900">{"Снять" if is_worn else "Надеть"}</button></form></div>'
    if not found: cards='<p style="color:#fff;text-align:center">Тут пусто. Купи вещь в магазине 🛒<br><a href="/shop" style="color:#ffd700">→ В магазин</a></p>'
    else: cards=f'<div style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:8px">{cards}</div>'
    return render_page(f'<div style="max-width:480px;margin:0 auto;padding:12px"><h2 style="color:#fff;text-align:center">{slot}</h2>{cards}<a href="/hero/equipment" class="btn-orange">← Снаряжение</a></div>', False)
@app.route("/equip/<slot>/<item_id>", methods=["POST"])
def equip(slot, item_id):
    if "uid" not in session: return redirect("/")
    p=get_player(session["uid"]); inv=get_inv(p); eq=get_eq(p); eq[slot]=str(item_id); save_inv(session["uid"],inv,eq); return redirect(f"/hero/equipment/{slot}")
@app.route("/unequip/<slot>", methods=["POST"])
def unequip(slot):
    if "uid" not in session: return redirect("/")
    p=get_player(session["uid"]); inv=get_inv(p); eq=get_eq(p); eq.pop(slot,None); save_inv(session["uid"],inv,eq); return redirect(f"/hero/equipment/{slot}")

@app.route("/player/<int:pid>")
def player_view(pid):
    if "uid" not in session: return redirect("/")
    p=get_player(pid)
    if not p: return "Игрок не найден <a href='/online'>Назад</a>"
    return render_page(f'<div class="wrap" style="padding:15px;text-align:center"><h2>👤 {p.get("name")}</h2><p>@{p.get("login")}</p><div style="background:#fdf6c8;border-radius:10px;padding:14px;text-align:left"><b>Уровень:</b> {p.get("level")} / 21<br><b>HP:</b> {p.get("hp")}<br><b>Опыт:</b> {p.get("exp")}<br><b>Побед:</b> {p.get("wins")} | <b>Поражений:</b> {p.get("losses")}<br><b>Золото:</b> {p.get("gold")}🪙 {p.get("silver")}⚪ {p.get("rubin")}💎</div><a href="/online" class="btn-orange">← К игрокам</a></div>', True)
def _player_card(p, rank=None):
    pid=p["id"]; nm=p["name"]; lg=p["login"]
    rank_html=f"<b>#{rank}</b>" if rank else "<span>🟢</span>"
    return f'<a href="/player/{pid}" class="player-card">{rank_html}<img src="/static/barbarian_game_size.png"><div style="flex:1"><b>{nm}{" 👑" if lg==ADMIN_LOGIN else ""}</b><br><small>@{lg} • ⭐ {p["level"]} ур. • 🏆 {p["wins"]} поб.</small></div><span>➔</span></a>'
@app.route("/top")
def top():
    if "uid" not in session: return redirect("/")
    try:
        conn=get_db(); cur=conn.cursor(); cur.execute("SELECT * FROM players ORDER BY wins DESC, level DESC LIMIT 50"); rows=cur.fetchall(); cur.close(); conn.close()
    except: rows=[]
    items="".join([_player_card(r,i+1) for i,r in enumerate(rows)]) or '<p style="text-align:center">Пока пусто</p>'
    return render_page(f'<div class="wrap" style="padding:15px"><h2 style="text-align:center">🏆 Топ игроков</h2>{items}<a href="/game" class="btn-orange">← На главную</a></div>', True)
@app.route("/online")
def online():
    if "uid" not in session: return redirect("/")
    try:
        conn=get_db(); cur=conn.cursor(); cur.execute("SELECT * FROM players ORDER BY level DESC, wins DESC"); rows=cur.fetchall(); cur.close(); conn.close()
    except: rows=[]
    items="".join([_player_card(r) for r in rows]) or '<p>Пока никого</p>'
    return render_page(f'<div class="wrap" style="padding:15px"><h2 style="text-align:center">🟢 Онлайн — {len(rows)}</h2>{items}<a href="/game" class="btn-orange">← На главную</a></div>', True)
@app.route("/clan")
def clan():
    if "uid" not in session: return redirect("/")
    return render_page('<div class="wrap" style="padding:15px;text-align:center"><h2>🛡️ Клан</h2><div style="background:#fdf6c8;border-radius:10px;padding:20px">Тут скоро будут кланы! Создай свой клан после 5 уровня.</div><a href="/game" class="btn-orange">← На главную</a></div>', True)
@app.route("/alliance")
def alliance():
    if "uid" not in session: return redirect("/")
    return render_page('<div class="wrap" style="padding:15px;text-align:center"><h2>🤝 Альянс</h2><div style="background:#fdf6c8;border-radius:10px;padding:20px">Альянсы скоро появятся! Объединяй кланы.</div><a href="/game" class="btn-orange">← На главную</a></div>', True)
@app.route("/bank", methods=["GET","POST"])
def bank():
    if "uid" not in session: return redirect("/")
    p=get_player(session["uid"]); l,hr,r,g,s=vals(p)
    if request.method=="POST":
        try: amount=int(request.form.get("amount",0))
        except: amount=0
        if amount>0 and r>=amount and request.form.get("action")=="exchange":
            conn=get_db(); cur=conn.cursor()
            q="UPDATE players SET rubin=rubin-%s, gold=gold+%s WHERE id=%s" if DATABASE_URL else "UPDATE players SET rubin=rubin-?, gold=gold+? WHERE id=?"
            cur.execute(q,(amount,amount*500,session["uid"])); conn.commit(); cur.close(); conn.close(); return redirect("/bank")
    return render_page(f'<div class="wrap" style="padding:15px;text-align:center"><h2>🏦 Банк</h2><p>💎 {r} | 🪙 {g}</p><hr><h3>💎 Купить кристаллы</h3><p>100 💎 — 500 ₸</p><p>550 💎 — 2500 ₸</p><p>1200 💎 — 5000 ₸</p><p>3000 💎 — 10000 ₸</p><p>Переведи на Kaspi и напиши админу ник!</p><hr><h3>🔄 Обмен 1 💎 = 500 🪙</h3><form method="post"><input name="amount" type="number" placeholder="Сколько кристаллов"><button name="action" value="exchange" style="padding:10px 20px;background:#2e7d32;color:#fff;border:0;border-radius:8px;font-weight:900">Обменять</button></form><br><a href="/game"><button>⬅ Назад</button></a></div>')
@app.route("/pvp")
def pvp():
    uid = session.get("uid")
    if not uid: return redirect("/")
    r = get_player(uid)
    if not r: return redirect("/")
    try:
        return render_template("arena.html", open_duels=[], active_count=0, tourney_count=0, clan_count=0, p=r)
    except:
        return render_page('<div class="wrap" style="padding:15px;text-align:center"><h2>⚔️ PVP Арена</h2><div style="background:#fdf6c8;border-radius:10px;padding:20px">Арена скоро откроется! Пока бей монстров в Промысле.</div><a href="/game" class="btn-orange">← На главную</a></div>')

# --- КВЕСТЫ ---
from quests.quests import QUESTS_DEFS
def get_quest_state():
    if "quests_state" not in session: session["quests_state"] = {}
    return session["quests_state"]
@app.route("/quests")
def quests():
    if "uid" not in session: return redirect("/")
    conn=get_db(); cur=conn.cursor()
    if DATABASE_URL: cur.execute("SELECT wins, level FROM players WHERE id=%s",(session["uid"],))
    else: cur.execute("SELECT wins, level FROM players WHERE id=?",(session["uid"],))
    row=cur.fetchone(); cur.close(); conn.close()
    wins=int(row["wins"] or 0) if row else 0; lvl=int(row["level"] or 1) if row else 1
    cur_loc = session.get("current_loc", "lager")
    state=get_quest_state(); now=int(time.time()); active=[]; avail=[]; done=[]; quests_data=[]
    for q in QUESTS_DEFS:
        if q.get("location") and q.get("location") != cur_loc and q.get("location") != "lager": continue
        if q.get("min_level",0) > lvl: continue
        if q.get("max_level",0) and lvl > q.get("max_level"): continue
        qid=str(q["id"]); st=state.get(qid,"available")
        if st=="claimed":
            if q.get("cooldown_hours",0)>0 and now-int(state.get(qid+"_at",0))>=q["cooldown_hours"]*3600: st="available"; state[qid]="available"
            else: continue
        if st=="refused":
            if now-int(state.get(qid+"_refuse",0))<3600: continue
            else: st="available"; state[qid]="available"
        total=wins if q.get("type","wins")=="wins" else lvl
        if qid+"_start" not in state and st in ("active","done"): state[qid+"_start"]=total
        start=int(state.get(qid+"_start",total)); have=max(0,total-start)
        if st=="active" and have>=q["need"]: st="done"; state[qid]="done"
        reward_txt=""
        if q.get("gold"): reward_txt+=f'{q["gold"]} золота '
        if q.get("silver"): reward_txt+=f'{q["silver"]} серебра '
        if q.get("rubin"): reward_txt+=f'{q["rubin"]}💎 '
        if q.get("exp"): reward_txt+=f'{q["exp"]} опыта '
        qq=dict(q); qq["have"]=have; qq["tab"]=st; qq["reward"]=reward_txt.strip() or "припас"; qq["img"]="/static/img/location/lager.jpg"; quests_data.append(qq)
        if st=="available": avail.append(qq)
        elif st=="active": active.append(qq)
        elif st=="done": done.append(qq)
    session["quests_state"]=state; session.modified=True
    def item(q): return f'<div class="q-item" onclick="openQuest({q["id"]})" style="background:#fff;padding:10px;margin:6px 0;border-radius:8px;display:flex;gap:8px;cursor:pointer"><span>{q["icon"]}</span><span>{q["title"]}</span><span style="margin-left:auto;font-size:12px">{q["loc"]}</span></div>'
    def detail(q):
        left=max(0,q["need"]-q["have"]); btns=""
        if q["tab"]=="available": btns=f'<form method="post" action="/quest/answer" style="display:flex;gap:16px;justify-content:center;margin-top:14px"><input type="hidden" name="quest_id" value="{q["id"]}"><button name="answer" value="yes" style="width:60px;height:60px;border-radius:50%;background:#2e7d32;color:#fff;font-size:28px;border:0">✓</button><button name="answer" value="no" style="width:60px;height:60px;border-radius:50%;background:#c92a2a;color:#fff;font-size:28px;border:0">✕</button></form>'
        elif q["tab"]=="active": btns=f'<div style="text-align:center;margin-top:12px">Вам осталось {left} побед. Прогресс: {q["have"]}/{q["need"]}</div>'
        else: btns=f'<form method="post" action="/quest/complete/{q["id"]}" style="text-align:center;margin-top:12px"><button style="background:#2e7d32;color:#fff;padding:12px 24px;border-radius:10px;border:0;font-weight:900">Забрать: {q["reward"]} 🎁</button></form>'
        return f'<div id="qdet-{q["id"]}" style="display:none"><h3 style="text-align:center">{q["title"]}</h3><p style="text-align:center">{q["desc"]}</p><div style="text-align:center">🎁 {q["reward"]}</div><div style="text-align:center">Прогресс: {q["have"]}/{q["need"]}</div>{btns}<button onclick="closeQuest()" style="display:block;margin:14px auto;padding:8px 20px">← Назад</button></div>'
    html=f'''<div class="wrap" style="padding:10px"><div style="background:#e8d9a8;border-radius:12px;padding:12px"><h2 style="text-align:center">Задания — {LOCATIONS.get(cur_loc,{{}}).get("name",cur_loc)}</h2><div style="display:flex;gap:4px"><div style="flex:1;text-align:center;padding:10px;background:#fff3cd;cursor:pointer" onclick="showTab('active',this)">Активные {len(active)}</div><div style="flex:1;text-align:center;padding:10px;cursor:pointer" onclick="showTab('available',this)">Доступные {len(avail)}</div><div style="flex:1;text-align:center;padding:10px;cursor:pointer" onclick="showTab('done',this)">Завершённые {len(done)}</div></div><div id="list-active">{''.join([item(q) for q in active]) or "Нет активных"}</div><div id="list-available" style="display:none">{''.join([item(q) for q in avail]) or "Нет доступных"}</div><div id="list-done" style="display:none">{''.join([item(q) for q in done]) or "Нет завершённых"}</div><div id="details">{''.join([detail(q) for q in quests_data])}</div><a href="/game" class="btn-orange">Закрыть</a></div></div><script>function showTab(n,el){{['active','available','done'].forEach(k=>{{document.getElementById('list-'+k).style.display=(k==n?'block':'none');}});document.querySelectorAll('[id^="qdet-"]').forEach(d=>d.style.display='none');}}function openQuest(id){{['active','available','done'].forEach(k=>document.getElementById('list-'+k).style.display='none');document.querySelectorAll('[id^="qdet-"]').forEach(d=>d.style.display='none');document.getElementById('qdet-'+id).style.display='block';}}function closeQuest(){{document.querySelectorAll('[id^="qdet-"]').forEach(d=>d.style.display='none');document.getElementById('list-active').style.display='block';}}</script>'''
    return render_page(html, True)
@app.route("/quest/answer", methods=["POST"])
def quest_answer():
    if "uid" not in session: return redirect("/")
    qid=str(request.form.get("quest_id")); ans=request.form.get("answer"); state=get_quest_state()
    if ans=="yes":
        state[qid]="active"; qdef=next((x for x in QUESTS_DEFS if str(x["id"])==qid), None)
        conn=get_db(); cur=conn.cursor()
        if DATABASE_URL: cur.execute("SELECT wins, level FROM players WHERE id=%s",(session["uid"],))
        else: cur.execute("SELECT wins, level FROM players WHERE id=?",(session["uid"],))
        r=cur.fetchone(); cur.close(); conn.close()
        if r: state[qid+"_start"]=int(r["wins"] or 0) if (qdef and qdef.get("type","wins")=="wins") else int(r["level"] or 1)
    else: state[qid]="refused"; state[qid+"_refuse"]=int(time.time())
    session["quests_state"]=state; session.modified=True; return redirect("/quests")
@app.route("/quest/complete/<int:quest_id>", methods=["POST"])
def quest_complete(quest_id):
    if "uid" not in session: return redirect("/")
    q=next((x for x in QUESTS_DEFS if x["id"]==quest_id), None)
    if not q: return redirect("/quests")
    conn=get_db(); cur=conn.cursor()
    if DATABASE_URL: cur.execute("UPDATE players SET gold=gold+%s, silver=silver+%s, rubin=rubin+%s, exp=exp+%s WHERE id=%s",(q.get("gold",0),q.get("silver",0),q.get("rubin",0),q.get("exp",0),session["uid"]))
    else: cur.execute("UPDATE players SET gold=gold+?, silver=silver+?, rubin=rubin+?, exp=exp+? WHERE id=?",(q.get("gold",0),q.get("silver",0),q.get("rubin",0),q.get("exp",0),session["uid"]))
    conn.commit(); cur.close(); conn.close(); state=get_quest_state(); state[str(quest_id)]="claimed"; state[str(quest_id)+"_at"]=int(time.time()); session["quests_state"]=state; session.modified=True; return redirect("/quests")

# --- АДМИНКА ---
@app.route("/admin", methods=["GET","POST"])
def admin():
    if "uid" not in session: return redirect("/")
    if not is_admin(): return "⛔ Нет доступа! <a href='/game'>На главную</a>"
    msg=""
    if request.method=="POST":
        action=request.form.get("action"); conn=get_db(); cur=conn.cursor()
        try:
            if action=="give":
                target_login=request.form.get("target_login","").strip(); add_gold=int(request.form.get("add_gold") or 0); add_silver=int(request.form.get("add_silver") or 0); add_rubin=int(request.form.get("add_rubin") or 0); add_exp=int(request.form.get("add_exp") or 0); add_level=int(request.form.get("add_level") or 0); set_level=int(request.form.get("set_level") or 0); prem_days=int(request.form.get("premium_days") or 0)
                if DATABASE_URL: cur.execute("SELECT id, level, exp FROM players WHERE login=%s",(target_login,))
                else: cur.execute("SELECT id, level, exp FROM players WHERE login=?",(target_login,))
                row=cur.fetchone()
                if row:
                    tid=row["id"]; cur_lvl=int(row["level"] or 1); cur_exp=int(row["exp"] or 0); new_lvl=cur_lvl
                    if set_level>0: new_lvl=set_level
                    elif add_level!=0: new_lvl=cur_lvl+add_level
                    new_lvl=max(1,min(MAX_LVL,new_lvl))
                    if set_level>0 or add_level!=0: new_exp=XP_TABLE[new_lvl]+add_exp; new_lvl=get_lvl_by_xp(new_exp)
                    else: new_exp=cur_exp+add_exp; new_lvl=get_lvl_by_xp(new_exp)
                    new_lvl=max(1,min(MAX_LVL,new_lvl))
                    if DATABASE_URL: cur.execute("UPDATE players SET gold=gold+%s, silver=silver+%s, rubin=rubin+%s, exp=%s, level=%s WHERE id=%s",(add_gold,add_silver,add_rubin,new_exp,new_lvl,tid))
                    else: cur.execute("UPDATE players SET gold=gold+?, silver=silver+?, rubin=rubin+?, exp=?, level=? WHERE id=?",(add_gold,add_silver,add_rubin,new_exp,new_lvl,tid))
                    conn.commit()
                    if prem_days>0:
                        secs = prem_days*86400 if prem_days<9999 else 365*10*86400
                        new_until=int(time.time())+secs
                        if DATABASE_URL: cur.execute("UPDATE players SET premium_until=%s WHERE id=%s",(new_until,tid))
                        else: cur.execute("UPDATE players SET premium_until=? WHERE id=?",(new_until,tid))
                        conn.commit()
                    msg=f"✅ Выдано {target_login}: +{add_gold}🪙 +{add_silver}⚪ +{add_rubin}💎 +{add_exp} XP | Уровень: {new_lvl}" + (f" | 👑 Премиум {prem_days} дн." if prem_days>0 else "")
                else: msg="❌ Игрок не найден"
            elif action=="edit_player":
                pid=int(request.form.get("pid")); lvl=max(1,min(MAX_LVL,int(request.form.get("level") or 1))); exp=int(request.form.get("exp") or 0); gold=int(request.form.get("gold") or 0); silver=int(request.form.get("silver") or 0); rubin=int(request.form.get("rubin") or 0); hp=int(request.form.get("hp") or 20); wins=int(request.form.get("wins") or 0)
                if DATABASE_URL: cur.execute("UPDATE players SET level=%s, exp=%s, gold=%s, silver=%s, rubin=%s, hp=%s, wins=%s WHERE id=%s",(lvl,exp,gold,silver,rubin,hp,wins,pid))
                else: cur.execute("UPDATE players SET level=?, exp=?, gold=?, silver=?, rubin=?, hp=?, wins=? WHERE id=?",(lvl,exp,gold,silver,rubin,hp,wins,pid))
                conn.commit(); msg="✅ Игрок обновлён!"
            elif action=="edit_monster":
                key=request.form.get("mkey"); monsters=get_monsters()
                if key in monsters:
                    m=monsters[key]; m["hp"]=int(request.form.get("m_hp") or m["hp"]); m["damage"]=int(request.form.get("m_damage") or m.get("damage",10)); m["accuracy"]=int(request.form.get("m_accuracy") or m.get("accuracy",100)); m["armor"]=int(request.form.get("m_armor") or m.get("armor",0)); m["evasion"]=int(request.form.get("m_evasion") or m.get("evasion",10)); m["stun"]=int(request.form.get("m_stun") or m.get("stun",5)); m["gold"]=int(request.form.get("m_gold") or 0); m["silver"]=int(request.form.get("m_silver") or 0); m["rubin"]=int(request.form.get("m_rubin") or 0); m["exp"]=int(request.form.get("m_exp") or 50)
                    save_monster(key,m); msg=f"✅ Монстр {m['name']} обновлён!"
            elif action=="add_monster":
                key=request.form.get("m_key","").strip().lower().replace(" ","_"); monsters=get_monsters()
                if key and key not in monsters:
                    new_m={"name":request.form.get("m_name","Новый монстр"),"img":request.form.get("m_img","ancient_warrior.png"),"hp":int(request.form.get("m_hp") or 100),"damage":int(request.form.get("m_damage") or 10),"accuracy":int(request.form.get("m_accuracy") or 100),"armor":int(request.form.get("m_armor") or 0),"evasion":int(request.form.get("m_evasion") or 10),"stun":int(request.form.get("m_stun") or 5),"gold":int(request.form.get("m_gold") or 2),"silver":int(request.form.get("m_silver") or 10),"rubin":int(request.form.get("m_rubin") or 0),"exp":int(request.form.get("m_exp") or 50),"location":request.form.get("m_location","promysel")}
                    save_monster(key,new_m); msg=f"✅ Монстр {new_m['name']} добавлен"
                else: msg="❌ Такой ключ уже есть"
            elif action=="delete_monster":
                delete_monster(request.form.get("mkey")); msg="✅ Монстр удалён"
            elif action=="move_monster":
                key=request.form.get("mkey"); monsters=get_monsters()
                if key in monsters: monsters[key]["location"]=request.form.get("new_location","promysel"); save_monster(key,monsters[key]); msg="✅ Перемещён"
        except Exception as e: msg=f"❌ Ошибка: {e}"
        cur.close(); conn.close()
    conn=get_db(); cur=conn.cursor(); cur.execute("SELECT * FROM players ORDER BY id"); players=cur.fetchall(); cur.close(); conn.close(); monsters=get_monsters()
    loc_options="".join([f'<option value="{k}">{v["name"]}</option>' for k,v in LOCATIONS.items()])
    players_html=""
    for p in players:
        players_html+=f"""<form method="post" style="background:#fdf6c8;border:2px solid #8a6a3d;border-radius:10px;padding:12px;margin:10px 0"><b>{p["name"]} (@{p["login"]}) — ID {p["id"]}</b><br><input type="hidden" name="action" value="edit_player"><input type="hidden" name="pid" value="{p["id"]}">Уровень: <input name="level" type="number" value="{p["level"]}">Опыт: <input name="exp" type="number" value="{p["exp"]}">Золото: <input name="gold" type="number" value="{p["gold"]}">Серебро: <input name="silver" type="number" value="{p["silver"]}">Рубины: <input name="rubin" type="number" value="{p["rubin"]}">HP: <input name="hp" type="number" value="{p["hp"]}">Побед: <input name="wins" type="number" value="{p["wins"]}"><button class="btn-orange">💾 Сохранить</button></form>"""
    monsters_html=""
    for key,m in monsters.items():
        loc_sel="".join([f'<option value="{k}"{" selected" if m.get("location") == k else ""}>{v["name"]}</option>' for k,v in LOCATIONS.items()])
        monsters_html+=f"""<form method="post" style="background:#fff3cd;border:2px solid #c9a45c;border-radius:10px;padding:12px;margin:10px 0"><b>👹 {m['name']} ({key})</b><br><input type="hidden" name="action" value="edit_monster"><input type="hidden" name="mkey" value="{key}">ХП: <input name="m_hp" type="number" value="{m.get('hp',100)}">Урон: <input name="m_damage" type="number" value="{m.get('damage',10)}">Точность: <input name="m_accuracy" type="number" value="{m.get('accuracy',100)}">Броня: <input name="m_armor" type="number" value="{m.get('armor',0)}">Уворот: <input name="m_evasion" type="number" value="{m.get('evasion',10)}">Оглушение: <input name="m_stun" type="number" value="{m.get('stun',5)}">Золото: <input name="m_gold" type="number" value="{m.get('gold',0)}">Серебро: <input name="m_silver" type="number" value="{m.get('silver',0)}">Рубины: <input name="m_rubin" type="number" value="{m.get('rubin',0)}">Опыт: <input name="m_exp" type="number" value="{m.get('exp',50)}"><button class="btn-orange">💾 Сохранить монстра</button></form><form method="post" style="background:#e8f5ff;padding:10px;margin:-5px 0 10px"><input type="hidden" name="action" value="move_monster"><input type="hidden" name="mkey" value="{key}">Переместить: <select name="new_location">{loc_sel}</select><button class="btn-orange">📍 Переместить</button></form><form method="post" onsubmit="return confirm('Удалить?')"><input type="hidden" name="action" value="delete_monster"><input type="hidden" name="mkey" value="{key}"><button style="width:100%;padding:8px;background:#c92a2a;color:#fff;border:0;border-radius:8px">🗑️ Удалить</button></form>"""
    html=f'''<div class="wrap" style="padding:15px"><h2 style="text-align:center">👑 АДМИН ПАНЕЛЬ</h2><p style="text-align:center;color:green">{msg}</p>
    <div style="display:flex;gap:6px;flex-wrap:wrap"><a href="/admin" style="flex:1;background:#111;color:#ffd700;text-align:center;padding:12px;text-decoration:none;font-weight:900;border-radius:8px;border:2px solid #ffd700">👑 Админка</a><a href="/admin/items" style="flex:1;background:#111;color:#ffd700;text-align:center;padding:12px;text-decoration:none;font-weight:900;border-radius:8px;border:2px solid #ffd700">🛒 Вещи</a><a href="/admin/players" style="flex:1;background:#111;color:#fff;text-align:center;padding:12px;text-decoration:none;font-weight:900;border-radius:8px;border:2px solid #fff">👥 Игроки</a><a href="/admin/monsters" style="flex:1;background:#111;color:#ff9c9c;text-align:center;padding:12px;text-decoration:none;font-weight:900;border-radius:8px;border:2px solid #ff9c9c">👹 Монстры</a></div>
    <h3>🎁 Выдача + Премиум + Уровни</h3><form method="post" style="background:#e8ffd6;border:2px solid green;border-radius:10px;padding:12px"><input type="hidden" name="action" value="give">Логин: <input name="target_login" placeholder="warrior123" required>+ Золото: <input name="add_gold" type="number" value="0">+ Серебро: <input name="add_silver" type="number" value="0">+ Рубины: <input name="add_rubin" type="number" value="0">+ Опыт: <input name="add_exp" type="number" value="0"><b>👑 Премиум:</b> <select name="premium_days"><option value="0">Не выдавать</option><option value="7">7 дней</option><option value="30">30 дней</option><option value="9999">Навсегда</option></select><b>⭐ Уровни:</b> + Добавить: <input name="add_level" type="number" value="0">Поставить точный (1-21): <input name="set_level" type="number" value="0" min="0" max="21"><button class="btn-orange">🎁 ВЫДАТЬ</button></form>
    <h3>👹 Добавить монстра</h3><form method="post" style="background:#fff3cd;border-radius:10px;padding:12px"><input type="hidden" name="action" value="add_monster">Ключ: <input name="m_key" placeholder="volk" required>Имя: <input name="m_name" placeholder="Волк" required>Картинка: <input name="m_img" value="ancient_warrior.png">ХП: <input name="m_hp" type="number" value="100">Урон: <input name="m_damage" type="number" value="10">Точность: <input name="m_accuracy" type="number" value="100">Броня: <input name="m_armor" type="number" value="0">Уворот: <input name="m_evasion" type="number" value="10">Оглушение: <input name="m_stun" type="number" value="5">Золото: <input name="m_gold" type="number" value="2">Серебро: <input name="m_silver" type="number" value="10">Рубины: <input name="m_rubin" type="number" value="0">Опыт: <input name="m_exp" type="number" value="50">Локация: <select name="m_location">{loc_options}</select><button class="btn-orange">➕ СОЗДАТЬ</button></form>
    <h3>👹 Монстры</h3>{monsters_html}<h3>👥 Игроки</h3>{players_html}<a href="/game" class="btn-orange">← На главную</a></div>'''
    return render_page(html, False)

def calc_battle_turn(attacker, defender, hit_zone):
    hit_chance = 75 + (attacker.get("Toch", 10) - defender.get("Uvorot", 10)) * 2
    hit_chance = max(10, min(95, hit_chance))
    if random.randint(1, 100) > hit_chance: return {"result": "uvorot", "dmg": 0, "text": "Уворот!"}
    blocked = random.randint(1, 100) <= defender.get("Block", 5)
    dmg = max(1, attacker.get("Uron", 10) - defender.get("Bron", 0)); dmg = int(dmg * random.uniform(0.85, 1.15))
    if blocked: dmg = max(1, dmg // 2)
    stunned = random.randint(1, 100) <= attacker.get("Glush", 5)
    seq = attacker.get("_seq", []); seq.append(hit_zone); seq = seq[-3:]; attacker["_seq"] = seq; is_super = False
    if seq == [1, 2, 1]: dmg *= 2; is_super = True; attacker["_seq"] = []
    return {"result": "block" if blocked else "hit", "dmg": dmg, "stunned": stunned, "super": is_super, "text": f"Суперудар! {dmg}" if is_super else f"Урон {dmg}"}

@app.route("/battle")
def battle_page():
    try: return render_template("battle.html")
    except: return redirect("/promysel")
@app.route("/api/battle_hit", methods=["POST"])
def battle_hit():
    d = request.get_json() or {}
    try: p = get_player(session["uid"])
    except: p = {}
    try: st = total_stats(p)
    except: st = {}
    attacker = {"Toch": 100 + int(st.get("accuracy", 0)), "Block": 5 + int(st.get("block", 0)), "Uron": 10 + int(st.get("damage", 0)), "Bron": int(st.get("armor", 0)), "Glush": 5 + int(st.get("stun", 0)), "Uvorot": 10 + int(st.get("dodge", 0)), "_seq": d.get("seq", [])}
    defender = {"Toch": 100, "Block": 8, "Uron": 18, "Bron": 4, "Glush": 5, "Uvorot": 10}
    res = calc_battle_turn(attacker, defender, int(d.get("zone", 1))); res["seq"] = attacker["_seq"]; res["uron"] = attacker["Uron"]; res["eq_damage"] = int(st.get("damage", 0)); return jsonify(res)

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
import os, random, json, time, re
# pyright: reportMissingImports=false
from flask import Flask, request, send_from_directory, session, redirect, jsonify, render_template_string, render_template
try:
    import psycopg2  # pyright: ignore[reportMissingImports, reportMissingModuleSource]
    from psycopg2.extras import RealDictCursor  # pyright: ignore[reportMissingImports, reportMissingModuleSource]
except ImportError:
    psycopg2 = None
    RealDictCursor = None
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime, timezone

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "battle2026_long_key_123")
DATABASE_URL = os.environ.get("DATABASE_URL")
if DATABASE_URL and DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)

XP_TABLE = [0, 0, 100, 300, 700, 1400, 2600, 4600, 7900, 13300, 22100, 36400, 59600, 97200, 158100, 256700, 416300, 674600, 1092600, 1769000, 2863500, 4634500]
MAX_LVL = 21
ADMIN_LOGIN = "admin"

TEMP_COSMETICS = {1: {"premium": {"code": "premium", "expires_at": int(time.time()) + 3600}}}

@app.route('/cosmetics_map')
def cosmetics_map():
    ids = request.args.get('ids', '')
    out = {}
    for raw in ids.split(','):
        raw = raw.strip()
        if not raw.isdigit():
            continue
        uid = int(raw)
        if uid in TEMP_COSMETICS:
            out[str(uid)] = TEMP_COSMETICS[uid]
    return {"users": out, "now": time.time()}

try:
    from admin import admin_bp
    app.register_blueprint(admin_bp)
except Exception as e:
    print(f"Admin blueprint not loaded: {e} - игра работает без новой админки, старая /admin работает")

def get_lvl_by_xp(xp):
    lvl = 1
    for i in range(1, MAX_LVL + 1):
        if xp >= XP_TABLE[i]: lvl = i
        else: break
    return lvl

def load_json(name):
    path = os.path.join(os.path.dirname(__file__), "data", f"{name}.json")
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return {}

def save_json(name, data):
    path = os.path.join(os.path.dirname(__file__), "data", f"{name}.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

LOCATIONS = load_json("locations")
DEFAULT_MONSTERS = load_json("monsters") or {
    "warrior": {"name": "Древний воин", "img": "ancient_warrior.png", "hp": 20, "dmg": [2,4], "gold": 2, "silver": 10, "rubin": 0, "location": "promysel"},
    "beast": {"name": "Дух зверя", "img": "spirit_wolf_left.png", "hp": 100, "dmg": [4,7], "gold": 5, "silver": 20, "rubin": 1, "location": "promysel"},
}
SHOP = load_json("shop") or {}

def get_db():
    if DATABASE_URL:
        return psycopg2.connect(DATABASE_URL, cursor_factory=RealDictCursor)
    else:
        import sqlite3
        conn = sqlite3.connect('/tmp/battle.db')
        conn.row_factory = sqlite3.Row
        return conn

def premium_left(premium_until):
    if not premium_until:
        return None
    if isinstance(premium_until, str):
        premium_until = datetime.fromisoformat(premium_until)
    now = datetime.now(timezone.utc)
    if premium_until.tzinfo is None:
        premium_until = premium_until.replace(tzinfo=timezone.utc)
    diff = int((premium_until - now).total_seconds())
    if diff <= 0:
        return None
    d = diff // 86400
    h = (diff % 86400) // 3600
    m = (diff % 3600) // 60
    s = diff % 60
    return d, h, m, s, int(premium_until.timestamp() * 1000)

@app.context_processor
def inject_premium():
    try:
        uid = session.get("uid") or session.get("user_id")
        if not uid:
            return {"PREMIUM_UNTIL_MS": 0}
        conn = get_db(); cur = conn.cursor()
        if DATABASE_URL:
            cur.execute("SELECT premium_until FROM players WHERE id=%s", (uid,))
        else:
            cur.execute("SELECT premium_until FROM players WHERE id=?", (uid,))
        row = cur.fetchone(); cur.close(); conn.close()
        if row and row["premium_until"]:
            dt = row["premium_until"]
            if isinstance(dt, str):
                dt = datetime.fromisoformat(dt)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return {"PREMIUM_UNTIL_MS": int(dt.timestamp()*1000)}
    except: pass
    return {"PREMIUM_UNTIL_MS": 0}

def init_db():
    try:
        conn = get_db(); cur = conn.cursor()
        if DATABASE_URL:
            cur.execute("CREATE TABLE IF NOT EXISTS players (id SERIAL PRIMARY KEY, name TEXT, login TEXT UNIQUE, password TEXT, gold INT DEFAULT 15, silver INT DEFAULT 50, rubin INT DEFAULT 0, exp INT DEFAULT 0, level INT DEFAULT 1, hp INT DEFAULT 20, wins INT DEFAULT 1, losses INT DEFAULT 0)")
            cur.execute("CREATE TABLE IF NOT EXISTS chat_messages (id SERIAL PRIMARY KEY, uid INT, tab TEXT DEFAULT 'all', text TEXT, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
            cur.execute("CREATE TABLE IF NOT EXISTS fights (uid INT PRIMARY KEY, enemy TEXT, enemy_hp INT, enemy_max INT, enemy_dmg_min INT, enemy_dmg_max INT, enemy_img TEXT, enemy_name TEXT, my_hp INT, hit_count INT DEFAULT 0, super_used INT DEFAULT 0, super_hits INT DEFAULT 0, shield_active BOOLEAN DEFAULT FALSE, reward_g INT DEFAULT 0, reward_s INT DEFAULT 0, reward_r INT DEFAULT 0, last_seen BIGINT DEFAULT 0)")
        else:
            cur.execute("CREATE TABLE IF NOT EXISTS players (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, login TEXT UNIQUE, password TEXT, gold INT DEFAULT 15, silver INT DEFAULT 50, rubin INT DEFAULT 0, exp INT DEFAULT 0, level INT DEFAULT 1, hp INTEGER DEFAULT 20, wins INT DEFAULT 1, losses INT DEFAULT 0)")
            cur.execute("CREATE TABLE IF NOT EXISTS chat_messages (id INTEGER PRIMARY KEY AUTOINCREMENT, uid INT, tab TEXT DEFAULT 'all', text TEXT, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
            cur.execute("CREATE TABLE IF NOT EXISTS fights (uid INTEGER PRIMARY KEY, enemy TEXT, enemy_hp INTEGER, enemy_max INTEGER, enemy_dmg_min INTEGER, enemy_dmg_max INTEGER, enemy_img TEXT, enemy_name TEXT, my_hp INTEGER, hit_count INTEGER DEFAULT 0, super_used INTEGER DEFAULT 0, super_hits INTEGER DEFAULT 0, shield_active INTEGER DEFAULT 0, reward_g INTEGER DEFAULT 0, reward_s INTEGER DEFAULT 0, reward_r INTEGER DEFAULT 0, last_seen INTEGER DEFAULT 0)")
        if DATABASE_URL:
            cur.execute("ALTER TABLE players ADD COLUMN IF NOT EXISTS premium_until TIMESTAMP")
            cur.execute("ALTER TABLE players ADD COLUMN IF NOT EXISTS rubies INT DEFAULT 0")
        else:
            try: cur.execute("ALTER TABLE players ADD COLUMN premium_until TIMESTAMP")
            except: pass
            try: cur.execute("ALTER TABLE players ADD COLUMN rubies INT DEFAULT 0")
            except: pass
        conn.commit(); cur.close(); conn.close()
    except Exception as e: print(f"DB INIT ERROR: {e}")
init_db()

def get_fight_db(uid):
    if not uid: return None
    try:
        conn = get_db(); cur = conn.cursor()
        q = "SELECT * FROM fights WHERE uid=%s" if DATABASE_URL else "SELECT * FROM fights WHERE uid=?"
        cur.execute(q, (uid,))
        row = cur.fetchone(); cur.close(); conn.close()
        if not row: return None
        if isinstance(row, dict): return dict(row)
        try: return dict(row)
        except: return {"uid": row[0], "enemy": row[1], "enemy_hp": row[2], "enemy_max": row[3], "enemy_dmg_min": row[4], "enemy_dmg_max": row[5], "enemy_img": row[6], "enemy_name": row[7], "my_hp": row[8], "hit_count": row[9], "super_used": row[10], "super_hits": row[11], "shield_active": row[12], "reward_g": row[13], "reward_s": row[14], "reward_r": row[15], "last_seen": row[16]}
    except Exception as e:
        print(f"get_fight error {e}"); return None

def save_fight_db(uid, data):
    try:
        conn = get_db(); cur = conn.cursor()
        if DATABASE_URL:
            cur.execute("INSERT INTO fights (uid, enemy, enemy_hp, enemy_max, enemy_dmg_min, enemy_dmg_max, enemy_img, enemy_name, my_hp, hit_count, super_used, super_hits, shield_active, reward_g, reward_s, reward_r, last_seen) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (uid) DO UPDATE SET enemy=EXCLUDED.enemy, enemy_hp=EXCLUDED.enemy_hp, enemy_max=EXCLUDED.enemy_max, enemy_dmg_min=EXCLUDED.enemy_dmg_min, enemy_dmg_max=EXCLUDED.enemy_dmg_max, enemy_img=EXCLUDED.enemy_img, enemy_name=EXCLUDED.enemy_name, my_hp=EXCLUDED.my_hp, hit_count=EXCLUDED.hit_count, super_used=EXCLUDED.super_used, super_hits=EXCLUDED.super_hits, shield_active=EXCLUDED.shield_active, reward_g=EXCLUDED.reward_g, reward_s=EXCLUDED.reward_s, reward_r=EXCLUDED.reward_r, last_seen=EXCLUDED.last_seen",
                (uid, data.get("enemy"), data.get("enemy_hp"), data.get("enemy_max"), data.get("enemy_dmg_min",2), data.get("enemy_dmg_max",4), data.get("enemy_img"), data.get("enemy_name"), data.get("my_hp"), data.get("hit_count",0), data.get("super_used",0), data.get("super_hits",0), bool(data.get("shield_active", False)), data.get("reward_g",0), data.get("reward_s",0), data.get("reward_r",0), int(data.get("last_seen", time.time()))))
        else:
            cur.execute("INSERT OR REPLACE INTO fights (uid, enemy, enemy_hp, enemy_max, enemy_dmg_min, enemy_dmg_max, enemy_img, enemy_name, my_hp, hit_count, super_used, super_hits, shield_active, reward_g, reward_s, reward_r, last_seen) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (uid, data.get("enemy"), data.get("enemy_hp"), data.get("enemy_max"), data.get("enemy_dmg_min",2), data.get("enemy_dmg_max",4), data.get("enemy_img"), data.get("enemy_name"), data.get("my_hp"), data.get("hit_count",0), data.get("super_used",0), data.get("super_hits",0), 1 if data.get("shield_active") else 0, data.get("reward_g",0), data.get("reward_s",0), data.get("reward_r",0), int(data.get("last_seen", time.time()))))
        conn.commit(); cur.close(); conn.close()
    except Exception as e: print(f"save_fight error {e}")

def clear_fight_db(uid):
    try:
        conn = get_db(); cur = conn.cursor()
        q = "DELETE FROM fights WHERE uid=%s" if DATABASE_URL else "DELETE FROM fights WHERE uid=?"
        cur.execute(q, (uid,)); conn.commit(); cur.close(); conn.close()
    except: pass

def apply_offline_damage(uid, fight):
    if not fight: return fight
    now = int(time.time())
    last = int(fight.get("last_seen") or now)
    passed = now - last
    if passed < 8: return fight
    hits = min(passed // 8, 5)
    dmg_total = 0
    for _ in range(hits):
        dmg_total += random.randint(int(fight.get("enemy_dmg_min",2)), int(fight.get("enemy_dmg_max",4)))
    if fight.get("shield_active"):
        dmg_total = max(0, dmg_total - random.randint(int(fight.get("enemy_dmg_min",2)), int(fight.get("enemy_dmg_max",4))))
        fight["shield_active"] = False
    fight["my_hp"] = max(0, int(fight.get("my_hp",20)) - dmg_total)
    fight["last_seen"] = now
    fight["_offline_dmg"] = dmg_total
    fight["_offline_hits"] = hits
    return fight

# === ФИКС: не блокируем POST и квесты, иначе кнопки мертвые ===
@app.before_request
def block_exit_during_fight():
    if request.path.startswith("/static/"): return None
    if request.path.startswith("/admin"): return None
    if request.path.startswith("/api/"): return None
    if request.path in ["/", "/login", "/reg", "/logout", "/fight", "/fight_battle", "/battle_result", "/battle"]:
        return None
    if "uid" not in session: return None
    if request.method == "POST": return None
    if request.endpoint and request.endpoint.startswith("admin"): return None
    if request.endpoint in ["game", "map_page", "promysel", "go_loc", "shop", "shop_cat", "hero", "hero_equipment", "top", "online", "quests", "chat_page", "bank", "pvp", "clan", "alliance", "premium", "player_view"]:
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
    monsters = get_monsters()
    monsters[key] = data
    save_json("monsters", monsters)

def delete_monster(key):
    monsters = get_monsters()
    if key in monsters:
        del monsters[key]
        save_json("monsters", monsters)

def convert_silver(uid):
    try:
        conn = get_db(); cur = conn.cursor()
        if DATABASE_URL: cur.execute("SELECT silver, gold FROM players WHERE id=%s",(uid,))
        else: cur.execute("SELECT silver, gold FROM players WHERE id=?",(uid,))
        row = cur.fetchone()
        if not row: cur.close(); conn.close(); return
        s = row["silver"] if isinstance(row, dict) or hasattr(row,'get') else row[0]
        g = row["gold"] if isinstance(row, dict) or hasattr(row,'get') else row[1]
        s, g = int(s or 0), int(g or 0)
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
        row = cur.fetchone()
        cols = [d[0] for d in cur.description] if cur.description else []
        cur.close(); conn.close()
        if not row: return None
        if isinstance(row, dict):
            return row
        try:
            return dict(row)
        except:
            return {cols[i]: row[i] for i in range(len(cols))}
    except: return None

import time as _time
import datetime as _dt
def _premium_ts(v):
    if v is None: return 0
    if isinstance(v, (int, float)): return int(v)
    if isinstance(v, _dt.datetime):
        if v.tzinfo is None:
            v = v.replace(tzinfo=_dt.timezone.utc)
        return int(v.timestamp())
    try: return int(float(str(v)))
    except: return 0

def is_premium(p):
    if not p: return False
    try: return _premium_ts(p.get("premium_until", 0)) > int(_time.time())
    except: return False

def premium_days_left(p):
    if not p: return 0
    import math
    left = _premium_ts(p.get("premium_until", 0)) - int(_time.time())
    return max(0, math.ceil(left / 86400)) if left > 0 else 0

def ensure_premium_column():
    try:
        conn = get_db(); cur = conn.cursor()
        if DATABASE_URL:
            cur.execute("ALTER TABLE players ADD COLUMN IF NOT EXISTS premium_until BIGINT DEFAULT 0")
        else:
            cur.execute("PRAGMA table_info(players)")
            cols = [r[1] for r in cur.fetchall()]
            if "premium_until" not in cols:
                cur.execute("ALTER TABLE players ADD COLUMN premium_until INTEGER DEFAULT 0")
        conn.commit(); cur.close(); conn.close()
    except Exception as e:
        print("premium col err:", e)
try: ensure_premium_column()
except: pass

# ФИКС: PREMIUM_HTML у тебя не был определён, из-за этого /premium падал
PREMIUM_HTML = """
<div style="max-width:480px;margin:0 auto;padding:20px;text-align:center;background:#12261a;color:#fff;min-height:100vh">
<h2>⭐ Премиум</h2>
{% if premium %}<p>Активен: {{ days }} дн. {{ hours }} ч. {{ mins }} мин.</p>{% else %}<p>Не активен</p>{% endif %}
<p>1000 💎 — 30 дней | +25% опыт, +50% золото/рубины</p>
<p>У тебя: {{ rubies }} 💎</p>
<a href="/buy_premium" style="display:block;background:#ff8c00;color:#fff;padding:14px;border-radius:10px;text-decoration:none;font-weight:900;margin:10px 0">Купить за 1000 💎</a>
<a href="/game" style="color:#fceabb">← На главную</a>
</div>
"""

@app.route("/premium")
def premium():
    if "uid" not in session:
        return redirect("/")
    conn = get_db(); cur = conn.cursor()
    if DATABASE_URL:
        cur.execute("SELECT * FROM players WHERE id=%s", (session["uid"],))
    else:
        cur.execute("SELECT * FROM players WHERE id=?", (session["uid"],))
    p = cur.fetchone(); cur.close(); conn.close()
    left = premium_left(p["premium_until"]) if p and "premium_until" in p.keys() else None
    return render_template_string(PREMIUM_HTML,
        premium=bool(left),
        days=left[0] if left else 0,
        hours=left[1] if left else 0,
        mins=left[2] if left else 0,
        secs=left[3] if left else 0,
        until_ms=left[4] if left else 0,
        rubies=p["rubies"] if p else 0)

@app.route("/buy_premium")
def buy_premium():
    if "uid" not in session: return redirect("/")
    p = get_player(session["uid"])
    if not p: return redirect("/")
    rubin = int(p.get("rubin", 0) or 0)
    if rubin < 1000:
        return render_page('<div class="wrap"><p style="text-align:center">Не хватает 💎! Нужно 1000.</p><a href="/premium" class="btn-orange">← Назад</a></div>', True)
    now = int(_time.time())
    old_until = int(p.get("premium_until", 0) or 0)
    new_until = max(old_until, now) + 30*86400
    new_rubin = rubin - 1000
    conn = get_db(); cur = conn.cursor()
    if DATABASE_URL:
        cur.execute("UPDATE players SET rubin=%s, premium_until=%s WHERE id=%s", (new_rubin, new_until, session["uid"]))
    else:
        cur.execute("UPDATE players SET rubin=?, premium_until=? WHERE id=?", (new_rubin, new_until, session["uid"]))
    conn.commit(); cur.close(); conn.close()
    return redirect("/premium")

def ensure_inv_columns():
    try:
        conn = get_db(); cur = conn.cursor()
        if DATABASE_URL:
            cur.execute("ALTER TABLE players ADD COLUMN IF NOT EXISTS inventory TEXT DEFAULT '[]'")
            cur.execute("ALTER TABLE players ADD COLUMN IF NOT EXISTS equipped TEXT DEFAULT '{}'")
        else:
            cur.execute("PRAGMA table_info(players)")
            cols = [c[1] for c in cur.fetchall()]
            if "inventory" not in cols:
                cur.execute("ALTER TABLE players ADD COLUMN inventory TEXT DEFAULT '[]'")
            if "equipped" not in cols:
                cur.execute("ALTER TABLE players ADD COLUMN equipped TEXT DEFAULT '{}'")
        conn.commit(); cur.close(); conn.close()
    except Exception as e:
        print("inv cols err:", e)
ensure_inv_columns()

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
    if DATABASE_URL:
        cur.execute("UPDATE players SET inventory=%s, equipped=%s WHERE id=%s", (json.dumps(inv), json.dumps(eq), uid))
    else:
        cur.execute("UPDATE players SET inventory=?, equipped=? WHERE id=?", (json.dumps(inv), json.dumps(eq), uid))
    conn.commit(); cur.close(); conn.close()

def find_item_by_id(item_id):
    data = load_json("shop")
    for cat, lst in data.items():
        if not isinstance(lst, list): continue
        for it in lst:
            if str(it.get("id")) == str(item_id):
                it = dict(it); it["cat"] = cat
                return it
    return None

def get_slot(it):
    if it.get("slot"): return it["slot"]
    cat = it.get("cat","")
    name = it.get("name","").lower()
    if cat == "weapon": return "weapon"
    if "щит" in name: return "shield"
    if "шлем" in name or "каска" in name: return "helmet"
    if "перчат" in name: return "gloves"
    if cat == "armor": return "armor"
    if "ботин" in name or "сапог" in name or "обув" in name: return "boots"
    if cat == "amulet": return "amulet"
    if "кольцо" in name: return "ring"
    if cat == "potion": return "elixir"
    return "misc"

def total_stats(p):
    eq = get_eq(p)
    bonus = {"damage":0, "accuracy":0, "armor":0, "dodge":0, "block":0, "hp":0, "stun":0}
    for slot, item_id in eq.items():
        it = find_item_by_id(item_id)
        if it:
            for k in bonus:
                bonus[k] += int(it.get(k) or 0)
    return bonus

def is_admin():
    if "uid" not in session: return False
    p = get_player(session["uid"])
    if not p: return False
    lg = p.get("login") if isinstance(p,dict) else p[2]
    return lg == ADMIN_LOGIN

def vals(p):
    if not p: return (1, 20, 0, 15, 50)
    try:
        if isinstance(p, dict) or hasattr(p,'get'):
            return int(p.get("level",1)), int(p.get("hp",20)), int(p.get("rubin",0)), int(p.get("gold",15)), int(p.get("silver",50))
        else:
            return int(p["level"]), int(p["hp"]), int(p["rubin"]), int(p["gold"]), int(p["silver"])
    except: return (1, 20, 0, 15, 50)

# ФИКС: было " add_win(uid): try:def" — из-за этого весь файл не запускался
def add_win(uid):
    try:
        rg = session.get("reward_g", 0); rs = session.get("reward_s", 0); rr = session.get("reward_r", 0)
        f = get_fight_db(uid)
        if f:
            rg = int(f.get("reward_g", rg or 0)); rs = int(f.get("reward_s", rs or 0)); rr = int(f.get("reward_r", rr or 0))
        p = get_player(uid)
        base_exp = 10
        try:
            MONS = get_monsters()
            m_cfg = MONS.get(f.get("enemy", "warrior") if f else "warrior", {})
            base_exp = int(m_cfg.get("exp", m_cfg.get("xp", 10)) or 10)
        except: pass
        add_exp = base_exp
        add_g, add_s, add_r = int(rg), int(rs), int(rr)
        session["last_reward_text"] = f"Опыт: {base_exp}<br>Рубины: {add_r} 💎<br>Золото: {add_g} 🪙"
        if p and is_premium(p):
            bonus_exp = int(base_exp * 0.25)
            bonus_r = int(add_r * 0.5)
            bonus_g = int(add_g * 0.5)
            add_exp = base_exp + bonus_exp
            add_r = add_r + bonus_r
            add_g = add_g + bonus_g
            session["last_reward_text"] = f"👑 Премиум бонус!<br>Опыт: {base_exp}+{bonus_exp}<br>Рубины: {int(rr)}+{bonus_r} 💎<br>Золото: {int(rg)}+{bonus_g} 🪙"
        try:
            pname = (p.get("name") if p else "Герой") or "Герой"
            ename = (f.get("enemy") if f else "Враг") or "Враг"
            session["battle_result"] = {
                "winners": [{"name": pname, "damage": int(f.get("player_damage", 0) or 0), "exp": int(add_exp)}],
                "losers": [{"name": ename, "damage": int(f.get("enemy_damage", 0) or 0), "exp": 0}],
                "silver": int(add_s),
                "gold": int(add_g),
                "rubin": int(add_r),
                "drop": ""
            }
        except: pass
        conn = get_db(); cur = conn.cursor()
        if DATABASE_URL:
            cur.execute("UPDATE players SET wins=COALESCE(wins,0)+1, gold=COALESCE(gold,0)+%s, silver=COALESCE(silver,0)+%s, rubin=COALESCE(rubin,0)+%s, exp=COALESCE(exp,0)+%s WHERE id=%s",(add_g, add_s, add_r, add_exp, uid))
        else:
            cur.execute("UPDATE players SET wins=COALESCE(wins,0)+1, gold=COALESCE(gold,0)+?, silver=COALESCE(silver,0)+?, rubin=COALESCE(rubin,0)+?, exp=COALESCE(exp,0)+? WHERE id=?",(add_g, add_s, add_r, add_exp, uid))
        conn.commit()
        if DATABASE_URL: cur.execute("SELECT exp FROM players WHERE id=%s",(uid,))
        else: cur.execute("SELECT exp FROM players WHERE id=?",(uid,))
        row = cur.fetchone()
        exp_now = int(row["exp"] if isinstance(row,dict) else row[0] or 0)
        new_lvl = get_lvl_by_xp(exp_now)
        if new_lvl > MAX_LVL: new_lvl = MAX_LVL
        if DATABASE_URL: cur.execute("UPDATE players SET level=%s WHERE id=%s",(new_lvl, uid))
        else: cur.execute("UPDATE players SET level=? WHERE id=?",(new_lvl, uid))
        conn.commit(); cur.close(); conn.close(); convert_silver(uid)
        clear_fight_db(uid)
    except Exception as e: print(f"add_win error {e}")

@app.route('/battle_result')
def battle_result():
    if "uid" not in session:
        return redirect('/game')
    d = session.get("battle_result")
    if not d:
        return redirect('/game')
    return render_template('battle_result.html',
        winners=d.get("winners", []),
        losers=d.get("losers", []),
        silver_reward=d.get("silver", 0),
        gold_reward=d.get("gold", 0),
        rubin_reward=d.get("rubin", 0),
        drop_item=d.get("drop", ""),
        next_url='/game')

def add_loss(uid):
    try:
        conn = get_db(); cur = conn.cursor()
        if DATABASE_URL: cur.execute("UPDATE players SET losses=COALESCE(losses,0)+1 WHERE id=%s",(uid,))
        else: cur.execute("UPDATE players SET losses=COALESCE(losses,0)+1 WHERE id=?",(uid,))
        conn.commit(); cur.close(); conn.close()
        clear_fight_db(uid)
    except: passBASE_CSS = """
<meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1, user-scalable=no, viewport-fit=cover">
<style>
*{box-sizing:border-box}
html,body{width:100%;overflow-x:hidden}
body{margin:0;background:#2b2218;font-family:Arial;-webkit-text-size-adjust:100%}
.wrap{width:100%;max-width:480px;margin:0 auto;min-height:100dvh;background:#e8d6a8;padding-bottom:90px}
.btn-orange{display:block;width:90%;margin:10px auto;background:linear-gradient(#ffb84d,#ff8c00);border:2px solid #5a3e22;border-radius:6px;padding:12px;text-align:center;font-weight:bold;font-size:18px;color:#3d2817;text-decoration:none;cursor:pointer}
input,select{width:100%;padding:10px;margin:5px 0;border:2px solid #8a6a3d;border-radius:8px;background:#fdf6c8}
.player-card{display:flex;gap:12px;align-items:center;background:#fdf6c8;border:2px solid #8a6a3d;border-radius:12px;padding:10px;margin:8px 0;color:#3d2817;text-decoration:none}
.player-card img{width:52px;height:52px;object-fit:cover;border-radius:50%;border:2px solid #c9a45c;background:#fff}
.bottom-sheet-overlay{position:fixed;inset:0;background:rgba(0,0,0,0.5);z-index:1000;display:none}
.bottom-sheet{position:fixed;bottom:0;left:50%;transform:translateX(-50%) translateY(100%);width:92%;max-width:380px;background:#e8d6a8;border:3px solid #5a3e22;border-bottom:0;border-radius:18px 18px 0 0;z-index:1001;transition:transform 0.32s ease;padding:14px;box-sizing:border-box;box-shadow:0 -8px 25px rgba(0,0,0,0.4)}
.bottom-sheet.open{transform:translateX(-50%) translateY(0)}
.sheet-handle{width:44px;height:5px;background:#8a6a3d;border-radius:3px;margin:0 auto 12px}
.sheet-grid{display:grid;grid-template-columns:1fr 1fr;gap:10px}
.sheet-item{background:#fdf6c8;border:2px solid #8a6a3d;border-radius:10px;padding:14px;text-align:center;color:#3d2817;text-decoration:none;font-weight:bold}
.shop-list{display:flex;flex-direction:column;gap:10px;padding:10px}
.shop-card{display:flex;align-items:center;gap:10px;background:linear-gradient(#f3dfa8,#e8c97e);border:2px solid #8a5a1e;border-radius:12px;padding:10px;cursor:pointer;box-shadow:0 3px 0 #5a3a0e}
.shop-icon{width:64px;height:64px;flex-shrink:0;background:radial-gradient(circle,#a4e07a,#3a8a2a);border:2px solid #1e4d12;border-radius:8px;display:flex;align-items:center;justify-content:center;font-size:38px}
.shop-info{flex:1;min-width:0}
.shop-name{font-weight:800;color:#3a2400;font-size:17px}
.shop-lvl{font-size:13px;color:#5a3a0e}
.shop-stats{font-size:13px;color:#333;margin-top:3px}
.shop-price{background:#1e7ae0;color:#fff;font-weight:800;padding:6px 12px;border-radius:20px;white-space:nowrap}
.item-modal-bg{display:none;position:fixed;inset:0;z-index:999;background:rgba(0,0,0,.6);align-items:center;justify-content:center;padding:16px}
.item-modal-bg.open{display:flex}
.item-modal{width:100%;max-width:380px;max-height:90vh;overflow:auto;background:linear-gradient(#1e4d1e,#0f2f0f);border:3px solid #d4af37;border-radius:14px;color:#fff;padding:16px}
.item-modal h2{text-align:center;color:#ffe27a;margin:0 0 10px;font-size:20px}
.item-modal-top{display:flex;gap:12px}
.item-modal-desc{font-size:14px;line-height:1.4;color:#e8ffd0}
.item-modal-row{display:flex;justify-content:space-between;padding:6px 0;border-bottom:1px solid rgba(255,255,255,.12);font-size:15px}
.item-modal-row b{color:#ffe27a}
.buy-btn{display:block;width:100%;margin-top:14px;padding:12px;background:linear-gradient(#3fae3a,#1e7a1e);color:#fff;border:none;border-radius:10px;font-size:18px;font-weight:800;cursor:pointer}
.close-btn{float:right;background:none;border:none;color:#fff;font-size:22px;cursor:pointer}
.shop-list,.sheet-grid{background:linear-gradient(180deg,#1e3a2a,#12261a) !important;border:3px solid #d4af37 !important;border-radius:14px !important;padding:12px !important}
.shop-card,.sheet-item{background:linear-gradient(180deg,#fdf6c8,#f3dfa8) !important;border:2px solid #b08d3e !important}
body{background:#0f2118 !important}
.wrap{background:#12261a !important}
</style>
<script>
function toggleMenu(){document.getElementById('sheetOverlay').style.display='block';setTimeout(()=>document.getElementById('bottomSheet').classList.add('open'),10);}
function closeMenu(){document.getElementById('bottomSheet').classList.remove('open');setTimeout(()=>document.getElementById('sheetOverlay').style.display='none',320);}
</script>
"""
# ФИКС: было "shop <a href..." без < — из-за этого меню ломалось
MENU_HTML = """
<div class="bottom-sheet-overlay" id="sheetOverlay" onclick="closeMenu()"></div>
<div class="bottom-sheet" id="bottomSheet">
  <div class="sheet-handle"></div>
  <div class="sheet-grid">
    <a href="/shop" class="sheet-item">🛒 Магазин</a>
    <a href="/bank" class="sheet-item">🏦 Банк</a>
    <a href="/clan" class="sheet-item">🛡️ Клан</a>
    <a href="/alliance" class="sheet-item">🤝 Альянс</a>
    <a href="/top" class="sheet-item">🏆 Топ</a>
    <a href="/quests" class="sheet-item">📜 Задания</a>
    <a href="/online" class="sheet-item">🟢 Онлайн</a>
    <a href="/hero" class="sheet-item">👤 Персонаж</a>
    </div>
  <button onclick="closeMenu()" style="width:100%;margin-top:12px;padding:10px;background:#5a3e22;color:#e8d6a8;border:0;border-radius:8px;font-weight:bold">Закрыть</button>
</div>
"""
item_modal = """
<div id="itemModal" style="display:none; position:fixed; inset:0; background:rgba(0,0,0,0.7); z-index:9999; align-items:center; justify-content:center;" onclick="if(event.target==this) closeItemModal()">
  <div style="background:#1a1a1a; border:2px solid #c9a227; border-radius:12px; width:95%; max-width:420px; color:#fff;">
    <div style="background:#2a2a2a; padding:12px 14px; display:flex; justify-content:space-between;">
      <b id="m_name"></b><span onclick="closeItemModal()" style="cursor:pointer;">✖</span>
    </div>
    <div style="padding:14px;">
      <div style="display:flex; gap:12px;">
        <div id="m_icon" style="font-size:64px; background:#000; border:1px solid #555; border-radius:8px; width:90px; height:90px; display:flex; align-items:center; justify-content:center;"></div>
        <div style="flex:1;">
          <div id="m_style" style="color:#ffcc00; font-size:13px;"></div>
          <div id="m_desc" style="font-size:13px; color:#ddd;"></div>
          <div id="m_price" style="margin-top:8px; font-weight:bold; color:#4da6ff;"></div>
          <div id="m_qty" style="font-size:12px; color:#aaa;"></div>
        </div>
      </div>
      <table style="width:100%; margin-top:14px; font-size:14px; border-collapse:collapse;">
        <tr><td style="padding:6px; border-bottom:1px solid #333;">Точность</td><td id="m_accuracy" style="text-align:right;"></td></tr>
        <tr><td style="padding:6px; border-bottom:1px solid #333;">Урон</td><td id="m_damage" style="text-align:right;"></td></tr>
        <tr><td style="padding:6px; border-bottom:1px solid #333;">Блок</td><td id="m_block" style="text-align:right;"></td></tr>
        <tr><td style="padding:6px; border-bottom:1px solid #333;">Оглушение</td><td id="m_stun" style="text-align:right;"></td></tr>
        <tr><td style="padding:6px; border-bottom:1px solid #333;">Уворот</td><td id="m_dodge" style="text-align:right;"></td></tr>
        <tr><td style="padding:6px; border-bottom:1px solid #333;">Броня</td><td id="m_armor" style="text-align:right;"></td></tr>
        <tr><td style="padding:6px;">Здоровье</td><td id="m_health" style="text-align:right;"></td></tr>
      </table>
      <button onclick="buyCurrentItem()" style="width:100%; margin-top:14px; padding:12px; background:#c9a227; border:none; border-radius:8px; font-weight:bold;">Купить</button>
    </div>
  </div>
</div>
"""

# Инициализация до render_page; полные стили назначаются ниже при загрузке модуля.
BASE_CSS = """
<meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1, user-scalable=no, viewport-fit=cover">
<style>
*{box-sizing:border-box}
html,body{width:100%;overflow-x:hidden}
body{margin:0;background:#2b2218;font-family:Arial;-webkit-text-size-adjust:100%}
.wrap{width:100%;max-width:480px;margin:0 auto;min-height:100dvh;background:#e8d6a8;padding-bottom:90px}
.btn-orange{display:block;width:90%;margin:10px auto;background:linear-gradient(#ffb84d,#ff8c00);border:2px solid #5a3e22;border-radius:6px;padding:12px;text-align:center;font-weight:bold;font-size:18px;color:#3d2817;text-decoration:none;cursor:pointer}
input,select{width:100%;padding:10px;margin:5px 0;border:2px solid #8a6a3d;border-radius:8px;background:#fdf6c8}
.player-card{display:flex;gap:12px;align-items:center;background:#fdf6c8;border:2px solid #8a6a3d;border-radius:12px;padding:10px;margin:8px 0;color:#3d2817;text-decoration:none}
.player-card img{width:52px;height:52px;object-fit:cover;border-radius:50%;border:2px solid #c9a45c;background:#fff}
</style>
"""
MENU_HTML = """
<div class="bottom-sheet-overlay" id="sheetOverlay" onclick="closeMenu()"></div>
<div class="bottom-sheet" id="bottomSheet">
  <div class="sheet-handle"></div>
  <div class="sheet-grid">
    <a href="/shop" class="sheet-item">🛒 Магазин</a>
    <a href="/bank" class="sheet-item">🏦 Банк</a>
    <a href="/clan" class="sheet-item">🛡️ Клан</a>
    <a href="/alliance" class="sheet-item">🤝 Альянс</a>
    <a href="/top" class="sheet-item">🏆 Топ</a>
    <a href="/quests" class="sheet-item">📜 Задания</a>
    <a href="/online" class="sheet-item">🟢 Онлайн</a>
    <a href="/hero" class="sheet-item">👤 Персонаж</a>
    </div>
  <button onclick="closeMenu()" style="width:100%;margin-top:12px;padding:10px;background:#5a3e22;color:#e8d6a8;border:0;border-radius:8px;font-weight:bold">Закрыть</button>
</div>
"""
item_modal = ""


def render_page(inner_html, show_menu=True):
    menu = MENU_HTML if show_menu else ""
    return render_template_string(BASE_CSS + inner_html + menu + item_modal)

@app.route("/static/<path:filename>")
def static_files(filename):
    return send_from_directory('static', filename)

@app.route("/")
def root():
    if "uid" in session: return redirect("/game")
    html = f'<div class="wrap" style="padding:20px"><h1 style="text-align:center">BATTLE OF WARRIORS</h1><form method="post" action="/login"><input name="login" placeholder="Login" style="width:100%;padding:12px;margin:6px 0" required><input name="password" type="password" placeholder="Pass" style="width:100%;padding:12px;margin:6px 0" required><button class="btn-orange">Войти</button></form><a href="/reg" style="display:block;text-align:center;margin-top:10px">Регистрация</a><p style="text-align:center;font-size:12px;color:#666">Админ: логин admin</p></div>'
    return render_template_string(BASE_CSS+html)

@app.route("/login", methods=["POST"])
def login():
    lg = request.form.get("login","").strip(); pw = request.form.get("password","")
    conn = get_db(); cur = conn.cursor()
    if DATABASE_URL: cur.execute("SELECT * FROM players WHERE login=%s",(lg,))
    else: cur.execute("SELECT * FROM players WHERE login=?",(lg,))
    row = cur.fetchone(); cur.close(); conn.close()
    if row:
        hpw = row["password"] if isinstance(row, dict) or hasattr(row,'get') else row[3]
        uid = row["id"] if isinstance(row, dict) or hasattr(row,'get') else row[0]
        if check_password_hash(hpw, pw):
            session["uid"] = uid; session["my_hp"] = 20; session["current_loc"] = "lager"
            if get_fight_db(uid):
                return redirect("/fight_battle")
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
    html = '<div class="wrap" style="padding:20px"><h2>Регистрация</h2><form method="post"><input name="name" placeholder="Имя" style="width:100%;padding:10px;margin:5px 0" required><input name="login" placeholder="Логин" style="width:100%;padding:10px;margin:5px 0" required><input name="password" type="password" placeholder="Пароль" style="width:100%;padding:10px;margin:5px 0" required><button class="btn-orange">Создать</button></form></div>'
    return render_template_string(BASE_CSS+html)

@app.route("/map")
def map_page():
    if "uid" not in session: return redirect("/")
    links = ""
    for code, info in LOCATIONS.items():
        if code == "promysel": continue
        links += f'<a href="/loc/{code}" style="display:block;background:rgba(8,30,55,.92);border:2px solid #3aa0ff;padding:16px;color:#fff;text-decoration:none;font-size:20px;font-weight:bold;border-radius:8px;margin-bottom:10px">{info["name"]}</a>'
    html = f"""<div style="max-width:480px;margin:0 auto;padding:10px;min-height:100vh;background:#1a0e0a;color:#fff"><div style="background:rgba(8,30,55,.92);border:2px solid #4a7ba6;padding:12px;text-align:center"><h3 style="color:#fff;margin:0">📍 КАРТА МИРА</h3></div><br>{links}<a href="/game" style="display:block;background:#5a3e22;color:#fff;text-align:center;padding:14px;text-decoration:none;font-weight:bold;border-radius:8px">← Вернуться в игру</a></div>"""
    return render_page(html, True)

@app.route("/game")
def game():
    if "uid" not in session: return redirect("/")
    p = get_player(session["uid"]); l, h, r, g, s = vals(p)
    exp = int(p.get("exp",0)) if isinstance(p, dict) or hasattr(p,'get') else 0
    nick = p.get("name","Воин") if isinstance(p, dict) or hasattr(p,'get') else "Воин"
    current = request.args.get("loc") or session.get("current_loc") or "lager"
    session["current_loc"] = current
    bg_map = {"lager": "/static/img/location/lager.jpg", "zastava": "/static/img/location/zastava.jpg", "oboz": "/static/img/location/oboz.jpg"}
    bg = bg_map.get(current, "/static/img/location/lager.jpg")
    loc_names = {k: v["name"] for k,v in LOCATIONS.items()}
    loc_title = loc_names.get(current, "🏕️ Лагерь")
    if l >= MAX_LVL:
        lvl_exp = XP_TABLE[MAX_LVL]; exp_per = 100
    else:
        lvl_exp = XP_TABLE[l+1]
        exp_per = int((exp - XP_TABLE[l]) * 100 / max(1, (XP_TABLE[l+1] - XP_TABLE[l])))
        exp_per = max(0, min(100, exp_per))
    # АДМИН-МЕНЮ — как ты просил, такое же как раньше, 4 кнопки
    admin_btn = '<a href="/admin" style="display:block;background:linear-gradient(#ff0000,#8b0000);color:#fff;text-align:center;padding:12px;text-decoration:none;font-weight:900;border-radius:8px;margin:8px 0;border:2px solid gold">👑 АДМИН ПАНЕЛЬ</a><a href="/admin/items" style="display:block;background:#111;color:#ffd700;text-align:center;padding:10px;text-decoration:none;font-weight:900;border-radius:8px;margin:8px 0;border:2px solid #ffd700">🛒 АДМИН: ВЕЩИ</a><a href="/admin/players" style="display:block;background:#111;color:#fff;text-align:center;padding:10px;text-decoration:none;font-weight:900;border-radius:8px;margin:8px 0;border:2px solid #fff">👥 АДМИН: ИГРОКИ</a><a href="/admin/monsters" style="display:block;background:#111;color:#ff9c9c;text-align:center;padding:10px;text-decoration:none;font-weight:900;border-radius:8px;margin:8px 0;border:2px solid #ff9c9c">👹 АДМИН: МОНСТРЫ</a>' if is_admin() else ""
    html = f'''
    <div style="max-width:480px;margin:0 auto;min-height:100vh;background:url('{bg}') center/cover no-repeat;display:flex;flex-direction:column;padding:10px;box-sizing:border-box">
      <div style="background:rgba(8,30,55,.9);border:2px solid #4a7ba6;padding:8px;text-align:center;color:#fff;font-weight:900;font-size:22px;border-radius:8px">BATTLE</div>
      {admin_btn}
      <div style="margin-top:8px;background:rgba(8,30,55,.88);border:2px solid #4a7ba6;padding:8px;display:flex;justify-content:space-around;font-weight:900;color:#fff;font-size:18px;border-radius:8px"><span>💎 {r}</span><span>🪙 {s}</span><span>🟡 {g}</span></div>
      <div style="margin-top:8px;background:rgba(8,30,55,.88);border:2px solid #4a7ba6;padding:8px 12px;display:flex;align-items:center;gap:10px;color:#fff;border-radius:8px">
        <div style="background:linear-gradient(#e8c268,#9a741f);width:42px;height:48px;display:flex;align-items:center;justify-content:center;font-weight:900;font-size:22px;clip-path:polygon(50% 0,100% 20%,100% 80%,50% 100%,0 80%,0 20%)">{l}</div>
        <div style="flex:1"><div style="font-weight:800">{nick} &nbsp;•&nbsp; {exp}/{lvl_exp}</div><div style="height:8px;background:#0a1a2a;border-radius:10px;margin-top:4px;overflow:hidden"><div style="width:{exp_per}%;height:100%;background:#7ab8ff"></div></div></div>
      </div>
      <div style="flex:1;display:flex;justify-content:space-between;align-items:center;gap:8px;margin:14px 0">
        <div style="display:flex;flex-direction:column;gap:10px;width:104px">
          <a href="/top" style="background:rgba(10,38,66,.92);border:2px solid #4a7ba6;color:#fff;text-decoration:none;text-align:center;padding:10px 4px;font-weight:800;border-radius:6px">🏆<br>Топ</a>
          <a href="/clan" style="background:rgba(10,38,66,.92);border:2px solid #4a7ba6;color:#fff;text-decoration:none;text-align:center;padding:10px 4px;font-weight:800;border-radius:6px">👥<br>Клан</a>
          <a href="/alliance" style="background:rgba(10,38,66,.92);border:2px solid #4a7ba6;color:#fff;text-decoration:none;text-align:center;padding:10px 4px;font-weight:800;border-radius:6px">🛡️<br>Альянс</a>
          <a href="/shop" style="background:rgba(10,38,66,.92);border:2px solid #4a7ba6;color:#fff;text-decoration:none;text-align:center;padding:10px 4px;font-weight:800;border-radius:6px">🛒<br>Магазин</a>
          <a href="/hero" style="background:rgba(10,38,66,.92);border:2px solid #4a7ba6;color:#fff;text-decoration:none;text-align:center;padding:10px 4px;font-weight:800;border-radius:6px">✉️<br>Почта</a>
          <a href="/bank" style="background:rgba(10,38,66,.92);border:2px solid #4a7ba6;color:#fff;text-decoration:none;text-align:center;padding:12px;border-radius:10px">🏦<br>Банк</a>
        </div>
        <div style="flex:1;text-align:center"><div style="background:rgba(8,30,55,.92);border:2px solid #4a7ba6;padding:14px 8px;border-radius:12px"><b style="color:#f5d98a;font-size:18px">Текущая зона</b><div style="font-size:24px;font-weight:bold;color:#fff;margin:10px 0">{loc_title}</div></div></div>
        <div style="display:flex;flex-direction:column;gap:10px;width:104px">
          <a href="/quests" style="background:rgba(10,38,66,.92);border:2px solid #4a7ba6;color:#fff;text-decoration:none;text-align:center;padding:10px 4px;font-weight:800;border-radius:6px">📜<br>Квесты</a>
          <a href="/online" style="background:rgba(10,38,66,.92);border:2px solid #4a7ba6;color:#fff;text-decoration:none;text-align:center;padding:10px 4px;font-weight:800;border-radius:6px">🟢<br>Онлайн</a>
          <a href="/premium" style="background:rgba(10,38,66,.92);border:2px solid #4a7ba6;color:#fff;text-decoration:none;text-align:center;padding:10px 4px;font-weight:800;border-radius:6px">⭐<br>Премиум</a>
          <a href="/chat" style="background:rgba(10,38,66,.92);border:2px solid #4a7ba6;color:#fff;text-decoration:none;text-align:center;padding:10px 4px;font-weight:800;border-radius:6px">💬<br>Чат</a>
          <a href="/logout" style="background:rgba(10,38,66,.92);border:2px solid #4a7ba6;color:#fff;text-decoration:none;text-align:center;padding:10px 4px;font-weight:800;border-radius:6px">🚪<br>Выход</a>
          <a href="/pvp" style="background:rgba(10,38,66,.92);border:2px solid #4a7ba6;color:#fff;text-decoration:none;text-align:center;padding:12px;border-radius:10px">⚔️<br>PVP</a>
        </div>
      </div>
      <div style="display:flex;gap:10px;align-items:stretch">
        <a href="/promysel" style="flex:1;background:rgba(10,38,66,.92);border:2px solid #4a7ba6;color:#fff;text-decoration:none;text-align:center;padding:12px;font-weight:800;border-radius:8px">🌲<br>Промысел</a>
        <a href="/map" style="flex:2;background:linear-gradient(#1a3a5a,#0a1e35);border:2px solid #e8c268;color:#f5e6b0;text-decoration:none;text-align:center;padding:12px;font-weight:900;font-size:22px;border-radius:8px">📍 КАРТА</a>
        <a href="/hero" style="flex:1;background:rgba(10,38,66,.92);border:2px solid #4a7ba6;color:#fff;text-decoration:none;text-align:center;padding:12px;font-weight:800;border-radius:8px">👤<br>Герой</a>
      </div>
    </div>
    '''
    return render_page(html, False)

@app.route("/logout")
def logout():
    session.clear(); return redirect("/")

def _monster_cards(monsters, loc_code):
    cards = ""
    for key, cfg in monsters.items():
        if cfg.get("location", "promysel") != loc_code: continue
        cards += f'<div style="background:#3d2817;padding:6px;border-radius:6px;margin:10px 0"><div style="background:#f5e6c0;border:2px solid #5a3e22;border-radius:6px;padding:12px;display:flex;gap:12px;align-items:center"><img src="/static/{cfg["img"]}" style="width:55px;height:55px;object-fit:contain;background:#2b1a0e;border-radius:4px"><div style="flex:1"><b>{cfg["name"]}</b><br><small>HP: {cfg["hp"]} | Награда: {cfg["gold"]}🪙 {cfg["silver"]}⚪ {cfg["rubin"]}💎</small></div><a href="/fight/{key}" style="background:linear-gradient(#ff6b6b,#c92a2a);border:2px solid #5a3e22;border-radius:6px;padding:8px 16px;color:white;font-weight:bold;text-decoration:none">Атаковать</a></div></div>'
    return cards

@app.route("/promysel")
def promysel():
    if "uid" not in session: return redirect("/")
    MONSTERS = get_monsters()
    if request.args.get("loc"):
        session["current_loc"] = request.args.get("loc")
    cur = session.get("current_loc", "lager")
    cards = _monster_cards(MONSTERS, cur)
    if not cards:
        cards = '<p style="text-align:center">В этой локации пока нет монстров. Админ может добавить!</p>'
    body = f'<div class="wrap" style="background:#e8d6a8;padding:10px"><h3 style="text-align:center">🌲 Промысел - {LOCATIONS.get(cur, {}).get("name", cur)}</h3>{cards}<a href="/game" class="btn-orange">← На главную</a></div>'
    return render_page(body, True)@app.route("/loc/<code>")
def go_loc(code):
    if "uid" not in session: return redirect("/")
    if code == "promysel": return redirect("/promysel")
    if code not in LOCATIONS: return redirect("/game")
    session["current_loc"] = code
    loc_name = LOCATIONS[code]["name"]
    body = f'<div class="wrap" style="background:#e8d6a8;padding:10px"><h3 style="text-align:center">{loc_name}</h3><a href="/promysel?loc={code}" class="btn-orange">🌲 Промысел</a><a href="/game" class="btn-orange">← На главную</a><a href="/map" class="btn-orange">📍 Карта</a></div>'
    return render_page(body, True)

@app.route("/fight/<monster>")
def fight(monster):
    if "uid" not in session: return redirect("/")
    existing = get_fight_db(session["uid"])
    if existing and int(existing.get("enemy_hp", 0)) > 0 and int(existing.get("my_hp", 0)) > 0:
        return redirect("/fight_battle")
    MONSTERS = get_monsters()
    p = get_player(session["uid"]); l, h, r, g, s_ = vals(p)
    cfg = MONSTERS.get(monster, MONSTERS["warrior"])
    # ФИКС: монстр может быть и со старым dmg:[2,4], и с новым damage — поддерживаем оба
    if "dmg" in cfg:
        dmin, dmax = cfg.get("dmg", [2,4])[0], cfg.get("dmg", [2,4])[1]
    else:
        dmin = dmax = int(cfg.get("damage", 10))
    save_fight_db(session["uid"], {"enemy": monster, "enemy_hp": cfg.get("hp", 20), "enemy_max": cfg.get("hp", 20), "enemy_dmg_min": dmin, "enemy_dmg_max": dmax, "enemy_img": cfg.get("img", "ancient_warrior.png"), "enemy_name": cfg["name"], "my_hp": h, "hit_count": 0, "super_used": 0, "super_hits": 0, "shield_active": False, "reward_g": cfg.get("gold", 2), "reward_s": cfg.get("silver", 10), "reward_r": cfg.get("rubin", 0), "last_seen": int(time.time())})
    session["enemy_type"] = cfg["name"]; session["enemy_hp"] = cfg.get("hp", 20); session["enemy_max"] = cfg.get("hp", 20)
    session["enemy_dmg"] = [dmin, dmax]; session["enemy_img"] = cfg.get("img", "ancient_warrior.png")
    session["my_hp"] = h; session["hit_count"] = 0; session["rewarded"] = False
    session["super_used"] = 0; session["super_hits"] = 0; session["shield_active"] = False
    session["reward_g"] = cfg.get("gold", 2); session["reward_s"] = cfg.get("silver", 10); session["reward_r"] = cfg.get("rubin", 0)
    session.modified = True
    return redirect("/fight_battle")

@app.route("/fight_battle", methods=["GET", "POST"])
def fight_battle():
    if "uid" not in session: return redirect("/")
    uid = session["uid"]
    f = get_fight_db(uid)
    if not f:
        if "enemy_hp" not in session: return redirect("/promysel")
        f = {"enemy": "warrior", "enemy_hp": session.get("enemy_hp", 20), "enemy_max": session.get("enemy_max", 20), "enemy_dmg_min": session.get("enemy_dmg", [2,4])[0], "enemy_dmg_max": session.get("enemy_dmg", [2,4])[1], "enemy_img": session.get("enemy_img", "ancient_warrior.png"), "enemy_name": session.get("enemy_type", "Древний Воин"), "my_hp": session.get("my_hp", 20), "hit_count": session.get("hit_count", 0), "super_used": session.get("super_used", 0), "super_hits": session.get("super_hits", 0), "shield_active": session.get("shield_active", False), "reward_g": session.get("reward_g", 0), "reward_s": session.get("reward_s", 0), "reward_r": session.get("reward_r", 0), "last_seen": int(time.time())}
        save_fight_db(uid, f)
    f = apply_offline_damage(uid, f)
    if int(f.get("my_hp", 1)) <= 0:
        add_loss(uid); session.pop("enemy_hp", None); return redirect("/game")
    f["last_seen"] = int(time.time()); save_fight_db(uid, f)
    p = get_player(uid); lvl, my_max_hp, rubin, gold, silver = vals(p)
    if request.method == "POST":
        data = request.get_json(silent=True) or {}
        m = data.get("m") or request.form.get("m", "hit")
        if m == "run":
            return jsonify({"status": "blocked", "msg": "⛔ Из боя нельзя выйти!", "enemy_hp": int(f["enemy_hp"]), "my_hp": int(f["my_hp"]), "finished": False})
        cur_my = int(f["my_hp"]); cur_en = int(f["enemy_hp"])
        hit_cnt = int(f.get("hit_count",0)); super_used = int(f.get("super_used",0)); super_hits = int(f.get("super_hits",0))
        st = total_stats(p)
        p_toch = lvl + int(st.get("accuracy", 0)) + 10
        p_block = lvl + int(st.get("block", 0))
        p_uron = lvl + int(st.get("damage", 0))
        p_bron = lvl + int(st.get("armor", 0))
        p_glush = int(st.get("stun", 0)) + 5
        p_uvorot = lvl + int(st.get("dodge", 0))
        e_toch = 10; e_block = 8
        e_uron = (int(f.get("enemy_dmg_min",2)) + int(f.get("enemy_dmg_max",4))) // 2
        e_bron = 2; e_glush = 5; e_uvorot = 8
        missed = False; blocked = False; is_crit = False; stunned = False
        dmg = 0; edmg = 0
        def enemy_hit():
            nonlocal cur_my
            if f.get("shield_active"):
                f["shield_active"] = False; return 0
            hit_ch = max(10, min(95, 75 + (e_toch - p_uvorot) * 2))
            if random.randint(1, 100) > hit_ch: return 0
            if random.randint(1, 100) <= p_block:
                d = max(1, int((e_uron - p_bron) * 0.5))
            else:
                d = max(1, e_uron - p_bron)
            d = int(d * random.uniform(0.85, 1.15))
            cur_my = max(0, cur_my - d); return d
        if m == "shield" and cur_my > 0 and cur_en > 0:
            f["shield_active"] = True; edmg = enemy_hit()
        elif m == "enemy_turn" and cur_my > 0 and cur_en > 0:
            if f.get("shield_active"):
                edmg = 0; f["shield_active"] = False
            else:
                edmg = enemy_hit()
            dmg = 0
        elif m == "hit" and cur_my > 0 and cur_en > 0:
            hit_ch = max(10, min(95, 75 + (p_toch - e_uvorot) * 2))
            if random.randint(1, 100) > hit_ch:
                missed = True; dmg = 0
            else:
                if random.randint(1, 100) <= e_block:
                    blocked = True; dmg = max(1, int((p_uron - e_bron) * 0.5))
                else:
                    dmg = max(1, p_uron - e_bron)
                dmg = int(dmg * random.uniform(0.85, 1.15))
                if random.randint(1, 100) <= p_glush: stunned = True
            if dmg > 0: cur_en = max(0, cur_en - dmg)
            hit_cnt += 1; super_hits += 1; edmg = 0
        elif m == "super" and cur_my > 0 and cur_en > 0 and super_used < 4 and super_hits >= 5:
            dmg = max(1, (p_uron - e_bron) * 2)
            dmg = int(dmg * random.uniform(0.9, 1.2)); is_crit = True
            cur_en = max(0, cur_en - dmg); super_used += 1; super_hits = 0; edmg = 0
        f["enemy_hp"] = cur_en; f["my_hp"] = cur_my; f["hit_count"] = hit_cnt
        f["super_used"] = super_used; f["super_hits"] = super_hits; f["last_seen"] = int(time.time())
        save_fight_db(uid, f)
        finished = cur_en <= 0 or cur_my <= 0
        won = cur_en <= 0 and cur_my > 0
        base_g = int(f.get("reward_g", 0) or 0)
        base_s = int(f.get("reward_s", 0) or 0)
        base_r = int(f.get("reward_r", 0) or 0)
        MONS = get_monsters()
        m_cfg = MONS.get(f.get("enemy", "warrior"), {})
        base_exp = int(m_cfg.get("exp", m_cfg.get("xp", 100)) or 100)
        reward_g_final, reward_s_final, reward_r_final, reward_exp_final = base_g, base_s, base_r, base_exp
        reward_text = f"Опыт: {base_exp}<br>Рубины: {base_r} 💎<br>Золото: {base_g} 🪙"
        if won and is_premium(p):
            bonus_exp = int(base_exp * 0.5)
            bonus_r = int(base_r * 0.5)
            bonus_g = int(base_g * 0.7)
            reward_exp_final = base_exp + bonus_exp
            reward_r_final = base_r + bonus_r
            reward_g_final = base_g + bonus_g
            reward_text = f"👑 Премиум бонус!<br>Опыт: {base_exp}+{bonus_exp}<br>Рубины: {base_r}+{bonus_r} 💎<br>Золото: {base_g}+{bonus_g} 🪙"
        if finished:
            if won: add_win(uid)
            else: add_loss(uid)
        return jsonify({"enemy_hp": cur_en, "enemy_max": int(f.get("enemy_max",20)), "my_hp": cur_my, "my_max": my_max_hp, "dmg": dmg, "last_dmg": dmg, "edmg": edmg, "hit_count": hit_cnt, "hit_cnt": hit_cnt, "super_used": super_used, "super_hits": super_hits, "need_for_next": max(0, 5 - super_hits), "missed": missed, "blocked": blocked, "stunned": stunned, "crit": is_crit, "finished": finished, "won": won, "is_win": won, "enemy_name": f.get("enemy_name"), "enemy_img": f.get("enemy_img"), "reward_g": reward_g_final, "reward_s": reward_s_final, "reward_r": reward_r_final, "reward_exp": reward_exp_final, "reward_text": reward_text})
    my_hp_now = int(f.get("my_hp", 20))
    en_hp_now = int(f.get("enemy_hp", 20))
    en_max = int(f.get("enemy_max", 20) or 20)
    return render_template("battle.html", lvl=lvl, enemy_type=f.get("enemy_name", "Враг"), enemy_img=f.get("enemy_img", "ancient_warrior.png"), player_img="barbarian_game_size.png", my_hp=my_hp_now, my_max_hp=my_max_hp, my_per=int(my_hp_now * 100 / max(1, my_max_hp)), enemy_hp=en_hp_now, enemy_max=en_max, enemy_per=int(en_hp_now * 100 / max(1, en_max)), super_used=int(f.get("super_used", 0)), need_for_next=max(0, 5 - int(f.get("super_hits", 0))), hit_cnt=int(f.get("hit_count", 0)))

BAD_WORDS = ["бля", "хуй", "пизд", "сука", "ебан", "нахуй", "fuck", "shit"]
CHAT_SPAM = {}
def chat_check(uid, text):
    if "http://" in text or "https://" in text or "t.me/" in text or "www." in text:
        return False, "Ссылки в чате запрещены! Мут 10 мин"
    low = text.lower()
    for w in BAD_WORDS:
        if w in low: return False, "Мат в чате запрещён!"
    now = time.time()
    lst = CHAT_SPAM.get(uid, [])
    lst = [t for t in lst if now - t < 10]
    lst.append(now); CHAT_SPAM[uid] = lst
    if len(lst) >= 5: return False, "Спам! Мут 10 мин"
    return True, "ok"

@app.route("/chat")
def chat_page():
    if "uid" not in session: return redirect("/")
    p = get_player(session["uid"])
    nick = p.get("name","Воин") if isinstance(p, dict) else "Воин"
    html = f'''
    <style>
    .chat-wrap{{max-width:480px;margin:0 auto;min-height:100dvh;background:#0a1e35;padding:10px;box-sizing:border-box;display:flex;flex-direction:column}}
    .chat-tabs{{display:flex;gap:6px;margin-bottom:8px}}
    .chat-tab{{flex:1;text-align:center;padding:10px;background:#122c4d;color:#fff;border:2px solid #4a7ba6;border-radius:8px;font-weight:900;cursor:pointer}}
    .chat-tab.active{{background:#e8c268;color:#000;border-color:#e8c268}}
    #chatBox{{flex:1;background:#fdf6c8;border:2px solid #8a6a3d;border-radius:10px;padding:10px;overflow-y:auto;min-height:320px;max-height:420px}}
    .msg{{margin-bottom:8px;background:#fff;padding:6px 8px;border-radius:8px;border:1px solid #e8d6a8}}
    .msg b{{color:#0a1e35}} .msg small{{color:#888}}
    </style>
    <div class="chat-wrap">
      <div style="background:rgba(8,30,55,.92);border:2px solid #4a7ba6;padding:10px;text-align:center;color:#fff;font-weight:900;border-radius:8px">💬 ЧАТ — {nick}</div>
      <div class="chat-tabs">
        <div class="chat-tab active" onclick="setTab('all',this)">🌍 Общий</div>
        <div class="chat-tab" onclick="setTab('trade',this)">💰 Торговля</div>
        <div class="chat-tab" onclick="setTab('clan',this)">🛡️ Клан</div>
      </div>
      <div id="chatBox">Загрузка...</div>
      <div style="display:flex;gap:6px;margin-top:8px">
        <input id="chatInput" placeholder="Написать..." style="flex:1;padding:12px;border-radius:8px;border:2px solid #8a6a3d;background:#fdf6c8">
        <button onclick="sendChat()" style="padding:12px 16px;background:#e8c268;border:2px solid #5a3e22;border-radius:8px;font-weight:900">➤</button>
      </div>
      <a href="/game" style="display:block;text-align:center;color:#fff;margin-top:10px;text-decoration:none;font-weight:bold">← На главную</a>
    </div>
    <script>
    let curTab='all';
    function setTab(t,el){{curTab=t; document.querySelectorAll('.chat-tab').forEach(x=>x.classList.remove('active')); el.classList.add('active'); loadChat();}}
    async function loadChat(){{
      let res = await fetch('/api/chat?tab='+curTab); let data = await res.json();
      let box = document.getElementById('chatBox');
      if(!data.length){{ box.innerHTML='<p style="text-align:center;color:#888">Пока пусто. Напиши первым!</p>'; return; }}
      box.innerHTML = data.map(m=>`<div class="msg"><b>${{m.name}}</b> <small>${{m.time}} • ${{m.lvl}} ур.</small><br>${{m.text}}</div>`).join('');
      box.scrollTop = box.scrollHeight;
    }}
    async function sendChat(){{
      let inp = document.getElementById('chatInput'); let txt = inp.value.trim(); if(!txt) return;
      let res = await fetch('/api/chat',{{method:'POST',headers:{{'Content-Type':'application/json'}},body:JSON.stringify({{tab:curTab,text:txt}})}});
      let d = await res.json();
      if(!d.ok){{ alert(d.msg); return; }}
      inp.value=''; loadChat();
    }}
    document.getElementById('chatInput').addEventListener('keydown',e=>{{if(e.key==='Enter') sendChat();}});
    setInterval(loadChat, 3000); loadChat();
    </script>
    '''
    return render_page(html, False)

@app.route("/api/chat", methods=["GET","POST"])
def api_chat():
    if "uid" not in session: return jsonify([])
    if request.method == "GET":
        tab = request.args.get("tab","all")
        try:
            conn=get_db(); cur=conn.cursor()
            ph = "%s" if DATABASE_URL else "?"
            if tab == "all":
                q = f"SELECT c.text, c.created_at, p.name, p.level FROM chat_messages c JOIN players p ON p.id=c.uid ORDER BY c.id DESC LIMIT 50"
                cur.execute(q)
            else:
                q = f"SELECT c.text, c.created_at, p.name, p.level FROM chat_messages c JOIN players p ON p.id=c.uid WHERE c.tab={ph} ORDER BY c.id DESC LIMIT 50"
                cur.execute(q,(tab,))
            rows=cur.fetchall(); cur.close(); conn.close()
            out=[]
            for row in reversed(rows):
                txt = row["text"] if isinstance(row,dict) else row[0]
                tm = str(row["created_at"] if isinstance(row,dict) else row[1])[:16]
                nm = row["name"] if isinstance(row,dict) else row[2]
                lvl = row["level"] if isinstance(row,dict) else row[3]
                out.append({"text":txt,"time":tm,"name":nm,"lvl":lvl})
            return jsonify(out)
        except: return jsonify([])
    data = request.get_json(silent=True) or {}
    text = str(data.get("text","")).strip()[:200]
    tab = data.get("tab","all")
    if not text: return jsonify({"ok":False,"msg":"Пустое сообщение"})
    ok, msg = chat_check(session["uid"], text)
    if not ok: return jsonify({"ok":False,"msg":msg})
    try:
        conn=get_db(); cur=conn.cursor()
        if DATABASE_URL: cur.execute("INSERT INTO chat_messages (uid, tab, text) VALUES (%s,%s,%s)",(session["uid"],tab,text))
        else: cur.execute("INSERT INTO chat_messages (uid, tab, text) VALUES (?,?,?)",(session["uid"],tab,text))
        conn.commit(); cur.close(); conn.close()
        return jsonify({"ok":True})
    except Exception as e: return jsonify({"ok":False,"msg":str(e)})

@app.route("/shop")
def shop():
    if "uid" not in session: return redirect("/")
    p = get_player(session["uid"]); l, h, r, g, s = vals(p)
    cur_loc = session.get("current_loc", "lager")
    cur_loc_name = LOCATIONS.get(cur_loc, {}).get("name", "Лагерь")
    html = f'''
    <style>
    .shop-wrap{{max-width:480px;margin:0 auto;min-height:100dvh;background:linear-gradient(180deg,#0a1e35 0%,#122c4d 40%,#1a0e0a 100%);padding:12px;box-sizing:border-box}}
    .shop-top{{background:rgba(8,30,55,.92);border:2px solid #4a7ba6;border-radius:10px;padding:10px;text-align:center;color:#fff;font-weight:900;font-size:20px}}
    .shop-balance{{display:flex;justify-content:space-around;background:rgba(8,30,55,.88);border:2px solid #4a7ba6;border-radius:10px;padding:8px;margin:10px 0;color:#fff;font-weight:900}}
    .shop-btn{{display:flex;align-items:center;justify-content:center;gap:10px;width:100%;text-decoration:none;color:#fff;font-weight:900;font-size:22px;padding:20px 10px;margin-bottom:8px;border-radius:10px;border:2px solid #000;box-shadow:0 4px 0 rgba(0,0,0,.5);text-shadow:0 2px 4px rgba(0,0,0,.7)}}
    .c-weapon{{background:linear-gradient(180deg,#3a1a1a,#7a1f1f);border-color:#ffb84d}}
    .c-armor{{background:linear-gradient(180deg,#1a2a3a,#2f5a7a);border-color:#7ab8ff}}
    .c-potion{{background:linear-gradient(180deg,#1a3a1a,#2a7a2a);border-color:#7aff8a}}
    .c-amulet{{background:linear-gradient(180deg,#3a2a4a,#7a3ab8);border-color:#d8a7ff}}
    .c-misc{{background:linear-gradient(180deg,#3a331a,#8a7a2a);border-color:#ffe97a}}
    .c-auction{{background:linear-gradient(180deg,#3a1a2a,#a62a5a);border-color:#ff7ab8}}
    .c-sell{{background:linear-gradient(180deg,#222,#555);border-color:#ccc}}
    .c-char{{background:linear-gradient(180deg,#4a2a0a,#c98a2a);border-color:#ffcc00}}
    </style>
    <div class="shop-wrap">
      <div class="shop-top">🛒 МАГАЗИН — {cur_loc_name}</div>
      <div class="shop-balance"><span>💎 {r}</span><span>🪙 {g}</span><span>⚪ {s}</span></div>
      <a href="/shop/weapon" class="shop-btn c-weapon">🗡️ Оружие</a>
      <a href="/shop/armor" class="shop-btn c-armor">🛡️ Броня</a>
      <a href="/shop/potion" class="shop-btn c-potion">🧪 Зелья и Свитки</a>
      <a href="/shop/amulet" class="shop-btn c-amulet">🔮 Амулеты</a>
      <a href="/shop/misc" class="shop-btn c-misc">📦 Разное</a>
      <a href="/shop/auction" class="shop-btn c-auction">🏆 Аукцион</a>
      <a href="/shop/sell" class="shop-btn c-sell">💰 Продать</a>
      <a href="/shop/chars" class="shop-btn c-char">🧝 Персонажи</a>
      <a href="/game" style="display:block;background:#0a1e35;border:2px solid #e8c268;color:#f5e6b0;text-align:center;padding:14px;text-decoration:none;font-weight:900;border-radius:10px;margin-top:6px">← На главную</a>
    </div>'''
    return render_page(html, False)

@app.route("/shop/<cat>")
def shop_cat(cat):
    if "uid" not in session: return redirect("/")
    p = get_player(session["uid"]); l, h, r, g, s = vals(p)
    names={"weapon":"🗡️ Оружие","armor":"🛡️ Броня","potion":"🧪 Зелья и Свитки","amulet":"🔮 Амулеты","misc":"📦 Разное","auction":"🏆 Аукцион","sell":"💰 Продать","chars":"🧝 Персонажи"}
    title=names.get(cat,"Магазин")
    sort = request.args.get("sort","none")
    style_filter = request.args.get("style","all")
    cur_loc = session.get("current_loc","lager")
    shop_data = load_json("shop")
    items = shop_data.get(cat, [])
    filtered = []
    for it in items:
        loc = it.get("location")
        if loc and loc != cur_loc: continue
        if style_filter != "all" and it.get("style") != style_filter: continue
        filtered.append(it)
    items = filtered
    if sort == "damage": items = sorted(items, key=lambda x: -int(x.get("damage",0)))
    elif sort == "armor": items = sorted(items, key=lambda x: -int(x.get("armor",0)))
    elif sort == "dodge": items = sorted(items, key=lambda x: -int(x.get("dodge",0)))
    elif sort == "price": items = sorted(items, key=lambda x: int(x.get("gold",0))*100 + int(x.get("silver",0)) + int(x.get("rubin",0))*10000)
    if not items:
        cards = '<div style="background:#fdf6c8;border:2px solid #8a6a3d;border-radius:10px;padding:20px">В этой локации пока нет товаров этой категории.<br>Сходи в другую локацию или добавь товар в shop.json с location = '+cur_loc+'</div>'
    else:
        cards = '<div class="shop-list">'
        for it in items:
            price_parts = []
            if it.get("gold"): price_parts.append(f'{it["gold"]} 🪙')
            if it.get("silver"): price_parts.append(f'{it["silver"]} ⚪')
            if it.get("rubin"): price_parts.append(f'{it["rubin"]} 💎')
            price = " ".join(price_parts) if price_parts else "Бесплатно"
            import json as _json
            item_json = _json.dumps(it, ensure_ascii=False).replace('"','&quot;')
            hp = it.get("health", it.get("hp", 0))
            dmg = it.get("damage", 0)
            acc = it.get("accuracy", 0)
            stun = it.get("stun", 0)
            block = it.get("block", 0)
            dodge = it.get("dodge", 0)
            armor = it.get("armor", 0)
            weight = it.get("weight", 20)
            stats_parts = []
            if hp: stats_parts.append(f"❤️{hp}")
            if dmg: stats_parts.append(f"⚔️{dmg}")
            if acc: stats_parts.append(f"🎯{acc}")
            if stun: stats_parts.append(f"💫{stun}")
            if block: stats_parts.append(f"🧱{block}")
            if dodge: stats_parts.append(f"💨{dodge}")
            if armor: stats_parts.append(f"🛡️{armor}")
            stats = " ".join(stats_parts) if stats_parts else "—"
            style_badge = f'<span style="display:inline-block;padding:2px 8px;border-radius:10px;background:#b58d3d;color:#1a1206;font-size:11px;font-weight:bold">Стиль: {it.get("style")}</span>' if it.get("style") else ""
            icon_html = f'<img src="/static/{it["image"]}" style="width:52px;height:52px;object-fit:cover;border-radius:8px">' if it.get("image") else it.get("icon","🗡️")
            lvl = int(it.get("level", 1) or 1)
            locked = lvl > int(l or 1)
            if locked:
                buy_btn = f'<button disabled style="padding:8px 14px;border-radius:8px;background:#555;color:#ccc;font-weight:900;opacity:.7">Нужен {lvl} ур.</button>'
            else:
                buy_btn = f'''
                <form method="POST" action="/shop/buy/{cat}/{it.get("id")}" style="margin:6px 0 0" onclick="event.stopPropagation()">
                  <button style="background:#ff9c00;color:#fff;font-weight:900;padding:8px 16px;border-radius:8px;border:2px solid #000;cursor:pointer">Купить</button>
                </form>'''
            if cat == "potion":
                cards += f'''
                <div class="shopminiblock" onclick="openItemModal(JSON.parse(this.getAttribute('data-item')))" data-item="{item_json}">
                  <span style="display:flex;align-items:center;gap:8px">{icon_html} <b>{it.get("name","товар")}</b> <span style="font-size:12px;opacity:.8">{it.get("desc","")}</span></span>
                  <span style="display:flex;align-items:center;gap:8px;white-space:nowrap"><b style="color:#ffd700">{price}</b> {buy_btn}</span>
                </div>'''
            else:
                cards += f'''
                <div class="shopblock" onclick="openItemModal(JSON.parse(this.getAttribute('data-item')))" data-item="{item_json}">
                  <div style="font-size:36px;min-width:52px;text-align:center">{icon_html}</div>
                  <div style="flex:1;text-align:left;min-width:0">
                    <div><b>{it.get("name","товар")}</b> <span>⭐ {it.get("level","?")}</span> {style_badge}</div>
                    <div style="font-size:13px;opacity:.85">{it.get("desc","")}</div>
                    <div style="font-size:12px;margin:4px 0">{stats} &nbsp; ⚖️ {weight}</div>
                    <div style="font-weight:bold;color:#ffd700">{price}</div>
                    {buy_btn}
                  </div>
                </div>'''
        cards += '</div>'
    all_styles = []
    for it in shop_data.get(cat, []):
        if it.get("location") and it.get("location") != cur_loc: continue
        st = it.get("style")
        if st and st not in all_styles:
            all_styles.append(st)
    order = ["Урон","Броня","Уворот","Элита"]
    all_styles = sorted(all_styles, key=lambda x: order.index(x) if x in order else 99)
    style_icons = {"Урон":"⚔️","Броня":"🛡️","Уворот":"💨","Элита":"⭐"}
    style_html = ""
    if all_styles:
        style_html = f'''<div style="display:flex;gap:6px;flex-wrap:wrap;justify-content:center;margin:10px 0">
          <a href="/shop/{cat}?sort={sort}&style=all" style="padding:7px 12px;background:{'#b58d3d' if style_filter=='all' else '#5a3e22'};color:#fff;border-radius:20px;text-decoration:none;font-size:13px;font-weight:bold">Все</a>'''
        for st in all_styles:
            icon = style_icons.get(st,"")
            active = '#b58d3d' if style_filter==st else '#5a3e22'
            style_html += f'''<a href="/shop/{cat}?sort={sort}&style={st}" style="padding:7px 12px;background:{active};color:#fff;border-radius:20px;text-decoration:none;font-size:13px;font-weight:bold">{icon} {st}</a>'''
        style_html += '</div>'
    sorts_html = f'''<div style="display:flex;gap:6px;flex-wrap:wrap;justify-content:center;margin:10px 0">
      <a href="/shop/{cat}?sort=none&style={style_filter}" style="padding:7px 10px;background:{'#ff9c00' if sort=='none' else '#5a3e22'};color:#fff;border-radius:8px;text-decoration:none;font-size:13px">Нет</a>
      <a href="/shop/{cat}?sort=damage&style={style_filter}" style="padding:7px 10px;background:{'#ff9c00' if sort=='damage' else '#5a3e22'};color:#fff;border-radius:8px;text-decoration:none;font-size:13px">⚔️ Урон</a>
      <a href="/shop/{cat}?sort=dodge&style={style_filter}" style="padding:7px 10px;background:{'#ff9c00' if sort=='dodge' else '#5a3e22'};color:#fff;border-radius:8px;text-decoration:none;font-size:13px">💨 Уворот</a>
      <a href="/shop/{cat}?sort=armor&style={style_filter}" style="padding:7px 10px;background:{'#ff9c00' if sort=='armor' else '#5a3e22'};color:#fff;border-radius:8px;text-decoration:none;font-size:13px">🛡️ Броня</a>
      <a href="/shop/{cat}?sort=price&style={style_filter}" style="padding:7px 10px;background:{'#ff9c00' if sort=='price' else '#5a3e22'};color:#fff;border-radius:8px;text-decoration:none;font-size:13px">🪙 Цена</a>
    </div>'''
    msg = request.args.get("msg","")
    msg_html = f'<p style="color:green;font-weight:bold">{msg}</p>' if msg else ""
    loc_name = LOCATIONS.get(cur_loc,{}).get("name",cur_loc)
    css = '''
    <style>
    .shopblock{display:flex;gap:12px;align-items:flex-start;background:linear-gradient(180deg,#16263e,#0b1424);border:2px solid #5a6778;box-shadow:inset 0 0 0 1.5px #b58d3d;border-radius:10px;padding:12px;margin-bottom:8px;color:#fceabb}
    .shopblock:hover{filter:brightness(1.15)}
    .shopminiblock{display:flex;justify-content:space-between;align-items:center;gap:8px;background:#0b1424;border:1px solid #5a6778;border-radius:8px;padding:8px 10px;margin-bottom:6px;color:#fceabb}
    .shop-list{max-width:480px;margin:0 auto}
    </style>
    '''
    return render_page(f'{css}<div class="wrap" style="padding:15px;text-align:center"><h2>{title}</h2><p style="font-size:13px;color:#666">📍 {loc_name} — только товар этой локации &nbsp; 💎 {r} 🪙 {g} ⚪ {s}</p>{msg_html}{style_html}{sorts_html}{cards}<a href="/shop" class="btn-orange">← К магазину</a></div>', True)

@app.route("/shop/buy/<cat>/<item_id>", methods=["POST"])
def shop_buy(cat, item_id):
    if "uid" not in session: return redirect("/")
    shop_data = load_json("shop")
    items = shop_data.get(cat, [])
    item = next((x for x in items if str(x.get("id")) == str(item_id)), None)
    if not item: return redirect(f"/shop/{cat}?msg=Товар не найден")
    cur_loc = session.get("current_loc","lager")
    if item.get("location") and item.get("location") != cur_loc:
        return redirect(f"/shop/{cat}?msg=Этот товар не продается в этой локации!")
    p = get_player(session["uid"]); l, h, r, g, s = vals(p)
    lvl = int(item.get("level", 1) or 1)
    if int(l or 1) < lvl:
        return redirect(f"/shop/{cat}?msg=Нужен {lvl} уровень!")
    need_g = int(item.get("gold") or 0); need_s = int(item.get("silver") or 0); need_r = int(item.get("rubin") or 0)
    if g < need_g or s < need_s or r < need_r:
        return redirect(f"/shop/{cat}?msg=Не хватает денег!")
    try:
        conn=get_db(); cur=conn.cursor()
        if DATABASE_URL: cur.execute("UPDATE players SET gold=gold-%s, silver=silver-%s, rubin=rubin-%s WHERE id=%s", (need_g, need_s, need_r, session["uid"]))
        else: cur.execute("UPDATE players SET gold=gold-?, silver=silver-?, rubin=rubin-? WHERE id=?", (need_g, need_s, need_r, session["uid"]))
        conn.commit(); cur.close(); conn.close()
        p2 = get_player(session["uid"])
        inv = get_inv(p2); eq = get_eq(p2)
        inv.append({"id": item.get("id"), "cat": cat})
        save_inv(session["uid"], inv, eq)
    except Exception as e: return redirect(f"/shop/{cat}?msg=Ошибка: {e}")
    return redirect(f"/shop/{cat}?msg=✅ Куплено: {item.get('name','')}")

@app.route("/hero")
def hero():
    if "uid" not in session: return redirect("/")
    p=get_player(session["uid"]); l,hr,r,g,s=vals(p)
    eq = get_eq(p); inv = get_inv(p)
    bonus = total_stats(p)
    nick = p.get("name","Воин") if isinstance(p,dict) or hasattr(p,'get') else "Воин"
    exp = int(p.get("exp",0)) if isinstance(p,dict) or hasattr(p,'get') else 0
    wins = int(p.get("wins",0)) if isinstance(p,dict) or hasattr(p,'get') else 0
    losses = int(p.get("losses",0)) if isinstance(p,dict) or hasattr(p,'get') else 0
    admin_tag = " 👑 ADMIN" if is_admin() else ""
    hp = l*10 + bonus.get("hp",0); exp_need = l*100
    dmg = l + bonus.get("damage",0); armor = l + bonus.get("armor",0); dodge = l + bonus.get("dodge",0)
    acc = l + bonus.get("accuracy",0) + bonus.get("acc",0); block = l + bonus.get("block",0); stun = bonus.get("stun",0)
    return render_page(f'''<div class="wrap" style="padding:15px">
    <h2 style="text-align:center">🧝 Герой {nick}{admin_tag}</h2>
    <p style="text-align:center">Уровень {l} / 21 | Опыт {exp} / {exp_need} | Победы {wins} / Поражения {losses}</p>
    <div style="background:#e8d5a3;color:#000;padding:15px;border-radius:10px;font-size:18px;line-height:2">
    <div style="display:flex;justify-content:space-between"><span>❤️ Жизнь:</span><span>❤️ {hp}</span></div>
<div style="display:flex;justify-content:space-between"><span>🗡️ Урон:</span><span>⚔️ {dmg} (+{bonus.get("damage",0)})</span></div>
<div style="display:flex;justify-content:space-between"><span>🎯 Точность:</span><span>🎯 {acc}</span></div>
<div style="display:flex;justify-content:space-between"><span>🛡️ Броня:</span><span>🛡️ {armor} (+{bonus.get("armor",0)})</span></div>
<div style="display:flex;justify-content:space-between"><span>💨 Уворот:</span><span>💨 {dodge} (+{bonus.get("dodge",0)})</span></div>
<div style="display:flex;justify-content:space-between"><span>💥 Оглушение:</span><span>💥 {stun}</span></div>
<div style="display:flex;justify-content:space-between"><span>🛡️ Блок:</span><span>🛡️ {block}</span></div>
    </div>
    <p style="text-align:center;color:#aaa;font-size:13px">Слава и Звания — скоро</p>
    <br><div style="text-align:center"><a href="/game"><button>⬅ Назад</button></a></div>
    <a href="/hero/equipment" style="display:block;background:linear-gradient(180deg,#ffb84d,#ff7a00);color:#fff;text-decoration:none;font-weight:900;font-size:20px;padding:16px;border-radius:12px;border:2px solid #000;text-align:center;margin:12px 0">🧥 СНАРЯЖЕНИЕ</a>
    </div>''')

SLOTS = [("weapon","🗡️","Оружие"),("shield","🛡️","Щиты"),("helmet","🪖","Шлемы"),("gloves","🧤","Перчатки"),("armor","🦺","Доспехи"),("boots","🥾","Обувь"),("amulet","🔮","Амулеты"),("ring","💍","Кольца"),("elixir","🧪","Эликсиры"),]

@app.route("/hero/equipment")
def hero_equipment():
    if "uid" not in session: return redirect("/")
    p = get_player(session["uid"]); inv = get_inv(p); eq = get_eq(p)
    counts = {s:0 for s,_,_ in SLOTS}
    for e in inv:
        iid = e.get("id") if isinstance(e, dict) else e
        it = find_item_by_id(iid)
        if it:
            sl = get_slot(it)
            if sl in counts: counts[sl] += 1
    rows = ""
    for slot, icon, name in SLOTS:
        worn = eq.get(slot); worn_it = find_item_by_id(worn) if worn else None
        worn_txt = f'<span style="color:#7aff8a">✅ {worn_it.get("name") if worn_it else ""}</span>' if worn_it else '<span style="color:#888">пусто</span>'
        cnt = counts[slot]
        rows += f'''<a href="/hero/equipment/{slot}" style="text-decoration:none"><div style="display:flex;align-items:center;gap:12px;background:linear-gradient(180deg,#2a4a6a,#162c46);border:2px solid #4a7ba6;border-radius:12px;padding:14px;margin-bottom:8px"><div style="width:48px;height:48px;background:rgba(0,0,0,.35);border:2px solid #e8c268;border-radius:10px;display:flex;align-items:center;justify-content:center;font-size:26px">{icon}</div><div style="flex:1;text-align:left"><div style="color:#fff;font-weight:900;font-size:17px">[{cnt}] {name}</div><div style="font-size:12px">{worn_txt}</div></div><div style="color:#e8c268;font-size:22px">›</div></div></a>'''
    return render_page(f'<div style="max-width:480px;margin:0 auto;min-height:100dvh;background:linear-gradient(180deg,#0a1e35,#122c4d);padding:12px"><div style="background:#0a1e35;border:2px solid #e8c268;border-radius:12px;padding:12px;text-align:center;color:#fff;font-weight:900;font-size:20px">🧥 СНАРЯЖЕНИЕ</div><div style="margin-top:12px">{rows}</div><a href="/hero" style="display:block;text-align:center;margin-top:10px;color:#f5e6b0;text-decoration:none">← К герою</a></div>', False)

@app.route("/hero/equipment/<slot>")
def hero_equipment_slot(slot):
    if "uid" not in session: return redirect("/")
    p = get_player(session["uid"]); inv = get_inv(p); eq = get_eq(p)
    slot_name = dict((s,n) for s,_,n in SLOTS).get(slot, slot)
    slot_icon = dict((s,i) for s,i,_ in SLOTS).get(slot, "📦")
    cards = ""; found = False
    for e in inv:
        iid = e.get("id") if isinstance(e, dict) else e
        it = find_item_by_id(iid)
        if not it or get_slot(it) != slot: continue
        found = True; is_worn = eq.get(slot) == str(iid)
        cards += f'''<div style="background:linear-gradient(#e8d6a8,#d9be85);border:2px solid {"#2ecc71" if is_worn else "#5a3e22"};border-radius:12px;padding:10px;text-align:center;color:#3d2817"><div style="font-size:36px">{it.get("icon","📦")}</div><div style="font-size:13px;font-weight:bold">{it.get("name")}</div><div style="font-size:11px">⚔️{it.get("damage",0)} 🛡️{it.get("armor",0)} 💨{it.get("dodge",0)}</div><form method="post" action="{"/unequip/"+slot if is_worn else f"/equip/{slot}/{iid}"}" style="margin-top:6px"><button style="width:100%;background:{"#555" if is_worn else "#2ecc71"};color:#fff;padding:8px;border:0;border-radius:8px;font-weight:bold">{"Снять" if is_worn else "Надеть"}</button></form></div>'''
    if not found:
        cards = '<div style="background:#fdf6c8;padding:20px;border-radius:12px;text-align:center;color:#333">Тут пусто.<br>Купи вещь в магазине 🛒</div>'
    else:
        cards = f'<div style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:8px">{cards}</div>'
    return render_page(f'<div style="max-width:480px;margin:0 auto;padding:12px;min-height:100dvh;background:linear-gradient(180deg,#0a1e35,#122c4d)"><h2 style="color:#fff;text-align:center">{slot_icon} {slot_name}</h2>{cards}<a href="/hero/equipment" style="display:block;text-align:center;margin-top:14px;color:#f5e6b0;text-decoration:none">← Снаряжение</a></div>', False)

@app.route("/equip/<cat>/<item_id>", methods=["POST"])
def equip(cat, item_id):
    if "uid" not in session: return redirect("/")
    p = get_player(session["uid"]); inv = get_inv(p); eq = get_eq(p)
    eq[cat] = str(item_id); save_inv(session["uid"], inv, eq)
    return redirect(f"/hero/equipment/{cat}")

@app.route("/unequip/<cat>", methods=["POST"])
def unequip(cat):
    if "uid" not in session: return redirect("/")
    p = get_player(session["uid"]); inv = get_inv(p); eq = get_eq(p)
    eq.pop(cat, None); save_inv(session["uid"], inv, eq)
    return redirect(f"/hero/equipment/{cat}")

@app.route("/player/<int:pid>")
def player_view(pid):
    if "uid" not in session: return redirect("/")
    p = get_player(pid)
    if not p: return "Игрок не найден <a href='/online'>Назад</a>"
    nick = p.get("name","Воин") if isinstance(p,dict) else p[1]
    lg = p.get("login") if isinstance(p,dict) else p[2]
    gold = p.get("gold") if isinstance(p,dict) else p[4]
    silver = p.get("silver") if isinstance(p,dict) else p[5]
    rubin = p.get("rubin") if isinstance(p,dict) else p[6]
    exp = p.get("exp") if isinstance(p,dict) else p[7]
    lvl = p.get("level") if isinstance(p,dict) else p[8]
    hp = p.get("hp") if isinstance(p,dict) else p[9]
    wins = p.get("wins") if isinstance(p,dict) else p[10]
    losses = p.get("losses") if isinstance(p,dict) else p[11]
    is_me = (pid == session["uid"]); admin_tag = " 👑 АДМИН" if lg == ADMIN_LOGIN else ""
    return render_page(f'<div class="wrap" style="padding:15px;text-align:center"><h2>👤 {nick}{admin_tag}</h2><p style="color:#666">@{lg} {"(Это ты!)" if is_me else ""}</p><img src="/static/barbarian_game_size.png" style="height:180px"><div style="background:#fdf6c8;border:2px solid #8a6a3d;border-radius:10px;padding:14px;margin:10px;text-align:left"><b>Уровень:</b> {lvl} / 21<br><b>HP:</b> {hp}<br><b>Опыт:</b> {exp}<br><b>Побед:</b> {wins} | <b>Поражений:</b> {losses}<br><b>Золото:</b> {gold}🪙 {silver}⚪ {rubin}💎</div><a href="/online" class="btn-orange">← К игрокам</a><a href="/game" class="btn-orange">← На главную</a></div>', True)

def _player_card(p, rank=None):
    pid = p["id"] if isinstance(p,dict) else p[0]
    nm = p["name"] if isinstance(p,dict) else p[1]
    lg = p["login"] if isinstance(p,dict) else p[2]
    gold = p["gold"] if isinstance(p,dict) else p[4]
    silver = p["silver"] if isinstance(p,dict) else p[5]
    rubin = p["rubin"] if isinstance(p,dict) else p[6]
    exp = p["exp"] if isinstance(p,dict) else p[7]
    lvl = p["level"] if isinstance(p,dict) else p[8]
    wins = p["wins"] if isinstance(p,dict) else p[10]
    losses = p["losses"] if isinstance(p,dict) else p[11]
    me = " (ТЫ)" if pid == session.get("uid") else ""
    crown = " 👑" if lg == ADMIN_LOGIN else ""
    rank_html = f"<b style='font-size:20px'>#{rank}</b>" if rank else "<span>🟢</span>"
    return f'<a href="/player/{pid}" class="player-card">{rank_html}<img src="/static/barbarian_game_size.png"><div style="flex:1;text-align:left"><b>{nm}{crown}{me}</b><br><small>@{lg} • ⭐ {lvl} ур. • 🏆 {wins} поб. • 💀 {losses} пор.</small><br><small>💎 {rubin} 🪙 {silver} 🟡 {gold} • XP {exp}</small></div><span style="font-size:22px">➔</span></a>'

@app.route("/top")
def top():
    if "uid" not in session: return redirect("/")
    try:
        conn=get_db(); cur=conn.cursor()
        cur.execute("SELECT * FROM players ORDER BY wins DESC, level DESC LIMIT 50")
        rows=cur.fetchall(); cur.close(); conn.close()
    except: rows=[]
    items="".join([_player_card(r, i+1) for i,r in enumerate(rows)])
    if not items: items='<p style="text-align:center">Пока пусто — стань первым!</p>'
    return render_page(f'<div class="wrap" style="padding:15px"><h2 style="text-align:center">🏆 Топ игроков</h2><p style="text-align:center;font-size:13px;color:#666">Нажми на игрока, чтобы посмотреть его профиль</p>{items}<a href="/game" class="btn-orange">← На главную</a></div>', True)

@app.route("/online")
def online():
    if "uid" not in session: return redirect("/")
    try:
        conn=get_db(); cur=conn.cursor()
        cur.execute("SELECT * FROM players ORDER BY level DESC, wins DESC")
        rows=cur.fetchall(); cur.close(); conn.close()
    except: rows=[]
    items="".join([_player_card(r) for r in rows])
    if not items: items='<p style="text-align:center">Пока никого нет</p>'
    return render_page(f'<div class="wrap" style="padding:15px"><h2 style="text-align:center">🟢 Онлайн — {len(rows)} игроков</h2><p style="text-align:center;font-size:13px;color:#666">Все зарегистрированные игроки. Нажми на игрока — увидишь его профиль</p>{items}<a href="/game" class="btn-orange">← На главную</a></div>', True)

@app.route("/clan")
def clan():
    if "uid" not in session: return redirect("/")
    return render_page('<div class="wrap" style="padding:15px;text-align:center"><h2>🛡️ Клан</h2><div style="background:#fdf6c8;border:2px solid #8a6a3d;border-radius:10px;padding:20px">Тут скоро будут кланы!<br><br>Создай свой клан и зови друзей.</div><a href="/game" class="btn-orange">← На главную</a></div>', True)

@app.route("/alliance")
def alliance():
    if "uid" not in session: return redirect("/")
    return render_page('<div class="wrap" style="padding:15px;text-align:center"><h2>🤝 Альянс</h2><div style="background:#fdf6c8;border:2px solid #8a6a3d;border-radius:10px;padding:20px">Альянсы скоро появятся!</div><a href="/game" class="btn-orange">← На главную</a></div>', True)

@app.route("/bank", methods=["GET","POST"])
def bank():
    if "uid" not in session: return redirect("/")
    p=get_player(session["uid"]); l,hr,r,g,s=vals(p)
    if request.method=="POST":
        try: amount=int(request.form.get("amount",0))
        except: amount=0
        action=request.form.get("action")
        if amount>0:
            conn=get_db(); cur=conn.cursor()
            if action=="exchange" and r>=amount:
                q = "UPDATE players SET rubin=rubin-%s, gold=gold+%s WHERE id=%s" if DATABASE_URL else "UPDATE players SET rubin=rubin-?, gold=gold+? WHERE id=?"
                cur.execute(q,(amount, amount*500, session["uid"])); conn.commit()
            cur.close(); conn.close()
            return redirect("/bank")
    return render_page(f'''<div class="wrap" style="padding:15px;text-align:center">
    <h2>🏦 Банк</h2><p style="font-size:18px">💎 Кристаллов: {r} | 🪙 Золота: {g}</p><hr>
    <h3>💎 Купить кристаллы</h3><p>100 💎 — 500 ₸</p><p>550 💎 — 2500 ₸</p><p>1200 💎 — 5000 ₸</p><p>3000 💎 — 10000 ₸</p>
    <p style="color:#ffd700">Переведи на Kaspi и напиши админу свой ник!<br>Админ выдаст кристаллы вручную.</p><hr>
    <h3>🔄 Обмен кристаллов на золото</h3><p>Курс: 1 💎 = 500 🪙</p>
    <form method="post"><input name="amount" type="number" placeholder="Сколько кристаллов" style="padding:10px;width:70%"><br><br><button name="action" value="exchange" style="padding:10px 20px">Обменять на золото</button></form>
    <br><a href="/game"><button>⬅ Назад</button></a></div>''')

@app.route("/pvp")
def pvp():
    uid = session.get("uid") or request.cookies.get("uid") or request.args.get("uid")
    if not uid:
        return redirect("/")
    r = get_player(uid)
    if not r:
        return redirect("/")
    try:
        return render_template("arena.html", open_duels=[], active_count=0, tourney_count=0, clan_count=0, p=r)
    except:
        return render_page('<div class="wrap" style="padding:15px;text-align:center"><h2>⚔️ PVP Арена</h2><div style="background:#fdf6c8;border-radius:10px;padding:20px">Арена скоро откроется!</div><a href="/game" class="btn-orange">← На главную</a></div>')

# ===== КВЕСТЫ — ФИКС: кнопки Взять / Забрать прямо в списке, без обязательного открытия детали =====
from quests.quests import QUESTS_DEFS
def get_quest_state():
    if "quests_state" not in session:
        session["quests_state"] = {}
    return session["quests_state"]

@app.route("/quests")
def quests():
    if "uid" not in session: return redirect("/")
    conn=get_db(); cur=conn.cursor()
    if DATABASE_URL: cur.execute("SELECT wins, level FROM players WHERE id=%s",(session["uid"],))
    else: cur.execute("SELECT wins, level FROM players WHERE id=?",(session["uid"],))
    row = cur.fetchone(); cur.close(); conn.close()
    wins = 0; lvl = 1
    if row:
        wins = int(row["wins"] if isinstance(row,dict) else row[0] or 0)
        lvl = int(row["level"] if isinstance(row,dict) else row[1] or 1)
    state = get_quest_state()
    now = int(time.time())
    active=[]; avail=[]; done=[]
    quests_data=[]
    for q in QUESTS_DEFS:
        if q.get("min_level", 0) > lvl: continue
        if q.get("max_level", 0) and lvl > q.get("max_level"): continue
        qid = str(q["id"])
        st = state.get(qid, "available")
        if st == "claimed":
            claimed_at = int(state.get(qid+"_at", 0))
            if q.get("cooldown_hours",0) > 0 and now - claimed_at >= q["cooldown_hours"]*3600:
                st = "available"; state[qid]="available"
            else: continue
        if st == "refused":
            if now - int(state.get(qid+"_refuse",0)) < 3600: continue
            else: st = "available"; state[qid]="available"
        total = wins if q.get("type","wins")=="wins" else lvl
        if qid+"_start" not in state and st in ("active","done"):
            state[qid+"_start"] = total
        start = int(state.get(qid+"_start", total))
        have = max(0, total - start)
        if st=="active" and have>=q["need"]:
            st="done"; state[qid]="done"
        reward_txt = ""
        if q.get("gold"): reward_txt += f'{q["gold"]} золота '
        if q.get("silver"): reward_txt += f'{q["silver"]} серебра '
        if q.get("rubin"): reward_txt += f'{q["rubin"]}💎 '
        if q.get("exp"): reward_txt += f'{q["exp"]} опыта '
        reward_txt = reward_txt.strip() or "припас"
        qq = dict(q)
        qq["have"]=have; qq["tab"]=st; qq["reward"]=reward_txt; qq["desc"]=q["desc"]; qq["img"]="/static/img/location/lager.jpg"
        quests_data.append(qq)
        if st=="available": avail.append(qq)
        elif st=="active": active.append(qq)
        elif st=="done": done.append(qq)
    session["quests_state"]=state
    session.modified=True
    def item(q):
        # ФИКС: кнопки сразу в списке
        if q["tab"] == "available":
            btn = f'''<form method="post" action="/quest/answer" style="margin-left:auto" onclick="event.stopPropagation()"><input type="hidden" name="quest_id" value="{q["id"]}"><button name="answer" value="yes" style="background:#2e7d32;color:#fff;border:0;padding:6px 12px;border-radius:8px;font-weight:900">✓ Взять</button></form>'''
        elif q["tab"] == "done":
            btn = f'''<form method="post" action="/quest/complete/{q["id"]}" style="margin-left:auto" onclick="event.stopPropagation()"><button style="background:#2e7d32;color:#fff;border:0;padding:6px 12px;border-radius:8px;font-weight:900">🎁 Забрать</button></form>'''
        else:
            btn = f'''<span style="margin-left:auto;font-size:12px">{q["have"]}/{q["need"]}</span>'''
        return f'''<div class="q-item" onclick="openQuest({q["id"]})"><span class="q-icon">{q["icon"]}</span><span>{q["title"]}</span><span style="margin-left:auto;font-size:12px;color:#8a6a3d">{q["loc"]}</span>{btn}</div>'''
    def detail(q):
        left = max(0, q["need"]-q["have"])
        btns = ""
        if q["tab"]=="available":
            btns = f'''<form method="post" action="/quest/answer" style="display:flex;gap:16px;justify-content:center;margin-top:14px"><input type="hidden" name="quest_id" value="{q["id"]}"><button name="answer" value="yes" style="width:60px;height:60px;border-radius:50%;background:#2e7d32;border:3px solid #1b4d1f;color:#fff;font-size:28px;cursor:pointer">✓</button><button name="answer" value="no" style="width:60px;height:60px;border-radius:50%;background:#c92a2a;border:3px solid #7a1a1a;color:#fff;font-size:28px;cursor:pointer">✕</button></form>'''
        elif q["tab"]=="active":
            btns = f'''<div style="text-align:center;margin-top:12px;font-weight:900;color:#5a3e22">Вам осталось {left} побед.</div>'''
        else:
            btns = f'''<form method="post" action="/quest/complete/{q["id"]}" style="text-align:center;margin-top:12px"><button style="background:#2e7d32;color:#fff;border:none;padding:12px 24px;border-radius:10px;font-weight:900;cursor:pointer">Забрать награду: {q["reward"]} 🎁</button></form>'''
        return f'''<div id="qdet-{q["id"]}" class="q-detail" style="display:none"><div style="background:url('{q["img"]}') center/cover;height:170px;border-radius:10px;border:3px solid #5a3e22"></div><div style="text-align:center;background:#e8d9a8;margin:-18px 20px 0;padding:6px;border-radius:8px;font-weight:900;position:relative">{q["loc"]}</div><h3 style="text-align:center;margin:14px 0 6px">{q["title"]}</h3><p style="font-size:14px;line-height:1.5;color:#3a2a10;text-align:center">{q["desc"]}</p><div style="text-align:center;font-size:13px;font-weight:700;color:#ff8c00">🎁 Награда: {q["reward"]}</div>{btns}<button onclick="closeQuest()" style="display:block;margin:14px auto;background:#ff9c00;border:none;padding:10px 24px;border-radius:8px;font-weight:900">← Назад к списку</button></div>'''
    html = f'''
    <style>
      .q-wrap{{background:#e8d9a8;color:#000;border-radius:12px;padding:12px;min-height:70vh}}
      .q-tabs{{display:flex;gap:0;background:#d9c68f;border-radius:8px;overflow:hidden;font-size:13px;font-weight:700}}
      .q-tab{{flex:1;padding:10px 4px;text-align:center;cursor:pointer;border-bottom:3px solid transparent}}
      .q-tab.on{{background:#fff3cd;border-bottom:3px solid #ff9c00}}
      .q-item{{display:flex;align-items:center;gap:10px;padding:10px;border-bottom:1px solid #c9a45c;cursor:pointer;font-weight:700}}
      .q-icon{{width:36px;height:36px;background:#fdf6c8;border:2px solid #8a6a3d;border-radius:6px;display:flex;align-items:center;justify-content:center;font-size:20px}}
    </style>
    <div class="wrap" style="padding:10px"><div class="q-wrap">
      <h2 style="text-align:center;margin:4px">Задания</h2>
      <div class="q-tabs">
        <div class="q-tab on" onclick="showTab('active',this)">Активные {len(active)}</div>
        <div class="q-tab" onclick="showTab('available',this)">Доступные {len(avail)}</div>
        <div class="q-tab" onclick="showTab('done',this)">Завершённые {len(done)}</div>
      </div>
      <div id="list-active">{''.join([item(q) for q in active]) or '<div style="text-align:center;padding:20px;color:#8a6a3d">Нет активных</div>'}</div>
      <div id="list-available" style="display:none">{''.join([item(q) for q in avail]) or '<div style="text-align:center;padding:20px;color:#8a6a3d">Нет доступных</div>'}</div>
      <div id="list-done" style="display:none">{''.join([item(q) for q in done]) or '<div style="text-align:center;padding:20px;color:#8a6a3d">Нет завершённых</div>'}</div>
      <div id="details">{''.join([detail(q) for q in quests_data])}</div>
      <a href="/game" style="display:block;text-align:center;margin-top:14px;background:#ff9c00;color:#000;padding:12px;border-radius:8px;font-weight:900;text-decoration:none">Закрыть</a>
    </div></div>
    <script>
    function showTab(n,el){{ document.querySelectorAll('.q-tab').forEach(t=>t.classList.remove('on')); el.classList.add('on'); ['active','available','done'].forEach(k=>{{ document.getElementById('list-'+k).style.display = (k==n?'block':'none'); }}); document.querySelectorAll('.q-detail').forEach(d=>d.style.display='none'); }}
    function openQuest(id){{ ['active','available','done'].forEach(k=>document.getElementById('list-'+k).style.display='none'); document.querySelectorAll('.q-detail').forEach(d=>d.style.display='none'); document.getElementById('qdet-'+id).style.display='block'; window.scrollTo(0,0); }}
    function closeQuest(){{ document.querySelectorAll('.q-detail').forEach(d=>d.style.display='none'); document.getElementById('list-active').style.display='block'; }}
    </script>'''
    return render_page(html, True)

@app.route("/quest/answer", methods=["POST"])
def quest_answer():
    if "uid" not in session: return redirect("/")
    qid = str(request.form.get("quest_id"))
    ans = request.form.get("answer")
    state = get_quest_state()
    if ans=="yes":
        state[qid]="active"
        qdef = next((x for x in QUESTS_DEFS if str(x["id"])==qid), None)
        conn=get_db(); cur=conn.cursor()
        if DATABASE_URL: cur.execute("SELECT wins, level FROM players WHERE id=%s",(session["uid"],))
        else: cur.execute("SELECT wins, level FROM players WHERE id=?",(session["uid"],))
        r = cur.fetchone(); cur.close(); conn.close()
        if r:
            w = int(r["wins"] if isinstance(r,dict) else r[0] or 0)
            lv = int(r["level"] if isinstance(r,dict) else r[1] or 1)
            state[qid+"_start"] = w if (qdef and qdef.get("type","wins")=="wins") else lv
    else:
        state[qid]="refused"; state[qid+"_refuse"]=int(time.time())
    session["quests_state"]=state; session.modified=True
    return redirect("/quests")

@app.route("/quest/complete/<int:quest_id>", methods=["POST"])
def quest_complete(quest_id):
    if "uid" not in session: return redirect("/")
    q = next((x for x in QUESTS_DEFS if x["id"]==quest_id), None)
    if not q: return redirect("/quests")
    conn=get_db(); cur=conn.cursor()
    if DATABASE_URL: cur.execute("UPDATE players SET gold=gold+%s, silver=silver+%s, rubin=rubin+%s, exp=exp+%s WHERE id=%s",(q.get("gold",0), q.get("silver",0), q.get("rubin",0), q.get("exp",0), session["uid"]))
    else: cur.execute("UPDATE players SET gold=gold+?, silver=silver+?, rubin=rubin+?, exp=exp+? WHERE id=?",(q.get("gold",0), q.get("silver",0), q.get("rubin",0), q.get("exp",0), session["uid"]))
    conn.commit(); cur.close(); conn.close()
    state = get_quest_state()
    state[str(quest_id)]="claimed"; state[str(quest_id)+"_at"]=int(time.time())
    session["quests_state"]=state; session.modified=True
    return redirect("/quests")

# ===== АДМИНКА — МЕНЮ КАК ТЫ ПРОСИЛ: Админка / Вещи / Игроки / Монстры =====
@app.route("/admin", methods=["GET","POST"])
def admin():
    if "uid" not in session: return redirect("/")
    if not is_admin(): return "⛔ Нет доступа! Только для админа. <a href='/game'>На главную</a>"
    msg = ""
    if request.method == "POST":
        action = request.form.get("action")
        conn=get_db(); cur=conn.cursor()
        try:
            if action == "give":
                target_login = request.form.get("target_login","").strip()
                add_gold = int(request.form.get("add_gold") or 0); add_silver = int(request.form.get("add_silver") or 0); add_rubin = int(request.form.get("add_rubin") or 0); add_exp = int(request.form.get("add_exp") or 0); add_level = int(request.form.get("add_level") or 0); set_level = int(request.form.get("set_level") or 0)
                if DATABASE_URL: cur.execute("SELECT id, level, exp FROM players WHERE login=%s",(target_login,))
                else: cur.execute("SELECT id, level, exp FROM players WHERE login=?",(target_login,))
                row = cur.fetchone()
                if row:
                    tid = row["id"] if isinstance(row,dict) else row[0]
                    cur_lvl = int(row["level"] if isinstance(row,dict) else row[1] or 1); cur_exp = int(row["exp"] if isinstance(row,dict) else row[2] or 0)
                    new_lvl = cur_lvl
                    if set_level > 0: new_lvl = set_level
                    elif add_level != 0: new_lvl = cur_lvl + add_level
                    if new_lvl > MAX_LVL: new_lvl = MAX_LVL
                    if new_lvl < 1: new_lvl = 1
                    if set_level > 0 or add_level != 0:
                        new_exp = XP_TABLE[new_lvl] + add_exp; new_lvl = get_lvl_by_xp(new_exp)
                        if new_lvl > MAX_LVL: new_lvl = MAX_LVL
                    else:
                        new_exp = cur_exp + add_exp; new_lvl = get_lvl_by_xp(new_exp)
                        if new_lvl > MAX_LVL: new_lvl = MAX_LVL
                        if new_exp > XP_TABLE[MAX_LVL]: new_exp = XP_TABLE[MAX_LVL]
                    if DATABASE_URL: cur.execute("UPDATE players SET gold=gold+%s, silver=silver+%s, rubin=rubin+%s, exp=%s, level=%s WHERE id=%s",(add_gold,add_silver,add_rubin,new_exp,new_lvl,tid))
                    else: cur.execute("UPDATE players SET gold=gold+?, silver=silver+?, rubin=rubin+?, exp=?, level=? WHERE id=?",(add_gold,add_silver,add_rubin,new_exp,new_lvl,tid))
                    conn.commit(); msg = f"✅ Выдано {target_login}: +{add_gold}🪙 +{add_silver}⚪ +{add_rubin}💎 +{add_exp} XP | Уровень теперь: {new_lvl} (было {cur_lvl})"
                else: msg = "❌ Игрок не найден"
            elif action == "edit_player":
                pid = int(request.form.get("pid")); lvl = int(request.form.get("level") or 1)
                if lvl > MAX_LVL: lvl = MAX_LVL
                if lvl < 1: lvl = 1
                exp = int(request.form.get("exp") or 0)
                if exp > XP_TABLE[MAX_LVL]: exp = XP_TABLE[MAX_LVL]
                gold = int(request.form.get("gold") or 0); silver = int(request.form.get("silver") or 0); rubin = int(request.form.get("rubin") or 0); hp = int(request.form.get("hp") or 20); wins = int(request.form.get("wins") or 0)
                if DATABASE_URL: cur.execute("UPDATE players SET level=%s, exp=%s, gold=%s, silver=%s, rubin=%s, hp=%s, wins=%s WHERE id=%s",(lvl,exp,gold,silver,rubin,hp,wins,pid))
                else: cur.execute("UPDATE players SET level=?, exp=?, gold=?, silver=?, rubin=?, hp=?, wins=? WHERE id=?",(lvl,exp,gold,silver,rubin,hp,wins,pid))
                conn.commit(); msg = "✅ Игрок обновлён!"
            elif action == "edit_monster":
                key = request.form.get("mkey"); monsters = get_monsters()
                if key in monsters:
                    m = monsters[key]; m["hp"] = int(request.form.get("m_hp") or m["hp"]); m["gold"] = int(request.form.get("m_gold") or 0); m["silver"] = int(request.form.get("m_silver") or 0); m["rubin"] = int(request.form.get("m_rubin") or 0); m["dmg"] = [int(request.form.get("m_dmg_min") or 2), int(request.form.get("m_dmg_max") or 4)]
                    save_monster(key, m); msg = f"✅ Монстр {m['name']} обновлён!"
            elif action == "add_monster":
                key = request.form.get("m_key","").strip().lower().replace(" ","_"); monsters = get_monsters()
                if key and key not in monsters:
                    new_m = {"name": request.form.get("m_name","Новый монстр"), "img": request.form.get("m_img","ancient_warrior.png"), "hp": int(request.form.get("m_hp") or 50), "dmg": [int(request.form.get("m_dmg_min") or 2), int(request.form.get("m_dmg_max") or 5)], "gold": int(request.form.get("m_gold") or 2), "silver": int(request.form.get("m_silver") or 10), "rubin": int(request.form.get("m_rubin") or 0), "location": request.form.get("m_location","promysel")}
                    save_monster(key, new_m); msg = f"✅ Монстр {new_m['name']} добавлен"
                else: msg = "❌ Такой ключ уже есть или пустой"
            elif action == "delete_monster":
                key = request.form.get("mkey"); delete_monster(key); msg = f"✅ Монстр {key} удалён"
            elif action == "move_monster":
                key = request.form.get("mkey"); monsters = get_monsters()
                if key in monsters:
                    monsters[key]["location"] = request.form.get("new_location","promysel"); save_monster(key, monsters[key]); msg = f"✅ {monsters[key]['name']} перемещён"
        except Exception as e: msg = f"❌ Ошибка: {e}"
        cur.close(); conn.close()
    conn=get_db(); cur=conn.cursor()
    cur.execute("SELECT * FROM players ORDER BY id"); players = cur.fetchall(); cur.close(); conn.close()
    monsters = get_monsters()
    loc_options = "".join([f'<option value="{k}">{v["name"]}</option>' for k,v in LOCATIONS.items()])
    players_html = ""
    for p in players:
        pid = p["id"] if isinstance(p,dict) else p[0]; nm = p["name"] if isinstance(p,dict) else p[1]; lg = p["login"] if isinstance(p,dict) else p[2]; gold = p["gold"] if isinstance(p,dict) else p[4]; silver = p["silver"] if isinstance(p,dict) else p[5]; rubin = p["rubin"] if isinstance(p,dict) else p[6]; exp = p["exp"] if isinstance(p,dict) else p[7]; lvl = p["level"] if isinstance(p,dict) else p[8]; hp = p["hp"] if isinstance(p,dict) else p[9]; wins = p["wins"] if isinstance(p,dict) else p[10]
        players_html += f"""<form method="post" style="background:#fdf6c8;border:2px solid #8a6a3d;border-radius:10px;padding:12px;margin:10px 0"><b>{nm} (@{lg}) — ID {pid}</b><br><input type="hidden" name="action" value="edit_player"><input type="hidden" name="pid" value="{pid}">Уровень (1-21): <input name="level" type="number" value="{lvl}" min="1" max="21">Опыт: <input name="exp" type="number" value="{exp}">Золото 🪙: <input name="gold" type="number" value="{gold}">Серебро ⚪: <input name="silver" type="number" value="{silver}">Рубины 💎: <input name="rubin" type="number" value="{rubin}">HP ❤️: <input name="hp" type="number" value="{hp}">Побед 🏆: <input name="wins" type="number" value="{wins}"><button class="btn-orange" style="margin:5px auto">💾 Сохранить игрока</button></form>"""
    monsters_html = ""
    for key,m in monsters.items():
        loc_sel = "".join([
            '<option value="{}"{}>{}</option>'.format(k, ' selected' if m.get('location','promysel') == k else '', v['name'])
            for k,v in LOCATIONS.items()
        ])
        monsters_html += f"""<form method="post" style="background:#fff3cd;border:2px solid #c9a45c;border-radius:10px;padding:12px;margin:10px 0"><b>👹 {m['name']} ({key}) — 📍 {LOCATIONS.get(m.get('location','promysel'),dict()).get('name','?')}</b><br><input type="hidden" name="action" value="edit_monster"><input type="hidden" name="mkey" value="{key}">HP монстра: <input name="m_hp" type="number" value="{m['hp']}">Награда Золото 🪙: <input name="m_gold" type="number" value="{m['gold']}">Награда Серебро ⚪: <input name="m_silver" type="number" value="{m['silver']}">Награда Рубины 💎: <input name="m_rubin" type="number" value="{m['rubin']}">Урон мин: <input name="m_dmg_min" type="number" value="{m['dmg'][0]}">Урон макс: <input name="m_dmg_max" type="number" value="{m['dmg'][1]}"><button class="btn-orange" style="margin:5px auto">💾 Сохранить монстра</button></form>
        <form method="post" style="background:#e8f5ff;border:2px solid #4a7ba6;border-radius:10px;padding:10px;margin:-5px 0 10px"><input type="hidden" name="action" value="move_monster"><input type="hidden" name="mkey" value="{key}">Переместить в: <select name="new_location">{loc_sel}</select><button class="btn-orange" style="margin:5px auto">📍 Переместить</button></form>
        <form method="post" onsubmit="return confirm('Удалить монстра?')" style="margin:-5px 0 10px"><input type="hidden" name="action" value="delete_monster"><input type="hidden" name="mkey" value="{key}"><button style="width:100%;padding:8px;background:#c92a2a;color:#fff;border:0;border-radius:8px;font-weight:bold">🗑️ Удалить монстра</button></form>"""
    html = f'''
    <div class="wrap" style="padding:15px">
      <h2 style="text-align:center">👑 АДМИН ПАНЕЛЬ</h2>
      <p style="text-align:center;color:green;font-weight:bold">{msg}</p>
      <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:12px">
        <a href="/admin" style="flex:1;background:#111;color:#ffd700;text-align:center;padding:12px;text-decoration:none;font-weight:900;border-radius:8px;border:2px solid #ffd700">👑 Админка</a>
        <a href="/admin/items" style="flex:1;background:#111;color:#ffd700;text-align:center;padding:12px;text-decoration:none;font-weight:900;border-radius:8px;border:2px solid #ffd700">🛒 Вещи</a>
        <a href="/admin/players" style="flex:1;background:#111;color:#fff;text-align:center;padding:12px;text-decoration:none;font-weight:900;border-radius:8px;border:2px solid #fff">👥 Игроки</a>
        <a href="/admin/monsters" style="flex:1;background:#111;color:#ff9c9c;text-align:center;padding:12px;text-decoration:none;font-weight:900;border-radius:8px;border:2px solid #ff9c9c">👹 Монстры</a>
      </div>
      <h3>🎁 Быстрая выдача + УРОВНИ</h3>
      <form method="post" style="background:#e8ffd6;border:2px solid green;border-radius:10px;padding:12px">
        <input type="hidden" name="action" value="give">Логин игрока: <input name="target_login" placeholder="например: warrior123" required>
        + Золото 🪙: <input name="add_gold" type="number" value="0">+ Серебро ⚪: <input name="add_silver" type="number" value="0">+ Рубины 💎: <input name="add_rubin" type="number" value="0">+ Опыт XP: <input name="add_exp" type="number" value="0">
        <div style="background:#fff3cd;border:2px solid #c9a45c;border-radius:8px;padding:10px;margin:8px 0"><b>⭐ ВЫДАЧА УРОВНЕЙ:</b><br>+ Добавить уровней: <input name="add_level" type="number" value="0" placeholder="например: +3">Поставить точный уровень (1-21): <input name="set_level" type="number" value="0" min="0" max="21" placeholder="0 = не менять"></div>
        <button class="btn-orange">🎁 ВЫДАТЬ</button>
      </form>
      <h3>👹 Добавить монстра в локацию</h3>
      <form method="post" style="background:#fff3cd;border:2px solid #c9a45c;border-radius:10px;padding:12px">
        <input type="hidden" name="action" value="add_monster">Ключ (англ, без пробелов): <input name="m_key" placeholder="naprimer: volk" required>Имя: <input name="m_name" placeholder="Волк" required>Картинка: <input name="m_img" value="ancient_warrior.png">HP: <input name="m_hp" type="number" value="50">Урон мин: <input name="m_dmg_min" type="number" value="2">Урон макс: <input name="m_dmg_max" type="number" value="5">Золото: <input name="m_gold" type="number" value="2">Серебро: <input name="m_silver" type="number" value="10">Рубины: <input name="m_rubin" type="number" value="0">Локация: <select name="m_location">{loc_options}</select><button class="btn-orange">➕ СОЗДАТЬ МОНСТРА</button>
      </form>
      <h3>👹 Монстры по локациям</h3>{monsters_html}
      <h3>👥 Все игроки</h3>{players_html}
      <a href="/game" class="btn-orange">← На главную</a>
    </div>'''
    return render_page(html, False)

def calc_battle_turn(attacker, defender, hit_zone):
    hit_chance = 75 + (attacker.get("Toch", 10) - defender.get("Uvorot", 10)) * 2
    hit_chance = max(10, min(95, hit_chance))
    if random.randint(1, 100) > hit_chance:
        return {"result": "uvorot", "dmg": 0, "text": "Уворот! Промах"}
    blocked = random.randint(1, 100) <= defender.get("Block", 5)
    dmg = max(1, attacker.get("Uron", 10) - defender.get("Bron", 0))
    dmg = int(dmg * random.uniform(0.85, 1.15))
    if blocked:
        dmg = max(1, dmg // 2)
    stunned = random.randint(1, 100) <= attacker.get("Glush", 5)
    is_super = False
    seq = attacker.get("_seq", [])
    seq.append(hit_zone)
    seq = seq[-3:]
    attacker["_seq"] = seq
    if seq == [1, 2, 1]:
        dmg *= 2
        is_super = True
        attacker["_seq"] = []
    return {"result": "block" if blocked else "hit", "dmg": dmg, "stunned": stunned, "super": is_super, "text": f"Суперудар! {dmg}" if is_super else f"Урон {dmg}"}

@app.route("/battle")
def battle_page():
    try:
        return render_template("battle.html")
    except:
        return redirect("/promysel")

@app.route("/api/battle_hit", methods=["POST"])
def battle_hit():
    d = request.get_json() or {}
    try:
        p = get_player(session["uid"])
    except Exception:
        p = {}
    try:
        st = total_stats(p)
    except Exception:
        st = {}
    attacker = {
        "Toch": 10 + int(st.get("accuracy", 0)),
        "Block": 5 + int(st.get("block", 0)),
        "Uron": 10 + int(st.get("damage", 0)),
        "Bron": int(st.get("armor", 0)),
        "Glush": 5 + int(st.get("stun", 0)),
        "Uvorot": 10 + int(st.get("dodge", 0)),
        "_seq": d.get("seq", [])
    }
    defender = {"Toch": 12, "Block": 8, "Uron": 18, "Bron": 4, "Glush": 5, "Uvorot": 10}
    res = calc_battle_turn(attacker, defender, int(d.get("zone", 1)))
    res["seq"] = attacker["_seq"]
    res["uron"] = attacker["Uron"]
    res["eq_damage"] = int(st.get("damage", 0))
    return jsonify(res)

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
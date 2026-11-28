import os, random, json, time
from flask import Flask, request, send_from_directory, session, redirect, jsonify, render_template_string, render_template
try:
    import psycopg2
    from psycopg2.extras import RealDictCursor
except ImportError:
    psycopg2 = None
    RealDictCursor = None
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
XP_TABLE = [0,0,100,300,700,1400,2600,4600,7900,13300,22100,36400,59600,97200,158100,256700,416300,674600,1092600,1769000,2863500,4634500]
BASE_CSS = "<style>body{margin:0;background:#0f2118;font-family:Arial}.wrap{max-width:480px;margin:0 auto;min-height:100dvh;background:#12261a;padding-bottom:90px}</style>"
MAX_LVL = 21
ADMIN_LOGIN = "admin"

def get_lvl_by_xp(xp):
    lvl = 1
    for i in range(1, MAX_LVL+1):
        if xp >= XP_TABLE[i]: lvl = i
        else: break
    return lvl

app.secret_key = os.environ.get("SECRET_KEY", "battle2026_long_key_123")
DATABASE_URL = os.environ.get("DATABASE_URL")
if DATABASE_URL and DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)

def load_json(name):
    path = os.path.join(os.path.dirname(__file__), "data", f"{name}.json")
    try:
        with open(path, encoding="utf-8") as f: return json.load(f)
    except FileNotFoundError: return {}

def save_json(name, data):
    path = os.path.join(os.path.dirname(__file__), "data", f"{name}.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f: json.dump(data, f, ensure_ascii=False, indent=2)

LOCATIONS = load_json("locations")
DEFAULT_MONSTERS = {
    "warrior": {"name":"Древний воин","img":"ancient_warrior.png","hp":20,"dmg_min":2,"dmg_max":4,"accuracy":10,"armor":2,"dodge":8,"block":8,"stun":5,"location":"promysel","reward_exp":20,"reward_silver_min":20,"reward_silver_max":70,"reward_gold":2,"reward_rubin":0},
    "beast": {"name":"Дух зверя","img":"spirit_wolf_left.png","hp":100,"dmg_min":4,"dmg_max":7,"accuracy":12,"armor":3,"dodge":10,"block":5,"stun":8,"location":"promysel","reward_exp":40,"reward_silver_min":30,"reward_silver_max":90,"reward_gold":5,"reward_rubin":1},
}
SHOP = load_json("shop") or {}

def get_db():
    if DATABASE_URL:
        return psycopg2.connect(DATABASE_URL, cursor_factory=RealDictCursor)
    import sqlite3
    conn = sqlite3.connect('/tmp/battle.db')
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    try:
        conn = get_db(); cur = conn.cursor()
        if DATABASE_URL:
            cur.execute("CREATE TABLE IF NOT EXISTS players (id SERIAL PRIMARY KEY, name TEXT, login TEXT UNIQUE, password TEXT, gold INT DEFAULT 15, silver INT DEFAULT 50, rubin INT DEFAULT 0, exp INT DEFAULT 0, level INT DEFAULT 1, hp INT DEFAULT 20, wins INT DEFAULT 1, losses INT DEFAULT 0)")
            cur.execute("CREATE TABLE IF NOT EXISTS chat_messages (id SERIAL PRIMARY KEY, uid INT, tab TEXT DEFAULT 'all', text TEXT, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
            cur.execute("CREATE TABLE IF NOT EXISTS fights (uid INT PRIMARY KEY, enemy TEXT, enemy_hp INT, enemy_max INT, enemy_dmg_min INT, enemy_dmg_max INT, enemy_img TEXT, enemy_name TEXT, my_hp INT, hit_count INT DEFAULT 0, super_used INT DEFAULT 0, super_hits INT DEFAULT 0, shield_active BOOLEAN DEFAULT FALSE, reward_g INT DEFAULT 0, reward_s INT DEFAULT 0, reward_r INT DEFAULT 0, reward_exp INT DEFAULT 0, e_accuracy INT DEFAULT 10, e_armor INT DEFAULT 0, e_dodge INT DEFAULT 0, e_block INT DEFAULT 0, e_stun INT DEFAULT 0, last_seen BIGINT DEFAULT 0)")
        else:
            cur.execute("CREATE TABLE IF NOT EXISTS players (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, login TEXT UNIQUE, password TEXT, gold INT DEFAULT 15, silver INT DEFAULT 50, rubin INT DEFAULT 0, exp INT DEFAULT 0, level INT DEFAULT 1, hp INTEGER DEFAULT 20, wins INT DEFAULT 1, losses INT DEFAULT 0)")
            cur.execute("CREATE TABLE IF NOT EXISTS chat_messages (id INTEGER PRIMARY KEY AUTOINCREMENT, uid INT, tab TEXT DEFAULT 'all', text TEXT, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
            cur.execute("CREATE TABLE IF NOT EXISTS fights (uid INTEGER PRIMARY KEY, enemy TEXT, enemy_hp INTEGER, enemy_max INTEGER, enemy_dmg_min INTEGER, enemy_dmg_max INTEGER, enemy_img TEXT, enemy_name TEXT, my_hp INTEGER, hit_count INTEGER DEFAULT 0, super_used INTEGER DEFAULT 0, super_hits INTEGER DEFAULT 0, shield_active INTEGER DEFAULT 0, reward_g INTEGER DEFAULT 0, reward_s INTEGER DEFAULT 0, reward_r INTEGER DEFAULT 0, reward_exp INTEGER DEFAULT 0, e_accuracy INTEGER DEFAULT 10, e_armor INTEGER DEFAULT 0, e_dodge INTEGER DEFAULT 0, e_block INTEGER DEFAULT 0, e_stun INTEGER DEFAULT 0, last_seen INTEGER DEFAULT 0)")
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
        return dict(row) if isinstance(row, dict) else dict(row)
    except Exception as e: print(f"get_fight error {e}"); return None

def save_fight_db(uid, data):
    try:
        conn = get_db(); cur = conn.cursor()
        cols = ["uid","enemy","enemy_hp","enemy_max","enemy_dmg_min","enemy_dmg_max","enemy_img","enemy_name","my_hp","hit_count","super_used","super_hits","shield_active","reward_g","reward_s","reward_r","reward_exp","e_accuracy","e_armor","e_dodge","e_block","e_stun","last_seen"]
        vals = [uid, data.get("enemy"), data.get("enemy_hp"), data.get("enemy_max"), data.get("enemy_dmg_min",2), data.get("enemy_dmg_max",4), data.get("enemy_img"), data.get("enemy_name"), data.get("my_hp"), data.get("hit_count",0), data.get("super_used",0), data.get("super_hits",0), bool(data.get("shield_active",False)), data.get("reward_g",0), data.get("reward_s",0), data.get("reward_r",0), data.get("reward_exp",0), data.get("e_accuracy",10), data.get("e_armor",0), data.get("e_dodge",0), data.get("e_block",0), data.get("e_stun",0), int(data.get("last_seen", time.time()))]
        if DATABASE_URL:
            ph = ",".join(["%s"]*len(cols))
            upd = ",".join([f"{c}=EXCLUDED.{c}" for c in cols[1:]])
            cur.execute(f"INSERT INTO fights ({','.join(cols)}) VALUES ({ph}) ON CONFLICT (uid) DO UPDATE SET {upd}", vals)
        else:
            ph = ",".join(["?"]*len(cols))
            cur.execute(f"INSERT OR REPLACE INTO fights ({','.join(cols)}) VALUES ({ph})", vals)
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
    now = int(time.time()); last = int(fight.get("last_seen") or now); passed = now - last
    if passed < 8: return fight
    hits = min(passed // 8, 5); dmg_total = 0
    for _ in range(hits):
        dmg_total += random.randint(int(fight.get("enemy_dmg_min",2)), int(fight.get("enemy_dmg_max",4)))
    if fight.get("shield_active"):
        dmg_total = max(0, dmg_total - random.randint(int(fight.get("enemy_dmg_min",2)), int(fight.get("enemy_dmg_max",4))))
        fight["shield_active"] = False
    fight["my_hp"] = max(0, int(fight.get("my_hp",20)) - dmg_total)
    fight["last_seen"] = now; fight["_offline_dmg"] = dmg_total; fight["_offline_hits"] = hits
    return fight

@app.before_request
def block_exit_during_fight():
    allowed = {"static_files","fight","fight_battle","root","login","reg",None}
    if request.path.startswith("/static/"): return None
    if request.path.startswith("/admin"): return None
    if "uid" not in session: return None
    if request.endpoint in allowed: return None
    if request.endpoint and request.endpoint.startswith("admin"): return None
    f = get_fight_db(session.get("uid"))
    if f and int(f.get("enemy_hp",1)) > 0 and int(f.get("my_hp",1)) > 0:
        return redirect("/fight_battle")
    return None

def get_monsters():
    data = load_json("monsters")
    if not data: return DEFAULT_MONSTERS
    # нормализация старых монстров: dmg [2,4] -> dmg_min/dmg_max, silver -> silver_min/max
    for k, m in data.items():
        if "dmg" in m and isinstance(m["dmg"], list):
            m["dmg_min"] = m["dmg"][0]; m["dmg_max"] = m["dmg"][1]; del m["dmg"]
        m.setdefault("dmg_min", 2); m.setdefault("dmg_max", 4)
        m.setdefault("accuracy", 10); m.setdefault("armor", 0); m.setdefault("dodge", 8); m.setdefault("block", 8); m.setdefault("stun", 5)
        m.setdefault("reward_exp", 20); m.setdefault("reward_silver_min", int(m.get("silver",10))); m.setdefault("reward_silver_max", int(m.get("silver",10))+30)
        m.setdefault("reward_gold", int(m.get("gold",0))); m.setdefault("reward_rubin", int(m.get("rubin",0)))
        m.setdefault("location", "promysel")
    return data

def save_monster(key, data):
    monsters = get_monsters(); monsters[key] = data; save_json("monsters", monsters)

def delete_monster(key):
    monsters = get_monsters()
    if key in monsters: del monsters[key]; save_json("monsters", monsters)

def convert_silver(uid):
    try:
        conn = get_db(); cur = conn.cursor()
        q = "SELECT silver, gold FROM players WHERE id=%s" if DATABASE_URL else "SELECT silver, gold FROM players WHERE id=?"
        cur.execute(q, (uid,)); row = cur.fetchone()
        if not row: cur.close(); conn.close(); return
        s = row["silver"] if isinstance(row, dict) else row[0]; g = row["gold"] if isinstance(row, dict) else row[1]
        s, g = int(s or 0), int(g or 0)
        if s >= 100:
            q2 = "UPDATE players SET gold=%s, silver=%s WHERE id=%s" if DATABASE_URL else "UPDATE players SET gold=?, silver=? WHERE id=?"
            cur.execute(q2, (g+s//100, s%100, uid)); conn.commit()
        cur.close(); conn.close()
    except: pass

def get_player(uid):
    try:
        convert_silver(uid); conn = get_db(); cur = conn.cursor()
        q = "SELECT * FROM players WHERE id=%s" if DATABASE_URL else "SELECT * FROM players WHERE id=?"
        cur.execute(q, (uid,)); row = cur.fetchone(); cur.close(); conn.close()
        if not row: return None
        return dict(row)
    except: return None

def ensure_inv_columns():
    try:
        conn = get_db(); cur = conn.cursor()
        if DATABASE_URL:
            cur.execute("ALTER TABLE players ADD COLUMN IF NOT EXISTS inventory TEXT DEFAULT '[]'")
            cur.execute("ALTER TABLE players ADD COLUMN IF NOT EXISTS equipped TEXT DEFAULT '{}'")
        else:
            cur.execute("PRAGMA table_info(players)"); cols = [c[1] for c in cur.fetchall()]
            if "inventory" not in cols: cur.execute("ALTER TABLE players ADD COLUMN inventory TEXT DEFAULT '[]'")
            if "equipped" not in cols: cur.execute("ALTER TABLE players ADD COLUMN equipped TEXT DEFAULT '{}'")
        conn.commit(); cur.close(); conn.close()
    except Exception as e: print("inv cols err:", e)
ensure_inv_columns()

def get_inv(p):
    try: return json.loads(p.get("inventory") or "[]")
    except: return []
def get_eq(p):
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
    if "щит" in name: return "shield"
    if "шлем" in name or "каска" in name: return "helmet"
    if "перчат" in name: return "gloves"
    if cat == "armor": return "armor"
    if "ботин" in name or "сапог" in name: return "boots"
    if cat == "amulet": return "amulet"
    if "кольцо" in name: return "ring"
    if cat == "potion": return "elixir"
    return "misc"

def total_stats(p):
    eq = get_eq(p); bonus = {"damage":0,"accuracy":0,"armor":0,"dodge":0,"block":0,"hp":0,"stun":0}
    for slot, item_id in eq.items():
        it = find_item_by_id(item_id)
        if it:
            for k in bonus: bonus[k] += int(it.get(k) or 0)
    return bonus

def is_admin():
    if "uid" not in session: return False
    p = get_player(session["uid"])
    return bool(p and p.get("login") == ADMIN_LOGIN)

def vals(p):
    if not p: return (1,20,0,15,50)
    try: return int(p.get("level",1)), int(p.get("hp",20)), int(p.get("rubin",0)), int(p.get("gold",15)), int(p.get("silver",50))
    except: return (1,20,0,15,50)

def add_win(uid):
    try:
        f = get_fight_db(uid)
        rg = int(f.get("reward_g",0)) if f else 0
        rs = int(f.get("reward_s",0)) if f else 0
        rr = int(f.get("reward_r",0)) if f else 0
        rexp = int(f.get("reward_exp",0)) if f else 0
        conn = get_db(); cur = conn.cursor()
        if DATABASE_URL:
            cur.execute("UPDATE players SET wins=COALESCE(wins,0)+1, gold=COALESCE(gold,0)+%s, silver=COALESCE(silver,0)+%s, rubin=COALESCE(rubin,0)+%s, exp=COALESCE(exp,0)+%s WHERE id=%s", (rg,rs,rr,rexp,uid))
        else:
            cur.execute("UPDATE players SET wins=COALESCE(wins,0)+1, gold=COALESCE(gold,0)+?, silver=COALESCE(silver,0)+?, rubin=COALESCE(rubin,0)+?, exp=COALESCE(exp,0)+? WHERE id=?", (rg,rs,rr,rexp,uid))
        conn.commit()
        q = "SELECT exp FROM players WHERE id=%s" if DATABASE_URL else "SELECT exp FROM players WHERE id=?"
        cur.execute(q, (uid,)); row = cur.fetchone(); exp_now = int(row["exp"] if isinstance(row,dict) else row[0] or 0)
        new_lvl = min(get_lvl_by_xp(exp_now), MAX_LVL)
        q2 = "UPDATE players SET level=%s WHERE id=%s" if DATABASE_URL else "UPDATE players SET level=? WHERE id=?"
        cur.execute(q2, (new_lvl, uid)); conn.commit(); cur.close(); conn.close(); convert_silver(uid); clear_fight_db(uid)
    except Exception as e: print(f"add_win error {e}")

def add_loss(uid):
    try:
        conn = get_db(); cur = conn.cursor()
        q = "UPDATE players SET losses=COALESCE(losses,0)+1 WHERE id=%s" if DATABASE_URL else "UPDATE players SET losses=COALESCE(losses,0)+1 WHERE id=?"
        cur.execute(q, (uid,)); conn.commit(); cur.close(); conn.close(); clear_fight_db(uid)
    except: pass
    BASE_CSS = """
<meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1, user-scalable=no, viewport-fit=cover">
<style>
*{box-sizing:border-box} html,body{width:100%;overflow-x:hidden}
body{margin:0;background:#0f2118;font-family:Arial}
.wrap{width:100%;max-width:480px;margin:0 auto;min-height:100dvh;background:#12261a;padding-bottom:90px}
.btn-orange{display:block;width:90%;margin:10px auto;background:linear-gradient(#ffb84d,#ff8c00);border:2px solid #5a3e22;border-radius:6px;padding:12px;text-align:center;font-weight:bold;font-size:18px;color:#3d2817;text-decoration:none;cursor:pointer}
input,select{width:100%;padding:10px;margin:5px 0;border:2px solid #8a6a3d;border-radius:8px;background:#fdf6c8}
.player-card{display:flex;gap:12px;align-items:center;background:#fdf6c8;border:2px solid #8a6a3d;border-radius:12px;padding:10px;margin:8px 0;color:#3d2817;text-decoration:none}
</style>
"""
MENU_HTML = """
<div style="text-align:center;padding:10px"><a href="/game" style="color:#f5e6b0">← Главная</a> | <a href="/shop" style="color:#f5e6b0">Магазин</a> | <a href="/hero" style="color:#f5e6b0">Герой</a> | <a href="/chat" style="color:#f5e6b0">Чат</a></div>
"""
def render_page(inner, show_menu=True):
    menu = MENU_HTML if show_menu else ""
    return render_template_string(BASE_CSS + inner + menu)

@app.route("/static/<path:filename>")
def static_files(filename): return send_from_directory('static', filename)

@app.route("/")
def root():
    if "uid" in session: return redirect("/game")
    html = '<div class="wrap" style="padding:20px"><h1 style="text-align:center;color:#fff">BATTLE OF WARRIORS</h1><form method="post" action="/login"><input name="login" placeholder="Login" required><input name="password" type="password" placeholder="Pass" required><button class="btn-orange">Войти</button></form><a href="/reg" style="display:block;text-align:center;margin-top:10px;color:#fff">Регистрация</a></div>'
    return render_template_string(BASE_CSS+html)

@app.route("/login", methods=["POST"])
def login():
    lg = request.form.get("login","").strip(); pw = request.form.get("password","")
    conn = get_db(); cur = conn.cursor()
    q = "SELECT * FROM players WHERE login=%s" if DATABASE_URL else "SELECT * FROM players WHERE login=?"
    cur.execute(q, (lg,)); row = cur.fetchone(); cur.close(); conn.close()
    if row and check_password_hash(row["password"], pw):
        session["uid"] = row["id"]; session["current_loc"] = "lager"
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
                cur.execute("INSERT INTO players (name,login,password,gold,silver,rubin) VALUES (%s,%s,%s,15,50,0) RETURNING id", (name,lg,h)); uid = cur.fetchone()["id"]
            else:
                cur.execute("INSERT INTO players (name,login,password,gold,silver,rubin) VALUES (?,?,?,15,50,0)", (name,lg,h)); uid = cur.lastrowid
            conn.commit(); cur.close(); conn.close(); session["uid"] = uid; session["current_loc"] = "lager"
            return redirect("/game")
        except Exception as e: return f"Логин занят {e} <a href='/reg'>назад</a>"
    html = '<div class="wrap" style="padding:20px;color:#fff"><h2>Регистрация</h2><form method="post"><input name="name" placeholder="Имя" required><input name="login" placeholder="Логин" required><input name="password" type="password" placeholder="Пароль" required><button class="btn-orange">Создать</button></form></div>'
    return render_template_string(BASE_CSS+html)

@app.route("/logout")
def logout(): session.clear(); return redirect("/")

@app.route("/game")
def game():
    if "uid" not in session: return redirect("/")
    p = get_player(session["uid"]); l,h,r,g,s = vals(p)
    exp = int(p.get("exp",0)); nick = p.get("name","Воин")
    current = request.args.get("loc") or session.get("current_loc") or "lager"; session["current_loc"] = current
    loc_title = LOCATIONS.get(current, {}).get("name", "🏕️ Лагерь")
    lvl_exp = XP_TABLE[MAX_LVL] if l >= MAX_LVL else XP_TABLE[l+1]
    exp_per = 100 if l >= MAX_LVL else max(0, min(100, int((exp - XP_TABLE[l]) * 100 / max(1, (XP_TABLE[l+1]-XP_TABLE[l])))))
    admin_btn = '<a href="/admin" style="display:block;background:#8b0000;color:#fff;text-align:center;padding:12px;text-decoration:none;font-weight:900;border-radius:8px;margin:8px 0">👑 АДМИН ПАНЕЛЬ</a>' if is_admin() else ""
    html = f'''<div style="max-width:480px;margin:0 auto;min-height:100vh;padding:10px;color:#fff">
      <div style="background:#08203a;padding:8px;text-align:center;font-weight:900;font-size:22px;border-radius:8px">BATTLE</div>{admin_btn}
      <div style="display:flex;justify-content:space-around;background:#08203a;padding:8px;margin-top:8px;border-radius:8px;font-weight:900"><span>💎 {r}</span><span>⚪ {s}</span><span>🪙 {g}</span></div>
      <div style="background:#08203a;padding:10px;margin-top:8px;border-radius:8px"><b>{nick} • {exp}/{lvl_exp} • Ур. {l}</b><div style="height:8px;background:#0a1a2a;border-radius:10px;margin-top:4px"><div style="width:{exp_per}%;height:100%;background:#7ab8ff"></div></div></div>
      <div style="display:flex;gap:10px;margin-top:14px"><a href="/promysel" style="flex:1;background:#08203a;color:#fff;text-align:center;padding:14px;text-decoration:none;border-radius:8px;font-weight:800">🌲 Промысел</a><a href="/map" style="flex:1;background:#1a3a5a;color:#fff;text-align:center;padding:14px;text-decoration:none;border-radius:8px;font-weight:900">📍 КАРТА</a><a href="/hero" style="flex:1;background:#08203a;color:#fff;text-align:center;padding:14px;text-decoration:none;border-radius:8px;font-weight:800">👤 Герой</a></div>
      <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:10px"><a href="/shop" style="flex:1;background:#08203a;color:#fff;text-align:center;padding:12px;text-decoration:none;border-radius:8px">🛒 Магазин</a><a href="/top" style="flex:1;background:#08203a;color:#fff;text-align:center;padding:12px;text-decoration:none;border-radius:8px">🏆 Топ</a><a href="/chat" style="flex:1;background:#08203a;color:#fff;text-align:center;padding:12px;text-decoration:none;border-radius:8px">💬 Чат</a><a href="/logout" style="flex:1;background:#08203a;color:#fff;text-align:center;padding:12px;text-decoration:none;border-radius:8px">🚪 Выход</a></div>
      <div style="text-align:center;margin-top:14px;background:#08203a;padding:14px;border-radius:12px"><b>Текущая зона</b><div style="font-size:22px;font-weight:bold">{loc_title}</div></div></div>'''
    return render_page(html, False)

@app.route("/map")
def map_page():
    if "uid" not in session: return redirect("/")
    links = "".join([f'<a href="/loc/{code}" style="display:block;background:#08203a;border:2px solid #3aa0ff;padding:16px;color:#fff;text-decoration:none;font-weight:bold;border-radius:8px;margin-bottom:10px">{info["name"]}</a>' for code, info in LOCATIONS.items() if code != "promysel"])
    return render_page(f'<div class="wrap" style="padding:10px;color:#fff"><h3 style="text-align:center">📍 КАРТА МИРА</h3>{links}<a href="/game" class="btn-orange">← Вернуться</a></div>')

@app.route("/loc/<code>")
def go_loc(code):
    if "uid" not in session: return redirect("/")
    if code == "promysel": return redirect("/promysel")
    if code not in LOCATIONS: return redirect("/game")
    session["current_loc"] = code
    return render_page(f'<div class="wrap" style="padding:10px;color:#fff"><h3 style="text-align:center">{LOCATIONS[code]["name"]}</h3><a href="/game" class="btn-orange">← На главную</a></div>')

def _monster_cards(monsters, loc_code):
    cards = ""
    for key, cfg in monsters.items():
        if cfg.get("location","promysel") != loc_code: continue
        cards += f'<div style="background:#3d2817;padding:6px;border-radius:6px;margin:10px 0"><div style="background:#f5e6c0;border:2px solid #5a3e22;border-radius:6px;padding:12px;display:flex;gap:12px;align-items:center"><img src="/static/{cfg["img"]}" style="width:55px;height:55px;object-fit:contain;background:#2b1a0e"><div style="flex:1"><b>{cfg["name"]}</b><br><small>HP: {cfg["hp"]} | ⚔️ {cfg.get("dmg_min",2)}-{cfg.get("dmg_max",4)} | 🎯 {cfg.get("accuracy",10)} | 🛡️ {cfg.get("armor",0)} | 💨 {cfg.get("dodge",8)}<br>Награда: +{cfg.get("reward_exp",0)} XP, {cfg.get("reward_silver_min",0)}-{cfg.get("reward_silver_max",0)}⚪, {cfg.get("reward_gold",0)}🪙</small></div><a href="/fight/{key}" style="background:#c92a2a;padding:8px 16px;color:#fff;font-weight:bold;text-decoration:none;border-radius:6px">Атаковать</a></div></div>'
    return cards

@app.route("/promysel")
def promysel():
    if "uid" not in session: return redirect("/")
    cards = _monster_cards(get_monsters(), session.get("current_loc","lager"))
    if not cards: cards = '<p style="text-align:center;color:#fff">В этой локации пока нет монстров.</p>'
    return render_page(f'<div class="wrap" style="padding:10px"><h3 style="text-align:center;color:#fff">🌲 Промысел</h3>{cards}<a href="/game" class="btn-orange">← На главную</a></div>')

# ===== БОЙ =====
@app.route("/fight/<monster>")
def fight(monster):
    if "uid" not in session: return redirect("/")
    existing = get_fight_db(session["uid"])
    if existing and int(existing.get("enemy_hp",0)) > 0 and int(existing.get("my_hp",0)) > 0:
        return redirect("/fight_battle")
    MONSTERS = get_monsters(); p = get_player(session["uid"]); l,h,r,g,s_ = vals(p)
    cfg = MONSTERS.get(monster, MONSTERS["warrior"])
    # награда: серебро рандом мин-макс
    reward_s = random.randint(int(cfg.get("reward_silver_min",0)), int(cfg.get("reward_silver_max",0)))
    save_fight_db(session["uid"], {"enemy":monster,"enemy_hp":cfg.get("hp",20),"enemy_max":cfg.get("hp",20),"enemy_dmg_min":cfg.get("dmg_min",2),"enemy_dmg_max":cfg.get("dmg_max",4),"enemy_img":cfg.get("img","ancient_warrior.png"),"enemy_name":cfg["name"],"my_hp":h,"hit_count":0,"super_used":0,"super_hits":0,"shield_active":False,"reward_g":cfg.get("reward_gold",0),"reward_s":reward_s,"reward_r":cfg.get("reward_rubin",0),"reward_exp":cfg.get("reward_exp",0),"e_accuracy":cfg.get("accuracy",10),"e_armor":cfg.get("armor",0),"e_dodge":cfg.get("dodge",8),"e_block":cfg.get("block",8),"e_stun":cfg.get("stun",5),"last_seen":int(time.time())})
    return redirect("/fight_battle")

@app.route("/fight_battle", methods=["GET","POST"])
def fight_battle():
    if "uid" not in session: return redirect("/")
    uid = session["uid"]; f = get_fight_db(uid)
    if not f: return redirect("/promysel")
    f = apply_offline_damage(uid, f)
    if int(f.get("my_hp",1)) <= 0:
        add_loss(uid); return redirect("/game")
    f["last_seen"] = int(time.time()); save_fight_db(uid, f)
    p = get_player(uid); lvl, my_max_hp, rubin, gold, silver = vals(p)
    bonus = total_stats(p)
    if request.method == "POST":
        data = request.get_json(silent=True) or {}
        m = data.get("m") or request.form.get("m","hit")
        if m == "run":
            return jsonify({"status":"blocked","msg":"⛔ Из боя нельзя выйти!","enemy_hp":int(f["enemy_hp"]),"my_hp":int(f["my_hp"]),"finished":False})
        cur_my = int(f["my_hp"]); cur_en = int(f["enemy_hp"]); hit_cnt = int(f.get("hit_count",0)); super_used = int(f.get("super_used",0)); super_hits = int(f.get("super_hits",0))
        # статы игрока: база от уровня + вещи
        p_toch = 10 + lvl*2 + bonus["accuracy"]; p_block = 8 + lvl + bonus["block"]; p_uron = 5 + lvl*2 + bonus["damage"]; p_bron = 2 + lvl + bonus["armor"]; p_glush = 5 + bonus["stun"]; p_uvorot = 8 + lvl + bonus["dodge"]
        # статы монстра из админки
        e_toch = int(f.get("e_accuracy",10)); e_block = int(f.get("e_block",8)); e_uron = (int(f.get("enemy_dmg_min",2))+int(f.get("enemy_dmg_max",4)))//2; e_bron = int(f.get("e_armor",0)); e_glush = int(f.get("e_stun",5)); e_uvorot = int(f.get("e_dodge",8))
        missed=False; blocked=False; is_crit=False; stunned=False; dmg=0; edmg=0; player_stunned=False
        def enemy_hit():
            nonlocal cur_my
            if f.get("shield_active"):
                f["shield_active"]=False; return 0
            hit_ch = max(10,min(95,75+(e_toch-p_uvorot)*2))
            if random.randint(1,100) > hit_ch: return 0
            if random.randint(1,100) <= p_block: d = max(1,int((e_uron-p_bron)*0.5))
            else: d = max(1,e_uron-p_bron)
            d = int(d*random.uniform(0.85,1.15)); cur_my = max(0,cur_my-d); return d
        if m == "shield" and cur_my>0 and cur_en>0:
            f["shield_active"]=True; edmg = enemy_hit()
        elif m == "enemy_turn" and cur_my>0 and cur_en>0:
            if f.get("shield_active"): edmg=0; f["shield_active"]=False
            else: edmg = enemy_hit()
        elif m == "hit" and cur_my>0 and cur_en>0:
            hit_ch = max(10,min(95,75+(p_toch-e_uvorot)*2))
            if random.randint(1,100) > hit_ch: missed=True; dmg=0
            else:
                if random.randint(1,100) <= e_block: blocked=True; dmg=max(1,int((p_uron-e_bron)*0.5))
                else: dmg=max(1,p_uron-e_bron)
                dmg=int(dmg*random.uniform(0.85,1.15))
                if random.randint(1,100) <= p_glush: stunned=True
            if dmg>0: cur_en=max(0,cur_en-dmg)
            hit_cnt+=1; super_hits+=1; edmg=0
            # ответ монстра, если не оглушён
            if cur_en>0 and not stunned: edmg = enemy_hit()
            if random.randint(1,100) <= e_glush and cur_en>0 and not stunned: player_stunned=True
        elif m == "super" and cur_my>0 and cur_en>0 and super_used<4 and super_hits>=5:
            dmg=max(1,(p_uron-e_bron)*2); dmg=int(dmg*random.uniform(0.9,1.2)); is_crit=True; cur_en=max(0,cur_en-dmg); super_used+=1; super_hits=0; edmg=0
        f["enemy_hp"]=cur_en; f["my_hp"]=cur_my; f["hit_count"]=hit_cnt; f["super_used"]=super_used; f["super_hits"]=super_hits; f["last_seen"]=int(time.time()); save_fight_db(uid,f)
        need_for_next = 0 if super_used>=4 else (5-super_hits); finished=False; is_win=False
        if cur_en<=0:
            add_win(uid); finished=True; is_win=True
        elif cur_my<=0:
            add_loss(uid); finished=True; is_win=False
        return jsonify({"enemy_hp":cur_en,"enemy_max":int(f.get("enemy_max",20)),"my_hp":cur_my,"my_max":my_max_hp,"hit_cnt":hit_cnt,"last_dmg":dmg,"edmg":edmg,"finished":finished,"is_win":is_win,"reward_g":int(f.get("reward_g",0)),"reward_s":int(f.get("reward_s",0)),"reward_r":int(f.get("reward_r",0)),"reward_exp":int(f.get("reward_exp",0)),"super_used":super_used,"need_for_next":need_for_next,"missed":missed,"blocked":blocked,"stunned":stunned,"player_stunned":player_stunned,"crit":is_crit})
    cur_enemy_hp=int(f["enemy_hp"]); enemy_max_hp=int(f.get("enemy_max",20)); cur_my_hp=int(f["my_hp"]); hit_cnt=int(f.get("hit_count",0)); enemy_name=f.get("enemy_name","Древний Воин"); enemy_img=f.get("enemy_img","ancient_warrior.png"); super_used=int(f.get("super_used",0)); super_hits=int(f.get("super_hits",0)); need_for_next=0 if super_used>=4 else (5-super_hits)
    my_per=int(cur_my_hp*100/my_max_hp) if my_max_hp else 0; enemy_per=int(cur_enemy_hp*100/enemy_max_hp) if enemy_max_hp else 0
    return render_template("battle.html", lvl=lvl, enemy_type=enemy_name, player_img="barbarian_game_size.png", enemy_img=enemy_img, my_hp=cur_my_hp, my_max_hp=my_max_hp, my_per=my_per, enemy_hp=cur_enemy_hp, enemy_max=enemy_max_hp, enemy_per=enemy_per, hit_cnt=hit_cnt, super_used=super_used, need_for_next=need_for_next)

# ===== ЧАТ / МАГАЗИН / ГЕРОЙ / ТОП - оставил как было, без мусора =====
BAD_WORDS=["бля","хуй","пизд","сука","ебан","нахуй","fuck","shit"]; CHAT_SPAM={}
def chat_check(uid,text):
    if any(x in text for x in ["http://","https://","t.me/","www."]): return False,"Ссылки запрещены!"
    low=text.lower()
    for w in BAD_WORDS:
        if w in low: return False,"Мат запрещён!"
    now=time.time(); lst=[t for t in CHAT_SPAM.get(uid,[]) if now-t<10]; lst.append(now); CHAT_SPAM[uid]=lst
    if len(lst)>=5: return False,"Спам!"
    return True,"ok"

@app.route("/chat")
def chat_page():
    if "uid" not in session: return redirect("/")
    p=get_player(session["uid"]); nick=p.get("name","Воин")
    html=f'''<div style="max-width:480px;margin:0 auto;padding:10px;color:#fff"><h3 style="text-align:center">💬 ЧАТ — {nick}</h3><div id="chatBox" style="background:#fdf6c8;color:#000;padding:10px;border-radius:10px;min-height:300px">Загрузка...</div><div style="display:flex;gap:6px;margin-top:8px"><input id="chatInput" placeholder="Написать..." style="flex:1"><button onclick="sendChat()" style="padding:12px">➤</button></div><a href="/game" style="color:#fff">← На главную</a></div><script>let curTab='all';async function loadChat(){{let r=await fetch('/api/chat?tab='+curTab);let d=await r.json();let b=document.getElementById('chatBox');b.innerHTML=d.length?d.map(m=>`<div><b>${{m.name}}</b> <small>${{m.time}}</small><br>${{m.text}}</div>`).join(''):'<p>Пока пусто</p>';}}async function sendChat(){{let i=document.getElementById('chatInput');let t=i.value.trim();if(!t)return;let r=await fetch('/api/chat',{{method:'POST',headers:{{'Content-Type':'application/json'}},body:JSON.stringify({{tab:curTab,text:t}})}});let d=await r.json();if(!d.ok)alert(d.msg);i.value='';loadChat();}}setInterval(loadChat,3000);loadChat();</script>'''
    return render_page(html,False)

@app.route("/api/chat", methods=["GET","POST"])
def api_chat():
    if "uid" not in session: return jsonify([])
    if request.method=="GET":
        tab=request.args.get("tab","all")
        try:
            conn=get_db();cur=conn.cursor();q="SELECT c.text,c.created_at,p.name,p.level FROM chat_messages c JOIN players p ON p.id=c.uid WHERE c.tab=%s ORDER BY c.id DESC LIMIT 50" if DATABASE_URL else "SELECT c.text,c.created_at,p.name,p.level FROM chat_messages c JOIN players p ON p.id=c.uid WHERE c.tab=? ORDER BY c.id DESC LIMIT 50";cur.execute(q,(tab,));rows=cur.fetchall();cur.close();conn.close();return jsonify([{"text":r["text"] if isinstance(r,dict) else r[0],"time":str(r["created_at"] if isinstance(r,dict) else r[1])[:16],"name":r["name"] if isinstance(r,dict) else r[2],"lvl":r["level"] if isinstance(r,dict) else r[3]} for r in reversed(rows)])
        except: return jsonify([])
    data=request.get_json(silent=True) or {};text=str(data.get("text","")).strip()[:200];tab=data.get("tab","all")
    if not text: return jsonify({"ok":False,"msg":"Пустое"})
    ok,msg=chat_check(session["uid"],text)
    if not ok: return jsonify({"ok":False,"msg":msg})
    try:
        conn=get_db();cur=conn.cursor()
        if DATABASE_URL: cur.execute("INSERT INTO chat_messages (uid,tab,text) VALUES (%s,%s,%s)",(session["uid"],tab,text))
        else: cur.execute("INSERT INTO chat_messages (uid,tab,text) VALUES (?,?,?)",(session["uid"],tab,text))
        conn.commit();cur.close();conn.close();return jsonify({"ok":True})
    except Exception as e: return jsonify({"ok":False,"msg":str(e)})

@app.route("/shop")
def shop():
    if "uid" not in session: return redirect("/")
    p=get_player(session["uid"]);l,h,r,g,s=vals(p)
    return render_page(f'<div class="wrap" style="padding:12px;color:#fff"><h2 style="text-align:center">🛒 МАГАЗИН</h2><p style="text-align:center">💎 {r} | 🪙 {g} | ⚪ {s}</p><a href="/shop/weapon" class="btn-orange">🗡️ Оружие</a><a href="/shop/armor" class="btn-orange">🛡️ Броня</a><a href="/shop/potion" class="btn-orange">🧪 Зелья</a><a href="/shop/amulet" class="btn-orange">🔮 Амулеты</a><a href="/game" class="btn-orange">← На главную</a></div>',False)

@app.route("/shop/<cat>")
def shop_cat(cat):
    if "uid" not in session: return redirect("/")
    items=load_json("shop").get(cat,[]);cur_loc=session.get("current_loc","lager");items=[it for it in items if not it.get("location") or it.get("location")==cur_loc]
    cards=""
    for it in items:
        price=f'{it.get("gold",0)}🪙 {it.get("silver",0)}⚪ {it.get("rubin",0)}💎'
        cards+=f'<div style="background:#fdf6c8;padding:10px;border-radius:10px;margin:8px 0;color:#000"><b>{it.get("name")}</b><br>❤️{it.get("health",it.get("hp",0))} ⚔️{it.get("damage",0)} 🎯{it.get("accuracy",0)} 🛡️{it.get("armor",0)} 💨{it.get("dodge",0)} 💥{it.get("stun",0)}<br>{price}<form method="post" action="/shop/buy/{cat}/{it.get("id")}"><button class="btn-orange">Купить</button></form></div>'
    if not cards: cards='<p style="color:#fff;text-align:center">Пока пусто</p>'
    return render_page(f'<div class="wrap" style="padding:15px"><h2 style="text-align:center;color:#fff">{cat}</h2>{cards}<a href="/shop" class="btn-orange">← К магазину</a></div>')

@app.route("/shop/buy/<cat>/<item_id>", methods=["POST"])
def shop_buy(cat,item_id):
    if "uid" not in session: return redirect("/")
    items=load_json("shop").get(cat,[]);item=next((x for x in items if str(x.get("id"))==str(item_id)),None)
    if not item: return redirect(f"/shop/{cat}")
    p=get_player(session["uid"]);l,h,r,g,s=vals(p);ng=int(item.get("gold") or 0);ns=int(item.get("silver") or 0);nr=int(item.get("rubin") or 0)
    if g<ng or s<ns or r<nr: return redirect(f"/shop/{cat}")
    conn=get_db();cur=conn.cursor()
    if DATABASE_URL: cur.execute("UPDATE players SET gold=gold-%s,silver=silver-%s,rubin=rubin-%s WHERE id=%s",(ng,ns,nr,session["uid"]))
    else: cur.execute("UPDATE players SET gold=gold-?,silver=silver-?,rubin=rubin-? WHERE id=?",(ng,ns,nr,session["uid"]))
    conn.commit();cur.close();conn.close();p2=get_player(session["uid"]);inv=get_inv(p2);eq=get_eq(p2);inv.append({"id":item.get("id"),"cat":cat});save_inv(session["uid"],inv,eq)
    return redirect(f"/shop/{cat}")

@app.route("/hero")
def hero():
    if "uid" not in session: return redirect("/")
    p=get_player(session["uid"]);l,hr,r,g,s=vals(p);bonus=total_stats(p);nick=p.get("name","Воин");exp=int(p.get("exp",0));wins=int(p.get("wins",0));losses=int(p.get("losses",0))
    hp=l*10+bonus["hp"];dmg=l+bonus["damage"];armor=l+bonus["armor"];dodge=l+bonus["dodge"];acc=l+bonus["accuracy"];block=l+bonus["block"];stun=bonus["stun"]
    return render_page(f'''<div class="wrap" style="padding:15px;color:#000"><h2 style="text-align:center;color:#fff">🧝 Герой {nick}</h2><p style="text-align:center;color:#fff">Уровень {l} | Опыт {exp} | Побед {wins} / Поражений {losses}</p><div style="background:#e8d5a3;padding:15px;border-radius:10px;font-size:18px;line-height:2"><div>❤️ Жизнь: {hp}</div><div>⚔️ Урон: {dmg} (+{bonus["damage"]})</div><div>🎯 Точность: {acc}</div><div>🛡️ Броня: {armor} (+{bonus["armor"]})</div><div>💨 Уворот: {dodge} (+{bonus["dodge"]})</div><div>💥 Оглушение: {stun}</div><div>🛡️ Блок: {block}</div></div><a href="/hero/equipment" style="display:block;background:#ff7a00;color:#fff;text-align:center;padding:14px;text-decoration:none;font-weight:900;border-radius:10px;margin:12px 0">🧥 СНАРЯЖЕНИЕ</a><a href="/game" class="btn-orange">← Назад</a></div>''')

SLOTS=[("weapon","🗡️","Оружие"),("shield","🛡️","Щиты"),("helmet","🪖","Шлемы"),("gloves","🧤","Перчатки"),("armor","🦺","Доспехи"),("boots","🥾","Обувь"),("amulet","🔮","Амулеты"),("ring","💍","Кольца"),("elixir","🧪","Эликсиры")]
@app.route("/hero/equipment")
def hero_equipment():
    if "uid" not in session: return redirect("/")
    p=get_player(session["uid"]);inv=get_inv(p);eq=get_eq(p);rows=""
    for slot,icon,name in SLOTS:
        worn=eq.get(slot);worn_it=find_item_by_id(worn) if worn else None;worn_txt=worn_it.get("name") if worn_it else "пусто"
        rows+=f'<a href="/hero/equipment/{slot}" style="text-decoration:none"><div style="background:#162c46;color:#fff;padding:12px;border-radius:10px;margin-bottom:8px">{icon} {name} — {worn_txt} ›</div></a>'
    return render_page(f'<div style="max-width:480px;margin:0 auto;padding:12px;color:#fff"><h2 style="text-align:center">🧥 СНАРЯЖЕНИЕ</h2>{rows}<a href="/hero" style="color:#f5e6b0">← К герою</a></div>',False)

@app.route("/hero/equipment/<slot>")
def hero_equipment_slot(slot):
    if "uid" not in session: return redirect("/")
    p=get_player(session["uid"]);inv=get_inv(p);eq=get_eq(p);cards="";found=False
    for e in inv:
        iid=e.get("id") if isinstance(e,dict) else e;it=find_item_by_id(iid)
        if not it or get_slot(it)!=slot: continue
        found=True;is_worn=eq.get(slot)==str(iid)
        cards+=f'<div style="background:#e8d6a8;padding:10px;border-radius:10px;color:#000;text-align:center"><div style="font-size:30px">{it.get("icon","📦")}</div><b>{it.get("name")}</b><br>⚔️{it.get("damage",0)} 🛡️{it.get("armor",0)} 💨{it.get("dodge",0)}<form method="post" action="{"/unequip/"+slot if is_worn else f"/equip/{slot}/{iid}"}"><button style="width:100%;padding:8px;margin-top:6px">{"Снять" if is_worn else "Надеть"}</button></form></div>'
    if not found: cards='<p style="color:#fff;text-align:center">Тут пусто</p>'
    else: cards=f'<div style="display:grid;grid-template-columns:1fr 1fr;gap:8px">{cards}</div>'
    return render_page(f'<div style="max-width:480px;margin:0 auto;padding:12px"><h2 style="color:#fff;text-align:center">{slot}</h2>{cards}<a href="/hero/equipment" style="color:#f5e6b0">← Снаряжение</a></div>',False)

@app.route("/equip/<cat>/<item_id>", methods=["POST"])
def equip(cat,item_id):
    if "uid" not in session: return redirect("/")
    p=get_player(session["uid"]);inv=get_inv(p);eq=get_eq(p);eq[cat]=str(item_id);save_inv(session["uid"],inv,eq);return redirect(f"/hero/equipment/{cat}")
@app.route("/unequip/<cat>", methods=["POST"])
def unequip(cat):
    if "uid" not in session: return redirect("/")
    p=get_player(session["uid"]);inv=get_inv(p);eq=get_eq(p);eq.pop(cat,None);save_inv(session["uid"],inv,eq);return redirect(f"/hero/equipment/{cat}")

def _player_card(p,rank=None):
    pid=p["id"];nm=p["name"];lg=p["login"];gold=p["gold"];silver=p["silver"];rubin=p["rubin"];exp=p["exp"];lvl=p["level"];wins=p["wins"];losses=p["losses"]
    me=" (ТЫ)" if pid==session.get("uid") else "";crown=" 👑" if lg==ADMIN_LOGIN else "";rank_html=f"<b>#{rank}</b>" if rank else "🟢"
    return f'<a href="/player/{pid}" class="player-card">{rank_html}<div style="flex:1"><b>{nm}{crown}{me}</b><br><small>@{lg} • ⭐ {lvl} ур. • 🏆 {wins} поб.</small></div><span>➔</span></a>'

@app.route("/player/<int:pid>")
def player_view(pid):
    if "uid" not in session: return redirect("/")
    p=get_player(pid)
    if not p: return "Игрок не найден"
    return render_page(f'<div class="wrap" style="padding:15px;text-align:center;color:#000"><h2 style="color:#fff">👤 {p.get("name")}</h2><div style="background:#fdf6c8;padding:14px;border-radius:10px;text-align:left">Уровень: {p.get("level")} / 21<br>HP: {p.get("hp")}<br>Опыт: {p.get("exp")}<br>Побед: {p.get("wins")} | Поражений: {p.get("losses")}<br>Золото: {p.get("gold")}🪙 {p.get("silver")}⚪ {p.get("rubin")}💎</div><a href="/game" class="btn-orange">← На главную</a></div>')

@app.route("/top")
def top():
    if "uid" not in session: return redirect("/")
    conn=get_db();cur=conn.cursor();cur.execute("SELECT * FROM players ORDER BY wins DESC, level DESC LIMIT 50");rows=cur.fetchall();cur.close();conn.close()
    items="".join([_player_card(r,i+1) for i,r in enumerate(rows)]) or '<p style="color:#fff">Пока пусто</p>'
    return render_page(f'<div class="wrap" style="padding:15px"><h2 style="text-align:center;color:#fff">🏆 Топ</h2>{items}<a href="/game" class="btn-orange">← На главную</a></div>')

@app.route("/online")
def online():
    if "uid" not in session: return redirect("/")
    conn=get_db();cur=conn.cursor();cur.execute("SELECT * FROM players ORDER BY level DESC");rows=cur.fetchall();cur.close();conn.close()
    items="".join([_player_card(r) for r in rows]) or '<p style="color:#fff">Пока никого</p>'
    return render_page(f'<div class="wrap" style="padding:15px"><h2 style="text-align:center;color:#fff">🟢 Онлайн — {len(rows)}</h2>{items}<a href="/game" class="btn-orange">← На главную</a></div>')

@app.route("/clan")
def clan():
    if "uid" not in session: return redirect("/")
    return render_page('<div class="wrap" style="padding:15px;text-align:center;color:#fff"><h2>🛡️ Клан</h2><p>Скоро!</p><a href="/game" class="btn-orange">← На главную</a></div>')
@app.route("/alliance")
def alliance():
    if "uid" not in session: return redirect("/")
    return render_page('<div class="wrap" style="padding:15px;text-align:center;color:#fff"><h2>🤝 Альянс</h2><p>Скоро!</p><a href="/game" class="btn-orange">← На главную</a></div>')
@app.route("/quests")
def quests():
    if "uid" not in session: return redirect("/")
    return render_page('<div class="wrap" style="padding:15px;color:#000"><h2 style="text-align:center;color:#fff">📜 Задания</h2><div style="background:#fdf6c8;padding:14px;border-radius:10px;margin:10px 0">⚔️ Победи 3 монстра — 10🪙</div><a href="/game" class="btn-orange">← На главную</a></div>')
@app.route("/pvp")
def pvp():
    if "uid" not in session: return redirect("/")
    conn=get_db();cur=conn.cursor();q="SELECT * FROM players WHERE id!=%s" if DATABASE_URL else "SELECT * FROM players WHERE id!=?";cur.execute(q,(session["uid"],));rows=cur.fetchall();cur.close();conn.close()
    items="".join([f'<div style="background:#fdf6c8;padding:10px;margin:8px;border-radius:10px;color:#000">{r["name"]} — Ур. {r["level"]}</div>' for r in rows]) or '<p style="color:#fff">Пока никого</p>'
    return render_page(f'<div class="wrap" style="padding:15px"><h2 style="text-align:center;color:#fff">⚔️ PVP</h2>{items}<a href="/game" class="btn-orange">← Назад</a></div>')

@app.route("/bank", methods=["GET","POST"])
def bank():
    if "uid" not in session: return redirect("/")
    p=get_player(session["uid"]);l,hr,r,g,s=vals(p)
    if request.method=="POST":
        try: amount=int(request.form.get("amount",0))
        except: amount=0
        if amount>0 and r>=amount:
            conn=get_db();cur=conn.cursor();q="UPDATE players SET rubin=rubin-%s, gold=gold+%s WHERE id=%s" if DATABASE_URL else "UPDATE players SET rubin=rubin-?, gold=gold+? WHERE id=?";cur.execute(q,(amount,amount*500,session["uid"]));conn.commit();cur.close();conn.close();return redirect("/bank")
    return render_page(f'''<div class="wrap" style="padding:15px;text-align:center;color:#fff"><h2>🏦 Банк</h2><p>💎 {r} | 🪙 {g}</p><p>Курс: 1 💎 = 500 🪙</p><form method="post"><input name="amount" type="number" placeholder="Сколько кристаллов"><button class="btn-orange">Обменять</button></form><a href="/game" class="btn-orange">← Назад</a></div>''')

# ===== АДМИНКА - МОНСТРЫ СО ВСЕМИ СТАТАМИ + НАГРАДЫ =====
@app.route("/admin", methods=["GET","POST"])
def admin():
    if "uid" not in session: return redirect("/")
    if not is_admin(): return "⛔ Нет доступа! <a href='/game'>На главную</a>"
    msg=""
    if request.method=="POST":
        action=request.form.get("action");conn=get_db();cur=conn.cursor()
        try:
            if action=="give":
                target=request.form.get("target_login","").strip();ag=int(request.form.get("add_gold") or 0);asv=int(request.form.get("add_silver") or 0);ar=int(request.form.get("add_rubin") or 0);ae=int(request.form.get("add_exp") or 0)
                q="SELECT id,exp FROM players WHERE login=%s" if DATABASE_URL else "SELECT id,exp FROM players WHERE login=?";cur.execute(q,(target,));row=cur.fetchone()
                if row:
                    tid=row["id"];new_exp=int(row["exp"] or 0)+ae;new_lvl=min(get_lvl_by_xp(new_exp),MAX_LVL)
                    q2="UPDATE players SET gold=gold+%s,silver=silver+%s,rubin=rubin+%s,exp=%s,level=%s WHERE id=%s" if DATABASE_URL else "UPDATE players SET gold=gold+?,silver=silver+?,rubin=rubin+?,exp=?,level=? WHERE id=?";cur.execute(q2,(ag,asv,ar,new_exp,new_lvl,tid));conn.commit();msg=f"✅ Выдано {target}"
                else: msg="❌ Игрок не найден"
            elif action=="edit_player":
                pid=int(request.form.get("pid"));lvl=min(max(int(request.form.get("level") or 1),1),MAX_LVL);exp=int(request.form.get("exp") or 0);gold=int(request.form.get("gold") or 0);silver=int(request.form.get("silver") or 0);rubin=int(request.form.get("rubin") or 0);hp=int(request.form.get("hp") or 20);wins=int(request.form.get("wins") or 0)
                q="UPDATE players SET level=%s,exp=%s,gold=%s,silver=%s,rubin=%s,hp=%s,wins=%s WHERE id=%s" if DATABASE_URL else "UPDATE players SET level=?,exp=?,gold=?,silver=?,rubin=?,hp=?,wins=? WHERE id=?";cur.execute(q,(lvl,exp,gold,silver,rubin,hp,wins,pid));conn.commit();msg="✅ Игрок обновлён!"
            elif action=="edit_monster":
                key=request.form.get("mkey");monsters=get_monsters()
                if key in monsters:
                    m=monsters[key]
                    m["hp"]=int(request.form.get("m_hp") or m["hp"]);m["dmg_min"]=int(request.form.get("m_dmg_min") or 2);m["dmg_max"]=int(request.form.get("m_dmg_max") or 4)
                    m["accuracy"]=int(request.form.get("m_accuracy") or 10);m["armor"]=int(request.form.get("m_armor") or 0);m["dodge"]=int(request.form.get("m_dodge") or 8);m["block"]=int(request.form.get("m_block") or 8);m["stun"]=int(request.form.get("m_stun") or 5)
                    m["reward_exp"]=int(request.form.get("m_reward_exp") or 0);m["reward_silver_min"]=int(request.form.get("m_reward_silver_min") or 0);m["reward_silver_max"]=int(request.form.get("m_reward_silver_max") or 0);m["reward_gold"]=int(request.form.get("m_reward_gold") or 0);m["reward_rubin"]=int(request.form.get("m_reward_rubin") or 0)
                    save_monster(key,m);msg=f"✅ Монстр {m['name']} обновлён!"
            elif action=="add_monster":
                key=request.form.get("m_key","").strip().lower().replace(" ","_");monsters=get_monsters()
                if key and key not in monsters:
                    new_m={"name":request.form.get("m_name","Новый монстр"),"img":request.form.get("m_img","ancient_warrior.png"),"hp":int(request.form.get("m_hp") or 50),"dmg_min":int(request.form.get("m_dmg_min") or 2),"dmg_max":int(request.form.get("m_dmg_max") or 5),"accuracy":int(request.form.get("m_accuracy") or 10),"armor":int(request.form.get("m_armor") or 0),"dodge":int(request.form.get("m_dodge") or 8),"block":int(request.form.get("m_block") or 8),"stun":int(request.form.get("m_stun") or 5),"reward_exp":int(request.form.get("m_reward_exp") or 20),"reward_silver_min":int(request.form.get("m_reward_silver_min") or 20),"reward_silver_max":int(request.form.get("m_reward_silver_max") or 70),"reward_gold":int(request.form.get("m_reward_gold") or 2),"reward_rubin":int(request.form.get("m_reward_rubin") or 0),"location":request.form.get("m_location","promysel")}
                    save_monster(key,new_m);msg=f"✅ Монстр {new_m['name']} добавлен"
                else: msg="❌ Такой ключ уже есть"
            elif action=="delete_monster":
                delete_monster(request.form.get("mkey"));msg="✅ Монстр удалён"
            elif action=="move_monster":
                key=request.form.get("mkey");monsters=get_monsters()
                if key in monsters: monsters[key]["location"]=request.form.get("new_location","promysel");save_monster(key,monsters[key]);msg="✅ Перемещён"
        except Exception as e: msg=f"❌ Ошибка: {e}"
        cur.close();conn.close()
    conn=get_db();cur=conn.cursor();cur.execute("SELECT * FROM players ORDER BY id");players=cur.fetchall();cur.close();conn.close();monsters=get_monsters()
    loc_options="".join([f'<option value="{k}">{v["name"]}</option>' for k,v in LOCATIONS.items()])
    players_html=""
    for p in players:
        players_html+=f'''<form method="post" style="background:#fdf6c8;padding:12px;border-radius:10px;margin:10px 0;color:#000"><b>{p["name"]} (@{p["login"]}) — ID {p["id"]}</b><input type="hidden" name="action" value="edit_player"><input type="hidden" name="pid" value="{p["id"]}">Уровень: <input name="level" type="number" value="{p["level"]}">Опыт: <input name="exp" type="number" value="{p["exp"]}">Золото: <input name="gold" type="number" value="{p["gold"]}">Серебро: <input name="silver" type="number" value="{p["silver"]}">Рубины: <input name="rubin" type="number" value="{p["rubin"]}">HP: <input name="hp" type="number" value="{p["hp"]}">Побед: <input name="wins" type="number" value="{p["wins"]}"><button class="btn-orange">💾 Сохранить</button></form>'''
    monsters_html=""
    for key,m in monsters.items():
        loc_sel="".join([f'<option value="{k}" {"selected" if m.get("location","promysel")==k else ""}>{v["name"]}</option>' for k,v in LOCATIONS.items()])
        monsters_html+=f'''<form method="post" style="background:#fff3cd;padding:12px;border-radius:10px;margin:10px 0;color:#000"><b>👹 {m["name"]} ({key})</b><input type="hidden" name="action" value="edit_monster"><input type="hidden" name="mkey" value="{key}">
        <b>— СТАТЫ —</b><br>HP: <input name="m_hp" type="number" value="{m.get("hp",20)}">Урон мин: <input name="m_dmg_min" type="number" value="{m.get("dmg_min",2)}">Урон макс: <input name="m_dmg_max" type="number" value="{m.get("dmg_max",4)}">Точность: <input name="m_accuracy" type="number" value="{m.get("accuracy",10)}">Броня: <input name="m_armor" type="number" value="{m.get("armor",0)}">Уворот: <input name="m_dodge" type="number" value="{m.get("dodge",8)}">Блок: <input name="m_block" type="number" value="{m.get("block",8)}">Оглушение: <input name="m_stun" type="number" value="{m.get("stun",5)}">
        <b>— НАГРАДЫ —</b><br>Опыт: <input name="m_reward_exp" type="number" value="{m.get("reward_exp",20)}">Серебро мин: <input name="m_reward_silver_min" type="number" value="{m.get("reward_silver_min",20)}">Серебро макс: <input name="m_reward_silver_max" type="number" value="{m.get("reward_silver_max",70)}">Золото: <input name="m_reward_gold" type="number" value="{m.get("reward_gold",2)}">Рубины: <input name="m_reward_rubin" type="number" value="{m.get("reward_rubin",0)}">
        <button class="btn-orange">💾 Сохранить монстра</button></form>
        <form method="post" style="background:#e8f5ff;padding:10px;border-radius:10px;margin:-5px 0 10px"><input type="hidden" name="action" value="move_monster"><input type="hidden" name="mkey" value="{key}">Переместить: <select name="new_location">{loc_sel}</select><button class="btn-orange">📍 Переместить</button></form>
        <form method="post" onsubmit="return confirm('Удалить?')" style="margin:-5px 0 10px"><input type="hidden" name="action" value="delete_monster"><input type="hidden" name="mkey" value="{key}"><button style="width:100%;padding:8px;background:#c92a2a;color:#fff;border:0;border-radius:8px">🗑️ Удалить</button></form>'''
    html=f'''<div class="wrap" style="padding:15px;color:#000"><h2 style="text-align:center;color:#fff">👑 АДМИН ПАНЕЛЬ</h2><p style="text-align:center;color:green;font-weight:bold">{msg}</p>
    <h3 style="color:#fff">🎁 Выдача</h3><form method="post" style="background:#e8ffd6;padding:12px;border-radius:10px"><input type="hidden" name="action" value="give">Логин: <input name="target_login" placeholder="логин" required>+ Золото: <input name="add_gold" type="number" value="0">+ Серебро: <input name="add_silver" type="number" value="0">+ Рубины: <input name="add_rubin" type="number" value="0">+ Опыт: <input name="add_exp" type="number" value="0"><button class="btn-orange">🎁 ВЫДАТЬ</button></form>
    <h3 style="color:#fff">👹 Добавить монстра</h3><form method="post" style="background:#fff3cd;padding:12px;border-radius:10px"><input type="hidden" name="action" value="add_monster">Ключ: <input name="m_key" placeholder="volk" required>Имя: <input name="m_name" placeholder="Волк" required>Картинка: <input name="m_img" value="ancient_warrior.png">HP: <input name="m_hp" type="number" value="50">Урон мин: <input name="m_dmg_min" type="number" value="2">Урон макс: <input name="m_dmg_max" type="number" value="5">Точность: <input name="m_accuracy" type="number" value="10">Броня: <input name="m_armor" type="number" value="0">Уворот: <input name="m_dodge" type="number" value="8">Блок: <input name="m_block" type="number" value="8">Оглушение: <input name="m_stun" type="number" value="5">Опыт: <input name="m_reward_exp" type="number" value="20">Серебро мин: <input name="m_reward_silver_min" type="number" value="20">Серебро макс: <input name="m_reward_silver_max" type="number" value="70">Золото: <input name="m_reward_gold" type="number" value="2">Рубины: <input name="m_reward_rubin" type="number" value="0">Локация: <select name="m_location">{loc_options}</select><button class="btn-orange">➕ СОЗДАТЬ</button></form>
    <h3 style="color:#fff">👹 Монстры</h3>{monsters_html}<h3 style="color:#fff">👥 Игроки</h3>{players_html}<a href="/game" class="btn-orange">← На главную</a></div>'''
    return render_page(html,False)

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
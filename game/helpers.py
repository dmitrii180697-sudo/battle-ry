import os, json

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(BASE, "data")

def load_json(name):
    try:
        with open(os.path.join(DATA, f"{name}.json"), encoding="utf-8") as f:
            return json.load(f)
    except:
        return {}

def save_json(name, data):
    os.makedirs(DATA, exist_ok=True)
    with open(os.path.join(DATA, f"{name}.json"), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

def norm_item(it):
    it = dict(it)
    if "health" in it and "hp" not in it:
        it["hp"] = it.pop("health")
    for k in ["damage","accuracy","armor","dodge","block","hp","stun","gold","silver","rubin","level"]:
        try: it[k] = int(it.get(k) or 0)
        except: it[k] = 0
    return it

def get_shop():
    raw = load_json("shop") or {}
    return {cat: [norm_item(x) for x in lst] for cat, lst in raw.items()}

def find_item(item_id):
    for cat, lst in get_shop().items():
        for it in lst:
            if str(it.get("id")) == str(item_id):
                it = dict(it); it["cat"] = cat
                return it
    return None

def get_db():
    import psycopg2
    from psycopg2.extras import RealDictCursor
    url = os.environ.get("DATABASE_URL")
    if url:
        if url.startswith("postgres://"):
            url = url.replace("postgres://", "postgresql://", 1)
        return psycopg2.connect(url, cursor_factory=RealDictCursor), True
    import sqlite3
    conn = sqlite3.connect(os.path.join(BASE, "battle.db"))
    conn.row_factory = sqlite3.Row
    return conn, False

def row_to_dict(row):
    if not row: return None
    if isinstance(row, dict): return dict(row)
    return {k: row[k] for k in row.keys()}

def get_player(pid):
    conn, is_pg = get_db(); cur = conn.cursor()
    cur.execute("SELECT * FROM players WHERE id=%s" if is_pg else "SELECT * FROM players WHERE id=?", (pid,))
    r = row_to_dict(cur.fetchone()); cur.close(); conn.close()
    return r

def get_player_by_login(login):
    conn, is_pg = get_db(); cur = conn.cursor()
    cur.execute("SELECT * FROM players WHERE login=%s" if is_pg else "SELECT * FROM players WHERE login=?", (login,))
    r = row_to_dict(cur.fetchone()); cur.close(); conn.close()
    return r

def save_player(p):
    conn, is_pg = get_db(); cur = conn.cursor()
    q = "UPDATE players SET gold=%s,silver=%s,rubin=%s,xp=%s,level=%s,hp=%s,max_hp=%s,inventory=%s,equipped=%s,location=%s WHERE id=%s" if is_pg else "UPDATE players SET gold=?,silver=?,rubin=?,xp=?,level=?,hp=?,max_hp=?,inventory=?,equipped=?,location=? WHERE id=?"
    cur.execute(q, (p["gold"], p["silver"], p["rubin"], p["xp"], p["level"], p["hp"], p["max_hp"], p["inventory"], p["equipped"], p["location"], p["id"]))
    conn.commit(); cur.close(); conn.close()

def calc_stats(p):
    eq = json.loads(p.get("equipped") or "{}")
    st = {"damage": 2, "accuracy": 10, "armor": 0, "dodge": 5, "block": 0, "hp": 0, "stun": 0}
    for cat, item_id in eq.items():
        it = find_item(item_id)
        if not it: continue
        for k in st:
            st[k] += it.get(k, 0)
    return st, eq

def init_db():
    conn, is_pg = get_db(); cur = conn.cursor()
    cur.execute("""
    CREATE TABLE IF NOT EXISTS players (
        id SERIAL PRIMARY KEY, login TEXT UNIQUE, password TEXT,
        gold INT DEFAULT 50, silver INT DEFAULT 0, rubin INT DEFAULT 0,
        xp INT DEFAULT 0, level INT DEFAULT 1,
        hp INT DEFAULT 20, max_hp INT DEFAULT 20,
        inventory TEXT DEFAULT '[]', equipped TEXT DEFAULT '{}',
        location TEXT DEFAULT 'lager', img TEXT DEFAULT 'barbarian_game_size.png'
    )""" if is_pg else """
    CREATE TABLE IF NOT EXISTS players (
        id INTEGER PRIMARY KEY AUTOINCREMENT, login TEXT UNIQUE, password TEXT,
        gold INT DEFAULT 50, silver INT DEFAULT 0, rubin INT DEFAULT 0,
        xp INT DEFAULT 0, level INT DEFAULT 1,
        hp INT DEFAULT 20, max_hp INT DEFAULT 20,
        inventory TEXT DEFAULT '[]', equipped TEXT DEFAULT '{}',
        location TEXT DEFAULT 'lager', img TEXT DEFAULT 'barbarian_game_size.png'
    )""")
    conn.commit(); cur.close(); conn.close()
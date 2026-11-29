import json
from flask import request, session, redirect, render_template_string
from . import admin_bp
from game.helpers import load_json, save_json, get_db, get_player_by_login, norm_item

CATS = ["weapon", "armor", "shield", "potion", "scroll"]

def _row_to_dict(row):
    if not row:
        return None
    if isinstance(row, dict):
        return dict(row)
    return {k: row[k] for k in row.keys()}

def _get_player_by_login(login):
    conn, is_pg = get_db()
    cur = conn.cursor()
    cur.execute(
        "SELECT * FROM players WHERE login=%s" if is_pg else "SELECT * FROM players WHERE login=?",
        (login,)
    )
    row = cur.fetchone()
    cur.close(); conn.close()
    return _row_to_dict(row)

def _is_admin():
    if "uid" not in session:
        return False
    p = _get_player_by_login("admin")
    # проверяем по сессии, а не только по логину admin
    from game.helpers import get_player
    me = get_player(session["uid"])
    return me and me.get("login") == "admin"

def _load_shop():
    raw = load_json("shop") or {}
    for cat in CATS:
        if cat not in raw:
            raw[cat] = []
    return raw

@admin_bp.route("/items")
def items_list():
    if not _is_admin():
        return redirect("/login")
    shop = _load_shop()
    html = ""
    for cat in CATS:
        html += f"<h3>{cat} ({len(shop.get(cat, []))})</h3>"
        for it in shop.get(cat, []):
            html += f"""<div style="background:#fff;border:1px solid #ccc;padding:10px;margin:5px 0;display:flex;gap:10px;align-items:center;color:#000">
            <span style="font-size:24px">{it.get('icon','📦')}</span>
            <div style="flex:1;text-align:left"><b>{it.get('name')} [{it.get('id')}]</b><br>
            <small>⚔️{it.get('damage',0)} 🎯{it.get('accuracy',0)} 🛡️{it.get('armor',0)} 💨{it.get('dodge',0)} 🧱{it.get('block',0)} ❤️{it.get('hp',0)} | {it.get('gold',0)}🪙 {it.get('silver',0)}⚪ {it.get('rubin',0)}💎 | Ур.{it.get('level',1)} | {it.get('location','')}</small></div>
            <a href="/admin/items/edit/{cat}/{it.get('id')}" style="background:#2f5a7a;color:#fff;padding:6px 10px;border-radius:6px;text-decoration:none">Изменить</a>
            <a href="/admin/items/delete/{cat}/{it.get('id')}" onclick="return confirm('Удалить?')" style="background:#c92a2a;color:#fff;padding:6px 10px;border-radius:6px;text-decoration:none">Удалить</a>
            </div>"""
    return render_template_string(f"""
    <div style="max-width:600px;margin:0 auto;font-family:Arial;padding:15px">
    <h2>🛠 Админка — вещи</h2>
    <a href="/game">← Назад</a> |
    <a href="/admin/items/create" style="background:green;color:#fff;padding:8px 14px;border-radius:6px;text-decoration:none">+ Создать вещь</a> |
    <a href="/admin/give" style="background:#ff8c00;color:#fff;padding:8px 14px;border-radius:6px;text-decoration:none">Выдать игроку</a>
    {html}
    </div>""")

@admin_bp.route("/items/create", methods=["GET","POST"])
@admin_bp.route("/items/edit/<cat>/<item_id>", methods=["GET","POST"])
def items_edit(cat=None, item_id=None):
    if not _is_admin():
        return redirect("/login")
    shop = _load_shop()
    item = None
    if cat and item_id:
        for it in shop.get(cat, []):
            if str(it.get("id")) == str(item_id):
                item = it
                break
    if request.method == "POST":
        f = request.form
        new_item = {
            "id": f.get("id","").strip(),
            "name": f.get("name","").strip(),
            "icon": f.get("icon","📦"),
            "damage": int(f.get("damage") or 0),
            "accuracy": int(f.get("accuracy") or 0),
            "armor": int(f.get("armor") or 0),
            "dodge": int(f.get("dodge") or 0),
            "block": int(f.get("block") or 0),
            "hp": int(f.get("hp") or 0),
            "stun": int(f.get("stun") or 0),
            "gold": int(f.get("gold") or 0),
            "silver": int(f.get("silver") or 0),
            "rubin": int(f.get("rubin") or 0),
            "level": int(f.get("level") or 1),
            "location": f.get("location","").strip(),
        }
        new_cat = f.get("cat","weapon")
        # удалить старую версию если редактируем
        if cat and item_id:
            shop[cat] = [x for x in shop.get(cat, []) if str(x.get("id")) != str(item_id)]
        # если такой id уже есть в новой категории — заменить
        shop[new_cat] = [x for x in shop.get(new_cat, []) if str(x.get("id")) != str(new_item["id"])]
        shop[new_cat].append(new_item)
        save_json("shop", shop)
        return redirect("/admin/items")
    it = item or {"id":"","name":"","icon":"📦","damage":0,"accuracy":0,"armor":0,"dodge":0,"block":0,"hp":0,"stun":0,"gold":0,"silver":0,"rubin":0,"level":1,"location":""}
    cat_opts = "".join([f'<option value="{c}" {"selected" if c==(cat or "weapon") else ""}>{c}</option>' for c in CATS])
    fields = ""
    for k in ["id","name","icon","damage","accuracy","armor","dodge","block","hp","stun","gold","silver","rubin","level","location"]:
        fields += f'<label>{k}: <input name="{k}" value="{it.get(k,"")}" style="width:100%;padding:8px;margin:4px 0"></label><br>'
    return render_template_string(f"""
    <div style="max-width:480px;margin:0 auto;font-family:Arial;padding:15px">
    <h2>{'Изменить' if item else 'Создать'} вещь</h2>
    <form method="post">
    Категория: <select name="cat" style="width:100%;padding:8px">{cat_opts}</select><br>
    {fields}
    <button style="width:100%;padding:12px;background:green;color:#fff;border:0;border-radius:8px">СОХРАНИТЬ</button>
    </form><a href="/admin/items">← Назад</a></div>""")

@admin_bp.route("/items/delete/<cat>/<item_id>")
def items_delete(cat, item_id):
    if not _is_admin():
        return redirect("/login")
    shop = _load_shop()
    shop[cat] = [x for x in shop.get(cat, []) if str(x.get("id")) != str(item_id)]
    save_json("shop", shop)
    return redirect("/admin/items")

@admin_bp.route("/give", methods=["GET","POST"])
def give():
    if not _is_admin():
        return redirect("/login")
    shop = _load_shop()
    if request.method == "POST":
        login = request.form.get("login","").strip()
        item_id = request.form.get("item_id","").strip()
        p = _get_player_by_login(login)
        if not p:
            return f"Игрок {login} не найден! <a href='/admin/give'>Назад</a>"
        # найти категорию вещи
        found_cat = None
        for cat, lst in shop.items():
            for it in lst:
                if str(it.get("id")) == str(item_id):
                    found_cat = cat
                    break
        if not found_cat:
            return f"Вещь {item_id} не найдена! <a href='/admin/give'>Назад</a>"
        conn, is_pg = get_db()
        cur = conn.cursor()
        inv = json.loads(p.get("inventory") or "[]")
        inv.append({"id": item_id, "cat": found_cat})
        cur.execute("UPDATE players SET inventory=%s WHERE id=%s" if is_pg else "UPDATE players SET inventory=? WHERE id=?", (json.dumps(inv), p["id"]))
        conn.commit(); cur.close(); conn.close()
        return f"Выдано {item_id} игроку {login}! <a href='/admin/items'>Назад</a>"
    opts = ""
    for cat, lst in shop.items():
        for it in lst:
            opts += f'<option value="{it.get("id")}">{cat} — {it.get("name")} [{it.get("id")}]</option>'
    return render_template_string(f"""
    <div style="max-width:480px;margin:0 auto;font-family:Arial;padding:15px">
    <h2>🎁 Выдать вещь</h2>
    <form method="post">
    Логин: <input name="login" required style="width:100%;padding:10px;margin:5px 0"><br>
    Вещь: <select name="item_id" style="width:100%;padding:10px">{opts}</select><br>
    <button style="width:100%;padding:12px;background:#ff8c00;color:#fff;border:0;border-radius:8px;margin-top:10px">ВЫДАТЬ</button>
    </form><a href="/admin/items">← Назад</a></div>""")
import json
from flask import session, redirect, render_template_string
from . import game_bp
from .helpers import load_json, get_player, save_player, calc_stats, find_item, get_shop

@game_bp.route("/game")
def game():
    if "uid" not in session: return redirect("/login")
    p = get_player(session["uid"]); st, _ = calc_stats(p)
    locs = load_json("locations")
    loc_html = "".join([f"<a href='/location/{k}' style='display:block;background:#243752;color:#fff;padding:12px;margin:6px 0;border-radius:8px;text-decoration:none'>{v.get('name',k)}</a>" for k,v in locs.items()])
    admin_link = "<a href='/admin/items' style='display:block;background:#c92a2a;color:#fff;padding:12px;border-radius:8px;text-decoration:none;margin-top:10px'>🛠 АДМИНКА</a>" if p["login"]=="admin" else ""
    return render_template_string(f"""
    <div style="max-width:420px;margin:0 auto;background:#0b131e;color:#fff;min-height:100vh;padding:15px;font-family:Arial">
    <h2 style="text-align:center">⚔️ {p['login']} | {p['level']} ур.</h2>
    <p style="text-align:center">❤️ {p.get('hp',100)}/{p.get('max_hp', p.get('hp',100))} | 💰 {p.get('gold',0)} | ⭐ {p.get('level',1)} ({p.get('xp',0)}/{p.get('xp_next',100)}) | ⚔️ {p.get('attack',10)} | 🛡️ {p.get('defense',0)}</p>
    <p style="text-align:center;font-size:13px">⚔️ {st['damage']} | 🎯 {st['accuracy']} | 🛡️ {st['armor']} | 💨 {st['dodge']} | 🧱 {st['block']}</p>
    <a href="/promysel" style="display:block;background:#d99b38;color:#fff;text-align:center;padding:14px;border-radius:9px;text-decoration:none;font-weight:bold">🌲 ПРОМЫСЕЛ — В БОЙ</a>
    <a href="/shop" style="display:block;background:#2f5a7a;color:#fff;text-align:center;padding:12px;border-radius:9px;text-decoration:none;margin-top:8px">🛒 Магазин</a>
    <a href="/inventory" style="display:block;background:#4a3525;color:#fff;text-align:center;padding:12px;border-radius:9px;text-decoration:none;margin-top:8px">🎒 Инвентарь</a>
    <a href="/pvp" style="display:block;background:#7a1fa2;color:#fff;text-align:center;padding:12px;border-radius:9px;text-decoration:none;margin-top:8px">⚔️ Арена PvP</a>
    <h3>📍 Локации</h3>{loc_html}{admin_link}</div>""")

@game_bp.route("/location/<loc>")
def location_page(loc):
    if "uid" not in session: return redirect("/login")
    p = get_player(session["uid"]); p["location"] = loc; save_player(p)
    return redirect("/game")

@game_bp.route("/shop")
def shop_page():
    if "uid" not in session: return redirect("/login")
    p = get_player(session["uid"]); shop = get_shop()
    html = ""
    for cat, lst in shop.items():
        for it in lst:
            if it.get("location") and it["location"] != p["location"] and it["location"] != "": continue
            if it.get("level",1) > p["level"]: continue
            html += f"""<div style="background:#fdf6c8;border:2px solid #8a6a3d;border-radius:10px;padding:10px;margin:6px 0;display:flex;gap:8px;align-items:center;color:#000">
            <span style="font-size:28px">{it.get('icon','📦')}</span><div style="flex:1;text-align:left"><b>{it.get('name')}</b><br><small>⚔️{it.get('damage')} 🎯{it.get('accuracy')} 🛡️{it.get('armor')} 💨{it.get('dodge')} 🧱{it.get('block')} ❤️{it.get('hp')} | {it.get('gold')}🪙 {it.get('silver')}⚪ {it.get('rubin')}💎 | Ур.{it.get('level')}</small></div>
            <a href="/buy/{it.get('id')}" style="background:green;color:#fff;padding:8px 12px;border-radius:6px;text-decoration:none;font-weight:bold">КУПИТЬ</a></div>"""
    return render_template_string(f"<div style='max-width:480px;margin:0 auto;background:#e8d6a8;min-height:100vh;padding:15px;font-family:Arial'><h2 style='text-align:center'>🛒 Магазин — {p['location']}</h2><p style='text-align:center'>🪙 {p['gold']} ⚪ {p['silver']} 💎 {p['rubin']}</p><a href='/game'>← Назад</a>{html or '<p>Пусто</p>'}</div>")

@game_bp.route("/buy/<item_id>")
def buy(item_id):
    if "uid" not in session: return redirect("/login")
    p = get_player(session["uid"]); it = find_item(item_id)
    if not it: return "Нет такой вещи <a href='/shop'>Назад</a>"
    if p["gold"] < it["gold"] or p["silver"] < it["silver"] or p["rubin"] < it["rubin"]:
        return "Не хватает денег! <a href='/shop'>Назад</a>"
    p["gold"] -= it["gold"]; p["silver"] -= it["silver"]; p["rubin"] -= it["rubin"]
    inv = json.loads(p["inventory"] or "[]"); inv.append({"id": it["id"], "cat": it["cat"]}); p["inventory"] = json.dumps(inv)
    save_player(p); return redirect("/inventory")

@game_bp.route("/inventory")
def inventory():
    if "uid" not in session: return redirect("/login")
    p = get_player(session["uid"]); inv = json.loads(p["inventory"] or "[]"); eq = json.loads(p["equipped"] or "{}")
    html = ""
    for entry in inv:
        it = find_item(entry.get("id"))
        if not it: continue
        worn = " ✅ НАДЕТО" if eq.get(it["cat"]) == it["id"] else ""
        html += f"""<div style="background:#fff;border:2px solid #8a6a3d;border-radius:10px;padding:10px;margin:6px 0;display:flex;gap:8px;align-items:center;color:#000">
        <span style="font-size:28px">{it.get('icon','📦')}</span><div style="flex:1;text-align:left"><b>{it.get('name')}{worn}</b><br><small>{it['cat']} | ⚔️{it.get('damage')} 🛡️{it.get('armor')} ❤️{it.get('hp')}</small></div>
        <a href="/equip/{it['cat']}/{it['id']}" style="background:#ff8c00;color:#fff;padding:8px;border-radius:6px;text-decoration:none">НАДЕТЬ</a></div>"""
    return render_template_string(f"<div style='max-width:480px;margin:0 auto;background:#e8d6a8;min-height:100vh;padding:15px;font-family:Arial'><h2>🎒 Инвентарь</h2><a href='/game'>← Назад</a>{html or '<p>Пусто. Купи что-нибудь в магазине.</p>'}</div>")

@game_bp.route("/equip/<cat>/<item_id>")
def equip(cat, item_id):
    if "uid" not in session: return redirect("/login")
    p = get_player(session["uid"]); eq = json.loads(p["equipped"] or "{}"); eq[cat] = item_id; p["equipped"] = json.dumps(eq)
    st, _ = calc_stats(p); p["max_hp"] = 20 + (p["level"]-1)*5 + st["hp"]; p["hp"] = min(p["hp"], p["max_hp"])
    save_player(p); return redirect("/inventory")
import json, random
from flask import request, session, redirect, jsonify, render_template
from . import game_bp
from .helpers import load_json, get_player, save_player, calc_stats

@game_bp.route("/promysel")
def promysel():
    if "uid" not in session: return redirect("/login")
    mons = load_json("monsters")
    html = ""
    for mid, m in mons.items():
        html += f"""<a href="/battle/{mid}" style="display:block;background:#243752;color:#fff;padding:14px;margin:8px 0;border-radius:10px;text-decoration:none">
        <b>{m.get('name',mid)}</b> — ❤️ {m.get('hp')} | ⚔️ {m.get('damage')} | {m.get('gold',0)}🪙 {m.get('silver',0)}⚪ {m.get('rubin',0)}💎 {m.get('xp',0)} XP</a>"""
    return f"<div style='max-width:420px;margin:0 auto;background:#0b131e;color:#fff;min-height:100vh;padding:15px;font-family:Arial'><h2>🌲 Промысел</h2><a href='/game' style='color:#fceabb'>← Назад</a>{html}</div>"

@game_bp.route("/battle/<mid>")
def battle(mid):
    if "uid" not in session: return redirect("/login")
    p = get_player(session["uid"])
    m = load_json("monsters").get(mid)
    if not m: return redirect("/promysel")
    session["battle"] = {
        "mid": mid,
        "enemy_hp": int(m.get("hp", 20)),
        "enemy_max": int(m.get("hp", 20)),
        "my_hp": int(p["hp"]),
        "my_max": int(p["max_hp"]),
        "hit_cnt": 0, "super_used": 0, "shield": False,
    }
    session.modified = True
    return render_template("battle.html",
        lvl=p["level"], enemy_type=m.get("name"), enemy_img=m.get("img","ancient_warrior.png"),
        player_img=p.get("img","barbarian_game_size.png"),
        my_hp=p["hp"], my_max_hp=p["max_hp"], my_per=100,
        enemy_hp=m.get("hp"), enemy_max=m.get("hp"), enemy_per=100,
        hit_cnt=0, super_used=0, need_for_next=5)

@game_bp.route("/fight_battle", methods=["POST"])
def fight_battle():
    if "uid" not in session: return jsonify({"status":"redirect","url":"/login"})
    p = get_player(session["uid"])
    b = session.get("battle")
    if not b: return jsonify({"status":"redirect","url":"/promysel"})
    m = load_json("monsters").get(b["mid"], {})
    st, _ = calc_stats(p)
    act = (request.json or {}).get("m", "hit")
    dmg_to_enemy = 0
    dmg_to_me = 0

    if act == "hit":
        b["hit_cnt"] += 1
        hit_chance = 70 + st["accuracy"] - int(m.get("dodge", 5))
        missed = random.randint(1, 100) > max(20, min(95, hit_chance))
        if not missed:
            crit = random.randint(1, 100) <= 10
            dmg_to_enemy = (st["damage"] + random.randint(0, 3)) * (2 if crit else 1)
            b["enemy_hp"] = max(0, b["enemy_hp"] - dmg_to_enemy)

    elif act == "super":
        if b["hit_cnt"] >= 5 and b["super_used"] < 4:
            b["super_used"] += 1
            b["hit_cnt"] = 0
            dmg_to_enemy = (st["damage"] + 10) * 2
            b["enemy_hp"] = max(0, b["enemy_hp"] - dmg_to_enemy)
        else:
            return jsonify({"enemy_hp":b["enemy_hp"],"enemy_max":b["enemy_max"],"my_hp":b["my_hp"],"my_max":b["my_max"],
                "hit_cnt":b["hit_cnt"],"super_used":b["super_used"],"need_for_next":max(0,5-b["hit_cnt"]),
                "last_dmg":0,"edmg":0,"finished":False})

    elif act == "shield":
        b["shield"] = True

    elif act == "potion":
        heal = 10 + p["level"] * 2
        b["my_hp"] = min(b["my_max"], b["my_hp"] + heal)
        dmg_to_me = -heal

    if b["enemy_hp"] <= 0:
        rg, rs, rr = int(m.get("gold",0)), int(m.get("silver",0)), int(m.get("rubin",0))
        p["gold"] += rg; p["silver"] += rs; p["rubin"] += rr; p["xp"] += int(m.get("xp",0))
        while p["xp"] >= p["level"] * 100:
            p["xp"] -= p["level"] * 100; p["level"] += 1; p["max_hp"] += 5
        p["hp"] = b["my_hp"] if b["my_hp"] > 0 else 1
        save_player(p)
        session.pop("battle", None)
        return jsonify({"enemy_hp":0,"enemy_max":b["enemy_max"],"my_hp":b["my_hp"],"my_max":b["my_max"],
            "hit_cnt":b["hit_cnt"],"super_used":b["super_used"],"need_for_next":0,
            "last_dmg":dmg_to_enemy,"edmg":0,"finished":True,"is_win":True,
            "reward_g":rg,"reward_s":rs,"reward_r":rr})

    if act in ("hit","super","shield","enemy_turn"):
        dmg_list = m.get("dmg", [2,4])
        if isinstance(dmg_list, list) and len(dmg_list) == 2:
            raw = int(m.get("damage",3)) + random.randint(int(dmg_list[0]), int(dmg_list[1]))
        else:
            raw = int(m.get("damage",3)) + random.randint(0,2)
        if b.get("shield"):
            raw = 0; b["shield"] = False
        else:
            if random.randint(1,100) <= st["block"]: raw = 0
            else:
                raw = max(0, raw - st["armor"])
                if random.randint(1,100) <= st["dodge"]: raw = 0
        dmg_to_me = raw
        b["my_hp"] = max(0, b["my_hp"] - dmg_to_me)
        if b["my_hp"] <= 0:
            p["hp"] = 1; save_player(p)
            session.pop("battle", None)
            return jsonify({"enemy_hp":b["enemy_hp"],"enemy_max":b["enemy_max"],"my_hp":0,"my_max":b["my_max"],
                "hit_cnt":b["hit_cnt"],"super_used":b["super_used"],"need_for_next":0,
                "last_dmg":dmg_to_enemy,"edmg":dmg_to_me,"finished":True,"is_win":False,
                "reward_g":0,"reward_s":0,"reward_r":0})

    p["hp"] = b["my_hp"]; save_player(p)
    session["battle"] = b; session.modified = True
    return jsonify({"enemy_hp":b["enemy_hp"],"enemy_max":b["enemy_max"],"my_hp":b["my_hp"],"my_max":b["my_max"],
        "hit_cnt":b["hit_cnt"],"super_used":b["super_used"],"need_for_next":max(0,5-b["hit_cnt"]),
        "last_dmg":dmg_to_enemy,"edmg":dmg_to_me,"finished":False})

@game_bp.route("/raid_state")
def raid_state():
    return jsonify({"active": False, "my_turn": True, "finished": False})
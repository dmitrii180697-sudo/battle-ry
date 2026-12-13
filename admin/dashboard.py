from flask import render_template_string, session
from . import admin_bp
from .items import _is_admin, _get_all_players, _load_json, CSS, _nav

@admin_bp.route("/players")
def admin_players():
    if not _is_admin():
        return "⛔ Нет доступа"
    players = _get_all_players()
    rows = ""
    for p in players:
        prem = "👑" if (p.get("premium_until") or 0) > 0 else ""
        rows += f"""
        <div class="card">
            <b>{prem} {p.get('name')} (@{p.get('login')}) — ID {p.get('id')}</b><br>
            <span class="small">Ур. {p.get('level')} | XP {p.get('exp')} | HP {p.get('hp')} | Побед {p.get('wins')} / Поражений {p.get('losses')}</span><br>
            <span class="small">💎 {p.get('rubin')} 🪙 {p.get('gold')} ⚪ {p.get('silver')}</span>
        </div>
        """
    html = f"{CSS}<div class='wrap'>{_nav()}<h2>👥 Игроки — {len(players)}</h2>{rows}<a href='/admin'>← Назад</a></div>"
    return render_template_string(html)

@admin_bp.route("/monsters")
def admin_monsters():
    if not _is_admin():
        return "⛔ Нет доступа"
    monsters = _load_json("monsters")
    rows = ""
    for key, m in monsters.items():
        rows += f"""
        <div class="card">
            <b>👹 {m.get('name')} ({key})</b><br>
            <span class="small">ХП {m.get('hp')} | Урон {m.get('damage')} | Точность {m.get('accuracy')} | Броня {m.get('armor')} | Уворот {m.get('evasion')} | Оглушение {m.get('stun')}</span><br>
            <span class="small">Награда: {m.get('gold',0)}🪙 {m.get('silver',0)}⚪ {m.get('rubin',0)}💎 | Опыт {m.get('exp',0)} | Локация {m.get('location','-')}</span>
        </div>
        """
    html = f"{CSS}<div class='wrap'>{_nav()}<h2>👹 Монстры — {len(monsters)}</h2><p style='text-align:center' class='small'>Редактировать монстров — в главной админке /admin</p>{rows}<a href='/admin'>← Назад</a></div>"
    return render_template_string(html)
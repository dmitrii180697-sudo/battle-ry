from flask import session, redirect, render_template
from . import pvp_bp

@pvp_bp.route("/pvp")
def pvp():
    if "uid" not in session: return redirect("/login")
    return render_template("pvp/arena.html", open_count=0, current_count=0, tourney_count=0, raids_count=0)

@pvp_bp.route("/pvp/duel")
def pvp_duel():
    if "uid" not in session: return redirect("/login")
    return "Дуэли скоро! <a href='/pvp'>Назад</a>"

@pvp_bp.route("/pvp/<path:_rest>")
def pvp_rest(_rest):
    if "uid" not in session: return redirect("/login")
    return "Этот режим скоро! <a href='/pvp'>Назад</a>"
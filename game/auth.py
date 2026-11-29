from flask import request, session, redirect, render_template_string
from . import game_bp
from .helpers import get_db, get_player_by_login

@game_bp.route("/register", methods=["GET","POST"])
def register():
    if request.method == "POST":
        login = request.form.get("login","").strip()
        pw = request.form.get("password","").strip()
        if not login or not pw:
            return "Заполни логин и пароль! <a href='/register'>Назад</a>"
        if get_player_by_login(login):
            return "Такой логин уже есть! <a href='/login'>Войти</a>"
        conn, is_pg = get_db(); cur = conn.cursor()
        cur.execute("INSERT INTO players (login,password) VALUES (%s,%s) RETURNING id" if is_pg else "INSERT INTO players (login,password) VALUES (?,?)", (login,pw))
        pid = cur.fetchone()["id"] if is_pg else cur.lastrowid
        conn.commit(); cur.close(); conn.close()
        session["uid"] = pid
        return redirect("/game")
    return render_template_string("""
    <div style="max-width:360px;margin:40px auto;text-align:center;font-family:Arial">
    <h2>⚔️ Регистрация</h2>
    <form method="post"><input name="login" placeholder="Логин" required style="width:100%;padding:12px;margin:5px 0"><br>
    <input name="password" type="password" placeholder="Пароль" required style="width:100%;padding:12px;margin:5px 0"><br>
    <button style="width:100%;padding:12px;background:green;color:#fff;border:0;border-radius:8px;font-weight:bold">ИГРАТЬ</button></form>
    <a href="/login">Уже есть аккаунт</a></div>""")

@game_bp.route("/login", methods=["GET","POST"])
def login():
    if request.method == "POST":
        p = get_player_by_login(request.form.get("login","").strip())
        if p and p["password"] == request.form.get("password",""):
            session["uid"] = p["id"]; return redirect("/game")
        return "Неверный логин/пароль! <a href='/login'>Назад</a>"
    return render_template_string("""
    <div style="max-width:360px;margin:40px auto;text-align:center;font-family:Arial">
    <h2>⚔️ Вход</h2>
    <form method="post"><input name="login" placeholder="Логин" required style="width:100%;padding:12px;margin:5px 0"><br>
    <input name="password" type="password" placeholder="Пароль" required style="width:100%;padding:12px;margin:5px 0"><br>
    <button style="width:100%;padding:12px;background:#2e7d32;color:#fff;border:0;border-radius:8px;font-weight:bold">ВОЙТИ</button></form>
    <a href="/register">Регистрация</a></div>""")

@game_bp.route("/logout")
def logout():
    session.clear(); return redirect("/login")
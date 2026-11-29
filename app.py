import os
from flask import Flask, redirect

def create_app():
    app = Flask(__name__)
    app.secret_key = os.environ.get("SECRET_KEY", "battle-secret-key-123")

    from game import game_bp
    from pvp import pvp_bp
    from admin import admin_bp

    app.register_blueprint(game_bp)
    app.register_blueprint(pvp_bp)
    app.register_blueprint(admin_bp)

    @app.route("/")
    def index():
        return redirect("/game")

    return app

app = create_app()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=True)
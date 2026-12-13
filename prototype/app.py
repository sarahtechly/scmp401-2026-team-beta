from flask import Flask
from db import init_db
from seed import seed
from errors import register_error_handlers
from auth import auth_bp, add_security_headers
from admin import admin_bp
from audit_routes import audit_bp
from bank import bank_bp

def create_app():
    app = Flask(__name__, static_folder="static", static_url_path="")
    for bp in (auth_bp, bank_bp, admin_bp, audit_bp):
        app.register_blueprint(bp, url_prefix="/api/v1")
    register_error_handlers(app)
    add_security_headers(app)
    seed(init_db())

    @app.get("/")
    def index():
        return app.send_static_file("index.html")
    return app

if __name__ == "__main__":
    create_app().run(port=5000, debug=False)

from flask import Flask, jsonify, render_template

from admin.routes import bp as admin_bp
from auth.routes import bp as auth_bp
from config import load_config
from pharmacy.routes import bp as pharmacy_bp
from reservations.routes import bp as reservations_bp
from search.routes import bp as search_bp
from shared import db, document_storage, security


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.from_mapping(load_config())
    if test_config is not None:
        app.config.update(test_config)

    key = app.config["SECRET_KEY"]
    if (
        not isinstance(key, str)
        or len(key) < 32
        or key != key.strip()
        or key == "replace_with_random_secret"
    ):
        raise RuntimeError("Set SECRET_KEY to a randomly generated value of at least 32 characters.")

    db.init_app(app)
    security.init_app(app)
    document_storage.init_app(app)
    for blueprint in (search_bp, auth_bp, pharmacy_bp, admin_bp, reservations_bp):
        app.register_blueprint(blueprint)

    @app.get("/health")
    def health():
        return jsonify(status="healthy", service="dawak")

    @app.errorhandler(400)
    @app.errorhandler(401)
    @app.errorhandler(403)
    @app.errorhandler(404)
    @app.errorhandler(409)
    @app.errorhandler(503)
    def page_error(error):
        return render_template("components/error.html", error=error), error.code

    return app


if __name__ == "__main__":
    create_app().run(host="127.0.0.1", port=5000)

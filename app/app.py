import mimetypes

from flask import Flask, jsonify, render_template
from werkzeug.exceptions import SecurityError

from admin.routes import bp as admin_bp
from auth.routes import bp as auth_bp
from config import load_config
from pharmacy.routes import bp as pharmacy_bp
from reservations.routes import bp as reservations_bp
from search.routes import bp as search_bp
from shared import db, document_storage, security
from shared.admin_bootstrap import bootstrap_admin


def create_app(test_config=None):
    mimetypes.add_type("image/webp", ".webp")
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
    app.cli.add_command(bootstrap_admin)
    security.init_app(app)
    document_storage.init_app(app)
    for blueprint in (search_bp, auth_bp, pharmacy_bp, admin_bp, reservations_bp):
        app.register_blueprint(blueprint)

    if app.config["MCP_ENABLED"]:
        from assistant_agent import ui
        from assistant_api import bridge, issue_token

        app.register_blueprint(ui)
        app.register_blueprint(bridge)
        app.cli.add_command(issue_token)

    @app.get("/health")
    def health():
        return jsonify(status="healthy", service="dawak")

    @app.get("/ready")
    def readiness():
        ready = db.is_ready()
        return jsonify(status="ready" if ready else "unavailable"), 200 if ready else 503

    @app.errorhandler(SecurityError)
    def invalid_host(error):
        # URL generation is unavailable after host validation rejects the request.
        return jsonify(error="Invalid request host."), 400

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

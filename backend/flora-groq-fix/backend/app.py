"""Flora Flask Application Entrypoint."""
from pathlib import Path
from flask import Flask, jsonify, send_from_directory
from flask_cors import CORS

from config import Config
from db import init_db
from routes_auth import auth_bp
from routes_care import care_bp
from routes_plants import plants_bp
from routes_social_ai import social_ai_bp

FRONTEND_DIST = Path(__file__).resolve().parent.parent / "frontend" / "dist"


def create_app() -> Flask:
    app = Flask(__name__, static_folder=None)
    app.config["MAX_CONTENT_LENGTH"] = Config.MAX_UPLOAD_BYTES
    CORS(app, resources={r"/api/*": {"origins": "*"}})

    init_db()

    app.register_blueprint(auth_bp)
    app.register_blueprint(plants_bp)
    app.register_blueprint(care_bp)
    app.register_blueprint(social_ai_bp)

    @app.get("/uploads/<path:filename>")
    def serve_upload(filename: str):
        return send_from_directory(str(Config.UPLOAD_DIR), filename)

    @app.get("/")
    @app.get("/<path:path>")
    def serve_frontend(path: str = ""):
        if path.startswith("api/") or path == "api":
            return jsonify({"error": "API endpoint not found."}), 404
        if FRONTEND_DIST.exists():
            candidate = FRONTEND_DIST / path
            if path and candidate.is_file():
                return send_from_directory(str(FRONTEND_DIST), path)
            index_file = FRONTEND_DIST / "index.html"
            if index_file.is_file():
                return send_from_directory(str(FRONTEND_DIST), "index.html")
        return jsonify({"error": "Frontend build not found. Run 'npm.cmd run build' in frontend/ or open http://localhost:5173."}), 404

    @app.errorhandler(413)
    def too_large(_err):
        return jsonify({"error": "Uploaded image exceeds maximum allowed size (10 MB)."}), 413

    return app


app = create_app()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)

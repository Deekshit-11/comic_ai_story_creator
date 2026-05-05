from flask import Flask
from config import Config
import os


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)

    # Ensure required directories exist
    for folder in ['app/cache', 'app/data', 'app/exports']:
        os.makedirs(folder, exist_ok=True)

    # Register blueprints
    from app.routes.web_routes import web_bp
    from app.routes.api_routes import api_bp
    from app.routes.advanced_api_routes import advanced_api_bp

    app.register_blueprint(web_bp)
    app.register_blueprint(api_bp, url_prefix='/api')
    app.register_blueprint(advanced_api_bp, url_prefix='/api/v2')

    return app


from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager
from flask_migrate import Migrate
import os
import google.generativeai as genai
import logging

db = SQLAlchemy()
login_manager = LoginManager()
migrate = Migrate()

def create_app():
    from dotenv import load_dotenv
    load_dotenv()
    app = Flask(__name__)
    app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY')
    app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///db.sqlite'
    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
    app.config['SESSION_COOKIE_SAMESITE'] = 'None'
    app.config['SESSION_COOKIE_SECURE'] = True

    # Logging Configuration
    logging.basicConfig(filename='flask.log', 
                        level=logging.INFO,
                        format=f'%(asctime)s %(levelname)s %(name)s %(threadName)s : %(message)s')


    # Configure Gemini API
    gemini_api_key = os.getenv("GEMINI_API_KEY")
    if gemini_api_key and "YOUR_API_KEY" not in gemini_api_key:
        try:
            genai.configure(api_key=gemini_api_key)
            logging.info("Gemini API key configured successfully.")
        except Exception as e:
            logging.error(f"Error configuring Gemini API: {e}")
    else:
        logging.warning("GEMINI_API_KEY is not set or is a placeholder.")

    db.init_app(app)
    login_manager.init_app(app)
    migrate.init_app(app, db)
    login_manager.login_view = 'auth_bp.login'

    from .models import User

    @login_manager.user_loader
    def load_user(user_id):
        return User.query.get(int(user_id))

    from .routes.main import main_bp
    from .routes.auth import auth_bp
    from .routes.user import user_bp
    from .routes.syllabus import syllabus_bp
    from .routes.script import script_bp

    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(user_bp)
    app.register_blueprint(syllabus_bp)
    app.register_blueprint(script_bp)

    return app

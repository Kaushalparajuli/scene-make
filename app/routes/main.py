
from flask import Blueprint, render_template, redirect, url_for
from flask_login import current_user

main_bp = Blueprint('main_bp', __name__, template_folder='templates')

@main_bp.route('/')
def index():
    if current_user.is_authenticated:
        return redirect(url_for('main_bp.dashboard'))
    return render_template('index.html', user=current_user)

@main_bp.route('/dashboard')
def dashboard():
    return render_template('dashboard.html', user=current_user)

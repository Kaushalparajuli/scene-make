
from flask import Blueprint, render_template, redirect, url_for, flash
from werkzeug.security import generate_password_hash
from flask_login import login_required, current_user
from ..models import User
from .. import db
from ..forms import UserForm

user_bp = Blueprint('user_bp', __name__)

@user_bp.route('/users')
@login_required
def users():
    users = User.query.all()
    return render_template('users/users.html', users=users, user=current_user)


@user_bp.route('/add_user', methods=['GET', 'POST'])
@login_required
def add_user():
    form = UserForm()
    if form.validate_on_submit():
        user = User.query.filter_by(username=form.username.data).first()
        if user:
            flash('Username already exists')
            return redirect(url_for('user_bp.add_user'))
        new_user = User(username=form.username.data, password=generate_password_hash(form.password.data, method='pbkdf2:sha256'))
        db.session.add(new_user)
        db.session.commit()
        return redirect(url_for('user_bp.users'))
    return render_template('users/user_form.html', form=form, title='Add User', user=current_user)

@user_bp.route('/edit_user/<int:user_id>', methods=['GET', 'POST'])
@login_required
def edit_user(user_id):
    user = User.query.get_or_404(user_id)
    form = UserForm(obj=user)
    if form.validate_on_submit():
        user.username = form.username.data
        user.password = generate_password_hash(form.password.data, method='pbkdf2:sha256')
        db.session.commit()
        return redirect(url_for('user_bp.users'))
    return render_template('users/user_form.html', form=form, title='Edit User', user=current_user)

@user_bp.route('/delete_user/<int:user_id>', methods=['POST'])
@login_required
def delete_user(user_id):
    user = User.query.get_or_404(user_id)
    db.session.delete(user)
    db.session.commit()
    return redirect(url_for('user_bp.users'))

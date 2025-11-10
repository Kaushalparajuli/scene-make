from flask import Blueprint, render_template, redirect, url_for, request, flash, jsonify
from werkzeug.security import generate_password_hash, check_password_hash
from flask_login import login_user, logout_user, login_required, current_user
from .models import User, Syllabus, Script
from . import db
from .forms import UserForm, SyllabusForm, ScriptForm
import google.generativeai as genai
import os
from dotenv import load_dotenv

load_dotenv()

main = Blueprint('main', __name__)

genai.configure(api_key=os.getenv("GEMINI_API_KEY"))

@main.route('/')
def index():
    if current_user.is_authenticated:
        return redirect(url_for('main.dashboard'))
    return render_template('index.html')

@main.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('main.dashboard'))
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        remember = True if request.form.get('remember') else False
        user = User.query.filter_by(username=username).first()
        if user and check_password_hash(user.password, password):
            login_user(user, remember=remember)
            next_page = request.form.get('next')
            if next_page:
                return redirect(next_page)
            return redirect(url_for('main.dashboard'))
        else:
            flash('Invalid username or password')
    return render_template('login.html')

@main.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('main.dashboard'))
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        
        if not username or not password:
            flash('Username and password are required.')
            return redirect(url_for('main.register'))

        user = User.query.filter_by(username=username).first()
        if user:
            flash('Username already exists')
            return redirect(url_for('main.register'))

        new_user = User(username=username, password=generate_password_hash(password, method='pbkdf2:sha256'))
        db.session.add(new_user)
        db.session.commit()
        
        login_user(new_user)

        flash('Register successfully.', 'success')

        return redirect(url_for('main.dashboard'))
    return render_template('register.html')


@main.route('/dashboard')
@login_required
def dashboard():
    return render_template('dashboard.html', user=current_user)

@main.route('/users')
@login_required
def users():
    users = User.query.all()
    return render_template('users/users.html', users=users, user=current_user)


@main.route('/add_user', methods=['GET', 'POST'])
@login_required
def add_user():
    form = UserForm()
    if form.validate_on_submit():
        user = User.query.filter_by(username=form.username.data).first()
        if user:
            flash('Username already exists')
            return redirect(url_for('main.add_user'))
        new_user = User(username=form.username.data, password=generate_password_hash(form.password.data, method='pbkdf2:sha256'))
        db.session.add(new_user)
        db.session.commit()
        return redirect(url_for('main.users'))
    return render_template('users/user_form.html', form=form, title='Add User', user=current_user)

@main.route('/edit_user/<int:user_id>', methods=['GET', 'POST'])
@login_required
def edit_user(user_id):
    user = User.query.get_or_404(user_id)
    form = UserForm(obj=user)
    if form.validate_on_submit():
        user.username = form.username.data
        user.password = generate_password_hash(form.password.data, method='pbkdf2:sha256')
        db.session.commit()
        return redirect(url_for('main.users'))
    return render_template('users/user_form.html', form=form, title='Edit User', user=current_user)

@main.route('/delete_user/<int:user_id>', methods=['POST'])
@login_required
def delete_user(user_id):
    user = User.query.get_or_404(user_id)
    db.session.delete(user)
    db.session.commit()
    return redirect(url_for('main.users'))

@main.route('/syllabus')
@login_required
def syllabus():
    syllabus = Syllabus.query.filter(Syllabus.parent_id == None).all()
    return render_template('syllabus.html', syllabus=syllabus, user=current_user)

@main.route('/add_syllabus', methods=['GET', 'POST'])
@login_required
def add_syllabus():
    form = SyllabusForm()
    parent_id = request.args.get('parent_id')
    if form.validate_on_submit():
        parent_id = form.parent_id.data
        if not parent_id:
            parent_id = None
        new_syllabus = Syllabus(name=form.name.data, description=form.description.data, parent_id=parent_id)
        db.session.add(new_syllabus)
        db.session.commit()
        return redirect(url_for('main.syllabus'))
    if parent_id:
        form.parent_id.data = parent_id
    return render_template('syllabus_form.html', form=form, title='Add Syllabus', user=current_user)

@main.route('/edit_syllabus/<int:syllabus_id>', methods=['GET', 'POST'])
@login_required
def edit_syllabus(syllabus_id):
    syllabus = Syllabus.query.get_or_404(syllabus_id)
    form = SyllabusForm(obj=syllabus)
    if form.validate_on_submit():
        syllabus.name = form.name.data
        syllabus.description = form.description.data
        parent_id = form.parent_id.data
        if not parent_id:
            parent_id = None
        syllabus.parent_id = parent_id
        db.session.commit()
        return redirect(url_for('main.syllabus'))
    return render_template('syllabus_form.html', form=form, title='Edit Syllabus', user=current_user)

@main.route('/delete_syllabus/<int:syllabus_id>', methods=['POST'])
@login_required
def delete_syllabus(syllabus_id):
    syllabus = Syllabus.query.get_or_404(syllabus_id)
    db.session.delete(syllabus)
    db.session.commit()
    return redirect(url_for('main.syllabus'))

@main.route('/scripts')
@login_required
def scripts():
    scripts = Script.query.all()
    return render_template('scripts/scripts.html', scripts=scripts, user=current_user)

@main.route('/add_script', methods=['GET', 'POST'])
@login_required
def add_script():
    form = ScriptForm()
    form.subject.choices = [(s.id, s.name) for s in Syllabus.query.filter_by(parent_id=None).order_by('name').all()]
    form.subject.choices.insert(0, (0, 'Select Subject'))
    form.unit.choices = [(0, 'Select Unit')]
    form.chapter.choices = [(0, 'Select Chapter')]

    if request.method == 'POST':
        syllabus_id = form.chapter.data or form.unit.data or form.subject.data
        if not syllabus_id or syllabus_id == 0:
            flash('Please select a syllabus item.')
            return render_template('scripts/script_form.html', form=form, title='Add Script', user=current_user)

        syllabus = Syllabus.query.get(syllabus_id)
        if not syllabus:
            flash('Invalid syllabus selection.')
            return render_template('scripts/script_form.html', form=form, title='Add Script', user=current_user)

        path = [syllabus.name]
        parent = syllabus.parent
        while parent:
            path.insert(0, parent.name)
            parent = parent.parent
        
        prompt = f'Generate a script title and description for the following syllabus path: {" -> ".join(path)}'
        try:
            model = genai.GenerativeModel(os.getenv("GEMINI_MODEL"))
            response = model.generate_content(prompt)
            response_text = response.text
            
            # Validate the response
            if 'Title:' not in response_text or 'Description:' not in response_text:
                raise Exception("Invalid AI response format. Please try again.")

            title = response_text.split('\n')[0].replace('Title: ','').strip()
            description = '\n'.join(response_text.split('\n')[1:]).replace('Description: ','').strip()

        except Exception as e:
            flash(f'Error generating script: {e}')
            return render_template('scripts/script_form.html', form=form, title='Add Script', user=current_user)

        script = Script(title=title, description=description, syllabus_id=syllabus.id)
        db.session.add(script)
        db.session.commit()
        return redirect(url_for('main.scripts'))
        
    return render_template('scripts/script_form.html', form=form, title='Add Script', user=current_user)


@main.route('/edit_script/<int:script_id>', methods=['GET', 'POST'])
@login_required
def edit_script(script_id):
    script = Script.query.get_or_404(script_id)
    form = ScriptForm(obj=script)

    # Pre-populate the dropdowns
    subject_id, unit_id, chapter_id = 0, 0, 0
    if script.syllabus:
        if script.syllabus.parent and script.syllabus.parent.parent:
            subject_id = script.syllabus.parent.parent.id
            unit_id = script.syllabus.parent.id
            chapter_id = script.syllabus.id
        elif script.syllabus.parent:
            subject_id = script.syllabus.parent.id
            unit_id = script.syllabus.id
        else:
            subject_id = script.syllabus.id

    form.subject.choices = [(s.id, s.name) for s in Syllabus.query.filter_by(parent_id=None).order_by('name').all()]
    form.subject.choices.insert(0, (0, 'Select Subject'))
    form.subject.data = subject_id

    if subject_id:
        form.unit.choices = [(s.id, s.name) for s in Syllabus.query.filter_by(parent_id=subject_id).order_by('name').all()]
        form.unit.choices.insert(0, (0, 'Select Unit'))
        form.unit.data = unit_id

    if unit_id:
        form.chapter.choices = [(s.id, s.name) for s in Syllabus.query.filter_by(parent_id=unit_id).order_by('name').all()]
        form.chapter.choices.insert(0, (0, 'Select Chapter'))
        form.chapter.data = chapter_id


    if form.validate_on_submit():
        syllabus_id = form.chapter.data or form.unit.data or form.subject.data
        if not syllabus_id or syllabus_id == 0:
            flash('Please select a syllabus item.')
            return render_template('scripts/script_form.html', form=form, title='Edit Script', user=current_user)

        script.syllabus_id = syllabus_id
        db.session.commit()
        return redirect(url_for('main.scripts'))

    return render_template('scripts/script_form.html', form=form, title='Edit Script', user=current_user)

@main.route('/delete_script/<int:script_id>', methods=['POST'])
@login_required
def delete_script(script_id):
    script = Script.query.get_or_404(script_id)
    db.session.delete(script)
    db.session.commit()
    return redirect(url_for('main.scripts'))


@main.route('/api/syllabus/<int:parent_id>')
@login_required
def get_syllabus_children(parent_id):
    children = Syllabus.query.filter_by(parent_id=parent_id).all()
    return jsonify([{'id': child.id, 'name': child.name} for child in children])


@main.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('main.login'))

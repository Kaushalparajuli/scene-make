
from flask import Blueprint, render_template, redirect, url_for, request, flash, jsonify
from werkzeug.security import generate_password_hash, check_password_hash
from flask_login import login_user, logout_user, login_required, current_user
from .models import User, Syllabus, Script, Scene
from . import db
from .forms import UserForm, SyllabusForm, ScriptForm
import google.generativeai as genai
import os
from dotenv import load_dotenv
import logging
import json
import subprocess
import shutil
import textwrap
import tempfile
import uuid

load_dotenv()

main = Blueprint('main', __name__)

# Configure logging
logging.basicConfig(filename='flask.log', level=logging.INFO, 
                    format='%(asctime)s %(levelname)s %(name)s %(threadName)s : %(message)s')

# Check for GEMINI_API_KEY
gemini_api_key = os.getenv("GEMINI_API_KEY")
if not gemini_api_key:
    logging.error("GEMINI_API_KEY environment variable not set.")

genai.configure(api_key=gemini_api_key)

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

@main.route('/script/<int:script_id>')
@login_required
def script_detail(script_id):
    script = Script.query.get_or_404(script_id)
    return render_template('scripts/script_detail.html', script=script, user=current_user)


@main.route('/add_script', methods=['GET', 'POST'])
@login_required
def add_script():
    form = ScriptForm()
    form.subject.choices = [(s.id, s.name) for s in Syllabus.query.filter_by(parent_id=None).order_by('name').all()]
    form.subject.choices.insert(0, (0, 'Select Subject'))
    form.unit.choices = [(0, 'Select Unit')]
    form.chapter.choices = [(0, 'Select Chapter')]

    if request.method == 'POST':
        gemini_api_key = os.getenv("GEMINI_API_KEY")
        gemini_model = os.getenv("GEMINI_MODEL")

        if not gemini_api_key or "YOUR_API_KEY" in gemini_api_key or not gemini_model:
            flash('Please set your GEMINI_API_KEY and GEMINI_MODEL in the .env file.')
            return render_template('scripts/script_form.html', form=form, title='Add Script', user=current_user)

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
        
        prompt = f'''Generate a script for the following syllabus path: {" -> ".join(path)}. The script should be in the format of a JSON array, where each object represents a scene. Each scene object must have the following keys: "scene_number", "scene_title", and "scene_description".'''
        try:
            model = genai.GenerativeModel(gemini_model)
            response = model.generate_content(prompt)
            
            logging.info(f"AI Response: {response}")

            if not response or not hasattr(response, 'text') or not response.text:
                logging.error("AI response is empty or invalid.")
                raise Exception("AI response is empty or invalid. Please try again.")

            response_text = response.text
            logging.info(f"AI Response Text: {response_text}")

            if '```json' in response_text:
                response_text = response_text.split('```json')[1].split('```')[0]
            
            try:
                scenes_data = json.loads(response_text)
                if not isinstance(scenes_data, list) or not all("scene_number" in s and "scene_title" in s and "scene_description" in s for s in scenes_data):
                     raise ValueError("Invalid scene format")
            except (json.JSONDecodeError, ValueError) as e:
                logging.warning(f"Invalid AI response format: {response_text}")
                raise Exception(f"Invalid AI response format. Please try again. {e}")

            title = syllabus.name
            new_script = Script(title=title, syllabus_id=syllabus.id)
            db.session.add(new_script)
            db.session.flush() # Flush to get the ID for the new_script

            for scene_data in scenes_data:
                new_scene = Scene(
                    title=scene_data['scene_title'],
                    description=scene_data['scene_description'],
                    script_id=new_script.id
                )
                db.session.add(new_scene)

            db.session.commit()
            return redirect(url_for('main.scripts'))

        except Exception as e:
            db.session.rollback()
            logging.error(f"Error generating script: {e}", exc_info=True)
            flash(f'Error generating script: {e}')
            return render_template('scripts/script_form.html', form=form, title='Add Script', user=current_user)
        
    return render_template('scripts/script_form.html', form=form, title='Add Script', user=current_user)


@main.route('/generate_code/<int:scene_id>', methods=['GET', 'POST'])
@login_required
def generate_code(scene_id):
    scene = Scene.query.get_or_404(scene_id)
    if request.method == 'GET':
        flash('Please use the button on the script page to generate code.', 'info')
        return redirect(url_for('main.script_detail', script_id=scene.script_id))

    gemini_model = os.getenv("GEMINI_MODEL")

    prompt = f'''Generate only the Python code for the body of a Manim 'construct(self)' method. The code should be based on the following scene description: '{scene.description}'. Do not include 'def construct(self):', the class definition, or any imports. The code should consist only of Manim API calls like self.play(), Text(...), etc.'''
    try:
        model = genai.GenerativeModel(gemini_model)
        response = model.generate_content(prompt)

        if not response or not hasattr(response, 'text') or not response.text:
            raise Exception("AI response is empty or invalid.")

        # Clean the code by removing markdown and stripping whitespace
        code = response.text
        if '```python' in code:
            code = code.split('```python')[1].split('```')[0]
        
        scene.code = code.strip()
        db.session.commit()
        flash('Code generated successfully!', 'success')

    except Exception as e:
        logging.error(f"Error generating code for scene {scene.id}: {e}", exc_info=True)
        flash(f'Error generating code: {e}', 'danger')

    return redirect(url_for('main.script_detail', script_id=scene.script_id))

@main.route('/generate_video/<int:scene_id>', methods=['GET', 'POST'])
@login_required
def generate_video(scene_id):
    scene = Scene.query.get_or_404(scene_id)
    if request.method == 'GET':
        flash('Please use the button on the script page to generate videos.', 'info')
        return redirect(url_for('main.script_detail', script_id=scene.script_id))

    # Check if the code is empty or just whitespace
    if not scene.code or not scene.code.strip():
        flash('Please generate the code for this scene first.', 'danger')
        return redirect(url_for('main.script_detail', script_id=scene.script_id))

    video_dir = os.path.join(os.getcwd(), 'app', 'static', 'videos')
    os.makedirs(video_dir, exist_ok=True)

    scene_name = f"Scene{scene.id}"
    
    with tempfile.TemporaryDirectory() as temp_dir:
        file_path = os.path.join(temp_dir, f"{scene_name}.py")
        
        # Dedent the code to remove any common leading whitespace, then indent it for the class method
        dedented_code = textwrap.dedent(scene.code)
        indented_code = textwrap.indent(dedented_code, '    ')

        manim_code = f'''from manim import *
class {scene_name}(Scene):
    def construct(self):
{indented_code}
'''
        logging.info(f"Writing Manim code to {file_path}:\n{manim_code}")

        with open(file_path, "w") as f:
            f.write(manim_code)

        media_dir = os.path.join(temp_dir, "media")

        logging.info(f"Running Manim for scene {scene.id}... File path: {file_path}")

        try:
            command = [
                "manim",
                "-ql",
                "--media_dir",
                media_dir,
                file_path,
                scene_name,
            ]
            
            process = subprocess.run(
                command, 
                capture_output=True, 
                text=True, 
                timeout=120
            )

            if process.returncode != 0:
                logging.error(f"Manim process failed for scene {scene.id}:")
                logging.error(f"STDOUT: {process.stdout}")
                logging.error(f"STDERR: {process.stderr}")
                flash(f'Error generating video: {process.stderr}', 'danger')
            else:
                logging.info(f"Manim process completed successfully for scene {scene.id}.")
                video_found = False
                for root, dirs, files in os.walk(media_dir):
                    for file in files:
                        if file.endswith(".mp4"):
                            manim_video_path = os.path.join(root, file)
                            unique_filename = f"{scene_name}_{uuid.uuid4().hex}.mp4"
                            final_video_path = os.path.join(video_dir, unique_filename)
                            shutil.move(manim_video_path, final_video_path)

                            scene.video_path = os.path.join('videos', unique_filename)
                            db.session.commit()
                            flash('Video generated successfully!', 'success')
                            video_found = True
                            break
                    if video_found:
                        break
                
                if not video_found:
                    flash('Generated video file not found.', 'danger')

        except subprocess.TimeoutExpired:
            logging.error(f"Manim process timed out for scene {scene.id}")
            flash('Video generation timed out. Please check the logs for more details.', 'danger')

        except Exception as e:
            logging.error(f"An unexpected error occurred during video generation for scene {scene.id}: {e}")
            flash(f'An unexpected error occurred: {e}', 'danger')

    return redirect(url_for('main.script_detail', script_id=scene.script_id))

@main.route('/edit_script/<int:script_id>', methods=['GET', 'POST'])
@login_required
def edit_script(script_id):
    script = Script.query.get_or_404(script_id)
    form = ScriptForm(obj=script)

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

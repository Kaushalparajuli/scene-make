
from flask import Blueprint, render_template, redirect, url_for, request, flash, jsonify
from flask_login import login_required, current_user
from ..models import Script, Scene, Syllabus
from .. import db
from ..forms import ScriptForm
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
import ast
import re
import glob

load_dotenv()

script_bp = Blueprint('script_bp', __name__)

# Configure logging
logging.basicConfig(filename='flask.log', level=logging.INFO, 
                    format='%(asctime)s %(levelname)s %(name)s %(threadName)s : %(message)s')

def _sanitize_and_validate_code(code: str) -> str:
    """Sanitizes and validates the AI-generated Python code."""
    # A more robust regex to find python code in markdown blocks
    code_match = re.search(r'```(?:python)?\s*\n(.*?)\n```', code, re.DOTALL)
    if code_match:
        code = code_match.group(1)

    # Dedent the code once to handle indentation from the AI
    dedented_code = textwrap.dedent(code)

    # Remove import statements and construct method definition
    lines = []
    for line in dedented_code.split('\n'):
        # Only include lines that are not boilerplate
        if not line.strip().startswith(('import', 'from', 'def construct')):
            lines.append(line)
    
    # Join the lines and strip leading/trailing whitespace
    cleaned_code = '\n'.join(lines).strip()

    # Skip validation if the code is empty
    if not cleaned_code:
        return cleaned_code

    # For validation, wrap the code in a function to create a valid context
    test_code = f"def test_construct():\n{textwrap.indent(cleaned_code, '    ')}"
    
    # Validate syntax in the proper context
    try:
        ast.parse(test_code)
    except SyntaxError as e:
        # Raise a more specific error if the code is invalid
        raise ValueError(f"Invalid Python syntax in generated code: {e}")

    return cleaned_code

@script_bp.route('/scripts')
@login_required
def scripts():
    scripts = Script.query.all()
    return render_template('scripts/scripts.html', scripts=scripts, user=current_user)

@script_bp.route('/script/<int:script_id>')
@login_required
def script_detail(script_id):
    script = Script.query.get_or_404(script_id)
    return render_template('scripts/script_detail.html', script=script, user=current_user)


@script_bp.route('/add_script', methods=['GET', 'POST'])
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
            return redirect(url_for('script_bp.scripts'))

        except Exception as e:
            db.session.rollback()
            logging.error(f"Error generating script: {e}", exc_info=True)
            flash(f'Error generating script: {e}')
            return render_template('scripts/script_form.html', form=form, title='Add Script', user=current_user)
        
    return render_template('scripts/script_form.html', form=form, title='Add Script', user=current_user)


@script_bp.route('/generate_code/<int:scene_id>', methods=['GET', 'POST'])
@login_required
def generate_code(scene_id):
    scene = Scene.query.get_or_404(scene_id)
    if request.method == 'GET':
        flash('Please use the button on the script page to generate code.', 'info')
        return redirect(url_for('script_bp.script_detail', script_id=scene.script_id))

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

    return redirect(url_for('script_bp.script_detail', script_id=scene.script_id))

@script_bp.route('/generate_video/<int:scene_id>', methods=['GET', 'POST'])
@login_required
def generate_video(scene_id):
    scene = Scene.query.get_or_404(scene_id)
    if request.method == 'GET':
        flash('Please use the button on the script page to generate videos.', 'info')
        return redirect(url_for('script_bp.script_detail', script_id=scene.script_id))
        
    if not scene.code or not scene.code.strip():
        flash('Please generate the code for this scene first.', 'danger')
        return redirect(url_for('script_bp.script_detail', script_id=scene.script_id))

    try:
        validated_code = _sanitize_and_validate_code(scene.code)
    except ValueError as e:
        flash(f'Error in generated code: {e}', 'danger')
        return redirect(url_for('script_bp.script_detail', script_id=scene.script_id))

    video_dir = os.path.join(os.getcwd(), 'app', 'static', 'videos')
    os.makedirs(video_dir, exist_ok=True)

    scene_name = f"Scene{scene.id}"
    
    with tempfile.TemporaryDirectory() as temp_dir:
        file_path = os.path.join(temp_dir, f"{scene_name}.py")
        
        indented_code = textwrap.indent(validated_code, '    ')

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
            
            logging.info(f"Manim process return code: {process.returncode}")
            logging.info(f"Manim process stdout: {process.stdout}")
            logging.error(f"Manim process stderr: {process.stderr}")

            if process.returncode != 0:
                flash(f'Error generating video: {process.stderr}', 'danger')
            else:
                video_files = glob.glob(os.path.join(media_dir, '**', '*.mp4'), recursive=True)
                if video_files:
                    manim_video_path = video_files[0]
                    unique_filename = f"{scene_name}_{uuid.uuid4().hex}.mp4"
                    final_video_path = os.path.join(video_dir, unique_filename)
                    shutil.move(manim_video_path, final_video_path)

                    scene.video_path = os.path.join('videos', unique_filename)
                    db.session.commit()
                    flash('Video generated successfully!', 'success')
                else:
                    flash('Generated video file not found.', 'danger')

        except subprocess.TimeoutExpired:
            logging.error(f"Manim process timed out for scene {scene.id}")
            flash('Video generation timed out. Please check the logs for more details.', 'danger')

        except Exception as e:
            logging.error(f"An unexpected error occurred during video generation for scene {scene.id}: {e}")
            flash(f'An unexpected error occurred: {e}', 'danger')

    return redirect(url_for('script_bp.script_detail', script_id=scene.script_id))

@script_bp.route('/remove_code/<int:scene_id>', methods=['POST'])
@login_required
def remove_code(scene_id):
    scene = Scene.query.get_or_404(scene_id)
    if scene.video_path:
        video_path = os.path.join(os.getcwd(), 'app', 'static', scene.video_path)
        if os.path.exists(video_path):
            os.remove(video_path)
    scene.code = None
    scene.video_path = None
    db.session.commit()
    flash('Generated code and video have been removed.', 'success')
    return redirect(url_for('script_bp.script_detail', script_id=scene.script_id))

@script_bp.route('/edit_script/<int:script_id>', methods=['GET', 'POST'])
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
        return redirect(url_for('script_bp.scripts'))

    return render_template('scripts/script_form.html', form=form, title='Edit Script', user=current_user)

@script_bp.route('/delete_script/<int:script_id>', methods=['POST'])
@login_required
def delete_script(script_id):
    script = Script.query.get_or_404(script_id)
    db.session.delete(script)
    db.session.commit()
    return redirect(url_for('script_bp.scripts'))

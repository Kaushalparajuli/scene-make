
from flask import Blueprint, render_template, redirect, url_for, request, flash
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
import uuid
import ast
import re

load_dotenv()

script_bp = Blueprint('script_bp', __name__)

logging.basicConfig(filename='flask.log', level=logging.INFO,
                    format='%(asctime)s %(levelname)s %(name)s %(threadName)s : %(message)s')

class CodeProcessor:
    @staticmethod
    def extract_code_from_markdown(text: str) -> str:
        patterns = [
            r'```python\n(.*?)\n```',
            r'```py\n(.*?)\n```',
            r'```(.*?)```'
        ]
        for pattern in patterns:
            match = re.search(pattern, text, re.DOTALL)
            if match:
                return match.group(1).strip()
        return text.strip()

def _validate_and_extract_scene_class(code: str) -> (str, str):
    try:
        cleaned_code = CodeProcessor.extract_code_from_markdown(code)
        if not cleaned_code:
            raise ValueError("The generated code is empty.")

        tree = ast.parse(cleaned_code)
        
        found_class_name = None
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                if any(isinstance(base, ast.Name) and base.id == 'Scene' for base in node.bases) or \
                   any(isinstance(base, ast.Attribute) and hasattr(base, 'value') and isinstance(base.value, ast.Name) and base.value.id == 'manim' and base.attr == 'Scene' for base in node.bases):
                    found_class_name = node.name
                    break
        
        if not found_class_name:
            raise ValueError("The generated script does not contain a class inheriting from manim.Scene.")

        logging.info(f"Code validated successfully. Found scene class: '{found_class_name}'.")
        return cleaned_code, found_class_name
        
    except SyntaxError as e:
        logging.error(f"Full script syntax validation failed: {e}")
        raise ValueError(f"Invalid Python syntax in the generated script: {e}")
    except Exception as e:
        logging.error(f"Error in _validate_and_extract_scene_class: {e}", exc_info=True)
        raise

@script_bp.route('/scripts')
@login_required
def scripts():
    scripts = Script.query.all()
    return render_template('scripts/scripts.html', scripts=scripts, user=current_user)

@script_bp.route('/script/<int:script_id>')
@login_required
def script_detail(script_id):
    script = Script.query.get_or_404(script_id)
    logging.info(f"--- Loading Script Detail for script_id: {script_id} ---")
    logging.info(f"Script Title: {script.title}")
    logging.info("--- Scenes List ---")
    if script.scenes:
        for i, scene in enumerate(script.scenes):
            logging.info(
                f"  Scene {i+1}: "
                f"ID={scene.id}, "
                f"Title='{scene.title}', "
                f"Description='{scene.description[:50]}...', "
                f"Has Code={bool(scene.code)}, "
                f"Video Path='{scene.video_path}'"
            )
    else:
        logging.info("  No scenes found for this script.")
    logging.info("--- End of Scenes List ---")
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
            flash('Please set your GEMINI_API_KEY and GEMINI_MODEL in the .env file.', 'danger')
            return render_template('scripts/script_form.html', form=form, title='Add Script', user=current_user)

        syllabus_id = form.chapter.data or form.unit.data or form.subject.data
        if not syllabus_id or syllabus_id == 0:
            flash('Please select a syllabus item.', 'warning')
            return render_template('scripts/script_form.html', form=form, title='Add Script', user=current_user)

        syllabus = Syllabus.query.get(syllabus_id)
        if not syllabus:
            flash('Invalid syllabus selection.', 'danger')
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
            
            response_text = CodeProcessor.extract_code_from_markdown(response.text)
            scenes_data = json.loads(response_text)

            title = syllabus.name
            new_script = Script(title=title, syllabus_id=syllabus.id)
            db.session.add(new_script)
            db.session.flush()

            for scene_data in scenes_data:
                new_scene = Scene(
                    title=scene_data['scene_title'],
                    description=scene_data['scene_description'],
                    script_id=new_script.id
                )
                db.session.add(new_scene)

            db.session.commit()
            flash('Script created successfully!', 'success')
            return redirect(url_for('script_bp.scripts'))

        except Exception as e:
            db.session.rollback()
            logging.error(f"Error generating script: {e}", exc_info=True)
            flash(f'Error generating script: {e}', 'danger')
            return render_template('scripts/script_form.html', form=form, title='Add Script', user=current_user)
        
    return render_template('scripts/script_form.html', form=form, title='Add Script', user=current_user)

@script_bp.route('/generate_code/<int:scene_id>', methods=['POST'])
@login_required
def generate_code(scene_id):
    scene = Scene.query.get_or_404(scene_id)
    
    gemini_model = os.getenv("GEMINI_MODEL")

    prompt = f'''Generate a complete Python script for a Manim animation.
The script should be based on the following scene description: '{scene.description}'.
The script MUST include:
1. All necessary imports from `manim` (e.g., `from manim import *`).
2. A single class definition that inherits from `manim.Scene`.
3. A `construct(self)` method inside this class.
4. The animation logic inside the `construct(self)` method.
Do NOT include any other code, explanations, or markdown formatting. The output should be only the raw Python code for the script.
'''
    
    try:
        model = genai.GenerativeModel(gemini_model)
        response = model.generate_content(prompt)
        
        validated_code, _ = _validate_and_extract_scene_class(response.text)
        
        scene.code = validated_code
        db.session.commit()
        flash('Code generated and validated successfully!', 'success')

    except Exception as e:
        logging.error(f"Error generating code for scene {scene.id}: {e}", exc_info=True)
        flash(f'Error generating code: {e}', 'danger')

    return redirect(url_for('script_bp.script_detail', script_id=scene.script_id))

@script_bp.route('/generate_video/<int:scene_id>', methods=['POST'])
@login_required
def generate_video(scene_id):
    scene = Scene.query.get_or_404(scene_id)
    
    if not scene.code or not scene.code.strip():
        flash('Please generate the code for this scene first.', 'danger')
        return redirect(url_for('script_bp.script_detail', script_id=scene.script_id))

    temp_media_dir = os.path.join(os.getcwd(), 'app', 'static', 'scenes', f'scene_{scene.id}_{uuid.uuid4().hex}')
    os.makedirs(temp_media_dir, exist_ok=True)
    
    final_video_dir = os.path.join(os.getcwd(), 'app', 'static', 'videos')
    os.makedirs(final_video_dir, exist_ok=True)

    temp_script_path = os.path.join(temp_media_dir, f"scene_script_{scene.id}.py")
    
    # Path to the virtual environment's manim executable
    venv_manim_path = os.path.join(os.getcwd(), '.venv', 'bin', 'manim')

    try:
        validated_code, scene_class_name = _validate_and_extract_scene_class(scene.code)
        
        with open(temp_script_path, "w", encoding="utf-8") as f:
            f.write(validated_code)

        command = [
            venv_manim_path,
            temp_script_path,
            scene_class_name,
            "-ql",
            "--media_dir", temp_media_dir,
        ]
        
        logging.info(f"Executing Manim... Command: {' '.join(command)}")
        
        process = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=180,
        )
        
        if process.returncode != 0:
            error_output = process.stderr or process.stdout
            logging.error(f"Manim execution failed for scene {scene.id}:\n{error_output}")
            raise RuntimeError(f"Manim execution failed. See logs for details.")

        rendered_video_path = None
        for root, dirs, files in os.walk(temp_media_dir):
            for file in files:
                if file.endswith(".mp4") and file.startswith(scene_class_name):
                    rendered_video_path = os.path.join(root, file)
                    logging.info(f"Found rendered Manim video: {rendered_video_path}")
                    break
            if rendered_video_path:
                break
        
        if not rendered_video_path or not os.path.exists(rendered_video_path):
            log_dir_contents = []
            for root, dirs, files in os.walk(temp_media_dir):
                log_dir_contents.append(f"{root}: {files}")
            logging.error(f"Manim ran but the expected video file was not found in {temp_media_dir}. Directory contents: {log_dir_contents}")
            raise IOError("Manim did not produce the expected video file.")

        unique_filename = f"scene_{scene.id}_{uuid.uuid4().hex}.mp4"
        final_video_path = os.path.join(final_video_dir, unique_filename)
        shutil.move(rendered_video_path, final_video_path)
        logging.info(f"Moved final video to: {final_video_path}")

        relative_video_path = os.path.join('videos', unique_filename).replace('\\', '/')
        scene.video_path = relative_video_path
        db.session.commit()

        logging.info(f"Video path '{relative_video_path}' saved to database for scene {scene.id}.")
        flash('Video generated and saved successfully!', 'success')

    except (IOError, RuntimeError, ValueError, subprocess.TimeoutExpired) as e:
        logging.error(f"Error during video generation for scene {scene.id}: {e}", exc_info=True)
        flash(f'Error generating video: {e}', 'danger')
    except Exception as e:
        logging.error(f"An unexpected error occurred during video generation for scene {scene.id}: {e}", exc_info=True)
        flash(f'An unexpected error occurred: {e}', 'danger')
    finally:
        if os.path.exists(temp_media_dir):
            try:
                shutil.rmtree(temp_media_dir)
                logging.info(f"Cleaned up temporary media directory: {temp_media_dir}")
            except Exception as e:
                 logging.error(f"Failed to clean up temporary directory {temp_media_dir}: {e}")


    return redirect(url_for('script_bp.script_detail', script_id=scene.script_id))

@script_bp.route('/remove_code/<int:scene_id>', methods=['POST'])
@login_required
def remove_code(scene_id):
    scene = Scene.query.get_or_404(scene_id)
    if scene.video_path:
        video_path = os.path.join(os.getcwd(), 'app', 'static', scene.video_path)
        if os.path.exists(video_path):
            try:
                os.remove(video_path)
                logging.info(f"Removed video file: {video_path}")
            except Exception as e:
                logging.error(f"Failed to remove video file {video_path}: {e}")
    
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
        if script.syllabus.parent and script.syllabus.parent.parent: # Chapter
            subject_id = script.syllabus.parent.parent.id
            unit_id = script.syllabus.parent.id
            chapter_id = script.syllabus.id
        elif script.syllabus.parent: # Unit
            subject_id = script.syllabus.parent.id
            unit_id = script.syllabus.id
        else: # Subject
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
            flash('Please select a syllabus item.', 'warning')
            return render_template('scripts/script_form.html', form=form, title='Edit Script', user=current_user)
        
        script.title = form.title.data
        script.syllabus_id = syllabus_id
        db.session.commit()
        flash('Script updated successfully!', 'success')
        return redirect(url_for('script_bp.scripts'))

    return render_template('scripts/script_form.html', form=form, title='Edit Script', script=script, user=current_user)

@script_bp.route('/delete_script/<int:script_id>', methods=['POST'])
@login_required
def delete_script(script_id):
    script = Script.query.get_or_404(script_id)
    
    for scene in script.scenes:
        if scene.video_path:
            video_path = os.path.join(os.getcwd(), 'app', 'static', scene.video_path)
            if os.path.exists(video_path):
                try:
                    os.remove(video_path)
                    logging.info(f"Removed video file: {video_path}")
                except Exception as e:
                    logging.error(f"Failed to remove video file {video_path}: {e}")
    
    db.session.delete(script)
    db.session.commit()
    flash('Script deleted successfully.', 'success')
    return redirect(url_for('script_bp.scripts'))

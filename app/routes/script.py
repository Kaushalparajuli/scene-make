from flask import Blueprint, render_template, redirect, url_for, request, flash
from flask_login import login_required, current_user
from ..models import Script, Scene, Syllabus
from .. import db
from ..forms import ScriptForm
from ..video_generator import generate_video_for_scene
import google.generativeai as genai
import os
from dotenv import load_dotenv
import logging
import json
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

def _safeguard_manim_code(code: str) -> str:
    # Replace LaggedIn with LaggedStart, a common generation error
    code = code.replace("LaggedIn", "LaggedStart")
    
    # Aggressively remove any font="..." parameter from all Tex(...) calls
    # This is a frequent cause of LaTeX compilation errors
    code = re.sub(r'(\bTex\b\([^)]*?)(,?\s*font\s*=\s*".*?")([^)]*?\))', r'\1\3', code)
    
    return code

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

    prompt = f"""You are an expert Manim script generator. Your task is to generate a single, complete, and syntactically correct Python script for a Manim animation based on a scene description.

**Scene Description:**
'{scene.description}'

**CRITICAL RULES FOR CODE GENERATION:**

1.  **Single File Output:** The output MUST be a single block of Python code with NO markdown or explanations.

2.  **Imports:** ALWAYS start with `from manim import *`.

3.  **Class Structure:** Create ONE class inheriting from `manim.Scene` with a `construct(self)` method.

4.  **TEX, LATEX, AND TEXT HANDLING (CRITICAL):**
    *   Do NOT use the `Text` object. It is broken in this environment.
    *   **ALWAYS use `Tex(...)` or `MathTex(...)` for ALL text.**
    *   For plain text, wrap it in `\\text{{...}}`. Example: `Tex(r"\\text{{My Title}}")`.
    *   **ESCAPE APOSTROPHES:** When using an apostrophe (like in "we'll" or "it's"), you MUST escape it for LaTeX by using a backslash. Example: `Tex(r"\\text{{We\'ll explore...}}")`.
    *   For math, use standard LaTeX. Example: `MathTex(r"a^2 + b^2 = c^2")`.
    *   NEVER use the `font` parameter. You can use `font_size`.

5.  **FIT ALL CONTENT ON SCREEN (NON-NEGOTIABLE):**
    *   **Step 1: Group ALL Mobjects:** After creating all your visual elements (Tex, MathTex, shapes, etc.), group them into a single `VGroup`.
    *   **Step 2: Scale to Fit Height:** Immediately after creating the group, you MUST scale it to fit the screen's height. Use `.scale_to_fit_height(config.frame_height - 2)`.
    *   **Step 3: Center the Group:** After scaling, you MUST center the group on the screen using `.move_to(ORIGIN)`.
    *   This three-step process is mandatory for every scene to prevent overflow.

6.  **Animation:** Animate the final, scaled, and centered `VGroup` using `Write`, `FadeIn`, etc.

**MANDATORY WORKFLOW EXAMPLE:**
```python
from manim import *

class MandatoryFitToScreenScene(Scene):
    def construct(self):
        # 1. Create all visual elements
        title = Tex(r"\text{{Important Equations}}", font_size=42)
        eq1 = MathTex(r"E = mc^2", font_size=38)
        desc = Tex(r"\text{{A fundamental principle.}}", font_size=32)
        # Note the escaped apostrophe here
        apostrophe_example = Tex(r"\text{{We\'ll learn more.}}", font_size=32)

        # 2. Group all elements
        content_group = VGroup(title, eq1, desc, apostrophe_example).arrange(DOWN, buff=0.4)

        # 3. Scale the group to fit the screen height (MANDATORY)
        content_group.scale_to_fit_height(config.frame_height - 2)

        # 4. Center the group (MANDATORY)
        content_group.move_to(ORIGIN)

        # 5. Animate the final group
        self.play(Write(content_group))
        self.wait(3)
```

**OUTPUT FORMAT:** Provide ONLY the raw Python code, ready to execute with Manim.
"""
    
    try:
        model = genai.GenerativeModel(gemini_model)
        response = model.generate_content(prompt)
        
        validated_code, _ = _validate_and_extract_scene_class(response.text)
        safeguarded_code = _safeguard_manim_code(validated_code)
        
        scene.code = safeguarded_code
        db.session.commit()
        flash('Code generated and validated successfully with the new robust prompt!', 'success')

    except Exception as e:
        logging.error(f"Error generating code for scene {scene.id}: {e}", exc_info=True)
        flash(f'Error generating code: {e}', 'danger')

    return redirect(url_for('script_bp.script_detail', script_id=scene.script_id))

@script_bp.route('/generate_video/<int:scene_id>', methods=['POST'])
@login_required
def generate_video(scene_id):
    scene = Scene.query.get_or_404(scene_id)
    generate_video_for_scene(scene_id)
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

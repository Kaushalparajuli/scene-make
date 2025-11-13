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
    gemini_api_key = os.getenv("GEMINI_API_KEY")

    if not gemini_api_key or "YOUR_API_KEY" in gemini_api_key or not gemini_model:
        flash('Please set your GEMINI_API_KEY and GEMINI_MODEL in the .env file.', 'danger')
        return redirect(url_for('script_bp.script_detail', script_id=scene.script_id))

    prompt = f"""Generate a complete, executable Manim Python script for the following scene:

**Scene:** {scene.description}

**CRITICAL LATEX SYNTAX RULES (MUST FOLLOW EXACTLY):**

**1. Text vs Math - NO MIXING:**
- Plain text: `Tex(r"\\text{{Hello World}}")`  
- Math symbols: `MathTex(r"\\sin(\\theta)")`
- NEVER mix: `Tex(r"\\sin(\\theta)")` ← THIS BREAKS
- NEVER use Text() object - it's broken

**2. Mathematical Functions (Use MathTex ONLY):**
- Trigonometric: `MathTex(r"\\sin(x)")`, `MathTex(r"\\cos(x)")`, `MathTex(r"\\tan(x)")`
- Greek letters: `MathTex(r"\\theta")`, `MathTex(r"\\alpha")`, `MathTex(r"\\beta")`
- Fractions: `MathTex(r"\\frac{{a}}{{b}}")`
- Exponents: `MathTex(r"x^{{2}}")`
- Subscripts: `MathTex(r"x_{{1}}")`

**3. Text Content (Use Tex with \\text{{}}):**
- Titles: `Tex(r"\\text{{Introduction to Trigonometry}}")`
- Descriptions: `Tex(r"\\text{{This shows the relationship}}")`
- Apostrophes: `Tex(r"\\text{{We\\'ll learn about}}")`

**4. Code Structure:**
```python
from manim import *

class GeneratedScene(Scene):
    def construct(self):
        # Create elements (SEPARATE text and math)
        title = Tex(r"\\text{{Scene Title}}", font_size=48)
        equation = MathTex(r"\\sin^2(\\theta) + \\cos^2(\\theta) = 1", font_size=36)
        description = Tex(r"\\text{{Mathematical explanation}}", font_size=28)
        
        # Group with generous spacing to prevent overlap
        content_group = VGroup(title, equation, description)
        content_group.arrange(DOWN, buff=1.0)  # Large buffer
        
        # Scale to fit screen
        content_group.scale_to_fit_height(config.frame_height - 3)
        content_group.move_to(ORIGIN)
        
        # Animate
        self.play(Write(content_group))
        self.wait(3)
```

**5. MANDATORY VALIDATION RULES:**
- ✓ Use MathTex for ANY mathematical content (sin, cos, Greek letters, equations)
- ✓ Use Tex with \\text{{}} for plain text only
- ✓ Double backslashes in all LaTeX: \\sin, \\theta, \\text
- ✓ Double braces for LaTeX arguments: {{content}}
- ✓ Raw strings with r"" prefix
- ✓ Generous spacing (buff=1.0 minimum)
- ✓ Scale after arranging: scale_to_fit_height(config.frame_height - 3)

**6. COMMON LATEX ERRORS TO AVOID:**
- ❌ `Tex(r"\\sin(\\theta)")` → ✅ `MathTex(r"\\sin(\\theta)")`
- ❌ `MathTex(r"\\text{{Hello}}")` → ✅ `Tex(r"\\text{{Hello}}")`
- ❌ `Tex(r"\sin(\theta)")` → ✅ `MathTex(r"\\sin(\\theta)")`
- ❌ Single braces {{content}} → ✅ Double braces {{content}}

**7. SCENE REQUIREMENTS:**
- Start with: `from manim import *`
- Class name: `GeneratedScene` 
- Method: `construct(self)`
- Include proper wait times
- ONLY raw Python code output

**TEMPLATE FOR MATHEMATICAL CONTENT:**
```python
from manim import *

class GeneratedScene(Scene):
    def construct(self):
        title = Tex(r"\\text{{Multiple Angle Identities}}", font_size=44)
        formula1 = MathTex(r"\\sin(2\\theta) = 2\\sin(\\theta)\\cos(\\theta)", font_size=32)
        formula2 = MathTex(r"\\cos(2\\theta) = \\cos^2(\\theta) - \\sin^2(\\theta)", font_size=32)
        
        content = VGroup(title, formula1, formula2).arrange(DOWN, buff=1.2)
        content.scale_to_fit_height(config.frame_height - 3)
        content.move_to(ORIGIN)
        
        self.play(Write(content))
        self.wait(4)
```

Generate the script now - ensure ZERO LaTeX compilation errors:"""
    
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

@script_bp.route('/generate_video/<int:scene_id>', methods=['GET', 'POST'])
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

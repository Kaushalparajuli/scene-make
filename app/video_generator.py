import os
import subprocess
import tempfile
import shutil
import uuid
import logging
from flask import flash
from . import db
from .models import Scene

def generate_video_for_scene(scene_id):
    scene = Scene.query.get_or_404(scene_id)
    
    if not scene.code or not scene.code.strip():
        flash('Please generate the code for this scene first.', 'danger')
        return

    flash("Video generation started... This may take a moment for 1080p.", "info")

    with tempfile.TemporaryDirectory() as temp_media_dir:
        final_video_dir = os.path.join(os.getcwd(), 'app', 'static', 'videos')
        os.makedirs(final_video_dir, exist_ok=True)

        temp_script_path = os.path.join(temp_media_dir, f"scene_script_{scene.id}.py")
        
        venv_manim_path = os.path.join(os.getcwd(), '.venv', 'bin', 'manim')

        try:
            from .routes.script import _validate_and_extract_scene_class, _safeguard_manim_code
            validated_code, scene_class_name = _validate_and_extract_scene_class(scene.code)
            safeguarded_code = _safeguard_manim_code(validated_code)
            
            with open(temp_script_path, "w", encoding="utf-8") as f:
                f.write(safeguarded_code)

            command = [
                venv_manim_path,
                temp_script_path,
                scene_class_name,
                "-qh",  # Use -qh for high quality (1080p, 60fps)
                "-n",   # Don't open a window
                "--media_dir", temp_media_dir,
            ]
            
            logging.info(f"Executing Manim... Command: {' '.join(command)}")
            
            process = subprocess.run(
                command,
                capture_output=True,
                text=True,
                timeout=300, # Increased timeout for higher quality rendering
            )
            
            if process.returncode != 0:
                error_output = process.stderr or process.stdout
                logging.error(f"Manim execution failed for scene {scene.id}:\n{error_output}")
                raise RuntimeError(f"Manim execution failed. See logs for details.")

            rendered_video_path = None
            # Manim now creates a subdirectory for the scene class name
            scene_media_dir = os.path.join(temp_media_dir, 'videos', scene_class_name, '1080p60')
            if not os.path.isdir(scene_media_dir):
                # Fallback for older manim versions or different structures
                 scene_media_dir = temp_media_dir

            for root, dirs, files in os.walk(scene_media_dir):
                for file in files:
                    if file.endswith(".mp4"):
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
            flash('1080p video generated and saved successfully!', 'success')

        except (IOError, RuntimeError, ValueError, subprocess.TimeoutExpired) as e:
            logging.error(f"Error during video generation for scene {scene.id}: {e}", exc_info=True)
            flash(f'Error generating video: {e}', 'danger')
        except Exception as e:
            logging.error(f"An unexpected error occurred during video generation for scene {scene.id}: {e}", exc_info=True)
            flash(f'An unexpected error occurred: {e}', 'danger')

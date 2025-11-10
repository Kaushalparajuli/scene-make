from manim import *

class Scene1(Scene):
    def construct(self):
        # Title
        title = Text("Welcome!").to_edge(UP)
        self.play(Write(title))
        self.wait(1)

        # Scene description text
        scene_text = Text(
            "In this section, we'll explore trigonometric identities\\ninvolving multiple angles, like double angles and triple angles.",
            font_size=24
        ).next_to(title, DOWN, buff=0.5)

        derivation_text = Text(
            "We'll start by revisiting fundamental trigonometric identities\\nthat will be crucial for deriving and applying these new formulas.",
            font_size=24
        ).next_to(scene_text, DOWN, buff=0.5)

        self.play(Write(scene_text))
        self.play(Write(derivation_text))
        self.wait(4)

        # Optionally, you can add some visual elements here to represent fundamental identities
        # For this intro, we'll keep it text-based.

        # Fade out the text to signify the end of the intro
        self.play(FadeOut(title), FadeOut(scene_text), FadeOut(derivation_text))
        self.wait(1)

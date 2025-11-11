from manim import *

class MultipleAngleIdentities(Scene):
    def construct(self):
        # Title
        title = Text("Multiple Angle Identities", font_size=48)
        self.play(Write(title))
        self.wait(1)
        self.play(title.animate.to_edge(UP))

        # Introduction
        intro_text = Text(
            "Key to simplifying trig expressions and solving equations.",
            font_size=24,
            color=GRAY
        ).next_to(title, DOWN, buff=0.5)
        self.play(Write(intro_text))
        self.wait(2)

        # Review of Fundamental Identities
        review_title = Text("Review: Fundamental Identities", font_size=36).shift(UP*1.5)
        self.play(FadeOut(title), FadeOut(intro_text), Write(review_title))
        self.wait(1)

        identity_group = VGroup()

        pythagorean_identity = MathTex(
            "\\sin^2(x) + \\cos^2(x) = 1",
            font_size=36
        ).next_to(review_title, DOWN, buff=1)
        identity_group.add(pythagorean_identity)

        reciprocal_identities_title = Text("Reciprocal Identities", font_size=28, color=YELLOW).next_to(pythagorean_identity, DOWN, buff=0.8)
        identity_group.add(reciprocal_identities_title)

        reciprocal_identities = VGroup(
            MathTex("\\csc(x) = \\frac{1}{\\sin(x)}", font_size=30),
            MathTex("\\sec(x) = \\frac{1}{\\cos(x)}", font_size=30),
            MathTex("\\cot(x) = \\frac{1}{\\tan(x)}", font_size=30)
        ).arrange(DOWN, aligned_edge=LEFT).next_to(reciprocal_identities_title, DOWN, buff=0.5)
        identity_group.add(reciprocal_identities)

        quotient_identities_title = Text("Quotient Identities", font_size=28, color=GREEN).next_to(reciprocal_identities, DOWN, buff=0.8)
        identity_group.add(quotient_identities_title)

        quotient_identities = VGroup(
            MathTex("\\tan(x) = \\frac{\\sin(x)}{\\cos(x)}", font_size=30),
            MathTex("\\cot(x) = \\frac{\\cos(x)}{\\sin(x)}", font_size=30)
        ).arrange(DOWN, aligned_edge=LEFT).next_to(quotient_identities_title, DOWN, buff=0.5)
        identity_group.add(quotient_identities)

        self.play(Write(identity_group))
        self.wait(4)

        # Transition to Multiple Angle Identities
        self.play(FadeOut(review_title), FadeOut(identity_group))
        self.wait(1)

        main_title = Text("Multiple Angle Identities", font_size=48).to_edge(UP)
        self.play(Write(main_title))
        self.wait(1)

        explanation = Text(
            "These extend the fundamental identities by involving angles like 2x, 3x, etc.",
            font_size=24,
            color=WHITE
        ).next_to(main_title, DOWN, buff=0.7)
        self.play(Write(explanation))
        self.wait(3)

        # Example of Double Angle Identity (briefly)
        double_angle_intro = Text("Example: Double Angle Formulas", font_size=36).shift(UP*1.5)
        self.play(FadeOut(main_title), FadeOut(explanation), Write(double_angle_intro))
        self.wait(1)

        double_angle_identities = VGroup(
            MathTex("\\sin(2x) = 2\\sin(x)\\cos(x)", font_size=40),
            MathTex("\\cos(2x) = \\cos^2(x) - \\sin^2(x)", font_size=40),
            MathTex("&= 2\\cos^2(x) - 1", font_size=40),
            MathTex("&= 1 - 2\\sin^2(x)", font_size=40),
            MathTex("\\tan(2x) = \\frac{2\\tan(x)}{1 - \\tan^2(x)}", font_size=40)
        ).arrange(DOWN, aligned_edge=LEFT, buff=0.5).next_to(double_angle_intro, DOWN, buff=0.8)

        self.play(Write(double_angle_identities[0]))
        self.wait(1)
        self.play(Write(double_angle_identities[1]))
        self.wait(1)
        self.play(Write(double_angle_identities[2]))
        self.play(Write(double_angle_identities[3]))
        self.wait(1)
        self.play(Write(double_angle_identities[4]))
        self.wait(4)

        # Importance statement
        importance_text = Text(
            "Crucial for solving complex trigonometric equations and simplifying expressions that would otherwise be intractable.",
            font_size=24,
            color=WHITE,
            t2c={"Crucial": YELLOW}
        ).next_to(double_angle_identities, DOWN, buff=1.2)
        self.play(Write(importance_text))
        self.wait(5)

        self.play(FadeOut(double_angle_intro), FadeOut(double_angle_identities), FadeOut(importance_text))
        self.wait(1)

        final_message = Text("The power of Multiple Angle Identities!", font_size=40, color=TEAL)
        self.play(Write(final_message))
        self.wait(3)
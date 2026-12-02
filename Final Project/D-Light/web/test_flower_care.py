"""flower_plus.py's care reactions, against a stand-in for the sunflower program
(the real one lives on the sunflower Pi). Run: python3 -m unittest test_flower_care -v

Checks that every care command is accepted, says care.py's line, shows a face
the flower has, and never moves a servo faster than the jubilant routine's
fastest step (pan 36 degrees in 0.18 s, lift 0.25 in 0.22 s)."""

import os
import sys
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

MAX_PAN_SPEED = 36 / 0.18 + 1      # degrees a second
MAX_LIFT_SPEED = 0.25 / 0.22 + 0.01


def install_fake_sunflower():
    """A stand-in `sunflower` package with just what flower_plus.py imports."""
    pkg = types.ModuleType("sunflower")
    hw = types.ModuleType("sunflower.hw")
    servos = types.ModuleType("sunflower.hw.servos")
    servos.ease_in_out = servos.ease_out = servos.ease_out_back = lambda t: t
    face = types.ModuleType("sunflower.hw.face")
    face.FACES = ("neutral", "happy", "sad", "worried", "surprised", "sleepy")
    face.draw_face = lambda *a, **k: None
    motions = types.ModuleType("sunflower.motions")
    motions.nod = lambda head, times=1, depth=0.1: [head.move(lift=head.lift - depth, duration=0.2),
                                                     head.move(lift=head.lift + depth, duration=0.2)]
    logic = types.ModuleType("sunflower.logic")
    advice = types.ModuleType("sunflower.logic.advice")
    advice.Message = lambda title, body, speech: (title, body, speech)
    for name, mod in {"sunflower": pkg, "sunflower.hw": hw, "sunflower.hw.servos": servos,
                      "sunflower.hw.face": face, "sunflower.motions": motions,
                      "sunflower.logic": logic, "sunflower.logic.advice": advice}.items():
        sys.modules[name] = mod
    pkg.motions, pkg.hw, pkg.logic = motions, hw, logic
    hw.servos, hw.face, logic.advice = servos, face, advice


class Head:
    def __init__(self):
        self.pan, self.lift, self.moves = 0.0, 1.0, []

    def move(self, pan=None, lift=None, duration=0.5, ease=None):
        pan = self.pan if pan is None else pan
        lift = self.lift if lift is None else lift
        self.moves.append((abs(pan - self.pan) / duration, abs(lift - self.lift) / duration))
        self.pan, self.lift = pan, lift


class Face:
    def __init__(self):
        self.shown = []

    def show(self, name):
        self.shown.append(name)


class FakeDemo:
    """What flower_plus.py's class needs from flower_demo.py's class."""

    def __init__(self, *a, **kw):
        self.running = False              # stops flower_plus's web thread at once
        self.head, self.face = Head(), Face()
        self.tracker = types.SimpleNamespace(update=lambda *a: None, present=False, target=0)
        self.knob = types.SimpleNamespace(clicked=lambda: False)
        self.events = None
        self.said = []
        self.mode, self.review_offset, self.rest_lift = "idle", 0, 1.0

    def say(self, message):
        self.said.append(message)

    def handle_command(self, line):
        raise AssertionError(f"not handled by flower_plus: {line}")


class CareReactions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        install_fake_sunflower()
        import care
        import flower_plus
        cls.care = care
        cls.Plus = flower_plus.make_plus_class(FakeDemo, "http://127.0.0.1:9")
        flower_plus.install_faces()
        cls.faces = set(sys.modules["sunflower.hw.face"].FACES)

    def test_every_outcome(self):
        for action, outcome in self.care.LINES:
            with self.subTest(action=action, outcome=outcome):
                fl = self.Plus()
                fl.handle_command(f"care {action} {outcome}")
                self.assertEqual(fl.said[-1][2], self.care.LINES[(action, outcome)])
                self.assertTrue(fl.face.shown, "no face shown")
                for f in fl.face.shown:
                    self.assertIn(f, self.faces)
                for pan_speed, lift_speed in fl.head.moves:
                    self.assertLessEqual(pan_speed, MAX_PAN_SPEED)
                    self.assertLessEqual(lift_speed, MAX_LIFT_SPEED)
                self.assertEqual(fl.rest_lift, fl.head.lift)

    def test_unknown_is_ignored(self):
        fl = self.Plus()
        fl.handle_command("care water flood")
        self.assertEqual((fl.said, fl.head.moves), ([], []))

    def test_soggy_face_draws(self):
        import flower_plus
        from PIL import Image, ImageDraw
        img = Image.new("1", (128, 32))
        self.assertTrue(flower_plus.extra_faces(ImageDraw.Draw(img), 128, 32, "soggy"))
        self.assertGreater(sum(img.getdata()), 0)
        if os.environ.get("SHOTS"):
            img.resize((512, 128), 0).save(os.path.join(os.environ["SHOTS"], "oled_soggy.png"))

    def test_demo_table_gets_care_commands(self):
        import flower_plus
        demo = types.SimpleNamespace(DEMO_CMDS={"sunny": "demo sunny"}, make_demo_class=None,
                                     main=lambda rest: None)
        orig = flower_plus.load_flower_demo
        flower_plus.load_flower_demo = lambda path: demo
        try:
            flower_plus.main(["--flower-demo", __file__])
        finally:
            flower_plus.load_flower_demo = orig
        self.assertEqual(demo.DEMO_CMDS["care water drowning"], "care water drowning")
        self.assertEqual(len([k for k in demo.DEMO_CMDS if k.startswith("care ")]), len(self.care.LINES))


if __name__ == "__main__":
    unittest.main()

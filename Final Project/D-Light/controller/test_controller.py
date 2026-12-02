"""Tests for the care controller, no hardware. Run: python3 -m unittest test_controller -v
Set SHOTS=<folder> to also save every screen as a PNG to look at."""

import json
import math
import os
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import screen  # noqa: E402
from client import Client  # noqa: E402
from flow import Flow  # noqa: E402
from joystick import Axes, Nav, WaterDial  # noqa: E402


def circle(dial, turns, start=0.0, steps_per_turn=36, radius=0.8):
    """Feed `turns` circles (negative: anticlockwise) at 50 Hz. Returns the end time."""
    t = start
    n = int(abs(turns) * steps_per_turn)
    sign = 1 if turns > 0 else -1
    for i in range(n + 1):
        a = sign * math.tau * i / steps_per_turn
        dial.feed(radius * math.sin(a), -radius * math.cos(a), t)
        t += 0.02
    return t


class Dial(unittest.TestCase):
    def test_clockwise_adds_50_per_turn(self):
        d = WaterDial()
        circle(d, 2)
        self.assertEqual(d.amount, 100)

    def test_anticlockwise_takes_away(self):
        d = WaterDial()
        t = circle(d, 3)
        circle(d, -1, start=t + 1)
        self.assertEqual(d.amount, 100)

    def test_clamped(self):
        d = WaterDial()
        circle(d, -2)
        self.assertEqual(d.amount, 0)
        circle(d, 10, start=5)
        self.assertEqual(d.amount, 400)

    def test_centre_and_gaps_dont_count(self):
        d = WaterDial()
        for i in range(100):   # wobbling near the centre
            d.feed(0.1 * math.sin(i), 0.1 * math.cos(i), i * 0.02)
        self.assertEqual(d.amount, 0)
        d.feed(0, -0.8, 10.0)
        d.feed(0.8, 0, 11.0)   # a quarter turn, but a second later: not traced
        self.assertEqual(d.amount, 0)
        d.feed(0, 0.8, 11.02)  # a 90-degree jump: not traced either
        self.assertEqual(d.amount, 0)

    def test_axis_signs(self):
        ax = Axes(x_sign=-1)
        self.assertEqual(ax(1012, 512), (-500 / 512, 0.0))


class NavTest(unittest.TestCase):
    def test_one_event_per_push(self):
        n = Nav()
        self.assertEqual([n.feed(0, 0.9), n.feed(0, 0.95), n.feed(0, 0.1), n.feed(0, -0.9)],
                         ["down", None, None, "up"])


STATE = {"ok": True, "health": "okay", "sulking": False,
         "care": {"moisture": 40, "moisture_word": "drying", "soil": 35, "ideal": [55, 85],
                  "ideal_ml": [60, 180], "pot_ml": 400, "max_pour_ml": 400,
                  "flags": {"dry": False, "bone_dry": False, "soggy": False, "tired_soil": True},
                  "soggy_hours_left": 0, "log": []}}


class FlowTest(unittest.TestCase):
    def setUp(self):
        self.f = Flow()
        self.f.on_state(dict(STATE))

    def test_water_round_trip(self):
        f = self.f
        f.on_press(0)
        self.assertEqual(f.screen, "water")
        f.on_press(0.1)                       # nothing poured yet: stays
        self.assertEqual(f.screen, "water")
        circle(_TurnInto(f), 2, start=1)
        self.assertEqual(f.view()["ml"], 100)
        self.assertEqual(f.view()["after"], 65)
        f.on_press(3)
        self.assertEqual((f.screen, f.take_request()), ("sending", ("water", 100)))
        f.on_reply({"ok": True, "action": "water", "ml": 100, "outcome": "just_right",
                    "line": "Ahh, perfect!", "care": dict(STATE["care"], moisture=65)}, 4)
        v = f.view()
        self.assertEqual((v["screen"], v["headline"], v["tone"]), ("result", "Perfect!", "good"))
        self.assertEqual(f.care()["moisture"], 65)
        f.tick(4 + 7)
        self.assertEqual(f.screen, "home")

    def test_menu_soil_and_pet(self):
        f = self.f
        f.on_nav("down")
        f.on_press(0)
        self.assertEqual(f.screen, "confirm")
        f.on_back()
        self.assertEqual(f.screen, "home")
        f.on_press(0)
        f.on_press(1)
        self.assertEqual(f.take_request(), ("soil", None))
        f.on_reply({"ok": True, "action": "soil", "outcome": "fresh", "line": "Fresh soil!"}, 2)
        f.on_press(3)
        f.on_nav("down")
        f.on_press(4)
        self.assertEqual(f.take_request(), ("pet", None))
        f.on_nav("down")                       # wraps round to Water
        self.assertEqual(f.cursor, 2)

    def test_offline(self):
        f = Flow()
        f.on_state({"ok": False, "offline": True, "error": "refused"})
        f.on_press(0)
        self.assertEqual(f.screen, "home")     # actions are disabled, never queued
        f2 = self.f
        f2.on_nav("down"); f2.on_nav("down")
        f2.on_press(0)
        f2.on_reply({"ok": False, "offline": True, "error": "timed out"}, 1)
        self.assertEqual((f2.view()["headline"], f2.online), ("Couldn't reach", False))

    def test_no_answer_times_out(self):
        f = self.f
        f.on_nav("up")
        f.on_press(0)
        f.tick(30)
        self.assertEqual(f.view()["headline"], "Couldn't reach")


class _TurnInto:
    """Lets circle() drive a Flow on its water screen."""

    def __init__(self, flow):
        self.flow = flow

    def feed(self, right, down, now):
        self.flow.on_turn(right, down, now)


class Screens(unittest.TestCase):
    def views(self):
        f = Flow()
        yield "offline", f.view()
        f.on_state(dict(STATE))
        yield "home", f.view()
        f.on_press(0)
        circle(_TurnInto(f), 3.2, start=1)
        yield "water", f.view()
        circle(_TurnInto(f), 4, start=10)
        yield "water_over", f.view()
        f.on_press(20)
        f.take_request()
        yield "sending_water", f.view()
        f.on_reply({"ok": True, "action": "water", "ml": 360, "outcome": "drowning",
                    "line": "Glub glub... I'm drowning! Too much!", "care": dict(STATE["care"], moisture=100),
                    "flower_moved": False}, 21)
        yield "result_drowning", f.view()
        f.on_back(); f.on_nav("down"); f.on_press(30)
        yield "confirm", f.view()
        f.on_back(); f.on_nav("down"); f.on_press(31); f.take_request()
        yield "sending_pet", f.view()
        f.on_reply({"ok": True, "action": "pet", "outcome": "delighted",
                    "line": "Hehe, that tickles! I love you too.", "flower_moved": True}, 32)
        yield "result_pet", f.view()

    def test_every_screen_draws(self):
        shots = os.environ.get("SHOTS")
        for words in (False, True):
            for name, v in self.views():
                img = screen.render(v, frame=3, words=words)
                self.assertEqual(img.size, (135, 240))
                if shots:
                    os.makedirs(shots, exist_ok=True)
                    img.resize((270, 480), 0).save(os.path.join(shots, f"{name}{'_words' if words else ''}.png"))


class ClientTest(unittest.TestCase):
    def test_against_a_stub_server(self):
        got = []

        class H(BaseHTTPRequestHandler):
            def do_GET(self):
                self._send(200, STATE)

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                got.append(body)
                if body.get("ml") == 999:
                    return self._send(400, {"ok": False, "error": "ml must be 1-400"})
                self._send(200, {"ok": True, "outcome": "just_right"})

            def _send(self, code, obj):
                data = json.dumps(obj).encode()
                self.send_response(code)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *a):
                pass

        srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            c = Client(f"http://127.0.0.1:{srv.server_port}")
            self.assertEqual(c.state()["care"]["moisture"], 40)
            self.assertEqual(c.care("water", 120)["outcome"], "just_right")
            self.assertEqual(got[-1], {"action": "water", "source": "jarvis", "ml": 120})
            self.assertEqual(c.care("water", 999), {"ok": False, "error": "ml must be 1-400"})
        finally:
            srv.shutdown()
        off = Client("http://127.0.0.1:9", timeout=1).state()
        self.assertEqual((off["ok"], off["offline"]), (False, True))


if __name__ == "__main__":
    unittest.main()

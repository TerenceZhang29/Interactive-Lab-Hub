"""Tests for care.py and the /api/care endpoint. Run: python3 -m unittest test_care -v"""

import datetime as dt
import os
import tempfile
import unittest

import care

T0 = dt.datetime(2026, 12, 2, 15, 0, tzinfo=dt.timezone.utc)


def at(hours=0, seconds=0):
    return T0 + dt.timedelta(hours=hours, seconds=seconds)


class Pouring(unittest.TestCase):
    def pour(self, moisture, ml):
        rec = care.new_record(T0)
        rec["moisture"] = moisture
        return care.apply(rec, "water", T0, ml)

    def test_outcome_edges(self):
        # 50 % + 20 ml (5 %) = 55 %: the low edge is just right
        self.assertEqual(self.pour(50, 20)[1], "just_right")
        self.assertEqual(self.pour(50, 19)[1], "too_little")
        # 50 % + 140 ml (35 %) = 85 %: the high edge is still just right
        self.assertEqual(self.pour(50, 140)[1], "just_right")
        self.assertEqual(self.pour(50, 141)[1], "too_much")
        self.assertEqual(self.pour(50, 200)[1], "too_much")   # exactly 100 %
        self.assertEqual(self.pour(50, 201)[1], "drowning")

    def test_right_amount_depends_on_dryness(self):
        self.assertEqual(care.ideal_ml(20), (140, 260))
        self.assertEqual(care.ideal_ml(60), (0, 100))
        self.assertIsNone(care.ideal_ml(90))
        self.assertEqual(self.pour(20, 200)[1], "just_right")
        self.assertEqual(self.pour(60, 200)[1], "drowning")

    def test_drowning_spills_soaks_and_hurts_soil(self):
        rec, outcome, line = self.pour(80, 400)
        self.assertEqual(outcome, "drowning")
        self.assertEqual(rec["moisture"], 100)
        self.assertEqual(rec["soil"], 100 - care.SOIL_DROWN_LOSS)
        self.assertTrue(care.flags(rec, at(5))["soggy"])
        self.assertFalse(care.flags(rec, at(6.1))["soggy"])
        self.assertIn("drowning", line)

    def test_ml_is_clamped(self):
        rec, _, _ = self.pour(0, 10_000)
        self.assertEqual(rec["log"][-1]["ml"], care.MAX_POUR_ML)

    def test_just_right_counted(self):
        rec = care.new_record(T0)
        for i in range(5):
            rec["moisture"], rec["moisture_at"] = 40, at(i * 24).timestamp()
            rec, outcome, _ = care.apply(rec, "water", at(i * 24), 100)
        self.assertEqual(rec["just_right"], 5)


class Ageing(unittest.TestCase):
    def test_dries_and_wears(self):
        rec = care.new_record(T0)
        r = care.aged(rec, at(10))
        self.assertAlmostEqual(r["moisture"], 50 - 30)
        r = care.aged(rec, at(48))
        self.assertEqual(r["moisture"], 0)
        self.assertAlmostEqual(r["soil"], 80)

    def test_aged_does_not_change_input(self):
        rec = care.new_record(T0)
        care.aged(rec, at(10))
        self.assertEqual(rec["moisture"], 50)

    def test_view_words(self):
        rec = care.new_record(T0)
        self.assertEqual(care.view(rec, T0)["moisture_word"], "drying")
        self.assertEqual(care.view(rec, at(10))["moisture_word"], "dry")
        rec["moisture"] = 70
        self.assertEqual(care.view(rec, T0)["moisture_word"], "moist")


class Soil(unittest.TestCase):
    def test_fresh_soil_is_wasted(self):
        rec, outcome, _ = care.apply(care.new_record(T0), "soil", at(24))
        self.assertEqual(outcome, "wasted")
        self.assertAlmostEqual(rec["soil"], 90)   # nothing changed

    def test_tired_soil_gives_fresh_start(self):
        rec = care.new_record(T0)
        rec, outcome, _ = care.apply(rec, "soil", at(24 * 7))   # 100 - 70 = 30 %
        self.assertEqual(outcome, "fresh")
        self.assertEqual(rec["soil"], 100)
        self.assertEqual(rec["moisture"], care.START_MOISTURE)
        self.assertTrue(rec["fresh_start"])

    def test_change_soil_dries_a_soggy_pot(self):
        rec, _, _ = care.apply(care.new_record(T0), "water", T0, 400)
        rec["soil"] = 70
        rec, outcome, _ = care.apply(rec, "soil", at(1))
        self.assertEqual(outcome, "fresh")
        self.assertFalse(care.flags(rec, at(1))["soggy"])
        self.assertFalse(rec["fresh_start"])   # 70 % was not tired


class Petting(unittest.TestCase):
    def pet(self, rec=None, mood=None, when=T0):
        return care.apply(rec or care.new_record(T0), "pet", when, mood=mood)

    def test_moods(self):
        happy = care.new_record(T0)
        happy["moisture"] = 70
        self.assertEqual(self.pet(happy)[1], "delighted")
        self.assertEqual(self.pet(happy, {"sulking": True})[1], "refused")
        self.assertEqual(self.pet(happy, {"health": "wilting"})[1], "hint_sad")
        dry = care.new_record(T0)
        dry["moisture"] = 10
        self.assertEqual(self.pet(dry)[1], "hint_dry")
        tired = care.new_record(T0)
        tired["moisture"], tired["soil"] = 70, 30
        self.assertEqual(self.pet(tired)[1], "hint_soil")

    def test_too_many_pets(self):
        rec = care.new_record(T0)
        rec["moisture"] = 70
        outcomes = []
        for i in range(7):
            rec, outcome, _ = self.pet(rec, when=at(seconds=i * 5))
            outcomes.append(outcome)
        self.assertEqual(outcomes[:5], ["delighted"] * 5)
        self.assertEqual(outcomes[5:], ["enough", "enough"])
        rec, outcome, _ = self.pet(rec, when=at(seconds=300))   # window passed
        self.assertEqual(outcome, "delighted")

    def test_pet_days(self):
        rec = care.new_record(T0)
        for d in (0, 0, 24, 48):
            rec, _, _ = self.pet(rec, when=at(d))
        self.assertEqual(len(rec["pet_days"]), 3)


class Merge(unittest.TestCase):
    def state(self, **kw):
        s = {"health": "thriving", "sulking": False, "is_night": False, "today_detail": None,
             "message": "sun line", "achievements": []}
        s.update(kw)
        return s

    def test_bad_pot_drops_health_one_step(self):
        rec = care.new_record(T0)
        rec["moisture"] = 10
        s = care.merge_into(self.state(), rec, T0)
        self.assertEqual(s["health"], "okay")
        self.assertIn("dry", s["message"])
        self.assertEqual(care.merge_into(self.state(health="wilting"), rec, T0)["health"], "wilting")

    def test_sulking_and_uv_lines_win(self):
        rec = care.new_record(T0)
        rec["moisture"] = 10
        self.assertEqual(care.merge_into(self.state(sulking=True, message="hmph"), rec, T0)["message"], "hmph")
        uv = self.state(today_detail={"flower_state": "too_much"}, message="uv")
        self.assertEqual(care.merge_into(uv, rec, T0)["message"], "uv")

    def test_good_pot_changes_nothing(self):
        rec = care.new_record(T0)
        rec["moisture"] = 70
        s = care.merge_into(self.state(), rec, T0)
        self.assertEqual((s["health"], s["message"]), ("thriving", "sun line"))
        self.assertEqual(s["care"]["moisture_word"], "moist")

    def test_achievements(self):
        rec = care.new_record(T0)
        rec.update(just_right=5, fresh_start=True, pet_days=["a", "b", "c"])
        ids = {a["id"] for a in care.merge_into(self.state(), rec, T0)["achievements"]}
        self.assertEqual(ids, {"green_thumb", "fresh_start", "gentle_hands"})


try:
    import flask  # noqa: F401
except ImportError:
    flask = None


@unittest.skipIf(flask is None, "flask not installed")
class Api(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        os.environ["DLIGHT_SUNFLOWER_DATA"] = os.path.join(cls.tmp.name, "demo_data")
        os.environ["DLIGHT_DEMO_URL"] = "http://127.0.0.1:9"   # nothing listens: the flower is "away"
        import importlib
        import app as app_mod
        cls.app_mod = importlib.reload(app_mod)
        from store import Store
        cls.app_mod.store = Store(os.path.join(cls.tmp.name, "web_state.json"))
        cls.client = cls.app_mod.app.test_client()

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_water_soil_pet_round_trip(self):
        c = self.client
        self.assertEqual(c.post("/api/care/reset").status_code, 200)
        r = c.post("/api/care", json={"action": "water", "ml": 60, "source": "jarvis"}).get_json()
        self.assertTrue(r["ok"])
        self.assertEqual(r["outcome"], "just_right")       # 50 % + 15 % = 65 %
        self.assertFalse(r["flower_moved"])                # no flower in the test
        self.assertEqual(r["care"]["moisture"], 65)
        s = c.get("/api/state").get_json()
        self.assertEqual(s["care"]["moisture"], 65)
        self.assertEqual(s["care"]["log"][0]["outcome"], "just_right")
        evs = c.get("/api/events?since=0").get_json()
        care_ev = [e for e in evs if e["type"] == "care"][-1]
        self.assertEqual((care_ev["source"], care_ev["ml"]), ("jarvis", 60))
        self.assertEqual(c.post("/api/care", json={"action": "soil"}).get_json()["outcome"], "wasted")
        self.assertIn(c.post("/api/care", json={"action": "pet"}).get_json()["outcome"],
                      ("delighted", "hint_sad", "refused"))

    def test_bad_requests(self):
        c = self.client
        self.assertEqual(c.post("/api/care", json={"action": "dance"}).status_code, 400)
        self.assertEqual(c.post("/api/care", json={"action": "water", "ml": 0}).status_code, 400)
        self.assertEqual(c.post("/api/care", json={"action": "water", "ml": 401}).status_code, 400)
        self.assertEqual(c.post("/api/care", json={"action": "water", "ml": "lots"}).status_code, 400)


if __name__ == "__main__":
    unittest.main()

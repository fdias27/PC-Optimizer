import unittest

from core.power_recommendation import BALANCED, HIGH, recommend, SAVER


class Recommendations(unittest.TestCase):
    def test_goals(self):
        plans = [{"guid": g} for g in (BALANCED, HIGH, SAVER)]
        for source, goal, expected in [
            ("Plugged in", "Everyday use", BALANCED),
            ("Plugged in", "Performance", HIGH),
            ("On battery", "Performance", BALANCED),
            ("On battery", "Battery life", SAVER),
            ("Power source unknown", "Performance", BALANCED),
        ]:
            with self.subTest(source=source, goal=goal):
                self.assertEqual(recommend(plans, source, goal)[0]["guid"], expected)

    def test_missing(self):
        self.assertIsNone(recommend([], "Plugged in", "Performance")[0])
        self.assertEqual(recommend([{"guid":BALANCED}], "Plugged in", "Performance")[0]["guid"], BALANCED)

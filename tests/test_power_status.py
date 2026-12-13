import unittest

from core.power_status import describe, Status


class PowerTests(unittest.TestCase):
    def test_no_battery(self):
        self.assertEqual(describe(Status(1, 128, 255)), ("Plugged in", "No battery detected"))

    def test_charging(self):
        self.assertIn("Charging", describe(Status(1, 8, 45))[1])

    def test_remaining(self):
        self.assertIn("1h 30m", describe(Status(0, 1, 55, 0, 5400))[1])

    def test_unknown(self):
        self.assertEqual(describe(Status(255, 255, 255)), ("Power source unknown", "Battery level unavailable"))

    def test_unknown_duration(self):
        self.assertNotIn("left", describe(Status(0, 1, 50, 0, 0xffffffff))[1])

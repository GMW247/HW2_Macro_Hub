import unittest

from macrohub import diag, generator as g


class KeyNames(unittest.TestCase):
    def test_known_vks(self):
        self.assertEqual(diag.key_name(0x14), "CapsLock")
        self.assertEqual(diag.key_name(0x6F), "NumpadDiv")
        self.assertEqual(diag.key_name(0x70), "F1")
        self.assertEqual(diag.key_name(0x41), "a")

    def test_unknown_falls_back(self):
        self.assertEqual(diag.key_name(0x999), "VK 0x999")


class Watch(unittest.TestCase):
    def test_watch_stops_on_event(self):
        import pathlib, tempfile, threading
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / "k.log"
            stop = threading.Event()
            stop.set()  # already stopped: the loop must not run
            n = diag.watch(stop, p)
            self.assertEqual(n, 0)
            self.assertIn("--- trace started", p.read_text())


class GeneratorKeyLog(unittest.TestCase):
    CAT = {"Eagle Airstrike": "RDRD"}

    def test_off_by_default(self):
        out = g.generate({"version": 1, "settings": {}, "bindings": [
            {"trigger": ["F1"], "stratagem": "Eagle Airstrike"}]}, self.CAT)
        self.assertNotIn("KeyLog", out)

    def test_on_logs_triggers_and_capslock(self):
        out = g.generate({"version": 1, "settings": {}, "bindings": [
            {"trigger": ["F1"], "stratagem": "Eagle Airstrike"}]}, self.CAT, key_log=True)
        self.assertIn("macrohub_keylog.log", out)
        self.assertIn("KeyLog('trigger: F1 down')", out)
        self.assertIn("*CapsLock:: KeyLog(", out)

    def test_no_duplicate_hotkey_when_bound(self):
        # A watched key that the profile also binds must appear once, not twice.
        # AHK v2 exits with "Duplicate hotkey" otherwise.
        out = g.generate({"version": 1, "settings": {}, "bindings": [
            {"trigger": ["CapsLock"], "stratagem": "Eagle Airstrike"}]}, self.CAT, key_log=True)
        self.assertEqual(out.count("*CapsLock::"), 1)
        self.assertIn("KeyLog('trigger: CapsLock down')", out)

    def test_no_duplicate_hotkey_when_numpad_bound(self):
        out = g.generate({"version": 1, "settings": {}, "bindings": [
            {"trigger": ["NumpadDiv", "NumpadMult"], "stratagem": "Eagle Airstrike"}]},
            self.CAT, key_log=True)
        self.assertEqual(out.count("*NumpadDiv::"), 1)
        self.assertEqual(out.count("*NumpadMult::"), 1)


if __name__ == "__main__":
    unittest.main()
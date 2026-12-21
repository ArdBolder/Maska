import unittest
import engine
from app import EXAMPLE

class ReviewNavigation(unittest.TestCase):
    def test_first_private_hint(self):
        flags = engine.Session(EXAMPLE, "R").render().source_flags
        self.assertTrue(flags)
        a, b, _ = flags[0]
        self.assertEqual(EXAMPLE[a:b], "@demo_mask")

    def test_common_objects_are_not_names(self):
        for word in ("ответ", "сообщение", "запрос", "справку", "копию", "посылку"):
            text = f"Передайте {word} заявителю."
            flags = engine.Session(text, "R").render().source_flags
            self.assertFalse(any(text[a:b] == word for a, b, _ in flags))

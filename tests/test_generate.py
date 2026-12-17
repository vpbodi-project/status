import copy
import json
import sys
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from generate import main, overall_progress, percent, render, validate


class GeneratorTests(unittest.TestCase):
    def setUp(self):
        self.raw = json.loads((ROOT / "examples" / "status.example.json").read_text())

    def test_weighted_average(self):
        config = validate(self.raw)
        self.assertEqual(overall_progress(config["components"]), Decimal("25.75"))
        self.assertEqual(percent(overall_progress(config["components"])), "26%")

    def test_weights_need_not_sum_to_100(self):
        self.raw["components"] = [
            {"name": "A", "progress": 10, "weight": 2},
            {"name": "B", "progress": 100, "weight": 1},
            {"name": "Excluded", "progress": 100, "weight": 0},
        ]
        self.assertEqual(overall_progress(validate(self.raw)["components"]), Decimal(40))

    def test_invalid_values(self):
        for value in [-1, 101, True, "20", float("nan")]:
            raw = copy.deepcopy(self.raw)
            raw["components"][0]["progress"] = value
            with self.subTest(value=value), self.assertRaises(ValueError):
                validate(raw)
        for c in self.raw["components"]:
            c["weight"] = 0
        with self.assertRaises(ValueError):
            validate(self.raw)

    def test_render_and_rounding(self):
        config = validate(self.raw)
        image = render(config)
        self.assertEqual(image.mode, "RGBA")
        self.assertEqual(image.width, 1440)
        self.assertEqual(image.getpixel((0, 0))[3], 0)
        self.assertEqual(percent(Decimal("0.5")), "1%")
        self.assertEqual(percent(Decimal("100")), "100%")

    def test_long_labels_and_no_footer(self):
        self.raw["components"] = [{"name": "Long" * 40, "progress": 0, "weight": 1}]
        self.raw["title"] = "Long title " * 12
        self.raw["stage"] = ""
        self.raw["target"] = ""
        self.raw["footer"] = ""
        image = render(validate(self.raw))
        self.assertGreater(image.height, 400)

    def test_cli_writes_png(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "nested" / "card.png"
            with patch.object(sys, "argv", ["generate.py", "--config", str(ROOT / "examples" / "status.example.json"), "--output", str(output)]):
                self.assertEqual(main(), 0)
            with Image.open(output) as image:
                self.assertEqual(image.format, "PNG")
                image.verify()


if __name__ == "__main__":
    unittest.main()

class ThemeTests(unittest.TestCase):
    def test_transparent_interior_and_no_border(self):
        raw = json.loads((ROOT / "examples" / "status.example.json").read_text())
        for colors in (raw["colors"], raw["light_colors"]):
            config = validate({**raw, "colors": colors})
            image = render(config)
            self.assertEqual(image.getpixel((20, 20))[3], 0)
            self.assertEqual(image.getpixel((700, 140))[3], 0)
            self.assertEqual(image.getpixel((720, 2))[3], 0)
            self.assertGreater(image.getbbox()[2], 0)

    def test_both_images(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "card.png"
            with patch.object(sys, "argv", ["generate.py", "--config",
                    str(ROOT / "examples" / "status.example.json"), "--output",
                    str(output), "--both"]):
                self.assertEqual(main(), 0)
            with Image.open(output) as dark, Image.open(output.with_name("card-light.png")) as light:
                self.assertEqual(dark.size, light.size)
                self.assertNotEqual(dark.tobytes(), light.tobytes())

# Copyright (c) 2026 Rithik
# SPDX-License-Identifier: MIT

import json
import unittest

from cleantv import guides
from cleantv.identify import identify


class IdentifyTests(unittest.TestCase):
    def check(self, model, brand, years, guide, size=None):
        info = identify(model)
        self.assertEqual(info.brand, brand, model)
        self.assertEqual(info.years, years, model)
        self.assertEqual(info.guide, guide, model)
        if size:
            self.assertEqual(info.size_inches, size, model)
        return info

    def test_owner_tv(self):
        info = self.check("UA32H4500FuXXl", "Samsung", (2014,), "samsung-orsay", 32)
        self.assertEqual(info.country, "India")
        self.assertEqual(info.series, "Series 4 (H4500)")
        self.assertEqual(info.confidence, "high")
        self.assertTrue(any("no longer receive software updates" in n for n in info.notes))

    def test_samsung_years(self):
        self.check("UN46ES6100", "Samsung", (2012,), "samsung-orsay")
        self.check("UN55KS8000FXZA", "Samsung", (2016,), "samsung-tizen-2015")
        self.check("UN50AU8000FXZA", "Samsung", (2021,), "samsung-tizen-2019")
        self.check("UA43TUE60AKXXL", "Samsung", (2020,), "samsung-tizen-2019")
        self.check("UN55CU7700", "Samsung", (2023,), "samsung-tizen-2022")
        self.check("QN65Q80TAFXZA", "Samsung", (2020,), "samsung-tizen-2019")
        self.check("QN55LS03B", "Samsung", (2022,), "samsung-tizen-2022")
        self.check("UN55U8000F", "Samsung", (2025,), "samsung-tizen-2022")
        self.check("LN40A650A1F", "Samsung", (2008,), "generic")

    def test_ambiguous_samsung_name_offers_both_years(self):
        info = self.check("QN65Q7FAMFXZA", "Samsung", (2017, 2025), "samsung-tizen-2015")
        self.assertEqual(info.confidence, "medium")
        self.assertTrue(any("samsung-tizen-2022" in n for n in info.notes))

    def test_lg(self):
        self.check("OLED65C1PUB", "LG", (2021,), "lg-webos")
        self.check("OLED65C6PUA", "LG", (2016, 2026), "lg-webos")
        self.assertIsNone(identify("OLED65C0PUA").brand)
        self.check("65NANO90UNA", "LG", (2020,), "lg-webos")
        self.check("55UB8500", "LG", (2014,), "lg-webos")
        info = self.check("43LM5700PUA", "LG", (2012, 2019), "lg-webos")
        self.assertTrue(any("generic" in n for n in info.notes))

    def test_sony(self):
        self.check("KD-55X85J", "Sony", (2021,), "google-tv")
        self.check("KD-55XH9505", "Sony", (2020,), "android-tv")
        self.check("XBR-65A9G", "Sony", (2019,), "android-tv")
        self.check("KDL-50W800B", "Sony", (2014,), "generic")
        self.check("K-65XR80", "Sony", (2024, 2025), "google-tv")

    def test_unknown_model(self):
        info = identify("ABC123")
        self.assertIsNone(info.brand)
        self.assertIsNone(info.guide)
        info = identify("ABC123", brand="roku")
        self.assertEqual(info.guide, "roku")
        with self.assertRaises(ValueError):
            identify("  ")

    def test_other_brands_are_not_mistaken_for_samsung_or_lg(self):
        self.assertIsNone(identify("LC32D44U").brand)  # Sharp
        self.check("43LF421U21", "Toshiba", (2021,), "fire-tv", 43)
        self.check("43LF5400", "LG", (2015,), "lg-webos")


class GuideTests(unittest.TestCase):
    def test_owner_tv_gets_the_pre_tizen_guide(self):
        info = identify("UA32H4500FUXXL")
        guide = guides.resolve(info, None)
        self.assertEqual(guide.id, "samsung-orsay")
        text = guides.render_text(guide, info)
        self.assertIn("MENU > Smart Features > Terms & Policy", text)
        self.assertIn("cleantv dns --brand samsung", text)
        self.assertIn("UA32H4500FUXXL: 2014 model, 32 in (81 cm)", text)

    def test_every_guide_renders_in_every_format(self):
        for guide in guides.GUIDES.values():
            text = guides.render_text(guide)
            markdown = guides.render_markdown(guide)
            self.assertTrue(text.isascii() and markdown.isascii(), guide.id)
            self.assertIn("## 1. ", markdown)
            self.assertNotIn("{brand}", text + markdown)
            data = json.loads(guides.render_json(guide))
            self.assertEqual(len(data["steps"]), len(guide.steps) + len(guides.NETWORK_STEPS))
            for step in guides.all_steps(guide):
                self.assertTrue(step.actions and step.why and step.undo, step.title)

    def test_platform_overrides_model(self):
        info = identify("UA32H4500FUXXL")
        self.assertEqual(guides.resolve(info, "generic").id, "generic")


if __name__ == "__main__":
    unittest.main()

import unittest

import fashion


class FashionMetadataTests(unittest.TestCase):
    def test_overlay_layout_does_not_mutate_metadata(self):
        before = fashion.build_description("Soft Academia", "Goth", "outfits")
        original_layout = dict(fashion.CAPTION_LAYOUT)
        fashion.fit_label("An Extremely Long Option Name That Must Shrink", 390)
        fashion.draw_choice_label  # Overlay rendering is intentionally separate.
        after = fashion.build_description("Soft Academia", "Goth", "outfits")
        self.assertEqual(before, after)
        self.assertEqual(original_layout, fashion.CAPTION_LAYOUT)

    def test_long_option_name_clamps_to_safe_width(self):
        label, chosen_font = fashion.fit_label(
            "An Extremely Long Option Name That Must Shrink Cleanly", 390
        )
        measure = fashion.ImageDraw.Draw(fashion.Image.new("RGB", (1, 1)))
        width = measure.textbbox((0, 0), label, font=chosen_font)[2]
        self.assertLessEqual(width, 390)
        top_box = fashion.choice_label_bounds(label, 15)
        bottom_box = fashion.choice_label_bounds(label, 365)
        self.assertGreaterEqual(top_box[1], 0)
        self.assertLessEqual(top_box[3], 405)
        self.assertGreaterEqual(bottom_box[1], 0)
        self.assertLessEqual(bottom_box[3], 405)
        # Global panel positions leave the pink OR divider (y=476..548) clear.
        top_global = (top_box[1] + 42, top_box[3] + 42)
        bottom_global = (bottom_box[1] + 577, bottom_box[3] + 577)
        self.assertLess(top_global[1], 476)
        self.assertGreater(bottom_global[0], 548)

    def test_description_has_inline_lowercase_hashtags(self):
        result = fashion.build_description("Soft Academia", "Goth")
        self.assertIn("Soft Academia or Goth what's your favourite outfits", result)
        self.assertIn("#softacademia #goth #aesthetic #choose #cute #challenge", result)
        self.assertNotIn("\n#", result)

    def test_short_has_twelve_fast_rounds_and_24_style_options(self):
        self.assertEqual(fashion.ROUND_COUNT, 12)
        # The style catalogue may contain more than the 24 picks used in one Short.
        self.assertGreaterEqual(len(fashion.STYLES), 24)
        self.assertAlmostEqual(fashion.DURATION, 38.0, places=2)
        self.assertAlmostEqual(fashion.ROUND_SECONDS, 3.15, places=2)

    def test_render_rejects_wrong_round_count_before_encoding(self):
        with self.assertRaisesRegex(ValueError, "Expected 12 comparison rounds"):
            fashion.render(123, "18+", [])


if __name__ == "__main__":
    unittest.main()

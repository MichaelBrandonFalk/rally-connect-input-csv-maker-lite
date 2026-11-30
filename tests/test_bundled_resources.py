from __future__ import annotations

from unittest import TestCase

from rally_connect_input_csv_maker.schema import bundled_icon_path, bundled_template_path


class BundledResourceTests(TestCase):
    def test_template_and_cross_platform_icon_exist(self) -> None:
        self.assertTrue(bundled_template_path().is_file())
        self.assertTrue(bundled_icon_path().is_file())

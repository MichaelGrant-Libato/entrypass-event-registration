"""Static regression checks for the EntryPass Level 3 QR camera orientation fix."""
from pathlib import Path
from django.conf import settings
from django.test import SimpleTestCase


class CameraMirrorRegressionTests(SimpleTestCase):
    def test_flip_preview_control_is_present(self):
        template = (Path(settings.BASE_DIR) / "checkin/templates/checkin/event_checkin.html").read_text(encoding="utf-8")
        self.assertIn("data-l3-flip-preview", template)
        self.assertIn('type="button"', template)

    def test_scanner_keeps_mirror_decoding_and_full_frame(self):
        js = (Path(settings.BASE_DIR) / "events/static/events/level3-scanner.js").read_text(encoding="utf-8")
        css = (Path(settings.BASE_DIR) / "events/static/events/level3-scanner.css").read_text(encoding="utf-8")
        self.assertIn("disableFlip: false", js)
        self.assertIn("getRunningTrackSettings", js)
        self.assertIn("data-preview-flipped", css)
        self.assertIn("transform: scaleX(-1)", css)
        self.assertNotIn("qrbox:", js)

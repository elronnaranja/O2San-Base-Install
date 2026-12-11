"""Tests for state_trim.py. Run: python3 -m unittest tools/test_state_trim.py"""
import hashlib
import importlib
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

CARD = "# Demo\n\n**Status now.** Live.\n\n**Open.** Nothing.\n\n**Next step.** Wait.\n\n"


def entry(day, n=600):
    return f"## 2026-01-{day:02d} update {day}\n\n- did thing {day} " + "x" * n + "\n\n"


class StateTrim(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        os.environ["STATE_TRIM_OFFICE"] = self.tmp.name
        import state_trim
        self.st = importlib.reload(state_trim)
        (Path(self.tmp.name) / "state").mkdir()
        self.page = Path(self.tmp.name) / "state" / "demo.md"

    def tearDown(self):
        os.environ.pop("STATE_TRIM_OFFICE", None)
        self.tmp.cleanup()

    def sha(self):
        return hashlib.sha256(self.page.read_bytes()).hexdigest()

    def test_moves_word_for_word_and_keeps_newest(self):
        text = CARD + "".join(entry(d, 1500) for d in range(1, 9))
        self.page.write_text(text)
        self.st.main(["apply", str(self.page), "--move", "1-6", "--expect-sha", self.sha()])
        new = self.page.read_text()
        archive = (Path(self.tmp.name) / "archive" / "state" / "demo.md").read_text()
        self.assertIn("**Status now.** Live.", new)
        self.assertIn("update 8", new)
        self.assertNotIn("update 1\n", new)
        self.assertIn(entry(1, 1500).strip(), archive)
        self.assertTrue(len(new.encode()) < 8000)
        for line in text.splitlines():
            if line.strip():
                self.assertTrue(line in new.splitlines() or line in archive.splitlines(), line)
        self.assertTrue(list((Path(self.tmp.name) / "archive" / "backups").rglob("state__demo.md.bak")))

    def test_refuses_when_page_changed(self):
        self.page.write_text(CARD + entry(1) + entry(2) + entry(3))
        old = self.page.read_bytes()
        rc = self.st.main(["apply", str(self.page), "--move", "1", "--expect-sha", "0" * 64])
        self.assertEqual(rc, 1)
        self.assertEqual(self.page.read_bytes(), old)

    def test_old_template_sections_stay_in_the_card(self):
        old_style = "# Demo\n\n## Status\nLive.\n\n## Open / waiting on\n- none\n\n"
        self.page.write_text(old_style + entry(1) + entry(2) + entry(3))
        head, entries = self.st.split(self.page.read_text())
        self.assertIn("## Status", head)
        self.assertEqual(len(entries), 3)

    def test_card_section_below_an_entry_is_refused(self):
        self.page.write_text(CARD + entry(1) + "## Next step\n- x\n")
        with self.assertRaises(self.st.Refused):
            self.st.split(self.page.read_text())

    def test_bad_move_numbers_refused(self):
        self.page.write_text(CARD + entry(1) + entry(2))
        self.assertEqual(self.st.main(["apply", str(self.page), "--move", "5"]), 1)

    def test_crlf_page_keeps_its_lines(self):
        text = (CARD + entry(1, 3000) + entry(2, 3000) + entry(3, 3000)).replace("\n", "\r\n")
        self.page.write_bytes(text.encode())
        self.st.main(["apply", str(self.page), "--move", "1"])
        self.assertIn(b"**Status now.** Live.\r\n", self.page.read_bytes())


if __name__ == "__main__":
    unittest.main()

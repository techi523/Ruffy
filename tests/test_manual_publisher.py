import sqlite3
import tempfile
import unittest
from pathlib import Path

import manual_publisher as mp

class ManualPublisherTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.db_path = self.root / "manual.sqlite3"
        self.con = sqlite3.connect(self.db_path)
        self.con.execute("PRAGMA foreign_keys=ON")
        self.con.executescript("""
            CREATE TABLE groups(id INTEGER PRIMARY KEY, name TEXT NOT NULL, url TEXT NOT NULL UNIQUE);
            CREATE TABLE campaigns(id INTEGER PRIMARY KEY, title TEXT NOT NULL, message TEXT NOT NULL, created_at TEXT NOT NULL);
        """)
        mp.migrate_schema(self.con)
        self.con.execute("INSERT INTO groups(id,name,url) VALUES(1,'Kenya Jobs','https://www.facebook.com/groups/jobs')")
        self.con.execute("INSERT INTO groups(id,name,url) VALUES(2,'General Group','https://www.facebook.com/groups/general')")
        self.con.execute("INSERT INTO campaigns(id,title,message,created_at) VALUES(10,'Existing','Original campaign','2026-01-01')")
        self.con.commit()

    def tearDown(self):
        self.con.close()
        self.temp.cleanup()

    def test_text_can_be_pasted_and_saved(self):
        text = "Line one 😊\n\nhttps://example.com\nThird line"
        campaign_id = mp.create_manual_campaign(self.con, "Manual", text)
        mp.save_manual_campaign(self.con, campaign_id, text, text + "\nEdited")
        row = mp.get_manual_campaign(self.con, campaign_id)
        self.assertEqual(row["original_content"], text)
        self.assertEqual(row["edited_content"], text + "\nEdited")
        self.assertIn("😊", row["original_content"])

    def test_poster_upload_and_persistence_after_restart(self):
        campaign_id = mp.create_manual_campaign(self.con, "Poster campaign", "Advert")
        source = self.root / "poster.webp"
        source.write_bytes(b"RIFF" + b"\x00\x00\x00\x00" + b"WEBPVP8 ")
        relative = mp.copy_poster(source, self.root / "media", campaign_id)
        mp.save_manual_campaign(self.con, campaign_id, "Advert", "Advert", relative)
        self.con.close()
        self.con = sqlite3.connect(self.db_path)
        mp.migrate_schema(self.con)
        row = mp.get_manual_campaign(self.con, campaign_id)
        self.assertEqual(row["poster_path"], relative)
        self.assertIsNotNone(mp.poster_full_path(self.root / "media", row["poster_path"]))

    def test_invalid_poster_content_and_paths_are_rejected(self):
        campaign_id = mp.create_manual_campaign(self.con, "Poster check", "Advert")
        source = self.root / "poster.webp"
        source.write_bytes(b"not really webp")
        with self.assertRaises(ValueError):
            mp.copy_poster(source, self.root / "media", campaign_id)
        self.assertIsNone(mp.poster_full_path(self.root / "media", "../secret.png"))
        self.assertIsNone(mp.poster_full_path(self.root / "media", "manual_campaigns/notes.txt"))

    def test_mislabelled_poster_is_stored_with_detected_type(self):
        campaign_id = mp.create_manual_campaign(self.con, "Desktop poster", "Advert")
        source = self.root / "desktop_poster.png"
        source.write_bytes(b"\xff\xd8\xff" + b"\x00" * 16)
        relative = mp.copy_poster(source, self.root / "media", campaign_id)
        self.assertTrue(relative.endswith(".jpg"))
        self.assertIsNotNone(mp.poster_full_path(self.root / "media", relative))

    def test_gif_and_bmp_posters_are_supported(self):
        campaign_id = mp.create_manual_campaign(self.con, "More posters", "Advert")
        samples = [
            ("desktop.gif", b"GIF89a" + b"\x00" * 16, ".gif"),
            ("desktop.bmp", b"BM" + b"\x00" * 16, ".bmp"),
        ]
        for filename, header, suffix in samples:
            source = self.root / filename
            source.write_bytes(header)
            relative = mp.copy_poster(source, self.root / "media", campaign_id)
            self.assertTrue(relative.endswith(suffix))
            self.assertIsNotNone(mp.poster_full_path(self.root / "media", relative))

    def test_publication_outcome_must_be_explicit(self):
        campaign_id = mp.create_manual_campaign(self.con, "Outcome", "Advert")
        with self.assertRaises(ValueError):
            mp.record_manual_publication(self.con, campaign_id, 1, "")
        with self.assertRaises(ValueError):
            mp.record_manual_publication(self.con, campaign_id, 1, "Probably posted")

    def test_saved_campaign_can_be_reopened_and_edited(self):
        campaign_id = mp.create_manual_campaign(self.con, "Editable", "First version")
        mp.save_manual_campaign(self.con, campaign_id, "First version", "Second version", "", "Approved")
        reopened = mp.get_manual_campaign(self.con, campaign_id)
        self.assertEqual(reopened["edited_content"], "Second version")
        self.assertEqual(reopened["status"], "Approved")

    def test_existing_campaigns_and_groups_remain_intact(self):
        mp.create_manual_campaign(self.con, "New manual", "Advert")
        self.assertEqual(self.con.execute("SELECT title FROM campaigns WHERE id=10").fetchone()[0], "Existing")
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM groups WHERE id IN (1,2)").fetchone()[0], 2)

    def test_enhancement_does_not_destroy_original(self):
        original = "Housekeeping enquiry\n\nContact on WhatsApp later."
        campaign_id = mp.create_manual_campaign(self.con, "Enhanced", original)
        mp.save_manual_campaign(self.con, campaign_id, original, original)
        enhanced = mp.enhance(mp.ENHANCEMENTS[1], original, {"category": "housekeeping", "destination": "Saudi Arabia"})
        self.assertNotEqual(enhanced["text"], original)
        self.assertEqual(mp.get_manual_campaign(self.con, campaign_id)["original_content"], original)
        self.assertNotIn("SR 9999", enhanced["text"])

    def test_selected_groups_are_associated(self):
        campaign_id = mp.create_manual_campaign(self.con, "Groups", "Advert")
        mp.set_campaign_groups(self.con, campaign_id, [1, 2])
        self.assertEqual(mp.get_campaign_groups(self.con, campaign_id), [1, 2])

    def test_publishing_requires_explicit_recorded_outcome(self):
        campaign_id = mp.create_manual_campaign(self.con, "Publish", "Advert")
        self.assertEqual(mp.list_publication_history(self.con, campaign_id), [])
        history_id = mp.record_manual_publication(self.con, campaign_id, 1, "Published", "Human confirmed")
        mp.update_manual_metrics(self.con, history_id, 4, 2, 1)
        row = mp.list_publication_history(self.con, campaign_id)[0]
        self.assertEqual(row[4], "Published")
        self.assertTrue(row[5])
        self.assertEqual((row[7], row[8], row[9]), (4, 2, 1))

    def test_draft_save_and_load(self):
        payload = {"title": "Draft", "edited_content": "Saved locally", "selected_groups": [1]}
        mp.save_draft(self.root, payload)
        self.assertEqual(mp.load_draft(self.root), payload)

    def test_example_post_uses_safe_enquiry_wording(self):
        self.assertEqual(mp.EXAMPLE_TITLE, "Saudi Arabia Opportunities — Kenyan Applicants")
        self.assertIn("Ruffy Agency", mp.EXAMPLE_POST)
        self.assertIn(mp.WHATSAPP_LINK, mp.EXAMPLE_POST)
        self.assertIn("must be confirmed", mp.EXAMPLE_POST.lower())
        self.assertIn("not guaranteed", mp.EXAMPLE_POST.lower())
        self.assertNotIn("100% guaranteed", mp.EXAMPLE_POST.lower())

if __name__ == "__main__":
    unittest.main()

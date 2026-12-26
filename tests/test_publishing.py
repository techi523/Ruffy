import sqlite3
import tempfile
import unittest
from pathlib import Path

import publishing as pub

class PublishingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.db_path = self.root / "test.sqlite3"
        self.con = sqlite3.connect(self.db_path)
        self.con.execute("PRAGMA foreign_keys=ON")
        self.con.executescript("""
            CREATE TABLE groups(id INTEGER PRIMARY KEY, name TEXT NOT NULL, url TEXT NOT NULL UNIQUE);
            CREATE TABLE campaigns(id INTEGER PRIMARY KEY, title TEXT NOT NULL, message TEXT NOT NULL, created_at TEXT NOT NULL);
        """)
        pub.migrate_publishing_schema(self.con)
        self.con.execute("INSERT INTO groups(id,name,url) VALUES(1,'Group A','https://www.facebook.com/groups/a')")
        self.con.execute("INSERT INTO groups(id,name,url) VALUES(2,'Group B','https://www.facebook.com/groups/b')")
        self.con.commit()

    def tearDown(self):
        self.con.close()
        self.temp.cleanup()

    def test_migration_adds_asset_and_config_columns(self):
        campaign_columns = {row[1] for row in self.con.execute("PRAGMA table_info(campaigns)")}
        config_columns = {row[1] for row in self.con.execute("PRAGMA table_info(group_config)")}
        self.assertTrue({"approved", "poster_path", "video_path", "target_country"}.issubset(campaign_columns))
        self.assertTrue({"group_id", "enabled", "asset_policy", "updated_at"}.issubset(config_columns))

    def test_copy_campaign_asset_validates_and_stores(self):
        source = self.root / "poster.png"
        payload = b"\x89PNG\r\n\x1a\n" + b"fake image data"
        source.write_bytes(payload)
        relative = pub.copy_campaign_asset(source, self.root / "assets", 7, "poster")
        stored = pub.asset_full_path(self.root / "assets", relative, "poster")
        self.assertIsNotNone(stored)
        self.assertEqual(stored.read_bytes(), payload)
        bad = self.root / "notes.txt"
        bad.write_text("not media", encoding="utf-8")
        with self.assertRaises(ValueError):
            pub.copy_campaign_asset(bad, self.root / "assets", 7, "poster")

    def test_mislabelled_media_and_traversal_are_rejected(self):
        source = self.root / "poster.png"
        source.write_bytes(b"not really a png")
        with self.assertRaises(ValueError):
            pub.copy_campaign_asset(source, self.root / "assets", 7, "poster")
        self.assertIsNone(pub.asset_full_path(self.root / "assets", "../secret.png", "poster"))
        self.assertIsNone(pub.asset_full_path(self.root / "assets", "campaign_7/notes.txt", "poster"))

    def test_asset_copy_does_not_overwrite_same_second_file(self):
        source = self.root / "poster.png"
        source.write_bytes(b"\x89PNG\r\n\x1a\n" + b"first")
        first = pub.copy_campaign_asset(source, self.root / "assets", 7, "poster")
        second = pub.copy_campaign_asset(source, self.root / "assets", 7, "poster")
        self.assertNotEqual(first, second)

    def test_save_and_bulk_apply_group_config(self):
        pub.save_group_config(self.con, 1, {
            "enabled": 1,
            "permission": "Admin approved",
            "approval_required": 0,
            "category": "housekeeping",
            "country": "Kenya",
            "asset_policy": "Poster",
            "notes": "Check weekly",
        })
        saved = pub.get_group_config(self.con, 1, "Unverified")
        self.assertEqual(saved["permission"], "Admin approved")
        self.assertEqual(saved["asset_policy"], "Poster")
        count = pub.bulk_apply_group_config(self.con, [1, 2], {
            "enabled": 1,
            "permission": "Posting allowed",
            "approval_required": 0,
            "category": "general labour",
            "country": "Kenya",
            "asset_policy": "Either",
            "notes": "",
        })
        self.assertEqual(count, 2)
        self.assertEqual(pub.get_group_config(self.con, 2)["permission"], "Posting allowed")

    def test_readiness_progression_from_setup_to_ready(self):
        source = self.root / "poster.png"
        source.write_bytes(b"\x89PNG\r\n\x1a\n" + b"fake image data")
        relative = pub.copy_campaign_asset(source, self.root / "assets", 1, "poster")
        self.con.execute("""INSERT INTO campaigns(id,title,message,created_at,approved,poster_path)
            VALUES(1,'Test','Advert','2026-01-01',0,?)""", (relative,))
        self.con.commit()
        row = self.con.execute("SELECT * FROM campaigns WHERE id=1").fetchone()
        campaign = pub.campaign_dict(row)
        config = pub.get_group_config(self.con, 1, "Unverified")
        self.assertEqual(pub.calculate_readiness(campaign, config, self.root / "assets")[0], "Needs permission")
        config["permission"] = "Admin approved"
        self.assertEqual(pub.calculate_readiness(campaign, config, self.root / "assets")[0], "Campaign not approved")
        campaign["approved"] = 1
        self.assertEqual(pub.calculate_readiness(campaign, config, self.root / "assets")[0], "Ready")
        config["asset_policy"] = "Video"
        self.assertEqual(pub.calculate_readiness(campaign, config, self.root / "assets")[0], "Needs asset")

if __name__ == "__main__":
    unittest.main()

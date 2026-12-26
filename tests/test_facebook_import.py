import io
import json
import sqlite3
import unittest
import zipfile
from unittest.mock import patch

import facebook_import as fi

OLD_GROUPS_SCHEMA = """
CREATE TABLE groups (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 name TEXT NOT NULL,
 url TEXT NOT NULL UNIQUE,
 permission TEXT NOT NULL DEFAULT 'Unverified',
 notes TEXT DEFAULT '',
 active INTEGER NOT NULL DEFAULT 1
);
"""


class FacebookImportTests(unittest.TestCase):
    def setUp(self):
        self.connections = []

    def tearDown(self):
        for con in self.connections:
            con.close()

    def make_db(self):
        con = sqlite3.connect(":memory:")
        self.connections.append(con)
        con.execute("PRAGMA foreign_keys=ON")
        con.executescript(OLD_GROUPS_SCHEMA)
        fi.migrate_schema(con)
        return con

    def test_url_validation(self):
        valid = fi.normalise_group_url("https://www.facebook.com/groups/1234567890/?foo=bar")
        self.assertIsNotNone(valid)
        self.assertEqual(valid.canonical_url, "https://www.facebook.com/groups/1234567890")
        self.assertEqual(valid.group_id, "1234567890")
        self.assertIsNone(fi.normalise_group_url("https://www.facebook.com/profile.php?id=1"))
        self.assertIsNone(fi.normalise_group_url("https://example.com/groups/123"))
        self.assertIsNone(fi.normalise_group_url("https://www.facebook.com/groups/"))
        self.assertIsNone(fi.normalise_group_url("not a url"))

    def test_csv_scan_extracts_records(self):
        text = ("name,url,permission,notes\n"
                "Kenya Jobs,https://www.facebook.com/groups/111,Unverified,Check rules\n"
                "Nurse Group,https://m.facebook.com/groups/222,Posting allowed,\n"
                "Bad,,,\n")
        result = fi.scan_bytes(text.encode("utf-8"), "groups.csv")
        self.assertEqual(len(result.records), 2)
        self.assertEqual(result.records[0].name, "Kenya Jobs")
        self.assertEqual(result.records[1].permission, "Posting allowed")

    def test_json_scan_recursive(self):
        document = {
            "data": {
                "groups": [
                    {"name": "Saudi Jobs", "group_url": "https://www.facebook.com/groups/333", "id": "333"},
                    {"group": {"name": "Hospitality Crew", "url": "https://web.facebook.com/groups/hospitality-crew"}},
                ]
            }
        }
        result = fi.scan_bytes(json.dumps(document).encode("utf-8"), "groups.json")
        self.assertEqual(len(result.records), 2)
        names = {record.name for record in result.records}
        self.assertEqual(names, {"Saudi Jobs", "Hospitality Crew"})

    def test_html_anchor_scan(self):
        markup = ('<html><body><a href="https://www.facebook.com/groups/444">Warehouse Jobs Kenya</a>'
                  '<div><a href="https://m.facebook.com/groups/555/">Cleaning Group</a></div></body></html>')
        result = fi.scan_bytes(markup.encode("utf-8"), "groups.html")
        self.assertEqual(len(result.records), 2)
        names = {record.name for record in result.records}
        self.assertEqual(names, {"Warehouse Jobs Kenya", "Cleaning Group"})

    def test_txt_line_scan(self):
        text = ("Hotel Jobs, https://www.facebook.com/groups/666\n"
                "https://www.facebook.com/groups/777\n")
        result = fi.scan_bytes(text.encode("utf-8"), "groups.txt")
        self.assertEqual(len(result.records), 2)
        self.assertEqual(result.records[0].name, "Hotel Jobs")

    def test_zip_scan_with_nested_archive(self):
        inner_buffer = io.BytesIO()
        with zipfile.ZipFile(inner_buffer, "w") as inner:
            inner.writestr("groups/your_groups.json", json.dumps([
                {"name": "Nested Group", "url": "https://www.facebook.com/groups/888"}
            ]))
        outer_buffer = io.BytesIO()
        with zipfile.ZipFile(outer_buffer, "w") as outer:
            outer.writestr("html/groups.html", '<a href="https://www.facebook.com/groups/999">Outer Group</a>')
            outer.writestr("nested.zip", inner_buffer.getvalue())
            outer.writestr("readme.txt", "no group data here")
        result = fi.scan_bytes(outer_buffer.getvalue(), "facebook.zip")
        names = {record.name for record in result.records}
        self.assertIn("Nested Group", names)
        self.assertIn("Outer Group", names)
        self.assertGreaterEqual(result.files_scanned, 2)

    def test_zip_path_traversal_skipped(self):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("../evil.csv", "name,url\nEvil,https://www.facebook.com/groups/999\n")
            archive.writestr("safe.csv", "name,url\nSafe,https://www.facebook.com/groups/1000\n")
        result = fi.scan_bytes(buffer.getvalue(), "facebook.zip")
        self.assertTrue(any("unsafe path" in warning for warning in result.warnings))
        self.assertEqual(len(result.records), 1)
        self.assertEqual(result.records[0].name, "Safe")

    def test_oversized_zip_member_skipped(self):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("groups.csv", "name,url\nBig,https://www.facebook.com/groups/1001\n")
        with patch.object(fi, "MAX_MEMBER_BYTES", 10):
            result = fi.scan_bytes(buffer.getvalue(), "facebook.zip")
        self.assertTrue(any("too large" in warning for warning in result.warnings))
        self.assertEqual(result.records, [])

    def test_invalid_archive_raises(self):
        with self.assertRaises(Exception):
            fi.scan_bytes(b"not a zip archive", "broken.zip")

    def test_unsupported_file_reported(self):
        result = fi.scan_bytes(b"\x89PNG\r\n\x1a\n", "photo.png")
        self.assertEqual(result.unsupported_files, ["photo.png"])
        self.assertEqual(result.records, [])

    def test_no_group_data_reported(self):
        result = fi.scan_bytes("ordinary notes".encode("utf-8"), "notes.txt")
        self.assertEqual(result.records, [])
        self.assertEqual(result.unsupported_files, [])

    def test_large_file_rejected(self):
        with patch.object(fi, "MAX_FILE_BYTES", 10):
            with self.assertRaises(ValueError):
                fi.scan_bytes(b"x" * 20, "groups.csv")

    def test_migration_preserves_existing_rows(self):
        con = sqlite3.connect(":memory:")
        self.connections.append(con)
        con.execute("PRAGMA foreign_keys=ON")
        con.executescript(OLD_GROUPS_SCHEMA)
        con.execute("INSERT INTO groups(name,url,permission,notes) VALUES(?,?,?,?)",
                    ("Original Group", "https://www.facebook.com/groups/42", "Unverified", "keep me"))
        fi.migrate_schema(con)
        columns = {row[1] for row in con.execute("PRAGMA table_info(groups)")}
        self.assertTrue({"facebook_group_id", "source", "source_key", "imported_at", "last_checked"}.issubset(columns))
        row = con.execute("SELECT name,url,source,notes FROM groups").fetchone()
        self.assertEqual(row, ("Original Group", "https://www.facebook.com/groups/42", "manual", "keep me"))
        tables = {row[0] for row in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        self.assertTrue({"import_batches", "import_rows"}.issubset(tables))
        batch_columns = {row[1] for row in con.execute("PRAGMA table_info(import_batches)")}
        row_columns = {row[1] for row in con.execute("PRAGMA table_info(import_rows)")}
        self.assertIn("skipped_count", batch_columns)
        self.assertTrue({"quality_score", "quality_band"}.issubset(row_columns))

    def test_prepare_dedupe_existing_and_batch(self):
        con = self.make_db()
        con.execute("""INSERT INTO groups(name,url,permission,notes,source,source_key,facebook_group_id)
            VALUES(?,?,?,?,?,?,?)""",
            ("Existing", "https://www.facebook.com/groups/111", "Unverified", "", "manual", "111", "111"))
        records = [
            fi.ImportRecord(name="Existing", url="https://www.facebook.com/groups/111/"),
            fi.ImportRecord(name="New", url="https://www.facebook.com/groups/222", group_id="222"),
            fi.ImportRecord(name="Batch duplicate", url="https://www.facebook.com/groups/222/"),
            fi.ImportRecord(name="Invalid", url="https://example.com/groups/333"),
        ]
        prepared = fi.prepare_import(records, con)
        self.assertEqual([item.status for item in prepared], ["duplicate", "import", "duplicate", "invalid"])
        self.assertIn("Already in tracker", prepared[0].reason)
        self.assertIn("Duplicate in this import", prepared[2].reason)
        self.assertIn("No valid Facebook group URL", prepared[3].reason)

    def test_commit_import_records_history(self):
        con = self.make_db()
        records = [
            fi.ImportRecord(name="Group A", url="https://www.facebook.com/groups/1200", group_id="1200", source_file="export.zip"),
            fi.ImportRecord(name="Group B", url="https://www.facebook.com/groups/1201", source_file="export.zip"),
            fi.ImportRecord(name="Broken", url="https://example.com/groups/1202", source_file="export.zip"),
        ]
        prepared = fi.prepare_import(records, con)
        summary = fi.commit_import(con, prepared, {
            "source_filename": "facebook.zip",
            "source_type": "zip",
            "sha256": "abc123",
            "unsupported_files": ["image.png"],
            "warnings": ["decoded with cp1252 fallback"],
        })
        self.assertEqual(summary["imported"], 2)
        self.assertEqual(summary["invalid"], 1)
        self.assertEqual(con.execute("SELECT COUNT(*) FROM groups").fetchone()[0], 2)
        batch = con.execute("SELECT source_filename,source_type,sha256,unsupported_count FROM import_batches").fetchone()
        self.assertEqual(batch, ("facebook.zip", "zip", "abc123", 1))
        self.assertEqual(con.execute("SELECT COUNT(*) FROM import_rows").fetchone()[0], 3)
        group = con.execute("SELECT source,source_key,facebook_group_id FROM groups WHERE name='Group A'").fetchone()
        self.assertEqual(group, ("facebook_zip_import", "1200", "1200"))

    def test_missing_name_is_reported_not_invented(self):
        prepared = fi.prepare_import([
            fi.ImportRecord(url="https://www.facebook.com/groups/1300", source_file="export.json")
        ], self.make_db())
        self.assertEqual(prepared[0].status, "import")
        self.assertEqual(prepared[0].name, fi.UNKNOWN_NAME)
        self.assertIn("missing in export", prepared[0].notes)

    def test_quality_scoring_ranks_complete_records_first(self):
        con = self.make_db()
        records = [
            fi.ImportRecord(name="Sparse", url="https://www.facebook.com/groups/1400", source_file="notes.txt"),
            fi.ImportRecord(name="Complete", url="https://www.facebook.com/groups/1401", group_id="1401",
                            permission="Posting allowed", notes="Active hiring group", source_file="groups.csv"),
        ]
        prepared = fi.sort_by_quality(fi.prepare_import(records, con))
        self.assertEqual(prepared[0].name, "Complete")
        self.assertGreaterEqual(prepared[0].quality_score, fi.QUALITY_HIGH)
        self.assertEqual(prepared[0].quality_band, "High")
        self.assertLess(prepared[1].quality_score, prepared[0].quality_score)
        self.assertIn("Numeric ID derived from URL", prepared[1].quality_reasons)
        self.assertIn("Permission unknown", prepared[1].quality_reasons)

    def test_duplicate_and_invalid_rank_after_imports(self):
        con = self.make_db()
        con.execute("""INSERT INTO groups(name,url,permission,notes,source,source_key,facebook_group_id)
            VALUES(?,?,?,?,?,?,?)""",
            ("Existing", "https://www.facebook.com/groups/1500", "Unverified", "", "manual", "1500", "1500"))
        records = [
            fi.ImportRecord(name="Broken", url="https://example.com/groups/1501", source_file="groups.csv"),
            fi.ImportRecord(name="Existing", url="https://www.facebook.com/groups/1500", source_file="groups.csv"),
            fi.ImportRecord(name="Valid", url="https://www.facebook.com/groups/1502", group_id="1502", source_file="groups.csv"),
        ]
        prepared = fi.sort_by_quality(fi.prepare_import(records, con))
        self.assertEqual([item.status for item in prepared], ["import", "duplicate", "invalid"])
        self.assertEqual(prepared[1].quality_band, "Duplicate")
        self.assertEqual(prepared[2].quality_band, "Invalid")

    def test_low_quality_rows_are_skipped_and_recorded(self):
        con = self.make_db()
        records = [
            fi.ImportRecord(name="Complete", url="https://www.facebook.com/groups/1600", group_id="1600",
                            permission="Admin approved", notes="Checked rules", source_file="groups.json"),
            fi.ImportRecord(name="Sparse", url="https://www.facebook.com/groups/1601", source_file="groups.txt"),
        ]
        prepared = fi.mark_low_quality_skipped(fi.prepare_import(records, con), fi.QUALITY_USABLE)
        self.assertEqual([item.status for item in prepared], ["import", "skip"])
        summary = fi.commit_import(con, prepared, {"source_filename": "facebook.zip", "source_type": "zip"})
        self.assertEqual(summary["imported"], 1)
        self.assertEqual(summary["skipped"], 1)
        batch = con.execute("SELECT imported_count,skipped_count FROM import_batches").fetchone()
        self.assertEqual(batch, (1, 1))
        rows = con.execute("SELECT status,quality_score,quality_band FROM import_rows ORDER BY row_number").fetchall()
        self.assertEqual([row[0] for row in rows], ["import", "skip"])
        self.assertGreaterEqual(rows[0][1], fi.QUALITY_HIGH)
        self.assertEqual(rows[1][2], "Skipped")

    def test_activity_export_files_are_skipped(self):
        document = {
            "data": [{"name": "Notification Group", "url": "https://www.facebook.com/groups/1700"}]
        }
        warnings = []
        records, unsupported = fi.parse_file_bytes(json.dumps(document).encode("utf-8"), "notifications.json", warnings)
        self.assertEqual(records, [])
        self.assertEqual(unsupported, [])
        self.assertTrue(any("activity/feed file" in warning for warning in warnings))

    def test_permission_negatives_are_not_treated_as_allowed(self):
        self.assertEqual(fi._find_permission({"status": "Not allowed to post jobs"}), "No recruitment posts")
        self.assertEqual(fi._find_permission({"permission": "Not approved"}), "Unverified")
        self.assertEqual(fi._find_permission({"permission": "Posting allowed"}), "Posting allowed")

    def test_json_node_limit_bounds_work(self):
        document = {"groups": [
            {"name": f"Group {index}", "url": f"https://www.facebook.com/groups/{1800 + index}"}
            for index in range(20)
        ]}
        with patch.object(fi, "MAX_JSON_NODES", 8):
            result = fi.scan_bytes(json.dumps(document).encode("utf-8"), "groups.json")
        self.assertLessEqual(len(result.records), 8)

    def test_commit_import_rolls_back_on_failure(self):
        con = self.make_db()
        prepared = fi.prepare_import([
            fi.ImportRecord(name="Atomic Group", url="https://www.facebook.com/groups/1900", group_id="1900")
        ], con)
        con.execute("""CREATE TRIGGER fail_import_rows BEFORE INSERT ON import_rows
            BEGIN SELECT RAISE(ABORT, 'forced failure'); END""")
        con.commit()
        with self.assertRaises(sqlite3.DatabaseError):
            fi.commit_import(con, prepared, {"source_filename": "groups.csv", "source_type": "csv"})
        self.assertEqual(con.execute("SELECT COUNT(*) FROM groups").fetchone()[0], 0)
        self.assertEqual(con.execute("SELECT COUNT(*) FROM import_batches").fetchone()[0], 0)


if __name__ == "__main__":
    unittest.main()

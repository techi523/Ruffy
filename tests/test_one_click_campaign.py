import sqlite3
import tempfile
import unittest
from pathlib import Path

import one_click_campaign as oc
import publishing as pub

INSTRUCTION = (
    "Recruitment enquiry for Kenya applicants.\n"
    "Category: housekeeping and hospitality\n"
    "Destination: Saudi Arabia\n"
    "Verified salary: 1200 SAR\n"
    "Verified eligibility: adults with valid travel documents"
)


class OneClickCampaignTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.con = sqlite3.connect(self.root / "one_click.sqlite3")
        self.con.execute("PRAGMA foreign_keys=ON")
        self.con.executescript("""
            CREATE TABLE groups(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                url TEXT NOT NULL UNIQUE,
                permission TEXT NOT NULL DEFAULT 'Unverified',
                notes TEXT DEFAULT '',
                active INTEGER NOT NULL DEFAULT 1
            );
            CREATE TABLE campaigns(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                message TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE activity(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                group_id INTEGER NOT NULL REFERENCES groups(id),
                campaign_id INTEGER REFERENCES campaigns(id),
                status TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                notes TEXT DEFAULT ''
            );
        """)
        pub.migrate_publishing_schema(self.con)
        oc.migrate_schema(self.con)
        self.con.executemany(
            "INSERT INTO groups(id,name,url,permission,notes,active) VALUES(?,?,?,?,?,1)",
            [
                (1, "Kenya Jobs Group", "https://www.facebook.com/groups/111/", "Posting allowed", ""),
                (2, "No Ads Group", "https://www.facebook.com/groups/222/", "No recruitment posts", ""),
                (3, "General Community", "https://www.facebook.com/groups/333/", "Unverified", ""),
            ],
        )
        self.con.execute(
            "INSERT INTO campaigns(id,title,message,created_at) VALUES(10,'Existing','Existing message','2026-01-01')"
        )
        self.con.commit()

    def tearDown(self):
        self.con.close()
        self.temp.cleanup()

    def create_campaign(self, instruction=INSTRUCTION):
        generated = oc.generate_from_instruction(instruction)["content"]["full_text"]
        return oc.create_campaign(self.con, "Test campaign", instruction, generated, generated)

    def test_generation_uses_verified_facts_without_invention(self):
        result = oc.generate_from_instruction(INSTRUCTION)
        text = result["content"]["full_text"]
        self.assertIn("Salary: 1200 SAR.", text)
        self.assertIn("Employer identity: not disclosed", text)
        self.assertIn("not guaranteed", text)
        self.assertIn("WhatsApp", text)
        self.assertIn("#", text)
        self.assertIn("poster_svg", result)

    def test_unlabelled_details_are_not_presented_as_verified(self):
        result = oc.generate_from_instruction(
            "General recruitment enquiry for applicants.\nSalary: 9999 USD\nEmployer: Mystery Company"
        )
        text = result["content"]["full_text"]
        self.assertIn("Salary: Not verified in this campaign", text)
        self.assertIn("Employer identity: not disclosed", text)
        self.assertNotIn("Verified employer: Mystery Company", text)

    def test_save_and_reopen_preserve_original_instruction(self):
        campaign_id = self.create_campaign()
        ids, mode, _, _, _, _ = [], oc.SELECTION_MODES[0], 0, 0, True, True
        new_generated = "Generated replacement text for review."
        new_approved = "Approved replacement text for assisted publishing."
        oc.save_campaign(self.con, campaign_id, "Renamed", new_generated, new_approved, "",
                         "Approved", "A", mode, ids, 0, 0, True, True, True)
        row = oc.get_campaign(self.con, campaign_id)
        self.assertEqual(row["instruction"], INSTRUCTION)
        self.assertEqual(row["name"], "Renamed")
        self.assertEqual(row["approved_content"], new_approved)
        regular = self.con.execute("SELECT title,message FROM campaigns WHERE id=?", (row["campaign_id"],)).fetchone()
        self.assertEqual(regular[0], "Renamed")
        self.assertEqual(regular[1], new_approved)

    def test_save_refuses_to_overwrite_approved_content_without_confirmation(self):
        campaign_id = self.create_campaign()
        with self.assertRaises(PermissionError):
            oc.save_campaign(self.con, campaign_id, "Test campaign", "New generated copy", "New approved copy")
        oc.save_campaign(self.con, campaign_id, "Test campaign", "New generated copy",
                         "New approved copy", confirm_overwrite=True)
        self.assertEqual(oc.get_campaign(self.con, campaign_id)["approved_content"], "New approved copy")

    def test_queue_excludes_prohibited_and_unknown_groups(self):
        campaign_id = self.create_campaign()
        result = oc.build_queue(self.con, campaign_id)
        self.assertEqual(result["selected"], 1)
        rows = oc.queue_rows(self.con, campaign_id)
        self.assertEqual([row["group_id"] for row in rows], [1])
        reasons = {item["group_id"]: item["reason"] for item in result["reasons"]}
        self.assertEqual(reasons[2], "Recruitment prohibited")
        self.assertEqual(reasons[3], "Permission unknown")

    def test_manual_approval_allows_unknown_group_with_review(self):
        campaign_id = self.create_campaign()
        oc.save_campaign(self.con, campaign_id, "Test campaign", "Generated", "Approved copy for review.",
                         selection_mode="Manually approved groups", selected_group_ids=[3], confirm_overwrite=True)
        result = oc.build_queue(self.con, campaign_id)
        self.assertEqual(result["needs_review"], 1)
        rows = {row["group_id"]: row for row in oc.queue_rows(self.con, campaign_id)}
        self.assertIn(3, rows)
        self.assertEqual(rows[3]["status"], "Needs review")
        self.assertNotIn(2, rows)

    def test_exclude_attempted_groups_across_campaigns(self):
        first = self.create_campaign()
        oc.build_queue(self.con, first)
        first_queue = oc.queue_rows(self.con, first)[0]
        oc.record_result(self.con, first_queue["id"], "Published", "Confirmed manually")
        second = self.create_campaign()
        result = oc.build_queue(self.con, second)
        self.assertEqual(result["selected"], 0)
        self.assertIn("Previously attempted", [item["reason"] for item in result["reasons"]])

    def test_results_require_explicit_outcome_and_retry_resets_failed_group(self):
        campaign_id = self.create_campaign()
        oc.build_queue(self.con, campaign_id)
        queue_id = oc.queue_rows(self.con, campaign_id)[0]["id"]
        with self.assertRaises(ValueError):
            oc.record_result(self.con, queue_id, "")
        opened = oc.mark_opened(self.con, queue_id)
        self.assertEqual(opened["group_id"], 1)
        result = oc.record_result(self.con, queue_id, "Published", "Published by administrator", 2, 1, 1)
        self.assertEqual(result["status"], "Published")
        row = oc.queue_rows(self.con, campaign_id)[0]
        self.assertTrue(row["opened_at"])
        self.assertTrue(row["confirmed_at"])
        self.assertEqual((row["enquiries"], row["applications"], row["qualified_applications"]), (2, 1, 1))
        oc.record_result(self.con, queue_id, "Failed", "Could not post")
        oc.retry_failed(self.con, queue_id)
        retried = oc.queue_rows(self.con, campaign_id)[0]
        self.assertEqual(retried["status"], "Queued")
        self.assertEqual(retried["outcome"], "")

    def test_report_contains_only_recorded_data(self):
        campaign_id = self.create_campaign()
        oc.build_queue(self.con, campaign_id)
        queue_id = oc.queue_rows(self.con, campaign_id)[0]["id"]
        oc.record_result(self.con, queue_id, "Skipped", "Group declined recruitment posts")
        report = oc.build_report(self.con, campaign_id)
        self.assertIn("Test campaign", report)
        self.assertIn(INSTRUCTION, report)
        self.assertIn("Approved post:", report)
        self.assertIn("Skipped: 1", report)
        self.assertIn("Group declined recruitment posts", report)

    def test_recovery_pauses_running_campaign_without_assuming_publication(self):
        campaign_id = self.create_campaign()
        oc.build_queue(self.con, campaign_id)
        queue_id = oc.queue_rows(self.con, campaign_id)[0]["id"]
        oc.set_status(self.con, campaign_id, "Running")
        oc.mark_opened(self.con, queue_id)
        oc.migrate_schema(self.con)
        campaign = oc.get_campaign(self.con, campaign_id)
        self.assertEqual(campaign["status"], "Paused")
        queue = oc.queue_rows(self.con, campaign_id)[0]
        self.assertEqual(queue["status"], "Needs review")
        self.assertEqual(queue["confirmed_at"], "")
        actions = [row["action"] for row in oc.activity_rows(self.con, campaign_id)]
        self.assertIn("Recovered after restart", actions)

    def test_existing_campaigns_and_groups_remain_intact(self):
        self.create_campaign()
        self.assertEqual(self.con.execute("SELECT title FROM campaigns WHERE id=10").fetchone()[0], "Existing")
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM groups").fetchone()[0], 3)


if __name__ == "__main__":
    unittest.main()

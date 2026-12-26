import os
import sqlite3
import tempfile
import unittest
import urllib.error
from pathlib import Path

import autonomous_campaign as au
import one_click_campaign as oc
import publishing as pub

INSTRUCTION = (
    "Verified title: Housekeeping assistant\n"
    "Category: hospitality\n"
    "Destination: Saudi Arabia\n"
    "Verified salary: 1200 SAR\n"
    "Verified eligibility: adults with valid travel documents\n"
    "Source: administrator-verified instruction\n"
    "Verification: verified"
)

ENV_KEYS = (
    "RUFFY_META_ACCESS_TOKEN", "RUFFY_META_APP_ID", "RUFFY_META_GRANTED_PERMISSIONS",
    "RUFFY_META_AUTHORIZED_GROUP_IDS", "RUFFY_META_AUTHORIZED_PAGE_IDS",
    "RUFFY_META_GRAPH_VERSION", "RUFFY_META_SCHEDULE_TIMESTAMP",
)


class FakeResponse:
    def __init__(self, body: str):
        self.body = body

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return self.body.encode("utf-8")


class AutonomousCampaignTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.con = sqlite3.connect(self.root / "autonomous.sqlite3")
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
        au.migrate_schema(self.con)
        self.con.executemany(
            "INSERT INTO groups(id,name,url,permission,notes,active) VALUES(?,?,?,?,?,1)",
            [
                (1, "Kenya Hospitality Jobs", "https://www.facebook.com/groups/111/", "Posting allowed", ""),
                (2, "No Ads Group", "https://www.facebook.com/groups/222/", "No recruitment posts", ""),
                (3, "Unknown Rules", "https://www.facebook.com/groups/333/", "Unverified", ""),
                (4, "Invalid Destination", "https://example.com/groups/444/", "Posting allowed", ""),
            ],
        )
        self.con.execute(
            """INSERT INTO group_config(group_id,enabled,permission,approval_required,category,country,asset_policy,notes,updated_at)
               VALUES(1,1,'Posting allowed',0,'Recruitment','Kenya / Saudi Arabia','Either','','2026-01-01')"""
        )
        self.con.commit()
        self.old_env = {key: os.environ.get(key) for key in ENV_KEYS}
        for key in ENV_KEYS:
            os.environ.pop(key, None)

    def tearDown(self):
        self.con.close()
        self.temp.cleanup()
        for key, value in self.old_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    def enable_autonomous(self, **overrides):
        values = {
            "autonomous_mode": "1",
            "auto_content_generation": "1",
            "auto_content_validation": "1",
            "auto_content_approval": "1",
            "auto_group_selection": "1",
            "auto_queue_creation": "1",
            "authorized_auto_publishing": "0",
            "auto_reporting": "1",
        }
        values.update(overrides)
        au.save_settings(self.con, values)

    def generated(self):
        return oc.generate_from_instruction(INSTRUCTION)["content"]["full_text"]

    def test_default_settings_keep_autonomous_and_publishing_off(self):
        settings = au.get_settings(self.con)
        self.assertEqual(settings["autonomous_mode"], "0")
        self.assertEqual(settings["authorized_auto_publishing"], "0")
        au.save_settings(self.con, {"autonomous_mode": "1", "max_groups": "5"})
        settings = au.get_settings(self.con)
        self.assertEqual(settings["autonomous_mode"], "1")
        self.assertEqual(settings["max_groups"], "5")

    def test_content_is_automatically_approved_when_mandatory_checks_pass(self):
        result = au.validate_content(self.con, INSTRUCTION, self.generated())
        self.assertEqual(result["status"], "APPROVED")
        self.assertTrue(all(item["result"] == "pass" for item in result["checks"]))
        self.assertTrue(result["fingerprint"])

    def test_unsupported_claims_are_rejected(self):
        text = self.generated() + "\nGuaranteed job with a licensed recruitment agency."
        result = au.validate_content(self.con, INSTRUCTION, text)
        self.assertEqual(result["status"], "REJECTED")
        self.assertTrue(any(item["check"] == "Misleading or prohibited claims" and item["result"] == "reject" for item in result["checks"]))

    def test_unlabelled_specific_claims_need_information(self):
        instruction = "Recruitment enquiry for Kenya applicants.\nSalary: 9999 USD\nContact WhatsApp: https://wa.me/254788855407"
        text = "Recruitment enquiry for adults.\nSalary: 9999 USD\nWhatsApp: https://wa.me/254788855407\nFurther details available on request."
        result = au.validate_content(self.con, instruction, text)
        self.assertEqual(result["status"], "NEEDS INFORMATION")

    def test_duplicate_content_is_rejected(self):
        generated = self.generated()
        validation = au.validate_content(self.con, INSTRUCTION, generated)
        au._insert_run(self.con, "Prior", INSTRUCTION, generated, generated, "", "A", [], validation)
        second = au.validate_content(self.con, INSTRUCTION, generated)
        self.assertEqual(second["status"], "REJECTED")
        self.assertTrue(any(item["check"] == "Duplicate content" and item["result"] == "reject" for item in second["checks"]))

    def test_group_selection_classifies_allowed_assisted_and_rejected_destinations(self):
        self.enable_autonomous()
        result = au.start_run(self.con, INSTRUCTION, report_dir=self.root / "reports")
        rows = au.result_rows(self.con, result["run_id"])
        by_group = {row["group_id"]: row for row in rows}
        self.assertEqual(by_group[1]["status"], "Pending assisted publication")
        self.assertEqual(by_group[2]["status"], "Rejected")
        self.assertEqual(by_group[3]["status"], "Rejected")
        self.assertEqual(by_group[4]["status"], "Rejected")
        self.assertEqual(result["published"], 0)
        run = au.get_run(self.con, result["run_id"])
        self.assertEqual(run["validation_status"], "APPROVED")
        self.assertEqual(run["status"], "Awaiting assisted publication")

    def test_no_api_credentials_means_no_authorized_publication(self):
        self.enable_autonomous(authorized_auto_publishing="1")
        result = au.start_run(self.con, INSTRUCTION, report_dir=self.root / "reports")
        decisions = au.decision_rows(self.con, result["run_id"])
        self.assertTrue(any(item["decision"] == "No authorized API integration" for item in decisions))
        self.assertEqual(result["published"], 0)
        self.assertTrue(all(row["status"] != "Published" for row in au.result_rows(self.con, result["run_id"])))

    def test_publisher_requires_explicit_group_authorization(self):
        self.enable_autonomous()
        publisher = au.MetaGraphPublisher("app", "token", {"publish_to_groups"}, set(), set(), "v19.0", 0)
        self.assertFalse(publisher.can_publish_group(1))
        result = publisher.publish_group(1, "message")
        self.assertFalse(result["ok"])

    def test_mocked_official_publication_records_confirmed_result(self):
        self.enable_autonomous()
        os.environ.update({
            "RUFFY_META_ACCESS_TOKEN": "test-token",
            "RUFFY_META_APP_ID": "test-app",
            "RUFFY_META_GRANTED_PERMISSIONS": "publish_to_groups",
            "RUFFY_META_AUTHORIZED_GROUP_IDS": "1",
        })
        run = au.start_run(self.con, INSTRUCTION, report_dir=self.root / "reports")
        au.save_settings(self.con, {"authorized_auto_publishing": "1"})
        publishing = au.execute_authorized(self.con, run["run_id"], opener=lambda req, timeout=30: FakeResponse('{"id":"12345"}'))
        self.assertEqual(publishing["published"], 1)
        row = next(item for item in au.result_rows(self.con, run["run_id"]) if item["group_id"] == 1)
        self.assertEqual(row["status"], "Published")
        self.assertEqual(row["confirmed_at"][:4], "2026")
        self.assertEqual(publishing["skipped"], False)

    def test_temporary_failure_is_retried_and_recorded(self):
        self.enable_autonomous(max_retries="1")
        os.environ.update({
            "RUFFY_META_ACCESS_TOKEN": "test-token",
            "RUFFY_META_APP_ID": "test-app",
            "RUFFY_META_GRANTED_PERMISSIONS": "publish_to_groups",
            "RUFFY_META_AUTHORIZED_GROUP_IDS": "1",
        })
        run = au.start_run(self.con, INSTRUCTION, report_dir=self.root / "reports")
        au.save_settings(self.con, {"authorized_auto_publishing": "1"})
        calls = []

        def opener(req, timeout=30):
            calls.append(req)
            if len(calls) == 1:
                raise urllib.error.HTTPError(str(req.full_url), 503, "Service Unavailable", None, None)
            return FakeResponse('{"id":"999"}')

        publishing = au.execute_authorized(self.con, run["run_id"], opener=opener)
        self.assertEqual(len(calls), 2)
        self.assertEqual(publishing["published"], 1)
        self.assertTrue(any(item["decision"] == "Retry scheduled" for item in au.decision_rows(self.con, run["run_id"])))

    def test_restart_recovery_pauses_interrupted_runs(self):
        validation = au.validate_content(self.con, INSTRUCTION, self.generated())
        run_id = au._insert_run(self.con, "Interrupted", INSTRUCTION, self.generated(), self.generated(), "", "A", [], validation)
        au.set_run_status(self.con, run_id, "Running")
        au.migrate_schema(self.con)
        self.assertEqual(au.get_run(self.con, run_id)["status"], "Paused")
        self.assertTrue(any(item["decision"] == "Paused after restart" for item in au.decision_rows(self.con, run_id)))

    def test_report_records_audit_without_fake_publication(self):
        self.enable_autonomous()
        result = au.start_run(self.con, INSTRUCTION, report_dir=self.root / "reports")
        report = au.build_report(self.con, result["run_id"], self.root / "reports")
        self.assertIn("Confirmed published: 0", report)
        self.assertIn("no fabricated vacancies", report)
        self.assertIn("Decision audit", report)
        self.assertTrue((self.root / "reports").exists())


if __name__ == "__main__":
    unittest.main()

import sqlite3
import tempfile
import unittest
from pathlib import Path

import content_engine as ce

class ContentEngineTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.con = sqlite3.connect(self.root / "content.sqlite3")
        self.con.execute("PRAGMA foreign_keys=ON")
        self.con.executescript("""
            CREATE TABLE groups(id INTEGER PRIMARY KEY, name TEXT NOT NULL, url TEXT NOT NULL UNIQUE);
            CREATE TABLE campaigns(id INTEGER PRIMARY KEY, title TEXT NOT NULL, message TEXT NOT NULL, created_at TEXT NOT NULL);
        """)
        ce.migrate_content_schema(self.con)
        self.con.execute("INSERT INTO groups(id,name,url) VALUES(1,'Kenya Jobs and Employment','https://www.facebook.com/groups/jobs')")
        self.con.execute("INSERT INTO groups(id,name,url) VALUES(2,'General Community','https://www.facebook.com/groups/community')")
        self.con.execute("INSERT INTO campaigns(id,title,message,created_at) VALUES(1,'Test','Advert','2026-01-01')")
        self.con.commit()
        self.vacancy = ce.Vacancy(category="housekeeping", destination="Saudi Arabia", notes="")
        self.group = ce.assess_group("Kenya Jobs and Employment", "Admin approved", "employment updates")

    def tearDown(self):
        self.con.close()
        self.temp.cleanup()

    def test_generate_all_strategies_include_required_sections(self):
        items = ce.generate_all(self.vacancy, self.group)
        self.assertEqual(len(items), 10)
        for item in items:
            text = item["full_text"].lower()
            self.assertIn("job category", text)
            self.assertIn("destination country", text)
            self.assertIn("eligibility", text)
            self.assertIn("salary", text)
            self.assertIn("application instructions", text)
            self.assertIn(ce.WHATSAPP_LINK, text)
            self.assertIn("not a job offer", text)
            self.assertNotIn("verified vacancy information", text)

    def test_strategies_are_distinct(self):
        fingerprints = {ce.content_fingerprint(item["full_text"]) for item in ce.generate_all(self.vacancy, self.group)}
        self.assertEqual(len(fingerprints), 10)

    def test_verified_fields_are_included(self):
        verified = ce.Vacancy(title="Housekeeper", category="housekeeping", destination="Saudi Arabia",
                              verified=True, salary="SR 3000", benefits="Accommodation",
                              eligibility="Adult, valid passport", employer="Verified Partner Ltd", deadline="2026-12-31")
        text = ce.generate_content(verified, "A", self.group)["full_text"]
        self.assertIn("Housekeeper", text)
        self.assertIn("SR 3000", text)
        self.assertIn("Verified Partner Ltd", text)
        self.assertIn("2026-12-31", text)

    def test_group_assessment_detects_rules_and_relevance(self):
        allowed = ce.assess_group("Kenya overseas jobs", "Posting allowed", "employment advice")
        blocked = ce.assess_group("Community group", "No recruitment posts", "no job adverts allowed")
        self.assertEqual(allowed["relevance"], "High")
        self.assertTrue(allowed["allowed"])
        self.assertFalse(blocked["allowed"])
        self.assertIn("not allowed", blocked["reason"])

    def test_scoring_flags_false_claims(self):
        item = ce.generate_content(self.vacancy, "A", self.group)
        clean = ce.score_content(item, self.vacancy, self.group)
        self.assertGreaterEqual(clean["score"], 60)
        item["full_text"] += "\n\n100% guaranteed visa and immediate departure. Limited slots!"
        risky = ce.score_content(item, self.vacancy, self.group)
        self.assertLess(risky["score"], clean["score"])
        self.assertTrue(any("Vacancy compliance" in note for note in risky["suggestions"]))

    def test_poster_uses_verified_information_only(self):
        with_unverified_salary = ce.Vacancy(category="housekeeping", destination="Saudi Arabia", salary="SR 9999")
        svg = ce.generate_poster_svg(with_unverified_salary, "Bold")
        self.assertIn("GENERAL RECRUITMENT INFORMATION", svg)
        self.assertIn("NOT A JOB OFFER", svg)
        self.assertIn(ce.WHATSAPP_NUMBER, svg)
        self.assertNotIn("SR 9999", svg)
        with_verified_salary = ce.Vacancy(category="housekeeping", destination="Saudi Arabia", verified=True, salary="SR 3000")
        self.assertIn("SR 3000", ce.generate_poster_svg(with_verified_salary, "Clean"))

    def test_history_outcomes_metrics_and_recommendations(self):
        item = ce.generate_content(self.vacancy, "A", self.group)
        quality = ce.score_content(item, self.vacancy, self.group)
        records = []
        for _ in range(3):
            records.append({"campaign_id": 1, "group_id": 1, "strategy": "A", "headline": item["headline"],
                            "full_text": item["full_text"], "quality": quality, "approval_status": "Approved"})
        ids = ce.save_content_history(self.con, records)
        self.assertEqual(len(ids), 3)
        for history_id in ids:
            ce.record_publication(self.con, history_id, "Published", "Manual publish")
            ce.update_metrics(self.con, history_id, 5, 3, 1)
        result = ce.recommendations(self.con, 1)
        self.assertTrue(result["sufficient_data"])
        self.assertEqual(result["strategies"][0]["strategy"], "A")
        insufficient = ce.recommendations(self.con, 2)
        self.assertFalse(insufficient["sufficient_data"])

    def test_blank_publication_note_preserves_existing_note(self):
        item = ce.generate_content(self.vacancy, "A", self.group)
        history_id = ce.save_content_history(self.con, [{"campaign_id": 1, "group_id": 1, "strategy": "A",
            "headline": item["headline"], "full_text": item["full_text"], "quality": {},
            "approval_status": "Approved", "notes": "Human verification" }])[0]
        ce.record_publication(self.con, history_id, "Published", "Manual publish")
        ce.record_publication(self.con, history_id, "Published", "")
        row = self.con.execute("SELECT notes FROM content_history WHERE id=?", (history_id,)).fetchone()
        self.assertEqual(row[0], "Manual publish")

    def test_metrics_are_clamped_to_valid_values(self):
        item = ce.generate_content(self.vacancy, "A", self.group)
        history_id = ce.save_content_history(self.con, [{"campaign_id": 1, "group_id": 1, "strategy": "A",
            "headline": item["headline"], "full_text": item["full_text"], "quality": {},
            "approval_status": "Approved" }])[0]
        ce.update_metrics(self.con, history_id, -5, 3, 10)
        row = self.con.execute("SELECT enquiries,applications,qualified_applications FROM content_history WHERE id=?",
                               (history_id,)).fetchone()
        self.assertEqual(row, (0, 3, 3))

if __name__ == "__main__":
    unittest.main()

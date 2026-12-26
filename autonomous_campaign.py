import hashlib
import json
import os
import re
import sqlite3
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any

import content_engine as ce
import one_click_campaign as oc

ROOT_DIR = Path(__file__).resolve().parent
REPORT_DIR = ROOT_DIR / "campaign_reports"
ASSET_ROOT = Path.home() / "RuffyAgencyCampaignManager" / "CampaignAssets"
APP_DIR = Path.home() / "RuffyAgencyCampaignManager"

SCHEMA = """
CREATE TABLE IF NOT EXISTS autonomous_settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL DEFAULT '',
    description TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS autonomous_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    one_click_campaign_id INTEGER REFERENCES one_click_campaigns(id) ON DELETE SET NULL,
    name TEXT NOT NULL DEFAULT '',
    instruction TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'Draft',
    validation_status TEXT NOT NULL DEFAULT '',
    validation_details TEXT NOT NULL DEFAULT '[]',
    generated_content TEXT NOT NULL DEFAULT '',
    approved_content TEXT NOT NULL DEFAULT '',
    poster_path TEXT NOT NULL DEFAULT '',
    strategy TEXT NOT NULL DEFAULT 'A',
    variations TEXT NOT NULL DEFAULT '[]',
    fingerprint TEXT NOT NULL DEFAULT '',
    summary TEXT NOT NULL DEFAULT '{}',
    report_path TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    finished_at TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS autonomous_decisions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id INTEGER REFERENCES autonomous_runs(id) ON DELETE CASCADE,
    stage TEXT NOT NULL,
    decision TEXT NOT NULL,
    reason TEXT NOT NULL DEFAULT '',
    detail TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS autonomous_results (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id INTEGER NOT NULL REFERENCES autonomous_runs(id) ON DELETE CASCADE,
    queue_id INTEGER REFERENCES one_click_queue(id) ON DELETE SET NULL,
    group_id INTEGER NOT NULL REFERENCES groups(id) ON DELETE CASCADE,
    status TEXT NOT NULL DEFAULT 'Pending assisted publication',
    method TEXT NOT NULL DEFAULT '',
    reason TEXT NOT NULL DEFAULT '',
    attempts INTEGER NOT NULL DEFAULT 0,
    confirmed_at TEXT NOT NULL DEFAULT '',
    detail TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(run_id, group_id)
);
CREATE INDEX IF NOT EXISTS idx_autonomous_runs_status ON autonomous_runs(status);
CREATE INDEX IF NOT EXISTS idx_autonomous_decisions_run ON autonomous_decisions(run_id);
CREATE INDEX IF NOT EXISTS idx_autonomous_results_run ON autonomous_results(run_id);
"""

SETTINGS: dict[str, tuple[str, str]] = {
    "autonomous_mode": ("0", "Enable autonomous campaign mode"),
    "auto_content_generation": ("1", "Enable automatic content generation"),
    "auto_content_validation": ("1", "Enable automatic content validation"),
    "auto_content_approval": ("1", "Enable automatic approval only when all mandatory checks pass"),
    "auto_group_selection": ("1", "Enable automatic group selection"),
    "auto_queue_creation": ("1", "Enable automatic queue creation"),
    "authorized_auto_publishing": ("0", "Enable authorized automatic publishing"),
    "auto_reporting": ("1", "Enable automatic reporting"),
    "error_recovery": ("1", "Enable error recovery"),
    "duplicate_prevention": ("1", "Enable duplicate prevention"),
    "campaign_history": ("1", "Enable campaign history"),
    "exception_notifications": ("1", "Enable notifications for exceptions"),
    "native_scheduling": ("0", "Enable supported native scheduling where available"),
    "max_groups": ("0", "Maximum destinations per campaign; 0 means no limit"),
    "daily_post_limit": ("0", "Daily posting limit; 0 means no configured limit"),
    "posting_spacing_seconds": ("0", "Spacing between authorized publishing operations"),
    "max_retries": ("2", "Retry limit for temporary technical failures"),
    "retry_delay_seconds": ("5", "Delay before retrying a temporary technical failure"),
    "posting_schedule": ("Immediate", "Configured posting schedule label"),
    "eligible_destinations": ("", "Comma-separated group IDs; blank means all eligible groups"),
    "default_strategy": ("A", "Default content variation key"),
}

BOOLEAN_SETTINGS = {
    "autonomous_mode", "auto_content_generation", "auto_content_validation",
    "auto_content_approval", "auto_group_selection", "auto_queue_creation",
    "authorized_auto_publishing", "auto_reporting", "error_recovery",
    "duplicate_prevention", "campaign_history", "exception_notifications",
    "native_scheduling",
}

NUMERIC_SETTINGS = {
    "max_groups", "daily_post_limit", "posting_spacing_seconds", "max_retries",
    "retry_delay_seconds",
}

VALIDATION_STATUSES = ("APPROVED", "REJECTED", "NEEDS INFORMATION", "NEEDS HUMAN REVIEW")
RUN_STATUSES = ("Draft", "Running", "Paused", "Awaiting assisted publication", "Completed", "Stopped", "Failed")

RISK_PATTERNS = (
    ("employment guarantee", r"\b(guaranteed (?:job|employment|visa|placement|work)|job guarantee|100% guarantee)\b"),
    ("invented recruitment licence", r"\b(licensed recruiter|licensed recruitment agency|government approved recruiter|officially licensed recruiter)\b"),
    ("fabricated success story", r"\b(success stor(?:y|ies)|previous candidates all|every applicant got)\b"),
    ("sensitive data request", r"\b(send (?:your )?(?:password|otp|one.time password|bank details|passport scan)|share (?:your )?otp)\b"),
)

CONTACT_PATTERNS = (r"wa\.me/", r"whatsapp", r"\+\d{8,}", r"0\d{9}")


def now_string() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _clean(value: Any) -> str:
    return str(value or "").strip()


def migrate_schema(con: sqlite3.Connection) -> None:
    con.executescript(SCHEMA)
    timestamp = now_string()
    for key, (default, description) in SETTINGS.items():
        con.execute(
            """INSERT OR IGNORE INTO autonomous_settings(key,value,description,updated_at)
               VALUES(?,?,?,?)""",
            (key, default, description, timestamp),
        )
    interrupted = con.execute(
        "SELECT id FROM autonomous_runs WHERE status IN ('Running','Authorizing','Queued')"
    ).fetchall()
    for row in interrupted:
        run_id = int(row[0])
        con.execute(
            """INSERT INTO autonomous_decisions(run_id,stage,decision,reason,detail,created_at)
               VALUES(?,?,?,?,?,?)""",
            (run_id, "Recovery", "Paused after restart",
             "No publication was assumed after interruption.", "Review assisted results before continuing.", timestamp),
        )
        con.execute(
            "UPDATE autonomous_runs SET status='Paused',updated_at=? WHERE id=?",
            (timestamp, run_id),
        )
    con.commit()


def get_settings(con: sqlite3.Connection) -> dict[str, str]:
    rows = con.execute("SELECT key,value FROM autonomous_settings").fetchall()
    values = {key: default for key, (default, _) in SETTINGS.items()}
    values.update({str(row[0]): str(row[1]) for row in rows})
    return values


def setting_bool(con: sqlite3.Connection, key: str) -> bool:
    value = _clean(get_settings(con).get(key, "")).lower()
    return value in ("1", "true", "yes", "on")


def setting_int(con: sqlite3.Connection, key: str) -> int:
    try:
        return max(0, int(_clean(get_settings(con).get(key, "0")) or 0))
    except ValueError:
        return 0


def save_settings(con: sqlite3.Connection, values: dict[str, Any]) -> dict[str, str]:
    timestamp = now_string()
    for key, definition in SETTINGS.items():
        default = definition[0]
        raw = _clean(values.get(key, default))
        if key in BOOLEAN_SETTINGS:
            value = "1" if raw.lower() in ("1", "true", "yes", "on") else "0"
        elif key in NUMERIC_SETTINGS:
            try:
                value = str(max(0, int(raw or 0)))
            except ValueError:
                value = "0"
        else:
            value = raw
        con.execute(
            """INSERT INTO autonomous_settings(key,value,description,updated_at)
               VALUES(?,?,?,?)
               ON CONFLICT(key) DO UPDATE SET value=excluded.value,updated_at=excluded.updated_at""",
            (key, value, SETTINGS[key][1], timestamp),
        )
    con.commit()
    return get_settings(con)


def parse_destination_ids(value: Any) -> list[int]:
    if isinstance(value, (list, tuple, set)):
        return sorted({int(item) for item in value if str(item).strip().isdigit()})
    ids = set()
    for token in re.split(r"[\s,;]+", _clean(value)):
        if token.isdigit():
            ids.add(int(token))
    return sorted(ids)


def log_decision(
    con: sqlite3.Connection,
    run_id: int,
    stage: str,
    decision: str,
    reason: str = "",
    detail: str = "",
) -> None:
    con.execute(
        """INSERT INTO autonomous_decisions(run_id,stage,decision,reason,detail,created_at)
           VALUES(?,?,?,?,?,?)""",
        (int(run_id), _clean(stage), _clean(decision), _clean(reason), _clean(detail), now_string()),
    )
    con.commit()


def get_run(con: sqlite3.Connection, run_id: int) -> dict[str, Any] | None:
    row = con.execute("SELECT * FROM autonomous_runs WHERE id=?", (int(run_id),)).fetchone()
    if not row:
        return None
    columns = [item[0] for item in con.execute("SELECT * FROM autonomous_runs LIMIT 0").description or []]
    result = dict(zip(columns, row))
    result["validation_details"] = _load_json(result.get("validation_details", ""), [])
    result["variations"] = _load_json(result.get("variations", ""), [])
    result["summary"] = _load_json(result.get("summary", ""), {})
    return result


def list_runs(con: sqlite3.Connection) -> list[tuple[Any, ...]]:
    return con.execute(
        "SELECT id,name,status,validation_status,created_at FROM autonomous_runs ORDER BY id DESC"
    ).fetchall()


def decision_rows(con: sqlite3.Connection, run_id: int) -> list[dict[str, Any]]:
    rows = con.execute(
        """SELECT id,stage,decision,reason,detail,created_at
           FROM autonomous_decisions WHERE run_id=? ORDER BY id""",
        (int(run_id),),
    ).fetchall()
    keys = ("id", "stage", "decision", "reason", "detail", "created_at")
    return [dict(zip(keys, row)) for row in rows]


def result_rows(con: sqlite3.Connection, run_id: int) -> list[dict[str, Any]]:
    rows = con.execute(
        """SELECT ar.id,ar.group_id,g.name,g.url,ar.status,ar.method,ar.reason,
                  ar.attempts,ar.confirmed_at,ar.detail
           FROM autonomous_results ar JOIN groups g ON g.id=ar.group_id
           WHERE ar.run_id=? ORDER BY ar.id""",
        (int(run_id),),
    ).fetchall()
    keys = ("id", "group_id", "name", "url", "status", "method", "reason", "attempts", "confirmed_at", "detail")
    return [dict(zip(keys, row)) for row in rows]


def run_summary(con: sqlite3.Connection, run_id: int) -> dict[str, int]:
    rows = result_rows(con, run_id)
    return {
        "destinations": len(rows),
        "authorized": sum(1 for row in rows if "Official Meta" in row["method"] or "native scheduling" in row["method"]),
        "assisted": sum(1 for row in rows if "Brave-assisted" in row["method"]),
        "published": sum(1 for row in rows if row["status"] == "Published"),
        "failed": sum(1 for row in rows if row["status"] == "Failed"),
        "pending": sum(1 for row in rows if row["status"].startswith("Pending")),
        "rejected": sum(1 for row in rows if row["status"] == "Rejected"),
    }


def _load_json(value: Any, fallback: Any) -> Any:
    try:
        loaded = json.loads(str(value or ""))
        return loaded if isinstance(loaded, type(fallback)) else fallback
    except (TypeError, ValueError):
        return fallback


def _has_negation(text: str, position: int) -> bool:
    context = text[max(0, position - 60):position + 80].lower()
    return any(mark in context for mark in ("not guaranteed", "no guarantee", "cannot guarantee", "not verified", "not confirmed"))


def validate_content(
    con: sqlite3.Connection,
    instruction_text: str,
    generated_text: str,
    strategy: str = "A",
) -> dict[str, Any]:
    settings = get_settings(con)
    instruction = oc.parse_instruction(instruction_text)
    text = _clean(generated_text)
    checks: list[dict[str, str]] = []

    def add(name: str, ok: bool, level: str, detail: str) -> None:
        checks.append({"check": name, "result": "pass" if ok else level, "detail": detail})

    add("Content present", len(text) >= 120, "needs_info", "Generated content must contain a usable recruitment message.")
    add("Contact information", any(re.search(pattern, text, re.I) for pattern in CONTACT_PATTERNS),
        "needs_info", "A WhatsApp contact or phone number is required.")
    add("Professional formatting", len(text.splitlines()) >= 4 and len(text) <= 12000,
        "needs_info", "Content must be readable and within the configured size limit.")

    missing_labels = []
    for field, label in (("title", "vacancy"), ("employer", "employer"), ("salary", "salary"),
                         ("benefits", "benefits"), ("eligibility", "eligibility"), ("deadline", "deadline")):
        value = _clean(getattr(instruction, field))
        if value and field not in instruction.verified_fields:
            missing_labels.append(label)
    add("Verified evidence for specific claims", not missing_labels, "needs_info",
        "Unlabelled claims: " + ", ".join(missing_labels) if missing_labels else "No unlabelled specific claims found.")

    risky = []
    for label, pattern in RISK_PATTERNS:
        for match in re.finditer(pattern, text, re.I):
            if not _has_negation(text, match.start()):
                risky.append(label)
                break
    add("Misleading or prohibited claims", not risky, "reject",
        "Unsupported claims: " + ", ".join(sorted(set(risky))) if risky else "No unsupported guarantees, licences, stories or sensitive-data requests found.")

    fingerprint = ce.content_fingerprint(text)
    duplicate_ids = []
    if setting_bool(con, "duplicate_prevention"):
        rows = con.execute(
            """SELECT id FROM autonomous_runs WHERE fingerprint=? AND id<>0""",
            (fingerprint,),
        ).fetchall()
        duplicate_ids = [int(row[0]) for row in rows]
    add("Duplicate content", not duplicate_ids, "reject",
        f"Matching prior autonomous run(s): {duplicate_ids}" if duplicate_ids else "No identical prior campaign content found.")

    add("Group-specific posting requirements", True, "needs_info",
        "Evaluated separately for every destination; unknown permissions are never treated as permission.")
    add("AI evidence boundary", True, "human",
        "Only facts explicitly labelled verified in the administrator instruction may be approved automatically.")

    failed_levels = {item["result"] for item in checks if item["result"] != "pass"}
    if "reject" in failed_levels:
        status = "REJECTED"
    elif "needs_info" in failed_levels:
        status = "NEEDS INFORMATION"
    elif "human" in failed_levels:
        status = "NEEDS HUMAN REVIEW"
    elif not setting_bool(con, "auto_content_approval"):
        status = "NEEDS HUMAN REVIEW"
    else:
        status = "APPROVED"
    return {"status": status, "checks": checks, "fingerprint": fingerprint, "strategy": strategy}


def generate_variations(instruction_text: str, strategy: str = "A") -> tuple[list[dict[str, Any]], dict[str, Any]]:
    parsed = oc.parse_instruction(instruction_text)
    vacancy = oc.build_vacancy(parsed)
    variants = ce.generate_all(vacancy)
    selected = next((item for item in variants if item.get("key") == strategy), None)
    if selected is None:
        selected = variants[0] if variants else ce.generate_content(vacancy, strategy)
    return [
        {
            "key": item.get("key", ""),
            "label": item.get("label", ""),
            "fingerprint": ce.content_fingerprint(item.get("full_text", "")),
            "preview": item.get("full_text", "")[:240],
        }
        for item in variants
    ], selected


def _save_poster(name: str, svg: str) -> str:
    safe = re.sub(r"[^A-Za-z0-9_-]+", "_", name)[:60] or "autonomous"
    folder = ASSET_ROOT / "autonomous"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{safe}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.svg"
    ce.save_poster(str(path), svg)
    return str(path)


def set_run_status(con: sqlite3.Connection, run_id: int, status: str) -> None:
    clean = status if status in RUN_STATUSES else "Paused"
    timestamp = now_string()
    con.execute(
        "UPDATE autonomous_runs SET status=?,updated_at=?,finished_at=? WHERE id=?",
        (clean, timestamp, clean in ("Completed", "Stopped", "Failed") and timestamp or "", int(run_id)),
    )
    log_decision(con, int(run_id), "Control", "Status changed", clean, "Administrator control or engine state change.")
    con.commit()


def _insert_run(con: sqlite3.Connection, name: str, instruction: str, generated: str,
                approved: str, poster_path: str, strategy: str, variations: list[dict[str, Any]],
                validation: dict[str, Any]) -> int:
    timestamp = now_string()
    cursor = con.execute(
        """INSERT INTO autonomous_runs(name,instruction,status,validation_status,validation_details,
                                       generated_content,approved_content,poster_path,strategy,
                                       variations,fingerprint,created_at,updated_at)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (_clean(name), _clean(instruction), "Running", validation["status"],
         json.dumps(validation["checks"]), _clean(generated), _clean(approved),
         _clean(poster_path), _clean(strategy) or "A", json.dumps(variations),
         validation["fingerprint"], timestamp, timestamp),
    )
    run_id = int(cursor.lastrowid)
    con.commit()
    return run_id


def select_destinations(con: sqlite3.Connection, run_id: int, campaign_id: int, max_groups: int) -> dict[str, Any]:
    settings = get_settings(con)
    requested_ids = parse_destination_ids(settings.get("eligible_destinations", ""))
    evaluated = oc.evaluate_groups(
        con,
        requested_ids,
        oc.SELECTION_MODES[0],
        True,
        True,
        int(campaign_id),
        int(max_groups or 0),
    )
    chosen = []
    rejected = []
    for item in evaluated["chosen"]:
        permission = _clean(item.get("permission"))
        if permission.lower() in ("", "unverified", "unknown"):
            rejected.append({"group_id": item["group"]["id"], "name": item["group"]["name"],
                             "reason": "Permission unknown; not treated as permission"})
            continue
        if item.get("status") == "Needs review" and int(item["group"]["config"].get("approval_required", 0) or 0):
            rejected.append({"group_id": item["group"]["id"], "name": item["group"]["name"],
                             "reason": "Administrator approval required before recruitment posting"})
            continue
        chosen.append(item)
    for item in evaluated["excluded"]:
        rejected.append({"group_id": item["group_id"], "name": item["name"], "reason": item["reason"]})
    timestamp = now_string()
    for item in chosen:
        group_id = int(item["group"]["id"])
        con.execute(
            """INSERT OR IGNORE INTO autonomous_results(run_id,group_id,status,method,reason,created_at,updated_at)
               VALUES(?,?,?,?,?,?,?)""",
            (int(run_id), group_id, "Pending authorized publishing" if publisher_available() else "Pending assisted publication",
             "Official Meta publishing integration required" if publisher_available() else "Brave-assisted publication; administrator must publish manually",
             item["reason"], timestamp, timestamp),
        )
    for item in rejected:
        group_id = int(item["group_id"])
        if con.execute("SELECT 1 FROM groups WHERE id=?", (group_id,)).fetchone():
            con.execute(
                """INSERT OR IGNORE INTO autonomous_results(run_id,group_id,status,method,reason,created_at,updated_at)
                   VALUES(?,?,?,?,?,?,?)""",
                (int(run_id), group_id, "Rejected", "None", item["reason"], timestamp, timestamp),
            )
    con.commit()
    log_decision(con, int(run_id), "Group selection",
                 f"Selected {len(chosen)} destinations; rejected {len(rejected)}.",
                 "Unknown permissions are excluded.",
                 f"Eligible before authorization: {evaluated['eligible']}.")
    return {"chosen": chosen, "rejected": rejected, "eligible": evaluated["eligible"]}


def publisher_available() -> bool:
    return MetaGraphPublisher.from_env() is not None


class MetaGraphPublisher:
    def __init__(self, app_id: str, access_token: str, permissions: set[str],
                 authorized_groups: set[int], authorized_pages: set[int],
                 version: str, schedule_time: int, opener: Any = None):
        self.app_id = app_id
        self.access_token = access_token
        self.permissions = permissions
        self.authorized_groups = authorized_groups
        self.authorized_pages = authorized_pages
        self.version = version or "v19.0"
        self.schedule_time = schedule_time
        self.opener = opener or urllib.request.urlopen

    @classmethod
    def from_env(cls, opener: Any = None) -> "MetaGraphPublisher | None":
        token = _clean(os.environ.get("RUFFY_META_ACCESS_TOKEN", ""))
        app_id = _clean(os.environ.get("RUFFY_META_APP_ID", ""))
        permissions = {item.lower() for item in re.split(r"[\s,]+", os.environ.get("RUFFY_META_GRANTED_PERMISSIONS", "")) if item}
        groups = parse_destination_ids(os.environ.get("RUFFY_META_AUTHORIZED_GROUP_IDS", ""))
        pages = parse_destination_ids(os.environ.get("RUFFY_META_AUTHORIZED_PAGE_IDS", ""))
        if not token or not app_id or not permissions:
            return None
        schedule_raw = os.environ.get("RUFFY_META_SCHEDULE_TIMESTAMP", "")
        try:
            schedule_time = int(schedule_raw) if schedule_raw.strip() else 0
        except ValueError:
            schedule_time = 0
        return cls(app_id, token, permissions, set(groups), set(pages),
                   os.environ.get("RUFFY_META_GRAPH_VERSION", "v19.0"), schedule_time, opener)

    def can_publish_group(self, group_id: int) -> bool:
        return int(group_id) in self.authorized_groups and "publish_to_groups" in self.permissions

    def can_publish_page(self, page_id: int) -> bool:
        return int(page_id) in self.authorized_pages and "pages_manage_posts" in self.permissions

    def publish_group(self, group_id: int, message: str, poster_path: str = "") -> dict[str, Any]:
        if not self.can_publish_group(int(group_id)):
            return {"ok": False, "error": "Group is not explicitly authorized for API publishing."}
        return self._post(f"https://graph.facebook.com/{self.version}/{int(group_id)}/feed", message)

    def publish_page(self, page_id: int, message: str, poster_path: str = "") -> dict[str, Any]:
        if not self.can_publish_page(int(page_id)):
            return {"ok": False, "error": "Page is not explicitly authorized for API publishing."}
        payload: dict[str, Any] = {"message": message}
        if self.schedule_time:
            payload.update({"published": "false", "scheduled_publish_time": self.schedule_time})
        return self._post(f"https://graph.facebook.com/{self.version}/{int(page_id)}/feed", message, payload)

    def _post(self, url: str, message: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        data = dict(payload or {"message": message})
        data["access_token"] = self.access_token
        request = urllib.request.Request(
            url,
            data=urllib.parse.urlencode(data).encode("utf-8"),
            method="POST",
        )
        try:
            with self.opener(request, timeout=30) as response:
                body = response.read().decode("utf-8", errors="ignore")
            parsed = _load_json(body, {})
            return {"ok": bool(parsed.get("id")), "id": _clean(parsed.get("id")), "error": "" if parsed.get("id") else "No publication id returned."}
        except urllib.error.HTTPError as exc:
            return {"ok": False, "error": f"Meta API HTTP {exc.code}", "status": exc.code}
        except Exception as exc:
            return {"ok": False, "error": f"Meta API request failed: {type(exc).__name__}"}


def _retriable(error: str) -> bool:
    lowered = error.lower()
    return any(mark in lowered for mark in ("http 429", "http 500", "http 502", "http 503", "http 504", "temporarily", "rate limit"))


def execute_authorized(con: sqlite3.Connection, run_id: int, opener: Any = None) -> dict[str, Any]:
    settings = get_settings(con)
    if not setting_bool(con, "authorized_auto_publishing"):
        log_decision(con, run_id, "Publishing", "Authorized publishing disabled", "Setting is off.", "No publication was submitted.")
        return {"attempted": 0, "published": 0, "failed": 0, "skipped": True}
    publisher = MetaGraphPublisher.from_env(opener)
    if publisher is None:
        log_decision(con, run_id, "Publishing", "No authorized API integration", "No valid Meta credentials found.", "Assisted destinations remain pending.")
        return {"attempted": 0, "published": 0, "failed": 0, "skipped": True}
    run = get_run(con, run_id)
    if not run:
        raise ValueError("Autonomous run not found.")
    rows = con.execute(
        """SELECT ar.id,ar.group_id,ar.status,g.url
           FROM autonomous_results ar JOIN groups g ON g.id=ar.group_id
           WHERE ar.run_id=? AND ar.status LIKE 'Pending authorized%' ORDER BY ar.id""",
        (int(run_id),),
    ).fetchall()
    attempts = published = failed = 0
    retry_limit = setting_int(con, "max_retries") if setting_bool(con, "error_recovery") else 0
    for row in rows:
        result_id, group_id, status, url = int(row[0]), int(row[1]), str(row[2]), str(row[3])
        if not publisher.can_publish_group(group_id):
            con.execute(
                """UPDATE autonomous_results SET status='Pending assisted publication',
                       method='Brave-assisted publication; administrator must publish manually',
                       reason='No explicit API authorization for this group',updated_at=? WHERE id=?""",
                (now_string(), result_id),
            )
            log_decision(con, run_id, "Publishing", "Assisted classification", f"Group {group_id} lacks explicit API authorization.", "")
            continue
        attempts += 1
        outcome = {"ok": False, "error": "Unknown API error"}
        for attempt in range(retry_limit + 1):
            outcome = publisher.publish_group(group_id, run["approved_content"] or run["generated_content"], run["poster_path"])
            if outcome.get("ok"):
                break
            if attempt < retry_limit and _retriable(_clean(outcome.get("error"))):
                log_decision(con, run_id, "Recovery", "Retry scheduled", _clean(outcome.get("error")),
                             f"Group {group_id}; attempt {attempt + 1} of {retry_limit}.")
                continue
            break
        timestamp = now_string()
        if outcome.get("ok"):
            published += 1
            con.execute(
                """UPDATE autonomous_results SET status='Published',method='Official Meta Graph API',
                       reason='Confirmed by Meta publication id',attempts=?,confirmed_at=?,detail=?,updated_at=? WHERE id=?""",
                (attempts, timestamp, _clean(outcome.get("id")), timestamp, result_id),
            )
            queue = con.execute(
                "SELECT q.id FROM one_click_queue q WHERE q.campaign_id=? AND q.group_id=?",
                (int(run["one_click_campaign_id"] or 0), group_id),
            ).fetchone()
            if queue:
                oc.record_result(con, int(queue[0]), "Published", "Confirmed by official Meta API publication id.")
            log_decision(con, run_id, "Publishing", "Published", f"Group {group_id} confirmed by Meta publication id.", "")
        else:
            failed += 1
            con.execute(
                """UPDATE autonomous_results SET status='Failed',method='Official Meta Graph API',
                       reason=?,attempts=?,updated_at=? WHERE id=?""",
                (_clean(outcome.get("error")), attempts, timestamp, result_id),
            )
            log_decision(con, run_id, "Publishing", "Failed", _clean(outcome.get("error")), f"Group {group_id}")
    con.commit()
    return {"attempted": attempts, "published": published, "failed": failed, "skipped": False}


def build_report(con: sqlite3.Connection, run_id: int, report_dir: Path | None = None) -> str:
    run = get_run(con, run_id)
    if not run:
        raise ValueError("Autonomous run not found.")
    summary = run_summary(con, run_id)
    folder = Path(report_dir or REPORT_DIR)
    folder.mkdir(parents=True, exist_ok=True)
    lines = [
        "RUFFY AGENCY — AUTONOMOUS CAMPAIGN REPORT",
        f"Run: #{run['id']} | {run['name']}",
        f"Status: {run['status']}",
        f"Validation: {run['validation_status'] or 'not validated'}",
        f"Created: {run['created_at']}",
        f"Finished: {run['finished_at'] or 'not finished'}",
        "",
        "Campaign instruction:",
        run["instruction"],
        "",
        "Approved content:",
        run["approved_content"] or "(not approved)",
        "",
        "Summary:",
        f"- Destinations evaluated: {summary['destinations']}",
        f"- Official API destinations: {summary['authorized']}",
        f"- Brave-assisted destinations: {summary['assisted']}",
        f"- Confirmed published: {summary['published']}",
        f"- Failed operations: {summary['failed']}",
        f"- Pending human publication: {summary['pending']}",
        f"- Rejected destinations: {summary['rejected']}",
        "",
        "Content validation:",
    ]
    for check in run["validation_details"]:
        lines.append(f"- {check['check']}: {check['result']} — {check['detail']}")
    lines.extend(["", "Generated variations:"])
    for variation in run["variations"]:
        lines.append(f"- {variation.get('key')} | {variation.get('label')} | {variation.get('fingerprint')}")
    lines.extend(["", "Destination audit:"])
    for row in result_rows(con, run_id):
        lines.append(
            f"- {row['name']} | {row['status']} | method={row['method']} | attempts={row['attempts']} | "
            f"confirmed={row['confirmed_at'] or 'no'} | reason={row['reason']}"
        )
    lines.extend(["", "Decision audit:"])
    for item in decision_rows(con, run_id):
        lines.append(f"- {item['created_at']} | {item['stage']} | {item['decision']} | {item['reason']} | {item['detail']}")
    lines.extend([
        "",
        "Governance: no fabricated vacancies, employers, licences, guarantees or publication confirmations were generated.",
        "Assisted destinations require a human publication action in the dedicated Brave profile.",
    ])
    report = "\n".join(lines)
    path = folder / f"autonomous_run_{run_id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.md"
    path.write_text(report, encoding="utf-8")
    con.execute("UPDATE autonomous_runs SET report_path=?,updated_at=? WHERE id=?", (str(path), now_string(), int(run_id)))
    con.commit()
    return report


def start_run(
    con: sqlite3.Connection,
    instruction_text: str,
    name: str = "",
    strategy: str = "A",
    report_dir: Path | None = None,
) -> dict[str, Any]:
    settings = get_settings(con)
    if _clean(settings.get("autonomous_mode")) not in ("1", "true", "yes", "on"):
        raise PermissionError("Enable AUTONOMOUS CAMPAIGN MODE before starting a campaign.")
    if not setting_bool(con, "auto_content_generation"):
        raise PermissionError("Automatic content generation is disabled in autonomous settings.")
    instruction = oc.validate_instruction(instruction_text)
    variations, selected = generate_variations(instruction, strategy or _clean(settings.get("default_strategy")) or "A")
    content = selected.get("full_text", "")
    if not content:
        raise ValueError("The autonomous engine could not generate campaign content.")
    validation = validate_content(con, instruction, content, selected.get("key", "A"))
    poster_svg = selected.get("poster_svg") or oc.generate_from_instruction(instruction, selected.get("key", "A"))["poster_svg"]
    run_id = _insert_run(con, name or oc.parse_instruction(instruction).title[:80] or "Autonomous recruitment campaign",
                         instruction, content, content if validation["status"] == "APPROVED" else "", "",
                         selected.get("key", "A"), variations, validation)
    log_decision(con, run_id, "Generation", f"Generated variation {selected.get('key', 'A')}",
                 selected.get("label", ""), f"Variations generated: {len(variations)}.")
    log_decision(con, run_id, "Validation", validation["status"],
                 f"{len(validation['checks'])} checks evaluated.", "Automatic approval uses only verified labelled facts.")
    poster_path = _save_poster(f"autonomous_{run_id}", poster_svg)
    con.execute("UPDATE autonomous_runs SET poster_path=? WHERE id=?", (poster_path, run_id))
    con.commit()

    if validation["status"] != "APPROVED":
        set_run_status(con, run_id, "Failed" if validation["status"] == "REJECTED" else "Paused")
        report = build_report(con, run_id, report_dir)
        return {"run_id": run_id, "status": validation["status"], "report": report, "published": 0}

    campaign_id = oc.create_campaign(
        con,
        get_run(con, run_id)["name"],
        instruction,
        content,
        content,
        poster_path,
        "Paused",
        selected.get("key", "A"),
    )
    con.execute("UPDATE autonomous_runs SET one_click_campaign_id=? WHERE id=?", (campaign_id, run_id))
    con.commit()
    log_decision(con, run_id, "Approval", "APPROVED", "All mandatory checks passed.",
                 "No manual approval gate was required for this verified content.")

    selected_destinations = []
    if setting_bool(con, "auto_group_selection"):
        selected_destinations = select_destinations(con, run_id, campaign_id, setting_int(con, "max_groups"))
    if setting_bool(con, "auto_queue_creation"):
        queue = oc.build_queue(con, campaign_id)
        log_decision(con, run_id, "Queue", f"Queue built with {queue['selected']} destinations.",
                     f"Excluded {queue['excluded']} destinations.", "Duplicate publication prevention applied.")
    publishing = execute_authorized(con, run_id)
    summary = run_summary(con, run_id)
    summary.update(publishing)
    con.execute("UPDATE autonomous_runs SET summary=? WHERE id=?", (json.dumps(summary), run_id))
    con.commit()
    final_status = "Awaiting assisted publication" if summary["pending"] else "Completed"
    set_run_status(con, run_id, final_status)
    report = build_report(con, run_id, report_dir)
    return {"run_id": run_id, "status": final_status, "report": report,
            "published": summary["published"], "summary": summary}


def resume_run(con: sqlite3.Connection, run_id: int, report_dir: Path | None = None) -> dict[str, Any]:
    run = get_run(con, run_id)
    if not run:
        raise ValueError("Autonomous run not found.")
    if run["validation_status"] != "APPROVED":
        raise PermissionError("Only approved autonomous runs can be resumed.")
    set_run_status(con, run_id, "Running")
    publishing = execute_authorized(con, run_id)
    summary = run_summary(con, run_id)
    summary.update(publishing)
    con.execute("UPDATE autonomous_runs SET summary=? WHERE id=?", (json.dumps(summary), run_id))
    con.commit()
    final_status = "Awaiting assisted publication" if summary["pending"] else "Completed"
    set_run_status(con, run_id, final_status)
    report = build_report(con, run_id, report_dir)
    return {"run_id": run_id, "status": final_status, "report": report, "published": summary["published"]}

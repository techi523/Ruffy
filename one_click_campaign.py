import json
import re
import sqlite3
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from content_engine import Vacancy, assess_group, generate_content, generate_poster_svg
from facebook_import import normalise_group_url

SCHEMA = """
CREATE TABLE IF NOT EXISTS one_click_campaigns (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    campaign_id INTEGER NOT NULL UNIQUE REFERENCES campaigns(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    instruction TEXT NOT NULL,
    generated_content TEXT NOT NULL,
    approved_content TEXT NOT NULL DEFAULT '',
    poster_path TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'Draft',
    strategy TEXT NOT NULL DEFAULT 'A',
    selection_mode TEXT NOT NULL DEFAULT 'All eligible groups',
    selected_group_ids TEXT NOT NULL DEFAULT '',
    max_groups INTEGER NOT NULL DEFAULT 0,
    spacing_seconds INTEGER NOT NULL DEFAULT 0,
    exclude_attempted INTEGER NOT NULL DEFAULT 1,
    exclude_prohibited INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS one_click_queue (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    campaign_id INTEGER NOT NULL REFERENCES one_click_campaigns(id) ON DELETE CASCADE,
    group_id INTEGER NOT NULL REFERENCES groups(id) ON DELETE CASCADE,
    status TEXT NOT NULL DEFAULT 'Queued',
    reason TEXT NOT NULL DEFAULT '',
    opened_at TEXT NOT NULL DEFAULT '',
    attempted_at TEXT NOT NULL DEFAULT '',
    confirmed_at TEXT NOT NULL DEFAULT '',
    outcome TEXT NOT NULL DEFAULT '',
    notes TEXT NOT NULL DEFAULT '',
    enquiries INTEGER NOT NULL DEFAULT 0,
    applications INTEGER NOT NULL DEFAULT 0,
    qualified_applications INTEGER NOT NULL DEFAULT 0,
    attempts INTEGER NOT NULL DEFAULT 0,
    UNIQUE(campaign_id, group_id)
);
CREATE TABLE IF NOT EXISTS one_click_activity (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    campaign_id INTEGER NOT NULL REFERENCES one_click_campaigns(id) ON DELETE CASCADE,
    queue_id INTEGER REFERENCES one_click_queue(id) ON DELETE SET NULL,
    group_id INTEGER REFERENCES groups(id) ON DELETE SET NULL,
    action TEXT NOT NULL,
    detail TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_one_click_queue_campaign ON one_click_queue(campaign_id);
CREATE INDEX IF NOT EXISTS idx_one_click_activity_campaign ON one_click_activity(campaign_id);
"""

CAMPAIGN_COLUMNS = {
    "name": "TEXT NOT NULL DEFAULT ''",
    "instruction": "TEXT NOT NULL DEFAULT ''",
    "generated_content": "TEXT NOT NULL DEFAULT ''",
    "approved_content": "TEXT NOT NULL DEFAULT ''",
    "poster_path": "TEXT NOT NULL DEFAULT ''",
    "status": "TEXT NOT NULL DEFAULT 'Draft'",
    "strategy": "TEXT NOT NULL DEFAULT 'A'",
    "selection_mode": "TEXT NOT NULL DEFAULT 'All eligible groups'",
    "selected_group_ids": "TEXT NOT NULL DEFAULT ''",
    "max_groups": "INTEGER NOT NULL DEFAULT 0",
    "spacing_seconds": "INTEGER NOT NULL DEFAULT 0",
    "exclude_attempted": "INTEGER NOT NULL DEFAULT 1",
    "exclude_prohibited": "INTEGER NOT NULL DEFAULT 1",
    "created_at": "TEXT NOT NULL DEFAULT ''",
    "updated_at": "TEXT NOT NULL DEFAULT ''",
}

QUEUE_COLUMNS = {
    "reason": "TEXT NOT NULL DEFAULT ''",
    "opened_at": "TEXT NOT NULL DEFAULT ''",
    "attempted_at": "TEXT NOT NULL DEFAULT ''",
    "confirmed_at": "TEXT NOT NULL DEFAULT ''",
    "outcome": "TEXT NOT NULL DEFAULT ''",
    "notes": "TEXT NOT NULL DEFAULT ''",
    "enquiries": "INTEGER NOT NULL DEFAULT 0",
    "applications": "INTEGER NOT NULL DEFAULT 0",
    "qualified_applications": "INTEGER NOT NULL DEFAULT 0",
    "attempts": "INTEGER NOT NULL DEFAULT 0",
}

SELECTION_MODES = (
    "All eligible groups",
    "Selected groups only",
    "Recruitment-friendly groups",
    "Manually approved groups",
)

CAMPAIGN_STATUSES = ("Draft", "Ready", "Approved", "Running", "Paused", "Stopped", "Completed")

OUTCOMES = (
    "Published",
    "Skipped",
    "Failed",
    "Pending admin approval",
    "Declined by group",
    "Not published",
)

FIELD_ALIASES = {
    "title": ("vacancy", "role", "position", "job title", "job"),
    "category": ("category", "sector", "work type", "work"),
    "destination": ("destination", "country", "location"),
    "employer": ("employer", "company", "partner", "organisation", "organization"),
    "salary": ("salary", "pay", "wage", "remuneration"),
    "benefits": ("benefit", "benefits", "allowance", "allowances"),
    "eligibility": ("eligibility", "requirement", "requirements", "qualification", "qualifications"),
    "deadline": ("deadline", "application deadline", "closing date"),
    "source": ("source", "verification source", "verified source"),
    "verification": ("verification", "verified by", "confirmed by", "approved by"),
}

VERIFICATION_MARKS = ("verified", "confirmed", "approved", "authorised", "authorized")


@dataclass
class Instruction:
    text: str
    title: str = ""
    category: str = ""
    destination: str = ""
    employer: str = ""
    salary: str = ""
    benefits: str = ""
    eligibility: str = ""
    deadline: str = ""
    source: str = ""
    verified_fields: frozenset[str] = frozenset()


def now_string() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _clean(value: Any) -> str:
    return str(value or "").strip()


def _ensure_columns(con: sqlite3.Connection, table: str, columns: dict[str, str]) -> None:
    existing = {row[1] for row in con.execute(f"PRAGMA table_info({table})")}
    for column, definition in columns.items():
        if column not in existing:
            con.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


def migrate_schema(con: sqlite3.Connection) -> None:
    con.executescript(SCHEMA)
    _ensure_columns(con, "one_click_campaigns", CAMPAIGN_COLUMNS)
    _ensure_columns(con, "one_click_queue", QUEUE_COLUMNS)
    interrupted = con.execute(
        "SELECT id FROM one_click_campaigns WHERE status='Running'"
    ).fetchall()
    for row in interrupted:
        campaign_id = int(row[0])
        con.execute(
            """INSERT INTO one_click_activity(campaign_id,action,detail,created_at)
               VALUES(?,?,?,?)""",
            (campaign_id, "Recovered after restart", "Campaign paused; no publication was assumed.", now_string()),
        )
        con.execute(
            "UPDATE one_click_campaigns SET status='Paused', updated_at=? WHERE id=?",
            (now_string(), campaign_id),
        )
    con.execute(
        """UPDATE one_click_queue
           SET status='Needs review',
               reason=CASE WHEN reason='' THEN 'Opened before restart; confirm the actual result'
                           ELSE reason || '; confirm the actual result' END
           WHERE status='Awaiting confirmation'"""
    )
    con.commit()


def validate_instruction(text: Any) -> str:
    cleaned = _clean(text)
    if len(cleaned) < 20:
        raise ValueError("Describe the campaign in at least 20 characters.")
    if len(cleaned) > 20000:
        raise ValueError("Campaign instruction is too long. Limit it to 20,000 characters.")
    return cleaned


def _label_key(label: str) -> str:
    normalised = re.sub(r"[^a-z ]+", " ", label.lower())
    normalised = re.sub(r"\s+", " ", normalised).strip()
    for canonical, aliases in FIELD_ALIASES.items():
        for alias in aliases:
            if normalised == alias or alias in normalised:
                return canonical
    return ""


def parse_instruction(text: Any) -> Instruction:
    instruction = validate_instruction(text)
    values: dict[str, str] = {}
    verified_fields: set[str] = set()
    globally_verified = False
    for line in instruction.splitlines():
        if ":" not in line:
            continue
        raw_label, raw_value = line.split(":", 1)
        value = _clean(raw_value)
        label = raw_label.lower()
        key = _label_key(label)
        if not key or not value:
            continue
        if key == "verification":
            globally_verified = any(mark in label or mark in value.lower() for mark in VERIFICATION_MARKS)
            continue
        values[key] = value
        if globally_verified or any(mark in label for mark in VERIFICATION_MARKS):
            verified_fields.add(key)
    return Instruction(
        text=instruction,
        title=values.get("title", ""),
        category=values.get("category", ""),
        destination=values.get("destination", ""),
        employer=values.get("employer", ""),
        salary=values.get("salary", ""),
        benefits=values.get("benefits", ""),
        eligibility=values.get("eligibility", ""),
        deadline=values.get("deadline", ""),
        source=values.get("source", ""),
        verified_fields=frozenset(verified_fields),
    )


def build_vacancy(instruction: Instruction) -> Vacancy:
    def verified_value(key: str) -> str:
        return getattr(instruction, key) if key in instruction.verified_fields else ""

    return Vacancy(
        title=verified_value("title"),
        category=instruction.category,
        destination=instruction.destination,
        verified=bool(instruction.verified_fields),
        salary=verified_value("salary"),
        benefits=verified_value("benefits"),
        eligibility=verified_value("eligibility"),
        employer=verified_value("employer"),
        deadline=verified_value("deadline"),
        source=instruction.source,
    )


def generate_from_instruction(text: Any, strategy: str = "A", group: dict[str, Any] | None = None) -> dict[str, Any]:
    instruction = parse_instruction(text)
    vacancy = build_vacancy(instruction)
    content = generate_content(vacancy, strategy, group)
    return {
        "instruction": instruction.text,
        "content": content,
        "poster_svg": generate_poster_svg(vacancy, "Bold", strategy),
        "verified_fields": sorted(instruction.verified_fields),
        "strategy": content["strategy"],
    }


def get_campaign(con: sqlite3.Connection, campaign_id: int) -> dict[str, Any] | None:
    row = con.execute("SELECT * FROM one_click_campaigns WHERE id=?", (int(campaign_id),)).fetchone()
    if not row:
        return None
    columns = [item[0] for item in row_cursor_description(con, "one_click_campaigns")]
    result = {column: row[index] for index, column in enumerate(columns)}
    result["selected_group_ids"] = _parse_ids(result.get("selected_group_ids", ""))
    return result


def row_cursor_description(con: sqlite3.Connection, table: str) -> list[Any]:
    return con.execute(f"SELECT * FROM {table} LIMIT 0").description or []


def list_campaigns(con: sqlite3.Connection) -> list[tuple[Any, ...]]:
    return con.execute(
        """SELECT oc.id,c.title,oc.status,oc.created_at,oc.name,
                  (SELECT COUNT(*) FROM one_click_queue q WHERE q.campaign_id=oc.id)
           FROM one_click_campaigns oc JOIN campaigns c ON c.id=oc.campaign_id
           ORDER BY oc.id DESC"""
    ).fetchall()


def create_campaign(
    con: sqlite3.Connection,
    name: str,
    instruction: str,
    generated_content: str,
    approved_content: str = "",
    poster_path: str = "",
    status: str = "Draft",
    strategy: str = "A",
) -> int:
    clean_name = _clean(name) or "One-click campaign"
    clean_status = status if status in CAMPAIGN_STATUSES else "Draft"
    timestamp = now_string()
    message = _clean(approved_content) or _clean(generated_content)
    campaign_cursor = con.execute(
        """INSERT INTO campaigns(title,message,created_at,approved,status,poster_path)
           VALUES(?,?,?,?,?,?)""",
        (clean_name, message, timestamp, 1 if clean_status in ("Ready", "Approved", "Running", "Completed") else 0, clean_status, _clean(poster_path)),
    )
    campaign_id = int(campaign_cursor.lastrowid)
    cursor = con.execute(
        """INSERT INTO one_click_campaigns(
               campaign_id,name,instruction,generated_content,approved_content,poster_path,
               status,strategy,created_at,updated_at)
           VALUES(?,?,?,?,?,?,?,?,?,?)""",
        (campaign_id, clean_name, validate_instruction(instruction), _clean(generated_content),
         _clean(approved_content), _clean(poster_path), clean_status, _clean(strategy) or "A", timestamp, timestamp),
    )
    one_click_id = int(cursor.lastrowid)
    log_action(con, one_click_id, "Campaign created", f"Regular campaign #{campaign_id} linked.")
    con.commit()
    return one_click_id


def save_campaign(
    con: sqlite3.Connection,
    campaign_id: int,
    name: str,
    generated_content: str,
    approved_content: str,
    poster_path: str = "",
    status: str = "Draft",
    strategy: str = "A",
    selection_mode: str = SELECTION_MODES[0],
    selected_group_ids: list[int] | None = None,
    max_groups: int = 0,
    spacing_seconds: int = 0,
    exclude_attempted: bool = True,
    exclude_prohibited: bool = True,
    confirm_overwrite: bool = False,
) -> None:
    current = get_campaign(con, campaign_id)
    if not current:
        raise ValueError("Select a saved one-click campaign first.")
    if (
        current.get("approved_content")
        and _clean(current["approved_content"]) != _clean(approved_content)
        and not confirm_overwrite
    ):
        raise PermissionError("Approved content changed. Confirm before overwriting it.")
    clean_status = status if status in CAMPAIGN_STATUSES else "Draft"
    clean_mode = selection_mode if selection_mode in SELECTION_MODES else SELECTION_MODES[0]
    ids = sorted({int(value) for value in (selected_group_ids or [])})
    timestamp = now_string()
    con.execute(
        """UPDATE campaigns
           SET title=?,message=?,approved=?,status=?,poster_path=?
           WHERE id=?""",
        (_clean(name) or "One-click campaign", _clean(approved_content) or _clean(generated_content),
         1 if clean_status in ("Ready", "Approved", "Running", "Completed") else 0,
         clean_status, _clean(poster_path), int(current["campaign_id"])),
    )
    con.execute(
        """UPDATE one_click_campaigns
           SET name=?,generated_content=?,approved_content=?,poster_path=?,status=?,strategy=?,
               selection_mode=?,selected_group_ids=?,max_groups=?,spacing_seconds=?,
               exclude_attempted=?,exclude_prohibited=?,updated_at=?
           WHERE id=?""",
        (_clean(name) or "One-click campaign", _clean(generated_content), _clean(approved_content),
         _clean(poster_path), clean_status, _clean(strategy) or "A", clean_mode,
         json.dumps(ids), max(0, int(max_groups or 0)), max(0, int(spacing_seconds or 0)),
         1 if exclude_attempted else 0, 1 if exclude_prohibited else 0,
         timestamp, int(campaign_id)),
    )
    con.commit()


def _parse_ids(value: Any) -> list[int]:
    if isinstance(value, (list, tuple, set)):
        return sorted({int(item) for item in value})
    try:
        loaded = json.loads(str(value or "[]"))
    except (TypeError, ValueError):
        return []
    if not isinstance(loaded, list):
        return []
    return sorted({int(item) for item in loaded if str(item).isdigit()})


def log_action(con: sqlite3.Connection, campaign_id: int, action: str, detail: str = "", queue_id: int | None = None, group_id: int | None = None) -> None:
    con.execute(
        """INSERT INTO one_click_activity(campaign_id,queue_id,group_id,action,detail,created_at)
           VALUES(?,?,?,?,?,?)""",
        (int(campaign_id), queue_id, group_id, _clean(action), _clean(detail), now_string()),
    )
    con.commit()


def _effective_permission(group_permission: str, config: dict[str, Any]) -> str:
    if int(config.get("enabled", 1) or 0):
        return _clean(config.get("permission")) or _clean(group_permission) or "Unverified"
    return _clean(group_permission) or "Unverified"


def _group_rows(con: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = con.execute(
        """SELECT g.id,g.name,g.url,g.permission,g.notes,g.active,
                  gc.group_id,gc.enabled,gc.permission,gc.approval_required,gc.category,
                  gc.country,gc.asset_policy,gc.notes,gc.updated_at
           FROM groups g LEFT JOIN group_config gc ON gc.group_id=g.id
           ORDER BY g.id"""
    ).fetchall()
    result = []
    for row in rows:
        result.append({
            "id": int(row[0]),
            "name": _clean(row[1]),
            "url": _clean(row[2]),
            "permission": _clean(row[3]),
            "notes": _clean(row[4]),
            "active": int(row[5] or 0),
            "config": {
                "group_id": int(row[6] or row[0]),
                "enabled": int(row[7] or 0),
                "permission": _clean(row[8]),
                "approval_required": int(row[9] or 0),
                "category": _clean(row[10]),
                "country": _clean(row[11]),
                "asset_policy": _clean(row[12]) or "Either",
                "notes": _clean(row[13]),
                "updated_at": _clean(row[14]),
            },
        })
    return result


def _attempted_group_ids(con: sqlite3.Connection, current_campaign_id: int) -> set[int]:
    rows = con.execute(
        """SELECT DISTINCT group_id FROM one_click_queue
           WHERE campaign_id<>? AND (confirmed_at<>'' OR outcome<>'')""",
        (int(current_campaign_id),),
    ).fetchall()
    return {int(row[0]) for row in rows if row[0] is not None}


def _eligibility(group: dict[str, Any], selected_ids: set[int], exclude_prohibited: bool) -> tuple[bool, str, str, str]:
    config = group["config"]
    permission = _effective_permission(group["permission"], config)
    assessment = assess_group(group["name"], permission, group["notes"], config.get("notes", ""))
    manual_approval = group["id"] in selected_ids
    if not group["active"]:
        return False, "", "Inactive group", permission
    if not normalise_group_url(group["url"]):
        return False, "", "Invalid or non-group Facebook URL", permission
    prohibited = permission == "No recruitment posts" or not assessment.get("allowed", True)
    unknown = permission in ("", "Unverified")
    if prohibited and not manual_approval:
        return False, "", "Recruitment prohibited", permission
    if prohibited and exclude_prohibited:
        return False, "", "Prohibited group excluded by configuration", permission
    if prohibited and manual_approval:
        return True, "Needs review", "Manually reviewed; recruitment restriction noted", permission
    if unknown and not manual_approval:
        return False, "", "Permission unknown", permission
    if unknown and manual_approval:
        return True, "Needs review", "Manually approved unknown permission", permission
    if int(config.get("approval_required", 0) or 0):
        return True, "Needs review", "Administrator approval required by group config", permission
    return True, "Queued", "Eligible", permission


def evaluate_groups(
    con: sqlite3.Connection,
    selected_ids: list[int] | set[int],
    selection_mode: str = SELECTION_MODES[0],
    exclude_attempted: bool = True,
    exclude_prohibited: bool = True,
    current_campaign_id: int | None = None,
    max_groups: int = 0,
) -> dict[str, Any]:
    selected = set(int(value) for value in selected_ids)
    mode = selection_mode if selection_mode in SELECTION_MODES else SELECTION_MODES[0]
    attempted = _attempted_group_ids(con, int(current_campaign_id or 0)) if exclude_attempted else set()
    chosen: list[dict[str, Any]] = []
    excluded: list[dict[str, Any]] = []
    eligible_count = 0
    for group in _group_rows(con):
        allowed, queue_status, reason, permission = _eligibility(group, selected, exclude_prohibited)
        assessment = assess_group(group["name"], permission, group["notes"], group["config"].get("notes", ""))
        item = {
            "group": group,
            "status": queue_status,
            "reason": reason or "Eligible",
            "permission": permission,
            "relevance": assessment.get("relevance", "Low"),
            "allowed": allowed,
        }
        if not allowed:
            excluded.append({"group_id": group["id"], "name": group["name"], "reason": reason, "permission": permission})
            continue
        eligible_count += 1
        if mode == "Selected groups only" and group["id"] not in selected:
            excluded.append({"group_id": group["id"], "name": group["name"], "reason": "Not selected", "permission": permission})
            continue
        if mode == "Manually approved groups" and group["id"] not in selected:
            excluded.append({"group_id": group["id"], "name": group["name"], "reason": "Not manually approved", "permission": permission})
            continue
        if mode == "Recruitment-friendly groups" and assessment.get("relevance") != "High":
            excluded.append({"group_id": group["id"], "name": group["name"], "reason": "Not recruitment-friendly", "permission": permission})
            continue
        if group["id"] in attempted:
            excluded.append({"group_id": group["id"], "name": group["name"], "reason": "Previously attempted", "permission": permission})
            continue
        chosen.append(item)
    if max_groups and len(chosen) > max_groups:
        for item in chosen[max_groups:]:
            group = item["group"]
            excluded.append({"group_id": group["id"], "name": group["name"], "reason": "Posting limit reached", "permission": item["permission"]})
        chosen = chosen[:max_groups]
    return {
        "eligible": eligible_count,
        "chosen": chosen,
        "excluded": excluded,
        "needs_review": sum(1 for item in chosen if item["status"] == "Needs review"),
    }


def build_queue(con: sqlite3.Connection, campaign_id: int, force: bool = False) -> dict[str, Any]:
    campaign = get_campaign(con, campaign_id)
    if not campaign:
        raise ValueError("Select a saved one-click campaign first.")
    campaign_id = int(campaign_id)
    confirmed = con.execute(
        "SELECT COUNT(*) FROM one_click_queue WHERE campaign_id=? AND confirmed_at<>''",
        (campaign_id,),
    ).fetchone()[0]
    if confirmed and not force:
        raise ValueError("This campaign already has confirmed results. Create a new campaign to build a fresh queue.")
    evaluated = evaluate_groups(
        con,
        campaign.get("selected_group_ids", ""),
        campaign.get("selection_mode") or SELECTION_MODES[0],
        bool(int(campaign.get("exclude_attempted", 1) or 0)),
        bool(int(campaign.get("exclude_prohibited", 1) or 0)),
        campaign_id,
        max(0, int(campaign.get("max_groups", 0) or 0)),
    )
    chosen = evaluated["chosen"]
    excluded = evaluated["excluded"]
    eligible_count = evaluated["eligible"]
    con.execute("DELETE FROM one_click_queue WHERE campaign_id=?", (campaign_id,))
    for item in chosen:
        con.execute(
            """INSERT INTO one_click_queue(campaign_id,group_id,status,reason)
               VALUES(?,?,?,?)""",
            (campaign_id, item["group"]["id"], item["status"], item["reason"]),
        )
    log_action(
        con,
        campaign_id,
        "Queue built",
        f"Selected {len(chosen)} of {eligible_count} eligible groups; excluded {len(excluded)}.",
    )
    con.commit()
    return {
        "eligible": eligible_count,
        "selected": len(chosen),
        "excluded": len(excluded),
        "needs_review": evaluated["needs_review"],
        "reasons": excluded,
    }


def queue_rows(con: sqlite3.Connection, campaign_id: int) -> list[dict[str, Any]]:
    rows = con.execute(
        """SELECT q.id,q.campaign_id,q.group_id,g.name,g.url,q.status,q.reason,
                  q.opened_at,q.attempted_at,q.confirmed_at,q.outcome,q.notes,
                  q.enquiries,q.applications,q.qualified_applications,q.attempts
           FROM one_click_queue q JOIN groups g ON g.id=q.group_id
           WHERE q.campaign_id=? ORDER BY q.id""",
        (int(campaign_id),),
    ).fetchall()
    keys = (
        "id", "campaign_id", "group_id", "name", "url", "status", "reason",
        "opened_at", "attempted_at", "confirmed_at", "outcome", "notes",
        "enquiries", "applications", "qualified_applications", "attempts",
    )
    return [dict(zip(keys, row)) for row in rows]


def queue_summary(con: sqlite3.Connection, campaign_id: int) -> dict[str, int]:
    rows = queue_rows(con, campaign_id)
    return {
        "eligible": len(rows),
        "queued": sum(1 for row in rows if row["status"] in ("Queued", "Needs review")),
        "opened": sum(1 for row in rows if row["opened_at"] and not row["confirmed_at"]),
        "published": sum(1 for row in rows if row["outcome"] == "Published"),
        "skipped": sum(1 for row in rows if row["outcome"] == "Skipped"),
        "failed": sum(1 for row in rows if row["status"] == "Failed" or row["outcome"] == "Failed"),
        "review": sum(1 for row in rows if row["status"] == "Needs review"),
        "remaining": sum(1 for row in rows if row["status"] in ("Queued", "Needs review", "Paused", "Awaiting confirmation")),
    }


def next_queue_item(con: sqlite3.Connection, campaign_id: int) -> dict[str, Any] | None:
    for row in queue_rows(con, campaign_id):
        if row["status"] in ("Queued", "Needs review"):
            return row
    return None


def mark_opened(con: sqlite3.Connection, queue_id: int) -> dict[str, Any]:
    row = con.execute("SELECT * FROM one_click_queue WHERE id=?", (int(queue_id),)).fetchone()
    if not row:
        raise ValueError("Queue item not found.")
    timestamp = now_string()
    con.execute(
        """UPDATE one_click_queue
           SET status='Awaiting confirmation',opened_at=?,attempts=attempts+1
           WHERE id=?""",
        (timestamp, int(queue_id)),
    )
    log_action(
        con, int(row[1]), "Group opened",
        "Browser opened; no publication was submitted by the application.",
        queue_id=int(queue_id), group_id=int(row[2]),
    )
    con.commit()
    return {"campaign_id": int(row[1]), "group_id": int(row[2])}


def record_result(
    con: sqlite3.Connection,
    queue_id: int,
    outcome: str,
    notes: str = "",
    enquiries: int = 0,
    applications: int = 0,
    qualified_applications: int = 0,
) -> dict[str, Any]:
    clean_outcome = _clean(outcome)
    if clean_outcome not in OUTCOMES:
        raise ValueError("Choose an explicit publication outcome.")
    row = con.execute("SELECT * FROM one_click_queue WHERE id=?", (int(queue_id),)).fetchone()
    if not row:
        raise ValueError("Queue item not found.")
    columns = [item[0] for item in con.execute("SELECT * FROM one_click_queue LIMIT 0").description or []]
    item = dict(zip(columns, row))
    timestamp = now_string()
    status = {
        "Published": "Published",
        "Skipped": "Skipped",
        "Failed": "Failed",
        "Pending admin approval": "Needs review",
        "Declined by group": "Skipped",
        "Not published": "Skipped",
    }[clean_outcome]
    safe_enquiries = max(0, int(enquiries or 0))
    safe_applications = max(0, int(applications or 0))
    safe_qualified = min(max(0, int(qualified_applications or 0)), safe_applications)
    con.execute(
        """UPDATE one_click_queue
           SET status=?,outcome=?,notes=?,attempted_at=?,confirmed_at=?,
               enquiries=?,applications=?,qualified_applications=?
           WHERE id=?""",
        (status, clean_outcome, _clean(notes), timestamp, timestamp,
         safe_enquiries, safe_applications, safe_qualified, int(queue_id)),
    )
    campaign = con.execute(
        "SELECT campaign_id FROM one_click_campaigns WHERE id=?", (int(item["campaign_id"]),)
    ).fetchone()
    if campaign:
        con.execute(
            """INSERT INTO activity(group_id,campaign_id,status,updated_at,notes)
               VALUES(?,?,?,?,?)""",
            (int(item["group_id"]), int(campaign[0]), clean_outcome, timestamp, _clean(notes)),
        )
    log_action(
        con, int(item["campaign_id"]), "Result confirmed",
        f"{clean_outcome}: {_clean(notes) or 'no note'}",
        queue_id=int(queue_id), group_id=int(item["group_id"]),
    )
    con.commit()
    return {"outcome": clean_outcome, "status": status, "timestamp": timestamp}


def retry_failed(con: sqlite3.Connection, queue_id: int) -> None:
    row = con.execute("SELECT * FROM one_click_queue WHERE id=?", (int(queue_id),)).fetchone()
    if not row:
        raise ValueError("Queue item not found.")
    con.execute(
        """UPDATE one_click_queue
           SET status='Queued',opened_at='',attempted_at='',confirmed_at='',
               outcome='',notes='',reason='Retry requested'
           WHERE id=?""",
        (int(queue_id),),
    )
    log_action(con, int(row[1]), "Retry queued", "Failed group returned to queue.", queue_id=int(queue_id), group_id=int(row[2]))
    con.commit()


def set_status(con: sqlite3.Connection, campaign_id: int, status: str) -> None:
    if status not in CAMPAIGN_STATUSES:
        raise ValueError("Unknown campaign status.")
    row = con.execute("SELECT campaign_id FROM one_click_campaigns WHERE id=?", (int(campaign_id),)).fetchone()
    con.execute(
        "UPDATE one_click_campaigns SET status=?,updated_at=? WHERE id=?",
        (status, now_string(), int(campaign_id)),
    )
    if row:
        con.execute(
            "UPDATE campaigns SET status=?,approved=? WHERE id=?",
            (status, 1 if status in ("Ready", "Approved", "Running", "Completed") else 0, int(row[0])),
        )
    log_action(con, int(campaign_id), "Status changed", status)
    con.commit()


def activity_rows(con: sqlite3.Connection, campaign_id: int) -> list[dict[str, Any]]:
    rows = con.execute(
        """SELECT a.id,a.action,a.detail,a.created_at,g.name
           FROM one_click_activity a LEFT JOIN groups g ON g.id=a.group_id
           WHERE a.campaign_id=? ORDER BY a.id""",
        (int(campaign_id),),
    ).fetchall()
    return [
        {"id": row[0], "action": row[1], "detail": row[2], "created_at": row[3], "group": row[4] or ""}
        for row in rows
    ]


def build_report(con: sqlite3.Connection, campaign_id: int) -> str:
    campaign = get_campaign(con, campaign_id)
    if not campaign:
        raise ValueError("Select a saved one-click campaign first.")
    queue = queue_rows(con, campaign_id)
    summary = queue_summary(con, campaign_id)
    lines = [
        "RUFFY AGENCY — ONE-CLICK CAMPAIGN REPORT",
        f"Campaign: {campaign['name']}",
        f"Status: {campaign['status']}",
        f"Created: {campaign['created_at']}",
        "",
        "Campaign instruction:",
        campaign["instruction"],
        "",
        "Approved post:",
        campaign["approved_content"] or "(not approved)",
        "",
        f"Groups selected: {summary['eligible']}",
        f"Groups in queue: {summary['queued']}",
        f"Confirmed published: {summary['published']}",
        f"Skipped: {summary['skipped']}",
        f"Failed attempts: {summary['failed']}",
        f"Requiring administrator review: {summary['review']}",
        "",
        "Group activity:",
    ]
    for item in queue:
        lines.append(
            f"- {item['name']} | {item['status']} | outcome={item['outcome'] or 'not recorded'} | "
            f"opened={item['opened_at'] or 'not opened'} | confirmed={item['confirmed_at'] or 'not confirmed'} | "
            f"enquiries={item['enquiries']} | applications={item['applications']} | note={item['notes']}"
        )
    lines.extend(["", "Administrative actions:"])
    for action in activity_rows(con, campaign_id):
        lines.append(f"- {action['created_at']} | {action['action']} | {action['group']} | {action['detail']}")
    return "\n".join(lines)

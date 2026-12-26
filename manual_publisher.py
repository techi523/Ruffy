import json
import re
import shutil
import sqlite3
import textwrap
from datetime import datetime
from pathlib import Path
from typing import Any

POSTER_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp"}
MAX_POSTER_BYTES = 25 * 1024 * 1024
WHATSAPP_NUMBER = "+254788855407"
WHATSAPP_LINK = "https://wa.me/254788855407"
ENHANCEMENTS = (
    "Improve recruitment advertisement",
    "Strengthen the opening headline",
    "Improve readability",
    "Adapt content to the selected Facebook community",
    "Generate a shorter version",
    "Generate alternative versions",
)
EXAMPLE_TITLE = "Saudi Arabia Opportunities — Kenyan Applicants"
EXAMPLE_POST = """🇸🇦 JOB OPPORTUNITIES IN SAUDI ARABIA – KENYAN APPLICANTS WELCOME!

Are you looking for an opportunity to work abroad and build a better future? Ruffy Agency is inviting interested Kenyan applicants to enquire about available overseas employment opportunities in Saudi Arabia through its licensed recruitment partner.

📌 OPPORTUNITIES
Available job categories may include:
- Housekeeping
- Cleaning
- Domestic work
- Hospitality and other available positions

📋 HOW TO APPLY
1. Contact us through WhatsApp.
2. Tell us your preferred job category.
3. Receive information about available vacancies and eligibility requirements.
4. Follow the recruitment process explained by the recruitment partner.

📲 APPLY OR MAKE AN ENQUIRY TODAY

WhatsApp: 0788855407

Direct link: https://wa.me/254788855407

RUFFY AGENCY
Connecting interested applicants with overseas employment opportunities through a recruitment partner.

⚠️ Vacancies, salaries, benefits, eligibility and recruitment conditions must be confirmed before application. Job placement is not guaranteed. Do not send money or sensitive personal documents before independently verifying the recruitment arrangements.

#SaudiArabiaJobs #KenyanJobs #OverseasEmployment #RuffyAgency #JobsInSaudiArabia"""

SCHEMA = """
CREATE TABLE IF NOT EXISTS manual_campaigns (
    campaign_id INTEGER PRIMARY KEY,
    original_content TEXT NOT NULL DEFAULT '',
    edited_content TEXT NOT NULL DEFAULT '',
    approved_content TEXT DEFAULT '',
    poster_path TEXT DEFAULT '',
    status TEXT NOT NULL DEFAULT 'Draft',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY(campaign_id) REFERENCES campaigns(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS manual_campaign_groups (
    campaign_id INTEGER NOT NULL,
    group_id INTEGER NOT NULL,
    PRIMARY KEY(campaign_id,group_id),
    FOREIGN KEY(campaign_id) REFERENCES manual_campaigns(campaign_id) ON DELETE CASCADE,
    FOREIGN KEY(group_id) REFERENCES groups(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS manual_publish_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    campaign_id INTEGER NOT NULL,
    group_id INTEGER NOT NULL,
    status TEXT NOT NULL,
    published_at TEXT NOT NULL,
    notes TEXT DEFAULT '',
    enquiries INTEGER NOT NULL DEFAULT 0,
    applications INTEGER NOT NULL DEFAULT 0,
    qualified_applications INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY(campaign_id) REFERENCES manual_campaigns(campaign_id) ON DELETE CASCADE,
    FOREIGN KEY(group_id) REFERENCES groups(id) ON DELETE CASCADE
);
"""

def migrate_schema(con: sqlite3.Connection) -> None:
    con.executescript(SCHEMA)
    con.commit()

def now_string() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M")

def create_manual_campaign(con: sqlite3.Connection, title: str, original_content: str, status: str = "Draft") -> int:
    stamp = now_string()
    campaign_cursor = con.execute("INSERT INTO campaigns(title,message,created_at) VALUES(?,?,?)",
                                  (_clean(title) or "Untitled manual campaign", _clean(original_content), stamp))
    campaign_id = campaign_cursor.lastrowid
    con.execute("""INSERT INTO manual_campaigns(campaign_id,original_content,edited_content,approved_content,poster_path,status,created_at,updated_at)
        VALUES(?,?,?,?,?,?,?,?)""",
        (campaign_id, _clean(original_content), _clean(original_content), "", "", _clean(status) or "Draft", stamp, stamp))
    con.commit()
    return campaign_id

def save_manual_campaign(con: sqlite3.Connection, campaign_id: int, original_content: str, edited_content: str,
                         poster_path: str = "", status: str = "Draft", approved_content: str = "") -> None:
    row = con.execute("SELECT campaign_id FROM manual_campaigns WHERE campaign_id=?", (campaign_id,)).fetchone()
    if not row:
        con.execute("""INSERT INTO manual_campaigns(campaign_id,original_content,edited_content,approved_content,poster_path,status,created_at,updated_at)
            VALUES(?,?,?,?,?,?,?,?)""",
            (campaign_id, _clean(original_content), _clean(edited_content), _clean(approved_content),
             _clean(poster_path), _clean(status) or "Draft", now_string(), now_string()))
    else:
        con.execute("""UPDATE manual_campaigns SET original_content=?,edited_content=?,approved_content=?,poster_path=?,status=?,updated_at=?
            WHERE campaign_id=?""",
            (_clean(original_content), _clean(edited_content), _clean(approved_content), _clean(poster_path),
             _clean(status) or "Draft", now_string(), campaign_id))
    con.execute("UPDATE campaigns SET message=? WHERE id=?", (_clean(edited_content), campaign_id))
    con.commit()

def get_manual_campaign(con: sqlite3.Connection, campaign_id: int) -> dict[str, Any] | None:
    row = con.execute("""SELECT m.campaign_id,c.title,m.original_content,m.edited_content,m.approved_content,
        m.poster_path,m.status,m.created_at,m.updated_at
        FROM manual_campaigns m JOIN campaigns c ON c.id=m.campaign_id WHERE m.campaign_id=?""", (campaign_id,)).fetchone()
    if not row:
        return None
    keys = ("campaign_id", "title", "original_content", "edited_content", "approved_content",
            "poster_path", "status", "created_at", "updated_at")
    return dict(zip(keys, row))

def list_manual_campaigns(con: sqlite3.Connection) -> list[tuple[Any, ...]]:
    return con.execute("""SELECT m.campaign_id,c.title,m.status,m.updated_at,m.poster_path
        FROM manual_campaigns m JOIN campaigns c ON c.id=m.campaign_id ORDER BY m.campaign_id DESC""").fetchall()

def set_campaign_groups(con: sqlite3.Connection, campaign_id: int, group_ids: list[int]) -> None:
    con.execute("DELETE FROM manual_campaign_groups WHERE campaign_id=?", (campaign_id,))
    for group_id in group_ids:
        con.execute("INSERT INTO manual_campaign_groups(campaign_id,group_id) VALUES(?,?)", (campaign_id, int(group_id)))
    con.commit()

def get_campaign_groups(con: sqlite3.Connection, campaign_id: int) -> list[int]:
    return [row[0] for row in con.execute("SELECT group_id FROM manual_campaign_groups WHERE campaign_id=? ORDER BY group_id", (campaign_id,))]

def _clean(value: Any) -> str:
    return str(value or "").strip()

def _safe_relative(value: Any) -> Path | None:
    if not value or not isinstance(value, str):
        return None
    candidate = Path(value)
    if candidate.is_absolute() or ".." in candidate.parts:
        return None
    return candidate

def safe_poster_name(filename: str) -> str:
    base = Path(filename).name
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", base).strip("._")
    return cleaned or "poster"

def detect_poster_extension(source: str | Path) -> str | None:
    path = Path(source)
    with path.open("rb") as handle:
        header = handle.read(16)
    if header.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if header.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if header.startswith((b"GIF87a", b"GIF89a")):
        return ".gif"
    if header.startswith(b"BM"):
        return ".bmp"
    if header.startswith(b"RIFF") and header[8:12] == b"WEBP":
        return ".webp"
    return None

def validate_poster_signature(source: str | Path) -> str:
    extension = detect_poster_extension(source)
    if not extension:
        raise ValueError("The selected file is not a supported PNG, JPG, GIF, BMP or WebP image.")
    return extension

def copy_poster(source: str | Path, media_root: str | Path, campaign_id: int) -> str:
    src = Path(source)
    if not src.is_file():
        raise FileNotFoundError("The selected poster file does not exist.")
    if src.stat().st_size > MAX_POSTER_BYTES:
        raise ValueError("Poster files must be smaller than 25 MB.")
    detected_suffix = validate_poster_signature(src)
    folder_name = f"campaign_{int(campaign_id)}"
    target_dir = Path(media_root) / "manual_campaigns" / folder_name
    target_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    stem = Path(safe_poster_name(src.name)).stem
    base_name = f"poster_{stamp}_{stem}{detected_suffix}"
    target = target_dir / base_name
    counter = 1
    while target.exists():
        target = target_dir / f"poster_{stamp}_{counter}_{stem}{detected_suffix}"
        counter += 1
    shutil.copy2(src, target)
    return f"manual_campaigns/{folder_name}/{target.name}"

def poster_full_path(media_root: str | Path, relative: Any) -> Path | None:
    candidate = _safe_relative(relative)
    if not candidate or candidate.suffix.lower() not in POSTER_EXTENSIONS:
        return None
    root = Path(media_root).resolve()
    path = (root / candidate).resolve()
    if not path.is_relative_to(root):
        return None
    return path if path.is_file() else None

def list_existing_posters(con: sqlite3.Connection, media_root: str | Path) -> list[dict[str, Any]]:
    rows = con.execute("""SELECT m.campaign_id,c.title,m.poster_path FROM manual_campaigns m
        JOIN campaigns c ON c.id=m.campaign_id WHERE m.poster_path<>'' ORDER BY m.campaign_id DESC""").fetchall()
    result = []
    for campaign_id, title, relative in rows:
        path = poster_full_path(media_root, relative)
        if path:
            result.append({"campaign_id": campaign_id, "title": title, "relative": relative, "path": str(path)})
    return result

def reuse_poster(con: sqlite3.Connection, source_relative: str, media_root: str | Path, target_campaign_id: int) -> str:
    source = poster_full_path(media_root, source_relative)
    if not source:
        raise FileNotFoundError("The selected poster is no longer available.")
    return copy_poster(source, media_root, target_campaign_id)

def record_manual_publication(con: sqlite3.Connection, campaign_id: int, group_id: int, status: str, notes: str = "") -> int:
    allowed = {"Published", "Pending admin approval", "Declined by group", "Skipped", "Not published"}
    value = _clean(status)
    if value not in allowed:
        raise ValueError("Choose an explicit publication outcome.")
    cursor = con.execute("""INSERT INTO manual_publish_history(campaign_id,group_id,status,published_at,notes)
        VALUES(?,?,?,?,?)""", (int(campaign_id), int(group_id), value, now_string(), _clean(notes)))
    con.commit()
    return cursor.lastrowid

def update_manual_metrics(con: sqlite3.Connection, history_id: int, enquiries: int, applications: int, qualified_applications: int) -> None:
    con.execute("""UPDATE manual_publish_history SET enquiries=?,applications=?,qualified_applications=? WHERE id=?""",
                (max(0, int(enquiries)), max(0, int(applications)), max(0, int(qualified_applications)), int(history_id)))
    con.commit()

def list_publication_history(con: sqlite3.Connection, campaign_id: int | None = None) -> list[tuple[Any, ...]]:
    if campaign_id is None:
        return con.execute("""SELECT h.id,h.campaign_id,c.title,g.name,h.status,h.published_at,h.notes,
            h.enquiries,h.applications,h.qualified_applications
            FROM manual_publish_history h JOIN campaigns c ON c.id=h.campaign_id JOIN groups g ON g.id=h.group_id
            ORDER BY h.id DESC""").fetchall()
    return con.execute("""SELECT h.id,h.campaign_id,c.title,g.name,h.status,h.published_at,h.notes,
        h.enquiries,h.applications,h.qualified_applications
        FROM manual_publish_history h JOIN campaigns c ON c.id=h.campaign_id JOIN groups g ON g.id=h.group_id
        WHERE h.campaign_id=? ORDER BY h.id DESC""", (campaign_id,)).fetchall()

def draft_file(app_dir: str | Path) -> Path:
    return Path(app_dir) / "manual_publisher_draft.json"

def save_draft(app_dir: str | Path, payload: dict[str, Any]) -> None:
    path = draft_file(app_dir)
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

def load_draft(app_dir: str | Path) -> dict[str, Any]:
    path = draft_file(app_dir)
    if not path.is_file():
        return {}
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}

def _ensure_cta(text: str) -> str:
    if WHATSAPP_LINK in text:
        return text
    return f"{_clean(text)}\n\nContact {WHATSAPP_NUMBER} on WhatsApp to enquire: {WHATSAPP_LINK}"

def improve_advertisement(text: str, category: str = "", destination: str = "") -> str:
    base = _clean(text)
    facts = []
    if category:
        facts.append(f"Job category: {_clean(category)}.")
    if destination:
        facts.append(f"Destination country: {_clean(destination)}.")
    trust = ("Verify all employer, salary, benefits, fee and deadline details through the authorised recruitment partner. "
             "Selection and visa approval are not guaranteed.")
    parts = [base]
    if facts and not any(fact.lower() in base.lower() for fact in facts):
        parts.append(" ".join(facts))
    if "not guaranteed" not in base.lower():
        parts.append(trust)
    return _ensure_cta("\n\n".join(part for part in parts if part))

def strengthen_headline(text: str, category: str = "", destination: str = "") -> str:
    lines = _clean(text).splitlines()
    if not lines:
        return ""
    detail = " ".join(part for part in (_clean(category), _clean(destination)) if part)
    subject = detail or "overseas employment opportunities"
    headline = f"Recruitment information for {subject} — enquire to verify current details"
    return "\n".join([headline] + lines[1:])

def improve_readability(text: str) -> str:
    paragraphs = []
    for paragraph in re.split(r"\n\s*\n", _clean(text)):
        sentences = re.split(r"(?<=[.!?])\s+", paragraph.strip())
        chunk = []
        output = []
        for sentence in sentences:
            candidate = " ".join(chunk + [sentence])
            if len(candidate) > 420 and chunk:
                output.append(" ".join(chunk))
                chunk = [sentence]
            else:
                chunk.append(sentence)
        if chunk:
            output.append(" ".join(chunk))
        paragraphs.append(" ".join(textwrap.fill(item, width=92) for item in output))
    return "\n\n".join(paragraphs)

def adapt_to_community(text: str, assessment: dict[str, Any] | None) -> str:
    base = _clean(text)
    if not assessment:
        return base
    if not assessment.get("allowed", True):
        return base
    audience = _clean(assessment.get("audience"))
    opening = f"For {audience.lower()}: " if audience else ""
    note = ""
    if assessment.get("permission") == "Unverified":
        note = "Posting permission is unknown; confirm with the group admin before publishing.\n\n"
    return note + opening + base

def shorter_version(text: str, limit: int = 900) -> str:
    base = _clean(text)
    if len(base) <= limit:
        return base
    paragraphs = [item.strip() for item in re.split(r"\n\s*\n", base) if item.strip()]
    selected = paragraphs[:1]
    for paragraph in paragraphs[1:]:
        if "whatsapp" in paragraph.lower() or "trust" in paragraph.lower() or "verify" in paragraph.lower():
            selected.append(paragraph)
    result = "\n\n".join(selected)
    if len(result) > limit:
        result = result[:limit].rsplit(" ", 1)[0] + "…"
    return _ensure_cta(result)

def alternative_versions(text: str, category: str = "", destination: str = "") -> list[str]:
    base = _clean(text)
    subject = " ".join(part for part in (_clean(category), _clean(destination)) if part) or "overseas employment"
    openings = [
        f"Thinking about {subject}? Read the verified details before you enquire.",
        f"Applicant guidance for {subject}: check eligibility and current process first.",
        f"Recruitment information for {subject}: clear facts, no guarantees.",
    ]
    return [f"{opening}\n\n{base}" for opening in openings]

def enhance(action: str, text: str, context: dict[str, Any] | None = None) -> dict[str, Any]:
    context = context or {}
    category = _clean(context.get("category"))
    destination = _clean(context.get("destination"))
    if action == ENHANCEMENTS[0]:
        result = improve_advertisement(text, category, destination)
    elif action == ENHANCEMENTS[1]:
        result = strengthen_headline(text, category, destination)
    elif action == ENHANCEMENTS[2]:
        result = improve_readability(text)
    elif action == ENHANCEMENTS[3]:
        result = adapt_to_community(text, context.get("group_assessment"))
    elif action == ENHANCEMENTS[4]:
        result = shorter_version(text)
    elif action == ENHANCEMENTS[5]:
        alternatives = alternative_versions(text, category, destination)
        result = "\n\n--- ALTERNATIVE ---\n\n".join(alternatives) if alternatives else text
    else:
        result = _clean(text)
    return {"text": result, "note": f"Local enhancement applied: {action}. Original content was not overwritten."}

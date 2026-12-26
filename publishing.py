import re
import shutil
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp"}
VIDEO_EXTENSIONS = {".mp4", ".mov", ".webm", ".avi", ".mkv", ".m4v"}
MAX_ASSET_BYTES = 250 * 1024 * 1024
ASSET_POLICIES = ("None", "Poster", "Video", "Either")
PERMISSION_OPTIONS = (
    "Unverified",
    "Admin approved",
    "Posting allowed",
    "Admin approval required",
    "No recruitment posts",
)

CAMPAIGN_COLUMNS = (
    "id",
    "title",
    "message",
    "created_at",
    "target_country",
    "target_category",
    "vacancy_reference",
    "start_date",
    "end_date",
    "approved",
    "status",
    "poster_path",
    "video_path",
)

GROUP_CONFIG_COLUMNS = (
    "group_id",
    "enabled",
    "permission",
    "approval_required",
    "category",
    "country",
    "asset_policy",
    "notes",
    "updated_at",
)

GROUP_CONFIG_SCHEMA = """
CREATE TABLE IF NOT EXISTS group_config (
    group_id INTEGER PRIMARY KEY,
    enabled INTEGER NOT NULL DEFAULT 1,
    permission TEXT NOT NULL DEFAULT 'Unverified',
    approval_required INTEGER NOT NULL DEFAULT 0,
    category TEXT DEFAULT '',
    country TEXT DEFAULT '',
    asset_policy TEXT NOT NULL DEFAULT 'Either',
    notes TEXT DEFAULT '',
    updated_at TEXT NOT NULL,
    FOREIGN KEY(group_id) REFERENCES groups(id) ON DELETE CASCADE
);
"""

def migrate_publishing_schema(con: sqlite3.Connection) -> None:
    existing = {row[1] for row in con.execute("PRAGMA table_info(campaigns)")}
    additions = {
        "target_country": "TEXT DEFAULT ''",
        "target_category": "TEXT DEFAULT ''",
        "vacancy_reference": "TEXT DEFAULT ''",
        "start_date": "TEXT DEFAULT ''",
        "end_date": "TEXT DEFAULT ''",
        "approved": "INTEGER NOT NULL DEFAULT 0",
        "status": "TEXT NOT NULL DEFAULT 'Draft'",
        "poster_path": "TEXT DEFAULT ''",
        "video_path": "TEXT DEFAULT ''",
    }
    for column, definition in additions.items():
        if column not in existing:
            con.execute(f"ALTER TABLE campaigns ADD COLUMN {column} {definition}")
    con.execute(GROUP_CONFIG_SCHEMA)
    con.commit()

def campaign_dict(row: tuple[Any, ...]) -> dict[str, Any]:
    values = list(row)
    values.extend("" for _ in range(len(CAMPAIGN_COLUMNS) - len(values)))
    return {column: values[index] for index, column in enumerate(CAMPAIGN_COLUMNS)}

def group_config_dict(row: tuple[Any, ...] | None, group_permission: str = "") -> dict[str, Any]:
    defaults = {
        "group_id": 0,
        "enabled": 1,
        "permission": group_permission or "Unverified",
        "approval_required": 0,
        "category": "",
        "country": "",
        "asset_policy": "Either",
        "notes": "",
        "updated_at": "",
    }
    if row:
        values = list(row)
        values.extend("" for _ in range(len(GROUP_CONFIG_COLUMNS) - len(values)))
        defaults.update({column: values[index] for index, column in enumerate(GROUP_CONFIG_COLUMNS)})
    return defaults

def _as_bool(value: Any) -> int:
    if isinstance(value, str):
        return 1 if value.strip().lower() in {"1", "true", "yes", "y", "on"} else 0
    return 1 if value else 0

def _safe_relative(value: Any) -> Path | None:
    if not value or not isinstance(value, str):
        return None
    candidate = Path(value)
    if candidate.is_absolute() or ".." in candidate.parts:
        return None
    return candidate

def safe_asset_name(filename: str) -> str:
    base = Path(filename).name
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", base).strip("._")
    return cleaned or "asset"

def validate_media_signature(source: str | Path, kind: str) -> None:
    path = Path(source)
    with path.open("rb") as handle:
        header = handle.read(16)
    suffix = path.suffix.lower()
    if kind == "poster":
        valid = (
            (suffix == ".png" and header.startswith(b"\x89PNG\r\n\x1a\n")),
            (suffix in {".jpg", ".jpeg"} and header.startswith(b"\xff\xd8\xff")),
            (suffix == ".gif" and header.startswith((b"GIF87a", b"GIF89a"))),
            (suffix == ".webp" and header.startswith(b"RIFF") and header[8:12] == b"WEBP"),
            (suffix == ".bmp" and header.startswith(b"BM")),
        )
    else:
        valid = (
            (suffix in {".mp4", ".mov", ".m4v"} and header[4:8] == b"ftyp"),
            (suffix in {".webm", ".mkv"} and header.startswith(b"\x1a\x45\xdf\xa3")),
            (suffix == ".avi" and header.startswith(b"RIFF") and header[8:12] == b"AVI "),
        )
    if not any(valid):
        raise ValueError("The media file content does not match its file type.")

def copy_campaign_asset(source: str | Path, asset_root: str | Path, campaign_id: int, kind: str) -> str:
    if kind not in ("poster", "video"):
        raise ValueError("Asset type must be poster or video.")
    src = Path(source)
    if not src.is_file():
        raise FileNotFoundError("The selected media file does not exist.")
    suffix = src.suffix.lower()
    allowed = IMAGE_EXTENSIONS if kind == "poster" else VIDEO_EXTENSIONS
    if suffix not in allowed:
        raise ValueError(f"Unsupported {kind} file type: {suffix or '(none)'}")
    if src.stat().st_size > MAX_ASSET_BYTES:
        raise ValueError("Media files must be smaller than 250 MB.")
    validate_media_signature(src, kind)
    folder_name = f"campaign_{int(campaign_id)}"
    target_dir = Path(asset_root) / folder_name
    target_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    base_name = f"{kind}_{stamp}_{safe_asset_name(src.name)}"
    target = target_dir / base_name
    counter = 1
    while target.exists():
        target = target_dir / f"{kind}_{stamp}_{counter}_{safe_asset_name(src.name)}"
        counter += 1
    try:
        shutil.copy2(src, target)
    except shutil.SameFileError:
        pass
    return f"{folder_name}/{target.name}"

def asset_full_path(asset_root: str | Path, relative: Any, kind: str | None = None) -> Path | None:
    candidate = _safe_relative(relative)
    if not candidate:
        return None
    if kind and candidate.suffix.lower() not in (IMAGE_EXTENSIONS if kind == "poster" else VIDEO_EXTENSIONS):
        return None
    root = Path(asset_root).resolve()
    path = (root / candidate).resolve()
    if not path.is_relative_to(root):
        return None
    return path if path.is_file() else None

def campaign_asset_paths(campaign: dict[str, Any], asset_root: str | Path) -> dict[str, str]:
    result = {}
    for kind in ("poster", "video"):
        path = asset_full_path(asset_root, campaign.get(f"{kind}_path"), kind)
        result[kind] = str(path) if path else ""
    return result

def get_group_config(con: sqlite3.Connection, group_id: int, group_permission: str = "") -> dict[str, Any]:
    row = con.execute("SELECT * FROM group_config WHERE group_id=?", (group_id,)).fetchone()
    return group_config_dict(row, group_permission)

def save_group_config(con: sqlite3.Connection, group_id: int, values: dict[str, Any]) -> None:
    policy = values.get("asset_policy", "Either")
    if policy not in ASSET_POLICIES:
        policy = "Either"
    permission = values.get("permission", "Unverified")
    if permission not in PERMISSION_OPTIONS:
        permission = "Unverified"
    params = (
        group_id,
        _as_bool(values.get("enabled", 1)),
        permission,
        _as_bool(values.get("approval_required", 0)),
        str(values.get("category", "") or "").strip(),
        str(values.get("country", "") or "").strip(),
        policy,
        str(values.get("notes", "") or "").strip(),
        datetime.now().strftime("%Y-%m-%d %H:%M"),
    )
    con.execute(
        """INSERT INTO group_config(group_id,enabled,permission,approval_required,category,country,asset_policy,notes,updated_at)
           VALUES(?,?,?,?,?,?,?,?,?)
           ON CONFLICT(group_id) DO UPDATE SET
             enabled=excluded.enabled,
             permission=excluded.permission,
             approval_required=excluded.approval_required,
             category=excluded.category,
             country=excluded.country,
             asset_policy=excluded.asset_policy,
             notes=excluded.notes,
             updated_at=excluded.updated_at""",
        params,
    )
    con.commit()

def bulk_apply_group_config(con: sqlite3.Connection, group_ids: list[int], values: dict[str, Any]) -> int:
    count = 0
    for group_id in group_ids:
        save_group_config(con, group_id, values)
        count += 1
    return count

def calculate_readiness(campaign: dict[str, Any], config: dict[str, Any], asset_root: str | Path) -> tuple[str, str]:
    if not _as_bool(config.get("enabled", 1)):
        return "Disabled", "Group is disabled in the publishing setup."
    permission = config.get("permission", "Unverified")
    if permission == "No recruitment posts":
        return "Restricted", "Group rules do not permit recruitment posts."
    if permission == "Unverified":
        return "Needs permission", "Check the group rules and set its posting permission."
    if not _as_bool(campaign.get("approved", 0)):
        return "Campaign not approved", "Approve the campaign content before preparing posts."
    if not str(campaign.get("message", "") or "").strip():
        return "Campaign not approved", "Campaign advert is empty."
    assets = campaign_asset_paths(campaign, asset_root)
    policy = config.get("asset_policy", "Either")
    if policy == "Poster" and not assets["poster"]:
        return "Needs asset", "A poster is required for this group and none is attached."
    if policy == "Video" and not assets["video"]:
        return "Needs asset", "A video is required for this group and none is attached."
    if policy == "Either" and not assets["poster"] and not assets["video"]:
        return "Needs asset", "This group expects media; attach a poster or video."
    if permission == "Admin approval required" or _as_bool(config.get("approval_required", 0)):
        return "Approval required", "Prepared for manual posting after admin approval."
    return "Ready", "Configured for assisted publishing."

from __future__ import annotations

import csv
import hashlib
import html
import io
import json
import re
import sqlite3
import stat
import zipfile
from dataclasses import dataclass, field, replace
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

MAX_FILE_BYTES = 200 * 1024 * 1024
MAX_UNCOMPRESSED_BYTES = 750 * 1024 * 1024
MAX_MEMBER_BYTES = 80 * 1024 * 1024
MAX_ENTRIES = 5000
MAX_NESTED_DEPTH = 2
MAX_JSON_DEPTH = 60
MAX_JSON_NODES = 100000
SUPPORTED_SUFFIXES = {".csv", ".json", ".html", ".htm", ".txt"}
NON_GROUP_FILENAME_TOKENS = (
    "notification", "feed", "reaction", "violation", "pendingpost", "pending_post",
    "activity", "message", "comment", "search", "saved", "like", "friend", "event",
)
GROUP_FILENAME_TOKENS = ("group", "membership", "community", "joined")

ALLOWED_HOSTS = {"facebook.com", "www.facebook.com", "web.facebook.com", "m.facebook.com", "mbasic.facebook.com"}
GROUP_URL_RE = re.compile(r"https?://(?:www\.|web\.|m\.|mbasic\.)?facebook\.com/groups/[^\s<>\"']+", re.IGNORECASE)
NAME_KEYS = ("name", "groupname", "group_name", "title", "grouptitle", "group_title", "communityname", "community_name", "group", "group_name_text", "groupnametext")
URL_KEYS = ("url", "groupurl", "group_url", "link", "grouplink", "group_link", "uri", "groupuri", "group_uri", "href")
ID_KEYS = ("id", "groupid", "group_id", "facebookgroupid", "facebook_group_id", "gid")
PERMISSION_KEYS = ("permission", "postingpermission", "posting_permission", "status", "groupstatus", "group_status", "poststatus", "post_status")
NOTES_KEYS = ("notes", "note", "description", "about", "details", "comment", "comments", "text", "message")
GENERIC_PARENT_KEYS = {"url", "groupurl", "grouplink", "groupuri", "link", "uri", "href", "id", "groupid", "facebookgroupid", "group", "groups", "data", "items", "results", "membership", "memberships", "text", "value"}
UNKNOWN_NAME = "Name not available in export"
QUALITY_USABLE = 60
QUALITY_HIGH = 75


@dataclass
class GroupUrlInfo:
    canonical_url: str
    group_id: str
    group_key: str


@dataclass
class ImportRecord:
    name: str = ""
    url: str = ""
    group_id: str = ""
    permission: str = "Unverified"
    notes: str = ""
    source_file: str = ""
    source_type: str = ""


@dataclass
class ScanResult:
    source_filename: str = ""
    source_type: str = ""
    sha256: str = ""
    files_scanned: int = 0
    records: list[ImportRecord] = field(default_factory=list)
    unsupported_files: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


@dataclass
class PreparedRecord:
    row_number: int
    source_file: str
    status: str
    name: str = ""
    url: str = ""
    group_id: str = ""
    permission: str = "Unverified"
    notes: str = ""
    source_key: str = ""
    reason: str = ""
    matched_group_id: int | None = None
    quality_score: int = 0
    quality_band: str = "Unrated"
    quality_reasons: str = ""
    id_source: str = ""


IMPORT_SCHEMA = """
CREATE TABLE IF NOT EXISTS import_batches (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 source_filename TEXT NOT NULL,
 source_type TEXT NOT NULL,
 sha256 TEXT,
 started_at TEXT NOT NULL,
 finished_at TEXT,
 total_rows INTEGER NOT NULL DEFAULT 0,
 imported_count INTEGER NOT NULL DEFAULT 0,
 duplicate_count INTEGER NOT NULL DEFAULT 0,
  invalid_count INTEGER NOT NULL DEFAULT 0,
  skipped_count INTEGER NOT NULL DEFAULT 0,
  unsupported_count INTEGER NOT NULL DEFAULT 0,
  status TEXT NOT NULL DEFAULT 'Completed',
 notes TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS import_rows (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 batch_id INTEGER NOT NULL,
 row_number INTEGER NOT NULL,
 status TEXT NOT NULL,
 name TEXT,
 url TEXT,
 facebook_group_id TEXT,
 source_file TEXT,
  reason TEXT DEFAULT '',
  quality_score INTEGER NOT NULL DEFAULT 0,
  quality_band TEXT DEFAULT '',
  group_id INTEGER,
  FOREIGN KEY(batch_id) REFERENCES import_batches(id) ON DELETE CASCADE,
 FOREIGN KEY(group_id) REFERENCES groups(id)
);
CREATE INDEX IF NOT EXISTS idx_import_rows_batch ON import_rows(batch_id);
CREATE INDEX IF NOT EXISTS idx_groups_source_key ON groups(source_key) WHERE source_key IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_groups_facebook_id ON groups(facebook_group_id) WHERE facebook_group_id IS NOT NULL;
"""


def migrate_schema(con: sqlite3.Connection) -> None:
    columns = {row[1] for row in con.execute("PRAGMA table_info(groups)")}
    additions = {
        "facebook_group_id": "TEXT",
        "source": "TEXT NOT NULL DEFAULT 'manual'",
        "source_key": "TEXT",
        "imported_at": "TEXT",
        "last_checked": "TEXT",
    }
    for column, definition in additions.items():
        if column not in columns:
            con.execute(f"ALTER TABLE groups ADD COLUMN {column} {definition}")
    con.executescript(IMPORT_SCHEMA)
    batch_columns = {row[1] for row in con.execute("PRAGMA table_info(import_batches)")}
    if "skipped_count" not in batch_columns:
        con.execute("ALTER TABLE import_batches ADD COLUMN skipped_count INTEGER NOT NULL DEFAULT 0")
    row_columns = {row[1] for row in con.execute("PRAGMA table_info(import_rows)")}
    if "quality_score" not in row_columns:
        con.execute("ALTER TABLE import_rows ADD COLUMN quality_score INTEGER NOT NULL DEFAULT 0")
    if "quality_band" not in row_columns:
        con.execute("ALTER TABLE import_rows ADD COLUMN quality_band TEXT DEFAULT ''")
    con.commit()


def clean_text(value: Any) -> str:
    if value is None or isinstance(value, (dict, list, tuple, set)):
        return ""
    return html.unescape(str(value)).strip()


def normalise_key(key: Any) -> str:
    return re.sub(r"[^a-z0-9]", "", clean_text(key).lower())


def normalise_name(value: Any) -> str:
    text = clean_text(value).lower()
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _source_name_key(source_file: str) -> str:
    return re.sub(r"[^a-z0-9]", "", Path(source_file).name.lower())


def _looks_like_non_group_source(source_file: str) -> bool:
    key = _source_name_key(source_file)
    if any(token in key for token in GROUP_FILENAME_TOKENS):
        return False
    return any(token in key for token in NON_GROUP_FILENAME_TOKENS)


def _has_group_evidence(mapping: dict[str, Any]) -> bool:
    keys = {normalise_key(key) for key in mapping}
    if any("group" in key or "community" in key or "membership" in key for key in keys):
        return True
    if _first_value(mapping, ID_KEYS) or _first_value(mapping, PERMISSION_KEYS):
        return True
    if _first_value(mapping, NAME_KEYS) and (_first_value(mapping, URL_KEYS) or any(extract_urls(value) for value in _scalar_values(mapping))):
        return True
    return False


def now_string() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def normalise_group_url(value: Any) -> GroupUrlInfo | None:
    text = clean_text(value).replace("\\/", "/").replace("\\u002F", "/")
    text = re.sub(r"\s+", "", text)
    if not text:
        return None
    if text.lower().startswith(("facebook.com/", "www.facebook.com/", "web.facebook.com/", "m.facebook.com/", "mbasic.facebook.com/")):
        text = "https://" + text
    parsed = urlparse(text)
    host = (parsed.hostname or "").lower().rstrip(".")
    if host not in ALLOWED_HOSTS:
        return None
    segments = [unquote(part) for part in parsed.path.split("/") if part]
    marker = next((index for index, part in enumerate(segments) if part.lower() == "groups"), None)
    if marker is None or marker + 1 >= len(segments):
        return None
    group_key = segments[marker + 1].strip().strip("?&#")
    if not group_key or group_key.lower() in {"join", "about", "members", "feed"}:
        return None
    query = parse_qs(parsed.query)
    group_id = group_key if group_key.isdigit() else ""
    if not group_id:
        group_id = next((candidate for candidate in query.get("id", []) if candidate.isdigit()), "")
    return GroupUrlInfo(f"https://www.facebook.com/groups/{group_key}", group_id, group_key)


def extract_urls(value: Any) -> list[str]:
    text = clean_text(value).replace("\\/", "/")
    if not text:
        return []
    matches = []
    for match in GROUP_URL_RE.finditer(html.unescape(text)):
        url = match.group(0).rstrip(".,;:!)]}>\"'")
        if normalise_group_url(url):
            matches.append(url)
    return matches


def _first_value(mapping: dict[str, Any], keys: tuple[str, ...]) -> str:
    normalised = {normalise_key(key): value for key, value in mapping.items()}
    for key in keys:
        value = clean_text(normalised.get(normalise_key(key)))
        if value:
            return value
    return ""


def _scalar_values(mapping: dict[str, Any]) -> list[str]:
    values = []
    for value in mapping.values():
        text = clean_text(value)
        if text:
            values.append(text)
    return values


def _find_name(mapping: dict[str, Any]) -> str:
    name = _first_value(mapping, NAME_KEYS)
    if name:
        return name[:200]
    for key, value in mapping.items():
        normalised = normalise_key(key)
        if "name" in normalised and not any(token in normalised for token in ("file", "user", "page")):
            text = clean_text(value)
            if text and not extract_urls(text):
                return text[:200]
    return ""


def _find_permission(mapping: dict[str, Any]) -> str:
    permission = _first_value(mapping, PERMISSION_KEYS)
    if not permission:
        return "Unverified"
    lowered = permission.lower()
    explicit_blocks = ("not permitted", "not allowed", "no recruitment", "no jobs", "no hiring", "no promotion", "prohibit")
    ambiguous_blocks = ("not approved", "not authorised", "not authorized", "moderator only", "admin only")
    if any(token in lowered for token in explicit_blocks):
        return "No recruitment posts"
    if any(token in lowered for token in ambiguous_blocks):
        return "Unverified"
    if "admin" in lowered and "approv" in lowered:
        return "Admin approval required"
    if "allow" in lowered or "approved" in lowered:
        return "Posting allowed"
    return permission[:60]


def _find_notes(mapping: dict[str, Any]) -> str:
    return _first_value(mapping, NOTES_KEYS)[:1000]


def record_from_mapping(mapping: dict[str, Any], source_file: str, source_type: str,
                        require_group_context: bool = False, parent_key: str = "") -> ImportRecord | None:
    if not isinstance(mapping, dict):
        return None
    if require_group_context:
        if _looks_like_non_group_source(source_file):
            return None
        if not _has_group_evidence(mapping) and "group" not in normalise_key(parent_key):
            return None
    url_value = _first_value(mapping, URL_KEYS)
    if not url_value:
        url_value = next((value for value in _scalar_values(mapping) if extract_urls(value)), "")
    urls = extract_urls(url_value)
    url = urls[0] if urls else ""
    group_id = _first_value(mapping, ID_KEYS)
    group_id = group_id if group_id.isdigit() else ""
    info = normalise_group_url(url)
    if not info and group_id.isdigit():
        info = normalise_group_url(f"https://www.facebook.com/groups/{group_id}")
        if info:
            url = info.canonical_url
    if not info:
        return None
    return ImportRecord(
        name=_find_name(mapping),
        url=url,
        group_id=group_id,
        permission=_find_permission(mapping),
        notes=_find_notes(mapping),
        source_file=source_file,
        source_type=source_type,
    )


def _dedupe_records(records: list[ImportRecord]) -> list[ImportRecord]:
    seen: set[str] = set()
    result: list[ImportRecord] = []
    for record in records:
        info = normalise_group_url(record.url)
        key = (f"id:{record.group_id}" if record.group_id.isdigit() else f"url:{info.group_key.lower()}" if info else f"name:{normalise_name(record.name)}")
        if not key or key in seen:
            continue
        seen.add(key)
        result.append(record)
    return result


def parse_json_text(text: str, source_file: str, source_type: str) -> list[ImportRecord]:
    try:
        document = json.loads(text)
        documents = [document]
    except json.JSONDecodeError:
        documents = []
        for line in text.splitlines():
            line = line.strip().rstrip(",")
            if not line:
                continue
            try:
                documents.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    records: list[ImportRecord] = []
    if not documents:
        return records

    mapping_keys: set[str] = set()
    nodes = 0

    def add_record(record: ImportRecord | None) -> None:
        if record:
            records.append(record)
            info = normalise_group_url(record.url)
            if info:
                mapping_keys.add(info.group_key.lower())

    def walk(node: Any, parent_key: str = "", depth: int = 0) -> None:
        nonlocal nodes
        nodes += 1
        if nodes > MAX_JSON_NODES or depth > MAX_JSON_DEPTH:
            return
        if isinstance(node, dict):
            add_record(record_from_mapping(node, source_file, source_type, True, parent_key))
            for key, value in node.items():
                walk(value, clean_text(key), depth + 1)
        elif isinstance(node, list):
            for item in node:
                walk(item, parent_key, depth + 1)
        elif isinstance(node, str):
            if _looks_like_non_group_source(source_file) and "group" not in normalise_key(parent_key):
                return
            parent_name = parent_key.replace("_", " ").replace("-", " ").strip()
            if normalise_key(parent_name) in GENERIC_PARENT_KEYS:
                parent_name = ""
            for url in extract_urls(node):
                info = normalise_group_url(url)
                if info and info.group_key.lower() in mapping_keys:
                    continue
                add_record(ImportRecord(name=parent_name[:200], url=url, source_file=source_file, source_type=source_type))

    for document in documents:
        walk(document)
    return _dedupe_records(records)


def parse_csv_text(text: str, source_file: str, source_type: str) -> list[ImportRecord]:
    records: list[ImportRecord] = []
    try:
        reader = csv.DictReader(io.StringIO(text))
        for row in reader:
            mapping = {normalise_key(key): value for key, value in row.items() if key is not None}
            add = record_from_mapping(mapping, source_file, source_type)
            if add:
                records.append(add)
    except csv.Error:
        pass
    if not records:
        records.extend(parse_text_lines(text, source_file, source_type))
    return _dedupe_records(records)


class _AnchorParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.records: list[ImportRecord] = []
        self.href: str | None = None
        self.parts: list[str] = []
        self.depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() == "a":
            attributes = dict(attrs)
            self.href = attributes.get("href") or ""
            self.parts = []
            self.depth = 1
        elif self.href is not None:
            self.depth += 1

    def handle_data(self, data: str) -> None:
        if self.href is not None:
            self.parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        if self.href is None:
            return
        if tag.lower() == "a":
            info = normalise_group_url(self.href)
            if info:
                name = clean_text(" ".join(self.parts))[:200]
                self.records.append(ImportRecord(name=name, url=info.canonical_url, source_file="", source_type=""))
            self.href = None
            self.parts = []
            self.depth = 0
        elif self.depth > 0:
            self.depth -= 1


def parse_html_text(text: str, source_file: str, source_type: str) -> list[ImportRecord]:
    records: list[ImportRecord] = []
    try:
        parser = _AnchorParser()
        parser.feed(text)
        parser.close()
        records = parser.records
        for record in records:
            record.source_file = source_file
            record.source_type = source_type
    except Exception:
        records = []
    if not records:
        for url in extract_urls(text):
            position = text.find(url)
            context = text[max(0, position - 300):position]
            context = re.sub(r"<[^>]+>", " ", context)
            context = html.unescape(context)
            name = normalise_name(context)
            name = context.strip()[-120:] if len(context.strip()) > 120 else context.strip()
            records.append(ImportRecord(name=name, url=url, source_file=source_file, source_type=source_type))
    return _dedupe_records(records)


def _name_from_line(line: str, url: str) -> str:
    without_url = line.replace(url, " ").strip()
    parts = re.split(r"\t|\||,|\s+-\s+|\s*:\s+", without_url)
    candidates = []
    for part in parts:
        text = clean_text(part)
        lowered = normalise_key(text)
        if len(text) > 2 and lowered not in GENERIC_PARENT_KEYS and not extract_urls(text):
            candidates.append(text)
    if not candidates:
        return ""
    candidate = candidates[0]
    if normalise_key(candidate) in {"name", "group", "groupname", "title"}:
        return candidates[1] if len(candidates) > 1 else ""
    return candidate[:200]


def parse_text_lines(text: str, source_file: str, source_type: str) -> list[ImportRecord]:
    records: list[ImportRecord] = []
    for line in text.splitlines():
        urls = extract_urls(line)
        if not urls:
            continue
        name = _name_from_line(line, urls[0])
        for url in urls:
            info = normalise_group_url(url)
            if info:
                records.append(ImportRecord(name=name, url=info.canonical_url, source_file=source_file, source_type=source_type))
    if not records:
        for url in extract_urls(text):
            info = normalise_group_url(url)
            if info:
                records.append(ImportRecord(url=info.canonical_url, source_file=source_file, source_type=source_type))
    return _dedupe_records(records)


def parse_text_file(text: str, source_file: str, source_type: str) -> list[ImportRecord]:
    records = parse_json_text(text, source_file, source_type)
    if records:
        return records
    first_line = next((line for line in text.splitlines() if line.strip()), "")
    if extract_urls(first_line):
        return parse_text_lines(text, source_file, source_type)
    records = parse_csv_text(text, source_file, source_type)
    if records:
        return records
    return parse_text_lines(text, source_file, source_type)


def decode_bytes(data: bytes, source_file: str, warnings: list[str]) -> str:
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        warnings.append(f"{source_file}: decoded with cp1252 fallback")
        return data.decode("cp1252", errors="replace")


def safe_member_name(filename: str) -> str | None:
    normalised = filename.replace("\\", "/")
    if not normalised or normalised.startswith("/") or re.match(r"^[A-Za-z]:", normalised):
        return None
    parts = [part for part in normalised.split("/") if part not in ("", ".")]
    if not parts or any(part == ".." for part in parts):
        return None
    return "/".join(parts)


def parse_file_bytes(data: bytes, source_file: str, warnings: list[str]) -> tuple[list[ImportRecord], list[str]]:
    suffix = Path(source_file).suffix.lower()
    if suffix not in SUPPORTED_SUFFIXES:
        return [], [source_file]
    if _looks_like_non_group_source(source_file):
        warnings.append(f"{source_file}: skipped activity/feed file with no reliable group membership data")
        return [], []
    text = decode_bytes(data, source_file, warnings)
    if suffix == ".csv":
        records = parse_csv_text(text, source_file, suffix.lstrip("."))
    elif suffix == ".json":
        records = parse_json_text(text, source_file, suffix.lstrip("."))
    elif suffix in {".html", ".htm"}:
        records = parse_html_text(text, source_file, suffix.lstrip("."))
    else:
        records = parse_text_file(text, source_file, suffix.lstrip("."))
    return records, []


def scan_zip_bytes(data: bytes, source_file: str, depth: int, result: ScanResult,
                   budget: dict[str, int] | None = None) -> None:
    if depth > MAX_NESTED_DEPTH:
        result.warnings.append(f"{source_file}: nested archive depth limit reached")
        return
    if budget is None:
        budget = {"bytes": 0, "entries": 0}
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        entries = archive.infolist()
        budget["entries"] += len(entries)
        if budget["entries"] > MAX_ENTRIES:
            raise ValueError(f"{source_file}: archive entry count exceeds {MAX_ENTRIES}")
        declared_total = budget["bytes"] + sum(entry.file_size for entry in entries if not entry.is_dir())
        if declared_total > MAX_UNCOMPRESSED_BYTES:
            raise ValueError(f"{source_file}: archive expands beyond safe limit of {MAX_UNCOMPRESSED_BYTES} bytes")
        for entry in entries:
            if entry.is_dir():
                continue
            member = safe_member_name(entry.filename)
            if not member:
                result.warnings.append(f"{source_file}: skipped unsafe path {entry.filename!r}")
                continue
            if entry.flag_bits & 0x1:
                result.warnings.append(f"{source_file}!{member}: encrypted entry skipped")
                continue
            mode = entry.external_attr >> 16
            if stat.S_ISLNK(mode):
                result.warnings.append(f"{source_file}!{member}: symbolic link skipped")
                continue
            if entry.file_size > MAX_MEMBER_BYTES:
                result.warnings.append(f"{source_file}!{member}: member too large ({entry.file_size} bytes)")
                continue
            content = archive.read(entry)
            if len(content) > entry.file_size:
                raise ValueError(f"{source_file}!{member}: declared size is smaller than actual data")
            budget["bytes"] += len(content)
            if budget["bytes"] > MAX_UNCOMPRESSED_BYTES:
                raise ValueError(f"{source_file}: archive expanded beyond safe limit")
            suffix = Path(member).suffix.lower()
            display_name = f"{source_file}!{member}"
            if suffix == ".zip":
                result.files_scanned += 1
                scan_zip_bytes(content, display_name, depth + 1, result, budget)
            elif suffix in SUPPORTED_SUFFIXES:
                records, unsupported = parse_file_bytes(content, display_name, result.warnings)
                result.records.extend(records)
                result.files_scanned += 1
            else:
                result.unsupported_files.append(display_name)


def scan_bytes(data: bytes, source_filename: str) -> ScanResult:
    if len(data) > MAX_FILE_BYTES:
        raise ValueError(f"File is {len(data)} bytes; limit is {MAX_FILE_BYTES}")
    is_zip = Path(source_filename).suffix.lower() == ".zip" or zipfile.is_zipfile(io.BytesIO(data))
    result = ScanResult(
        source_filename=source_filename,
        source_type="zip" if is_zip else Path(source_filename).suffix.lower().lstrip(".") or "file",
        sha256=hashlib.sha256(data).hexdigest(),
    )
    if is_zip:
        try:
            scan_zip_bytes(data, source_filename, 0, result)
        except (zipfile.BadZipFile, MemoryError) as exc:
            raise ValueError(f"Unsafe or corrupt ZIP archive: {exc}") from exc
    else:
        records, unsupported = parse_file_bytes(data, source_filename, result.warnings)
        result.records.extend(records)
        result.unsupported_files.extend(unsupported)
        result.files_scanned = 1 if not unsupported else 0
    result.records = _dedupe_records(result.records)
    return result


def scan_file(path: str | Path) -> ScanResult:
    source = Path(path)
    if not source.is_file():
        raise FileNotFoundError(f"File not found: {source}")
    if source.stat().st_size > MAX_FILE_BYTES:
        raise ValueError(f"File is larger than {MAX_FILE_BYTES} bytes")
    return scan_bytes(source.read_bytes(), source.name)


def append_note(existing: str, note: str) -> str:
    text = clean_text(existing)
    if note and note.lower() not in text.lower():
        return f"{text}; {note}" if text else note
    return text


def validate_record(record: ImportRecord, row_number: int) -> PreparedRecord:
    info = normalise_group_url(record.url)
    notes = clean_text(record.notes)
    group_id = clean_text(record.group_id)
    group_id = group_id if group_id.isdigit() else ""
    if not info and group_id.isdigit():
        info = normalise_group_url(f"https://www.facebook.com/groups/{group_id}")
        if info:
            notes = append_note(notes, "URL reconstructed from numeric group ID")
    if not info:
        return PreparedRecord(
            row_number=row_number,
            source_file=record.source_file,
            status="invalid",
            name=clean_text(record.name),
            url=clean_text(record.url),
            group_id=group_id,
            notes=notes,
            reason="No valid Facebook group URL or numeric group ID found",
            id_source="export" if group_id else "none",
        )
    if group_id:
        id_source = "export"
    elif info.group_id:
        group_id = info.group_id
        id_source = "url"
    else:
        id_source = "none"
    name = clean_text(record.name)
    if not name:
        name = UNKNOWN_NAME
        notes = append_note(notes, "Group name was missing in export")
    permission = clean_text(record.permission) or "Unverified"
    return PreparedRecord(
        row_number=row_number,
        source_file=record.source_file,
        status="import",
        name=name[:200],
        url=info.canonical_url,
        group_id=group_id,
        permission=permission[:60],
        notes=notes[:1000],
        source_key=info.group_key.lower(),
        id_source=id_source,
    )


def build_existing_index(con: sqlite3.Connection) -> dict[str, dict[str, int]]:
    index: dict[str, dict[str, int]] = {"url": {}, "id": {}, "key": {}, "name": {}}
    rows = con.execute("SELECT id,name,url,facebook_group_id,source_key FROM groups").fetchall()
    for row in rows:
        group_db_id = int(row[0])
        name = clean_text(row[1])
        info = normalise_group_url(row[2])
        group_id = clean_text(row[3]) if len(row) > 3 else ""
        source_key = clean_text(row[4]) if len(row) > 4 else ""
        if info:
            index["url"][f"url:{info.canonical_url.lower()}"] = group_db_id
            index["key"][f"key:{info.group_key.lower()}"] = group_db_id
        if group_id.isdigit():
            index["id"][f"id:{group_id}"] = group_db_id
        if source_key:
            index["key"][f"key:{source_key.lower()}"] = group_db_id
        normalised = normalise_name(name)
        if len(normalised) >= 4 and not normalised.startswith("name not available"):
            index["name"].setdefault(f"name:{normalised}", group_db_id)
    return index


def prepare_import(records: list[ImportRecord], con: sqlite3.Connection) -> list[PreparedRecord]:
    existing = build_existing_index(con)
    seen: dict[str, int] = {}
    prepared: list[PreparedRecord] = []
    for offset, record in enumerate(records, start=1):
        item = validate_record(record, offset)
        if item.status == "invalid":
            score_quality(item)
            prepared.append(item)
            continue
        candidates: list[tuple[str, str, str]] = []
        if item.group_id:
            candidates.append(("id", "group ID", f"id:{item.group_id}"))
        candidates.append(("url", "URL", f"url:{item.url.lower()}"))
        if item.source_key:
            candidates.append(("key", "group key", f"key:{item.source_key}"))
        normalised = normalise_name(item.name)
        if len(normalised) >= 4 and not normalised.startswith("name not available"):
            candidates.append(("name", "name", f"name:{normalised}"))
        matched_id: int | None = None
        reason = ""
        for category, label, key in candidates:
            bucket = existing.get(category, {})
            if key in bucket:
                matched_id = bucket[key]
                reason = f"Already in tracker by {label} (group #{matched_id})"
                break
        if matched_id is None:
            for _category, label, key in candidates:
                previous_row = seen.get(key)
                if previous_row is not None:
                    reason = f"Duplicate in this import by {label} (row {previous_row})"
                    matched_id = -1
                    break
        for _category, _label, key in candidates:
            seen.setdefault(key, item.row_number)
        if matched_id is not None:
            item.status = "duplicate"
            item.reason = reason
            item.matched_group_id = None if matched_id == -1 else matched_id
        score_quality(item)
        prepared.append(item)
    return prepared


def score_quality(item: PreparedRecord) -> PreparedRecord:
    if item.status == "invalid":
        item.quality_score = 0
        item.quality_band = "Invalid"
        item.quality_reasons = item.reason or "Record could not be validated"
        return item
    if item.status == "duplicate":
        item.quality_score = 0
        item.quality_band = "Duplicate"
        item.quality_reasons = item.reason or "Duplicate record"
        return item
    score = 0
    reasons: list[str] = []
    if normalise_group_url(item.url):
        score += 25
        reasons.append("Valid group URL")
    else:
        reasons.append("URL not validated")
    if item.name and item.name != UNKNOWN_NAME:
        score += 20
        reasons.append("Name present")
    else:
        reasons.append("Name unknown")
    if item.id_source == "export":
        score += 15
        reasons.append("Numeric group ID present in export")
    elif item.id_source == "url":
        score += 10
        reasons.append("Numeric ID derived from URL")
    else:
        reasons.append("Numeric ID unknown")
    permission = clean_text(item.permission)
    if permission in {"Posting allowed", "Admin approved"}:
        score += 20
        reasons.append(f"Permission recorded: {permission}")
    elif permission == "Admin approval required":
        score += 12
        reasons.append("Admin approval requirement recorded")
    elif permission == "No recruitment posts":
        score += 5
        reasons.append("Posting restriction recorded")
    elif permission and permission != "Unverified":
        score += 10
        reasons.append(f"Permission recorded: {permission}")
    else:
        reasons.append("Permission unknown")
    if clean_text(item.notes):
        score += 10
        reasons.append("Notes/description present")
    else:
        reasons.append("No notes/description")
    suffix = Path(item.source_file).suffix.lower()
    if suffix == ".json":
        score += 10
        reasons.append("Structured JSON source")
    elif suffix == ".csv":
        score += 10
        reasons.append("Structured CSV source")
    elif suffix in {".html", ".htm"}:
        score += 6
        reasons.append("HTML source")
    elif suffix == ".txt":
        score += 4
        reasons.append("Text source")
    else:
        score += 2
        reasons.append("Source type unknown")
    item.quality_score = score
    if score >= QUALITY_HIGH:
        item.quality_band = "High"
    elif score >= QUALITY_USABLE:
        item.quality_band = "Usable"
    elif score >= 40:
        item.quality_band = "Review"
    else:
        item.quality_band = "Low"
    item.quality_reasons = "; ".join(reasons)
    return item


def sort_by_quality(prepared: list[PreparedRecord]) -> list[PreparedRecord]:
    priority = {"import": 0, "duplicate": 1, "skip": 2, "invalid": 3}
    return sorted(prepared, key=lambda item: (priority.get(item.status, 4), -item.quality_score, normalise_name(item.name), item.row_number))


def mark_low_quality_skipped(prepared: list[PreparedRecord], min_score: int = QUALITY_USABLE) -> list[PreparedRecord]:
    result: list[PreparedRecord] = []
    for item in prepared:
        if item.status == "import" and item.quality_score < min_score:
            reason = append_note(item.reason, f"Quality score {item.quality_score} is below minimum {min_score}")
            result.append(replace(item, status="skip", reason=reason, quality_band="Skipped"))
        else:
            result.append(item)
    return result


def commit_import(con: sqlite3.Connection, prepared: list[PreparedRecord], batch_info: dict[str, Any]) -> dict[str, Any]:
    counts = {
        "imported": sum(1 for item in prepared if item.status == "import"),
        "duplicate": sum(1 for item in prepared if item.status == "duplicate"),
        "invalid": sum(1 for item in prepared if item.status == "invalid"),
        "skipped": sum(1 for item in prepared if item.status == "skip"),
    }
    started = clean_text(batch_info.get("started_at")) or now_string()
    source_filename = clean_text(batch_info.get("source_filename")) or "unknown"
    source_type = clean_text(batch_info.get("source_type")) or "file"
    unsupported_files = list(batch_info.get("unsupported_files") or [])
    warnings = list(batch_info.get("warnings") or [])
    notes_parts = []
    if unsupported_files:
        notes_parts.append(f"{len(unsupported_files)} unsupported file(s)")
    if warnings:
        notes_parts.append(f"{len(warnings)} warning(s)")
    try:
        cursor = con.execute(
            """INSERT INTO import_batches
            (source_filename,source_type,sha256,started_at,finished_at,total_rows,imported_count,duplicate_count,invalid_count,skipped_count,unsupported_count,status,notes)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                source_filename,
                source_type,
                clean_text(batch_info.get("sha256")),
                started,
                now_string(),
                len(prepared),
                counts["imported"],
                counts["duplicate"],
                counts["invalid"],
                counts["skipped"],
                len(unsupported_files),
                "Completed",
                "; ".join(notes_parts),
            ),
        )
        batch_id = int(cursor.lastrowid)
        source_label = "facebook_zip_import" if source_type == "zip" else "facebook_file_import"
        final_counts = {"imported": 0, "duplicate": 0, "invalid": 0, "skipped": 0}
        for item in prepared:
            status = item.status
            group_db_id = item.matched_group_id
            reason = item.reason
            if status == "import":
                notes = append_note(item.notes, f"Imported from {source_filename}")
                try:
                    inserted = con.execute(
                        """INSERT INTO groups(name,url,permission,notes,source,source_key,facebook_group_id,imported_at)
                        VALUES(?,?,?,?,?,?,?,?)""",
                        (item.name, item.url, item.permission, notes, source_label, item.source_key, item.group_id, started),
                    )
                    group_db_id = int(inserted.lastrowid)
                    final_counts["imported"] += 1
                except sqlite3.IntegrityError:
                    status = "duplicate"
                    reason = append_note(reason, "Matched existing database record during insert")
                    match = con.execute(
                        "SELECT id FROM groups WHERE url=? OR source_key=? OR facebook_group_id=? LIMIT 1",
                        (item.url, item.source_key, item.group_id or None),
                    ).fetchone()
                    group_db_id = int(match[0]) if match else None
            if status == "duplicate":
                final_counts["duplicate"] += 1
            elif status == "invalid":
                final_counts["invalid"] += 1
            elif status == "skip":
                final_counts["skipped"] += 1
            con.execute(
                """INSERT INTO import_rows
                (batch_id,row_number,status,name,url,facebook_group_id,source_file,reason,quality_score,quality_band,group_id)
                VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                (batch_id, item.row_number, status, item.name, item.url, item.group_id, item.source_file, reason,
                 item.quality_score, item.quality_band, group_db_id),
            )
        con.execute(
            """UPDATE import_batches
            SET imported_count=?,duplicate_count=?,invalid_count=?,skipped_count=?,finished_at=?
            WHERE id=?""",
            (final_counts["imported"], final_counts["duplicate"], final_counts["invalid"], final_counts["skipped"], now_string(), batch_id),
        )
        con.commit()
    except Exception:
        con.rollback()
        raise
    return {
        "batch_id": batch_id,
        "total": len(prepared),
        **final_counts,
        "unsupported": len(unsupported_files),
        "warnings": len(warnings),
    }

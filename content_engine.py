import hashlib
import html
import re
import sqlite3
import textwrap
from dataclasses import dataclass
from datetime import datetime
from typing import Any

BRAND = "Ruffy Agency"
WHATSAPP_NUMBER = "+254788855407"
WHATSAPP_LINK = "https://wa.me/254788855407"
UNVERIFIED = "Not verified in this campaign — confirm on WhatsApp"

STRATEGIES = (
    ("A", "Direct recruitment announcement", "A clear, factual announcement for verified opportunities."),
    ("B", "Opportunity-focused advertisement", "Focuses on category, destination and next steps."),
    ("C", "Eligibility and requirements explanation", "Helps applicants self-check before enquiring."),
    ("D", "Frequently asked questions", "Answers common applicant questions transparently."),
    ("E", "Trust and recruitment-process explanation", "Explains the safe enquiry and human review journey."),
    ("F", "Applicant success-story content", "Only when a verified, authorised story is supplied."),
    ("G", "Educational overseas employment information", "General guidance without presenting a vacancy offer."),
    ("H", "Short Facebook engagement post", "Short format for community feeds."),
    ("I", "Recruitment poster caption", "Caption designed to accompany a poster image."),
    ("J", "Follow-up campaign reminder", "A respectful reminder for earlier enquiries."),
)

POSTER_LAYOUTS = ("Bold", "Clean", "Compact")

CONTENT_HISTORY_SCHEMA = """
CREATE TABLE IF NOT EXISTS content_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    campaign_id INTEGER,
    group_id INTEGER,
    strategy TEXT NOT NULL,
    version INTEGER NOT NULL DEFAULT 1,
    headline TEXT NOT NULL,
    full_text TEXT NOT NULL,
    fingerprint TEXT NOT NULL,
    quality_score INTEGER NOT NULL DEFAULT 0,
    quality_details TEXT DEFAULT '',
    created_at TEXT NOT NULL,
    approval_status TEXT NOT NULL DEFAULT 'Draft',
    published_at TEXT DEFAULT '',
    publication_status TEXT NOT NULL DEFAULT 'Not published',
    enquiries INTEGER NOT NULL DEFAULT 0,
    applications INTEGER NOT NULL DEFAULT 0,
    qualified_applications INTEGER NOT NULL DEFAULT 0,
    reminder_at TEXT DEFAULT '',
    notes TEXT DEFAULT '',
    FOREIGN KEY(campaign_id) REFERENCES campaigns(id),
    FOREIGN KEY(group_id) REFERENCES groups(id)
);
"""

@dataclass
class Vacancy:
    title: str = ""
    category: str = ""
    destination: str = ""
    verified: bool = False
    salary: str = ""
    benefits: str = ""
    eligibility: str = ""
    employer: str = ""
    deadline: str = ""
    source: str = ""
    notes: str = ""

def migrate_content_schema(con: sqlite3.Connection) -> None:
    con.execute(CONTENT_HISTORY_SCHEMA)
    con.commit()

def _clean(value: Any) -> str:
    return str(value or "").strip()

def _verified_value(value: Any, verified: bool) -> str:
    text = _clean(value)
    if verified and text:
        return text
    return UNVERIFIED

def _opportunity_line(vacancy: Vacancy) -> str:
    category = _clean(vacancy.category) or "overseas employment"
    destination = _clean(vacancy.destination) or "the stated destination"
    if vacancy.verified and _clean(vacancy.title):
        return f"Verified vacancy information: {_clean(vacancy.title)} in {category} work in {destination}."
    return (f"General recruitment information about {category} opportunities in {destination}. "
            "No specific vacancy has been verified in this campaign, so this is not a job offer.")

def _eligibility_line(vacancy: Vacancy) -> str:
    value = _verified_value(vacancy.eligibility, vacancy.verified)
    if value == UNVERIFIED:
        return f"Eligibility requirements: {UNVERIFIED}. Ask on WhatsApp before assuming you qualify."
    return f"Verified eligibility requirements: {value}."

def _money_line(vacancy: Vacancy) -> str:
    salary = _verified_value(vacancy.salary, vacancy.verified)
    benefits = _verified_value(vacancy.benefits, vacancy.verified)
    return f"Salary: {salary}. Benefits: {benefits}."

def _employer_line(vacancy: Vacancy) -> str:
    employer = _verified_value(vacancy.employer, vacancy.verified)
    if employer == UNVERIFIED:
        return "Employer identity: not disclosed in this campaign. Do not rely on unverified names or logos."
    return f"Verified employer: {employer}."

def _deadline_line(vacancy: Vacancy) -> str:
    deadline = _verified_value(vacancy.deadline, vacancy.verified)
    if deadline == UNVERIFIED:
        return "Application deadline: none verified. There is no deadline claim in this post."
    return f"Verified application deadline: {deadline}."

def _application_line() -> str:
    return (f"Application instructions: send a WhatsApp message to {WHATSAPP_NUMBER} to ask about eligibility, "
            "the current recruitment process and verified documents. Do not send passport scans, ID numbers, "
            "bank details, passwords or OTPs in an initial enquiry.")

def _cta_line() -> str:
    return f"Contact {BRAND} on WhatsApp to enquire: {WHATSAPP_LINK}"

def _trust_line() -> str:
    return (f"Trust statement: {BRAND} publishes information for review and human screening. "
            "Selection, employer approval and visa approval are not guaranteed. Verify all terms through the "
            "authorised recruitment partner before paying fees or accepting an offer.")

def _hashtags(vacancy: Vacancy) -> str:
    category = re.sub(r"[^A-Za-z0-9]+", "", _clean(vacancy.category).replace(" ", "")) or "OverseasJobs"
    destination = re.sub(r"[^A-Za-z0-9]+", "", _clean(vacancy.destination)) or "OverseasWork"
    return f"#RuffyAgency #{category} #{destination} #KenyaJobs #RecruitmentInformation"

def _faq_lines(vacancy: Vacancy) -> list[str]:
    return [
        "Q: Is this a confirmed job offer? A: Only if a vacancy is explicitly verified above. Otherwise it is general recruitment information.",
        "Q: What should I send first? A: A short WhatsApp enquiry about eligibility and the current recruitment process.",
        "Q: Are fees, salary and benefits confirmed? A: Only verified information is shown. Confirm all terms with the authorised recruitment partner.",
        f"Q: Which category is this about? A: {_clean(vacancy.category) or 'General overseas employment'}.",
        f"Q: Which destination is mentioned? A: {_clean(vacancy.destination) or 'No destination verified'}.",
    ]

def assess_group(name: str, permission: str = "", notes: str = "", rules: str = "") -> dict[str, Any]:
    text = " ".join(_clean(value) for value in (name, notes, rules)).lower()
    permission_clean = _clean(permission)
    prohibited_pattern = re.compile(
        r"no (job|jobs|recruit|recruitment|advert|advertisements|hiring|promotion)|"
        r"(job|recruitment|advert|advertisement|hiring|promotion).{0,30}(not allowed|prohibited|forbidden)|"
        r"admin only|moderator approval only"
    )
    prohibited = bool(prohibited_pattern.search(text)) or permission_clean == "No recruitment posts"
    relevance_words = ("job", "jobs", "employment", "recruit", "recruitment", "hiring", "career",
                       "overseas", "work", "kenya", "saudi", "housekeeping", "hospitality", "warehouse")
    hits = sum(1 for word in relevance_words if word in text)
    if hits >= 2:
        relevance = "High"
        audience = "Overseas employment and job-seeking community"
        suggested_format = "Detailed factual post with checklist"
        max_length = 1600
    elif hits == 1:
        relevance = "Medium"
        audience = "General community with possible employment interest"
        suggested_format = "Short factual post with clear eligibility note"
        max_length = 900
    else:
        relevance = "Low"
        audience = "General community members"
        suggested_format = "Short engagement post; confirm recruitment is allowed"
        max_length = 600
    if permission_clean == "Admin approval required" or "admin approval" in text:
        approval_note = "Admin approval required — prepare only, then wait for approval."
    else:
        approval_note = "No admin approval requirement recorded."
    if prohibited:
        reason = "Group rules or permission indicate recruitment posts are not allowed."
    else:
        reason = f"Relevance {relevance.lower()} based only on group name, notes and recorded rules; activity statistics were not invented."
    return {
        "name": _clean(name),
        "permission": permission_clean or "Unverified",
        "relevance": relevance,
        "audience": audience,
        "allowed": not prohibited,
        "suggested_format": suggested_format,
        "max_length": max_length,
        "approval_note": approval_note,
        "reason": reason,
    }

def _strategy_intro(key: str, vacancy: Vacancy, group: dict[str, Any]) -> str:
    category = _clean(vacancy.category) or "overseas employment"
    destination = _clean(vacancy.destination) or "the stated destination"
    hooks = {
        "A": f"Verified opportunities in {category} work are shared here with clear conditions and no promotion claims.",
        "B": f"If you are exploring {category} work in {destination}, start with verified facts, not rumours.",
        "C": "Before you enquire, check the requirements below so your question is specific and useful.",
        "D": "Applicants often ask the same questions first. Here are clear answers without guarantees.",
        "E": f"{BRAND} uses enquiry, consent, human screening and an authorised recruitment partner — never instant job promises.",
        "F": ("No applicant success story has been supplied and authorised for this campaign, so none is included.",
              "Authorised success-story placeholder")[_has_authorised_story(vacancy)],
        "G": f"Overseas employment starts with verification. Here is how to evaluate {category} information safely.",
        "H": f"Considering {category} work in {destination}? Ask about eligibility first.",
        "I": f"This caption accompanies a recruitment poster about {category} opportunities in {destination}.",
        "J": "Following up on an earlier enquiry? Check the verified details below before saving or sharing anything.",
    }
    opening = hooks.get(key, hooks["A"])
    audience = _clean(group.get("audience"))
    if audience and group.get("relevance") == "High":
        return f"For {audience.lower()}: {opening}"
    return opening

def _has_authorised_story(vacancy: Vacancy) -> bool:
    notes = _clean(vacancy.notes).lower()
    return "authorised success story" in notes or "authorized success story" in notes

def _success_story_line(vacancy: Vacancy) -> str:
    if _has_authorised_story(vacancy):
        return f"Authorised applicant note: {_clean(vacancy.notes)}"
    return "Applicant story: none included because no verified, authorised story was provided."

def generate_content(vacancy: Vacancy, strategy: str, group: dict[str, Any] | None = None) -> dict[str, Any]:
    group = group or assess_group("")
    key = strategy.upper() if isinstance(strategy, str) and strategy else "A"
    key = key[0] if key[0] in "ABCDEFGHIJ" else "A"
    title = _clean(vacancy.title)
    category = _clean(vacancy.category) or "overseas employment"
    destination = _clean(vacancy.destination) or "the stated destination"
    if vacancy.verified and title:
        headline = {
            "A": f"Verified {title} opportunity in {destination}",
            "B": f"Explore verified {category} work in {destination}",
            "C": f"Check eligibility for {title}",
            "D": f"FAQ: {title} enquiries",
            "E": f"How {BRAND} handles {title} enquiries",
            "F": f"Applicant guidance for {category} enquiries",
            "G": f"Understanding {category} opportunities in {destination}",
            "H": f"{title} enquiries — read the verified details",
            "I": f"Poster caption: {title}",
            "J": f"Reminder: {title} eligibility enquiries",
        }[key]
    else:
        headline = {
            "A": "General overseas employment information",
            "B": f"Exploring {category} work in {destination}",
            "C": f"Eligibility guidance for {category} work",
            "D": "Frequently asked questions about overseas employment",
            "E": f"How {BRAND} handles recruitment enquiries",
            "F": "Applicant guidance: how to enquire safely",
            "G": f"Overseas employment basics for {category} applicants",
            "H": "Thinking about overseas work?",
            "I": f"Poster caption: {category} guidance",
            "J": "Follow-up on your overseas employment enquiry",
        }[key]
    intro = _strategy_intro(key, vacancy, group)
    opportunity = _opportunity_line(vacancy)
    sections = [
        intro,
        opportunity,
        f"Job category: {category}.",
        f"Destination country: {destination}.",
        _eligibility_line(vacancy),
        _money_line(vacancy),
        _employer_line(vacancy),
        _deadline_line(vacancy),
        _application_line(),
        _cta_line(),
        _trust_line(),
    ]
    if key == "F":
        sections.insert(4, _success_story_line(vacancy))
    if key == "D":
        sections.extend(_faq_lines(vacancy))
    elif key == "C":
        sections.append("Q: Can I apply without checking eligibility? A: Please enquire first; a human reviewer will confirm the next step.")
    elif key == "E":
        sections.append("Our journey: Facebook post → WhatsApp enquiry → applicant welcome → initial screening → consent → human review → authorised recruitment partner → verified vacancy and formal recruitment process.")
    elif key == "G":
        sections.append("Checklist: verify the vacancy, employer, category, destination, salary, benefits, fees and authorisation before you proceed.")
    elif key == "H":
        sections.append("Keep it short: read the verified details, then send one clear WhatsApp enquiry about eligibility.")
    elif key == "J":
        sections.append("If your circumstances changed, send an updated WhatsApp enquiry rather than assuming an earlier answer still applies.")
    sections.append(f"Hashtags: {_hashtags(vacancy)}")
    full_text = "\n\n".join(section for section in sections if section)
    return {
        "strategy": key,
        "strategy_label": dict((item[0], item[1]) for item in STRATEGIES)[key],
        "headline": headline,
        "hook": intro,
        "body": full_text,
        "full_text": f"{headline}\n\n{full_text}",
        "hashtags": _hashtags(vacancy),
        "group_relevance": group.get("relevance", "Low"),
        "group_allowed": bool(group.get("allowed", True)),
    }

def generate_all(vacancy: Vacancy, group: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    return [generate_content(vacancy, key, group) for key, _, _ in STRATEGIES]

def content_fingerprint(text: str) -> str:
    normalised = re.sub(r"\s+", " ", _clean(text)).lower()
    return hashlib.sha256(normalised.encode("utf-8")).hexdigest()

def _ratio_check(name: str, ratio: float, note: str, suggestion: str, weight: int) -> dict[str, Any]:
    return {"name": name, "score": round(ratio * weight), "max": weight, "note": note, "suggestion": "" if ratio >= 0.99 else suggestion}

def score_content(content: dict[str, Any], vacancy: Vacancy, group: dict[str, Any] | None = None) -> dict[str, Any]:
    group = group or assess_group("")
    text = _clean(content.get("full_text") or content.get("body"))
    lower = text.lower()
    headline = _clean(content.get("headline"))
    checks = []
    checks.append(_ratio_check("Headline strength", 1.0 if 8 <= len(headline) <= 100 and not headline.lower().startswith("untitled") else 0.4,
                               headline or "No headline", "Write a concise headline with category and destination where verified.", 10))
    audience_terms = ("kenyan", "applicant", "employment", "job", "overseas", "enquir", "recruit")
    audience_hits = sum(1 for term in audience_terms if term in lower)
    checks.append(_ratio_check("Audience relevance", min(1.0, audience_hits / 3), f"{audience_hits} audience signals; group relevance {group.get('relevance','Low')}",
                               "Mention the target audience or job category explicitly.", 10))
    required = ["job category", "destination country", "eligibility", "salary", "application instructions", "whatsapp"]
    clarity_hits = sum(1 for phrase in required if phrase in lower)
    checks.append(_ratio_check("Clarity", clarity_hits / len(required), f"{clarity_hits}/{len(required)} required sections present",
                               "Include category, destination, eligibility, salary status, instructions and WhatsApp.", 15))
    invented = []
    if vacancy.verified is False:
        for marker in ("verified employer:", "verified application deadline:", "verified salary:"):
            if marker in lower:
                invented.append(marker.strip(":"))
    checks.append(_ratio_check("Accuracy", 0.0 if invented else 1.0,
                               "Unverified fields presented as verified" if invented else "No unsupported verified claims detected",
                               "Remove verified claims or verify the fields first.", 15))
    trust_ok = "trust statement" in lower and "not guaranteed" in lower and "authorised recruitment partner" in lower
    checks.append(_ratio_check("Trustworthiness", 1.0 if trust_ok else 0.35,
                               "Trust statement present" if trust_ok else "Trust statement incomplete",
                               "Add a trust statement with no-guarantee language and the authorised partner step.", 12))
    words = re.findall(r"\b[\w’'-]+\b", text)
    long_sentences = sum(1 for sentence in re.split(r"[.!?]+", text) if len(sentence.split()) > 35)
    readability = 1.0 if 60 <= len(words) <= 700 and long_sentences <= 2 else 0.6
    checks.append(_ratio_check("Readability", readability, f"{len(words)} words; {long_sentences} long sentences",
                               "Shorten long sentences and keep the post within the group's suggested length.", 8))
    cta_ok = WHATSAPP_LINK in text and WHATSAPP_NUMBER in text and "whatsapp" in lower
    checks.append(_ratio_check("Call-to-action strength", 1.0 if cta_ok else 0.25,
                               "WhatsApp number and link present" if cta_ok else "WhatsApp CTA incomplete",
                               f"Show both {WHATSAPP_NUMBER} and {WHATSAPP_LINK}.", 10))
    checks.append(_ratio_check("WhatsApp conversion potential", 1.0 if lower.count(WHATSAPP_LINK) <= 2 and "enquir" in lower else 0.5,
                               " enquiry-focused CTA", "Use one clear enquiry instruction focused on eligibility and guidance.", 8))
    allowed = bool(group.get("allowed", True))
    length_ok = len(text) <= int(group.get("max_length", 2000))
    suitability = 1.0 if allowed and length_ok else 0.2
    checks.append(_ratio_check("Group suitability", suitability,
                               f"Allowed={allowed}; length={len(text)} / max={group.get('max_length', 2000)}",
                               "Respect group rules and shorten the post to the suggested length.", 10))
    false_claims = re.findall(r"(?<!not )(?<!no )guaranteed|(?<!not )100%|limited slots|(?<!not )urgent|immediate departure|visa guaranteed|(?<!no )fees guaranteed", lower)
    compliance = 1.0 if not false_claims and (vacancy.verified or "not a job offer" in lower) else 0.3
    checks.append(_ratio_check("Vacancy compliance", compliance,
                               "No guarantee or false-urgency language detected" if not false_claims else f"Risk phrases: {', '.join(false_claims[:3])}",
                               "Remove guarantees, false urgency and claims that are not verified.", 12))
    raw_total = sum(check["score"] for check in checks)
    total = min(100, round(raw_total * 100 / sum(check["max"] for check in checks)))
    band = "High" if total >= 80 else "Usable" if total >= 60 else "Review" if total >= 40 else "Low"
    return {
        "score": total,
        "band": band,
        "checks": checks,
        "suggestions": [f"{check['name']}: {check['suggestion']}" for check in checks if check["suggestion"]],
        "note": "Score explains content quality only. It is not a prediction or guarantee of engagement or applications.",
    }

def generate_poster_svg(vacancy: Vacancy, layout: str = "Bold", strategy: str = "A") -> str:
    layout = layout if layout in POSTER_LAYOUTS else "Bold"
    headline = _clean(vacancy.title) if vacancy.verified and _clean(vacancy.title) else "GENERAL RECRUITMENT INFORMATION"
    category = _clean(vacancy.category) or "Overseas employment"
    destination = _clean(vacancy.destination) or "Destination to be verified"
    status = "VERIFIED VACANCY INFORMATION" if vacancy.verified else "NOT A JOB OFFER — ENQUIRE TO VERIFY"
    salary = _verified_value(vacancy.salary, vacancy.verified)
    eligibility = _verified_value(vacancy.eligibility, vacancy.verified)
    palette = {
        "Bold": ("#0b2545", "#ffffff", "#ffb703", "#dbeafe"),
        "Clean": ("#ffffff", "#102a43", "#0a6b2d", "#e8f3ff"),
        "Compact": ("#102a43", "#ffffff", "#46c2cb", "#f8f9fa"),
    }[layout]
    bg, ink, accent, panel = palette
    lines = [
        f"Category: {category}",
        f"Destination: {destination}",
        f"Salary: {salary}",
        f"Eligibility: {eligibility}",
    ]
    wrapped = []
    for line in lines:
        wrapped.extend(textwrap.wrap(line, width=34) or [line])
    wrapped = wrapped[:8]
    detail_markup = "".join(
        f'<text x="80" y="{470 + index * 58}" font-size="30" fill="{ink}">{html.escape(line)}</text>'
        for index, line in enumerate(wrapped)
    )
    title_size = 62 if len(headline) < 32 else 48
    title_y = 190 if layout != "Compact" else 160
    note_y = min(990, 500 + len(wrapped) * 58 + 40)
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="1080" height="1350" viewBox="0 0 1080 1350">
<rect width="1080" height="1350" fill="{bg}"/>
<rect x="40" y="40" width="1000" height="1270" rx="36" fill="{panel}"/>
<text x="80" y="110" font-size="34" font-weight="700" fill="{accent}">{BRAND.upper()}</text>
<text x="80" y="{title_y}" font-size="{title_size}" font-weight="800" fill="{ink}">{html.escape(headline)}</text>
<text x="80" y="{title_y + 70}" font-size="32" font-weight="700" fill="{accent}">{html.escape(status)}</text>
<rect x="70" y="400" width="940" height="{max(260, len(wrapped) * 58 + 80)}" rx="24" fill="{bg}" opacity="0.08"/>
{detail_markup}
<text x="80" y="{note_y}" font-size="26" fill="{ink}">Verify all terms through the authorised recruitment partner. Selection and visa approval are not guaranteed.</text>
<rect x="70" y="1110" width="940" height="150" rx="26" fill="{accent}"/>
<text x="110" y="1170" font-size="38" font-weight="800" fill="{bg if layout != 'Clean' else '#ffffff'}">WHATSAPP: {WHATSAPP_NUMBER}</text>
<text x="110" y="1225" font-size="30" fill="{bg if layout != 'Clean' else '#ffffff'}">{WHATSAPP_LINK}</text>
</svg>"""
    return svg

def generate_poster_html(svg: str) -> str:
    return f"""<!doctype html>
<html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{BRAND} recruitment poster</title></head>
<body style="margin:0;background:#222;display:flex;justify-content:center;">
<div style="width:min(100%,540px);">{svg}</div>
</body></html>"""

def save_poster(path: str, svg: str) -> None:
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(svg)

def save_content_history(con: sqlite3.Connection, records: list[dict[str, Any]]) -> list[int]:
    ids = []
    for record in records:
        campaign_id = record.get("campaign_id")
        group_id = record.get("group_id")
        strategy = _clean(record.get("strategy")) or "A"
        full_text = _clean(record.get("full_text"))
        if not full_text:
            continue
        row = con.execute("SELECT COUNT(*) FROM content_history WHERE campaign_id IS ? AND group_id IS ? AND strategy=?",
                          (campaign_id, group_id, strategy)).fetchone()
        version = int(row[0]) + 1
        quality = record.get("quality") or {}
        cursor = con.execute("""INSERT INTO content_history(campaign_id,group_id,strategy,version,headline,full_text,
            fingerprint,quality_score,quality_details,created_at,approval_status,reminder_at,notes)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (campaign_id, group_id, strategy, version, _clean(record.get("headline")), full_text,
             content_fingerprint(full_text), int(quality.get("score", 0) or 0), str(quality.get("checks", [])),
             datetime.now().strftime("%Y-%m-%d %H:%M"), _clean(record.get("approval_status")) or "Draft",
             _clean(record.get("reminder_at")), _clean(record.get("notes"))))
        ids.append(cursor.lastrowid)
    con.commit()
    return ids

def record_publication(con: sqlite3.Connection, history_id: int, status: str, notes: str = "") -> None:
    published_at = datetime.now().strftime("%Y-%m-%d %H:%M") if _clean(status).lower() == "published" else ""
    note = _clean(notes)
    con.execute("""UPDATE content_history SET publication_status=?,published_at=?,
        notes=CASE WHEN ?='' THEN notes ELSE ? END WHERE id=?""",
                (_clean(status) or "Not published", published_at, note, note, int(history_id)))
    con.commit()

def update_metrics(con: sqlite3.Connection, history_id: int, enquiries: int, applications: int, qualified_applications: int) -> None:
    safe_enquiries = max(0, int(enquiries))
    safe_applications = max(0, int(applications))
    safe_qualified = min(max(0, int(qualified_applications)), safe_applications)
    con.execute("""UPDATE content_history SET enquiries=?,applications=?,qualified_applications=? WHERE id=?""",
                (safe_enquiries, safe_applications, safe_qualified, int(history_id)))
    con.commit()

def recommendations(con: sqlite3.Connection, campaign_id: int | None = None) -> dict[str, Any]:
    params: tuple[Any, ...] = ()
    where = "WHERE published_at<>''"
    if campaign_id is not None:
        where += " AND campaign_id=?"
        params = (campaign_id,)
    rows = con.execute(f"""SELECT strategy,COUNT(*) AS published,SUM(enquiries),SUM(applications),SUM(qualified_applications)
        FROM content_history {where} GROUP BY strategy""", params).fetchall()
    eligible = [row for row in rows if row[1] >= 3 and (row[4] or 0) >= 1]
    if not eligible:
        return {"sufficient_data": False,
                "message": "Insufficient performance data. At least three published items with qualified applications are needed before naming a best approach.",
                "strategies": []}
    ranked = sorted(eligible, key=lambda row: (row[4] or 0, row[3] or 0, row[2] or 0), reverse=True)
    strategies = [{"strategy": row[0], "published": row[1], "enquiries": row[2] or 0,
                   "applications": row[3] or 0, "qualified_applications": row[4] or 0} for row in ranked]
    return {"sufficient_data": True,
            "message": f"Best evidence so far: strategy {ranked[0][0]} based on qualified applications after human review.",
            "strategies": strategies}

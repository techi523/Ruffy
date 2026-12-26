import csv
import sqlite3
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from datetime import datetime
import os
import sys
import math
import subprocess
from pathlib import Path
from facebook_import import QUALITY_USABLE, commit_import, mark_low_quality_skipped, migrate_schema, normalise_group_url, prepare_import, scan_file, sort_by_quality
from publishing import ASSET_POLICIES, PERMISSION_OPTIONS, bulk_apply_group_config, calculate_readiness, campaign_asset_paths, campaign_dict, copy_campaign_asset, get_group_config, migrate_publishing_schema, save_group_config
from content_engine import POSTER_LAYOUTS, STRATEGIES, WHATSAPP_LINK, Vacancy, assess_group, content_fingerprint, generate_all, generate_content, generate_poster_html, generate_poster_svg, migrate_content_schema, recommendations, record_publication, save_content_history, save_poster, score_content, update_metrics
import manual_publisher as mp
import one_click_campaign as oc
import autonomous_campaign as au

APP_DIR = Path.home() / "RuffyAgencyCampaignManager"
APP_DIR.mkdir(exist_ok=True)
ASSET_DIR = APP_DIR / "CampaignAssets"
ASSET_DIR.mkdir(exist_ok=True)
DB_PATH = APP_DIR / "ruffy_campaigns.sqlite3"


def safe_csv_cell(value):
    text = "" if value is None else str(value)
    return "'" + text if text.startswith(("=", "+", "-", "@", "\t", "\r")) else text


def safe_csv_rows(rows):
    return [tuple(safe_csv_cell(value) for value in row) for row in rows]

def desktop_directory() -> str:
    candidates = []
    one_drive = os.environ.get("OneDrive", "").strip()
    if one_drive:
        candidates.append(Path(one_drive) / "Desktop")
    candidates.append(Path.home() / "Desktop")
    for candidate in candidates:
        if candidate.is_dir():
            return str(candidate)
    return str(Path.home())


# Separate Brave profile: keeps Ruffy's Facebook session isolated from everyday browsing.
BRAVE_PROFILE_DIR = APP_DIR / "BraveAutomationProfile"

def find_brave_executable():
    candidates = []
    for env_name in ("PROGRAMFILES(X86)", "PROGRAMFILES", "LOCALAPPDATA"):
        base = os.environ.get(env_name)
        if base:
            candidates.append(Path(base) / "BraveSoftware" / "Brave-Browser" / "Application" / "brave.exe")
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None

def open_in_dedicated_brave(url):
    exe = find_brave_executable()
    if not exe:
        raise FileNotFoundError("Brave Browser was not found. Install Brave or check its Windows installation path.")
    BRAVE_PROFILE_DIR.mkdir(parents=True, exist_ok=True)
    # Never point this at the user's normal Brave profile. This is a dedicated Ruffy profile.
    subprocess.Popen([str(exe), f"--user-data-dir={BRAVE_PROFILE_DIR}", "--new-window", url],
                     close_fds=True)

SCHEMA = """
CREATE TABLE IF NOT EXISTS groups (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 name TEXT NOT NULL,
 url TEXT NOT NULL UNIQUE,
 permission TEXT NOT NULL DEFAULT 'Unverified',
 notes TEXT DEFAULT '',
 active INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS campaigns (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 title TEXT NOT NULL,
 message TEXT NOT NULL,
 created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS activity (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 group_id INTEGER NOT NULL,
 campaign_id INTEGER,
 status TEXT NOT NULL,
 updated_at TEXT NOT NULL,
 notes TEXT DEFAULT '',
 FOREIGN KEY(group_id) REFERENCES groups(id),
 FOREIGN KEY(campaign_id) REFERENCES campaigns(id)
);
"""

def connect():
    con = sqlite3.connect(DB_PATH)
    con.execute("PRAGMA foreign_keys=ON")
    con.executescript(SCHEMA)
    migrate_schema(con)
    migrate_publishing_schema(con)
    migrate_content_schema(con)
    mp.migrate_schema(con)
    oc.migrate_schema(con)
    au.migrate_schema(con)
    return con

class RuffyApp:
    def __init__(self, root):
        self.root = root
        root.title("Ruffy Agency | Facebook Group Campaign Manager")
        root.geometry("1040x720")
        root.minsize(850, 600)
        self.con = connect()
        self.current_campaign_id = None
        self.current_group_id = None
        self.current_scan = None
        self.current_prepared = []
        self.asset_status = tk.StringVar(value="Select a saved campaign to attach media.")
        self.generated_variants = []
        self.current_variant_index = None
        self.current_poster_svg = ""
        self.content_status = tk.StringVar(value="No content generated yet.")
        self.quality_status = tk.StringVar(value="Quality: —")
        self.recommendation_status = tk.StringVar(value="Recommendations need published results with qualified applications.")
        self.manual_campaign_id = None
        self.manual_original_text = ""
        self.manual_poster_path = ""
        self.manual_poster_photo = None
        self.manual_draft_timer = None
        self.manual_status = tk.StringVar(value="No manual campaign loaded. Drafts auto-save locally.")
        self.manual_enhance_status = tk.StringVar(value="Original content is preserved separately from enhancements.")
        self.oc_campaign_id = None
        self.oc_selected_group_ids = set()
        self.oc_poster_path = ""
        self.oc_poster_svg = ""
        self.oc_poster_photo = None
        self.oc_current_queue_id = None
        self.oc_status = tk.StringVar(value="Describe the campaign, then generate a post for review.")
        self.oc_summary = tk.StringVar(value="Groups selected: 0 | Excluded: 0")
        self.oc_execution_status = tk.StringVar(value="Not started.")
        self.au_run_id = None
        self.au_bool_vars = {}
        self.au_number_vars = {}
        self.au_text_vars = {}
        self.au_status = tk.StringVar(value="Autonomous mode is off by default.")
        self.au_validation = tk.StringVar(value="No autonomous content validated yet.")
        self.au_summary = tk.StringVar(value="No campaign run yet.")
        self.min_quality = tk.IntVar(value=QUALITY_USABLE)
        self.show_only_usable = tk.BooleanVar(value=True)
        self.build_ui()
        self.refresh_groups()
        self.refresh_campaigns()
        self.refresh_activity()
        self.refresh_import_history()
        self.refresh_group_config()
        self.refresh_content_groups()
        self.refresh_content_history()
        self.refresh_manual_campaigns()
        self.refresh_manual_groups()
        self.refresh_manual_posters()
        self.refresh_manual_history()
        self.load_manual_draft()
        self.refresh_one_click_campaigns()
        self.refresh_one_click_groups()
        self.refresh_one_click_queue()
        self.load_autonomous_settings()
        self.refresh_autonomous_status()

    def build_ui(self):
        header = ttk.Frame(self.root, padding=12)
        header.pack(fill="x")
        ttk.Label(header, text="RUFFY AGENCY", font=("Segoe UI", 17, "bold")).pack(anchor="w")
        ttk.Label(header, text="Facebook Group Campaign Manager • Local-only • No Facebook password stored",
                  foreground="#555").pack(anchor="w")
        self.tabs = ttk.Notebook(self.root)
        self.tabs.pack(fill="both", expand=True, padx=10, pady=8)

        self.group_tab = ttk.Frame(self.tabs, padding=10)
        self.import_tab = ttk.Frame(self.tabs, padding=10)
        self.campaign_tab = ttk.Frame(self.tabs, padding=10)
        self.one_click_tab = ttk.Frame(self.tabs, padding=10)
        self.autonomous_tab = ttk.Frame(self.tabs, padding=10)
        self.content_tab = ttk.Frame(self.tabs, padding=10)
        self.manual_tab = ttk.Frame(self.tabs, padding=10)
        self.publish_tab = ttk.Frame(self.tabs, padding=10)
        self.report_tab = ttk.Frame(self.tabs, padding=10)
        self.tabs.add(self.group_tab, text="Groups")
        self.tabs.add(self.import_tab, text="Facebook import")
        self.tabs.add(self.campaign_tab, text="Campaigns")
        self.tabs.add(self.one_click_tab, text="Create & execute")
        self.tabs.add(self.autonomous_tab, text="Autonomous")
        self.tabs.add(self.content_tab, text="Content engine")
        self.tabs.add(self.manual_tab, text="Manual publisher")
        self.tabs.add(self.publish_tab, text="Prepare & publish")
        self.tabs.add(self.report_tab, text="Activity log")
        self.build_group_tab()
        self.build_import_tab()
        self.build_campaign_tab()
        self.build_one_click_tab()
        self.build_autonomous_tab()
        self.build_content_tab()
        self.build_manual_publisher_tab()
        self.build_publish_tab()
        self.build_report_tab()

    def build_group_tab(self):
        bar = ttk.Frame(self.group_tab)
        bar.pack(fill="x", pady=(0,8))
        ttk.Button(bar, text="Add group", command=self.add_group).pack(side="left", padx=3)
        ttk.Button(bar, text="Import CSV", command=self.import_groups).pack(side="left", padx=3)
        ttk.Button(bar, text="Export CSV", command=self.export_groups).pack(side="left", padx=3)
        ttk.Button(bar, text="Refresh", command=self.refresh_groups).pack(side="left", padx=3)
        cols=("name","permission","url","source","notes")
        self.group_tree=ttk.Treeview(self.group_tab, columns=cols, show="headings", height=18)
        for c,w in [("name",190),("permission",125),("url",340),("source",120),("notes",180)]:
            self.group_tree.heading(c,text=c.title())
            self.group_tree.column(c,width=w,anchor="w")
        self.group_tree.pack(fill="both",expand=True)
        self.group_tree.bind("<<TreeviewSelect>>", self.on_group_select)
        bottom=ttk.Frame(self.group_tab)
        bottom.pack(fill="x",pady=8)
        ttk.Button(bottom,text="Open selected group",command=self.open_selected_group).pack(side="left",padx=3)
        ttk.Button(bottom,text="Edit permission / notes",command=self.edit_group).pack(side="left",padx=3)
        ttk.Button(bottom,text="Delete selected",command=self.delete_group).pack(side="left",padx=3)
        ttk.Label(self.group_tab,text="Add only groups you have joined. Confirm group rules and admin permission before advertising.",
                  foreground="#8a4b08").pack(anchor="w",pady=(5,0))

    def build_import_tab(self):
        ttk.Label(self.import_tab,text="Facebook export import",font=("Segoe UI",13,"bold")).pack(anchor="w")
        ttk.Label(self.import_tab,text="Select a Facebook ZIP, CSV, JSON, HTML or TXT export. Files are read in memory; nothing is extracted to disk or sent online. Review the preview before importing.",
                  wraplength=900).pack(anchor="w",pady=6)
        zip_frame=ttk.LabelFrame(self.import_tab,text="Add data as ZIP • ranked quality",padding=8)
        zip_frame.pack(fill="both",expand=True,pady=(4,8))
        ttk.Label(zip_frame,text="Upload a Facebook ZIP directly. Records are sorted by data completeness. Missing values are labelled unknown, never invented.",
                  wraplength=900).pack(anchor="w")
        zip_bar=ttk.Frame(zip_frame)
        zip_bar.pack(fill="x",pady=(6,6))
        ttk.Button(zip_bar,text="Choose ZIP file",command=self.choose_zip_file).pack(side="left",padx=3)
        ttk.Button(zip_bar,text="Sort by quality",command=self.refresh_quality_view).pack(side="left",padx=3)
        ttk.Label(zip_bar,text="Minimum score").pack(side="left",padx=(12,2))
        ttk.Spinbox(zip_bar,from_=0,to=100,width=5,textvariable=self.min_quality,command=self.refresh_quality_view).pack(side="left")
        ttk.Checkbutton(zip_bar,text="Only usable",variable=self.show_only_usable,command=self.refresh_quality_view).pack(side="left",padx=6)
        ttk.Button(zip_bar,text="Import high-quality only",command=self.import_high_quality_only).pack(side="left",padx=3)
        self.quality_status=tk.StringVar(value="No ZIP scanned yet.")
        ttk.Label(zip_frame,textvariable=self.quality_status,foreground="#555",wraplength=900).pack(anchor="w",pady=(0,4))
        cols=("rank","score","band","status","name","url","id","permission","reasons")
        self.quality_tree=ttk.Treeview(zip_frame,columns=cols,show="headings",height=7)
        for c,w in [("rank",55),("score",65),("band",75),("status",85),("name",180),("url",280),("id",100),("permission",110),("reasons",330)]:
            self.quality_tree.heading(c,text=c.title())
            self.quality_tree.column(c,width=w,anchor="w")
        self.quality_tree.pack(fill="both",expand=True,pady=4)
        for band,color in [("High","#0a6b2d"),("Usable","#1a5f8a"),("Review","#8a4b08"),("Low","#666666"),("Duplicate","#8a4b08"),("Invalid","#b00020"),("Skipped","#666666")]:
            self.quality_tree.tag_configure(band,foreground=color)
        ttk.Label(zip_frame,text="Score measures data completeness only. It does not measure recruitment suitability, membership count or engagement.",
                  foreground="#8a4b08").pack(anchor="w")
        bar=ttk.Frame(self.import_tab)
        bar.pack(fill="x",pady=(4,8))
        ttk.Button(bar,text="Choose other supported file and preview",command=self.choose_facebook_import).pack(side="left",padx=3)
        ttk.Button(bar,text="Refresh history",command=self.refresh_import_history).pack(side="left",padx=3)
        ttk.Button(bar,text="Export history CSV",command=self.export_import_history).pack(side="left",padx=3)
        self.import_status=tk.StringVar(value="No import scanned yet.")
        ttk.Label(self.import_tab,textvariable=self.import_status,foreground="#555",wraplength=900).pack(anchor="w",pady=(0,8))
        cols=("batch","when","source","imported","duplicates","invalid","skipped","unsupported","status")
        self.import_tree=ttk.Treeview(self.import_tab,columns=cols,show="headings",height=5)
        for c,w in [("batch",60),("when",140),("source",220),("imported",75),("duplicates",80),("invalid",70),("skipped",70),("unsupported",90),("status",100)]:
            self.import_tree.heading(c,text=c.title())
            self.import_tree.column(c,width=w,anchor="w")
        self.import_tree.pack(fill="x")
        ttk.Label(self.import_tab,text="Duplicates, invalid and skipped records remain in the import history for review.",
                  foreground="#8a4b08").pack(anchor="w",pady=(4,0))

    def build_campaign_tab(self):
        frm=ttk.Frame(self.campaign_tab)
        frm.pack(fill="both",expand=True)
        ttk.Label(frm,text="Campaign title").pack(anchor="w")
        self.c_title=ttk.Entry(frm)
        self.c_title.pack(fill="x",pady=(0,6))
        ttk.Label(frm,text="Recruitment advert / expression of interest").pack(anchor="w")
        self.c_message=tk.Text(frm,height=9,wrap="word")
        self.c_message.pack(fill="both",expand=True,pady=(0,6))
        default=("RUFFY AGENCY – OVERSEAS EMPLOYMENT EXPRESSION OF INTEREST\n\n"
                 "We are inviting enquiries from Kenyan adults interested in overseas employment opportunities "
                 "in housekeeping, cleaning, hospitality, kitchen assistance, warehouse work, factory work and general labour.\n\n"
                 "This is an expression of interest, not confirmation of a current vacancy or a job offer. "
                 "Any specific vacancy, employer, salary, benefits, fees and work-authorisation requirements must be verified "
                 "through the licensed recruitment partner before an application proceeds. Selection and visa approval are not guaranteed.\n\n"
                 "For an initial enquiry, contact Ruffy Agency on WhatsApp: https://wa.me/254788855407\n\n"
                 "Please do not send passport scans, ID numbers, bank details, passwords or OTPs in an initial enquiry.")
        self.c_message.insert("1.0",default)
        details=ttk.LabelFrame(frm,text="Campaign configuration",padding=8)
        details.pack(fill="x",pady=(0,6))
        self.c_country=tk.StringVar()
        self.c_category=tk.StringVar()
        self.c_vacancy=tk.StringVar()
        self.c_start=tk.StringVar()
        self.c_end=tk.StringVar()
        self.c_approved=tk.StringVar(value="No")
        self.c_status=tk.StringVar(value="Draft")
        fields=[("Country",self.c_country,16),("Category",self.c_category,18),("Vacancy ref",self.c_vacancy,16),
                ("Start YYYY-MM-DD",self.c_start,18),("End YYYY-MM-DD",self.c_end,18)]
        for index,(label,var,width) in enumerate(fields):
            ttk.Label(details,text=label).grid(row=0,column=index*2,sticky="w")
            ttk.Entry(details,textvariable=var,width=width).grid(row=0,column=index*2+1,sticky="w",padx=(2,8))
        ttk.Label(details,text="Approved").grid(row=1,column=0,sticky="w",pady=(6,0))
        ttk.Combobox(details,textvariable=self.c_approved,state="readonly",values=["No","Yes"],width=8).grid(row=1,column=1,sticky="w",pady=(6,0))
        ttk.Label(details,text="Status").grid(row=1,column=2,sticky="w",pady=(6,0))
        ttk.Combobox(details,textvariable=self.c_status,state="readonly",values=["Draft","Ready","Approved","Paused"],width=12).grid(row=1,column=3,sticky="w",pady=(6,0),padx=(2,8))
        ttk.Label(details,text="Approve content here before a group can become Ready.",foreground="#8a4b08").grid(row=1,column=4,columnspan=6,sticky="w",pady=(6,0))
        asset=ttk.LabelFrame(frm,text="Campaign media • poster or video",padding=8)
        asset.pack(fill="x",pady=(0,6))
        ttk.Label(asset,text="Save a campaign first, then attach media. Files are copied into the local campaign assets folder; nothing is uploaded automatically.",
                  wraplength=920).pack(anchor="w")
        asset_bar=ttk.Frame(asset)
        asset_bar.pack(fill="x",pady=(5,3))
        for text,command in [("Attach poster",lambda: self.attach_campaign_asset("poster")),
                             ("Attach video",lambda: self.attach_campaign_asset("video")),
                             ("Open poster",lambda: self.open_campaign_asset("poster")),
                             ("Open video",lambda: self.open_campaign_asset("video")),
                             ("Clear poster",lambda: self.clear_campaign_asset("poster")),
                             ("Clear video",lambda: self.clear_campaign_asset("video"))]:
            ttk.Button(asset_bar,text=text,command=command).pack(side="left",padx=2)
        ttk.Label(asset,textvariable=self.asset_status,foreground="#555",wraplength=920).pack(anchor="w")
        actions=ttk.Frame(frm)
        actions.pack(fill="x")
        ttk.Button(actions,text="Save campaign",command=self.save_campaign).pack(side="left",padx=3)
        ttk.Button(actions,text="Load selected",command=self.load_campaign).pack(side="left",padx=3)
        ttk.Button(actions,text="Delete selected",command=self.delete_campaign).pack(side="left",padx=3)
        self.c_list=ttk.Treeview(frm,columns=("title","created"),show="headings",height=4)
        self.c_list.heading("title",text="Saved campaign")
        self.c_list.heading("created",text="Created")
        self.c_list.column("title",width=600)
        self.c_list.column("created",width=180)
        self.c_list.pack(fill="x",pady=6)
        self.c_list.bind("<<TreeviewSelect>>", self.load_campaign)

    def build_one_click_tab(self):
        frm=ttk.Frame(self.one_click_tab)
        frm.pack(fill="both",expand=True)
        saved=ttk.LabelFrame(frm,text="One-click campaign",padding=8)
        saved.pack(fill="x",pady=(0,6))
        ttk.Label(saved,text="Saved campaign").grid(row=0,column=0,sticky="w")
        self.oc_campaign_choice=ttk.Combobox(saved,state="readonly",width=48)
        self.oc_campaign_choice.grid(row=0,column=1,sticky="w",padx=(4,8))
        ttk.Button(saved,text="Open selected",command=self.open_one_click_campaign).grid(row=0,column=2,padx=3)
        saved_bar=ttk.Frame(saved)
        saved_bar.grid(row=1,column=0,columnspan=3,sticky="w",pady=(6,0))
        for text,command in [("Generate post",self.generate_one_click_post),
                             ("Save draft",self.save_one_click_draft),
                             ("Approve copy",self.approve_one_click_content),
                             ("Copy approved",self.copy_one_click_text),
                             ("Preview",self.preview_one_click_campaign)]:
            ttk.Button(saved_bar,text=text,command=command).pack(side="left",padx=3)

        instruction=ttk.LabelFrame(frm,text="1. Campaign instruction",padding=8)
        instruction.pack(fill="x",pady=(0,6))
        ttk.Label(instruction,text="Describe the campaign in ordinary language. Label verified facts explicitly, for example: Verified salary: 1200 SAR. Unlabelled details are never presented as verified.",
                  wraplength=960,foreground="#555").pack(anchor="w")
        self.oc_instruction=tk.Text(instruction,height=5,wrap="word")
        self.oc_instruction.pack(fill="x",pady=(5,0))
        strategy_bar=ttk.Frame(instruction)
        strategy_bar.pack(fill="x",pady=(5,0))
        ttk.Label(strategy_bar,text="Content variation").pack(side="left",padx=(0,4))
        self.oc_strategy=ttk.Combobox(strategy_bar,state="readonly",width=32,
                                      values=[f"{key} | {label}" for key,label,_ in STRATEGIES])
        self.oc_strategy.current(0)
        self.oc_strategy.pack(side="left",padx=3)
        ttk.Label(strategy_bar,textvariable=self.oc_status,foreground="#555").pack(side="left",padx=8)

        content=ttk.LabelFrame(frm,text="2. Generated post and approved copy",padding=8)
        content.pack(fill="both",expand=True,pady=(0,6))
        generated=ttk.Frame(content)
        generated.pack(side="left",fill="both",expand=True,padx=(0,4))
        ttk.Label(generated,text="Generated post").pack(anchor="w")
        self.oc_generated=tk.Text(generated,height=9,wrap="word")
        self.oc_generated.pack(fill="both",expand=True)
        approved_frame=ttk.Frame(content)
        approved_frame.pack(side="left",fill="both",expand=True,padx=(4,0))
        ttk.Label(approved_frame,text="Approved copy — edit before execution").pack(anchor="w")
        self.oc_approved=tk.Text(approved_frame,height=9,wrap="word")
        self.oc_approved.pack(fill="both",expand=True)

        poster=ttk.LabelFrame(frm,text="Poster",padding=8)
        poster.pack(fill="x",pady=(0,6))
        poster_bar=ttk.Frame(poster)
        poster_bar.pack(fill="x")
        for text,command in [("Upload from Desktop",self.upload_one_click_poster),
                             ("Generate poster SVG",self.generate_one_click_poster),
                             ("Open poster",self.open_one_click_poster)]:
            ttk.Button(poster_bar,text=text,command=command).pack(side="left",padx=3)
        self.oc_poster_label=ttk.Label(poster,text="No poster attached.",foreground="#555")
        self.oc_poster_label.pack(anchor="w",pady=(5,0))

        targets=ttk.LabelFrame(frm,text="3. Group selection and rules",padding=8)
        targets.pack(fill="both",expand=True,pady=(0,6))
        config=ttk.Frame(targets)
        config.pack(fill="x",pady=(0,4))
        ttk.Label(config,text="Selection").pack(side="left",padx=(0,3))
        self.oc_selection_mode=ttk.Combobox(config,state="readonly",width=28,values=oc.SELECTION_MODES)
        self.oc_selection_mode.current(0)
        self.oc_selection_mode.pack(side="left",padx=3)
        ttk.Label(config,text="Max groups").pack(side="left",padx=(8,3))
        self.oc_max_groups=ttk.Spinbox(config,from_=0,to=500,width=7)
        self.oc_max_groups.delete(0,"end")
        self.oc_max_groups.insert(0,"0")
        self.oc_max_groups.pack(side="left",padx=3)
        ttk.Label(config,text="Spacing seconds").pack(side="left",padx=(8,3))
        self.oc_spacing=ttk.Spinbox(config,from_=0,to=3600,width=7)
        self.oc_spacing.delete(0,"end")
        self.oc_spacing.insert(0,"0")
        self.oc_spacing.pack(side="left",padx=3)
        self.oc_exclude_attempted=tk.BooleanVar(value=True)
        self.oc_exclude_prohibited=tk.BooleanVar(value=True)
        ttk.Checkbutton(config,text="Exclude attempted",variable=self.oc_exclude_attempted).pack(side="left",padx=5)
        ttk.Checkbutton(config,text="Exclude prohibited",variable=self.oc_exclude_prohibited).pack(side="left",padx=5)
        group_bar=ttk.Frame(targets)
        group_bar.pack(fill="x",pady=(2,4))
        for text,command in [("Toggle selected",self.toggle_one_click_group),
                             ("Select all eligible",self.select_all_one_click_groups),
                             ("Clear selection",self.clear_one_click_groups),
                             ("Refresh groups",self.refresh_one_click_groups),
                             ("Build queue",self.build_one_click_queue)]:
            ttk.Button(group_bar,text=text,command=command).pack(side="left",padx=3)
        self.oc_group_tree=ttk.Treeview(targets,columns=("selected","name","permission","relevance","status","reason"),show="headings",height=5)
        for column,heading,width in [("selected","Sel",45),("name","Group",250),("permission","Permission",115),
                                     ("relevance","Relevance",90),("status","Decision",110),("reason","Reason",320)]:
            self.oc_group_tree.heading(column,text=heading)
            self.oc_group_tree.column(column,width=width)
        self.oc_group_tree.pack(fill="both",expand=True)
        ttk.Label(targets,textvariable=self.oc_summary,foreground="#555",wraplength=960).pack(anchor="w",pady=(4,0))

        execution=ttk.LabelFrame(frm,text="4. Assisted execution dashboard",padding=8)
        execution.pack(fill="both",expand=True)
        exec_bar=ttk.Frame(execution)
        exec_bar.pack(fill="x")
        for text,command in [("Start campaign",self.start_one_click_campaign),
                             ("Pause",self.pause_one_click_campaign),
                             ("Resume",self.resume_one_click_campaign),
                             ("Stop",self.stop_one_click_campaign),
                             ("Skip current",self.skip_one_click_group),
                             ("Retry failed",self.retry_one_click_group),
                             ("Refresh queue",self.refresh_one_click_queue),
                             ("Generate report",self.generate_one_click_report),
                             ("View history",self.view_one_click_history)]:
            ttk.Button(exec_bar,text=text,command=command).pack(side="left",padx=2)
        ttk.Label(execution,textvariable=self.oc_execution_status,foreground="#8a4b08",wraplength=960).pack(anchor="w",pady=(4,0))
        self.oc_queue_tree=ttk.Treeview(execution,columns=("id","group","status","opened","confirmed","outcome","metrics"),show="headings",height=5)
        for column,heading,width in [("id","#",45),("group","Group",230),("status","Status",110),
                                     ("opened","Opened",150),("confirmed","Confirmed",150),
                                     ("outcome","Outcome",130),("metrics","Enq / Apps",100)]:
            self.oc_queue_tree.heading(column,text=heading)
            self.oc_queue_tree.column(column,width=width)
        self.oc_queue_tree.pack(fill="both",expand=True,pady=(4,0))
        result=ttk.Frame(execution)
        result.pack(fill="x",pady=(5,0))
        ttk.Label(result,text="Confirm result").pack(side="left",padx=(0,3))
        self.oc_outcome=ttk.Combobox(result,state="readonly",width=26,values=oc.OUTCOMES)
        self.oc_outcome.current(0)
        self.oc_outcome.pack(side="left",padx=3)
        ttk.Button(result,text="Record result",command=self.record_one_click_result).pack(side="left",padx=3)
        ttk.Label(result,text="Notes").pack(side="left",padx=(8,3))
        self.oc_result_notes=ttk.Entry(result,width=32)
        self.oc_result_notes.pack(side="left",padx=3)
        ttk.Label(result,text="Enquiries").pack(side="left",padx=(8,3))
        self.oc_enquiries=ttk.Spinbox(result,from_=0,to=100000,width=7)
        self.oc_enquiries.delete(0,"end")
        self.oc_enquiries.insert(0,"0")
        self.oc_enquiries.pack(side="left",padx=3)
        ttk.Label(result,text="Applications").pack(side="left",padx=(8,3))
        self.oc_applications=ttk.Spinbox(result,from_=0,to=100000,width=7)
        self.oc_applications.delete(0,"end")
        self.oc_applications.insert(0,"0")
        self.oc_applications.pack(side="left",padx=3)
        ttk.Label(result,text="Qualified").pack(side="left",padx=(8,3))
        self.oc_qualified=ttk.Spinbox(result,from_=0,to=100000,width=7)
        self.oc_qualified.delete(0,"end")
        self.oc_qualified.insert(0,"0")
        self.oc_qualified.pack(side="left",padx=3)
        self.oc_report=tk.Text(execution,height=4,wrap="word")
        self.oc_report.pack(fill="x",pady=(5,0))

    def build_autonomous_tab(self):
        frm=ttk.Frame(self.autonomous_tab)
        frm.pack(fill="both",expand=True)
        settings=ttk.LabelFrame(frm,text="AUTONOMOUS CAMPAIGN SETTINGS",padding=8)
        settings.pack(fill="x",pady=(0,6))
        toggles=ttk.Frame(settings)
        toggles.pack(fill="x")
        for index,key in enumerate(sorted(au.SETTINGS)):
            if key not in au.BOOLEAN_SETTINGS:
                continue
            var=tk.BooleanVar(value=False)
            self.au_bool_vars[key]=var
            ttk.Checkbutton(toggles,text=au.SETTINGS[key][1],variable=var).grid(
                row=index//3,column=index%3,sticky="w",padx=(0,10),pady=2)
        limits=ttk.Frame(settings)
        limits.pack(fill="x",pady=(6,0))
        limit_keys=[key for key in au.SETTINGS if key in au.NUMERIC_SETTINGS]
        for index,key in enumerate(limit_keys):
            var=tk.StringVar(value=au.SETTINGS[key][0])
            self.au_number_vars[key]=var
            ttk.Label(limits,text=au.SETTINGS[key][1]).grid(row=index,column=0,sticky="w",pady=2)
            ttk.Entry(limits,textvariable=var,width=12).grid(row=index,column=1,sticky="w",padx=(5,14),pady=2)
        text_keys=[key for key in au.SETTINGS if key not in au.BOOLEAN_SETTINGS and key not in au.NUMERIC_SETTINGS and key!="default_strategy"]
        for index,key in enumerate(text_keys):
            var=tk.StringVar(value=au.SETTINGS[key][0])
            self.au_text_vars[key]=var
            ttk.Label(limits,text=au.SETTINGS[key][1]).grid(row=index,column=2,sticky="w",pady=2)
            ttk.Entry(limits,textvariable=var,width=34).grid(row=index,column=3,sticky="w",padx=(5,0),pady=2)
        ttk.Button(limits,text="Save settings",command=self.save_autonomous_settings).grid(row=0,column=4,padx=(14,0))

        instruction=ttk.LabelFrame(frm,text="One instruction → autonomous campaign",padding=8)
        instruction.pack(fill="x",pady=(0,6))
        name_bar=ttk.Frame(instruction)
        name_bar.pack(fill="x")
        ttk.Label(name_bar,text="Campaign name").pack(side="left",padx=(0,4))
        self.au_name_var=tk.StringVar(value="")
        ttk.Entry(name_bar,textvariable=self.au_name_var,width=54).pack(side="left",padx=3)
        ttk.Label(name_bar,text="Variation").pack(side="left",padx=(12,4))
        self.au_strategy=ttk.Combobox(name_bar,state="readonly",width=28,
                                      values=[f"{key} | {label}" for key,label,_ in STRATEGIES])
        self.au_strategy.current(0)
        self.au_strategy.pack(side="left",padx=3)
        self.au_instruction=tk.Text(instruction,height=4,wrap="word")
        self.au_instruction.pack(fill="x",pady=(5,4))
        action_bar=ttk.Frame(instruction)
        action_bar.pack(fill="x")
        ttk.Button(action_bar,text="START AUTONOMOUS CAMPAIGN",command=self.start_autonomous_campaign).pack(side="left",padx=3)
        for text,command in [("Pause",self.pause_autonomous_campaign),
                             ("Resume",self.resume_autonomous_campaign),
                             ("Stop",self.stop_autonomous_campaign),
                             ("Refresh",self.refresh_autonomous_status),
                             ("Regenerate report",self.regenerate_autonomous_report)]:
            ttk.Button(action_bar,text=text,command=command).pack(side="left",padx=3)
        run_bar=ttk.Frame(instruction)
        run_bar.pack(fill="x",pady=(5,0))
        ttk.Label(run_bar,text="Run history").pack(side="left",padx=(0,4))
        self.au_run_choice=ttk.Combobox(run_bar,state="readonly",width=72)
        self.au_run_choice.pack(side="left",padx=3)
        ttk.Button(run_bar,text="Open selected",command=self.open_selected_autonomous_run).pack(side="left",padx=3)
        ttk.Label(instruction,textvariable=self.au_status,foreground="#8a4b08",wraplength=980).pack(anchor="w",pady=(5,0))

        details=ttk.Frame(frm)
        details.pack(fill="both",expand=True)
        validation=ttk.LabelFrame(details,text="Content validation and automatic approval",padding=8)
        validation.pack(side="left",fill="both",expand=True,padx=(0,4))
        ttk.Label(validation,textvariable=self.au_validation,foreground="#555",wraplength=460).pack(anchor="w")
        self.au_validation_tree=ttk.Treeview(validation,columns=("check","result","detail"),show="headings",height=5)
        for column,heading,width in [("check","Check",150),("result","Result",95),("detail","Evidence",250)]:
            self.au_validation_tree.heading(column,text=heading)
            self.au_validation_tree.column(column,width=width)
        self.au_validation_tree.pack(fill="both",expand=True,pady=(4,0))
        destinations=ttk.LabelFrame(details,text="Destination audit",padding=8)
        destinations.pack(side="left",fill="both",expand=True,padx=(4,0))
        ttk.Label(destinations,textvariable=self.au_summary,foreground="#555",wraplength=460).pack(anchor="w")
        self.au_destination_tree=ttk.Treeview(destinations,columns=("id","group","status","method","attempts","reason"),show="headings",height=5)
        for column,heading,width in [("id","#",40),("group","Group",145),("status","Status",125),
                                     ("method","Method",130),("attempts","Tries",50),("reason","Reason",230)]:
            self.au_destination_tree.heading(column,text=heading)
            self.au_destination_tree.column(column,width=width)
        self.au_destination_tree.pack(fill="both",expand=True,pady=(4,0))
        report=ttk.LabelFrame(frm,text="Autonomous report",padding=8)
        report.pack(fill="x",pady=(6,0))
        self.au_report=tk.Text(report,height=5,wrap="word")
        self.au_report.pack(fill="x")

    def au_text(self,widget):
        return widget.get("1.0","end").strip()

    def au_set_text(self,widget,text):
        widget.delete("1.0","end")
        widget.insert("1.0",text or "")

    def au_strategy_key(self):
        return self.au_strategy.get().split("|",1)[0].strip() or "A"

    def load_autonomous_settings(self):
        settings=au.get_settings(self.con)
        for key,var in self.au_bool_vars.items():
            var.set(settings.get(key,"0") in ("1","true","yes","on"))
        for key,var in self.au_number_vars.items():
            var.set(settings.get(key,"0"))
        for key,var in self.au_text_vars.items():
            var.set(settings.get(key,""))
        api="Meta API configured" if au.publisher_available() else "No official Meta API credentials found"
        self.au_status.set(f"Autonomous mode: {'on' if settings.get('autonomous_mode')=='1' else 'off'} | {api} | assisted publication always remains human.")

    def save_autonomous_settings(self,silent=False):
        values={}
        for key,var in self.au_bool_vars.items():
            values[key]=1 if var.get() else 0
        for key,var in self.au_number_vars.items():
            values[key]=var.get()
        for key,var in self.au_text_vars.items():
            values[key]=var.get()
        values["default_strategy"]=self.au_strategy_key()
        au.save_settings(self.con,values)
        self.load_autonomous_settings()
        if not silent:
            messagebox.showinfo("Autonomous settings","AUTONOMOUS CAMPAIGN SETTINGS saved.")

    def start_autonomous_campaign(self):
        self.save_autonomous_settings(True)
        try:
            result=au.start_run(self.con,self.au_text(self.au_instruction),
                                self.au_name_var.get().strip(),self.au_strategy_key())
        except (ValueError,PermissionError) as e:
            messagebox.showwarning("Autonomous campaign not started",str(e)); return
        except Exception as e:
            messagebox.showerror("Autonomous campaign failed",str(e)); return
        self.au_run_id=result["run_id"]
        self.refresh_autonomous_status()
        if result["status"] in ("APPROVED","Completed","Awaiting assisted publication"):
            messagebox.showinfo("Autonomous campaign",f"Run #{result['run_id']} finished: {result['status']}. Confirmed publications: {result['published']}.")
        else:
            messagebox.showwarning("Autonomous campaign held",f"Run #{result['run_id']} status: {result['status']}. No publication was submitted.")

    def open_selected_autonomous_run(self):
        value=self.au_run_choice.get()
        if value and value.split("|",1)[0].strip().isdigit():
            self.au_run_id=int(value.split("|",1)[0].strip())
        self.refresh_autonomous_status()

    def _autonomous_run_id(self):
        if self.au_run_id:
            return int(self.au_run_id)
        value=self.au_run_choice.get()
        if value and value.split("|",1)[0].strip().isdigit():
            return int(value.split("|",1)[0].strip())
        return None

    def pause_autonomous_campaign(self):
        run_id=self._autonomous_run_id()
        if not run_id:
            messagebox.showinfo("No run","Select or start an autonomous run first."); return
        au.set_run_status(self.con,run_id,"Paused")
        run=au.get_run(self.con,run_id)
        if run and run.get("one_click_campaign_id"):
            oc.set_status(self.con,int(run["one_click_campaign_id"]),"Paused")
        self.refresh_autonomous_status()

    def resume_autonomous_campaign(self):
        run_id=self._autonomous_run_id()
        if not run_id:
            messagebox.showinfo("No run","Select or start an autonomous run first."); return
        try:
            result=au.resume_run(self.con,run_id)
        except (ValueError,PermissionError) as e:
            messagebox.showwarning("Cannot resume",str(e)); return
        self.au_run_id=run_id
        self.refresh_autonomous_status()
        messagebox.showinfo("Autonomous run resumed",f"Run #{run_id}: {result['status']}. Confirmed publications: {result['published']}.")

    def stop_autonomous_campaign(self):
        run_id=self._autonomous_run_id()
        if not run_id:
            messagebox.showinfo("No run","Select or start an autonomous run first."); return
        au.set_run_status(self.con,run_id,"Stopped")
        run=au.get_run(self.con,run_id)
        if run and run.get("one_click_campaign_id"):
            oc.set_status(self.con,int(run["one_click_campaign_id"]),"Stopped")
        self.refresh_autonomous_status()

    def regenerate_autonomous_report(self):
        run_id=self._autonomous_run_id()
        if not run_id:
            messagebox.showinfo("No run","Select or start an autonomous run first."); return
        au.build_report(self.con,run_id)
        self.refresh_autonomous_status()

    def refresh_autonomous_status(self):
        runs=au.list_runs(self.con)
        values=[f"{row[0]} | {row[1]} | {row[2]}" for row in runs]
        selected=self.au_run_choice.get() if hasattr(self,"au_run_choice") else ""
        self.au_run_choice["values"]=values
        current=self._autonomous_run_id()
        current_value=f"{current} | " if current else ""
        match=next((value for value in values if value.startswith(current_value)),"")
        if match:
            self.au_run_choice.set(match)
        elif values:
            self.au_run_choice.current(0)
        else:
            self.au_run_choice.set("")
        run_id=current or (int(values[0].split("|",1)[0]) if values else None)
        if not run_id:
            self.au_status.set("No autonomous run yet. Enable AUTONOMOUS CAMPAIGN SETTINGS, then start one instruction.")
            self.au_validation.set("No validation record yet.")
            self.au_summary.set("No destination results yet.")
            self.au_set_text(self.au_report,"")
            for tree in (self.au_validation_tree,self.au_destination_tree):
                for item in tree.get_children():
                    tree.delete(item)
            return
        run=au.get_run(self.con,run_id)
        if not run:
            return
        self.au_run_id=run_id
        summary=au.run_summary(self.con,run_id)
        self.au_status.set(f"Run #{run_id} | {run['status']} | validation {run['validation_status']} | published {summary['published']} | pending assisted {summary['pending']} | failed {summary['failed']}")
        self.au_validation.set(f"Validation: {run['validation_status']} | strategy {run['strategy']} | fingerprint {run['fingerprint'][:12]}")
        self.au_summary.set(f"Destinations {summary['destinations']} | official {summary['authorized']} | assisted {summary['assisted']} | rejected {summary['rejected']}")
        for tree in (self.au_validation_tree,self.au_destination_tree):
            for item in tree.get_children():
                tree.delete(item)
        for item in run["validation_details"]:
            self.au_validation_tree.insert("","end",values=(item["check"],item["result"],item["detail"]))
        for row in au.result_rows(self.con,run_id):
            self.au_destination_tree.insert("","end",iid=str(row["id"]),values=(
                row["group_id"],row["name"],row["status"],row["method"],row["attempts"],row["reason"]))
        report_path=Path(run["report_path"]) if run["report_path"] else None
        if report_path and report_path.is_file():
            self.au_set_text(self.au_report,report_path.read_text(encoding="utf-8",errors="ignore")[:12000])
        else:
            self.au_set_text(self.au_report,"No report saved for this run yet.")

    def oc_text(self,widget):
        return widget.get("1.0","end").strip()

    def oc_set_text(self,widget,text):
        widget.delete("1.0","end")
        widget.insert("1.0",text or "")

    def oc_strategy_key(self):
        return self.oc_strategy.get().split("|",1)[0].strip() or "A"

    def oc_selection_config(self):
        def number(widget):
            try:
                return max(0,int(str(widget.get()).strip() or 0))
            except ValueError:
                return 0
        return self.oc_selected_group_ids, self.oc_selection_mode.get(), number(self.oc_max_groups), number(self.oc_spacing), bool(self.oc_exclude_attempted.get()), bool(self.oc_exclude_prohibited.get())

    def refresh_one_click_campaigns(self):
        selected=self.oc_campaign_choice.get()
        self.oc_campaign_choice["values"]=[f"{row[0]} | {row[1]} | {row[2]}" for row in oc.list_campaigns(self.con)]
        if selected in self.oc_campaign_choice["values"]:
            self.oc_campaign_choice.set(selected)
        elif self.oc_campaign_choice["values"]:
            self.oc_campaign_choice.current(0)
        else:
            self.oc_campaign_choice.set("")

    def refresh_one_click_groups(self):
        ids,mode,max_groups,_,exclude_attempted,exclude_prohibited=self.oc_selection_config()
        evaluated=oc.evaluate_groups(self.con,ids,mode,exclude_attempted,exclude_prohibited,self.oc_campaign_id,max_groups)
        for item in self.oc_group_tree.get_children():
            self.oc_group_tree.delete(item)
        for item in evaluated["chosen"]:
            group=item["group"]
            self.oc_group_tree.insert("", "end", iid=str(group["id"]), values=(
                "✓" if group["id"] in ids else "", group["name"], item["permission"],
                item["relevance"], item["status"], item["reason"]))
        for item in evaluated["excluded"]:
            group_id=item["group_id"]
            self.oc_group_tree.insert("", "end", iid=f"x{group_id}", values=(
                "", item["name"], item.get("permission",""), "—", "Excluded", item["reason"]))
        reasons="; ".join(f"{row['name']}: {row['reason']}" for row in evaluated["excluded"][:4])
        self.oc_summary.set(f"Eligible: {evaluated['eligible']} | Selected: {len(evaluated['chosen'])} | Excluded: {len(evaluated['excluded'])} | Needs review: {evaluated['needs_review']}" + (f" | {reasons}" if reasons else ""))

    def toggle_one_click_group(self):
        selection=self.oc_group_tree.selection()
        if not selection:
            messagebox.showinfo("Group selection","Select a group row first."); return
        item=str(selection[0]).lstrip("x")
        if not item.isdigit():
            return
        group_id=int(item)
        if group_id in self.oc_selected_group_ids:
            self.oc_selected_group_ids.remove(group_id)
        else:
            self.oc_selected_group_ids.add(group_id)
        self.refresh_one_click_groups()

    def select_all_one_click_groups(self):
        self.oc_selected_group_ids={int(child.lstrip("x")) for child in self.oc_group_tree.get_children() if child.lstrip("x").isdigit()}
        self.refresh_one_click_groups()

    def clear_one_click_groups(self):
        self.oc_selected_group_ids.clear()
        self.refresh_one_click_groups()

    def generate_one_click_post(self):
        try:
            result=oc.generate_from_instruction(self.oc_text(self.oc_instruction),self.oc_strategy_key())
        except ValueError as e:
            messagebox.showwarning("Instruction needs detail",str(e)); return
        self.oc_set_text(self.oc_generated,result["content"]["full_text"])
        if not self.oc_text(self.oc_approved):
            self.oc_set_text(self.oc_approved,result["content"]["full_text"])
        self.oc_poster_svg=result["poster_svg"]
        self.oc_status.set(f"Generated {result['content']['strategy_label']}. Review and edit the approved copy before approval.")
        self.refresh_one_click_groups()

    def save_one_click_draft(self,confirm_overwrite=False):
        try:
            instruction=self.oc_text(self.oc_instruction)
            generated=self.oc_text(self.oc_generated)
            approved=self.oc_text(self.oc_approved)
            if not generated and not approved:
                messagebox.showinfo("Nothing to save","Generate or paste campaign content first."); return
            if self.oc_campaign_id is None:
                self.oc_campaign_id=oc.create_campaign(self.con,self.oc_title(),instruction,generated,approved,self.oc_poster_path,"Draft",self.oc_strategy_key())
            else:
                ids,mode,max_groups,spacing,exclude_attempted,exclude_prohibited=self.oc_selection_config()
                oc.save_campaign(self.con,self.oc_campaign_id,self.oc_title(),generated,approved,self.oc_poster_path,
                                 self.oc_current_status(),self.oc_strategy_key(),mode,list(ids),max_groups,spacing,
                                 exclude_attempted,exclude_prohibited,confirm_overwrite)
            self.refresh_one_click_campaigns()
            self.refresh_one_click_groups()
            self.oc_status.set(f"Draft saved. Original instruction is preserved; approved copy is stored separately.")
        except PermissionError as e:
            if messagebox.askyesno("Overwrite approved content",f"{e}\n\nOverwrite the previously approved copy?"):
                self.save_one_click_draft(True)
        except Exception as e:
            messagebox.showerror("Draft not saved",str(e))

    def oc_title(self):
        first=self.oc_text(self.oc_generated).splitlines()
        return first[0][:80] if first else "One-click campaign"

    def oc_current_status(self):
        if not self.oc_campaign_id:
            return "Draft"
        row=oc.get_campaign(self.con,self.oc_campaign_id)
        return row["status"] if row else "Draft"

    def open_one_click_campaign(self):
        value=self.oc_campaign_choice.get()
        if not value:
            messagebox.showinfo("No campaign","Save a one-click campaign first."); return
        try:
            campaign_id=int(value.split("|",1)[0])
        except ValueError:
            return
        row=oc.get_campaign(self.con,campaign_id)
        if not row:
            messagebox.showerror("Not found","The selected campaign could not be opened."); return
        self.oc_campaign_id=campaign_id
        self.oc_set_text(self.oc_instruction,row["instruction"])
        self.oc_set_text(self.oc_generated,row["generated_content"])
        self.oc_set_text(self.oc_approved,row["approved_content"])
        self.oc_selected_group_ids=set(row.get("selected_group_ids",[]))
        self.oc_poster_path=row.get("poster_path","") or ""
        self.oc_strategy.set(row.get("strategy","A"))
        self.oc_selection_mode.set(row.get("selection_mode",oc.SELECTION_MODES[0]))
        self.oc_max_groups.delete(0,"end"); self.oc_max_groups.insert(0,str(row.get("max_groups",0) or 0))
        self.oc_spacing.delete(0,"end"); self.oc_spacing.insert(0,str(row.get("spacing_seconds",0) or 0))
        self.oc_exclude_attempted.set(bool(int(row.get("exclude_attempted",1) or 0)))
        self.oc_exclude_prohibited.set(bool(int(row.get("exclude_prohibited",1) or 0)))
        self.oc_current_queue_id=None
        self.oc_status.set(f"Opened '{row['name']}'. Original instruction preserved.")
        self.refresh_one_click_poster_display()
        self.refresh_one_click_groups()
        self.refresh_one_click_queue()

    def approve_one_click_content(self):
        approved=self.oc_text(self.oc_approved)
        if len(approved)<20:
            messagebox.showwarning("No approved content","Generate or paste a post before approving it."); return
        if not messagebox.askyesno("Approve this copy","Approve the current edited copy for assisted publishing?"):
            return
        self.save_one_click_draft()
        if self.oc_campaign_id is None:
            return
        oc.set_status(self.con,self.oc_campaign_id,"Approved")
        self.oc_status.set("Approved copy saved. Execution still requires human confirmation for every group.")
        self.refresh_one_click_campaigns()

    def copy_one_click_text(self):
        text=self.oc_text(self.oc_approved)
        if not text:
            messagebox.showinfo("Nothing to copy","There is no approved copy to copy."); return
        self.root.clipboard_clear()
        self.root.clipboard_append(text)
        self.oc_status.set("Approved copy copied to clipboard.")

    def upload_one_click_poster(self):
        if self.oc_campaign_id is None:
            self.save_one_click_draft()
        if self.oc_campaign_id is None:
            return
        path=filedialog.askopenfilename(title="Choose poster from your Desktop",initialdir=desktop_directory(),filetypes=[
            ("PNG image","*.png"),("JPEG image","*.jpg"),("JPEG image","*.jpeg"),("GIF image","*.gif"),
            ("BMP image","*.bmp"),("WebP image","*.webp"),("All files","*.*")])
        if not path:
            return
        try:
            self.oc_poster_path=mp.copy_poster(path,APP_DIR,self.oc_campaign_id)
            self.save_one_click_draft()
            self.refresh_one_click_poster_display()
            self.oc_status.set("Poster copied into local campaign assets.")
        except Exception as e:
            messagebox.showerror("Poster not uploaded",str(e))

    def generate_one_click_poster(self):
        if not self.oc_poster_svg:
            try:
                result=oc.generate_from_instruction(self.oc_text(self.oc_instruction),self.oc_strategy_key())
            except ValueError as e:
                messagebox.showwarning("Instruction needs detail",str(e)); return
            self.oc_poster_svg=result["poster_svg"]
        if self.oc_campaign_id is None:
            self.save_one_click_draft()
        if self.oc_campaign_id is None:
            return
        folder=ASSET_DIR/"one_click"
        folder.mkdir(parents=True,exist_ok=True)
        target=folder/f"campaign_{self.oc_campaign_id}.svg"
        target.write_text(self.oc_poster_svg,encoding="utf-8")
        self.oc_poster_path=f"one_click/{target.name}"
        self.save_one_click_draft()
        self.refresh_one_click_poster_display()
        self.oc_status.set("Verified-only poster SVG generated locally.")

    def refresh_one_click_poster_display(self):
        path=mp.poster_full_path(APP_DIR,self.oc_poster_path) if self.oc_poster_path and self.oc_poster_path.lower().endswith((".png",".jpg",".jpeg",".gif",".bmp",".webp")) else None
        if not path and self.oc_poster_path:
            candidate=ASSET_DIR/self.oc_poster_path
            path=candidate if candidate.is_file() else None
        self.oc_poster_label.config(text=f"Poster: {path.name}" if path else "No poster attached.")

    def open_one_click_poster(self):
        path=mp.poster_full_path(APP_DIR,self.oc_poster_path) if self.oc_poster_path and self.oc_poster_path.lower().endswith((".png",".jpg",".jpeg",".gif",".bmp",".webp")) else None
        if not path and self.oc_poster_path:
            candidate=ASSET_DIR/self.oc_poster_path
            path=candidate if candidate.is_file() else None
        if not path:
            messagebox.showinfo("No poster","Attach or generate a poster first."); return
        self.open_media_file(path)

    def preview_one_click_campaign(self):
        approved=self.oc_text(self.oc_approved)
        if not approved:
            messagebox.showinfo("Nothing to preview","Generate or paste campaign content first."); return
        poster="Attached" if self.oc_poster_label.cget("text").startswith("Poster:") else "None"
        messagebox.showinfo("Campaign preview",f"Approved copy:\n\n{approved}\n\nPoster: {poster}\n\nNo publication is submitted by this preview.")

    def build_one_click_queue(self):
        self.save_one_click_draft()
        if self.oc_campaign_id is None:
            return
        try:
            result=oc.build_queue(self.con,self.oc_campaign_id)
            self.oc_status.set(f"Queue built: {result['selected']} selected, {result['excluded']} excluded, {result['needs_review']} need review.")
        except Exception as e:
            messagebox.showerror("Queue not built",str(e)); return
        self.refresh_one_click_queue()
        self.refresh_one_click_groups()

    def refresh_one_click_queue(self):
        for item in self.oc_queue_tree.get_children():
            self.oc_queue_tree.delete(item)
        if self.oc_campaign_id is None:
            self.oc_execution_status.set("No one-click campaign loaded.")
            return
        rows=oc.queue_rows(self.con,self.oc_campaign_id)
        for row in rows:
            self.oc_queue_tree.insert("", "end", iid=str(row["id"]), values=(
                row["id"],row["name"],row["status"],row["opened_at"] or "—",
                row["confirmed_at"] or "—",row["outcome"] or "—",
                f"{row['enquiries']} / {row['applications']}"))
        summary=oc.queue_summary(self.con,self.oc_campaign_id)
        campaign=oc.get_campaign(self.con,self.oc_campaign_id)
        self.oc_execution_status.set(
            f"Status {campaign['status'] if campaign else 'Draft'} | Eligible {summary['eligible']} | Queue {summary['queued']} | "
            f"Opened {summary['opened']} | Published {summary['published']} | Skipped {summary['skipped']} | "
            f"Failed {summary['failed']} | Review {summary['review']} | Remaining {summary['remaining']}")

    def start_one_click_campaign(self):
        if self.oc_campaign_id is None:
            messagebox.showinfo("No campaign","Save a one-click campaign first."); return
        campaign=oc.get_campaign(self.con,self.oc_campaign_id)
        if not campaign or not campaign.get("approved_content"):
            messagebox.showwarning("Approval required","Generate, edit and approve the post before starting."); return
        if not oc.queue_rows(self.con,self.oc_campaign_id):
            self.build_one_click_queue()
        if not oc.next_queue_item(self.con,self.oc_campaign_id):
            messagebox.showinfo("Empty queue","No eligible groups are available for this campaign."); return
        oc.set_status(self.con,self.oc_campaign_id,"Running")
        self.oc_status.set("Campaign started. Each group requires your manual review and confirmation.")
        self.refresh_one_click_queue()
        self.one_click_execute_current()

    def one_click_execute_current(self):
        if self.oc_campaign_id is None:
            return
        campaign=oc.get_campaign(self.con,self.oc_campaign_id)
        if not campaign or campaign["status"]!="Running":
            self.refresh_one_click_queue(); return
        if not campaign.get("approved_content"):
            oc.set_status(self.con,self.oc_campaign_id,"Paused")
            self.oc_execution_status.set("Approval required before any destination is opened.")
            self.refresh_one_click_queue()
            return
        item=oc.next_queue_item(self.con,self.oc_campaign_id)
        if not item:
            oc.set_status(self.con,self.oc_campaign_id,"Completed")
            self.oc_execution_status.set("Campaign complete. Generate a report for the final record.")
            self.refresh_one_click_queue()
            return
        try:
            url=normalise_group_url(item["url"])
            if not url:
                raise ValueError(f"Invalid group URL for {item['name']}.")
            open_in_dedicated_brave(url.canonical_url)
            oc.mark_opened(self.con,item["id"])
            text=campaign["approved_content"]
            self.root.clipboard_clear()
            self.root.clipboard_append(text)
            poster=mp.poster_full_path(APP_DIR,self.oc_poster_path) if self.oc_poster_path and self.oc_poster_path.lower().endswith((".png",".jpg",".jpeg",".gif",".bmp",".webp")) else None
            if not poster and self.oc_poster_path:
                candidate=ASSET_DIR/self.oc_poster_path
                poster=candidate if candidate.is_file() else None
            if poster:
                self.open_media_file(poster)
            self.oc_current_queue_id=item["id"]
            self.oc_execution_status.set(f"Opened {item['name']}. Review the post and publish manually in Brave, then record the result.")
        except Exception as e:
            try:
                oc.record_result(self.con,item["id"],"Failed",f"Preparation failed: {e}")
            except Exception:
                pass
            self.oc_current_queue_id=item["id"]
            self.oc_execution_status.set(f"Preparation failed for {item['name']}: {e}")
        self.refresh_one_click_queue()

    def pause_one_click_campaign(self):
        if self.oc_campaign_id is None:
            return
        oc.set_status(self.con,self.oc_campaign_id,"Paused")
        self.oc_execution_status.set("Campaign paused. No further group will open until resumed.")
        self.refresh_one_click_queue()

    def resume_one_click_campaign(self):
        if self.oc_campaign_id is None:
            return
        campaign=oc.get_campaign(self.con,self.oc_campaign_id)
        if not campaign or not campaign.get("approved_content"):
            messagebox.showwarning("Approval required","Edit and approve the post before resuming execution.")
            return
        oc.set_status(self.con,self.oc_campaign_id,"Running")
        self.oc_execution_status.set("Campaign resumed.")
        self.refresh_one_click_queue()
        self.one_click_execute_current()

    def stop_one_click_campaign(self):
        if self.oc_campaign_id is None:
            return
        oc.set_status(self.con,self.oc_campaign_id,"Stopped")
        self.oc_current_queue_id=None
        self.oc_execution_status.set("Campaign stopped. Confirm any already-opened group manually before restarting.")
        self.refresh_one_click_queue()

    def record_one_click_result(self):
        if self.oc_current_queue_id is None:
            messagebox.showinfo("No open group","Start the campaign or open a queued group first."); return
        try:
            enquiries=int(self.oc_enquiries.get() or 0)
            applications=int(self.oc_applications.get() or 0)
            qualified=int(self.oc_qualified.get() or 0)
            oc.record_result(self.con,self.oc_current_queue_id,self.oc_outcome.get(),self.oc_result_notes.get(),enquiries,applications,qualified)
        except Exception as e:
            messagebox.showerror("Result not recorded",str(e)); return
        self.oc_current_queue_id=None
        self.oc_result_notes.delete(0,"end")
        self.refresh_one_click_queue()
        campaign=oc.get_campaign(self.con,self.oc_campaign_id)
        if campaign and campaign["status"]=="Running":
            ids,mode,max_groups,spacing,_,_=self.oc_selection_config()
            self.root.after(max(0,spacing)*1000,self.one_click_execute_current)

    def skip_one_click_group(self):
        if self.oc_current_queue_id is None:
            item=oc.next_queue_item(self.con,self.oc_campaign_id) if self.oc_campaign_id else None
            if not item:
                messagebox.showinfo("No group","There is no current queued group."); return
            self.oc_current_queue_id=item["id"]
        oc.record_result(self.con,self.oc_current_queue_id,"Skipped","Skipped by administrator")
        self.oc_current_queue_id=None
        self.refresh_one_click_queue()
        campaign=oc.get_campaign(self.con,self.oc_campaign_id)
        if campaign and campaign["status"]=="Running":
            self.one_click_execute_current()

    def retry_one_click_group(self):
        if self.oc_campaign_id is None:
            return
        selection=self.oc_queue_tree.selection()
        failed=[row for row in oc.queue_rows(self.con,self.oc_campaign_id) if row["status"]=="Failed" or row["outcome"]=="Failed"]
        if not failed:
            messagebox.showinfo("No failures","There are no failed groups to retry."); return
        target=None
        if selection:
            selected_id=int(selection[0])
            target=next((row for row in failed if row["id"]==selected_id),None)
        target=target or failed[0]
        oc.retry_failed(self.con,target["id"])
        self.refresh_one_click_queue()
        campaign=oc.get_campaign(self.con,self.oc_campaign_id)
        if campaign and campaign["status"]=="Running":
            self.one_click_execute_current()

    def generate_one_click_report(self):
        if self.oc_campaign_id is None:
            messagebox.showinfo("No campaign","Save or open a one-click campaign first."); return
        self.oc_set_text(self.oc_report,oc.build_report(self.con,self.oc_campaign_id))
        self.oc_status.set("Report generated from recorded data only.")

    def view_one_click_history(self):
        self.refresh_activity()
        self.tabs.select(self.report_tab)

    def build_content_tab(self):
        outer=ttk.Frame(self.content_tab)
        outer.pack(fill="both",expand=True)
        ttk.Label(outer,text="High-traction recruitment content engine",font=("Segoe UI",13,"bold")).pack(anchor="w")
        ttk.Label(outer,text="Verified fields only. No invented vacancies, employers, salaries, benefits, deadlines or guarantees. Journey: Facebook post → WhatsApp enquiry → screening → consent → human review → authorised partner.",
                  wraplength=920).pack(anchor="w",pady=(3,6))
        details=ttk.LabelFrame(outer,text="Verified vacancy details",padding=8)
        details.pack(fill="x")
        self.v_title=tk.StringVar(); self.v_category=tk.StringVar(); self.v_destination=tk.StringVar()
        self.v_verified=tk.BooleanVar(value=False); self.v_salary=tk.StringVar(); self.v_benefits=tk.StringVar()
        self.v_eligibility=tk.StringVar(); self.v_employer=tk.StringVar(); self.v_deadline=tk.StringVar()
        self.v_source=tk.StringVar(); self.v_notes=tk.StringVar()
        fields=[("Title",self.v_title,22),("Category",self.v_category,20),("Destination",self.v_destination,18),
                ("Salary",self.v_salary,18),("Benefits",self.v_benefits,22),("Eligibility",self.v_eligibility,22),
                ("Employer",self.v_employer,22),("Deadline",self.v_deadline,16),("Source",self.v_source,18),("Notes",self.v_notes,34)]
        for index,(label,var,width) in enumerate(fields):
            row=index//3; column=(index%3)*2
            ttk.Label(details,text=label).grid(row=row,column=column,sticky="w",pady=2)
            ttk.Entry(details,textvariable=var,width=width).grid(row=row,column=column+1,sticky="w",padx=(2,10),pady=2)
        ttk.Checkbutton(details,text="Vacancy details verified",variable=self.v_verified).grid(row=3,column=6,sticky="w",pady=2)
        target=ttk.LabelFrame(outer,text="Target groups and suitability",padding=8)
        target.pack(fill="x",pady=5)
        target_bar=ttk.Frame(target); target_bar.pack(fill="x",pady=(0,4))
        ttk.Button(target_bar,text="Refresh groups",command=self.refresh_content_groups).pack(side="left",padx=2)
        ttk.Button(target_bar,text="Assess selected groups",command=self.assess_content_groups).pack(side="left",padx=2)
        self.target_tree=ttk.Treeview(target,columns=("name","permission","relevance","allowed","rules"),show="headings",selectmode="extended",height=4)
        for c,w in [("name",220),("permission",150),("relevance",90),("allowed",80),("rules",390)]:
            self.target_tree.heading(c,text=c.title()); self.target_tree.column(c,width=w,anchor="w")
        self.target_tree.pack(fill="x")
        tools=ttk.Frame(outer); tools.pack(fill="x",pady=4)
        ttk.Label(tools,text="Strategy").pack(side="left")
        self.strategy_choice=ttk.Combobox(tools,state="readonly",width=34,values=[f"{key} — {label}" for key,label,_ in STRATEGIES])
        self.strategy_choice.current(0); self.strategy_choice.pack(side="left",padx=4)
        ttk.Button(tools,text="Generate",command=self.generate_selected_content).pack(side="left",padx=2)
        ttk.Button(tools,text="Generate all strategies",command=self.generate_all_content).pack(side="left",padx=2)
        ttk.Button(tools,text="Regenerate",command=self.regenerate_content).pack(side="left",padx=2)
        ttk.Label(tools,text="Poster layout").pack(side="left",padx=(12,2))
        self.poster_layout=ttk.Combobox(tools,state="readonly",width=12,values=POSTER_LAYOUTS)
        self.poster_layout.current(0); self.poster_layout.pack(side="left")
        ttk.Button(tools,text="Generate poster",command=self.generate_content_poster).pack(side="left",padx=2)
        ttk.Button(tools,text="Open poster",command=self.open_content_poster).pack(side="left",padx=2)
        ttk.Button(tools,text="Export SVG",command=self.export_content_poster).pack(side="left",padx=2)
        variant_bar=ttk.Frame(outer); variant_bar.pack(fill="x",pady=2)
        ttk.Label(variant_bar,text="Variant").pack(side="left")
        self.variant_choice=ttk.Combobox(variant_bar,state="readonly",width=58,values=[])
        self.variant_choice.pack(side="left",padx=4)
        self.variant_choice.bind("<<ComboboxSelected>>", self.on_variant_select)
        ttk.Label(outer,textvariable=self.content_status,foreground="#555",wraplength=920).pack(anchor="w")
        preview=ttk.LabelFrame(outer,text="Editable preview, quality and approval",padding=8)
        preview.pack(fill="both",expand=True,pady=5)
        self.content_preview=tk.Text(preview,height=8,wrap="word")
        self.content_preview.pack(fill="both",expand=True,pady=(0,5))
        self.content_preview.bind("<KeyRelease>", self.on_preview_edit)
        ttk.Label(preview,textvariable=self.quality_status,font=("Segoe UI",10,"bold"),wraplength=900).pack(anchor="w")
        self.suggestions_text=tk.Text(preview,height=3,wrap="word")
        self.suggestions_text.pack(fill="x",pady=3)
        ttk.Label(preview,textvariable=self.recommendation_status,foreground="#8a4b08",wraplength=900).pack(anchor="w")
        approve=ttk.Frame(preview); approve.pack(fill="x",pady=5)
        ttk.Label(approve,text="Decision").pack(side="left")
        self.content_approval=ttk.Combobox(approve,state="readonly",width=14,values=["Draft","Approved","Rejected"])
        self.content_approval.current(0); self.content_approval.pack(side="left",padx=3)
        ttk.Label(approve,text="Reminder").pack(side="left",padx=(10,2))
        self.reminder_at=tk.Entry(approve,width=20); self.reminder_at.pack(side="left")
        ttk.Button(approve,text="Save to history",command=self.save_generated_history).pack(side="left",padx=3)
        ttk.Button(approve,text="Approve",command=lambda: self.set_content_decision("Approved")).pack(side="left",padx=2)
        ttk.Button(approve,text="Reject",command=lambda: self.set_content_decision("Rejected")).pack(side="left",padx=2)
        history_frame=ttk.LabelFrame(outer,text="Content history and real results",padding=8)
        history_frame.pack(fill="x")
        self.history_tree=ttk.Treeview(history_frame,columns=("id","campaign","group","strategy","version","score","approval","published","enquiries","applications","qualified"),show="headings",height=4)
        for c,w in [("id",50),("campaign",180),("group",150),("strategy",75),("version",55),("score",55),("approval",90),("published",125),("enquiries",75),("applications",85),("qualified",85)]:
            self.history_tree.heading(c,text=c.title()); self.history_tree.column(c,width=w,anchor="w")
        self.history_tree.pack(fill="x")
        results=ttk.Frame(history_frame); results.pack(fill="x",pady=4)
        self.h_outcome=ttk.Combobox(results,state="readonly",width=22,values=["Not published","Published","Pending admin approval","Declined by group","Skipped"])
        self.h_outcome.current(0); self.h_outcome.pack(side="left",padx=2)
        ttk.Button(results,text="Record publication",command=self.record_content_publication).pack(side="left",padx=2)
        ttk.Label(results,text="Enquiries").pack(side="left",padx=(10,2)); self.h_enquiries=tk.Entry(results,width=6); self.h_enquiries.pack(side="left")
        ttk.Label(results,text="Applications").pack(side="left",padx=(6,2)); self.h_applications=tk.Entry(results,width=6); self.h_applications.pack(side="left")
        ttk.Label(results,text="Qualified").pack(side="left",padx=(6,2)); self.h_qualified=tk.Entry(results,width=6); self.h_qualified.pack(side="left")
        ttk.Button(results,text="Update metrics",command=self.update_content_metrics).pack(side="left",padx=2)
        ttk.Button(results,text="Recommendations",command=self.show_content_recommendations).pack(side="left",padx=2)

    def build_manual_publisher_tab(self):
        outer=ttk.Frame(self.manual_tab)
        outer.pack(fill="both",expand=True)
        ttk.Label(outer,text="Manual Campaign Publisher",font=("Segoe UI",13,"bold")).pack(anchor="w")
        ttk.Label(outer,text="Paste your own recruitment post, attach a poster, select groups and prepare human-confirmed publishing. Original text is stored separately; enhancements never overwrite it.",
                  wraplength=920).pack(anchor="w",pady=(3,5))
        saved=ttk.Frame(outer); saved.pack(fill="x",pady=(0,4))
        ttk.Label(saved,text="Title").pack(side="left")
        self.manual_title=ttk.Entry(saved,width=28); self.manual_title.pack(side="left",padx=(2,8))
        self.manual_campaign_choice=ttk.Combobox(saved,state="readonly",width=34,values=[])
        self.manual_campaign_choice.pack(side="left",padx=2)
        for text,command in [("New",self.new_manual_campaign),("Load example",self.load_example_manual_post),
                             ("Open selected",self.open_manual_campaign),("Save campaign",self.save_manual_campaign),
                             ("Copy text",self.copy_manual_text),("Clear editor",self.clear_manual_editor),
                             ("Restore original",self.restore_manual_original)]:
            ttk.Button(saved,text=text,command=command).pack(side="left",padx=2)
        editor=ttk.LabelFrame(outer,text="Content editor • multiline, emojis and links",padding=8)
        editor.pack(fill="both",expand=True,pady=4)
        tabs=ttk.Notebook(editor); tabs.pack(fill="both",expand=True)
        self.manual_editor=tk.Text(tabs,height=8,wrap="word")
        self.manual_original_view=tk.Text(tabs,height=8,wrap="word")
        tabs.add(self.manual_editor,text="Edited content")
        tabs.add(self.manual_original_view,text="Original content")
        self.manual_original_view.configure(state="disabled")
        self.manual_editor.bind("<KeyRelease>",self.on_manual_editor_change)
        enhance=ttk.LabelFrame(outer,text="Optional local AI-style enhancement",padding=8)
        enhance.pack(fill="x",pady=4)
        ttk.Label(enhance,text="Action").pack(side="left")
        self.manual_enhance_choice=ttk.Combobox(enhance,state="readonly",width=40,values=mp.ENHANCEMENTS)
        self.manual_enhance_choice.current(0); self.manual_enhance_choice.pack(side="left",padx=3)
        ttk.Label(enhance,text="Category").pack(side="left",padx=(10,2))
        self.manual_category=ttk.Entry(enhance,width=16); self.manual_category.pack(side="left")
        ttk.Label(enhance,text="Destination").pack(side="left",padx=(8,2))
        self.manual_destination=ttk.Entry(enhance,width=16); self.manual_destination.pack(side="left")
        ttk.Button(enhance,text="Apply to editor",command=self.apply_manual_enhancement).pack(side="left",padx=3)
        ttk.Label(enhance,textvariable=self.manual_enhance_status,foreground="#8a4b08",wraplength=900).pack(anchor="w",pady=(4,0))
        poster=ttk.LabelFrame(outer,text="Poster uploader",padding=8); poster.pack(fill="x",pady=4)
        poster_bar=ttk.Frame(poster); poster_bar.pack(fill="x")
        for text,command in [("Upload from Desktop",self.upload_manual_poster),("Remove poster",self.remove_manual_poster),
                             ("Open poster",self.open_manual_poster)]:
            ttk.Button(poster_bar,text=text,command=command).pack(side="left",padx=2)
        ttk.Label(poster_bar,text="Reuse").pack(side="left",padx=(12,2))
        self.manual_reuse_choice=ttk.Combobox(poster_bar,state="readonly",width=34,values=[])
        self.manual_reuse_choice.pack(side="left")
        ttk.Button(poster_bar,text="Use selected poster",command=self.reuse_manual_poster).pack(side="left",padx=2)
        self.manual_poster_status=tk.StringVar(value="No poster uploaded.")
        ttk.Label(poster,textvariable=self.manual_poster_status,foreground="#555",wraplength=900).pack(anchor="w",pady=(4,2))
        self.manual_poster_display=ttk.Label(poster,text="Poster preview will appear here.",anchor="center")
        self.manual_poster_display.pack(fill="x")
        target=ttk.LabelFrame(outer,text="Campaign group selection",padding=8); target.pack(fill="x",pady=4)
        target_bar=ttk.Frame(target); target_bar.pack(fill="x",pady=(0,4))
        ttk.Label(target_bar,text="Category").pack(side="left")
        self.manual_category_filter=ttk.Entry(target_bar,width=18); self.manual_category_filter.pack(side="left",padx=2)
        ttk.Label(target_bar,text="Relevance").pack(side="left",padx=(8,2))
        self.manual_relevance_filter=ttk.Combobox(target_bar,state="readonly",width=12,values=["All","High","Medium","Low"])
        self.manual_relevance_filter.current(0); self.manual_relevance_filter.pack(side="left")
        self.manual_exclude_prohibited=tk.BooleanVar(value=True)
        ttk.Checkbutton(target_bar,text="Exclude prohibited groups",variable=self.manual_exclude_prohibited,
                        command=self.refresh_manual_groups).pack(side="left",padx=8)
        for text,command in [("Refresh",self.refresh_manual_groups),("Select all eligible",self.select_all_manual_groups),
                             ("Clear selection",self.clear_manual_group_selection)]:
            ttk.Button(target_bar,text=text,command=command).pack(side="left",padx=2)
        self.manual_target_tree=ttk.Treeview(target,columns=("name","permission","category","relevance","allowed","rules"),
                                             show="headings",selectmode="extended",height=4)
        for c,w in [("name",210),("permission",150),("category",120),("relevance",80),("allowed",80),("rules",300)]:
            self.manual_target_tree.heading(c,text=c.title()); self.manual_target_tree.column(c,width=w,anchor="w")
        self.manual_target_tree.pack(fill="x")
        preview=ttk.LabelFrame(outer,text="Campaign preview • exact text and poster",padding=8); preview.pack(fill="both",expand=True,pady=4)
        preview_body=ttk.Frame(preview); preview_body.pack(fill="both",expand=True)
        self.manual_preview_text=tk.Text(preview_body,height=7,wrap="word")
        self.manual_preview_text.pack(side="left",fill="both",expand=True)
        self.manual_preview_poster_display=ttk.Label(preview_body,text="Poster preview",anchor="center")
        self.manual_preview_poster_display.pack(side="left",fill="y",padx=(8,0))
        preview_bar=ttk.Frame(preview); preview_bar.pack(fill="x",pady=(5,0))
        self.manual_status_choice=ttk.Combobox(preview_bar,state="readonly",width=14,values=["Draft","Approved","Rejected","Published"])
        self.manual_status_choice.current(0); self.manual_status_choice.pack(side="left",padx=2)
        ttk.Button(preview_bar,text="Preview",command=self.preview_manual_campaign).pack(side="left",padx=2)
        ttk.Button(preview_bar,text="Prepare publishing",command=self.prepare_manual_publishing).pack(side="left",padx=2)
        ttk.Label(preview_bar,textvariable=self.manual_status,foreground="#555",wraplength=620).pack(side="left",padx=8)
        history=ttk.LabelFrame(outer,text="Publishing history and metrics",padding=8); history.pack(fill="x")
        history_bar=ttk.Frame(history); history_bar.pack(fill="x",pady=(0,4))
        ttk.Label(history_bar,text="Group").pack(side="left")
        self.manual_publish_group_choice=ttk.Combobox(history_bar,state="readonly",width=34,values=[])
        self.manual_publish_group_choice.pack(side="left",padx=2)
        ttk.Label(history_bar,text="Status").pack(side="left",padx=(8,2))
        self.manual_publish_status=ttk.Combobox(history_bar,state="readonly",width=22,
            values=["Published","Pending admin approval","Declined by group","Skipped"])
        self.manual_publish_status.current(0); self.manual_publish_status.pack(side="left")
        ttk.Button(history_bar,text="Record publication",command=self.record_manual_publication).pack(side="left",padx=2)
        ttk.Label(history_bar,text="Enquiries").pack(side="left",padx=(8,2)); self.manual_enquiries=ttk.Entry(history_bar,width=6); self.manual_enquiries.pack(side="left")
        ttk.Label(history_bar,text="Applications").pack(side="left",padx=(5,2)); self.manual_applications=ttk.Entry(history_bar,width=6); self.manual_applications.pack(side="left")
        ttk.Label(history_bar,text="Qualified").pack(side="left",padx=(5,2)); self.manual_qualified=ttk.Entry(history_bar,width=6); self.manual_qualified.pack(side="left")
        ttk.Button(history_bar,text="Update metrics",command=self.update_manual_metrics).pack(side="left",padx=2)
        cols=("id","campaign","group","status","date","enquiries","applications","qualified")
        self.manual_history_tree=ttk.Treeview(history,columns=cols,show="headings",height=3)
        for c,w in [("id",50),("campaign",190),("group",170),("status",155),("date",130),("enquiries",80),("applications",90),("qualified",80)]:
            self.manual_history_tree.heading(c,text=c.title()); self.manual_history_tree.column(c,width=w,anchor="w")
        self.manual_history_tree.pack(fill="x")

    def build_publish_tab(self):
        ttk.Label(self.publish_tab,text="Assisted publishing queue",font=("Segoe UI",13,"bold")).pack(anchor="w")
        ttk.Label(self.publish_tab,text="Configure every available group here, then prepare posts one at a time. Ruffy opens the group in a dedicated Brave profile, copies the advert and opens the attached media for manual upload.",
                  wraplength=920).pack(anchor="w",pady=5)
        ttk.Button(self.publish_tab,text="Set up / open dedicated Brave profile",
                   command=self.open_brave_setup).pack(anchor="w",pady=(2,6))
        config=ttk.LabelFrame(self.publish_tab,text="All-group publishing setup",padding=8)
        config.pack(fill="both",expand=True,pady=(0,8))
        config_bar=ttk.Frame(config); config_bar.pack(fill="x",pady=(0,5))
        for text,command in [("Configure selected group",self.configure_selected_publish_group),
                             ("Bulk configure all groups",self.bulk_configure_groups),
                             ("Refresh readiness",self.refresh_group_config),
                             ("Prepare selected group",self.prepare_selected_configured_group),
                             ("Prepare next ready group",self.prepare_next_ready_group)]:
            ttk.Button(config_bar,text=text,command=command).pack(side="left",padx=2)
        self.config_status=tk.StringVar(value="No groups configured yet.")
        ttk.Label(config,textvariable=self.config_status,foreground="#555",wraplength=920).pack(anchor="w",pady=(0,4))
        cols=("use","group","permission","category","country","asset","approval","readiness","why")
        self.config_tree=ttk.Treeview(config,columns=cols,show="headings",height=8)
        for c,w in [("use",45),("group",190),("permission",145),("category",130),("country",90),("asset",75),("approval",80),("readiness",135),("why",300)]:
            self.config_tree.heading(c,text=c.title())
            self.config_tree.column(c,width=w,anchor="w")
        self.config_tree.pack(fill="both",expand=True)
        for label,color in [("Ready","#0a6b2d"),("Approval required","#8a4b08"),("Needs permission","#8a4b08"),
                            ("Restricted","#b00020"),("Campaign not approved","#8a4b08"),("Needs asset","#8a4b08"),("Disabled","#666666")]:
            self.config_tree.tag_configure(label,foreground=color)
        self.config_tree.bind("<<TreeviewSelect>>", self.on_config_select)
        ttk.Label(config,text="Readiness uses the campaign's approval and attached media. No automated clicks, form submissions, CAPTCHA handling or background posting are performed.",
                  foreground="#8a4b08",wraplength=920).pack(anchor="w",pady=(5,0))
        row=ttk.Frame(self.publish_tab); row.pack(fill="x",pady=4)
        ttk.Label(row,text="Campaign:").pack(side="left")
        self.campaign_choice=ttk.Combobox(row,state="readonly",width=43)
        self.campaign_choice.pack(side="left",padx=5)
        ttk.Label(row,text="Group:").pack(side="left",padx=(12,0))
        self.group_choice=ttk.Combobox(row,state="readonly",width=40)
        self.group_choice.pack(side="left",padx=5)
        ttk.Button(self.publish_tab,text="Open group + copy advert / open media",command=self.prepare_post).pack(anchor="w",pady=5)
        ttk.Label(self.publish_tab,text="After checking Facebook, record the outcome:",font=("Segoe UI",10,"bold")).pack(anchor="w",pady=(8,3))
        self.outcome=tk.StringVar(value="Published")
        ttk.Combobox(self.publish_tab,textvariable=self.outcome,state="readonly",
                     values=["Published","Pending admin approval","Declined by group","Not permitted","Skipped"],width=30).pack(anchor="w")
        ttk.Label(self.publish_tab,text="Notes (optional)").pack(anchor="w",pady=(5,2))
        self.post_notes=ttk.Entry(self.publish_tab,width=100)
        self.post_notes.pack(anchor="w")
        ttk.Button(self.publish_tab,text="Save publication result",command=self.save_outcome).pack(anchor="w",pady=6)

    def build_report_tab(self):
        ttk.Button(self.report_tab,text="Refresh activity",command=self.refresh_activity).pack(anchor="w",pady=(0,8))
        self.log_tree=ttk.Treeview(self.report_tab,columns=("date","group","campaign","status","notes"),show="headings")
        for c,w in [("date",155),("group",210),("campaign",230),("status",180),("notes",250)]:
            self.log_tree.heading(c,text=c.title()); self.log_tree.column(c,width=w,anchor="w")
        self.log_tree.pack(fill="both",expand=True)
        ttk.Button(self.report_tab,text="Export activity CSV",command=self.export_activity).pack(anchor="w",pady=8)

    def refresh_groups(self):
        for x in self.group_tree.get_children(): self.group_tree.delete(x)
        rows=self.con.execute("SELECT id,name,permission,url,COALESCE(source,'manual'),notes FROM groups WHERE active=1 ORDER BY name").fetchall()
        for r in rows: self.group_tree.insert("", "end", iid=str(r[0]), values=r[1:])
        values=[f"{r[0]} | {r[1]}" for r in rows]
        current=self.group_choice.get()
        self.group_choice["values"]=values
        if current not in values:
            if values: self.group_choice.current(0)
            else: self.group_choice.set("")

    def refresh_campaigns(self):
        for x in self.c_list.get_children(): self.c_list.delete(x)
        rows=self.con.execute("SELECT id,title,created_at FROM campaigns ORDER BY id DESC").fetchall()
        for r in rows: self.c_list.insert("", "end", iid=str(r[0]), values=(r[1],r[2]))
        values=[f"{r[0]} | {r[1]}" for r in rows]
        current=self.campaign_choice.get()
        self.campaign_choice["values"]=values
        if current not in values:
            if values: self.campaign_choice.current(0)
            else: self.campaign_choice.set("")

    def refresh_activity(self):
        if not hasattr(self,"log_tree"): return
        for x in self.log_tree.get_children(): self.log_tree.delete(x)
        rows=self.con.execute("""SELECT a.updated_at,g.name,COALESCE(c.title,''),a.status,a.notes
            FROM activity a JOIN groups g ON g.id=a.group_id LEFT JOIN campaigns c ON c.id=a.campaign_id
            ORDER BY a.id DESC""").fetchall()
        for r in rows: self.log_tree.insert("", "end", values=r)

    def refresh_import_history(self):
        if not hasattr(self,"import_tree"): return
        for x in self.import_tree.get_children(): self.import_tree.delete(x)
        rows=self.con.execute("""SELECT id,started_at,source_filename,imported_count,duplicate_count,invalid_count,skipped_count,unsupported_count,status
            FROM import_batches ORDER BY id DESC""").fetchall()
        for r in rows: self.import_tree.insert("", "end", iid=str(r[0]), values=r)

    def manual_editor_text(self):
        return self.manual_editor.get("1.0","end").strip()

    def set_manual_text(self,widget,text,readonly=False):
        widget.configure(state="normal")
        widget.delete("1.0","end")
        widget.insert("1.0",text or "")
        if readonly: widget.configure(state="disabled")

    def refresh_manual_campaigns(self):
        if not hasattr(self,"manual_campaign_choice"): return
        rows=mp.list_manual_campaigns(self.con)
        values=[f"{row[0]} | {row[1]}" for row in rows]
        current=self.manual_campaign_choice.get()
        self.manual_campaign_choice["values"]=values
        if current not in values:
            if values: self.manual_campaign_choice.current(0)
            else: self.manual_campaign_choice.set("")
        groups=self.con.execute("SELECT id,name FROM groups WHERE active=1 ORDER BY name").fetchall()
        group_values=[f"{row[0]} | {row[1]}" for row in groups]
        current_group=self.manual_publish_group_choice.get()
        self.manual_publish_group_choice["values"]=group_values
        if current_group not in group_values:
            if group_values: self.manual_publish_group_choice.current(0)
            else: self.manual_publish_group_choice.set("")

    def refresh_manual_groups(self):
        if not hasattr(self,"manual_target_tree"): return
        for item in self.manual_target_tree.get_children(): self.manual_target_tree.delete(item)
        self.manual_group_assessments={}
        category=self.manual_category_filter.get().strip().lower()
        relevance=self.manual_relevance_filter.get()
        rows=self.con.execute("""SELECT g.id,g.name,
            CASE WHEN gc.enabled=1 AND COALESCE(gc.permission,'Unverified')<>'Unverified' THEN gc.permission ELSE g.permission END,
            COALESCE(gc.category,''),
            COALESCE(g.notes,'') || ' ' || COALESCE(gc.notes,'')
            FROM groups g LEFT JOIN group_config gc ON gc.group_id=g.id WHERE g.active=1 ORDER BY g.name""").fetchall()
        shown=0
        for gid,name,permission,group_category,notes in rows:
            assessment=assess_group(name,permission,notes)
            self.manual_group_assessments[gid]=assessment
            if self.manual_exclude_prohibited.get() and not assessment["allowed"]: continue
            if relevance != "All" and assessment["relevance"] != relevance: continue
            if category and category not in group_category.lower(): continue
            permission_display="UNKNOWN — verify" if permission == "Unverified" else permission
            self.manual_target_tree.insert("","end",iid=str(gid),values=(name,permission_display,group_category,
                assessment["relevance"],"Yes" if assessment["allowed"] else "No",assessment["reason"]))
            shown+=1
        self.manual_status.set(f"Showing {shown} groups. Unknown permissions are labelled and excluded from 'Select all eligible'.")

    def selected_manual_group_ids(self):
        return [int(item) for item in self.manual_target_tree.selection()]

    def select_all_manual_groups(self):
        selected=0
        for item in self.manual_target_tree.get_children():
            values=self.manual_target_tree.item(item,"values")
            if values[4]=="Yes" and values[3]!="Low" and values[1]!="UNKNOWN — verify":
                self.manual_target_tree.selection_add(item)
                selected+=1
        self.manual_status.set(f"Selected {selected} eligible groups.")

    def clear_manual_group_selection(self):
        for item in self.manual_target_tree.selection(): self.manual_target_tree.selection_remove(item)
        self.manual_status.set("Group selection cleared.")

    def load_example_manual_post(self):
        self.new_manual_campaign()
        self.manual_title.insert(0,mp.EXAMPLE_TITLE)
        self.set_manual_text(self.manual_editor,mp.EXAMPLE_POST)
        self.manual_original_text=mp.EXAMPLE_POST
        self.set_manual_text(self.manual_original_view,mp.EXAMPLE_POST,True)
        self.manual_status.set("Example post loaded. Verify all details before saving or preparing.")
        self.on_manual_editor_change()

    def new_manual_campaign(self):
        self.manual_campaign_id=None
        self.manual_original_text=""
        self.manual_poster_path=""
        self.manual_title.delete(0,"end")
        self.set_manual_text(self.manual_editor,"")
        self.set_manual_text(self.manual_original_view,"",True)
        self.manual_status_choice.current(0)
        self.manual_poster_status.set("No poster uploaded.")
        self.set_poster_label(self.manual_poster_display,None,420,520,"manual_poster_photo")
        self.set_poster_label(self.manual_preview_poster_display,None,320,420,"manual_preview_photo")
        self.manual_preview_text.delete("1.0","end")
        self.clear_manual_group_selection()
        self.manual_status.set("New manual campaign started. Drafts auto-save locally.")

    def open_manual_campaign(self):
        value=self.manual_campaign_choice.get()
        if not value:
            messagebox.showwarning("Select campaign","Choose a saved manual campaign."); return
        cid=int(value.split("|",1)[0].strip())
        row=mp.get_manual_campaign(self.con,cid)
        if not row:
            messagebox.showerror("Missing campaign","This manual campaign no longer exists."); return
        self.manual_campaign_id=cid
        self.manual_original_text=row["original_content"]
        self.manual_title.delete(0,"end"); self.manual_title.insert(0,row["title"])
        self.manual_category.delete(0,"end"); self.manual_category.insert(0,"")
        self.manual_destination.delete(0,"end"); self.manual_destination.insert(0,"")
        self.set_manual_text(self.manual_editor,row["edited_content"])
        self.set_manual_text(self.manual_original_view,row["original_content"],True)
        status=row["status"] if row["status"] in ("Draft","Approved","Rejected","Published") else "Draft"
        self.manual_status_choice.set(status)
        self.manual_poster_path=row["poster_path"]
        self.refresh_manual_poster_display()
        selected=set(mp.get_campaign_groups(self.con,cid))
        for item in self.manual_target_tree.get_children():
            if int(item) in selected: self.manual_target_tree.selection_add(item)
            else: self.manual_target_tree.selection_remove(item)
        self.manual_preview_text.delete("1.0","end")
        self.manual_preview_text.insert("1.0",row["edited_content"])
        self.refresh_manual_history()
        self.manual_status.set(f"Opened manual campaign {cid}: {row['title']}.")

    def persist_manual_campaign(self,show_message=True):
        text=self.manual_editor_text()
        if not text:
            if show_message: messagebox.showwarning("Empty content","Write or paste a recruitment post first.")
            return None
        if not self.manual_campaign_id:
            title=self.manual_title.get().strip() or text.splitlines()[0][:80] or "Untitled manual campaign"
            self.manual_campaign_id=mp.create_manual_campaign(self.con,title,text,self.manual_status_choice.get())
            self.manual_original_text=text
            self.refresh_manual_campaigns()
        if not self.manual_original_text:
            self.manual_original_text=text
        status=self.manual_status_choice.get()
        mp.save_manual_campaign(self.con,self.manual_campaign_id,self.manual_original_text,text,
                                self.manual_poster_path,status,text if status in ("Approved","Published") else "")
        visible_ids={str(item) for item in self.manual_target_tree.get_children()}
        selected_ids=self.selected_manual_group_ids()
        filters_active=bool(self.manual_category_filter.get().strip() or self.manual_relevance_filter.get()!="All" or self.manual_exclude_prohibited.get())
        if filters_active:
            for gid in mp.get_campaign_groups(self.con,self.manual_campaign_id):
                if str(gid) not in visible_ids and gid not in selected_ids: selected_ids.append(gid)
        mp.set_campaign_groups(self.con,self.manual_campaign_id,sorted(set(selected_ids)))
        self.set_manual_text(self.manual_original_view,self.manual_original_text,True)
        self.refresh_manual_campaigns()
        self.refresh_manual_posters()
        self.refresh_manual_history()
        self.persist_manual_draft()
        if show_message: self.manual_status.set(f"Saved manual campaign {self.manual_campaign_id} with {len(self.selected_manual_group_ids())} selected group(s).")
        return self.manual_campaign_id

    def save_manual_campaign(self):
        self.persist_manual_campaign(True)

    def ensure_manual_campaign(self):
        if self.manual_campaign_id: return self.manual_campaign_id
        return self.persist_manual_campaign(False)

    def on_manual_editor_change(self,event=None):
        if self.manual_draft_timer:
            self.root.after_cancel(self.manual_draft_timer)
        self.manual_draft_timer=self.root.after(800,self.persist_manual_draft)

    def persist_manual_draft(self):
        payload={"campaign_id":self.manual_campaign_id,"title":self.manual_title.get().strip(),
                 "original_content":self.manual_original_text,"edited_content":self.manual_editor_text(),
                 "poster_path":self.manual_poster_path,"status":self.manual_status_choice.get(),
                 "selected_groups":self.selected_manual_group_ids()}
        mp.save_draft(APP_DIR,payload)
        self.manual_draft_timer=None

    def load_manual_draft(self):
        payload=mp.load_draft(APP_DIR)
        if not payload: return
        edited=payload.get("edited_content","")
        original=payload.get("original_content","") or edited
        self.manual_editor.delete("1.0","end")
        self.manual_editor.insert("1.0",edited if isinstance(edited,str) else "")
        self.manual_original_text=original if isinstance(original,str) else ""
        self.set_manual_text(self.manual_original_view,self.manual_original_text,True)
        title=payload.get("title","")
        self.manual_title.delete(0,"end"); self.manual_title.insert(0,title if isinstance(title,str) else "")
        poster=payload.get("poster_path","")
        self.manual_poster_path=poster if isinstance(poster,str) else ""
        self.refresh_manual_poster_display()
        status=payload.get("status","Draft")
        if status in ("Draft","Approved","Rejected","Published"): self.manual_status_choice.set(status)
        candidate=payload.get("campaign_id")
        try: candidate_id=int(candidate) if candidate else None
        except (TypeError,ValueError): candidate_id=None
        if candidate_id and mp.get_manual_campaign(self.con,candidate_id):
            self.manual_campaign_id=candidate_id
            value=f"{candidate_id} | {title if isinstance(title,str) else ''}"
            if value in self.manual_campaign_choice["values"]: self.manual_campaign_choice.set(value)
        selected=payload.get("selected_groups",[])
        if not isinstance(selected,list): selected=[]
        for gid in selected:
            if str(gid) in self.manual_target_tree.get_children(): self.manual_target_tree.selection_add(str(gid))
        self.manual_status.set("Local draft restored. Save to keep it linked to a campaign record.")

    def copy_manual_text(self):
        text=self.manual_editor_text()
        if not text: return
        self.root.clipboard_clear(); self.root.clipboard_append(text); self.root.update()
        self.manual_status.set("Current editor text copied to clipboard.")

    def clear_manual_editor(self):
        self.manual_editor.delete("1.0","end")
        self.on_manual_editor_change()
        self.manual_status.set("Editor cleared. Original content is preserved.")

    def restore_manual_original(self):
        if not self.manual_original_text:
            messagebox.showinfo("No original","No original content is stored yet."); return
        if messagebox.askyesno("Restore original","Replace the edited content with the saved original?"):
            self.set_manual_text(self.manual_editor,self.manual_original_text)
            self.on_manual_editor_change()

    def apply_manual_enhancement(self):
        text=self.manual_editor_text()
        if not text:
            messagebox.showwarning("Empty content","Write or paste content before enhancing it."); return
        assessment=None
        gids=self.selected_manual_group_ids()
        if gids: assessment=self.manual_group_assessments.get(gids[0])
        context={"category":self.manual_category.get().strip(),"destination":self.manual_destination.get().strip(),
                 "group_assessment":assessment}
        result=mp.enhance(self.manual_enhance_choice.get(),text,context)
        self.set_manual_text(self.manual_editor,result["text"])
        self.manual_enhance_status.set(result["note"]+" Original content remains unchanged.")
        self.on_manual_editor_change()

    def upload_manual_poster(self):
        if not self.ensure_manual_campaign(): return
        path=filedialog.askopenfilename(
            title="Choose poster from your Desktop",
            initialdir=desktop_directory(),
            filetypes=[
                ("PNG image","*.png"),
                ("JPEG image","*.jpg"),
                ("JPEG image","*.jpeg"),
                ("GIF image","*.gif"),
                ("BMP image","*.bmp"),
                ("WebP image","*.webp"),
                ("All files","*.*"),
            ],
        )
        if not path: return
        try:
            relative=mp.copy_poster(path,APP_DIR,self.manual_campaign_id)
        except Exception as e:
            messagebox.showerror("Poster not uploaded",str(e)); return
        self.manual_poster_path=relative
        self.persist_manual_campaign(False)
        self.refresh_manual_posters()
        self.refresh_manual_poster_display()
        self.manual_poster_status.set(f"Poster stored locally: {relative}")
        self.manual_status.set("Poster uploaded and linked to the campaign.")

    def remove_manual_poster(self):
        if not self.manual_campaign_id: return
        self.manual_poster_path=""
        self.persist_manual_campaign(False)
        self.manual_poster_status.set("Poster removed from the campaign record. Existing file left in place.")
        self.refresh_manual_poster_display()

    def open_manual_poster(self):
        path=mp.poster_full_path(APP_DIR,self.manual_poster_path)
        if not path:
            messagebox.showinfo("No poster","Upload or select a poster first."); return
        self.open_media_file(str(path))

    def refresh_manual_poster_display(self):
        path=mp.poster_full_path(APP_DIR,self.manual_poster_path)
        if not path:
            self.manual_poster_status.set("No poster uploaded.")
            self.set_poster_label(self.manual_poster_display,None,420,520,"manual_poster_photo")
            self.set_poster_label(self.manual_preview_poster_display,None,320,420,"manual_preview_photo")
            return
        self.manual_poster_status.set(f"Poster: {path}")
        self.set_poster_label(self.manual_poster_display,path,420,520,"manual_poster_photo")
        self.set_poster_label(self.manual_preview_poster_display,path,320,420,"manual_preview_photo")

    def set_poster_label(self,label,path,max_width,max_height,attr):
        if not path:
            label.configure(image="",text="Poster preview will appear here.")
            setattr(self,attr,None)
            return
        try:
            photo=tk.PhotoImage(file=str(path))
            factor=max(1,math.ceil(max(photo.width()/max_width,photo.height()/max_height)))
            if factor>1: photo=photo.subsample(factor)
            label.configure(image=photo,text="")
            setattr(self,attr,photo)
        except Exception:
            label.configure(image="",text="Inline preview unavailable for this format; use Open poster.")

    def refresh_manual_posters(self):
        posters=mp.list_existing_posters(self.con,APP_DIR)
        self.manual_reuse_choice["values"]=[f"{item['campaign_id']} | {item['title']}" for item in posters]

    def reuse_manual_poster(self):
        value=self.manual_reuse_choice.get()
        if not value:
            messagebox.showwarning("Select poster","Choose a previously uploaded poster."); return
        source_cid=int(value.split("|",1)[0].strip())
        posters=mp.list_existing_posters(self.con,APP_DIR)
        source=next((item for item in posters if item["campaign_id"]==source_cid),None)
        if not source: return
        cid=self.ensure_manual_campaign()
        if not cid: return
        try:
            relative=mp.reuse_poster(self.con,source["relative"],APP_DIR,cid)
        except Exception as e:
            messagebox.showerror("Poster not reused",str(e)); return
        self.manual_poster_path=relative
        self.persist_manual_campaign(False)
        self.refresh_manual_poster_display()
        self.manual_status.set("Previously uploaded poster copied into this campaign.")

    def preview_manual_campaign(self):
        text=self.manual_editor_text()
        self.manual_preview_text.delete("1.0","end")
        self.manual_preview_text.insert("1.0",text)
        self.refresh_manual_poster_display()
        self.manual_status.set("Preview shows the exact saved text and poster. Review before publishing.")

    def prepare_manual_publishing(self):
        text=self.manual_editor_text()
        if not text:
            messagebox.showwarning("Empty content","Write or paste content first."); return
        if self.manual_status_choice.get()!="Approved":
            if not messagebox.askyesno("Approval required","This campaign is not marked Approved. Mark it approved and continue preparing?"):
                return
            self.manual_status_choice.set("Approved")
        cid=self.persist_manual_campaign(False)
        if not cid: return
        gids=self.selected_manual_group_ids()
        if not gids:
            messagebox.showwarning("No groups","Select at least one group."); return
        if not messagebox.askyesno("Prepare only","This opens groups and copies text/media for manual review. It will not post anything. Continue?"):
            return
        allowed=[]; unknown=[]; blocked=[]
        for gid in gids:
            assessment=self.manual_group_assessments.get(gid)
            if not assessment or not assessment["allowed"]: blocked.append(gid)
            elif assessment["permission"]=="Unverified": unknown.append(gid)
            else: allowed.append(gid)
        self.root.clipboard_clear(); self.root.clipboard_append(text); self.root.update()
        for gid in allowed+unknown:
            row=self.con.execute("SELECT url FROM groups WHERE id=?",(gid,)).fetchone()
            info=normalise_group_url(row[0]) if row else None
            if info:
                try: open_in_dedicated_brave(info.canonical_url)
                except Exception as e: messagebox.showerror("Could not open Brave",str(e)); break
        poster=mp.poster_full_path(APP_DIR,self.manual_poster_path)
        if poster: self.open_media_file(str(poster))
        blocked_note=f" Skipped {len(blocked)} prohibited group(s)." if blocked else ""
        unknown_note=f" {len(unknown)} group(s) had unknown permission and need admin confirmation." if unknown else ""
        self.manual_status.set(f"Prepared {len(allowed)+len(unknown)} group(s) for manual review.{blocked_note}{unknown_note} Nothing was posted.")

    def refresh_manual_history(self):
        if not hasattr(self,"manual_history_tree"): return
        for item in self.manual_history_tree.get_children(): self.manual_history_tree.delete(item)
        for row in mp.list_publication_history(self.con):
            self.manual_history_tree.insert("","end",iid=str(row[0]),values=(row[0],row[2],row[3],row[4],row[5],row[7],row[8],row[9]))

    def record_manual_publication(self):
        if not self.manual_campaign_id:
            messagebox.showwarning("No campaign","Save a manual campaign first."); return
        value=self.manual_publish_group_choice.get()
        if not value and self.manual_target_tree.selection(): value=self.manual_target_tree.selection()[0]
        if not value:
            messagebox.showwarning("No group","Choose a target group."); return
        gid=int(str(value).split("|",1)[0].strip())
        mp.record_manual_publication(self.con,self.manual_campaign_id,gid,self.manual_publish_status.get())
        self.refresh_manual_history()
        self.manual_status.set(f"Publication result recorded for group {gid}.")

    def update_manual_metrics(self):
        selection=self.manual_history_tree.selection()
        if not selection:
            messagebox.showwarning("Select history row","Choose a publication record first."); return
        def number(widget):
            try: return max(0,int(widget.get() or 0))
            except ValueError: return 0
        mp.update_manual_metrics(self.con,int(selection[0]),number(self.manual_enquiries),number(self.manual_applications),number(self.manual_qualified))
        self.refresh_manual_history()
        self.manual_status.set("Real performance metrics updated.")

    def get_vacancy(self):
        return Vacancy(title=self.v_title.get().strip(),category=self.v_category.get().strip(),
                       destination=self.v_destination.get().strip(),verified=self.v_verified.get(),
                       salary=self.v_salary.get().strip(),benefits=self.v_benefits.get().strip(),
                       eligibility=self.v_eligibility.get().strip(),employer=self.v_employer.get().strip(),
                       deadline=self.v_deadline.get().strip(),source=self.v_source.get().strip(),
                       notes=self.v_notes.get().strip())

    def refresh_content_groups(self):
        if not hasattr(self,"target_tree"): return
        for item in self.target_tree.get_children(): self.target_tree.delete(item)
        self.content_group_assessments={}
        rows=self.con.execute("SELECT id,name,permission,notes FROM groups WHERE active=1 ORDER BY name").fetchall()
        for gid,name,permission,notes in rows:
            config=get_group_config(self.con,gid,permission)
            assessment=assess_group(name,permission," ".join([notes,config.get("notes","")]))
            self.content_group_assessments[gid]=assessment
            self.target_tree.insert("","end",iid=str(gid),values=(name,permission,assessment["relevance"],
                "Yes" if assessment["allowed"] else "No",assessment["reason"]))
        self.content_status.set(f"Loaded {len(rows)} active groups for content targeting.")

    def assess_content_groups(self):
        self.refresh_content_groups()
        gids=self.selected_content_group_ids()
        if not gids:
            self.content_status.set("Select one or more groups to assess."); return
        summaries=[]
        for gid in gids:
            assessment=self.content_group_assessments.get(gid)
            if assessment:
                summaries.append(f"{assessment['name']}: {assessment['relevance']}, allowed={assessment['allowed']}, {assessment['approval_note']}")
        self.content_status.set(" | ".join(summaries))

    def selected_content_group_ids(self):
        if not hasattr(self,"target_tree"): return []
        return [int(item) for item in self.target_tree.selection()]

    def generate_selected_content(self,all_strategies=False):
        vacancy=self.get_vacancy()
        gids=self.selected_content_group_ids()
        targets=[]
        skipped=[]
        for gid in gids:
            assessment=self.content_group_assessments.get(gid)
            if not assessment:
                continue
            if not assessment["allowed"]:
                skipped.append(assessment["name"]); continue
            targets.append((gid,assessment))
        if not targets:
            targets.append((None,assess_group("", "Unverified", self.v_notes.get().strip())))
        keys=[key for key,_,_ in STRATEGIES] if all_strategies else [self.strategy_choice.get().split(" — ",1)[0]]
        added=0
        seen={content_fingerprint(variant["full_text"]) for variant in self.generated_variants}
        for gid,assessment in targets:
            for key in keys:
                item=generate_content(vacancy,key,assessment)
                fingerprint=content_fingerprint(item["full_text"])
                if fingerprint in seen:
                    continue
                seen.add(fingerprint)
                item["group_id"]=gid
                item["group_name"]=assessment.get("name") or "No group"
                item["quality"]=score_content(item,vacancy,assessment)
                self.generated_variants.append(item)
                added+=1
        self.populate_variant_choice()
        if self.generated_variants:
            self.current_variant_index=len(self.generated_variants)-1
            self.display_current_variant()
        suffix=f" Skipped prohibited groups: {', '.join(skipped)}." if skipped else ""
        self.content_status.set(f"Generated {added} new variant(s).{suffix} Edits are allowed before approval.")

    def generate_all_content(self):
        self.generate_selected_content(True)

    def regenerate_content(self):
        current_index=0
        current=self.current_variant()
        if current:
            current_index=[key for key,_,_ in STRATEGIES].index(current.get("strategy","A"))
        next_index=(current_index+1)%len(STRATEGIES)
        self.strategy_choice.current(next_index)
        self.generate_selected_content(False)

    def populate_variant_choice(self):
        labels=[]
        for index,item in enumerate(self.generated_variants):
            labels.append(f"{index+1} | {item.get('group_name','No group')} | {item.get('strategy_label',item.get('strategy'))}")
        self.variant_choice["values"]=labels

    def current_variant(self):
        if self.current_variant_index is None: return None
        if not (0 <= self.current_variant_index < len(self.generated_variants)): return None
        return self.generated_variants[self.current_variant_index]

    def on_variant_select(self,event=None):
        selection=self.variant_choice.current()
        if selection < 0: return
        self.current_variant_index=selection
        self.display_current_variant()

    def display_current_variant(self):
        item=self.current_variant()
        self.content_preview.delete("1.0","end")
        if not item:
            self.quality_status.set("Quality: —")
            self.suggestions_text.delete("1.0","end")
            return
        self.content_preview.insert("1.0",item.get("current_text") or item["full_text"])
        self.variant_choice.current(self.current_variant_index)
        self.update_quality_display()

    def on_preview_edit(self,event=None):
        item=self.current_variant()
        if not item: return
        item["current_text"]=self.content_preview.get("1.0","end").strip()
        self.update_quality_display()

    def update_quality_display(self):
        item=self.current_variant()
        if not item: return
        text=self.content_preview.get("1.0","end").strip()
        gid=item.get("group_id")
        assessment=self.content_group_assessments.get(gid) if gid else assess_group("")
        quality=score_content({"full_text":text,"headline":text.splitlines()[0] if text else ""},self.get_vacancy(),assessment)
        item["quality"]=quality
        self.quality_status.set(f"Quality: {quality['score']}/100 ({quality['band']}) — {quality['note']}")
        self.suggestions_text.delete("1.0","end")
        self.suggestions_text.insert("1.0","\n".join(quality["suggestions"]) or "No improvement suggestions.")

    def set_content_decision(self,decision):
        self.content_approval.set(decision)
        self.content_status.set(f"Decision set to {decision}. Save to history to retain it.")

    def save_generated_history(self):
        item=self.current_variant()
        if not item:
            messagebox.showwarning("No content","Generate content first."); return
        cid=self.selected_campaign_id()
        if not cid:
            messagebox.showwarning("Select campaign","Choose or save a campaign before saving content history."); return
        text=self.content_preview.get("1.0","end").strip()
        if not text:
            messagebox.showwarning("Empty content","The preview is empty."); return
        gid=item.get("group_id")
        group_ids=[gid] if gid else self.selected_content_group_ids()
        if not group_ids: group_ids=[None]
        quality=score_content({"full_text":text,"headline":text.splitlines()[0]},self.get_vacancy(),
                              self.content_group_assessments.get(gid) if gid else assess_group(""))
        records=[{"campaign_id":cid,"group_id":target,"strategy":item.get("strategy","A"),
                  "headline":text.splitlines()[0],"full_text":text,"quality":quality,
                  "approval_status":self.content_approval.get(),"reminder_at":self.reminder_at.get().strip(),
                  "notes":"Generated by local content engine"} for target in group_ids]
        ids=save_content_history(self.con,records)
        self.refresh_content_history()
        self.content_status.set(f"Saved {len(ids)} history record(s). Publication still requires manual confirmation.")

    def refresh_content_history(self):
        if not hasattr(self,"history_tree"): return
        for item in self.history_tree.get_children(): self.history_tree.delete(item)
        rows=self.con.execute("""SELECT h.id,COALESCE(c.title,'No campaign'),COALESCE(g.name,'No group'),h.strategy,
            h.version,h.quality_score,h.approval_status,h.published_at,h.enquiries,h.applications,h.qualified_applications
            FROM content_history h LEFT JOIN campaigns c ON c.id=h.campaign_id LEFT JOIN groups g ON g.id=h.group_id
            ORDER BY h.id DESC""").fetchall()
        for row in rows: self.history_tree.insert("","end",iid=str(row[0]),values=row)

    def selected_history_id(self):
        selection=self.history_tree.selection() if hasattr(self,"history_tree") else ()
        return int(selection[0]) if selection else None

    def record_content_publication(self):
        history_id=self.selected_history_id()
        if not history_id:
            messagebox.showwarning("Select history row","Choose a saved content version first."); return
        record_publication(self.con,history_id,self.h_outcome.get())
        self.refresh_content_history()
        self.show_content_recommendations()
        self.content_status.set(f"Publication outcome recorded for history row {history_id}.")

    def update_content_metrics(self):
        history_id=self.selected_history_id()
        if not history_id:
            messagebox.showwarning("Select history row","Choose a saved content version first."); return
        def number(widget):
            try: return max(0,int(widget.get() or 0))
            except ValueError: return 0
        update_metrics(self.con,history_id,number(self.h_enquiries),number(self.h_applications),number(self.h_qualified))
        self.refresh_content_history()
        self.show_content_recommendations()
        self.content_status.set(f"Real results updated for history row {history_id}.")

    def show_content_recommendations(self):
        cid=self.selected_campaign_id()
        result=recommendations(self.con,cid)
        self.recommendation_status.set(result["message"])

    def generate_content_poster(self):
        strategy=self.current_variant().get("strategy") if self.current_variant() else self.strategy_choice.get().split(" — ",1)[0]
        svg=generate_poster_svg(self.get_vacancy(),self.poster_layout.get(),strategy)
        self.current_poster_svg=svg
        folder=ASSET_DIR / "Posters"
        folder.mkdir(parents=True,exist_ok=True)
        svg_path=folder / "latest_recruitment_poster.svg"
        html_path=folder / "latest_recruitment_poster.html"
        save_poster(svg_path,svg)
        html_path.write_text(generate_poster_html(svg),encoding="utf-8")
        self.content_status.set(f"Poster generated: {svg_path}. HTML preview: {html_path}.")

    def open_content_poster(self):
        if not self.current_poster_svg: self.generate_content_poster()
        path=ASSET_DIR / "Posters" / "latest_recruitment_poster.html"
        if path.is_file(): self.open_media_file(str(path))

    def export_content_poster(self):
        if not self.current_poster_svg: self.generate_content_poster()
        path=filedialog.asksaveasfilename(defaultextension=".svg",filetypes=[("SVG poster","*.svg")])
        if not path: return
        save_poster(path,self.current_poster_svg)
        self.content_status.set(f"Poster exported: {path}")

    def selected_campaign_id(self):
        value=self.campaign_choice.get() if hasattr(self,"campaign_choice") else ""
        if value:
            return int(value.split("|",1)[0].strip())
        return self.current_campaign_id

    def selected_campaign_dict(self):
        cid=self.selected_campaign_id()
        if not cid:
            return campaign_dict(("", "", "", ""))
        row=self.con.execute("SELECT * FROM campaigns WHERE id=?",(cid,)).fetchone()
        return campaign_dict(row) if row else campaign_dict(("", "", "", ""))

    def selected_config_group_id(self):
        selection=self.config_tree.selection() if hasattr(self,"config_tree") else ()
        if selection:
            return int(selection[0])
        value=self.group_choice.get()
        if value:
            return int(value.split("|",1)[0].strip())
        return None

    def refresh_group_config(self):
        if not hasattr(self,"config_tree"): return
        for item in self.config_tree.get_children(): self.config_tree.delete(item)
        campaign=self.selected_campaign_dict()
        rows=self.con.execute("SELECT id,name,permission FROM groups WHERE active=1 ORDER BY name").fetchall()
        counts={}
        for gid,name,group_permission in rows:
            config=get_group_config(self.con,gid,group_permission)
            label,reason=calculate_readiness(campaign,config,ASSET_DIR) if campaign.get("id") else ("Campaign not approved","Select or create a saved campaign.")
            counts[label]=counts.get(label,0)+1
            values=("Yes" if config["enabled"] else "No",name,config["permission"],config["category"],
                    config["country"],config["asset_policy"],"Yes" if config["approval_required"] else "No",label,reason)
            self.config_tree.insert("","end",iid=str(gid),values=values,tags=(label,))
        summary=" | ".join(f"{key}: {value}" for key,value in sorted(counts.items())) or "No active groups"
        self.config_status.set(f"Active groups: {len(rows)} • {summary}")

    def on_config_select(self,event=None):
        gid=self.selected_config_group_id()
        if not gid: return
        self.current_group_id=gid
        for value in self.group_choice["values"]:
            if value.startswith(f"{gid} |"):
                self.group_choice.set(value)
                return

    def configure_selected_publish_group(self):
        gid=self.selected_config_group_id()
        if not gid:
            messagebox.showwarning("Select group","Choose a group in the readiness table first."); return
        row=self.con.execute("SELECT name,permission FROM groups WHERE id=?",(gid,)).fetchone()
        config=get_group_config(self.con,gid,row[1])
        dialog=GroupConfigDialog(self.root,row[0],config)
        self.root.wait_window(dialog.top)
        if dialog.result:
            save_group_config(self.con,gid,dialog.result)
            self.refresh_group_config()

    def bulk_configure_groups(self):
        gids=[row[0] for row in self.con.execute("SELECT id FROM groups WHERE active=1 ORDER BY name")]
        if not gids:
            messagebox.showwarning("No groups","Add or import groups first."); return
        dialog=BulkConfigDialog(self.root)
        self.root.wait_window(dialog.top)
        if dialog.result:
            count=bulk_apply_group_config(self.con,gids,dialog.result)
            self.refresh_group_config()
            messagebox.showinfo("Configuration applied",f"Applied settings to {count} active groups.")

    def prepare_selected_configured_group(self):
        if not self.selected_config_group_id():
            messagebox.showwarning("Select group","Choose a group in the readiness table first."); return
        self.on_config_select()
        self.prepare_post()

    def prepare_next_ready_group(self):
        for item in self.config_tree.get_children():
            tags=self.config_tree.item(item,"tags")
            if tags and tags[0] in ("Ready","Approval required"):
                self.config_tree.selection_set(item)
                self.config_tree.focus(item)
                self.on_config_select()
                self.prepare_post()
                return
        messagebox.showinfo("No prepared group","No group is currently Ready or Approval required.")

    def update_asset_status(self):
        cid=self.current_campaign_id
        if not cid:
            self.asset_status.set("Select a saved campaign to attach media.")
            return
        row=self.con.execute("SELECT * FROM campaigns WHERE id=?",(cid,)).fetchone()
        if not row:
            self.asset_status.set("Selected campaign no longer exists.")
            return
        campaign=campaign_dict(row)
        paths=campaign_asset_paths(campaign,ASSET_DIR)
        self.asset_status.set(f"Campaign: {campaign['title']} • Poster: {paths['poster'] or 'none'} • Video: {paths['video'] or 'none'}")

    def attach_campaign_asset(self,kind):
        cid=self.selected_campaign_id() or self.current_campaign_id
        if not cid:
            messagebox.showwarning("Save campaign first","Save or select a campaign before attaching media."); return
        filetypes=[("Poster images","*.png;*.jpg;*.jpeg;*.gif;*.webp;*.bmp"),("All files","*.*")] if kind=="poster" else [("Videos","*.mp4;*.mov;*.webm;*.avi;*.mkv;*.m4v"),("All files","*.*")]
        path=filedialog.askopenfilename(filetypes=filetypes)
        if not path: return
        try:
            relative=copy_campaign_asset(path,ASSET_DIR,cid,kind)
            self.con.execute(f"UPDATE campaigns SET {kind}_path=? WHERE id=?",(relative,cid))
            self.con.commit()
        except Exception as e:
            messagebox.showerror("Media not attached",str(e)); return
        self.current_campaign_id=cid
        self.update_asset_status()
        self.refresh_group_config()
        messagebox.showinfo("Media attached",f"{kind.title()} saved locally for this campaign.")

    def open_campaign_asset(self,kind):
        cid=self.selected_campaign_id() or self.current_campaign_id
        if not cid:
            messagebox.showwarning("No campaign","Select a saved campaign first."); return
        row=self.con.execute("SELECT * FROM campaigns WHERE id=?",(cid,)).fetchone()
        if not row: return
        path=campaign_asset_paths(campaign_dict(row),ASSET_DIR)[kind]
        if not path:
            messagebox.showinfo("No media",f"No {kind} is attached to this campaign."); return
        self.open_media_file(path)

    def open_media_file(self,path):
        try:
            if os.name=="nt":
                os.startfile(path)
            elif sys.platform=="darwin":
                subprocess.Popen(["open",path])
            else:
                subprocess.Popen(["xdg-open",path])
        except Exception as e:
            messagebox.showerror("Could not open media",str(e))

    def clear_campaign_asset(self,kind):
        cid=self.selected_campaign_id() or self.current_campaign_id
        if not cid:
            messagebox.showwarning("No campaign","Select a saved campaign first."); return
        self.con.execute(f"UPDATE campaigns SET {kind}_path='' WHERE id=?",(cid,))
        self.con.commit()
        self.current_campaign_id=cid
        self.update_asset_status()
        self.refresh_group_config()

    def add_group(self):
        d=GroupDialog(self.root)
        self.root.wait_window(d.top)
        if d.result:
            info=normalise_group_url(d.result[1])
            params=(d.result[0],d.result[1],d.result[2],d.result[3],"manual",
                    info.group_key.lower() if info else None,info.group_id if info else "")
            try:
                self.con.execute("""INSERT INTO groups(name,url,permission,notes,source,source_key,facebook_group_id)
                    VALUES(?,?,?,?,?,?,?)""",params)
                self.con.commit(); self.refresh_groups()
            except sqlite3.IntegrityError: messagebox.showerror("Duplicate URL","This group URL is already in your tracker.")

    def import_groups(self):
        self.choose_facebook_import([("CSV files","*.csv")])

    def choose_zip_file(self):
        self.choose_facebook_import([("Facebook ZIP exports","*.zip")])

    def choose_facebook_import(self,filetypes=None):
        types=filetypes or [("Facebook exports","*.zip;*.csv;*.json;*.html;*.htm;*.txt"),("All files","*.*")]
        path=filedialog.askopenfilename(filetypes=types)
        if not path: return
        try:
            result=scan_file(path)
        except Exception as e:
            messagebox.showerror("Could not scan file",str(e)); return
        self.import_status.set(f"Scanned {Path(path).name}: {len(result.records)} candidate record(s), "
                               f"{len(result.unsupported_files)} unsupported file(s), {len(result.warnings)} warning(s).")
        self.preview_facebook_import(result)

    def counts_for(self,prepared,result):
        return {"total":len(prepared),
                "import":sum(1 for item in prepared if item.status=="import"),
                "duplicate":sum(1 for item in prepared if item.status=="duplicate"),
                "invalid":sum(1 for item in prepared if item.status=="invalid"),
                "skipped":sum(1 for item in prepared if item.status=="skip"),
                "high":sum(1 for item in prepared if item.quality_band=="High"),
                "unsupported":len(result.unsupported_files),
                "warnings":len(result.warnings)}

    def batch_info(self,result):
        return {"source_filename":result.source_filename,
                "source_type":result.source_type,
                "sha256":result.sha256,
                "unsupported_files":result.unsupported_files,
                "warnings":result.warnings}

    def refresh_quality_view(self):
        if not hasattr(self,"quality_tree"): return
        for x in self.quality_tree.get_children(): self.quality_tree.delete(x)
        items=sort_by_quality(self.current_prepared)
        if not items:
            self.quality_status.set("No ZIP scanned yet. Choose a ZIP file to rank candidates.")
            return
        minimum=self.min_quality.get()
        shown=[item for item in items if not self.show_only_usable.get() or
               (item.status=="import" and item.quality_score >= minimum)]
        for rank,item in enumerate(shown,start=1):
            values=(rank,item.quality_score,item.quality_band,item.status,item.name,item.url,
                    item.group_id,item.permission,item.quality_reasons)
            self.quality_tree.insert("","end",values=values,tags=(item.quality_band,))
        self.quality_status.set(f"{len(items)} record(s) ranked by quality; showing {len(shown)}. "
                                f"Minimum score {minimum}.")

    def preview_facebook_import(self,result):
        prepared=sort_by_quality(prepare_import(result.records,self.con))
        self.current_scan=result
        self.current_prepared=prepared
        self.refresh_quality_view()
        dialog=ImportPreviewDialog(self.root,prepared,result,self.counts_for(prepared,result))
        self.root.wait_window(dialog.top)
        if not dialog.confirmed: return
        self.finish_import(prepared,result)

    def import_high_quality_only(self):
        if not self.current_scan or not self.current_prepared:
            messagebox.showwarning("No scan","Choose a ZIP file first."); return
        minimum=self.min_quality.get()
        selected=sort_by_quality(mark_low_quality_skipped(self.current_prepared,minimum))
        if not any(item.status=="import" for item in selected):
            messagebox.showinfo("Nothing to import",f"No valid records reached the minimum score of {minimum}."); return
        dialog=ImportPreviewDialog(self.root,selected,self.current_scan,self.counts_for(selected,self.current_scan))
        self.root.wait_window(dialog.top)
        if not dialog.confirmed: return
        self.finish_import(selected,self.current_scan)

    def finish_import(self,prepared,result):
        summary=commit_import(self.con,prepared,self.batch_info(result))
        self.current_scan=None
        self.current_prepared=[]
        self.refresh_quality_view()
        self.refresh_groups(); self.refresh_import_history(); self.refresh_activity()
        detail=(f"Batch #{summary['batch_id']} recorded.\n\n"
                f"Imported: {summary['imported']}\nDuplicates: {summary['duplicate']}\n"
                f"Invalid: {summary['invalid']}\nSkipped low quality: {summary['skipped']}\n"
                f"Unsupported files: {summary['unsupported']}\nWarnings: {summary['warnings']}")
        messagebox.showinfo("Import complete",detail)

    def export_groups(self):
        path=filedialog.asksaveasfilename(defaultextension=".csv",filetypes=[("CSV files","*.csv")])
        if not path:return
        rows=self.con.execute("""SELECT name,url,permission,notes,COALESCE(source,'manual'),COALESCE(facebook_group_id,'')
            FROM groups WHERE active=1""").fetchall()
        with open(path,"w",newline="",encoding="utf-8") as f:
            w=csv.writer(f); w.writerow(["name","url","permission","notes","source","facebook_group_id"]); w.writerows(safe_csv_rows(rows))
        messagebox.showinfo("Exported","Group tracker exported.")

    def selected_group_id(self):
        s=self.group_tree.selection()
        return int(s[0]) if s else None

    def on_group_select(self,event=None):
        self.current_group_id=self.selected_group_id()

    def open_brave_setup(self):
        try:
            open_in_dedicated_brave("https://www.facebook.com/")
            messagebox.showinfo("Brave profile opened",
                "A separate Ruffy Brave profile has opened. Sign in to Facebook manually in that window.\n\n"
                "Your normal Brave profile is not being accessed. The Ruffy profile will keep its own sign-in between launches.")
        except Exception as e:
            messagebox.showerror("Could not open Brave",str(e))

    def open_selected_group(self):
        gid=self.selected_group_id()
        if not gid: messagebox.showwarning("Select a group","Select a group first."); return
        url=self.con.execute("SELECT url FROM groups WHERE id=?",(gid,)).fetchone()[0]
        try:
            open_in_dedicated_brave(url)
        except Exception as e:
            messagebox.showerror("Could not open Brave",str(e))

    def edit_group(self):
        gid=self.selected_group_id()
        if not gid: messagebox.showwarning("Select a group","Select a group first."); return
        row=self.con.execute("SELECT name,url,permission,notes FROM groups WHERE id=?",(gid,)).fetchone()
        d=GroupDialog(self.root,row)
        self.root.wait_window(d.top)
        if d.result:
            info=normalise_group_url(d.result[1])
            try:
                self.con.execute("""UPDATE groups SET name=?,url=?,permission=?,notes=?,source_key=?,facebook_group_id=?
                    WHERE id=?""",(*d.result,info.group_key.lower() if info else None,info.group_id if info else "",gid))
                self.con.commit(); self.refresh_groups()
            except sqlite3.IntegrityError:
                self.con.rollback()
                messagebox.showerror("Duplicate URL","Another group already uses that Facebook group URL.")

    def delete_group(self):
        gid=self.selected_group_id()
        if not gid:return
        if not messagebox.askyesno("Delete group","Remove this group from the local tracker?"):
            return
        deps=self.con.execute("""SELECT
            (SELECT COUNT(*) FROM content_history WHERE group_id=?),
            (SELECT COUNT(*) FROM activity WHERE group_id=?),
            (SELECT COUNT(*) FROM manual_campaign_groups WHERE group_id=?),
            (SELECT COUNT(*) FROM manual_publish_history WHERE group_id=?)""",(gid,gid,gid,gid)).fetchone()
        if any(deps):
            messagebox.showerror("Group has linked records",
                "This group has saved content, publication history or manual campaign links. "
                "Deleting it would lose or orphan records, so no data was changed.")
            return
        try:
            with self.con:
                self.con.execute("UPDATE import_rows SET group_id=NULL WHERE group_id=?",(gid,))
                self.con.execute("DELETE FROM groups WHERE id=?",(gid,))
        except sqlite3.Error as e:
            messagebox.showerror("Could not delete group",str(e)); return
        if self.current_group_id==gid: self.current_group_id=None
        self.refresh_groups(); self.refresh_activity(); self.refresh_import_history()
        self.refresh_manual_campaigns(); self.refresh_manual_groups()

    def save_campaign(self):
        title=self.c_title.get().strip()
        msg=self.c_message.get("1.0","end").strip()
        if not title or not msg:
            messagebox.showwarning("Missing information","Enter a campaign title and advert."); return
        values=(title,msg,self.c_country.get().strip(),self.c_category.get().strip(),
                self.c_vacancy.get().strip(),self.c_start.get().strip(),self.c_end.get().strip(),
                1 if self.c_approved.get()=="Yes" else 0,self.c_status.get())
        exists=None
        if self.current_campaign_id:
            exists=self.con.execute("SELECT id FROM campaigns WHERE id=?",(self.current_campaign_id,)).fetchone()
        if exists:
            self.con.execute("""UPDATE campaigns SET title=?,message=?,target_country=?,target_category=?,
                vacancy_reference=?,start_date=?,end_date=?,approved=?,status=? WHERE id=?""",
                (*values,self.current_campaign_id))
            cid=self.current_campaign_id
            verb="updated"
        else:
            cursor=self.con.execute("""INSERT INTO campaigns(title,message,created_at,target_country,target_category,
                vacancy_reference,start_date,end_date,approved,status)
                VALUES(?,?,?,?,?,?,?,?,?,?)""",
                (*values[:2],datetime.now().strftime("%Y-%m-%d %H:%M"),*values[2:]))
            cid=cursor.lastrowid
            self.current_campaign_id=cid
            verb="saved"
        self.con.commit()
        self.refresh_campaigns()
        self.update_asset_status()
        self.refresh_group_config()
        messagebox.showinfo("Saved",f"Campaign {verb} locally with its configuration.")

    def load_campaign(self,event=None):
        sel=self.c_list.selection()
        if not sel:return
        cid=int(sel[0])
        row=self.con.execute("SELECT * FROM campaigns WHERE id=?",(cid,)).fetchone()
        if not row:return
        campaign=campaign_dict(row)
        self.c_title.delete(0,"end"); self.c_title.insert(0,campaign["title"])
        self.c_message.delete("1.0","end"); self.c_message.insert("1.0",campaign["message"])
        self.c_country.set(campaign["target_country"] or "")
        self.c_category.set(campaign["target_category"] or "")
        self.c_vacancy.set(campaign["vacancy_reference"] or "")
        self.c_start.set(campaign["start_date"] or "")
        self.c_end.set(campaign["end_date"] or "")
        self.c_approved.set("Yes" if campaign["approved"] else "No")
        self.c_status.set(campaign["status"] or "Draft")
        self.current_campaign_id=cid
        self.update_asset_status()

    def delete_campaign(self):
        sel=self.c_list.selection()
        if not sel:return
        cid=int(sel[0])
        if not messagebox.askyesno("Delete campaign","Delete selected saved campaign? Local media files are left in place."):
            return
        deps=self.con.execute("""SELECT
            (SELECT COUNT(*) FROM content_history WHERE campaign_id=?),
            (SELECT COUNT(*) FROM activity WHERE campaign_id=?),
            (SELECT COUNT(*) FROM manual_campaigns WHERE campaign_id=?),
            (SELECT COUNT(*) FROM one_click_campaigns WHERE campaign_id=?)""",(cid,cid,cid,cid)).fetchone()
        if any(deps):
            messagebox.showerror("Campaign has linked records",
                "This campaign has saved content, publication history or manual publisher data. "
                "Deleting it would lose records, so no data was changed.")
            return
        try:
            with self.con:
                self.con.execute("DELETE FROM campaigns WHERE id=?",(cid,))
        except sqlite3.Error as e:
            messagebox.showerror("Could not delete campaign",str(e)); return
        if self.current_campaign_id==cid: self.current_campaign_id=None
        self.refresh_campaigns(); self.refresh_activity(); self.update_asset_status(); self.refresh_group_config()
        self.refresh_manual_campaigns()

    def prepare_post(self):
        c=self.campaign_choice.get(); g=self.group_choice.get()
        if not c or not g: messagebox.showwarning("Select both","Choose a campaign and a group."); return
        cid=int(c.split("|",1)[0].strip()); gid=int(g.split("|",1)[0].strip())
        permission_row=self.con.execute("SELECT permission,url FROM groups WHERE id=?",(gid,)).fetchone()
        campaign_row=self.con.execute("SELECT * FROM campaigns WHERE id=?",(cid,)).fetchone()
        if not permission_row or not campaign_row:
            messagebox.showwarning("Missing record","The selected campaign or group no longer exists."); return
        group_permission,raw_url=permission_row
        info=normalise_group_url(raw_url)
        if not info:
            messagebox.showerror("Invalid group URL","The saved group URL is not a valid Facebook group URL."); return
        url=info.canonical_url
        campaign=campaign_dict(campaign_row)
        config=get_group_config(self.con,gid,group_permission)
        label,reason=calculate_readiness(campaign,config,ASSET_DIR)
        if label=="Restricted":
            messagebox.showerror("Group restricted",reason); return
        if label in ("Campaign not approved","Needs permission","Needs asset","Disabled"):
            if not messagebox.askyesno("Not fully ready",f"{label}: {reason}\n\nPrepare this group anyway?"):
                return
        self.root.clipboard_clear(); self.root.clipboard_append(campaign["message"]); self.root.update()
        try:
            open_in_dedicated_brave(url)
        except Exception as e:
            messagebox.showerror("Could not open Brave",str(e)); return
        assets=campaign_asset_paths(campaign,ASSET_DIR)
        policy=config["asset_policy"]
        if policy=="Poster" and assets["poster"]:
            self.open_media_file(assets["poster"])
        elif policy=="Video" and assets["video"]:
            self.open_media_file(assets["video"])
        elif policy=="Either":
            first=assets["poster"] or assets["video"]
            if first: self.open_media_file(first)
        self.current_campaign_id=cid; self.current_group_id=gid
        messagebox.showinfo("Ready to review",
            f"Readiness: {label}\n\nThe group is open in your dedicated Brave profile and the advert is on your clipboard. "
            "Any attached media has been opened for manual upload.\n\n"
            "Review the rules, paste the advert, upload the media, inspect it and publish manually if permitted. "
            "The app has not posted anything.")

    def save_outcome(self):
        g=self.group_choice.get(); c=self.campaign_choice.get()
        if not g or not c: messagebox.showwarning("Select both","Choose campaign and group."); return
        gid=int(g.split("|",1)[0].strip()); cid=int(c.split("|",1)[0].strip())
        status=self.outcome.get()
        notes=self.post_notes.get().strip()
        self.con.execute("INSERT INTO activity(group_id,campaign_id,status,updated_at,notes) VALUES(?,?,?,?,?)",
            (gid,cid,status,datetime.now().strftime("%Y-%m-%d %H:%M"),notes))
        self.con.commit(); self.post_notes.delete(0,"end"); self.refresh_activity()
        self.current_group_id=gid; self.current_campaign_id=cid
        messagebox.showinfo("Recorded",f"Result recorded: {status}")

    def export_activity(self):
        path=filedialog.asksaveasfilename(defaultextension=".csv",filetypes=[("CSV files","*.csv")])
        if not path:return
        rows=self.con.execute("""SELECT a.updated_at,g.name,c.title,a.status,a.notes
            FROM activity a JOIN groups g ON g.id=a.group_id LEFT JOIN campaigns c ON c.id=a.campaign_id
            ORDER BY a.id DESC""").fetchall()
        with open(path,"w",newline="",encoding="utf-8") as f:
            w=csv.writer(f); w.writerow(["date","group","campaign","status","notes"]); w.writerows(safe_csv_rows(rows))
        messagebox.showinfo("Exported","Activity log exported.")

    def export_import_history(self):
        path=filedialog.asksaveasfilename(defaultextension=".csv",filetypes=[("CSV files","*.csv")])
        if not path:return
        rows=self.con.execute("""SELECT b.id,b.started_at,b.source_filename,r.row_number,r.status,r.name,r.url,
            r.facebook_group_id,r.source_file,r.quality_score,r.quality_band,r.reason,r.group_id
            FROM import_rows r JOIN import_batches b ON b.id=r.batch_id
            ORDER BY b.id DESC,r.row_number""").fetchall()
        with open(path,"w",newline="",encoding="utf-8") as f:
            w=csv.writer(f)
            w.writerow(["batch_id","date","source_file","row","status","name","url","facebook_group_id","import_path","quality_score","quality_band","reason","group_db_id"])
            w.writerows(safe_csv_rows(rows))
        messagebox.showinfo("Exported","Import history exported.")

class ImportPreviewDialog:
    def __init__(self,parent,prepared,result,counts):
        self.confirmed=False
        self.top=tk.Toplevel(parent)
        self.top.title("Import preview • sorted by quality")
        self.top.transient(parent)
        self.top.grab_set()
        self.top.geometry("1100x600")
        frm=ttk.Frame(self.top,padding=12)
        frm.pack(fill="both",expand=True)
        summary=(f"Source: {result.source_filename}\n"
                 f"Candidates: {counts['total']} | High quality: {counts.get('high',0)} | Import: {counts['import']} | "
                 f"Duplicates: {counts['duplicate']} | Invalid: {counts['invalid']} | Skipped: {counts.get('skipped',0)} | "
                 f"Unsupported: {counts['unsupported']} | Warnings: {counts['warnings']}\n"
                 f"Records are sorted highest quality first. SHA-256: {result.sha256}")
        ttk.Label(frm,text=summary,wraplength=950).pack(anchor="w",pady=(0,8))
        if result.unsupported_files:
            ttk.Label(frm,text="Unsupported files: "+", ".join(result.unsupported_files[:6]),foreground="#8a4b08",wraplength=950).pack(anchor="w")
        if result.warnings:
            ttk.Label(frm,text="Warnings: "+"; ".join(result.warnings[:4]),foreground="#8a4b08",wraplength=950).pack(anchor="w",pady=(2,8))
        cols=("rank","score","band","status","name","url","id","permission","why")
        tree=ttk.Treeview(frm,columns=cols,show="headings",height=16)
        for c,w in [("rank",55),("score",65),("band",80),("status",90),("name",180),("url",270),("id",100),("permission",115),("why",360)]:
            tree.heading(c,text=c.title())
            tree.column(c,width=w,anchor="w")
        tree.pack(fill="both",expand=True,pady=8)
        for band,color in [("High","#0a6b2d"),("Usable","#1a5f8a"),("Review","#8a4b08"),("Low","#666666"),("Duplicate","#8a4b08"),("Invalid","#b00020"),("Skipped","#666666")]:
            tree.tag_configure(band,foreground=color)
        for rank,item in enumerate(prepared,start=1):
            why=item.quality_reasons or item.reason
            if item.reason and item.reason not in why:
                why=f"{why}; {item.reason}"
            values=(rank,item.quality_score,item.quality_band,item.status,item.name,item.url,item.group_id,item.permission,why)
            tree.insert("","end",values=values,tags=(item.quality_band,))
        actions=ttk.Frame(frm)
        actions.pack(fill="x")
        ttk.Button(actions,text="Cancel",command=self.top.destroy).pack(side="right",padx=4)
        ttk.Button(actions,text="Confirm import",command=self.confirm).pack(side="right",padx=4)
    def confirm(self):
        self.confirmed=True
        self.top.destroy()

class GroupDialog:
    def __init__(self,parent,values=None):
        self.result=None
        self.top=tk.Toplevel(parent); self.top.title("Group details"); self.top.transient(parent); self.top.grab_set()
        self.top.geometry("540x280")
        vals=values or ("","","Unverified","")
        self.name=tk.StringVar(value=vals[0]); self.url=tk.StringVar(value=vals[1])
        self.permission=tk.StringVar(value=vals[2]); self.notes=tk.StringVar(value=vals[3])
        frm=ttk.Frame(self.top,padding=15); frm.pack(fill="both",expand=True)
        for label,var in [("Group name",self.name),("Facebook group URL",self.url),("Permission status",self.permission),("Notes",self.notes)]:
            ttk.Label(frm,text=label).pack(anchor="w")
            if label=="Permission status":
                ttk.Combobox(frm,textvariable=var,state="readonly",
                    values=["Unverified","Admin approved","Posting allowed","No recruitment posts","Admin approval required"]).pack(fill="x",pady=(0,7))
            else: ttk.Entry(frm,textvariable=var).pack(fill="x",pady=(0,7))
        ttk.Button(frm,text="Save",command=self.save).pack(anchor="e",pady=5)
    def save(self):
        name=self.name.get().strip(); url=self.url.get().strip()
        info=normalise_group_url(url)
        if not name or not info:
            messagebox.showerror("Invalid details","Enter a group name and a valid Facebook group URL."); return
        self.result=(name,info.canonical_url,self.permission.get(),self.notes.get().strip())
        self.top.destroy()

class GroupConfigDialog:
    def __init__(self,parent,group_name,config):
        self.result=None
        self.top=tk.Toplevel(parent)
        self.top.title(f"Publishing setup • {group_name}")
        self.top.transient(parent)
        self.top.grab_set()
        self.top.geometry("560x420")
        frm=ttk.Frame(self.top,padding=15)
        frm.pack(fill="both",expand=True)
        self.enabled=tk.StringVar(value="Yes" if config.get("enabled",1) else "No")
        self.permission=tk.StringVar(value=config.get("permission","Unverified"))
        self.approval=tk.StringVar(value="Yes" if config.get("approval_required",0) else "No")
        self.category=tk.StringVar(value=config.get("category",""))
        self.country=tk.StringVar(value=config.get("country",""))
        self.asset_policy=tk.StringVar(value=config.get("asset_policy","Either"))
        self.notes=tk.StringVar(value=config.get("notes",""))
        rows=[("Enabled",self.enabled,["Yes","No"]),("Posting permission",self.permission,list(PERMISSION_OPTIONS)),
              ("Admin approval needed",self.approval,["Yes","No"]),("Recruitment category",self.category,None),
              ("Target country",self.country,None),("Media expected",self.asset_policy,list(ASSET_POLICIES)),("Notes",self.notes,None)]
        for index,(label,var,options) in enumerate(rows):
            ttk.Label(frm,text=label).grid(row=index,column=0,sticky="w",pady=4)
            if options:
                ttk.Combobox(frm,textvariable=var,state="readonly",values=options,width=42).grid(row=index,column=1,sticky="w",pady=4)
            else:
                ttk.Entry(frm,textvariable=var,width=44).grid(row=index,column=1,sticky="w",pady=4)
        ttk.Label(frm,text="Set permission only after checking the group's rules. Readiness is computed from this setup and the selected campaign.",
                  foreground="#8a4b08",wraplength=500).grid(row=len(rows),column=0,columnspan=2,sticky="w",pady=(10,0))
        ttk.Button(frm,text="Save setup",command=self.save).grid(row=len(rows)+1,column=1,sticky="e",pady=10)
    def save(self):
        self.result={"enabled":self.enabled.get()=="Yes","permission":self.permission.get(),
                     "approval_required":self.approval.get()=="Yes","category":self.category.get().strip(),
                     "country":self.country.get().strip(),"asset_policy":self.asset_policy.get(),
                     "notes":self.notes.get().strip()}
        self.top.destroy()

class BulkConfigDialog:
    def __init__(self,parent):
        self.result=None
        self.top=tk.Toplevel(parent)
        self.top.title("Bulk publishing setup")
        self.top.transient(parent)
        self.top.grab_set()
        self.top.geometry("560x380")
        frm=ttk.Frame(self.top,padding=15)
        frm.pack(fill="both",expand=True)
        ttk.Label(frm,text="Applies to all active groups. You can refine individual groups afterwards.",wraplength=500).pack(anchor="w")
        self.enabled=tk.StringVar(value="Yes")
        self.permission=tk.StringVar(value="Unverified")
        self.approval=tk.StringVar(value="No")
        self.category=tk.StringVar(value="")
        self.country=tk.StringVar(value="Kenya")
        self.asset_policy=tk.StringVar(value="Either")
        self.notes=tk.StringVar(value="")
        rows=[("Enabled",self.enabled,["Yes","No"]),("Posting permission",self.permission,list(PERMISSION_OPTIONS)),
              ("Admin approval needed",self.approval,["Yes","No"]),("Recruitment category",self.category,None),
              ("Target country",self.country,None),("Media expected",self.asset_policy,list(ASSET_POLICIES)),("Notes",self.notes,None)]
        for index,(label,var,options) in enumerate(rows,start=1):
            ttk.Label(frm,text=label).grid(row=index,column=0,sticky="w",pady=4)
            if options:
                ttk.Combobox(frm,textvariable=var,state="readonly",values=options,width=42).grid(row=index,column=1,sticky="w",pady=4)
            else:
                ttk.Entry(frm,textvariable=var,width=44).grid(row=index,column=1,sticky="w",pady=4)
        ttk.Button(frm,text="Apply to all",command=self.save).grid(row=len(rows)+2,column=1,sticky="e",pady=10)
    def save(self):
        self.result={"enabled":self.enabled.get()=="Yes","permission":self.permission.get(),
                     "approval_required":self.approval.get()=="Yes","category":self.category.get().strip(),
                     "country":self.country.get().strip(),"asset_policy":self.asset_policy.get(),
                     "notes":self.notes.get().strip()}
        self.top.destroy()

if __name__=="__main__":
    root=tk.Tk()
    try:
        style=ttk.Style()
        if "vista" in style.theme_names(): style.theme_use("vista")
    except Exception: pass
    RuffyApp(root)
    root.mainloop()

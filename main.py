import calendar
import csv
import html
import json
from datetime import datetime, timedelta
import uuid
import shutil
import sys
import time
import webbrowser
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

APP_VERSION = "5.0"
APP_DIR = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
DATA_FILE = APP_DIR / "ctf_data.json"


def normalize_data(data):
    """Validate and migrate saved data while preserving unknown future fields."""
    if not isinstance(data, dict):
        raise ValueError("The data file must contain a JSON object.")

    list_fields = ("competitions", "challenges", "categories", "sessions",
                   "collections", "learning_paths")
    for field in list_fields:
        data.setdefault(field, [])
        if not isinstance(data[field], list):
            raise ValueError(f"The '{field}' field must be a list.")

    for field in ("competitions", "challenges", "sessions", "learning_paths"):
        if not all(isinstance(item, dict) for item in data[field]):
            raise ValueError(f"The '{field}' list contains an invalid record.")

    if not isinstance(data.get("goals", {}), dict):
        data["goals"] = {}
    data.setdefault("goals", {})
    data["goals"].setdefault("weekly_hours", 5)
    data["goals"].setdefault("daily_minutes", 30)

    if not isinstance(data.get("settings", {}), dict):
        data["settings"] = {}
    data.setdefault("settings", {})
    if data["settings"].get("theme") not in ("Light", "Dark"):
        data["settings"]["theme"] = "Light"

    data["categories"] = [
        item.strip() for item in data["categories"]
        if isinstance(item, str) and item.strip()
    ]
    data["collections"] = list(dict.fromkeys(
        item.strip() for item in data["collections"]
        if isinstance(item, str) and item.strip()
    ))

    for competition in data["competitions"]:
        if not competition.get("id"):
            competition["id"] = uuid.uuid4().hex

    for challenge in data["challenges"]:
        if not challenge.get("id"):
            challenge["id"] = uuid.uuid4().hex
        for field in ("attachments", "tags", "collections", "dependencies"):
            value = challenge.get(field, [])
            if not isinstance(value, list):
                value = []
            challenge[field] = [item for item in value if isinstance(item, str)]
        for field in ("name", "category", "flag", "writeup", "progress",
                      "difficulty", "priority", "next_review", "last_reviewed"):
            if field in challenge and not isinstance(challenge[field], str):
                challenge[field] = str(challenge[field])
        try:
            challenge["points"] = max(0, int(challenge.get("points", 0)))
        except (TypeError, ValueError):
            challenge["points"] = 0
        if not isinstance(challenge.get("review_history", []), list):
            challenge["review_history"] = []

        category = challenge.get("category", "").strip()
        if category and category.casefold() not in {
            item.casefold() for item in data["categories"]
        }:
            data["categories"].append(category)

    for session in data["sessions"]:
        if not session.get("id"):
            session["id"] = uuid.uuid4().hex
        try:
            session["duration"] = max(0, int(session.get("duration", 0)))
        except (TypeError, ValueError):
            session["duration"] = 0
        for field in ("date", "category", "notes", "competition_id"):
            if field in session and not isinstance(session[field], str):
                session[field] = str(session[field])

    for path in data["learning_paths"]:
        if not path.get("id"):
            path["id"] = uuid.uuid4().hex
        if not isinstance(path.get("name", ""), str):
            path["name"] = str(path.get("name", ""))
        if not isinstance(path.get("challenge_ids", []), list):
            path["challenge_ids"] = []
        path["challenge_ids"] = [
            item for item in path["challenge_ids"] if isinstance(item, str)
        ]

    return data


def load_data():
    """Load saved data, applying safe defaults and migrations."""
    empty_data = {
        "competitions": [], "challenges": [], "categories": [], "sessions": [],
        "collections": [], "learning_paths": [],
        "goals": {"weekly_hours": 5, "daily_minutes": 30},
        "settings": {"theme": "Light"}
    }
    if not DATA_FILE.exists():
        return normalize_data(empty_data)

    try:
        with DATA_FILE.open("r", encoding="utf-8") as file:
            return normalize_data(json.load(file))
    except (json.JSONDecodeError, OSError, TypeError, ValueError) as error:
        messagebox.showwarning(
            "Data warning",
            "The data file is invalid or could not be read. Starting with empty data.\n"
            f"Your original file has not been deleted.\n\nDetails: {error}"
        )
        return normalize_data(empty_data)


def create_automatic_backup():
    """Create a timestamped backup and keep only the 10 newest backups."""
    if not DATA_FILE.exists():
        return None

    backup_folder = APP_DIR / "backups"
    backup_folder.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    backup_path = backup_folder / f"ctf_backup_{timestamp}.json"
    shutil.copy2(DATA_FILE, backup_path)

    backups = sorted(
        backup_folder.glob("ctf_backup_*.json"),
        key=lambda path: path.stat().st_mtime,
        reverse=True
    )
    for old_backup in backups[10:]:
        old_backup.unlink()

    return backup_path


def save_data(data):
    """Back up existing data, then safely replace the JSON file."""
    create_automatic_backup()

    temporary_file = DATA_FILE.with_name(DATA_FILE.name + ".tmp")
    try:
        with temporary_file.open("w", encoding="utf-8") as file:
            json.dump(data, file, indent=4)
        temporary_file.replace(DATA_FILE)
    finally:
        if temporary_file.exists():
            temporary_file.unlink()


def enable_windows_dpi_awareness():
    """Tell Windows to render the interface at the monitor's native DPI."""
    if sys.platform != "win32":
        return

    try:
        import ctypes

        # Per-monitor v2 keeps text and controls crisp at 125%, 150%, etc.
        user32 = ctypes.windll.user32
        try:
            user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
            return
        except (AttributeError, OSError):
            pass

        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
            return
        except (AttributeError, OSError):
            pass

        try:
            user32.SetProcessDPIAware()
        except (AttributeError, OSError):
            pass
    except (AttributeError, OSError):
        # DPI APIs are not available on every Windows version.
        pass


class CTFManager:
    def __init__(self, root):
        self.root = root
        self.root.title("CTF Manager")
        screen_width = self.root.winfo_screenwidth()
        screen_height = self.root.winfo_screenheight()
        window_width = min(1440, max(1000, screen_width - 80))
        window_height = min(960, max(640, screen_height - 100))
        window_x = max(0, (screen_width - window_width) // 2)
        window_y = max(0, (screen_height - window_height) // 2)
        self.root.geometry(
            f"{window_width}x{window_height}+{window_x}+{window_y}"
        )
        self.root.minsize(min(1000, window_width), min(640, window_height))
        self.root.configure(background="#f3f5f9")
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.data = load_data()
        self.data.setdefault("settings", {"theme": "Light"})
        self.data["settings"].setdefault("theme", "Light")
        self.configure_styles()
        self.create_interface()
        # Re-apply classic-widget colors and table tags after all widgets exist.
        self.configure_styles()
        self.refresh_lists()

    def configure_styles(self):
        """Apply a complete, consistent application-wide visual theme."""
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass

        palettes = {
    "Light": {
                "background": "#eef2f9", "surface": "#ffffff",
                "surface_alt": "#f3f6fc", "foreground": "#15223a",
                "muted": "#5d6c84", "accent": "#315be8",
                "accent_hover": "#2447c7", "accent_soft": "#e3eaff",
                "border": "#d5deec", "hover": "#e8eef8",
                "pressed": "#dce5f5", "tab": "#e2e9f5",
                "selected": "#d5e1ff", "bar": "#dce4f0",
                "chart": "#4169f5", "success": "#087f5b",
                "success_soft": "#dcf5e9", "danger": "#bd3448",
                "danger_soft": "#ffeaee", "warning": "#98600a",
                "warning_soft": "#fff1d2", "header": "#14213b"
            },
            "Dark": {
                "background": "#0d1420", "surface": "#182437",
                "surface_alt": "#1d2c42", "foreground": "#f1f5fc",
                "muted": "#aab8ce", "accent": "#91adff",
                "accent_hover": "#b0c3ff", "accent_soft": "#2a3d63",
                "border": "#354760", "hover": "#263852",
                "pressed": "#344968", "tab": "#1c2a3e",
                "selected": "#354d78", "bar": "#344760",
                "chart": "#91adff", "success": "#59d6a5",
                "success_soft": "#1c453c", "danger": "#ff8998",
                "danger_soft": "#4a2b3a", "warning": "#f3c36b",
                "warning_soft": "#493b27", "header": "#080f1b"
            }
        }
        theme_name = self.data.get("settings", {}).get("theme", "Light")
        self.colors = palettes.get(theme_name, palettes["Light"])
        c = self.colors
        self.root.configure(background=c["background"])
        self.root.option_add("*Font", ("Segoe UI", 10))
        self.root.option_add("*Toplevel.background", c["background"])
        self.root.option_add("*Listbox.background", c["surface"])
        self.root.option_add("*Listbox.foreground", c["foreground"])
        self.root.option_add("*Listbox.selectBackground", c["accent"])
        self.root.option_add("*Listbox.selectForeground", "#ffffff")
        self.root.option_add("*Text.background", c["surface"])
        self.root.option_add("*Text.foreground", c["foreground"])
        self.root.option_add("*Text.insertBackground", c["foreground"])
        self.root.option_add("*Text.selectBackground", c["accent"])
        self.root.option_add("*Text.selectForeground", "#ffffff")
        self.root.option_add("*Listbox.relief", "flat")
        self.root.option_add("*Listbox.borderWidth", 0)

        style.configure(".", font=("Segoe UI", 10))
        style.configure("TFrame", background=c["background"])
        style.configure("Header.TFrame", background=c["header"])
        style.configure("Surface.TFrame", background=c["surface"])
        style.configure("TLabel", background=c["background"], foreground=c["foreground"])
        style.configure("Muted.TLabel", background=c["background"], foreground=c["muted"])
        style.configure("Header.TLabel", background=c["header"], foreground="#e8eefb")
        style.configure("Brand.TLabel", background=c["header"], foreground="#9db5ff",
                        font=("Segoe UI", 25, "bold"))
        style.configure("PageTitle.TLabel", background=c["background"],
                        foreground=c["foreground"], font=("Segoe UI", 17, "bold"))
        style.configure("Metric.TLabel", background=c["surface"],
                        foreground=c["foreground"], font=("Segoe UI", 22, "bold"))
        style.configure("CardCaption.TLabel", background=c["surface"],
                        foreground=c["muted"], font=("Segoe UI", 9))
        style.configure("Status.TLabel", background=c["surface_alt"],
                        foreground=c["muted"], padding=(18, 9), font=("Segoe UI", 9))
        style.configure("TButton", padding=(12, 8), background=c["surface"],
                        foreground=c["foreground"], bordercolor=c["border"],
                        focusthickness=2, focuscolor=c["accent"], relief="flat")
        style.map("TButton",
                  background=[("disabled", c["surface_alt"]), ("pressed", c["pressed"]),
                              ("active", c["hover"])],
                  foreground=[("disabled", c["muted"])])
        style.configure("Accent.TButton", padding=(15, 9), background=c["accent"],
                        foreground="#ffffff", bordercolor=c["accent"],
                        font=("Segoe UI", 10, "bold"), relief="flat")
        style.map("Accent.TButton",
                  background=[("pressed", c["accent_hover"]), ("active", c["accent_hover"])],
                  foreground=[("disabled", c["muted"])])
        style.configure("Danger.TButton", padding=(12, 8), background=c["danger_soft"],
                        foreground=c["danger"], bordercolor=c["danger_soft"])
        style.map("Danger.TButton", background=[("active", c["danger_soft"])],
                  foreground=[("active", c["danger"])])
        style.configure("Quiet.TButton", padding=(9, 7), background=c["background"],
                        foreground=c["muted"], bordercolor=c["background"])
        style.map("Quiet.TButton", background=[("active", c["hover"])],
                  foreground=[("active", c["foreground"])])
        style.configure("Compact.TButton", padding=(9, 6), font=("Segoe UI", 9))
        style.configure("Compact.TMenubutton", padding=(9, 6),
                        font=("Segoe UI", 9), background=c["surface"],
                        foreground=c["foreground"], bordercolor=c["border"])
        style.map("Compact.TMenubutton",
                  background=[("active", c["hover"])],
                  foreground=[("active", c["foreground"])])
        style.configure("Primary.TButton", padding=(14, 8), background=c["accent"],
                        foreground="#ffffff", bordercolor=c["accent"],
                        font=("Segoe UI", 10, "bold"))
        style.map("Primary.TButton",
                  background=[("pressed", c["accent_hover"]), ("active", c["accent_hover"])],
                  foreground=[("disabled", c["muted"])])

        style.configure("TNotebook", background=c["background"], borderwidth=0,
                        tabmargins=(3, 8, 3, 0))
        style.configure("TNotebook.Tab", padding=(20, 11), background=c["tab"],
                        foreground=c["muted"], borderwidth=0,
                        font=("Segoe UI", 10, "bold"))
        style.map("TNotebook.Tab",
                  background=[("selected", c["surface"]), ("active", c["hover"])],
                  foreground=[("selected", c["accent"]), ("active", c["foreground"])])
        style.configure("TLabelframe", background=c["surface"],
                        bordercolor=c["border"], relief="solid", padding=4)
        style.configure("TLabelframe.Label", background=c["surface"],
                        foreground=c["foreground"], font=("Segoe UI", 10, "bold"))
        style.configure("TEntry", padding=(9, 8), fieldbackground=c["surface"],
                        foreground=c["foreground"], bordercolor=c["border"],
                        insertcolor=c["foreground"])
        style.map("TEntry", bordercolor=[("focus", c["accent"])])
        style.configure("TCombobox", padding=(8, 7), fieldbackground=c["surface"],
                        foreground=c["foreground"], bordercolor=c["border"],
                        arrowcolor=c["muted"])
        style.map("TCombobox", fieldbackground=[("readonly", c["surface"])],
                  foreground=[("readonly", c["foreground"])],
                  selectbackground=[("readonly", c["accent"])],
                  selectforeground=[("readonly", "#ffffff")])
        style.configure("TSpinbox", padding=7, fieldbackground=c["surface"],
                        foreground=c["foreground"], bordercolor=c["border"])
        style.configure("Treeview", rowheight=38, background=c["surface"],
                        fieldbackground=c["surface"], foreground=c["foreground"],
                        bordercolor=c["border"], relief="flat", font=("Segoe UI", 10))
        style.configure("Treeview.Heading", padding=(12, 12),
                        background=c["tab"], foreground=c["foreground"],
                        font=("Segoe UI", 10, "bold"), relief="flat")
        style.map("Treeview.Heading", background=[("active", c["hover"])],
                  foreground=[("active", c["foreground"])])
        style.map("Treeview", background=[("selected", c["selected"])],
                  foreground=[("selected", c["foreground"])])
        style.configure("TScrollbar", background=c["tab"], troughcolor=c["background"],
                        bordercolor=c["background"], arrowcolor=c["muted"],
                        gripcount=0, relief="flat")
        style.configure("TProgressbar", troughcolor=c["tab"], background=c["accent"],
                        bordercolor=c["border"], thickness=11)
        style.configure("TRadiobutton", background=c["background"],
                        foreground=c["foreground"])
        style.map("TRadiobutton", foreground=[("active", c["accent"])])
        style.configure("TCheckbutton", background=c["background"],
                        foreground=c["foreground"])
        style.map("TCheckbutton", foreground=[("active", c["accent"])])
        style.configure("TSeparator", background=c["border"])
        style.configure("AccentLine.TFrame", background=c["accent"])

        for widget in self._walk_widgets(self.root):
            try:
                if isinstance(widget, (tk.Listbox, tk.Text)):
                    widget.configure(background=c["surface"], foreground=c["foreground"],
                                     insertbackground=c["foreground"],
                                     selectbackground=c["accent"],
                                     selectforeground="#ffffff",
                                     highlightthickness=1,
                                     highlightbackground=c["border"],
                                     highlightcolor=c["accent"],
                                     relief="flat", borderwidth=0)
                elif isinstance(widget, tk.Canvas):
                    widget.configure(background=c["background"],
                                     highlightthickness=0)
                elif isinstance(widget, tk.Label):
                    widget.configure(background=c["surface"], foreground=c["foreground"])
            except tk.TclError:
                pass

        for tree_name in ("challenge_list", "session_list", "leaderboard",
                          "category_performance"):
            tree = getattr(self, tree_name, None)
            if tree:
                tree.tag_configure("row_even", background=c["surface"])
                tree.tag_configure("row_odd", background=c["surface_alt"])
                tree.tag_configure("row_solved", foreground=c["success"])
                tree.tag_configure("row_overdue", foreground=c["danger"])

        if hasattr(self, "calendar_day_labels"):
            self.refresh_practice_calendar()
        if hasattr(self, "tools_menu"):
            try:
                self.tools_menu.configure(
                    background=c["surface"], foreground=c["foreground"],
                    activebackground=c["accent"], activeforeground="#ffffff",
                    disabledforeground=c["muted"], borderwidth=0,
                    relief="flat", activeborderwidth=0
                )
            except tk.TclError:
                pass

        if hasattr(self, "analytics_canvases"):
            for key in self.analytics_canvases:
                self.draw_analytics_chart(key)

    def on_close(self):
        """Close the application cleanly."""
        self.root.destroy()

    def _walk_widgets(self, parent):
        """Yield every child widget recursively."""
        for child in parent.winfo_children():
            yield child
            yield from self._walk_widgets(child)

    def create_interface(self):
        header = ttk.Frame(self.root, padding=(28, 20), style="Header.TFrame")
        header.pack(fill="x")
        ttk.Frame(self.root, height=3, style="AccentLine.TFrame").pack(fill="x")

        brand = ttk.Frame(header, style="Header.TFrame")
        brand.pack(side="left", fill="x", expand=True)
        ttk.Label(
            brand, text="CTF MANAGER", style="Brand.TLabel"
        ).pack(anchor="w")
        ttk.Label(
            brand,
            text="Your personal Capture The Flag workspace  •  Version 5.0",
            style="Header.TLabel", font=("Segoe UI", 9)
        ).pack(anchor="w", pady=(3, 0))

        ttk.Button(
            header, text="⚙  Settings", command=self.open_settings,
            style="Quiet.TButton"
        ).pack(side="right", anchor="center")

        notebook = ttk.Notebook(self.root)
        self.main_notebook = notebook
        notebook.pack(fill="both", expand=True, padx=24, pady=(0, 14))
        self.root.bind_all(
            "<MouseWheel>",
            lambda event: self.dashboard_canvas.yview_scroll(
                int(-event.delta / 120), "units"
            ) if hasattr(self, "dashboard_canvas")
            and self.main_notebook.select() == str(self.dashboard_tab) else None
        )

        self.dashboard_tab = ttk.Frame(notebook, padding=15)
        self.competition_tab = ttk.Frame(notebook, padding=15)
        self.challenge_tab = ttk.Frame(notebook, padding=15)
        self.session_tab = ttk.Frame(notebook, padding=15)
        notebook.add(self.dashboard_tab, text="Dashboard")
        notebook.add(self.competition_tab, text="Competitions")
        notebook.add(self.challenge_tab, text="Challenges")
        notebook.add(self.session_tab, text="Practice Sessions")

        self.create_dashboard_tab()
        self.create_competition_tab()
        self.create_challenge_tab()
        self.create_session_tab()

        self.status = ttk.Label(
            self.root, text="●  Ready", anchor="w", style="Status.TLabel"
        )
        self.status.pack(fill="x", side="bottom")

    def open_settings(self):
        """Show application information and common data-management actions."""
        dialog = tk.Toplevel(self.root)
        dialog.title("CTF Manager Settings")
        dialog.geometry("620x570")
        dialog.minsize(540, 420)
        dialog.transient(self.root)

        outer = ttk.Frame(dialog, padding=20)
        outer.pack(fill="both", expand=True)

        ttk.Label(
            outer, text="Application Settings",
            font=("Segoe UI", 18, "bold")
        ).pack(anchor="w")
        ttk.Label(
            outer, text=f"Version {APP_VERSION}  |  Python desktop application"
        ).pack(anchor="w", pady=(3, 16))

        appearance = ttk.LabelFrame(outer, text="Appearance", padding=12)
        appearance.pack(fill="x", pady=(0, 12))
        ttk.Label(
            appearance, text="Choose the application theme:"
        ).pack(side="left")
        theme_var = tk.StringVar(
            value=self.data.get("settings", {}).get("theme", "Light")
        )
        theme_combo = ttk.Combobox(
            appearance, textvariable=theme_var,
            values=["Light", "Dark"], state="readonly", width=12
        )
        theme_combo.pack(side="right")

        def save_theme():
            selected_theme = theme_var.get()
            if selected_theme not in ("Light", "Dark"):
                return
            old_theme = self.data.get("settings", {}).get("theme", "Light")
            self.data.setdefault("settings", {})["theme"] = selected_theme
            try:
                save_data(self.data)
            except OSError as error:
                self.data["settings"]["theme"] = old_theme
                messagebox.showerror(
                    "Theme error", f"Could not save your theme preference:\n{error}",
                    parent=dialog
                )
                theme_var.set(old_theme)
                return
            self.configure_styles()
            self.status.config(text=f"Theme changed to {selected_theme}")
            messagebox.showinfo(
                "Appearance updated",
                "Your theme preference has been saved.",
                parent=dialog
            )

        ttk.Button(
            appearance, text="Apply Theme", command=save_theme
        ).pack(side="right", padx=(8, 10))

        storage = ttk.LabelFrame(outer, text="Local storage", padding=12)
        storage.pack(fill="x", pady=(0, 12))
        ttk.Label(
            storage, text="Application folder",
            font=("Segoe UI", 9, "bold")
        ).pack(anchor="w")
        ttk.Label(
            storage, text=str(APP_DIR), wraplength=550
        ).pack(anchor="w", pady=(3, 9))
        ttk.Label(
            storage,
            text="Your data file: ctf_data.json\nAutomatic backups: backups/\nChallenge files: attachments/",
            justify="left"
        ).pack(anchor="w")
        ttk.Button(
            storage, text="Open Application Folder",
            command=self.open_application_folder
        ).pack(anchor="w", pady=(10, 0))

        backup = ttk.LabelFrame(outer, text="Backup and restore", padding=12)
        backup.pack(fill="x", pady=(0, 12))
        ttk.Label(
            backup,
            text="Create a portable JSON backup or restore one you created earlier.",
            wraplength=550
        ).pack(anchor="w", pady=(0, 8))
        backup_actions = ttk.Frame(backup)
        backup_actions.pack(anchor="w")
        ttk.Button(
            backup_actions, text="Create Backup",
            command=self.create_backup
        ).pack(side="left", padx=(0, 8))
        ttk.Button(
            backup_actions, text="Restore Backup",
            command=self.restore_backup
        ).pack(side="left")

        about = ttk.LabelFrame(outer, text="About and privacy", padding=12)
        about.pack(fill="x")
        ttk.Label(
            about,
            text=(
                f"Competitions: {len(self.data.get('competitions', []))}    "
                f"Challenges: {len(self.data.get('challenges', []))}    "
                f"Practice sessions: {len(self.data.get('sessions', []))}"
            )
        ).pack(anchor="w")
        ttk.Label(
            about,
            text="CTF Manager stores your records locally. Your data is not automatically uploaded to GitHub or a cloud service.",
            wraplength=550
        ).pack(anchor="w", pady=(6, 0))

        ttk.Button(
            outer, text="Close", command=dialog.destroy
        ).pack(anchor="e", pady=(14, 0))

    def open_application_folder(self):
        """Open the folder containing the app and its local data."""
        try:
            if sys.platform == "win32":
                import os
                os.startfile(str(APP_DIR))
            else:
                webbrowser.open(APP_DIR.as_uri())
        except OSError as error:
            messagebox.showerror(
                "Could not open folder",
                f"Open this folder manually:\\n{APP_DIR}\\n\\n{error}",
                parent=self.root
            )

    def create_dashboard_tab(self):
        """Create a scrollable statistics dashboard."""
        scroll_host = ttk.Frame(self.dashboard_tab)
        scroll_host.pack(fill="both", expand=True)
        self.dashboard_canvas = tk.Canvas(
            scroll_host, highlightthickness=0, bd=0,
            background=self.colors["background"]
        )
        dashboard_scroll = ttk.Scrollbar(
            scroll_host, orient="vertical",
            command=self.dashboard_canvas.yview
        )
        self.dashboard_canvas.configure(yscrollcommand=dashboard_scroll.set)
        dashboard_scroll.pack(side="right", fill="y")
        self.dashboard_canvas.pack(side="left", fill="both", expand=True)

        self.dashboard_content = ttk.Frame(self.dashboard_canvas, padding=15)
        self.dashboard_window = self.dashboard_canvas.create_window(
            (0, 0), window=self.dashboard_content, anchor="nw"
        )

        def update_dashboard_scroll_region(event=None):
            self.dashboard_canvas.configure(
                scrollregion=self.dashboard_canvas.bbox("all")
            )

        def resize_dashboard_content(event):
            self.dashboard_canvas.itemconfigure(
                self.dashboard_window, width=event.width
            )

        self.dashboard_content.bind(
            "<Configure>", update_dashboard_scroll_region
        )
        self.dashboard_canvas.bind(
            "<Configure>", resize_dashboard_content
        )

        heading = ttk.Frame(self.dashboard_content)
        heading.pack(fill="x", pady=(0, 14))

        ttk.Label(
            heading, text="Your CTF Overview",
            font=("Segoe UI", 16, "bold")
        ).pack(side="left")

        action_buttons = ttk.Frame(heading)
        action_buttons.pack(side="right")

        ttk.Button(
            action_buttons, text="Restore Backup",
            command=self.restore_backup
        ).pack(side="right", padx=(8, 0))

        ttk.Button(
            action_buttons, text="Create Backup",
            command=self.create_backup
        ).pack(side="right", padx=(8, 0))

        ttk.Button(
            action_buttons, text="Export CSV",
            command=self.export_csv
        ).pack(side="right")

        ttk.Button(
            action_buttons, text="Export Report",
            command=self.export_report
        ).pack(side="right", padx=(8, 0))

        cards = ttk.Frame(self.dashboard_content)
        cards.pack(fill="x")

        self.stat_values = {}
        statistics = [
            ("Competitions", "competitions"),
            ("Total challenges", "challenges"),
            ("Flags captured", "captured"),
            ("Points earned", "points")
        ]

        for column, (label, key) in enumerate(statistics):
            card = ttk.LabelFrame(cards, text=label, padding=12)
            card.grid(row=0, column=column, sticky="nsew", padx=5)
            cards.columnconfigure(column, weight=1)

            value = ttk.Label(
                card, text="0", font=("Segoe UI", 20, "bold")
            )
            value.pack()
            self.stat_values[key] = value


        goals_frame = ttk.LabelFrame(
            self.dashboard_content, text="Study goals", padding=12
        )
        goals_frame.pack(fill="x", pady=(14, 0))

        goal_header = ttk.Frame(goals_frame)
        goal_header.pack(fill="x")
        ttk.Label(
            goal_header, text="Your practice targets",
            font=("Segoe UI", 11, "bold")
        ).pack(side="left")
        ttk.Button(
            goal_header, text="Edit Goals", command=self.edit_study_goals
        ).pack(side="right")

        self.goal_summary = ttk.Label(
            goals_frame, text="Today: 0 / 30 minutes"
        )
        self.goal_summary.pack(anchor="w", pady=(8, 3))
        self.daily_goal_bar = ttk.Progressbar(
            goals_frame, orient="horizontal", mode="determinate", maximum=100
        )
        self.daily_goal_bar.pack(fill="x")

        self.weekly_goal_summary = ttk.Label(
            goals_frame, text="This week: 0.0 / 5.0 hours"
        )
        self.weekly_goal_summary.pack(anchor="w", pady=(9, 3))
        self.weekly_goal_bar = ttk.Progressbar(
            goals_frame, orient="horizontal", mode="determinate", maximum=100
        )
        self.weekly_goal_bar.pack(fill="x")

        challenge_insights = ttk.LabelFrame(
            self.dashboard_content, text="Personal challenge performance", padding=10
        )
        challenge_insights.pack(fill="x", pady=(14, 0))

        insight_cards = ttk.Frame(challenge_insights)
        insight_cards.pack(fill="x")
        self.challenge_performance_values = {}
        challenge_stats = [
            ("Solved", "solved"),
            ("Success rate", "success_rate"),
            ("Unsolved", "unsolved"),
            ("Average points per solve", "average_points")
        ]
        for column, (label, key) in enumerate(challenge_stats):
            card = ttk.Frame(insight_cards, padding=7)
            card.grid(row=0, column=column, sticky="nsew", padx=4)
            insight_cards.columnconfigure(column, weight=1)
            ttk.Label(card, text=label).pack()
            value = ttk.Label(card, text="0", font=("Segoe UI", 15, "bold"))
            value.pack()
            self.challenge_performance_values[key] = value

        category_frame = ttk.LabelFrame(
            challenge_insights, text="Category performance", padding=5
        )
        category_frame.pack(fill="x", pady=(8, 0))
        category_columns = ("category", "total", "solved", "rate")
        self.category_performance = ttk.Treeview(
            category_frame, columns=category_columns, show="headings", height=4
        )
        category_headings = {
            "category": ("Category", 250),
            "total": ("Challenges", 100),
            "solved": ("Solved", 90),
            "rate": ("Success rate", 110)
        }
        for column, (label, width) in category_headings.items():
            self.category_performance.heading(column, text=label)
            self.category_performance.column(
                column, width=width,
                anchor="w" if column == "category" else "center"
            )
        category_scroll = ttk.Scrollbar(
            category_frame, orient="vertical",
            command=self.category_performance.yview
        )
        self.category_performance.configure(yscrollcommand=category_scroll.set)
        self.category_performance.pack(side="left", fill="both", expand=True)
        category_scroll.pack(side="right", fill="y")

        intelligence_frame = ttk.LabelFrame(
            challenge_insights, text="CTF intelligence", padding=9
        )
        intelligence_frame.pack(fill="x", pady=(9, 0))
        self.intelligence_values = {}
        intelligence_items = [
            ("Strongest category", "strongest"),
            ("Needs most work", "weakest"),
            ("Average tracked solve time", "average_time"),
            ("Practice this week", "weekly_practice")
        ]
        for column, (label, key) in enumerate(intelligence_items):
            item_frame = ttk.Frame(intelligence_frame, padding=5)
            item_frame.grid(row=0, column=column, sticky="nsew", padx=3)
            intelligence_frame.columnconfigure(column, weight=1)
            ttk.Label(item_frame, text=label, wraplength=145).pack()
            value = ttk.Label(
                item_frame, text="—", font=("Segoe UI", 11, "bold"),
                wraplength=150
            )
            value.pack(pady=(3, 0))
            self.intelligence_values[key] = value

        performance_frame = ttk.LabelFrame(
            self.dashboard_content, text="Competition performance", padding=12
        )
        performance_frame.pack(fill="x", pady=(14, 0))

        performance_cards = ttk.Frame(performance_frame)
        performance_cards.pack(fill="x")

        self.performance_values = {}
        performance_stats = [
            ("Completed", "completed"),
            ("Best rank", "best_rank"),
            ("Average rank", "average_rank")
        ]
        for column, (label, key) in enumerate(performance_stats):
            card = ttk.Frame(performance_cards, padding=8)
            card.grid(row=0, column=column, sticky="nsew", padx=5)
            performance_cards.columnconfigure(column, weight=1)
            ttk.Label(card, text=label).pack()
            value = ttk.Label(
                card, text="—", font=("Segoe UI", 16, "bold")
            )
            value.pack()
            self.performance_values[key] = value

        leaderboard_frame = ttk.LabelFrame(
            performance_frame, text="Competition leaderboard", padding=6
        )
        leaderboard_frame.pack(fill="both", expand=True, pady=(10, 0))

        leaderboard_columns = ("rank", "competition", "status", "teams", "solved", "points")
        self.leaderboard = ttk.Treeview(
            leaderboard_frame, columns=leaderboard_columns, show="headings", height=5
        )
        headings = {
            "rank": ("Rank", 65), "competition": ("Competition", 210),
            "status": ("Status", 100), "teams": ("Teams", 75),
            "solved": ("Solved", 75), "points": ("Points", 80)
        }
        for column, (label, width) in headings.items():
            self.leaderboard.heading(
                column, text=label,
                command=lambda col=column: self.sort_leaderboard(col)
            )
            self.leaderboard.column(
                column, width=width,
                anchor="center" if column != "competition" else "w"
            )
        leaderboard_scroll = ttk.Scrollbar(
            leaderboard_frame, orient="vertical", command=self.leaderboard.yview
        )
        self.leaderboard.configure(yscrollcommand=leaderboard_scroll.set)
        self.leaderboard.pack(side="left", fill="both", expand=True)
        leaderboard_scroll.pack(side="right", fill="y")
        self.leaderboard_sort_column = "rank"
        self.leaderboard_sort_reverse = False

        analytics_frame = ttk.LabelFrame(
            self.dashboard_content, text="Challenge analytics", padding=10
        )
        analytics_frame.pack(fill="both", expand=True, pady=(18, 0))

        self.analytics_canvases = {}
        chart_types = [
            ("category", "Challenges by category"),
            ("progress", "Progress distribution"),
            ("difficulty", "Difficulty distribution")
        ]
        for column, (key, title) in enumerate(chart_types):
            chart_frame = ttk.LabelFrame(analytics_frame, text=title, padding=6)
            chart_frame.grid(row=0, column=column, sticky="nsew", padx=5, pady=5)
            analytics_frame.columnconfigure(column, weight=1)
            canvas = tk.Canvas(
                chart_frame, height=230, highlightthickness=0,
                background=self.root.cget("background")
            )
            canvas.pack(fill="both", expand=True)
            canvas.bind(
                "<Configure>",
                lambda event, chart_key=key: self.draw_analytics_chart(chart_key)
            )
            self.analytics_canvases[key] = canvas

        self.analytics_data = {"category": {}, "progress": {}, "difficulty": {}}


    def edit_study_goals(self):
        """Edit weekly and daily practice targets."""
        goals = self.data.setdefault(
            "goals", {"weekly_hours": 5, "daily_minutes": 30}
        )
        dialog = tk.Toplevel(self.root)
        dialog.title("Edit Study Goals")
        dialog.transient(self.root)
        dialog.grab_set()
        dialog.resizable(False, False)
        frame = ttk.Frame(dialog, padding=18)
        frame.pack(fill="both", expand=True)

        ttk.Label(frame, text="Weekly practice goal (hours)").grid(
            row=0, column=0, sticky="w", pady=7
        )
        weekly_entry = ttk.Entry(frame, width=18)
        weekly_entry.grid(row=0, column=1, pady=7)
        weekly_entry.insert(0, str(goals.get("weekly_hours", 5)))

        ttk.Label(frame, text="Daily practice target (minutes)").grid(
            row=1, column=0, sticky="w", pady=7
        )
        daily_entry = ttk.Entry(frame, width=18)
        daily_entry.grid(row=1, column=1, pady=7)
        daily_entry.insert(0, str(goals.get("daily_minutes", 30)))

        def save_goals():
            try:
                weekly_hours = float(weekly_entry.get().strip())
                daily_minutes = int(daily_entry.get().strip())
                if weekly_hours <= 0 or daily_minutes <= 0:
                    raise ValueError
            except ValueError:
                messagebox.showwarning(
                    "Invalid goals",
                    "Enter a positive weekly hour goal and a positive whole-number daily target.",
                    parent=dialog
                )
                return

            previous = dict(goals)
            goals["weekly_hours"] = weekly_hours
            goals["daily_minutes"] = daily_minutes
            if self.save_and_refresh():
                self.status.config(text="Study goals updated.")
                dialog.destroy()
            else:
                goals.update(previous)

        buttons = ttk.Frame(frame)
        buttons.grid(row=2, column=1, sticky="e", pady=(12, 0))
        ttk.Button(buttons, text="Cancel", command=dialog.destroy).pack(side="right", padx=(8, 0))
        ttk.Button(buttons, text="Save Goals", command=save_goals).pack(side="right")

    def refresh_study_goals(self):
        """Calculate today's and this week's practice against saved targets."""
        goals = self.data.setdefault(
            "goals", {"weekly_hours": 5, "daily_minutes": 30}
        )
        today = datetime.now().date()
        week_start = today - timedelta(days=today.weekday())
        today_minutes = 0
        week_minutes = 0

        for session in self.data.get("sessions", []):
            try:
                session_day = datetime.strptime(
                    session.get("date", ""), "%Y-%m-%d"
                ).date()
                duration = int(session.get("duration", 0))
            except (TypeError, ValueError):
                continue
            if session_day == today:
                today_minutes += duration
            if week_start <= session_day <= today:
                week_minutes += duration

        daily_target = max(1, int(goals.get("daily_minutes", 30)))
        weekly_target = max(0.01, float(goals.get("weekly_hours", 5)))
        weekly_target_minutes = weekly_target * 60

        self.goal_summary.config(
            text=f"Today: {today_minutes} / {daily_target} minutes"
        )
        self.daily_goal_bar["value"] = min(
            100, today_minutes / daily_target * 100
        )
        self.weekly_goal_summary.config(
            text=f"This week: {week_minutes / 60:.1f} / {weekly_target:.1f} hours"
        )
        self.weekly_goal_bar["value"] = min(
            100, week_minutes / weekly_target_minutes * 100
        )

    def refresh_dashboard(self):
        """Recalculate and display statistics from saved records."""
        self.refresh_study_goals()
        challenges = self.data["challenges"]
        captured = [
            challenge for challenge in challenges if challenge.get("flag", "").strip()
        ]
        points_earned = sum(
            int(challenge.get("points", 0)) for challenge in captured
        )

        self.stat_values["competitions"].config(
            text=str(len(self.data["competitions"]))
        )
        self.stat_values["challenges"].config(text=str(len(challenges)))
        self.stat_values["captured"].config(text=str(len(captured)))
        self.stat_values["points"].config(text=str(points_earned))

        def is_solved(challenge):
            return (
                challenge.get("progress") == "Solved"
                or bool(challenge.get("flag", "").strip())
            )

        solved_challenges = [challenge for challenge in challenges if is_solved(challenge)]
        unsolved_count = len(challenges) - len(solved_challenges)
        success_rate = (
            len(solved_challenges) / len(challenges) * 100 if challenges else 0
        )
        average_points = (
            sum(int(challenge.get("points", 0)) for challenge in solved_challenges)
            / len(solved_challenges) if solved_challenges else 0
        )

        self.challenge_performance_values["solved"].config(
            text=str(len(solved_challenges))
        )
        self.challenge_performance_values["success_rate"].config(
            text=f"{success_rate:.1f}%"
        )
        self.challenge_performance_values["unsolved"].config(
            text=str(unsolved_count)
        )
        self.challenge_performance_values["average_points"].config(
            text=f"{average_points:.1f}"
        )

        category_performance = {}
        for challenge in challenges:
            category = challenge.get("category", "").strip() or "Uncategorised"
            stats = category_performance.setdefault(category, {"total": 0, "solved": 0})
            stats["total"] += 1
            if is_solved(challenge):
                stats["solved"] += 1

        self.category_performance.delete(*self.category_performance.get_children())
        for category, stats in sorted(
            category_performance.items(),
            key=lambda item: (-item[1]["total"], item[0].casefold())
        ):
            rate = stats["solved"] / stats["total"] * 100
            self.category_performance.insert(
                "", tk.END,
                tags=("row_even" if len(self.category_performance.get_children()) % 2 == 0 else "row_odd",),
                values=(category, stats["total"], stats["solved"], f"{rate:.1f}%")
            )

        # Compare category success rates to identify strengths and gaps.
        if category_performance:
            strongest = max(
                category_performance.items(),
                key=lambda item: (
                    item[1]["solved"] / item[1]["total"],
                    item[1]["solved"], item[0].casefold()
                )
            )
            weakest = min(
                category_performance.items(),
                key=lambda item: (
                    item[1]["solved"] / item[1]["total"],
                    -item[1]["total"], item[0].casefold()
                )
            )
            self.intelligence_values["strongest"].config(
                text=f"{strongest[0]} ({strongest[1]['solved']}/{strongest[1]['total']})"
            )
            self.intelligence_values["weakest"].config(
                text=f"{weakest[0]} ({weakest[1]['solved']}/{weakest[1]['total']})"
            )
        else:
            self.intelligence_values["strongest"].config(text="—")
            self.intelligence_values["weakest"].config(text="—")

        # Timer-created sessions use a consistent note prefix and challenge name.
        timed_challenge_minutes = {}
        for session in self.data.get("sessions", []):
            note = session.get("notes", "")
            prefix = "Timed practice: "
            if not note.startswith(prefix):
                continue
            challenge_name = note[len(prefix):].strip()
            if not challenge_name:
                continue
            try:
                minutes = int(session.get("duration", 0))
            except (TypeError, ValueError):
                continue
            timed_challenge_minutes[challenge_name] = (
                timed_challenge_minutes.get(challenge_name, 0) + minutes
            )

        if timed_challenge_minutes:
            average_minutes = (
                sum(timed_challenge_minutes.values()) /
                len(timed_challenge_minutes)
            )
            hours, minutes = divmod(round(average_minutes), 60)
            average_text = f"{hours}h {minutes:02d}m" if hours else f"{minutes} min"
            self.intelligence_values["average_time"].config(text=average_text)
        else:
            self.intelligence_values["average_time"].config(text="No timer data")

        today = datetime.now().date()
        week_start = today - timedelta(days=6)
        weekly_practice = 0
        for session in self.data.get("sessions", []):
            try:
                session_day = datetime.strptime(
                    session.get("date", ""), "%Y-%m-%d"
                ).date()
                duration = int(session.get("duration", 0))
            except (TypeError, ValueError):
                continue
            if week_start <= session_day <= today:
                weekly_practice += duration
        self.intelligence_values["weekly_practice"].config(
            text=f"{weekly_practice / 60:.1f} hours"
        )

        completed = [
            competition for competition in self.data["competitions"]
            if competition.get("status") == "Completed"
        ]
        ranked_competitions = []
        for competition in self.data["competitions"]:
            rank = competition.get("final_rank")
            if rank not in ("", None):
                try:
                    ranked_competitions.append((competition, int(rank)))
                except (TypeError, ValueError):
                    continue

        best_rank = min((rank for _, rank in ranked_competitions), default=None)
        average_rank = (
            sum(rank for _, rank in ranked_competitions) / len(ranked_competitions)
            if ranked_competitions else None
        )
        self.performance_values["completed"].config(text=str(len(completed)))
        self.performance_values["best_rank"].config(
            text=str(best_rank) if best_rank is not None else "—"
        )
        self.performance_values["average_rank"].config(
            text=f"{average_rank:.1f}" if average_rank is not None else "—"
        )

        self.leaderboard.delete(*self.leaderboard.get_children())
        leaderboard_rows = []
        for competition in self.data["competitions"]:
            rank = competition.get("final_rank")
            if rank in ("", None):
                continue
            try:
                rank_number = int(rank)
            except (TypeError, ValueError):
                continue
            leaderboard_rows.append((
                rank_number,
                competition.get("name", "Unnamed competition"),
                competition.get("status", "Planned"),
                competition.get("total_teams") or "—",
                competition.get("solved_count") or "—",
                competition.get("total_points") or "—"
            ))

        leaderboard_rows.sort(key=lambda row: (row[0], str(row[1]).lower()))
        for index, row in enumerate(leaderboard_rows):
            self.leaderboard.insert(
                "", tk.END, tags=("row_even" if index % 2 == 0 else "row_odd",),
                values=row
            )

        categories = {}
        progress_counts = {}
        difficulty_counts = {}
        for challenge in challenges:
            category = challenge.get("category", "").strip() or "Uncategorised"
            categories[category] = categories.get(category, 0) + 1

            progress = challenge.get("progress")
            if not progress:
                progress = "Solved" if challenge.get("flag", "").strip() else "Not Started"
            progress_counts[progress] = progress_counts.get(progress, 0) + 1

            difficulty = challenge.get("difficulty", "Medium") or "Medium"
            difficulty_counts[difficulty] = difficulty_counts.get(difficulty, 0) + 1

        self.analytics_data = {
            "category": categories,
            "progress": progress_counts,
            "difficulty": difficulty_counts
        }
        for chart_key in self.analytics_canvases:
            self.draw_analytics_chart(chart_key)

    def sort_leaderboard(self, column):
        """Sort the leaderboard by the selected column."""
        columns = {
            "rank": 0, "competition": 1, "status": 2,
            "teams": 3, "solved": 4, "points": 5
        }
        index = columns[column]
        rows = [
            self.leaderboard.item(item_id, "values")
            for item_id in self.leaderboard.get_children()
        ]

        def sort_value(row):
            value = row[index]
            if column in ("rank", "teams", "solved", "points"):
                try:
                    return (0, float(value))
                except (TypeError, ValueError):
                    return (1, 0)
            return (0, str(value).lower())

        if self.leaderboard_sort_column == column:
            reverse = not self.leaderboard_sort_reverse
        else:
            reverse = column == "points"
        rows.sort(key=sort_value, reverse=reverse)
        self.leaderboard_sort_column = column
        self.leaderboard_sort_reverse = reverse

        self.leaderboard.delete(*self.leaderboard.get_children())
        for index, row in enumerate(rows):
            self.leaderboard.insert(
                "", tk.END, tags=("row_even" if index % 2 == 0 else "row_odd",),
                values=row
            )

    def draw_analytics_chart(self, chart_key):
        """Draw a compact horizontal bar chart on a Tkinter Canvas."""
        canvas = self.analytics_canvases[chart_key]
        colors = getattr(self, "colors", {})
        canvas.configure(background=colors.get("background", "#f3f5f9"))
        canvas.delete("all")
        values = self.analytics_data.get(chart_key, {})
        if not values:
            canvas.create_text(
                12, 35, anchor="w", text="No challenge data yet.",
                font=("Segoe UI", 9),
                fill=colors.get("foreground", "#172033")
            )
            return

        if chart_key == "category":
            items = sorted(values.items(), key=lambda item: (-item[1], item[0].lower()))[:8]
        elif chart_key == "progress":
            order = ["Not Started", "In Progress", "Stuck", "Solved"]
            items = [(name, values[name]) for name in order if name in values]
            items += [(name, count) for name, count in values.items() if name not in order]
        else:
            order = ["Easy", "Medium", "Hard", "Insane"]
            items = [(name, values[name]) for name in order if name in values]
            items += [(name, count) for name, count in values.items() if name not in order]

        width = max(canvas.winfo_width(), 180)
        row_height = 27
        label_width = min(105, max(70, width // 3))
        bar_left = label_width + 8
        bar_right = width - 28
        bar_width = max(20, bar_right - bar_left)
        maximum = max(count for _, count in items)

        for index, (name, count) in enumerate(items):
            y = 15 + index * row_height
            display_name = name if len(name) <= 15 else name[:13] + "…"
            canvas.create_text(
                3, y + 7, anchor="w", text=display_name,
                font=("Segoe UI", 8),
                fill=colors.get("foreground", "#172033")
            )
            filled = (count / maximum) * bar_width if maximum else 0
            canvas.create_rectangle(
                bar_left, y, bar_left + bar_width, y + 14,
                fill=colors.get("bar", "#e5e7eb"), outline=""
            )
            if filled > 0:
                canvas.create_rectangle(
                    bar_left, y, bar_left + filled, y + 14,
                    fill=colors.get("chart", "#3b82f6"), outline=""
                )
            canvas.create_text(
                width - 4, y + 7, anchor="e", text=str(count),
                font=("Segoe UI", 8, "bold"),
                fill=colors.get("foreground", "#172033")
            )

    def manage_categories(self):
        """Add, rename, or remove saved challenge categories."""
        dialog = tk.Toplevel(self.root)
        dialog.title("Manage Categories")
        dialog.transient(self.root)
        dialog.grab_set()
        dialog.geometry("420x460")
        dialog.minsize(360, 380)

        frame = ttk.Frame(dialog, padding=16)
        frame.pack(fill="both", expand=True)

        ttk.Label(
            frame, text="Your challenge categories",
            font=("Segoe UI", 11, "bold")
        ).pack(anchor="w", pady=(0, 8))

        category_list = tk.Listbox(frame, height=12, exportselection=False)
        category_list.pack(fill="both", expand=True)

        name_var = tk.StringVar()
        name_entry = ttk.Entry(frame, textvariable=name_var)
        name_entry.pack(fill="x", pady=8)

        def refresh_category_list(select_name=None):
            category_list.delete(0, tk.END)
            categories = sorted(
                self.data.setdefault("categories", []), key=str.casefold
            )
            for category in categories:
                category_list.insert(tk.END, category)
                if select_name and category.casefold() == select_name.casefold():
                    category_list.selection_set(tk.END)
                    category_list.see(tk.END)

        def add_category():
            name = name_var.get().strip()
            if not name:
                messagebox.showwarning(
                    "Category required", "Enter a category name.", parent=dialog
                )
                return
            categories = self.data.setdefault("categories", [])
            if name.casefold() in {item.casefold() for item in categories}:
                messagebox.showinfo(
                    "Already exists", "That category is already in your list.",
                    parent=dialog
                )
                return
            categories.append(name)
            if self.save_and_refresh():
                refresh_category_list(name)
                name_var.set("")
                self.status.config(text=f"Added category: {name}")

        def rename_category():
            selected = category_list.curselection()
            new_name = name_var.get().strip()
            if not selected:
                messagebox.showinfo(
                    "Select a category", "Choose a category to rename.", parent=dialog
                )
                return
            if not new_name:
                messagebox.showwarning(
                    "Category required", "Enter the new category name.", parent=dialog
                )
                return
            old_name = category_list.get(selected[0])
            categories = self.data["categories"]
            if new_name.casefold() != old_name.casefold() and new_name.casefold() in {
                item.casefold() for item in categories
            }:
                messagebox.showinfo(
                    "Already exists", "A category with that name already exists.",
                    parent=dialog
                )
                return

            categories[categories.index(old_name)] = new_name
            for challenge in self.data["challenges"]:
                if challenge.get("category", "").strip().casefold() == old_name.casefold():
                    challenge["category"] = new_name

            if self.save_and_refresh():
                refresh_category_list(new_name)
                name_var.set("")
                self.status.config(text=f"Renamed category: {old_name} → {new_name}")

        def delete_category():
            selected = category_list.curselection()
            if not selected:
                messagebox.showinfo(
                    "Select a category", "Choose a category to delete.", parent=dialog
                )
                return
            name = category_list.get(selected[0])
            if not messagebox.askyesno(
                "Delete category",
                f"Delete '{name}'? Challenges using it will become 'Uncategorised'.",
                parent=dialog
            ):
                return

            self.data["categories"] = [
                item for item in self.data["categories"]
                if item.casefold() != name.casefold()
            ]
            for challenge in self.data["challenges"]:
                if challenge.get("category", "").strip().casefold() == name.casefold():
                    challenge["category"] = "Uncategorised"

            if self.save_and_refresh():
                refresh_category_list()
                name_var.set("")
                self.status.config(text=f"Deleted category: {name}")

        def select_category(event=None):
            selected = category_list.curselection()
            if selected:
                name_var.set(category_list.get(selected[0]))

        category_list.bind("<<ListboxSelect>>", select_category)

        buttons = ttk.Frame(frame)
        buttons.pack(fill="x", pady=(4, 0))
        ttk.Button(buttons, text="Add", command=add_category).pack(side="left")
        ttk.Button(buttons, text="Rename", command=rename_category).pack(side="left", padx=6)
        ttk.Button(buttons, text="Delete", command=delete_category).pack(side="left")
        ttk.Button(buttons, text="Close", command=dialog.destroy).pack(side="right")

        refresh_category_list()

    def import_challenges_csv(self):
        """Import multiple challenges from a CSV file without replacing existing data."""
        file_path = filedialog.askopenfilename(
            title="Choose a challenge CSV file",
            filetypes=[("CSV files", "*.csv"), ("All files", "*.*")]
        )
        if not file_path:
            return

        imported = []
        errors = []
        duplicate_count = 0
        seen_challenges = set()
        competition_lookup = {
            competition.get("name", "").strip().casefold(): competition.get("id", "")
            for competition in self.data["competitions"]
        }

        def challenge_key(name, category, competition_id):
            """Create a consistent identity key for duplicate detection."""
            return (
                name.strip().casefold(),
                category.strip().casefold(),
                competition_id or ""
            )

        for challenge in self.data["challenges"]:
            existing_competition_id = challenge.get("competition_id", "")
            seen_challenges.add(challenge_key(
                challenge.get("name", ""),
                challenge.get("category", ""),
                existing_competition_id
            ))

        try:
            with Path(file_path).open("r", newline="", encoding="utf-8-sig") as file:
                reader = csv.DictReader(file)
                required_fields = {"name", "category", "points"}
                headers = {
                    header.strip().lower()
                    for header in (reader.fieldnames or [])
                    if header
                }
                if not required_fields.issubset(headers):
                    messagebox.showerror(
                        "Invalid CSV",
                        "The CSV must contain these columns: name, category, points.",
                        parent=self.root
                    )
                    return

                for row_number, row in enumerate(reader, start=2):
                    normalized = {
                        (key or "").strip().lower(): (value or "").strip()
                        for key, value in row.items()
                        if key is not None
                    }
                    name = normalized.get("name", "")
                    category = normalized.get("category", "")
                    points_text = normalized.get("points", "")

                    if not name or not category:
                        errors.append(f"Row {row_number}: name and category are required.")
                        continue
                    try:
                        points = int(points_text)
                        if points < 0:
                            raise ValueError
                    except ValueError:
                        errors.append(f"Row {row_number}: points must be a non-negative whole number.")
                        continue

                    competition_name = normalized.get("competition", "").casefold()
                    competition_id = competition_lookup.get(competition_name, "")
                    key = challenge_key(name, category, competition_id)
                    if key in seen_challenges:
                        duplicate_count += 1
                        continue
                    seen_challenges.add(key)

                    progress = normalized.get("progress", "Not Started") or "Not Started"
                    if progress not in ("Not Started", "In Progress", "Stuck", "Solved"):
                        progress = "Not Started"

                    difficulty = normalized.get("difficulty", "Medium") or "Medium"
                    if difficulty not in ("Easy", "Medium", "Hard", "Insane"):
                        difficulty = "Medium"

                    priority = normalized.get("priority", "Normal") or "Normal"
                    if priority not in ("Low", "Normal", "High"):
                        priority = "Normal"

                    tags = list(dict.fromkeys(
                        tag.strip() for tag in normalized.get("tags", "").split(",")
                        if tag.strip()
                    ))
                    saved_categories = self.data.setdefault("categories", [])
                    if category.casefold() not in {item.casefold() for item in saved_categories}:
                        saved_categories.append(category)

                    imported.append({
                        "id": uuid.uuid4().hex,
                        "attachments": [],
                        "name": name,
                        "category": category,
                        "points": points,
                        "difficulty": difficulty,
                        "priority": priority,
                        "progress": progress,
                    "favorite": normalized.get("favorite", "").lower() in ("1", "true", "yes"),
                        "tags": tags,
                        "competition_id": competition_id,
                        "flag": normalized.get("flag", ""),
                        "writeup": normalized.get("writeup", "")
                    })

        except (OSError, csv.Error, UnicodeError) as error:
            messagebox.showerror(
                "Import error", f"Could not read the CSV file:\\n{error}",
                parent=self.root
            )
            return

        if not imported:
            summary = "No new challenges were imported."
            summary += f"\\nDuplicate rows skipped: {duplicate_count}"
            if errors:
                summary += "\\n\\nInvalid rows:\\n" + "\\n".join(errors[:8])
            messagebox.showwarning("Nothing imported", summary, parent=self.root)
            return

        confirmation = (
            f"Import {len(imported)} new challenge(s)?\\n\\n"
            f"Duplicate rows to skip: {duplicate_count}\\n"
            f"Invalid rows to skip: {len(errors)}\\n"
            "Existing challenges will not be changed."
        )
        if not messagebox.askyesno("Confirm CSV import", confirmation, parent=self.root):
            return

        self.data["challenges"].extend(imported)
        if not self.save_and_refresh():
            del self.data["challenges"][-len(imported):]
            return

        self.status.config(text=f"Imported {len(imported)} challenges from CSV.")
        summary = f"Successfully imported {len(imported)} challenge(s)."
        summary += f"\\nDuplicate rows skipped: {duplicate_count}"
        summary += f"\\nInvalid rows skipped: {len(errors)}"
        if errors:
            summary += "\\n\\nInvalid row details:\\n" + "\\n".join(errors[:8])
            if len(errors) > 8:
                summary += f"\\n...and {len(errors) - 8} more."
        messagebox.showinfo("CSV import complete", summary, parent=self.root)

    def export_report(self):
        """Create a printable HTML report without exposing flags or writeups."""
        destination = filedialog.asksaveasfilename(
            title="Save CTF performance report",
            defaultextension=".html",
            filetypes=[("HTML report", "*.html")],
            initialfile="ctf_performance_report.html"
        )
        if not destination:
            return

        competitions = self.data.get("competitions", [])
        challenges = self.data.get("challenges", [])
        sessions = self.data.get("sessions", [])
        solved = [
            item for item in challenges
            if item.get("progress") == "Solved" or item.get("flag", "").strip()
        ]
        captured_points = sum(
            int(item.get("points", 0)) for item in solved
        )
        total_points = sum(int(item.get("points", 0)) for item in challenges)
        practice_minutes = sum(
            max(0, int(session.get("duration", 0))) for session in sessions
        )
        category_stats = {}
        for challenge in challenges:
            category = challenge.get("category", "Uncategorised") or "Uncategorised"
            stats = category_stats.setdefault(category, {"total": 0, "solved": 0})
            stats["total"] += 1
            if challenge in solved:
                stats["solved"] += 1

        def cell(value):
            return html.escape(str(value if value not in (None, "") else "—"))

        category_rows = "".join(
            "<tr><td>{}</td><td>{}</td><td>{}</td><td>{:.1f}%</td></tr>".format(
                cell(category), stats["total"], stats["solved"],
                stats["solved"] / stats["total"] * 100 if stats["total"] else 0
            )
            for category, stats in sorted(category_stats.items(), key=lambda item: item[0].casefold())
        ) or '<tr><td colspan="4">No challenge data</td></tr>'

        competition_rows = "".join(
            "<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td></tr>".format(
                cell(item.get("name")), cell(item.get("platform")),
                cell(item.get("status")), cell(item.get("final_rank")),
                cell(item.get("total_points", 0))
            )
            for item in competitions
        ) or '<tr><td colspan="5">No competitions recorded</td></tr>'

        challenge_rows = "".join(
            "<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td></tr>".format(
                cell(item.get("name")), cell(item.get("category")),
                cell(item.get("points", 0)),
                cell(item.get("progress", "Solved" if item.get("flag", "").strip() else "Not Started")),
                "Solved" if item in solved else "Unsolved"
            )
            for item in challenges
        ) or '<tr><td colspan="5">No challenges recorded</td></tr>'

        generated = datetime.now().strftime("%d %B %Y, %I:%M %p")
        success_rate = len(solved) / len(challenges) * 100 if challenges else 0
        report = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>CTF Manager Performance Report</title>
<style>
body{{font-family:Arial,sans-serif;color:#172033;margin:36px;line-height:1.5}}
h1{{margin-bottom:4px}} .muted{{color:#64748b}}
.cards{{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin:24px 0}}
.card{{border:1px solid #dce2ec;border-radius:8px;padding:14px}}
.value{{font-size:24px;font-weight:bold}} section{{margin-top:28px}}
table{{width:100%;border-collapse:collapse;margin-top:10px}}
th,td{{border:1px solid #dce2ec;padding:9px;text-align:left}}
th{{background:#eef2f8}} @media print{{body{{margin:16mm}}.cards{{break-inside:avoid}}}}
@media(max-width:700px){{body{{margin:16px}}.cards{{grid-template-columns:repeat(2,1fr)}}}}
</style>
</head>
<body>
<h1>CTF Manager — Performance Report</h1>
<p class="muted">Generated {cell(generated)}</p>
<div class="cards">
<div class="card"><div class="muted">Competitions</div><div class="value">{len(competitions)}</div></div>
<div class="card"><div class="muted">Challenges</div><div class="value">{len(challenges)}</div></div>
<div class="card"><div class="muted">Solved</div><div class="value">{len(solved)}</div></div>
<div class="card"><div class="muted">Success rate</div><div class="value">{success_rate:.1f}%</div></div>
<div class="card"><div class="muted">Points earned</div><div class="value">{captured_points}</div></div>
<div class="card"><div class="muted">Available challenge points</div><div class="value">{total_points}</div></div>
<div class="card"><div class="muted">Practice sessions</div><div class="value">{len(sessions)}</div></div>
<div class="card"><div class="muted">Practice hours</div><div class="value">{practice_minutes / 60:.1f}</div></div>
</div>
<section><h2>Category performance</h2>
<table><thead><tr><th>Category</th><th>Challenges</th><th>Solved</th><th>Success rate</th></tr></thead>
<tbody>{category_rows}</tbody></table></section>
<section><h2>Competition history</h2>
<table><thead><tr><th>Competition</th><th>Platform</th><th>Status</th><th>Final rank</th><th>Points</th></tr></thead>
<tbody>{competition_rows}</tbody></table></section>
<section><h2>Challenge records</h2>
<table><thead><tr><th>Challenge</th><th>Category</th><th>Points</th><th>Progress</th><th>Result</th></tr></thead>
<tbody>{challenge_rows}</tbody></table></section>
<p class="muted">This report intentionally excludes captured flag values, writeups, and attachment contents.</p>
</body></html>"""

        try:
            Path(destination).write_text(report, encoding="utf-8")
        except OSError as error:
            messagebox.showerror(
                "Report export error", f"Could not save the report:\\n{error}",
                parent=self.root
            )
            return

        messagebox.showinfo(
            "Report exported",
            "Your printable CTF performance report was saved successfully.",
            parent=self.root
        )
        self.status.config(text=f"Performance report exported to: {destination}")

    def export_csv(self):
        """Export competitions and challenges as Excel-friendly CSV files."""
        folder = filedialog.askdirectory(
            title="Choose a folder for the CSV exports"
        )
        if not folder:
            return

        export_folder = Path(folder)
        competition_names = {
            competition.get("id"): competition.get("name", "")
            for competition in self.data["competitions"]
        }

        competition_fields = [
            "name", "platform", "date", "status", "final_rank",
            "total_teams", "solved_count", "total_points", "description"
        ]
        challenge_fields = [
            "name", "category", "points", "difficulty", "priority", "progress", "tags",
            "attachments", "competition", "flag", "writeup"
        ]

        try:
            with (export_folder / "competitions.csv").open(
                "w", newline="", encoding="utf-8-sig"
            ) as file:
                writer = csv.DictWriter(file, fieldnames=competition_fields)
                writer.writeheader()
                for competition in self.data["competitions"]:
                    writer.writerow({
                        field: competition.get(field, "")
                        for field in competition_fields
                    })

            with (export_folder / "challenges.csv").open(
                "w", newline="", encoding="utf-8-sig"
            ) as file:
                writer = csv.DictWriter(file, fieldnames=challenge_fields)
                writer.writeheader()
                for challenge in self.data["challenges"]:
                    row = {
                        field: challenge.get(field, "")
                        for field in challenge_fields
                        if field not in ("competition", "tags", "attachments")
                    }
                    row["attachments"] = "; ".join(
                        Path(path).name for path in challenge.get("attachments", [])
                    )
                    row["progress"] = challenge.get(
                        "progress",
                        "Solved" if challenge.get("flag", "").strip() else "Not Started"
                    )
                    row["tags"] = ", ".join(challenge.get("tags", []))
                    row["competition"] = competition_names.get(
                        challenge.get("competition_id"), "Unassigned"
                    )
                    writer.writerow(row)

        except OSError as error:
            messagebox.showerror(
                "Export error", f"Could not export CSV files:\n{error}"
            )
            return

        messagebox.showinfo(
            "Export complete",
            "Your data was exported successfully:\n\n"
            "• competitions.csv\n"
            "• challenges.csv",
            parent=self.root
        )
        self.status.config(text=f"CSV files exported to: {export_folder}")

    def create_backup(self):
        """Save a separate JSON copy of all competitions and challenges."""
        backup_path = filedialog.asksaveasfilename(
            title="Create a CTF Manager backup",
            defaultextension=".json",
            initialfile="ctf_manager_backup.json",
            filetypes=[("JSON files", "*.json"), ("All files", "*.*")]
        )
        if not backup_path:
            return

        try:
            with Path(backup_path).open("w", encoding="utf-8") as file:
                json.dump(self.data, file, indent=4)
        except OSError as error:
            messagebox.showerror(
                "Backup error", f"Could not create the backup:\\n{error}",
                parent=self.root
            )
            return

        self.status.config(text=f"Backup created: {backup_path}")
        messagebox.showinfo(
            "Backup complete",
            "Your competitions and challenges have been backed up.",
            parent=self.root
        )

    def restore_backup(self):
        """Restore application data from a valid JSON backup."""
        backup_path = filedialog.askopenfilename(
            title="Choose a CTF Manager backup",
            filetypes=[("JSON files", "*.json"), ("All files", "*.*")]
        )
        if not backup_path:
            return

        try:
            with Path(backup_path).open("r", encoding="utf-8") as file:
                restored_data = json.load(file)
        except (json.JSONDecodeError, OSError) as error:
            messagebox.showerror(
                "Restore error",
                f"The selected file could not be read as valid JSON:\\n{error}",
                parent=self.root
            )
            return

        try:
            restored_data = normalize_data(restored_data)
        except (TypeError, ValueError) as error:
            messagebox.showerror(
                "Invalid backup",
                f"This file is not a valid CTF Manager backup:\\n{error}",
                parent=self.root
            )
            return

        if not messagebox.askyesno(
            "Confirm restore",
            "Restoring this backup will replace all current competitions "
            "and challenges. Continue?",
            parent=self.root
        ):
            return

        previous_data = self.data
        self.data = restored_data
        try:
            save_data(self.data)
        except OSError as error:
            self.data = previous_data
            messagebox.showerror(
                "Restore error",
                f"Could not save the restored data:\\n{error}",
                parent=self.root
            )
            return

        self.refresh_lists()
        self.status.config(text=f"Backup restored: {backup_path}")
        messagebox.showinfo(
            "Restore complete",
            "Your backup has been restored successfully.",
            parent=self.root
        )



    def create_practice_calendar(self):
        """Create a monthly calendar highlighting days with logged practice."""
        calendar_frame = ttk.LabelFrame(
            self.session_tab, text="Practice Calendar", padding=10
        )
        calendar_frame.pack(fill="x", pady=(0, 12))

        header = ttk.Frame(calendar_frame)
        header.pack(fill="x")
        ttk.Button(
            header, text="‹", width=3,
            command=lambda: self.change_calendar_month(-1)
        ).pack(side="left")
        self.calendar_month_label = ttk.Label(
            header, text="", font=("Segoe UI", 11, "bold")
        )
        self.calendar_month_label.pack(side="left", expand=True)
        ttk.Button(
            header, text="›", width=3,
            command=lambda: self.change_calendar_month(1)
        ).pack(side="right")

        self.calendar_grid = ttk.Frame(calendar_frame)
        self.calendar_grid.pack(fill="x", pady=(8, 0))
        self.calendar_month = datetime.now().date().replace(day=1)
        self.calendar_day_labels = []
        weekdays = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
        for column, day_name in enumerate(weekdays):
            ttk.Label(
                self.calendar_grid, text=day_name, anchor="center",
                font=("Segoe UI", 9, "bold")
            ).grid(row=0, column=column, sticky="nsew", padx=2, pady=2)
            self.calendar_grid.columnconfigure(column, weight=1)
        for row in range(1, 7):
            for column in range(7):
                day_label = tk.Label(
                    self.calendar_grid, text="", anchor="center",
                    width=5, padx=4, pady=5,
                    background="#ffffff", foreground="#172033",
                    relief="flat"
                )
                day_label.grid(
                    row=row, column=column, sticky="nsew", padx=2, pady=2
                )
                self.calendar_day_labels.append(day_label)

        self.streak_summary = ttk.Label(
            calendar_frame, text="Current streak: 0 days · Best streak: 0 days"
        )
        self.streak_summary.pack(anchor="w", pady=(8, 0))

    def change_calendar_month(self, offset):
        """Move the practice calendar by one month."""
        year = self.calendar_month.year
        month = self.calendar_month.month + offset
        if month < 1:
            year -= 1
            month = 12
        elif month > 12:
            year += 1
            month = 1
        self.calendar_month = self.calendar_month.replace(
            year=year, month=month, day=1
        )
        self.refresh_practice_calendar()

    def refresh_practice_calendar(self):
        """Highlight practice days and calculate current and best streaks."""
        month = self.calendar_month
        self.calendar_month_label.config(text=month.strftime("%B %Y"))
        practiced_dates = set()
        for session in self.data.get("sessions", []):
            try:
                practiced_dates.add(
                    datetime.strptime(session.get("date", ""), "%Y-%m-%d").date()
                )
            except (TypeError, ValueError):
                continue

        month_days = calendar.monthcalendar(month.year, month.month)
        for index, label in enumerate(self.calendar_day_labels):
            row, column = divmod(index, 7)
            day_number = month_days[row][column] if row < len(month_days) else 0
            if not day_number:
                label.config(
                    text="", background=self.colors["background"],
                    foreground=self.colors["muted"], relief="flat",
                    highlightthickness=0
                )
                continue
            day_date = month.replace(day=day_number)
            practiced = day_date in practiced_dates
            today = day_date == datetime.now().date()
            label.config(
                text=str(day_number),
                background=(self.colors["success_soft"] if practiced
                            else self.colors["surface"]),
                foreground=(self.colors["success"] if practiced
                            else self.colors["foreground"]),
                relief="flat",
                highlightthickness=2 if today else 1,
                highlightbackground=(self.colors["accent"] if today
                                     else self.colors["border"]),
                highlightcolor=self.colors["accent"],
                font=("Segoe UI", 10, "bold" if today or practiced else "normal")
            )

        today = datetime.now().date()
        current_streak = 0
        check_date = today
        while check_date in practiced_dates:
            current_streak += 1
            check_date -= timedelta(days=1)

        best_streak = 0
        running_streak = 0
        previous_date = None
        for practiced_date in sorted(practiced_dates):
            if previous_date and practiced_date == previous_date + timedelta(days=1):
                running_streak += 1
            else:
                running_streak = 1
            best_streak = max(best_streak, running_streak)
            previous_date = practiced_date

        self.streak_summary.config(
            text=f"Current streak: {current_streak} days · Best streak: {best_streak} days"
        )

    def create_session_tab(self):
        """Create the practice-session tracker."""
        heading = ttk.Frame(self.session_tab)
        heading.pack(fill="x", pady=(0, 12))
        ttk.Label(
            heading, text="Practice Session History",
            font=("Segoe UI", 15, "bold")
        ).pack(side="left")
        self.session_summary = ttk.Label(heading, text="0 sessions · 0.0 hours")
        self.session_summary.pack(side="right")

        self.create_practice_calendar()

        toolbar = ttk.Frame(self.session_tab)
        toolbar.pack(fill="x", pady=(0, 10))
        ttk.Button(
            toolbar, text="Add Session", style="Accent.TButton",
            command=self.add_session
        ).pack(side="left")
        ttk.Button(
            toolbar, text="Delete Selected", command=self.delete_session
        ).pack(side="left", padx=8)

        columns = ("date", "duration", "category", "competition", "notes")
        self.session_list = ttk.Treeview(
            self.session_tab, columns=columns, show="headings",
            selectmode="browse"
        )
        headings = {
            "date": ("Date", 115), "duration": ("Duration (minutes)", 135),
            "category": ("Category", 140), "competition": ("Competition", 190),
            "notes": ("Notes", 350)
        }
        for column, (label, width) in headings.items():
            self.session_list.heading(column, text=label)
            self.session_list.column(
                column, width=width,
                anchor="w" if column in ("date", "category", "competition", "notes") else "center"
            )
        self.session_list.pack(fill="both", expand=True)
        ttk.Label(
            self.session_tab,
            text="Record focused CTF practice, revision, or lab time. Sessions are saved locally.",
            foreground="#64748b"
        ).pack(anchor="w", pady=(10, 0))

    def add_session(self):
        """Collect and save one practice session."""
        dialog = tk.Toplevel(self.root)
        dialog.title("Add Practice Session")
        dialog.transient(self.root)
        dialog.grab_set()
        dialog.resizable(False, False)
        frame = ttk.Frame(dialog, padding=18)
        frame.pack(fill="both", expand=True)

        ttk.Label(frame, text="Date (YYYY-MM-DD)").grid(row=0, column=0, sticky="w", pady=6)
        date_entry = ttk.Entry(frame, width=32)
        date_entry.grid(row=0, column=1, pady=6)
        date_entry.insert(0, datetime.now().strftime("%Y-%m-%d"))

        ttk.Label(frame, text="Duration (minutes)").grid(row=1, column=0, sticky="w", pady=6)
        duration_entry = ttk.Entry(frame, width=32)
        duration_entry.grid(row=1, column=1, pady=6)

        ttk.Label(frame, text="Category").grid(row=2, column=0, sticky="w", pady=6)
        category_combo = ttk.Combobox(
            frame, width=29,
            values=sorted(self.data.get("categories", []), key=str.casefold)
        )
        category_combo.grid(row=2, column=1, pady=6)

        ttk.Label(frame, text="Competition").grid(row=3, column=0, sticky="w", pady=6)
        competition_names = ["No competition"] + [
            item.get("name", "Unnamed competition") for item in self.data["competitions"]
        ]
        competition_combo = ttk.Combobox(
            frame, width=29, values=competition_names, state="readonly"
        )
        competition_combo.grid(row=3, column=1, pady=6)
        competition_combo.current(0)

        ttk.Label(frame, text="Notes").grid(row=4, column=0, sticky="nw", pady=6)
        notes_text = tk.Text(frame, width=32, height=5, wrap="word")
        notes_text.grid(row=4, column=1, pady=6)

        def save_session():
            session_date = date_entry.get().strip()
            try:
                datetime.strptime(session_date, "%Y-%m-%d")
            except ValueError:
                messagebox.showwarning(
                    "Invalid date", "Enter the date in YYYY-MM-DD format.", parent=dialog
                )
                return
            try:
                duration = int(duration_entry.get().strip())
                if duration <= 0:
                    raise ValueError
            except ValueError:
                messagebox.showwarning(
                    "Invalid duration", "Duration must be a positive whole number of minutes.",
                    parent=dialog
                )
                return

            selected = competition_combo.current()
            competition_id = (
                self.data["competitions"][selected - 1]["id"] if selected > 0 else ""
            )
            session = {
                "id": uuid.uuid4().hex,
                "date": session_date,
                "duration": duration,
                "category": category_combo.get().strip() or "General",
                "competition_id": competition_id,
                "notes": notes_text.get("1.0", "end").strip()
            }
            self.data.setdefault("sessions", []).append(session)
            if self.save_and_refresh():
                self.status.config(text=f"Recorded {duration} minutes of practice.")
                dialog.destroy()

        buttons = ttk.Frame(frame)
        buttons.grid(row=5, column=1, sticky="e", pady=(10, 0))
        ttk.Button(buttons, text="Cancel", command=dialog.destroy).pack(side="right", padx=(8, 0))
        ttk.Button(buttons, text="Save Session", command=save_session).pack(side="right")
        duration_entry.focus_set()

    def delete_session(self):
        """Delete the selected practice session."""
        selected = self.session_list.selection()
        if not selected:
            messagebox.showinfo("Select a session", "Choose a practice session to delete.")
            return
        session = self.visible_sessions[int(selected[0])]
        if not messagebox.askyesno("Delete session", "Delete the selected practice session?"):
            return
        self.data["sessions"].remove(session)
        if self.save_and_refresh():
            self.status.config(text="Practice session deleted.")

    def refresh_sessions(self):
        """Refresh session history and total practice time."""
        sessions = self.data.setdefault("sessions", [])
        self.refresh_practice_calendar()
        self.visible_sessions = sorted(
            sessions, key=lambda item: item.get("date", ""), reverse=True
        )
        self.session_list.delete(*self.session_list.get_children())
        competition_names = {
            item.get("id"): item.get("name", "Unnamed competition")
            for item in self.data["competitions"]
        }
        for index, session in enumerate(self.visible_sessions):
            competition = competition_names.get(session.get("competition_id"), "Unassigned")
            self.session_list.insert(
                "", tk.END, iid=str(index),
                tags=("row_even" if index % 2 == 0 else "row_odd",),
                values=(
                    session.get("date", ""), session.get("duration", 0),
                    session.get("category", "General"), competition,
                    session.get("notes", "")
                )
            )
        total_minutes = sum(int(item.get("duration", 0)) for item in sessions)
        self.session_summary.config(
            text=f"{len(sessions)} sessions · {total_minutes / 60:.1f} hours"
        )

    def create_competition_tab(self):
        toolbar = ttk.Frame(self.competition_tab)
        toolbar.pack(fill="x", pady=(0, 12))

        ttk.Button(
            toolbar, text="Add Competition",
            command=self.add_competition
        ).pack(side="left")

        ttk.Button(
            toolbar, text="Edit Selected",
            command=self.edit_competition
        ).pack(side="left", padx=8)

        ttk.Button(
            toolbar, text="Delete Selected",
            command=self.delete_competition
        ).pack(side="left")

        ttk.Button(
            toolbar, text="Open Competition Mode",
            command=self.open_competition_mode
        ).pack(side="left", padx=8)

        content = ttk.Frame(self.competition_tab)
        content.pack(fill="both", expand=True)

        left = ttk.Frame(content)
        left.pack(side="left", fill="both", expand=True, padx=(0, 12))

        ttk.Label(
            left, text="Competition list",
            font=("Segoe UI", 11, "bold")
        ).pack(anchor="w", pady=(0, 6))

        list_frame = ttk.Frame(left)
        list_frame.pack(fill="both", expand=True)

        self.competition_list = tk.Listbox(
            list_frame, font=("Segoe UI", 11),
            activestyle="dotbox", exportselection=False
        )
        self.competition_list.pack(side="left", fill="both", expand=True)
        scrollbar = ttk.Scrollbar(
            list_frame, orient="vertical",
            command=self.competition_list.yview
        )
        scrollbar.pack(side="right", fill="y")
        self.competition_list.config(yscrollcommand=scrollbar.set)
        self.competition_list.bind(
            "<<ListboxSelect>>", self.show_competition_details
        )

        right = ttk.LabelFrame(
            content, text="Competition details", padding=12
        )
        right.pack(side="right", fill="both", expand=True)

        competition_details_frame = ttk.Frame(right)
        competition_details_frame.pack(fill="both", expand=True)
        self.competition_details = tk.Text(
            competition_details_frame, height=12, wrap="word",
            font=("Segoe UI", 10), state="disabled",
            relief="flat"
        )
        competition_details_scroll = ttk.Scrollbar(
            competition_details_frame, orient="vertical",
            command=self.competition_details.yview
        )
        self.competition_details.configure(
            yscrollcommand=competition_details_scroll.set
        )
        self.competition_details.pack(side="left", fill="both", expand=True)
        competition_details_scroll.pack(side="right", fill="y")

    def create_challenge_tab(self):
        toolbar = ttk.Frame(self.challenge_tab)
        toolbar.pack(fill="x", pady=(0, 10))

        primary_actions = ttk.Frame(toolbar)
        primary_actions.pack(fill="x")

        ttk.Button(
            primary_actions, text="＋  Add Challenge",
            style="Primary.TButton", command=self.add_challenge
        ).pack(side="left")
        ttk.Button(
            primary_actions, text="Add from Template",
            style="Compact.TButton", command=self.choose_challenge_template
        ).pack(side="left", padx=(7, 0))
        ttk.Button(
            primary_actions, text="Edit Selected",
            style="Compact.TButton", command=self.edit_challenge
        ).pack(side="left", padx=(7, 0))
        ttk.Button(
            primary_actions, text="Toggle Favorite",
            style="Compact.TButton", command=self.toggle_selected_favorite
        ).pack(side="left", padx=(7, 0))
        ttk.Button(
            primary_actions, text="Archive / Restore",
            style="Compact.TButton", command=self.toggle_selected_archive
        ).pack(side="left", padx=(7, 0))
        ttk.Button(
            primary_actions, text="Delete",
            style="Danger.TButton", command=self.delete_challenge
        ).pack(side="left", padx=(7, 0))

        tools_button = ttk.Menubutton(
            primary_actions, text="More Tools  ▾",
            style="Compact.TMenubutton"
        )
        tools_button.pack(side="right")
        self.tools_menu = tk.Menu(
            tools_button, tearoff=0,
            background=self.colors["surface"],
            foreground=self.colors["foreground"],
            activebackground=self.colors["accent"],
            activeforeground="#ffffff",
            disabledforeground=self.colors["muted"],
            borderwidth=0, relief="flat"
        )
        tools_button.configure(menu=self.tools_menu)
        tool_items = [
            ("Flag Vault", self.open_flag_vault),
            ("Open Challenge Workspace", self.open_challenge_workspace),
            ("Recommended Challenges", self.show_challenge_recommendations),
            ("Start Challenge Timer", self.start_challenge_timer),
            None,
            ("Import Challenges from CSV", self.import_challenges_csv),
            ("Manage Categories", self.manage_categories),
            ("Manage Collections", self.manage_collections),
            ("Learning Paths", self.manage_learning_paths),
            ("Review Tracker", self.open_review_tracker)
        ]
        for item in tool_items:
            if item is None:
                self.tools_menu.add_separator()
            else:
                self.tools_menu.add_command(label=item[0], command=item[1])

        search_frame = ttk.Frame(self.challenge_tab)
        search_frame.pack(fill="x", pady=(0, 8))

        ttk.Label(search_frame, text="Search challenges:").pack(side="left")
        self.challenge_search = tk.StringVar()
        search_entry = ttk.Entry(
            search_frame, textvariable=self.challenge_search
        )
        search_entry.pack(side="left", fill="x", expand=True, padx=8)
        ttk.Button(
            search_frame, text="Clear",
            command=self.clear_challenge_filters
        ).pack(side="left")

        filter_frame = ttk.LabelFrame(
            self.challenge_tab, text="Filters and sorting", padding=(10, 7)
        )
        filter_frame.pack(fill="x", pady=(0, 9))
        filter_frame.columnconfigure(1, weight=1)
        filter_frame.columnconfigure(3, weight=1)
        filter_frame.columnconfigure(5, weight=1)
        filter_frame.columnconfigure(7, weight=1)

        def add_filter(label, variable, values, width, row, column):
            ttk.Label(filter_frame, text=label).grid(
                row=row, column=column, sticky="w", padx=(5, 4), pady=4
            )
            combo = ttk.Combobox(
                filter_frame, textvariable=variable, values=values,
                state="readonly", width=width
            )
            combo.grid(
                row=row, column=column + 1, sticky="ew",
                padx=(0, 9), pady=4
            )
            combo.bind("<<ComboboxSelected>>", self.filter_challenges)
            return combo

        self.challenge_favorite_filter = tk.StringVar(value="All")
        add_filter(
            "Favorites", self.challenge_favorite_filter,
            ["All", "Favorites", "Not favorites"], 13, 0, 0
        )

        self.challenge_archive_filter = tk.StringVar(value="Active")
        add_filter(
            "Archive", self.challenge_archive_filter,
            ["Active", "Archived", "All"], 11, 0, 2
        )

        self.challenge_collection_filter = tk.StringVar(value="All collections")
        self.challenge_collection_filter_combo = add_filter(
            "Collection", self.challenge_collection_filter,
            ["All collections"], 18, 0, 4
        )

        self.challenge_status_filter = tk.StringVar(value="All")
        add_filter(
            "Flag", self.challenge_status_filter,
            ["All", "Solved", "Unsolved"], 12, 0, 6
        )

        self.challenge_progress_filter = tk.StringVar(value="All progress")
        add_filter(
            "Progress", self.challenge_progress_filter,
            ["All progress", "Not Started", "In Progress", "Stuck", "Solved"],
            15, 1, 0
        )

        self.challenge_category_filter = tk.StringVar(value="All categories")
        self.category_combo = add_filter(
            "Category", self.challenge_category_filter,
            ["All categories"], 20, 1, 2
        )

        self.challenge_sort = tk.StringVar(value="Default")
        add_filter(
            "Sort by", self.challenge_sort,
            [
                "Default", "Name (A-Z)", "Points (High-Low)",
                "Points (Low-High)", "Difficulty (Hardest)",
                "Priority (High-Low)", "Unsolved First", "Solved First"
            ], 21, 1, 4
        )

        self.challenge_search.trace_add(
            "write", self.filter_challenges
        )

        list_frame = ttk.Frame(self.challenge_tab)
        list_frame.pack(fill="both", expand=True)

        columns = ("name", "category", "points", "difficulty",
                   "priority", "progress", "competition", "flag", "favorite", "archive")
        self.challenge_list = ttk.Treeview(
            list_frame, columns=columns, show="headings",
            selectmode="browse"
        )
        headings = {
            "name": ("Challenge", 190), "category": ("Category", 105),
            "points": ("Points", 65), "difficulty": ("Difficulty", 85),
            "priority": ("Priority", 75), "progress": ("Progress", 105),
            "competition": ("Competition", 145), "flag": ("Flag", 90),
            "favorite": ("★", 45), "archive": ("Archive", 80)
        }
        for column, (heading, width) in headings.items():
            self.challenge_list.heading(column, text=heading)
            self.challenge_list.column(
                column, width=width, minwidth=55,
                anchor="w" if column in ("name", "category", "competition", "progress") else "center"
            )
        self.challenge_list.pack(side="top", fill="both", expand=True)

        challenge_y_scroll = ttk.Scrollbar(
            list_frame, orient="vertical", command=self.challenge_list.yview
        )
        challenge_y_scroll.pack(side="right", fill="y")
        challenge_x_scroll = ttk.Scrollbar(
            list_frame, orient="horizontal", command=self.challenge_list.xview
        )
        challenge_x_scroll.pack(side="bottom", fill="x")
        self.challenge_list.configure(
            yscrollcommand=challenge_y_scroll.set,
            xscrollcommand=challenge_x_scroll.set
        )
        self.challenge_list.bind("<<TreeviewSelect>>", self.show_challenge_details)

        details_frame = ttk.LabelFrame(
            self.challenge_tab, text="Challenge details", padding=12
        )
        details_frame.pack(fill="both", expand=True, pady=(12, 0))

        details_toolbar = ttk.Frame(details_frame)
        details_toolbar.pack(fill="x", pady=(0, 6))
        self.writeup_button = ttk.Button(
            details_toolbar, text="Open Writeup",
            command=self.open_writeup_viewer, state="disabled"
        )
        self.writeup_button.pack(side="left")

        challenge_details_body = ttk.Frame(details_frame)
        challenge_details_body.pack(fill="both", expand=True)
        self.challenge_details = tk.Text(
            challenge_details_body, height=8, wrap="word",
            font=("Segoe UI", 10), state="disabled", relief="flat"
        )
        challenge_details_scroll = ttk.Scrollbar(
            challenge_details_body, orient="vertical",
            command=self.challenge_details.yview
        )
        self.challenge_details.configure(
            yscrollcommand=challenge_details_scroll.set
        )
        self.challenge_details.pack(side="left", fill="both", expand=True)
        challenge_details_scroll.pack(side="right", fill="y")

    def competition_form(self, title, existing=None):
        """Open a form for adding or editing a competition."""
        dialog = tk.Toplevel(self.root)
        dialog.title(title)
        dialog.transient(self.root)
        dialog.grab_set()
        dialog.resizable(False, False)

        frame = ttk.Frame(dialog, padding=18)
        frame.pack(fill="both", expand=True)

        fields = [
            ("Competition name", "name"),
            ("Platform / website", "platform"),
            ("Date (e.g. 12 Dec 2026)", "date"),
        ]
        entries = {}

        for row, (label, key) in enumerate(fields):
            ttk.Label(frame, text=label).grid(
                row=row, column=0, sticky="w", pady=6
            )
            entry = ttk.Entry(frame, width=38)
            entry.grid(row=row, column=1, sticky="ew", pady=6)
            if existing:
                entry.insert(0, existing.get(key, ""))
            entries[key] = entry

        ttk.Label(frame, text="Description").grid(
            row=3, column=0, sticky="nw", pady=6
        )
        description = tk.Text(frame, width=30, height=4, wrap="word")
        description.grid(row=3, column=1, sticky="ew", pady=6)
        if existing:
            description.insert("1.0", existing.get("description", ""))

        performance_fields = [
            ("Final rank", "final_rank"),
            ("Total teams", "total_teams"),
            ("Challenges solved", "solved_count"),
            ("Total points earned", "total_points")
        ]
        for row, (label, key) in enumerate(performance_fields, start=4):
            ttk.Label(frame, text=label).grid(
                row=row, column=0, sticky="w", pady=5
            )
            entry = ttk.Entry(frame, width=38)
            entry.grid(row=row, column=1, sticky="ew", pady=5)
            if existing:
                entry.insert(0, str(existing.get(key, "")))
            entries[key] = entry

        ttk.Label(frame, text="Competition status").grid(
            row=8, column=0, sticky="w", pady=5
        )
        status_combo = ttk.Combobox(
            frame, width=35,
            values=["Planned", "Ongoing", "Completed"],
            state="readonly"
        )
        status_combo.grid(row=8, column=1, sticky="ew", pady=5)
        status_combo.set(existing.get("status", "Planned") if existing else "Planned")

        def save_competition():
            name = entries["name"].get().strip()
            if not name:
                messagebox.showwarning(
                    "Missing name",
                    "Please enter a competition name.",
                    parent=dialog
                )
                return

            performance = {}
            for key in ["final_rank", "total_teams", "solved_count", "total_points"]:
                value = entries[key].get().strip()
                if value:
                    try:
                        number = int(value)
                        if number < 0:
                            raise ValueError
                        performance[key] = number
                    except ValueError:
                        messagebox.showwarning(
                            "Invalid performance value",
                            f"{key.replace('_', ' ').title()} must be a whole number "
                            "equal to or greater than zero, or left blank.",
                            parent=dialog
                        )
                        return
                else:
                    performance[key] = ""

            if performance["final_rank"] != "" and performance["total_teams"] != "":
                if performance["final_rank"] > performance["total_teams"]:
                    messagebox.showwarning(
                        "Invalid rank",
                        "Final rank cannot be greater than the total number of teams.",
                        parent=dialog
                    )
                    return

            competition = {
                "id": existing.get("id") if existing else uuid.uuid4().hex,
                "name": name,
                "platform": entries["platform"].get().strip(),
                "date": entries["date"].get().strip(),
                "description": description.get("1.0", "end").strip(),
                "status": status_combo.get(),
                **performance
            }

            if existing is None:
                self.data["competitions"].append(competition)
                action = "Added"
            else:
                existing.update(competition)
                action = "Updated"

            if self.save_and_refresh():
                self.status.config(text=f"{action} competition: {name}")
                dialog.destroy()

        buttons = ttk.Frame(frame)
        buttons.grid(row=9, column=1, sticky="e", pady=(12, 0))
        ttk.Button(
            buttons, text="Cancel", command=dialog.destroy
        ).pack(side="right", padx=(8, 0))
        ttk.Button(
            buttons, text="Save", command=save_competition
        ).pack(side="right")

        entries["name"].focus_set()

    def add_competition(self):
        self.competition_form("Add Competition")

    def edit_competition(self):
        selected = self.competition_list.curselection()
        if not selected:
            messagebox.showinfo(
                "Select a competition", "Choose a competition to edit."
            )
            return

        competition = self.data["competitions"][selected[0]]
        self.competition_form("Edit Competition", competition)

    def delete_competition(self):
        selected = self.competition_list.curselection()
        if not selected:
            messagebox.showinfo(
                "Select a competition", "Choose a competition first."
            )
            return

        index = selected[0]
        name = self.data["competitions"][index]["name"]
        confirm = messagebox.askyesno(
            "Confirm deletion",
            f"Delete the competition '{name}'?"
        )
        if not confirm:
            return

        deleted_competition = self.data["competitions"].pop(index)
        # Keep its challenges, but make them unassigned.
        for challenge in self.data["challenges"]:
            if challenge.get("competition_id") == deleted_competition.get("id"):
                challenge["competition_id"] = ""
        if self.save_and_refresh():
            self.status.config(text=f"Deleted competition: {name}")

    def open_competition_mode(self):
        """Open a focused workspace for the selected CTF competition."""
        selected = self.competition_list.curselection()
        if not selected:
            messagebox.showinfo(
                "Select a competition",
                "Choose a competition before opening Competition Mode."
            )
            return

        competition = self.data["competitions"][selected[0]]
        competition_id = competition.get("id")
        dialog = tk.Toplevel(self.root)
        dialog.title(f"Competition Mode — {competition.get('name', 'Competition')}")
        dialog.geometry("900x600")
        dialog.minsize(680, 420)
        dialog.transient(self.root)

        outer = ttk.Frame(dialog, padding=15)
        outer.pack(fill="both", expand=True)

        ttk.Label(
            outer, text=competition.get("name", "Unnamed competition"),
            font=("Segoe UI", 17, "bold")
        ).pack(anchor="w")
        ttk.Label(
            outer,
            text=f"{competition.get('platform') or 'Platform not set'}  ·  "
                 f"{competition.get('date') or 'Date not set'}  ·  "
                 f"{competition.get('status', 'Planned')}",
            foreground="#64748b"
        ).pack(anchor="w", pady=(2, 12))

        summary = ttk.LabelFrame(outer, text="Competition progress", padding=10)
        summary.pack(fill="x", pady=(0, 10))
        summary_values = {}
        for column, (label, key) in enumerate([
            ("Challenges", "total"),
            ("Solved", "solved"),
            ("Remaining", "remaining"),
            ("Available points", "points")
        ]):
            card = ttk.Frame(summary, padding=5)
            card.grid(row=0, column=column, sticky="nsew", padx=4)
            summary.columnconfigure(column, weight=1)
            ttk.Label(card, text=label).pack()
            value = ttk.Label(card, text="0", font=("Segoe UI", 15, "bold"))
            value.pack(pady=(3, 0))
            summary_values[key] = value

        progress_bar = ttk.Progressbar(
            outer, orient="horizontal", mode="determinate", maximum=100
        )
        progress_bar.pack(fill="x", pady=(0, 10))

        filter_row = ttk.Frame(outer)
        filter_row.pack(fill="x", pady=(0, 8))
        ttk.Label(filter_row, text="Show:").pack(side="left")
        status_filter = tk.StringVar(value="All")
        status_combo = ttk.Combobox(
            filter_row, textvariable=status_filter,
            values=["All", "Unsolved", "Solved"],
            state="readonly", width=12
        )
        status_combo.pack(side="left", padx=7)
        ttk.Label(filter_row, text="Category:").pack(side="left", padx=(10, 0))
        category_filter = tk.StringVar(value="All categories")
        category_combo = ttk.Combobox(
            filter_row, textvariable=category_filter,
            state="readonly", width=20
        )
        category_combo.pack(side="left", padx=7)

        table_frame = ttk.Frame(outer)
        table_frame.pack(fill="both", expand=True)
        columns = ("name", "category", "points", "difficulty", "priority", "progress")
        table = ttk.Treeview(
            table_frame, columns=columns, show="headings", selectmode="browse"
        )
        for column, heading, width in [
            ("name", "Challenge", 220), ("category", "Category", 125),
            ("points", "Points", 70), ("difficulty", "Difficulty", 90),
            ("priority", "Priority", 80), ("progress", "Progress", 110)
        ]:
            table.heading(column, text=heading)
            table.column(
                column, width=width,
                anchor="w" if column in ("name", "category", "progress") else "center"
            )
        scroll = ttk.Scrollbar(table_frame, orient="vertical", command=table.yview)
        table.configure(yscrollcommand=scroll.set)
        table.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")

        competition_challenges = [
            item for item in self.data["challenges"]
            if item.get("competition_id") == competition_id
        ]
        categories = sorted({
            item.get("category", "").strip() or "Uncategorised"
            for item in competition_challenges
        }, key=str.casefold)
        category_combo["values"] = ["All categories"] + categories

        def challenge_is_solved(item):
            return (
                item.get("progress") == "Solved"
                or bool(item.get("flag", "").strip())
            )

        def refresh_competition_table(*args):
            table.delete(*table.get_children())
            visible = []
            solved_count = sum(
                1 for item in competition_challenges if challenge_is_solved(item)
            )
            total_points = 0
            for item in competition_challenges:
                try:
                    total_points += int(item.get("points", 0))
                except (TypeError, ValueError):
                    pass

            summary_values["total"].config(text=str(len(competition_challenges)))
            summary_values["solved"].config(text=str(solved_count))
            summary_values["remaining"].config(
                text=str(len(competition_challenges) - solved_count)
            )
            summary_values["points"].config(text=str(total_points))
            completion_rate = (
                solved_count / len(competition_challenges) * 100
                if competition_challenges else 0
            )
            progress_bar["value"] = completion_rate

            for item in competition_challenges:
                solved = challenge_is_solved(item)
                if status_filter.get() == "Solved" and not solved:
                    continue
                if status_filter.get() == "Unsolved" and solved:
                    continue
                category = item.get("category", "").strip() or "Uncategorised"
                if (
                    category_filter.get() != "All categories"
                    and category != category_filter.get()
                ):
                    continue
                visible.append(item)

            for index, item in enumerate(visible):
                original_index = next(
                    index for index, original in enumerate(self.data["challenges"])
                    if original is item
                )
                table.insert(
                    "", tk.END, iid=str(original_index),
                    values=(
                        item.get("name", "Unnamed challenge"), 
                        item.get("category", "Uncategorised"),
                        item.get("points", 0),
                        item.get("difficulty", "Medium"),
                        item.get("priority", "Normal"),
                        item.get("progress", "Solved" if challenge_is_solved(item) else "Not Started")
                    )
                )

        status_combo.bind("<<ComboboxSelected>>", refresh_competition_table)
        category_combo.bind("<<ComboboxSelected>>", refresh_competition_table)
        table.bind(
            "<Double-1>",
            lambda event: open_selected_challenge()
        )

        def open_selected_challenge():
            chosen = table.selection()
            if not chosen:
                messagebox.showinfo(
                    "Select a challenge",
                    "Choose a challenge to open its workspace.",
                    parent=dialog
                )
                return
            challenge_index = int(chosen[0])
            dialog.destroy()
            self.open_challenge_workspace(self.data["challenges"][challenge_index])

        ttk.Button(
            outer, text="Open Selected Challenge Workspace",
            command=open_selected_challenge
        ).pack(anchor="e", pady=(10, 0))

        refresh_competition_table()

    def show_competition_details(self, event=None):
        selected = self.competition_list.curselection()
        self.competition_details.config(state="normal")
        self.competition_details.delete("1.0", tk.END)

        if selected:
            competition = self.data["competitions"][selected[0]]
            details = (
                f"Name\n{competition.get('name', '—')}\n\n"
                f"Platform / website\n{competition.get('platform') or '—'}\n\n"
                f"Date\n{competition.get('date') or '—'}\n\n"
                f"Status\n{competition.get('status', 'Planned')}\n\n"
                f"Final rank\n{competition.get('final_rank') or '—'}\n\n"
                f"Total teams\n{competition.get('total_teams') or '—'}\n\n"
                f"Challenges solved\n{competition.get('solved_count') or '—'}\n\n"
                f"Total points earned\n{competition.get('total_points') or '—'}\n\n"
                f"Description\n{competition.get('description') or '—'}"
            )
            self.competition_details.insert("1.0", details)

        self.competition_details.config(state="disabled")

    def open_flag_vault(self):
        """Open a searchable vault for captured flags; values stay hidden by default."""
        captured = [
            challenge for challenge in self.data.get("challenges", [])
            if challenge.get("flag", "").strip()
        ]
        dialog = tk.Toplevel(self.root)
        dialog.title("Flag Vault")
        dialog.geometry("850x520")
        dialog.minsize(650, 380)
        dialog.transient(self.root)

        outer = ttk.Frame(dialog, padding=14)
        outer.pack(fill="both", expand=True)
        ttk.Label(
            outer, text="Captured Flags",
            font=("Segoe UI", 16, "bold")
        ).pack(anchor="w")
        ttk.Label(
            outer,
            text="Flag values are hidden until you select a challenge and reveal them.",
            foreground="#64748b"
        ).pack(anchor="w", pady=(2, 10))

        search_var = tk.StringVar()
        search_row = ttk.Frame(outer)
        search_row.pack(fill="x", pady=(0, 8))
        ttk.Label(search_row, text="Search:").pack(side="left")
        search_entry = ttk.Entry(search_row, textvariable=search_var)
        search_entry.pack(side="left", fill="x", expand=True, padx=(8, 0))

        columns = ("challenge", "category", "competition", "points")
        tree = ttk.Treeview(outer, columns=columns, show="headings", height=12)
        for column, heading, width in [
            ("challenge", "Challenge", 240),
            ("category", "Category", 150),
            ("competition", "Competition", 260),
            ("points", "Points", 80)
        ]:
            tree.heading(column, text=heading)
            tree.column(column, width=width, anchor="w")
        tree.pack(fill="both", expand=True)

        flag_frame = ttk.LabelFrame(outer, text="Selected flag", padding=10)
        flag_frame.pack(fill="x", pady=(10, 0))
        flag_var = tk.StringVar(value="Select a challenge to view its flag.")
        flag_label = ttk.Label(
            flag_frame, textvariable=flag_var, font=("Consolas", 10),
            wraplength=760
        )
        flag_label.pack(anchor="w")
        actions = ttk.Frame(flag_frame)
        actions.pack(fill="x", pady=(8, 0))
        revealed = {"value": False}
        selected_challenge = {"value": None}

        def refresh_rows(*args):
            tree.delete(*tree.get_children())
            query = search_var.get().strip().casefold()
            for index, challenge in enumerate(captured):
                competition_name = "Unassigned"
                for competition in self.data.get("competitions", []):
                    if competition.get("id") == challenge.get("competition_id"):
                        competition_name = competition.get("name", "Unnamed competition")
                        break
                searchable = " ".join([
                    challenge.get("name", ""),
                    challenge.get("category", ""),
                    competition_name,
                    str(challenge.get("points", ""))
                ]).casefold()
                if query and query not in searchable:
                    continue
                tree.insert(
                    "", "end", iid=str(index),
                    values=(
                        challenge.get("name", "Unnamed challenge"),
                        challenge.get("category", "Uncategorised"),
                        competition_name,
                        challenge.get("points", 0)
                    )
                )
            selected_challenge["value"] = None
            revealed["value"] = False
            flag_var.set("Select a challenge to view its flag.")

        def select_flag(event=None):
            selected = tree.selection()
            if not selected:
                return
            challenge = captured[int(selected[0])]
            selected_challenge["value"] = challenge
            revealed["value"] = False
            flag_var.set("••••••••••••••••  (hidden)")
            reveal_button.config(text="Reveal Flag")

        def toggle_reveal():
            challenge = selected_challenge["value"]
            if challenge is None:
                messagebox.showinfo("Select a challenge", "Choose a captured flag first.", parent=dialog)
                return
            if revealed["value"]:
                flag_var.set("••••••••••••••••  (hidden)")
                revealed["value"] = False
                reveal_button.config(text="Reveal Flag")
            else:
                flag_var.set(challenge.get("flag", ""))
                revealed["value"] = True
                reveal_button.config(text="Hide Flag")

        def copy_flag():
            challenge = selected_challenge["value"]
            if challenge is None:
                messagebox.showinfo("Select a challenge", "Choose a captured flag first.", parent=dialog)
                return
            dialog.clipboard_clear()
            dialog.clipboard_append(challenge.get("flag", ""))
            dialog.update()
            messagebox.showinfo("Copied", "The selected flag was copied to the clipboard.", parent=dialog)

        reveal_button = ttk.Button(actions, text="Reveal Flag", command=toggle_reveal)
        reveal_button.pack(side="left")
        ttk.Button(actions, text="Copy Flag", command=copy_flag).pack(side="left", padx=8)
        ttk.Label(
            actions, text=f"{len(captured)} captured flag(s)",
            foreground="#64748b"
        ).pack(side="right")

        tree.bind("<<TreeviewSelect>>", select_flag)
        search_var.trace_add("write", refresh_rows)
        refresh_rows()
        search_entry.focus_set()

    def show_challenge_details(self, event=None):
        """Display the selected challenge without opening the edit form."""
        selected = self.challenge_list.selection()
        self.challenge_details.config(state="normal")
        self.challenge_details.delete("1.0", tk.END)

        if selected:
            challenge = self.visible_challenges[int(selected[0])]
            competition_name = "Unassigned"
            for competition in self.data["competitions"]:
                if competition.get("id") == challenge.get("competition_id"):
                    competition_name = competition.get("name", "Unnamed competition")
                    break

            details = (
                f"Name\n{challenge.get('name', '—')}\n\n"
                f"Category\n{challenge.get('category', '—')}\n\n"
                f"Points\n{challenge.get('points', 0)}\n\n"
                f"Difficulty\n{challenge.get('difficulty', 'Medium')}\n\n"
                f"Priority\n{challenge.get('priority', 'Normal')}\n\n"
                f"Favorite\n{'Yes' if challenge.get('favorite', False) else 'No'}\n\n"
                f"Archive status\n{'Archived' if challenge.get('archived', False) else 'Active'}\n\n"
                f"Progress\n{challenge.get('progress', 'Solved' if challenge.get('flag', '').strip() else 'Not Started')}\n\n"
                f"Tags\n{', '.join(challenge.get('tags', [])) or 'None'}\n\n"                f"Collections\n{', '.join(challenge.get('collections', [])) or 'None'}\n\n"                f"Last attempted\n{challenge.get('last_reviewed', 'Not recorded')}\n\n"
                f"Next review\n{challenge.get('next_review', 'Not scheduled')}\n\n"
                f"Learning paths\n{', '.join(
                    path.get('name', 'Unnamed path')
                    for path in self.data.get('learning_paths', [])
                    if challenge.get('id') in path.get('challenge_ids', [])
                ) or 'None'}\n\n"
                f"Prerequisites\n{', '.join(
                    next((item.get('name', 'Unnamed') for item in self.data.get('challenges', [])
                          if item.get('id') == dependency_id), 'Missing challenge')
                    for dependency_id in challenge.get('dependencies', [])
                ) or 'None'}\n\n"
                f"Attachments\n{', '.join(Path(path).name for path in challenge.get('attachments', [])) or 'None'}\n\n"
                f"Competition\n{competition_name}\n\n"
                f"Captured flag\n{challenge.get('flag') or 'Not captured'}\n\n"
                f"Writeup\n{'Available — open the writeup viewer below.' if challenge.get('writeup', '').strip() else 'No writeup added'}"
            )
            self.challenge_details.insert("1.0", details)

        self.challenge_details.config(state="disabled")
        if selected:
            has_writeup = bool(challenge.get("writeup", "").strip())
            self.writeup_button.config(
                state="normal" if has_writeup else "disabled"
            )
            self.selected_challenge_for_writeup = challenge
        else:
            self.writeup_button.config(state="disabled")
            self.selected_challenge_for_writeup = None

    def open_writeup_viewer(self):
        """Open the selected challenge writeup in a larger read-only window."""
        challenge = getattr(self, "selected_challenge_for_writeup", None)
        if not challenge or not challenge.get("writeup", "").strip():
            return

        viewer = tk.Toplevel(self.root)
        viewer.title(f"Writeup — {challenge.get('name', 'Challenge')}")
        viewer.transient(self.root)
        viewer.geometry("760x600")
        viewer.minsize(520, 400)

        header = ttk.Frame(viewer, padding=(12, 10))
        header.pack(fill="x")
        ttk.Label(
            header, text=challenge.get("name", "Challenge"),
            font=("Segoe UI", 14, "bold")
        ).pack(anchor="w")
        ttk.Label(
            header, text="Read-only challenge writeup",
            font=("Segoe UI", 9)
        ).pack(anchor="w", pady=(2, 0))

        content = ttk.Frame(viewer, padding=(12, 0, 12, 8))
        content.pack(fill="both", expand=True)
        writeup_view = tk.Text(
            content, wrap="word", font=("Consolas", 10),
            padx=10, pady=10, undo=False
        )
        writeup_scroll = ttk.Scrollbar(
            content, orient="vertical", command=writeup_view.yview
        )
        writeup_view.configure(yscrollcommand=writeup_scroll.set)
        writeup_view.pack(side="left", fill="both", expand=True)
        writeup_scroll.pack(side="right", fill="y")
        writeup_view.insert("1.0", challenge.get("writeup", ""))
        writeup_view.config(state="disabled")

        footer = ttk.Frame(viewer, padding=12)
        footer.pack(fill="x")
        ttk.Button(
            footer, text="Copy Writeup",
            command=lambda: self.copy_writeup(challenge.get("writeup", ""), viewer)
        ).pack(side="right")
        ttk.Button(
            footer, text="Close", command=viewer.destroy
        ).pack(side="right", padx=(0, 8))

    def copy_writeup(self, content, parent):
        """Copy writeup text to the system clipboard."""
        parent.clipboard_clear()
        parent.clipboard_append(content)
        self.status.config(text="Writeup copied to clipboard.")



    def show_challenge_recommendations(self):
        """Rank unsolved challenges using category performance and challenge metadata."""
        challenges = self.data.get("challenges", [])

        def is_solved(challenge):
            return (
                challenge.get("progress") == "Solved"
                or bool(challenge.get("flag", "").strip())
            )

        category_stats = {}
        for item in challenges:
            category = item.get("category", "").strip() or "Uncategorised"
            stats = category_stats.setdefault(category, {"total": 0, "solved": 0})
            stats["total"] += 1
            if is_solved(item):
                stats["solved"] += 1

        recommendations = []
        for index, challenge in enumerate(challenges):
            if is_solved(challenge):
                continue

            category = challenge.get("category", "").strip() or "Uncategorised"
            stats = category_stats.get(category, {"total": 0, "solved": 0})
            success_rate = (
                stats["solved"] / stats["total"] if stats["total"] else 0
            )
            category_gap_score = (1 - success_rate) * 50
            priority_score = {
                "High": 20, "Normal": 10, "Low": 0
            }.get(challenge.get("priority", "Normal"), 10)
            difficulty_score = {
                "Easy": 15, "Medium": 10, "Hard": 5, "Insane": 0
            }.get(challenge.get("difficulty", "Medium"), 10)
            try:
                points_score = min(max(int(challenge.get("points", 0)), 0) / 10, 10)
            except (TypeError, ValueError):
                points_score = 0

            score = category_gap_score + priority_score + difficulty_score + points_score
            reasons = []
            if stats["total"] >= 2 and success_rate < 0.5:
                reasons.append("weak category")
            if challenge.get("priority") == "High":
                reasons.append("high priority")
            if challenge.get("difficulty", "Medium") in ("Easy", "Medium"):
                reasons.append("accessible difficulty")
            if not reasons:
                reasons.append("good next practice option")

            recommendations.append({
                "index": index,
                "challenge": challenge,
                "score": score,
                "reason": ", ".join(reasons)
            })

        recommendations.sort(
            key=lambda item: (
                -item["score"],
                item["challenge"].get("name", "").casefold()
            )
        )

        dialog = tk.Toplevel(self.root)
        dialog.title("Recommended Challenges")
        dialog.geometry("850x480")
        dialog.minsize(650, 350)
        dialog.transient(self.root)

        frame = ttk.Frame(dialog, padding=14)
        frame.pack(fill="both", expand=True)
        ttk.Label(
            frame,
            text="Your next challenges",
            font=("Segoe UI", 15, "bold")
        ).pack(anchor="w")
        ttk.Label(
            frame,
            text="Recommendations prioritize weaker categories, high priority, "
                 "manageable difficulty, and useful point values.",
            wraplength=790
        ).pack(anchor="w", pady=(3, 10))

        columns = ("name", "category", "difficulty", "priority", "points", "reason")
        table = ttk.Treeview(
            frame, columns=columns, show="headings", selectmode="browse"
        )
        headings = {
            "name": ("Challenge", 180),
            "category": ("Category", 105),
            "difficulty": ("Difficulty", 85),
            "priority": ("Priority", 75),
            "points": ("Points", 65),
            "reason": ("Why recommended", 240)
        }
        for column, (heading, width) in headings.items():
            table.heading(column, text=heading)
            table.column(
                column, width=width,
                anchor="w" if column in ("name", "category", "reason") else "center"
            )

        scroll = ttk.Scrollbar(frame, orient="vertical", command=table.yview)
        table.configure(yscrollcommand=scroll.set)
        table.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")

        for item in recommendations:
            challenge = item["challenge"]
            table.insert(
                "", tk.END, iid=str(item["index"]),
                values=(
                    challenge.get("name", "Unnamed challenge"),
                    challenge.get("category", "Uncategorised"),
                    challenge.get("difficulty", "Medium"),
                    challenge.get("priority", "Normal"),
                    challenge.get("points", 0),
                    item["reason"]
                )
            )

        if recommendations:
            table.selection_set(str(recommendations[0]["index"]))
        else:
            ttk.Label(
                frame, text="No unsolved challenges. Everything is marked solved!"
            ).pack(anchor="w", pady=12)

        def open_selected_recommendation():
            selected = table.selection()
            if not selected:
                messagebox.showinfo(
                    "Select a challenge",
                    "Choose a recommended challenge first.",
                    parent=dialog
                )
                return
            index = int(selected[0])
            dialog.destroy()
            self.open_challenge_workspace(self.data["challenges"][index])

        ttk.Button(
            frame, text="Open Selected Workspace",
            command=open_selected_recommendation
        ).pack(anchor="e", pady=(10, 0))

    def open_challenge_workspace(self, challenge=None):
        """Open a focused workspace for the selected challenge."""
        if challenge is None:
            selected = self.challenge_list.selection()
            if not selected:
                messagebox.showinfo(
                    "Select a challenge",
                    "Choose a challenge before opening its workspace."
                )
                return

            challenge = self.visible_challenges[int(selected[0])]
        dialog = tk.Toplevel(self.root)
        dialog.title(f"Workspace — {challenge.get('name', 'Challenge')}")
        dialog.geometry("820x700")
        dialog.minsize(650, 560)
        dialog.transient(self.root)

        outer = ttk.Frame(dialog, padding=16)
        outer.pack(fill="both", expand=True)

        ttk.Label(
            outer, text=challenge.get("name", "Unnamed challenge"),
            font=("Segoe UI", 17, "bold")
        ).pack(anchor="w")
        ttk.Label(
            outer,
            text=f"{challenge.get('category', 'Uncategorised')}  ·  "
                 f"{challenge.get('difficulty', 'Medium')}  ·  "
                 f"{challenge.get('points', 0)} points",
            foreground="#64748b"
        ).pack(anchor="w", pady=(2, 12))

        controls = ttk.LabelFrame(outer, text="Challenge progress", padding=10)
        controls.pack(fill="x", pady=(0, 12))

        ttk.Label(controls, text="Status").grid(
            row=0, column=0, sticky="w", padx=(0, 8), pady=4
        )
        progress_var = tk.StringVar(
            value=challenge.get(
                "progress",
                "Solved" if challenge.get("flag", "").strip() else "Not Started"
            )
        )
        progress_combo = ttk.Combobox(
            controls, textvariable=progress_var,
            values=["Not Started", "In Progress", "Stuck", "Solved"],
            state="readonly", width=18
        )
        progress_combo.grid(row=0, column=1, sticky="w", pady=4)

        ttk.Label(controls, text="Captured flag").grid(
            row=1, column=0, sticky="w", padx=(0, 8), pady=4
        )
        flag_entry = ttk.Entry(controls, width=58)
        flag_entry.grid(row=1, column=1, sticky="ew", pady=4)
        flag_entry.insert(0, challenge.get("flag", ""))
        controls.columnconfigure(1, weight=1)

        ttk.Label(outer, text="Working notes", font=("Segoe UI", 11, "bold")).pack(
            anchor="w", pady=(0, 5)
        )
        notes_frame = ttk.Frame(outer)
        notes_frame.pack(fill="both", expand=True)
        notes_text = tk.Text(
            notes_frame, wrap="word", undo=True,
            font=("Consolas", 10), padx=10, pady=8
        )
        notes_scroll = ttk.Scrollbar(
            notes_frame, orient="vertical", command=notes_text.yview
        )
        notes_text.configure(yscrollcommand=notes_scroll.set)
        notes_text.pack(side="left", fill="both", expand=True)
        notes_scroll.pack(side="right", fill="y")
        notes_text.insert("1.0", challenge.get("workspace_notes", ""))

        attachment_box = ttk.LabelFrame(
            outer, text="Attachments", padding=8
        )
        attachment_box.pack(fill="x", pady=(10, 0))
        attachment_list = tk.Listbox(
            attachment_box, height=3, exportselection=False
        )
        attachment_list.pack(fill="x")

        attachment_paths = challenge.get("attachments", [])
        for path in attachment_paths:
            attachment_list.insert(tk.END, Path(path).name)

        def open_selected_attachment():
            choice = attachment_list.curselection()
            if not choice:
                messagebox.showinfo(
                    "Select an attachment",
                    "Choose an attachment to open.",
                    parent=dialog
                )
                return
            path = Path(attachment_paths[choice[0]])
            if not path.is_file():
                messagebox.showwarning(
                    "Attachment missing",
                    f"Could not find this file:\n{path}",
                    parent=dialog
                )
                return
            webbrowser.open(path.resolve().as_uri())

        def open_existing_writeup():
            if challenge.get("writeup", "").strip():
                self.selected_challenge_for_writeup = challenge
                self.open_writeup_viewer()

        footer = ttk.Frame(outer)
        footer.pack(fill="x", pady=(12, 0))
        ttk.Button(
            footer, text="Open Writeup", command=open_existing_writeup,
            state="normal" if challenge.get("writeup", "").strip() else "disabled"
        ).pack(side="left")
        ttk.Button(
            footer, text="Open Attachment", command=open_selected_attachment
        ).pack(side="left", padx=8)
        ttk.Button(
            footer, text="Start Timer",
            command=lambda: self.start_challenge_timer_for(challenge)
        ).pack(side="left")

        def save_workspace():
            old_flag = challenge.get("flag", "")
            old_progress = challenge.get("progress", "Not Started")
            old_notes = challenge.get("workspace_notes", "")
            challenge["flag"] = flag_entry.get().strip()
            challenge["progress"] = progress_var.get()
            challenge["workspace_notes"] = notes_text.get("1.0", "end").strip()
            if challenge["flag"] and challenge["progress"] == "Not Started":
                challenge["progress"] = "Solved"
            if self.save_and_refresh():
                self.status.config(
                    text=f"Workspace saved: {challenge.get('name', 'Challenge')}"
                )
                dialog.destroy()
            else:
                challenge["flag"] = old_flag
                challenge["progress"] = old_progress
                challenge["workspace_notes"] = old_notes

        ttk.Button(
            footer, text="Save Workspace",
            command=save_workspace, style="Accent.TButton"
        ).pack(side="right")
        ttk.Button(
            footer, text="Close", command=dialog.destroy
        ).pack(side="right", padx=8)

    def start_challenge_timer_for(self, challenge):
        """Start a timer for a challenge supplied by its workspace."""
        selected = self.challenge_list.selection()
        if selected and self.visible_challenges[int(selected[0])] is challenge:
            self.start_challenge_timer()
            return

        # The workspace can outlive a list selection change, so temporarily
        # select the matching challenge by its stable ID.
        for index, item in enumerate(self.visible_challenges):
            if item.get("id") == challenge.get("id"):
                self.challenge_list.selection_set(str(index))
                self.challenge_list.focus(str(index))
                self.start_challenge_timer()
                return
        messagebox.showinfo(
            "Challenge not visible",
            "Clear or adjust the challenge filters to start this timer."
        )

    def start_challenge_timer(self):
        """Open a timer for the currently selected challenge."""
        selected = self.challenge_list.selection()
        if not selected:
            messagebox.showinfo(
                "Select a challenge",
                "Select a challenge before starting its timer."
            )
            return

        challenge = self.visible_challenges[int(selected[0])]
        dialog = tk.Toplevel(self.root)
        dialog.title(f"Practice Timer - {challenge.get('name', 'Challenge')}")
        dialog.transient(self.root)
        dialog.resizable(False, False)

        frame = ttk.Frame(dialog, padding=22)
        frame.pack(fill="both", expand=True)

        ttk.Label(
            frame, text=challenge.get("name", "Unnamed challenge"),
            font=("Segoe UI", 12, "bold"), wraplength=360
        ).pack(pady=(0, 12))

        timer_label = ttk.Label(
            frame, text="00:00:00", font=("Segoe UI", 30, "bold")
        )
        timer_label.pack(pady=10)

        status_label = ttk.Label(frame, text="Ready")
        status_label.pack(pady=(0, 14))

        elapsed_before_start = 0.0
        started_at = None
        running = False
        after_id = None

        def elapsed_seconds():
            if running and started_at is not None:
                return elapsed_before_start + (time.monotonic() - started_at)
            return elapsed_before_start

        def update_clock():
            nonlocal after_id
            total = int(elapsed_seconds())
            hours, remainder = divmod(total, 3600)
            minutes, seconds = divmod(remainder, 60)
            timer_label.config(text=f"{hours:02d}:{minutes:02d}:{seconds:02d}")
            if running:
                after_id = dialog.after(250, update_clock)

        def start_or_resume():
            nonlocal started_at, running
            if running:
                return
            started_at = time.monotonic()
            running = True
            status_label.config(text="Timer running")
            start_button.config(text="Pause")
            update_clock()

        def pause_timer():
            nonlocal elapsed_before_start, started_at, running, after_id
            if not running:
                return
            elapsed_before_start += time.monotonic() - started_at
            started_at = None
            running = False
            if after_id is not None:
                dialog.after_cancel(after_id)
                after_id = None
            status_label.config(text="Paused")
            start_button.config(text="Resume")
            update_clock()

        def toggle_timer():
            if running:
                pause_timer()
            else:
                start_or_resume()

        def stop_and_save():
            nonlocal running, after_id
            total_seconds = elapsed_seconds()
            if total_seconds < 1:
                messagebox.showinfo(
                    "No time recorded",
                    "Run the timer for at least one second before saving.",
                    parent=dialog
                )
                return

            if not messagebox.askyesno(
                "Save timed practice",
                "Save this time to Practice Sessions?",
                parent=dialog
            ):
                return

            running = False
            if after_id is not None:
                dialog.after_cancel(after_id)
                after_id = None

            duration_minutes = max(1, int((total_seconds + 59) // 60))
            session = {
                "id": uuid.uuid4().hex,
                "date": datetime.now().strftime("%Y-%m-%d"),
                "duration": duration_minutes,
                "category": challenge.get("category", "General") or "General",
                "competition_id": challenge.get("competition_id", ""),
                "notes": f"Timed practice: {challenge.get('name', 'Unnamed challenge')}"
            }
            self.data.setdefault("sessions", []).append(session)
            if self.save_and_refresh():
                self.status.config(
                    text=f"Saved {duration_minutes} minute(s) for {challenge.get('name', 'challenge')}."
                )
                dialog.destroy()

        def close_timer():
            nonlocal running, after_id
            if running:
                running = False
            if after_id is not None:
                dialog.after_cancel(after_id)
                after_id = None
            dialog.destroy()

        start_button = ttk.Button(
            frame, text="Start", command=toggle_timer
        )
        start_button.pack(fill="x", pady=4)
        ttk.Button(
            frame, text="Stop & Save", command=stop_and_save
        ).pack(fill="x", pady=4)
        ttk.Button(
            frame, text="Close Without Saving", command=close_timer
        ).pack(fill="x", pady=4)
        dialog.protocol("WM_DELETE_WINDOW", close_timer)

    def choose_challenge_template(self):
        """Let the user choose a category-specific starter for a new challenge."""
        templates = {
            "Web": {
                "category": "Web", "points": 100, "difficulty": "Medium",
                "priority": "Normal", "tags": ["web", "enumeration"],
                "writeup": "## Summary\\n\\n## Target and Enumeration\\n\\n"
                           "## Vulnerability\\n\\n## Exploitation Steps\\n\\n"
                           "## Flag\\n\\n## Lessons Learned\\n"
            },
            "Forensics": {
                "category": "Forensics", "points": 100, "difficulty": "Medium",
                "priority": "Normal", "tags": ["forensics", "file-analysis"],
                "writeup": "## Summary\\n\\n## Evidence\\n\\n"
                           "## Analysis Tools\\n\\n## Findings\\n\\n"
                           "## Flag\\n\\n## Lessons Learned\\n"
            },
            "Cryptography": {
                "category": "Cryptography", "points": 100, "difficulty": "Medium",
                "priority": "Normal", "tags": ["crypto", "encoding"],
                "writeup": "## Summary\\n\\n## Cipher / Encoding\\n\\n"
                           "## Analysis\\n\\n## Solution\\n\\n"
                           "## Flag\\n\\n## Lessons Learned\\n"
            },
            "Reverse Engineering": {
                "category": "Reverse Engineering", "points": 150,
                "difficulty": "Hard", "priority": "Normal",
                "tags": ["reverse-engineering", "binary-analysis"],
                "writeup": "## Summary\\n\\n## Binary Information\\n\\n"
                           "## Static Analysis\\n\\n## Dynamic Analysis\\n\\n"
                           "## Solution\\n\\n## Flag\\n\\n## Lessons Learned\\n"
            },
            "OSINT": {
                "category": "OSINT", "points": 100, "difficulty": "Medium",
                "priority": "Normal", "tags": ["osint", "reconnaissance"],
                "writeup": "## Summary\\n\\n## Starting Clues\\n\\n"
                           "## Search Process\\n\\n## Sources and Verification\\n\\n"
                           "## Flag\\n\\n## Lessons Learned\\n"
            },
            "Pwn": {
                "category": "Pwn", "points": 200, "difficulty": "Hard",
                "priority": "High", "tags": ["pwn", "binary-exploitation"],
                "writeup": "## Summary\\n\\n## Binary Protections\\n\\n"
                           "## Vulnerability Analysis\\n\\n"
                           "## Exploit Development\\n\\n"
                           "## Flag\\n\\n## Lessons Learned\\n"
            },
            "Misc": {
                "category": "Misc", "points": 100, "difficulty": "Medium",
                "priority": "Normal", "tags": ["misc"],
                "writeup": "## Summary\\n\\n## Challenge Clues\\n\\n"
                           "## Investigation\\n\\n## Solution\\n\\n"
                           "## Flag\\n\\n## Lessons Learned\\n"
            }
        }
        dialog = tk.Toplevel(self.root)
        dialog.title("Choose a Challenge Template")
        dialog.transient(self.root)
        dialog.grab_set()
        dialog.resizable(False, False)
        frame = ttk.Frame(dialog, padding=16)
        frame.pack(fill="both", expand=True)
        ttk.Label(
            frame, text="Start with a category template",
            font=("Segoe UI", 13, "bold")
        ).pack(anchor="w")
        ttk.Label(
            frame,
            text="Templates prefill category, suggested points, difficulty, tags, and a writeup outline."
        ).pack(anchor="w", pady=(4, 10))
        selected = tk.StringVar(value="Web")
        combo = ttk.Combobox(
            frame, textvariable=selected, values=list(templates),
            state="readonly", width=30
        )
        combo.pack(fill="x")
        description = ttk.Label(frame, text="", wraplength=360)
        description.pack(anchor="w", pady=10)

        descriptions = {
            "Web": "For websites, APIs, authentication, and injection flaws.",
            "Forensics": "For disk, memory, network, and file investigations.",
            "Cryptography": "For ciphers, encoding, hashes, and key analysis.",
            "Reverse Engineering": "For analyzing compiled programs and binaries.",
            "OSINT": "For finding and verifying information from public sources.",
            "Pwn": "For binary exploitation and memory-corruption challenges.",
            "Misc": "For puzzles and challenges that do not fit other categories."
        }

        def update_description(event=None):
            description.config(text=descriptions.get(selected.get(), ""))

        def create_from_template():
            template = templates[selected.get()].copy()
            dialog.destroy()
            self.challenge_form("Add Challenge from Template", template=template)

        combo.bind("<<ComboboxSelected>>", update_description)
        update_description()
        buttons = ttk.Frame(frame)
        buttons.pack(fill="x")
        ttk.Button(buttons, text="Cancel", command=dialog.destroy).pack(side="right")
        ttk.Button(
            buttons, text="Continue", command=create_from_template
        ).pack(side="right", padx=8)

    def add_challenge(self):
        self.challenge_form("Add Challenge")

    def edit_challenge(self):
        selected = self.challenge_list.selection()
        if not selected:
            messagebox.showinfo(
                "Select a challenge", "Choose a challenge to edit."
            )
            return

        challenge = self.visible_challenges[int(selected[0])]
        self.challenge_form("Edit Challenge", challenge)

    def challenge_form(self, title, existing=None, template=None):
        """Open a form for adding or editing a challenge."""
        dialog = tk.Toplevel(self.root)
        dialog.title(title)
        dialog.transient(self.root)
        dialog.grab_set()
        dialog.resizable(True, True)
        dialog.geometry("650x900")
        dialog.minsize(580, 720)

        frame = ttk.Frame(dialog, padding=18)
        frame.pack(fill="both", expand=True)

        ttk.Label(frame, text="Challenge name").grid(
            row=0, column=0, sticky="w", pady=6
        )
        name_entry = ttk.Entry(frame, width=35)
        name_entry.grid(row=0, column=1, pady=6)

        ttk.Label(frame, text="Category").grid(
            row=1, column=0, sticky="w", pady=6
        )
        category_entry = ttk.Combobox(
            frame, width=32,
            values=sorted(self.data.get("categories", []), key=str.lower)
        )
        category_entry.grid(row=1, column=1, pady=6)
        if template and existing is None:
            category_entry.set(template.get("category", ""))

        ttk.Label(frame, text="Points").grid(
            row=2, column=0, sticky="w", pady=6
        )
        points_entry = ttk.Entry(frame, width=35)
        points_entry.grid(row=2, column=1, pady=6)
        if template and existing is None:
            points_entry.insert(0, str(template.get("points", 100)))

        ttk.Label(frame, text="Competition").grid(
            row=3, column=0, sticky="w", pady=6
        )
        competition_options = ["No competition"] + [
            competition.get("name", "Unnamed competition")
            for competition in self.data["competitions"]
        ]
        competition_combo = ttk.Combobox(
            frame, width=32, values=competition_options, state="readonly"
        )
        competition_combo.grid(row=3, column=1, pady=6)

        if existing:
            name_entry.insert(0, existing.get("name", ""))
            category_entry.insert(0, existing.get("category", ""))
            points_entry.insert(0, str(existing.get("points", "")))

            current_competition = 0
            for index, competition in enumerate(self.data["competitions"], start=1):
                if competition.get("id") == existing.get("competition_id"):
                    current_competition = index
                    break
            competition_combo.current(current_competition)
        else:
            competition_combo.current(0)

        ttk.Label(frame, text="Difficulty").grid(
            row=4, column=0, sticky="w", pady=6
        )
        difficulty_combo = ttk.Combobox(
            frame, width=32,
            values=["Easy", "Medium", "Hard", "Insane"],
            state="readonly"
        )
        difficulty_combo.grid(row=4, column=1, pady=6)
        difficulty_combo.set(existing.get("difficulty", "Medium") if existing else template.get("difficulty", "Medium") if template else "Medium")

        ttk.Label(frame, text="Priority").grid(
            row=5, column=0, sticky="w", pady=6
        )
        priority_combo = ttk.Combobox(
            frame, width=32,
            values=["Low", "Normal", "High"],
            state="readonly"
        )
        priority_combo.grid(row=5, column=1, pady=6)
        priority_combo.set(existing.get("priority", "Normal") if existing else template.get("priority", "Normal") if template else "Normal")

        ttk.Label(frame, text="Progress").grid(
            row=6, column=0, sticky="w", pady=6
        )
        progress_combo = ttk.Combobox(
            frame, width=32,
            values=["Not Started", "In Progress", "Stuck", "Solved"],
            state="readonly"
        )
        progress_combo.grid(row=6, column=1, pady=6)
        progress_combo.set(
            existing.get(
                "progress",
                "Solved" if existing.get("flag", "").strip() else "Not Started"
            ) if existing else "Not Started"
        )

        ttk.Label(frame, text="Tags").grid(
            row=7, column=0, sticky="w", pady=6
        )
        tags_entry = ttk.Entry(frame, width=35)
        tags_entry.grid(row=7, column=1, pady=6)
        ttk.Label(
            frame, text="Separate tags with commas",
            font=("Segoe UI", 8)
        ).grid(row=8, column=1, sticky="w")

        ttk.Label(frame, text="Attachments").grid(
            row=9, column=0, sticky="nw", pady=6
        )
        attachment_frame = ttk.Frame(frame)
        attachment_frame.grid(row=9, column=1, sticky="ew", pady=6)
        attachment_list = tk.Listbox(
            attachment_frame, width=35, height=4, exportselection=False
        )
        attachment_list.pack(fill="x")
        attachment_paths = list(existing.get("attachments", [])) if existing else []

        def refresh_attachments():
            attachment_list.delete(0, tk.END)
            for path in attachment_paths:
                attachment_list.insert(tk.END, Path(path).name)

        def add_attachments():
            selected_files = filedialog.askopenfilenames(
                title="Select challenge evidence or screenshots",
                parent=dialog
            )
            if not selected_files:
                return

            challenge_id = existing.get("id") if existing else new_challenge_id
            target_folder = APP_DIR / "attachments" / challenge_id
            try:
                target_folder.mkdir(parents=True, exist_ok=True)
                for source_name in selected_files:
                    source = Path(source_name)
                    destination = target_folder / source.name
                    if destination.exists():
                        destination = target_folder / f"{uuid.uuid4().hex[:8]}_{source.name}"
                    shutil.copy2(source, destination)
                    attachment_paths.append(str(destination))
            except OSError as error:
                messagebox.showerror(
                    "Attachment error", f"Could not copy the selected file:\n{error}",
                    parent=dialog
                )
            refresh_attachments()

        def open_attachment():
            selected = attachment_list.curselection()
            if not selected:
                messagebox.showinfo(
                    "Select an attachment", "Choose an attachment to open.",
                    parent=dialog
                )
                return
            attachment_path = Path(attachment_paths[selected[0]]).resolve()
            if not attachment_path.is_file():
                messagebox.showerror(
                    "File not found",
                    "This attachment is missing. You may need to add it again.",
                    parent=dialog
                )
                return
            webbrowser.open(attachment_path.as_uri())

        def remove_attachment():
            selected = attachment_list.curselection()
            if not selected:
                messagebox.showinfo(
                    "Select an attachment", "Choose an attachment to remove.",
                    parent=dialog
                )
                return
            attachment_paths.pop(selected[0])
            refresh_attachments()

        attachment_buttons = ttk.Frame(attachment_frame)
        attachment_buttons.pack(fill="x", pady=(5, 0))
        ttk.Button(
            attachment_buttons, text="Add Files", command=add_attachments
        ).pack(side="left")
        ttk.Button(
            attachment_buttons, text="Open Selected", command=open_attachment
        ).pack(side="left", padx=6)
        ttk.Button(
            attachment_buttons, text="Remove Selected", command=remove_attachment
        ).pack(side="left")
        refresh_attachments()

        ttk.Label(frame, text="Captured flag").grid(
            row=10, column=0, sticky="w", pady=6
        )
        flag_entry = ttk.Entry(frame, width=35)
        flag_entry.grid(row=10, column=1, pady=6)

        ttk.Label(frame, text="Writeup / notes").grid(
            row=11, column=0, sticky="nw", pady=6
        )
        writeup_area = ttk.Frame(frame)
        writeup_area.grid(row=11, column=1, sticky="nsew", pady=6)
        writeup_text = tk.Text(
            writeup_area, width=42, height=12, wrap="word",
            undo=True, maxundo=-1
        )
        writeup_scroll = ttk.Scrollbar(
            writeup_area, orient="vertical", command=writeup_text.yview
        )
        writeup_text.configure(yscrollcommand=writeup_scroll.set)
        writeup_text.pack(side="left", fill="both", expand=True)
        writeup_scroll.pack(side="right", fill="y")

        def insert_writeup_template():
            if writeup_text.get("1.0", "end").strip():
                return
            template = (
                "## Summary\n\n"
                "## Enumeration\n\n"
                "## Exploitation\n\n"
                "## Flag\n\n"
                "## Lessons Learned\n"
            )
            writeup_text.insert("1.0", template)
            writeup_text.focus_set()

        ttk.Button(
            writeup_area, text="Insert writeup template",
            command=insert_writeup_template
        ).pack(anchor="w", pady=(5, 0))

        ttk.Label(frame, text="Collections").grid(
            row=12, column=0, sticky="w", pady=6
        )
        collections_entry = ttk.Entry(frame, width=35)
        collections_entry.grid(row=12, column=1, pady=6)
        ttk.Label(
            frame, text="Separate collection names with commas",
            font=("Segoe UI", 8)
        ).grid(row=13, column=1, sticky="w")

        ttk.Label(frame, text="Prerequisites").grid(
            row=14, column=0, sticky="nw", pady=6
        )
        dependency_frame = ttk.Frame(frame)
        dependency_frame.grid(row=14, column=1, sticky="ew", pady=6)
        dependency_list = tk.Listbox(
            dependency_frame, width=38, height=5,
            selectmode="multiple", exportselection=False
        )
        dependency_scroll = ttk.Scrollbar(
            dependency_frame, orient="vertical",
            command=dependency_list.yview
        )
        dependency_list.configure(yscrollcommand=dependency_scroll.set)
        dependency_list.pack(side="left", fill="both", expand=True)
        dependency_scroll.pack(side="right", fill="y")
        ttk.Label(
            frame,
            text="Select challenges that should be solved first (Ctrl-click for multiple).",
            font=("Segoe UI", 8), wraplength=300
        ).grid(row=15, column=1, sticky="w")

        available_prerequisites = [
            item for item in self.data.get("challenges", [])
            if item is not existing and item.get("id")
        ]
        available_prerequisites.sort(
            key=lambda item: item.get("name", "").casefold()
        )
        for prerequisite in available_prerequisites:
            dependency_list.insert(
                tk.END,
                f"{prerequisite.get('name', 'Unnamed')} "
                f"({prerequisite.get('category', 'Uncategorised')})"
            )

        new_challenge_id = uuid.uuid4().hex
        if existing:
            tags_entry.insert(0, ", ".join(existing.get("tags", [])))
            collections_entry.insert(0, ", ".join(existing.get("collections", [])))
            flag_entry.insert(0, existing.get("flag", ""))
            writeup_text.insert("1.0", existing.get("writeup", ""))
            existing_dependencies = set(existing.get("dependencies", []))
            for index, prerequisite in enumerate(available_prerequisites):
                if prerequisite.get("id") in existing_dependencies:
                    dependency_list.selection_set(index)
        elif template:
            tags_entry.insert(0, ", ".join(template.get("tags", [])))
            writeup_text.insert("1.0", template.get("writeup", ""))

        def save_challenge():
            name = name_entry.get().strip()
            category = category_entry.get().strip()
            points_text = points_entry.get().strip()

            if not name or not category or not points_text:
                messagebox.showwarning(
                    "Missing information",
                    "Please fill in all three fields.",
                    parent=dialog
                )
                return

            try:
                points = int(points_text)
                if points < 0:
                    raise ValueError
            except ValueError:
                messagebox.showwarning(
                    "Invalid points",
                    "Points must be a whole number equal to or greater than zero.",
                    parent=dialog
                )
                return

            selected_competition = competition_combo.current()
            competition_id = ""
            if selected_competition > 0:
                competition_id = self.data["competitions"][selected_competition - 1]["id"]

            saved_categories = self.data.setdefault("categories", [])
            if category.casefold() not in {item.casefold() for item in saved_categories}:
                saved_categories.append(category)

            selected_dependencies = [
                available_prerequisites[index].get("id")
                for index in dependency_list.curselection()
            ]
            challenge_id = existing.get("id", new_challenge_id) if existing else new_challenge_id
            dependency_lookup = {
                item.get("id"): item
                for item in self.data.get("challenges", [])
                if item.get("id")
            }

            def reaches_challenge(start_id, target_id, visited=None):
                if start_id == target_id:
                    return True
                visited = visited or set()
                if start_id in visited:
                    return False
                visited.add(start_id)
                current = dependency_lookup.get(start_id, {})
                return any(
                    reaches_challenge(next_id, target_id, visited)
                    for next_id in current.get("dependencies", [])
                )

            if any(
                reaches_challenge(dependency_id, challenge_id)
                for dependency_id in selected_dependencies
            ):
                messagebox.showwarning(
                    "Circular prerequisite",
                    "These prerequisites would create a dependency cycle. "
                    "Remove the conflicting selection and try again.",
                    parent=dialog
                )
                return

            challenge = {
                "id": existing.get("id", new_challenge_id) if existing else new_challenge_id,
                "attachments": attachment_paths.copy(),
                "name": name,
                "category": category,
                "points": points,
                "difficulty": difficulty_combo.get(),
                "priority": priority_combo.get(),
                "progress": progress_combo.get(),
                "tags": list(dict.fromkeys(
                    tag.strip() for tag in tags_entry.get().split(",")
                    if tag.strip()
                )),
                "collections": list(dict.fromkeys(
                    item.strip() for item in collections_entry.get().split(",")
                    if item.strip()
                )),
                "dependencies": selected_dependencies,
                "competition_id": competition_id,
                "flag": flag_entry.get().strip(),
                "writeup": writeup_text.get("1.0", "end").strip()
            }

            if existing is None:
                self.data["challenges"].append(challenge)
                action = "Added"
            else:
                existing.update(challenge)
                action = "Updated"

            if self.save_and_refresh():
                self.status.config(text=f"{action} challenge: {name}")
                dialog.destroy()

        buttons = ttk.Frame(frame)
        buttons.grid(row=16, column=1, sticky="e", pady=(12, 0))
        ttk.Button(
            buttons, text="Cancel", command=dialog.destroy
        ).pack(side="right", padx=(8, 0))
        ttk.Button(
            buttons, text="Save", command=save_challenge
        ).pack(side="right")

        name_entry.focus_set()

    def delete_challenge(self):
        selected = self.challenge_list.selection()
        if not selected:
            messagebox.showinfo(
                "Select a challenge", "Choose a challenge first."
            )
            return

        challenge = self.visible_challenges[int(selected[0])]
        name = challenge["name"]
        if not messagebox.askyesno(
            "Confirm deletion", f"Delete the challenge '{name}'?"
        ):
            return

        self.data["challenges"].remove(challenge)
        if self.save_and_refresh():
            self.status.config(text=f"Deleted challenge: {name}")

    def save_and_refresh(self):
        try:
            save_data(self.data)
            self.refresh_lists()
            return True
        except OSError as error:
            messagebox.showerror(
                "Save error", f"Could not save data:\n{error}"
            )
            return False

    def refresh_lists(self):
        self.competition_list.delete(0, tk.END)
        for competition in self.data["competitions"]:
            self.competition_list.insert(
                tk.END, competition.get("name", "Unnamed competition")
            )

        self.filter_challenges()
        self.show_competition_details()
        self.refresh_dashboard()
        self.refresh_sessions()

    def open_review_tracker(self):
        """Track challenge attempts and schedule future reviews."""
        dialog = tk.Toplevel(self.root)
        dialog.title("Challenge Review Tracker")
        dialog.geometry("850x590")
        dialog.minsize(700, 480)
        dialog.transient(self.root)

        outer = ttk.Frame(dialog, padding=16)
        outer.pack(fill="both", expand=True)
        ttk.Label(
            outer, text="Challenge Review Tracker",
            font=("Segoe UI", 17, "bold")
        ).pack(anchor="w")
        ttk.Label(
            outer,
            text="Record when you last attempted a challenge and schedule when to revisit it.",
            wraplength=800
        ).pack(anchor="w", pady=(4, 12))

        filter_row = ttk.Frame(outer)
        filter_row.pack(fill="x", pady=(0, 8))
        ttk.Label(filter_row, text="Show").pack(side="left")
        filter_var = tk.StringVar(value="All challenges")
        filter_combo = ttk.Combobox(
            filter_row, textvariable=filter_var,
            values=["All challenges", "Due for review", "Upcoming", "Not scheduled"],
            state="readonly", width=20
        )
        filter_combo.pack(side="left", padx=8)

        columns = ("challenge", "last", "next", "status")
        table = ttk.Treeview(
            outer, columns=columns, show="headings", height=15,
            selectmode="browse"
        )
        for column, heading, width in [
            ("challenge", "Challenge", 310),
            ("last", "Last Attempted", 145),
            ("next", "Next Review", 145),
            ("status", "Review Status", 150)
        ]:
            table.heading(column, text=heading)
            table.column(column, width=width, anchor="w")
        table.pack(fill="both", expand=True)

        def review_status(challenge):
            next_date = challenge.get("next_review", "").strip()
            if not next_date:
                return "Not scheduled"
            try:
                due_date = datetime.strptime(next_date, "%Y-%m-%d").date()
            except ValueError:
                return "Invalid date"
            today = datetime.now().date()
            if due_date < today:
                return "Overdue"
            if due_date == today:
                return "Due today"
            return "Upcoming"

        def refresh_table():
            for item in table.get_children():
                table.delete(item)
            today = datetime.now().date()
            for challenge in self.data.get("challenges", []):
                status = review_status(challenge)
                selected_filter = filter_var.get()
                if selected_filter == "Due for review" and status not in ("Overdue", "Due today"):
                    continue
                if selected_filter == "Upcoming" and status != "Upcoming":
                    continue
                if selected_filter == "Not scheduled" and status != "Not scheduled":
                    continue
                table.insert(
                    "", "end", iid=challenge.get("id"),
                    values=(
                        challenge.get("name", "Unnamed"),
                        challenge.get("last_reviewed", "—") or "—",
                        challenge.get("next_review", "—") or "—",
                        status
                    )
                )

        filter_combo.bind("<<ComboboxSelected>>", lambda event: refresh_table())
        refresh_table()

        schedule_frame = ttk.LabelFrame(
            outer, text="Review schedule", padding=10
        )
        schedule_frame.pack(fill="x", pady=(12, 8))
        ttk.Label(schedule_frame, text="Review again in").pack(side="left")
        interval_var = tk.StringVar(value="7 days")
        interval_combo = ttk.Combobox(
            schedule_frame, textvariable=interval_var,
            values=["1 day", "3 days", "7 days", "14 days", "30 days", "60 days", "90 days"],
            state="readonly", width=12
        )
        interval_combo.pack(side="left", padx=8)
        ttk.Label(
            schedule_frame, text="Or set a date (YYYY-MM-DD)"
        ).pack(side="left", padx=(12, 5))
        date_entry = ttk.Entry(schedule_frame, width=13)
        date_entry.pack(side="left")

        def selected_challenge():
            selection = table.selection()
            if not selection:
                messagebox.showinfo(
                    "Select a challenge", "Choose a challenge from the table.",
                    parent=dialog
                )
                return None
            challenge_id = selection[0]
            return next(
                (item for item in self.data.get("challenges", [])
                 if item.get("id") == challenge_id), None
            )

        def save_review(next_review):
            challenge = selected_challenge()
            if challenge is None:
                return
            today_text = datetime.now().date().isoformat()
            challenge["last_reviewed"] = today_text
            challenge["next_review"] = next_review
            history = challenge.setdefault("review_history", [])
            history.append({
                "attempted_on": today_text,
                "scheduled_for": next_review
            })
            if self.save_and_refresh():
                refresh_table()
                table.selection_set(challenge.get("id"))
                messagebox.showinfo(
                    "Review recorded",
                    f"Recorded today's attempt. Next review: {next_review}.",
                    parent=dialog
                )

        def mark_attempted():
            try:
                days = int(interval_var.get().split()[0])
            except (ValueError, IndexError):
                messagebox.showwarning(
                    "Choose an interval", "Select a valid review interval.",
                    parent=dialog
                )
                return
            next_review = (datetime.now().date() + timedelta(days=days)).isoformat()
            save_review(next_review)

        def set_review_date():
            date_text = date_entry.get().strip()
            try:
                parsed_date = datetime.strptime(date_text, "%Y-%m-%d").date()
            except ValueError:
                messagebox.showwarning(
                    "Invalid date", "Enter the date in YYYY-MM-DD format.",
                    parent=dialog
                )
                return
            if parsed_date < datetime.now().date():
                messagebox.showwarning(
                    "Date has passed", "Choose today or a future date.",
                    parent=dialog
                )
                return
            challenge = selected_challenge()
            if challenge is None:
                return
            challenge["next_review"] = parsed_date.isoformat()
            if self.save_and_refresh():
                refresh_table()
                table.selection_set(challenge.get("id"))
                date_entry.delete(0, tk.END)

        actions = ttk.Frame(outer)
        actions.pack(fill="x")
        ttk.Button(
            actions, text="Mark Attempted & Schedule",
            command=mark_attempted
        ).pack(side="left")
        ttk.Button(
            actions, text="Set Review Date",
            command=set_review_date
        ).pack(side="left", padx=8)
        ttk.Button(
            actions, text="Close", command=dialog.destroy
        ).pack(side="right")

    def manage_learning_paths(self):
        """Create and maintain ordered challenge learning paths."""
        dialog = tk.Toplevel(self.root)
        dialog.title("Challenge Learning Paths")
        dialog.geometry("650x620")
        dialog.minsize(560, 500)
        dialog.transient(self.root)
        dialog.grab_set()

        frame = ttk.Frame(dialog, padding=16)
        frame.pack(fill="both", expand=True)
        ttk.Label(
            frame, text="Challenge Learning Paths",
            font=("Segoe UI", 17, "bold")
        ).pack(anchor="w")
        ttk.Label(
            frame,
            text="Build an ordered study route by adding challenges and moving them into the order you want to follow.",
            wraplength=590
        ).pack(anchor="w", pady=(4, 12))

        path_row = ttk.Frame(frame)
        path_row.pack(fill="x", pady=(0, 10))
        ttk.Label(path_row, text="Saved path").pack(side="left")
        path_names = [
            item.get("name", "Unnamed path")
            for item in self.data.get("learning_paths", [])
        ]
        path_combo = ttk.Combobox(
            path_row, values=path_names, state="readonly", width=28
        )
        path_combo.pack(side="left", padx=8)
        name_entry = ttk.Entry(path_row)
        name_entry.pack(side="left", fill="x", expand=True)

        ttk.Label(frame, text="Challenges in learning order").pack(anchor="w")
        list_frame = ttk.Frame(frame)
        list_frame.pack(fill="both", expand=True, pady=(5, 10))
        path_list = tk.Listbox(list_frame, height=13, exportselection=False)
        path_list.pack(side="left", fill="both", expand=True)
        scroll = ttk.Scrollbar(
            list_frame, orient="vertical", command=path_list.yview
        )
        scroll.pack(side="right", fill="y")
        path_list.configure(yscrollcommand=scroll.set)

        challenge_lookup = {
            item.get("id"): item for item in self.data.get("challenges", [])
            if item.get("id")
        }
        ordered_ids = []

        def refresh_path_list():
            path_list.delete(0, tk.END)
            for index, challenge_id in enumerate(ordered_ids, start=1):
                item = challenge_lookup.get(challenge_id)
                label = item.get("name", "Missing challenge") if item else "Missing challenge"
                path_list.insert(tk.END, f"{index}. {label}")

        def load_path(event=None):
            selected_name = path_combo.get()
            path = next(
                (item for item in self.data.get("learning_paths", [])
                 if item.get("name") == selected_name), None
            )
            ordered_ids.clear()
            if path:
                ordered_ids.extend(
                    challenge_id for challenge_id in path.get("challenge_ids", [])
                    if challenge_id in challenge_lookup
                )
                name_entry.delete(0, tk.END)
                name_entry.insert(0, path.get("name", ""))
            refresh_path_list()

        path_combo.bind("<<ComboboxSelected>>", load_path)

        challenge_options = [
            f"{item.get('name', 'Unnamed')} — {item.get('category', 'Uncategorised')}"
            for item in self.data.get("challenges", [])
        ]
        challenge_combo = ttk.Combobox(
            frame, values=challenge_options, state="readonly"
        )
        challenge_combo.pack(fill="x", pady=(0, 6))

        def add_challenge():
            index = challenge_combo.current()
            if index < 0:
                return
            challenge_id = self.data["challenges"][index].get("id")
            if not challenge_id:
                messagebox.showwarning(
                    "Challenge unavailable",
                    "This challenge has no internal ID. Edit and save it first.",
                    parent=dialog
                )
                return
            if challenge_id in ordered_ids:
                messagebox.showinfo(
                    "Already added", "That challenge is already in this path.",
                    parent=dialog
                )
                return
            ordered_ids.append(challenge_id)
            refresh_path_list()
            path_list.selection_set(tk.END)

        controls = ttk.Frame(frame)
        controls.pack(fill="x", pady=(0, 10))
        ttk.Button(controls, text="Add Challenge", command=add_challenge).pack(side="left")

        def move_selected(offset):
            selection = path_list.curselection()
            if not selection:
                return
            old_index = selection[0]
            new_index = old_index + offset
            if not 0 <= new_index < len(ordered_ids):
                return
            ordered_ids[old_index], ordered_ids[new_index] = (
                ordered_ids[new_index], ordered_ids[old_index]
            )
            refresh_path_list()
            path_list.selection_set(new_index)

        ttk.Button(controls, text="Move Up", command=lambda: move_selected(-1)).pack(side="left", padx=6)
        ttk.Button(controls, text="Move Down", command=lambda: move_selected(1)).pack(side="left")

        def remove_selected():
            selection = path_list.curselection()
            if selection:
                ordered_ids.pop(selection[0])
                refresh_path_list()

        ttk.Button(
            controls, text="Remove Challenge", command=remove_selected
        ).pack(side="left", padx=6)

        def delete_path():
            selected_name = path_combo.get()
            paths = self.data.setdefault("learning_paths", [])
            path = next((item for item in paths if item.get("name") == selected_name), None)
            if not path:
                return
            if not messagebox.askyesno(
                "Delete learning path",
                f"Delete '{selected_name}'? The challenges themselves will remain.",
                parent=dialog
            ):
                return
            paths.remove(path)
            path_combo.configure(values=[item.get("name", "") for item in paths])
            path_combo.set("")
            name_entry.delete(0, tk.END)
            ordered_ids.clear()
            refresh_path_list()
            self.save_and_refresh()

        def save_path():
            name = name_entry.get().strip()
            if not name:
                messagebox.showwarning(
                    "Path name required", "Enter a name for this learning path.",
                    parent=dialog
                )
                return
            paths = self.data.setdefault("learning_paths", [])
            selected_name = path_combo.get()
            existing_path = next(
                (item for item in paths if item.get("name") == selected_name), None
            )
            duplicate = next(
                (item for item in paths
                 if item is not existing_path
                 and item.get("name", "").casefold() == name.casefold()), None
            )
            if duplicate:
                messagebox.showwarning(
                    "Name already exists", "Choose a different path name.",
                    parent=dialog
                )
                return
            if existing_path:
                existing_path["name"] = name
                existing_path["challenge_ids"] = list(ordered_ids)
            else:
                paths.append({
                    "id": uuid.uuid4().hex,
                    "name": name,
                    "challenge_ids": list(ordered_ids)
                })
            if self.save_and_refresh():
                path_names_now = [item.get("name", "") for item in paths]
                path_combo.configure(values=path_names_now)
                path_combo.set(name)
                messagebox.showinfo(
                    "Learning path saved",
                    f"Saved '{name}' with {len(ordered_ids)} challenges.",
                    parent=dialog
                )

        footer = ttk.Frame(frame)
        footer.pack(fill="x")
        ttk.Button(
            footer, text="Delete Selected Path", command=delete_path
        ).pack(side="left")
        ttk.Button(
            footer, text="Save Learning Path", command=save_path
        ).pack(side="right")

        if path_names:
            path_combo.current(0)
            load_path()

    def manage_collections(self):
        """Create and remove reusable challenge collections."""
        dialog = tk.Toplevel(self.root)
        dialog.title("Manage Challenge Collections")
        dialog.geometry("440x430")
        dialog.transient(self.root)
        dialog.grab_set()

        frame = ttk.Frame(dialog, padding=16)
        frame.pack(fill="both", expand=True)
        ttk.Label(
            frame, text="Challenge Collections",
            font=("Segoe UI", 16, "bold")
        ).pack(anchor="w")
        ttk.Label(
            frame,
            text="Create groups such as Must Solve, OSINT Practice, or Exam Preparation.",
            wraplength=390
        ).pack(anchor="w", pady=(4, 12))

        list_frame = ttk.Frame(frame)
        list_frame.pack(fill="both", expand=True)
        collection_list = tk.Listbox(
            list_frame, height=10, exportselection=False
        )
        collection_list.pack(side="left", fill="both", expand=True)
        scrollbar = ttk.Scrollbar(
            list_frame, orient="vertical", command=collection_list.yview
        )
        scrollbar.pack(side="right", fill="y")
        collection_list.configure(yscrollcommand=scrollbar.set)

        def refresh_collection_list():
            collection_list.delete(0, tk.END)
            for name in sorted(self.data.get("collections", []), key=str.casefold):
                collection_list.insert(tk.END, name)

        entry = ttk.Entry(frame)
        entry.pack(fill="x", pady=(10, 6))

        def add_collection():
            name = entry.get().strip()
            if not name:
                return
            collections = self.data.setdefault("collections", [])
            if name.casefold() in {item.casefold() for item in collections}:
                messagebox.showinfo(
                    "Already exists", "A collection with that name already exists.",
                    parent=dialog
                )
                return
            collections.append(name)
            if self.save_and_refresh():
                entry.delete(0, tk.END)
                refresh_collection_list()

        def delete_collection():
            selected = collection_list.curselection()
            if not selected:
                messagebox.showinfo(
                    "Select a collection", "Choose a collection to delete.",
                    parent=dialog
                )
                return
            name = collection_list.get(selected[0])
            if not messagebox.askyesno(
                "Delete collection",
                f"Delete '{name}'? Challenges will remain; only this grouping will be removed.",
                parent=dialog
            ):
                return
            self.data["collections"] = [
                item for item in self.data.get("collections", [])
                if item.casefold() != name.casefold()
            ]
            for challenge in self.data.get("challenges", []):
                challenge["collections"] = [
                    item for item in challenge.get("collections", [])
                    if item.casefold() != name.casefold()
                ]
            if self.save_and_refresh():
                refresh_collection_list()

        actions = ttk.Frame(frame)
        actions.pack(fill="x", pady=(4, 0))
        ttk.Button(
            actions, text="Add Collection", command=add_collection
        ).pack(side="left")
        ttk.Button(
            actions, text="Delete Selected", command=delete_collection
        ).pack(side="left", padx=8)
        ttk.Button(
            actions, text="Close", command=dialog.destroy
        ).pack(side="right")
        refresh_collection_list()

    def toggle_selected_favorite(self):
        """Mark or unmark the selected challenge as a favorite."""
        selected = self.challenge_list.selection()
        if not selected:
            messagebox.showinfo(
                "Select a challenge",
                "Choose a challenge before changing its favorite status.",
                parent=self.root
            )
            return

        challenge = self.visible_challenges[int(selected[0])]
        old_value = bool(challenge.get("favorite", False))
        challenge["favorite"] = not old_value
        if self.save_and_refresh():
            state = "added to" if challenge["favorite"] else "removed from"
            self.status.config(
                text=f"{challenge.get('name', 'Challenge')} {state} favorites"
            )

    def toggle_selected_archive(self):
        """Archive or restore the selected challenge without deleting it."""
        selected = self.challenge_list.selection()
        if not selected:
            messagebox.showinfo(
                "Select a challenge",
                "Choose a challenge before archiving or restoring it.",
                parent=self.root
            )
            return

        challenge = self.visible_challenges[int(selected[0])]
        was_archived = bool(challenge.get("archived", False))
        challenge["archived"] = not was_archived
        if self.save_and_refresh():
            action = "archived" if challenge["archived"] else "restored"
            self.status.config(
                text=f"{challenge.get('name', 'Challenge')} {action}"
            )

    def clear_challenge_filters(self):
        """Reset the search box and both challenge filters."""
        self.challenge_search.set("")
        self.challenge_status_filter.set("All")
        self.challenge_favorite_filter.set("All")
        self.challenge_collection_filter.set("All collections")
        self.challenge_archive_filter.set("Active")
        self.challenge_progress_filter.set("All progress")
        self.challenge_category_filter.set("All categories")
        self.filter_challenges()

    def filter_challenges(self, *args):
        """Filter and sort challenges using the selected controls."""
        query = self.challenge_search.get().strip().lower()
        status_filter = self.challenge_status_filter.get()
        progress_filter = self.challenge_progress_filter.get()
        category_filter = self.challenge_category_filter.get()
        sort_option = self.challenge_sort.get()
        favorite_filter = self.challenge_favorite_filter.get()
        archive_filter = self.challenge_archive_filter.get()
        collection_filter = self.challenge_collection_filter.get()

        categories = sorted({
            item.strip() for item in self.data.get("categories", []) if item.strip()
        } | {
            challenge.get("category", "").strip() or "Uncategorised"
            for challenge in self.data["challenges"]
        }, key=str.lower)
        category_options = ["All categories"] + categories
        self.category_combo["values"] = category_options
        if category_filter not in category_options:
            self.challenge_category_filter.set("All categories")
            category_filter = "All categories"

        collection_names = sorted({
            name.strip()
            for name in self.data.get("collections", [])
            if name.strip()
        } | {
            name.strip()
            for challenge in self.data["challenges"]
            for name in challenge.get("collections", [])
            if name.strip()
        }, key=str.casefold)
        collection_options = ["All collections"] + collection_names
        self.challenge_collection_filter_combo["values"] = collection_options
        if collection_filter not in collection_options:
            self.challenge_collection_filter.set("All collections")
            collection_filter = "All collections"

        filtered_challenges = []
        for challenge in self.data["challenges"]:
            competition_name = "Unassigned"
            for competition in self.data["competitions"]:
                if competition.get("id") == challenge.get("competition_id"):
                    competition_name = competition.get("name", "Unnamed competition")
                    break

            searchable_text = " ".join([
                challenge.get("name", ""),
                challenge.get("category", ""),
                challenge.get("difficulty", "Medium"),
                challenge.get("priority", "Normal"),
                challenge.get("progress", "Solved" if challenge.get("flag", "").strip() else "Not Started"),
                " ".join(challenge.get("tags", [])),
                competition_name
            ]).lower()

            challenge_collections = challenge.get("collections", [])
            if collection_filter != "All collections" and collection_filter not in challenge_collections:
                continue

            is_archived = bool(challenge.get("archived", False))
            if archive_filter == "Active" and is_archived:
                continue
            if archive_filter == "Archived" and not is_archived:
                continue

            is_solved = bool(challenge.get("flag", "").strip())
            progress = challenge.get(
                "progress", "Solved" if is_solved else "Not Started"
            )
            if query and query not in searchable_text:
                continue
            is_favorite = bool(challenge.get("favorite", False))
            if favorite_filter == "Favorites" and not is_favorite:
                continue
            if favorite_filter == "Not favorites" and is_favorite:
                continue
            if status_filter == "Solved" and not is_solved:
                continue
            if status_filter == "Unsolved" and is_solved:
                continue
            if progress_filter != "All progress" and progress != progress_filter:
                continue

            challenge_category = (
                challenge.get("category", "").strip() or "Uncategorised"
            )
            if (
                category_filter != "All categories"
                and challenge_category.lower() != category_filter.lower()
            ):
                continue

            filtered_challenges.append(challenge)

        difficulty_order = {"Easy": 1, "Medium": 2, "Hard": 3, "Insane": 4}
        priority_order = {"Low": 1, "Normal": 2, "High": 3}
        if sort_option == "Name (A-Z)":
            filtered_challenges.sort(
                key=lambda item: item.get("name", "").lower()
            )
        elif sort_option == "Points (High-Low)":
            filtered_challenges.sort(
                key=lambda item: int(item.get("points", 0)), reverse=True
            )
        elif sort_option == "Points (Low-High)":
            filtered_challenges.sort(
                key=lambda item: int(item.get("points", 0))
            )
        elif sort_option == "Difficulty (Hardest)":
            filtered_challenges.sort(
                key=lambda item: difficulty_order.get(
                    item.get("difficulty", "Medium"), 0
                ),
                reverse=True
            )
        elif sort_option == "Priority (High-Low)":
            filtered_challenges.sort(
                key=lambda item: priority_order.get(
                    item.get("priority", "Normal"), 0
                ),
                reverse=True
            )
        elif sort_option == "Unsolved First":
            filtered_challenges.sort(
                key=lambda item: bool(item.get("flag", "").strip())
            )
        elif sort_option == "Solved First":
            filtered_challenges.sort(
                key=lambda item: not bool(item.get("flag", "").strip())
            )

        self.visible_challenges = filtered_challenges
        for item_id in self.challenge_list.get_children():
            self.challenge_list.delete(item_id)

        for index, challenge in enumerate(self.visible_challenges):
            competition_name = "Unassigned"
            for competition in self.data["competitions"]:
                if competition.get("id") == challenge.get("competition_id"):
                    competition_name = competition.get("name", "Unnamed competition")
                    break
            progress = challenge.get(
                "progress", "Solved" if challenge.get("flag", "").strip() else "Not Started"
            )
            row_tags = ["row_even" if index % 2 == 0 else "row_odd"]
            if challenge.get("progress") == "Solved" or challenge.get("flag", "").strip():
                row_tags.append("row_solved")
            self.challenge_list.insert(
                "", "end", iid=str(index), tags=tuple(row_tags),
                values=(
                    challenge.get("name", "Unnamed"),
                    challenge.get("category", "Uncategorised"),
                    challenge.get("points", 0),
                    challenge.get("difficulty", "Medium"),
                    challenge.get("priority", "Normal"),
                    progress,
                    competition_name,
                    "Captured" if challenge.get("flag", "").strip() else "No flag",
                    "★" if challenge.get("favorite", False) else "",
                    "Archived" if challenge.get("archived", False) else "Active"
                )
            )

        self.show_challenge_details()

if __name__ == "__main__":
    enable_windows_dpi_awareness()
    window = tk.Tk()
    app = CTFManager(window)
    window.mainloop()

# CTF Manager

A Python desktop application for organizing Capture The Flag (CTF) competitions, challenges, practice sessions, flags, and writeups.

**Repository:** https://github.com/Jixsaw79/CTF-Manager

## Download for Windows

**[Download CTF Manager 5.0 for Windows](https://github.com/Jixsaw79/CTF-Manager/releases/latest/download/CTFManager.exe)**

This is the direct download for the latest stable Windows executable. No Python installation is required. If the direct download is unavailable while a new build is running, visit the [Releases page](https://github.com/Jixsaw79/CTF-Manager/releases) and download `CTFManager.exe` from the latest release.

After downloading, place the executable in a normal writable folder and run it. The application creates its local data file, backups, and attachments beside the executable. Keep those files together when moving or backing up the application. Windows may show a SmartScreen warning because the executable is not code-signed; only run a copy downloaded from this repository.

> **Platform:** This project currently provides a Windows `.exe`. It does not currently provide an Android APK.

## Contents

- [Download for Windows](#download-for-windows)
- [Features](#current-features)
- [Requirements](#requirements)
- [Run the application](#run-the-application)
- [Build a Windows executable](#build-a-windows-executable)
- [Automated checks](#automated-checks)
- [Project status](#project-status)

## Current features

**Current version: 5.0**

- Practice calendar with month navigation, highlighted practice days, current consecutive-day streak, and best-ever streak.
- Per-challenge practice timer with start, pause, resume, and stop-and-save controls; timed sessions are added to practice history.
- Dedicated challenge workspace with editable progress, captured flag, persistent working notes, writeup access, and attachment opening.
- CTF intelligence insights showing strongest and weakest categories, average tracked challenge time from timer sessions, and practice hours over the last seven days.
- Personalized challenge recommendations ranked by category performance, priority, difficulty, and points, with direct access to each recommended challenge workspace.
- Competition Mode with per-competition challenge progress, solved and remaining counts, available points, category/status filters, and direct workspace access.
- Flag Vault for searching captured flags by challenge, category, or competition; flag values are hidden by default and can be revealed or copied from the vault.
- Challenge Review Tracker: record the last attempt, schedule the next review by interval or date, and filter overdue, due-today, upcoming, and unscheduled challenges. Review history is retained for each challenge.
- Ordered challenge learning paths: create named study routes, add challenges, reorder them, and track which paths include a selected challenge.
- Challenge prerequisites: select one or more challenges that should be completed first; prerequisite links appear in challenge details and circular dependencies are blocked.
- Custom challenge collections: create named groups, assign multiple collections to a challenge, filter the challenge list by collection, and delete a collection without deleting its challenges.
- Challenge archive and restore: hide older challenges from the active list without deleting their flags, writeups, attachments, favorites, or practice history; switch between Active, Archived, and All views.
- Challenge favorites with a one-click toggle, a dedicated Favorites filter, and a star indicator in the challenge table; existing challenge records default to not favorited.
- Complete Version 5.0 visual refresh: refined high-contrast Light and Dark palettes, Windows per-monitor DPI awareness for sharper rendering on scaled displays, responsive centered window sizing, a stronger branded header, a scrollable dashboard with mouse-wheel support, a compact challenge action menu, grouped two-row filters, modernized buttons and inputs, polished tabs and tables, horizontal and vertical table/detail scrolling, alternating table rows, themed calendar, cleaner status bar, and consistent focus/hover/selection states.
- Application Settings window with app information, local storage location, open-folder shortcut, backup/restore actions, and a local-data privacy explanation.
- Windows EXE packaging with a local build script and GitHub Actions workflow; application data, backups, and attachments are stored beside the executable.
- Exportable HTML performance report with competition history, challenge results, category performance, points, and practice statistics; designed for printing or saving as PDF, and excludes captured flag values and writeups.
- Category-based challenge templates for Web, Forensics, Cryptography, Reverse Engineering, OSINT, Pwn, and Misc; templates prefill suggested points, difficulty, tags, and a structured writeup outline.

- Study goals: set weekly practice-hour and daily practice-minute targets, with live progress bars calculated from logged sessions.

- Practice session tracker: record date, duration, category, related competition, and notes; view session history and total practice hours.

- Dashboard with competition, challenge, captured-flag, and earned-point totals.
- Personal challenge performance metrics: solved count, success rate, unsolved count, average points per solve, and category-wise success rates.
- Visual challenge analytics for category, progress status, and difficulty distributions.
- Challenge counts and solved counts grouped by category.
- Competition performance overview with completed count, best rank, average rank, and a sortable competition leaderboard.

- Add, edit, and delete CTF competitions.
- Store each competition's platform, date, and description.
- Track competition status, final rank, total teams, challenges solved, and total points earned.
- Display saved competition performance details and include them in CSV exports.
- View saved competition details in the application.
- Add, edit, and delete challenges with a category, point value, difficulty, and priority.
- Set challenge difficulty to Easy, Medium, Hard, or Insane and priority to Low, Normal, or High.
- Assign each challenge to a CTF competition or leave it unassigned.
- Store captured flags and writeups/solution notes for each challenge, with a resizable editor, writeup template, dedicated read-only viewer, and copy button.
- Show whether a flag has been captured in the challenge list.
- View a selected challenge's full details, captured flag, and writeup without opening the edit form.
- Search challenges instantly by challenge name, category, competition name, difficulty, priority, progress, or tags.
- Filter challenges by captured-flag status, progress, and category, with a Clear button to reset all filters.
- Sort challenges by name, points, difficulty, priority, or solved status.
- Add multiple comma-separated tags to challenges; tags appear in details and lists, are searchable, and are included in CSV exports.
- Track challenge progress as Not Started, In Progress, Stuck, or Solved; progress appears in the challenge form, list, details, search, filters, and CSV exports.
- Attach screenshots, evidence files, and other resources to individual challenges; open or remove attachments from the challenge editor. Files are copied into the local `attachments/` folder, which is excluded from Git.
- Automatically keep existing challenge data when a competition is deleted by marking its challenges unassigned.
- Save data locally in a JSON file.
- Create portable JSON backups and restore data from a validated backup file.
- Export competitions and challenges to separate Excel-friendly CSV files, including competition assignments, captured flags, writeups, progress, tags, and attachment filenames.
- Import multiple challenges from CSV using the exported challenge columns; invalid rows and duplicates are skipped, while existing challenges are preserved. Duplicate detection checks challenge name, category, and competition.
- Manage challenge categories from the Challenges tab: add, rename, or delete categories; renaming updates existing challenges, while deleting moves them to Uncategorised. Categories are saved locally and are also created automatically when adding or importing challenges.
- Modernized desktop interface with a consistent color theme, redesigned tabs and controls, and a larger responsive starting window.
- Display challenges in a sortable, multi-column table showing category, points, difficulty, priority, progress, competition, and flag status.

## Requirements

- Python 3.10 or newer
- Tkinter (included with most standard Python installations)

The application itself uses only Python's standard library. PyInstaller is used only when building the Windows executable.

## Run the application

1. Clone or download this repository.
2. Open a terminal in the project folder.
3. Run:

```bash
python main.py
```

The application creates `ctf_data.json` automatically when data is first saved. Before later saves, it creates automatic backups in `backups/` and retains the 10 newest. Challenge evidence is stored separately in `attachments/`; keep that folder alongside your JSON data. JSON backups store attachment references, not the actual files.

## Build a Windows executable

You can build a standalone Windows application on a Windows computer:

1. Install Python 3.10 or newer and make sure the Python launcher (`py`) is available.
2. Download or clone this repository.
3. Double-click `build_windows.bat`.
4. When the build finishes, find `CTFManager.exe` inside the `dist` folder.

The build script installs PyInstaller and packages the app as a single windowed executable. You do not need to install PyInstaller to run an already-built EXE.

You can also download the ready-to-run executable from the [latest GitHub Release](https://github.com/Jixsaw79/CTF-Manager/releases/latest). The GitHub Actions workflow publishes the Windows executable to that release automatically after the tests and build succeed. The workflow artifact remains available from the **Actions** tab for troubleshooting.

**Important:** Keep the EXE in a folder where you have write permission. The app stores `ctf_data.json`, `backups/`, and `attachments/` beside the EXE. Keep these items together when moving the application to another computer. Back up this folder regularly.

## Automated checks

Run the project's standard-library test suite with:

```bash
python -m unittest discover -s tests -v
```

## Project status

Version 5.0 — final visual polish release. The interface has been refreshed across the main window, navigation, controls, tables, calendar, charts, and dialogs while retaining the existing local data format and features.

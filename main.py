import json
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, simpledialog, ttk

DATA_FILE = Path("ctf_data.json")


def load_data():
    """Load saved competitions and challenges from the JSON file."""
    if not DATA_FILE.exists():
        return {"competitions": [], "challenges": []}

    try:
        with DATA_FILE.open("r", encoding="utf-8") as file:
            data = json.load(file)
            data.setdefault("competitions", [])
            data.setdefault("challenges", [])
            return data
    except (json.JSONDecodeError, OSError):
        messagebox.showwarning(
            "Data warning",
            "The data file could not be read. Starting with empty data."
        )
        return {"competitions": [], "challenges": []}


def save_data(data):
    """Save the current data to the JSON file."""
    with DATA_FILE.open("w", encoding="utf-8") as file:
        json.dump(data, file, indent=4)


class CTFManager:
    def __init__(self, root):
        self.root = root
        self.root.title("CTF Manager")
        self.root.geometry("900x600")
        self.root.minsize(700, 450)

        self.data = load_data()
        self.create_interface()
        self.refresh_lists()

    def create_interface(self):
        title = ttk.Label(
            self.root,
            text="CTF MANAGER",
            font=("Segoe UI", 22, "bold")
        )
        title.pack(pady=(20, 5))

        subtitle = ttk.Label(
            self.root,
            text="Your personal Capture The Flag workspace"
        )
        subtitle.pack(pady=(0, 20))

        notebook = ttk.Notebook(self.root)
        notebook.pack(fill="both", expand=True, padx=20, pady=10)

        self.competition_tab = ttk.Frame(notebook, padding=15)
        self.challenge_tab = ttk.Frame(notebook, padding=15)

        notebook.add(self.competition_tab, text="Competitions")
        notebook.add(self.challenge_tab, text="Challenges")

        self.create_competition_tab()
        self.create_challenge_tab()

        self.status = ttk.Label(self.root, text="Ready", anchor="w")
        self.status.pack(fill="x", padx=20, pady=(0, 10))

    def create_competition_tab(self):
        toolbar = ttk.Frame(self.competition_tab)
        toolbar.pack(fill="x", pady=(0, 10))

        ttk.Button(
            toolbar, text="Add Competition",
            command=self.add_competition
        ).pack(side="left")

        ttk.Button(
            toolbar, text="Delete Selected",
            command=self.delete_competition
        ).pack(side="left", padx=8)

        self.competition_list = tk.Listbox(
            self.competition_tab,
            font=("Segoe UI", 11),
            height=15
        )
        self.competition_list.pack(fill="both", expand=True)

    def create_challenge_tab(self):
        toolbar = ttk.Frame(self.challenge_tab)
        toolbar.pack(fill="x", pady=(0, 10))

        ttk.Button(
            toolbar, text="Add Challenge",
            command=self.add_challenge
        ).pack(side="left")

        ttk.Button(
            toolbar, text="Delete Selected",
            command=self.delete_challenge
        ).pack(side="left", padx=8)

        self.challenge_list = tk.Listbox(
            self.challenge_tab,
            font=("Segoe UI", 11),
            height=15
        )
        self.challenge_list.pack(fill="both", expand=True)

    def add_competition(self):
        name = simpledialog.askstring(
            "New Competition", "Competition name:", parent=self.root
        )
        if not name or not name.strip():
            return

        self.data["competitions"].append({"name": name.strip()})
        self.save_and_refresh()
        self.status.config(text=f"Added competition: {name.strip()}")

    def delete_competition(self):
        selected = self.competition_list.curselection()
        if not selected:
            messagebox.showinfo("Select a competition", "Choose an item first.")
            return

        index = selected[0]
        name = self.data["competitions"][index]["name"]
        del self.data["competitions"][index]
        self.save_and_refresh()
        self.status.config(text=f"Deleted competition: {name}")

    def add_challenge(self):
        name = simpledialog.askstring(
            "New Challenge", "Challenge name:", parent=self.root
        )
        if not name or not name.strip():
            return

        category = simpledialog.askstring(
            "Challenge Category",
            "Category (e.g. Web, Crypto, Forensics):",
            parent=self.root
        )
        if not category or not category.strip():
            return

        points = simpledialog.askinteger(
            "Challenge Points",
            "Points:",
            parent=self.root,
            minvalue=0
        )
        if points is None:
            return

        self.data["challenges"].append({
            "name": name.strip(),
            "category": category.strip(),
            "points": points
        })
        self.save_and_refresh()
        self.status.config(text=f"Added challenge: {name.strip()}")

    def delete_challenge(self):
        selected = self.challenge_list.curselection()
        if not selected:
            messagebox.showinfo("Select a challenge", "Choose an item first.")
            return

        index = selected[0]
        name = self.data["challenges"][index]["name"]
        del self.data["challenges"][index]
        self.save_and_refresh()
        self.status.config(text=f"Deleted challenge: {name}")

    def save_and_refresh(self):
        try:
            save_data(self.data)
            self.refresh_lists()
        except OSError as error:
            messagebox.showerror("Save error", f"Could not save data:\n{error}")

    def refresh_lists(self):
        self.competition_list.delete(0, tk.END)
        for competition in self.data["competitions"]:
            self.competition_list.insert(tk.END, competition["name"])

        self.challenge_list.delete(0, tk.END)
        for challenge in self.data["challenges"]:
            item = (
                f'{challenge["name"]}  |  '
                f'{challenge["category"]}  |  '
                f'{challenge["points"]} points'
            )
            self.challenge_list.insert(tk.END, item)


if __name__ == "__main__":
    window = tk.Tk()
    app = CTFManager(window)
    window.mainloop()

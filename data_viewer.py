import csv
from pathlib import Path
from datetime import datetime
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

CSV_PATH = Path("data/drowsyguard_integrated_v3.csv")
COLUMNS = [
    ("timestamp", "Timestamp", 175),
    ("driver_state", "Driver State", 105),
    ("calibrated", "Calibrated", 85),
    ("EAR", "Average EAR", 95),
    ("left_eye_ratio", "Left Eye Ratio", 105),
    ("right_eye_ratio", "Right Eye Ratio", 110),
    ("PERCLOS_percent", "PERCLOS (%)", 105),
    ("eye_closure_duration_sec", "Closure (sec)", 105),
    ("head_down", "Head Down", 85),
    ("face_detected", "Face Detected", 100),
    ("heart_rate_BPM", "Heart Rate (BPM)", 120),
    ("heart_rate_IR", "Heart IR Value", 110),
    ("pitch_deg", "Pitch (deg)", 95),
    ("roll_deg", "Roll (deg)", 95),
    ("heart_rate_valid", "Heart Signal", 100),
    ("mpu_valid", "MPU Signal", 95),
]

class DatasetViewer:
    def __init__(self, root):
        self.root = root
        root.title("DrowsyGuard | Driver Monitoring Dataset")
        root.geometry("1500x760")
        root.minsize(1100, 600)
        self.all_rows, self.visible_rows = [], []

        header = ttk.Frame(root, padding=12)
        header.pack(fill="x")
        ttk.Label(header, text="DROWSYGUARD  |  DRIVER MONITORING DATASET",
                  font=("Segoe UI", 15, "bold")).pack(side="left")
        ttk.Button(header, text="Refresh", command=self.load).pack(side="right")
        ttk.Button(header, text="Export Filtered CSV", command=self.export).pack(side="right", padx=8)

        filters = ttk.LabelFrame(root, text="Time Range", padding=10)
        filters.pack(fill="x", padx=12, pady=4)
        ttk.Label(filters, text="From (YYYY-MM-DD HH:MM:SS)").grid(row=0, column=0)
        ttk.Label(filters, text="To (YYYY-MM-DD HH:MM:SS)").grid(row=0, column=2)
        self.start, self.end = tk.StringVar(), tk.StringVar()
        ttk.Entry(filters, textvariable=self.start, width=24).grid(row=0, column=1, padx=8)
        ttk.Entry(filters, textvariable=self.end, width=24).grid(row=0, column=3, padx=8)
        ttk.Button(filters, text="Apply", command=self.filter).grid(row=0, column=4, padx=6)
        ttk.Button(filters, text="Show All", command=self.show_all).grid(row=0, column=5)

        self.summary = ttk.Label(root, text="No records loaded", padding=10)
        self.summary.pack(fill="x")
        frame = ttk.Frame(root, padding=10)
        frame.pack(fill="both", expand=True)
        self.table = ttk.Treeview(frame, columns=[c[0] for c in COLUMNS], show="headings")
        for key, title, width in COLUMNS:
            self.table.heading(key, text=title)
            self.table.column(key, width=width, minwidth=70, anchor="center")
        y = ttk.Scrollbar(frame, orient="vertical", command=self.table.yview)
        x = ttk.Scrollbar(frame, orient="horizontal", command=self.table.xview)
        self.table.configure(yscrollcommand=y.set, xscrollcommand=x.set)
        self.table.grid(row=0, column=0, sticky="nsew")
        y.grid(row=0, column=1, sticky="ns")
        x.grid(row=1, column=0, sticky="ew")
        frame.rowconfigure(0, weight=1)
        frame.columnconfigure(0, weight=1)
        for tag, color in [("0", "#16834a"), ("1", "#a96b00"),
                           ("2", "#c62828"), ("3", "#a00030"),
                           ("N", "#666666")]:
            self.table.tag_configure(tag, foreground=color)
        ttk.Label(root, text="Blank sensor values indicate that the corresponding telemetry is not yet received by the PC.",
                  padding=8).pack(fill="x")
        self.load()

    def load(self):
        if not CSV_PATH.exists():
            messagebox.showwarning("Dataset not found", f"Run main.py first.\n{CSV_PATH.resolve()}")
            return
        with CSV_PATH.open("r", newline="", encoding="utf-8-sig") as f:
            self.all_rows = list(csv.DictReader(f))
        self.show_rows(self.all_rows)

    def _parse(self, value):
        value = value.strip()
        return datetime.strptime(value, "%Y-%m-%d %H:%M:%S") if value else None

    def filter(self):
        try:
            start, end = self._parse(self.start.get()), self._parse(self.end.get())
            if start and end and start > end:
                raise ValueError("Start time must be earlier than end time.")
        except ValueError as e:
            messagebox.showerror("Invalid time", str(e) or "Use YYYY-MM-DD HH:MM:SS")
            return
        filtered = []
        for row in self.all_rows:
            try:
                dt = datetime.strptime(row["timestamp"][:19], "%Y-%m-%d %H:%M:%S")
            except Exception:
                continue
            if (start is None or dt >= start) and (end is None or dt <= end):
                filtered.append(row)
        self.show_rows(filtered)

    def show_all(self):
        self.start.set(""); self.end.set("")
        self.show_rows(self.all_rows)

    def show_rows(self, rows):
        self.visible_rows = rows
        for item in self.table.get_children():
            self.table.delete(item)
        for row in rows:
            state = row.get("driver_state", "N")
            vals = [row.get(k, "") if row.get(k, "") not in (None, "") else "—"
                    for k, _, _ in COLUMNS]
            self.table.insert("", "end", values=vals, tags=(state,))
        self.summary.config(text=f"Records: {len(rows)}")

    def export(self):
        if not self.visible_rows:
            messagebox.showinfo("No data", "There are no rows to export.")
            return
        path = filedialog.asksaveasfilename(
            defaultextension=".csv", filetypes=[("CSV files", "*.csv")],
            initialfile="drowsyguard_dataset_filtered.csv")
        if not path:
            return
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(f, fieldnames=[c[0] for c in COLUMNS])
            writer.writeheader()
            writer.writerows(self.visible_rows)
        messagebox.showinfo("Export complete", f"Saved to:\n{path}")

if __name__ == "__main__":
    window = tk.Tk()
    DatasetViewer(window)
    window.mainloop()

"""Tkinter GUI for the SupportXMR worker monitor."""

from __future__ import annotations
import os
import queue
import re
import time
import tkinter as tk
from tkinter import messagebox, ttk
from .api import SupportXmrClient
from .formatting import (
    format_age,
    format_count,
    format_hashrate,
    format_timestamp,
    format_xmr,
)
from .poller import Poller
from .tracker import (
    STATUS_ACTIVE,
    STATUS_GONE,
    STATUS_IDLE,
    STATUS_NEW,
    WorkerTracker,
)

EXAMPLE_ADDRESS = "47mFb5ZZqu5VXr4NrRwdfBGStQMDKJWudZXjUBDTGFA7T8Cq5fyc3S1A71GX88preJgh7zhByQbGL8jXLiKQbFJpKNLpV72"
STATE_DIR = os.path.join(os.path.expanduser("~"), ".supportxmr_monitor")
STATUS_LABELS = {
    STATUS_NEW: "NEW",
    STATUS_ACTIVE: "ACTIVE",
    STATUS_IDLE: "IDLE",
    STATUS_GONE: "GONE",
}
ROW_COLORS = {
    STATUS_NEW: "#d6f5d6",
    STATUS_ACTIVE: "#ffffff",
    STATUS_IDLE: "#fff3cd",
    STATUS_GONE: "#f8d7da",
}
# Table columns: (id, heading, width, anchor, numeric-sort?)
COLUMNS = [
    ("status", "Status", 80, "center", False),
    ("name", "Worker", 200, "w", False),
    ("speed", "Speed", 110, "e", True),
    ("total", "Total hashes", 130, "e", True),
    ("last_share", "Last share", 110, "center", True),
    ("tracked", "Tracked since", 120, "center", True),
]


def state_path_for(address: str) -> str:
    """Return a per-wallet state file path that is safe on every filesystem."""
    short = address.strip()[:16] or "default"
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", short)
    return os.path.join(STATE_DIR, f"state_{safe}.json")


class XmrMonitorApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("SupportXMR Worker Monitor")
        self.geometry("1080x720")
        self.minsize(900, 560)
        self.queue: "queue.Queue" = queue.Queue()
        self.client = SupportXmrClient()
        self.tracker = WorkerTracker()
        self.poller: Poller | None = None
        self.state_path: str | None = None
        # Sorting state: default newest/fastest first.
        self.sort_column = "speed"
        self.sort_reverse = True
        self._build_styles()
        self._build_controls()
        self._build_stats_bar()
        self._build_table()
        self._build_events()
        self._build_statusbar()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.after(150, self._drain_queue)

    # -- UI construction ------------------------------------------------------
    def _build_styles(self) -> None:
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("Treeview", rowheight=24)
        style.configure("Treeview.Heading", font=("TkDefaultFont", 9, "bold"))
        style.configure("Stat.TLabel", font=("TkDefaultFont", 10))
        style.configure("StatValue.TLabel", font=("TkDefaultFont", 13, "bold"))

    def _build_controls(self) -> None:
        frame = ttk.LabelFrame(self, text="Connection")
        frame.pack(fill="x", padx=8, pady=(8, 4))
        ttk.Label(frame, text="Wallet address:").grid(
            row=0, column=0, padx=4, pady=6, sticky="w"
        )
        self.address_var = tk.StringVar(value=EXAMPLE_ADDRESS)
        self.address_entry = ttk.Entry(frame, textvariable=self.address_var, width=80)
        self.address_entry.grid(
            row=0, column=1, columnspan=4, padx=4, pady=6, sticky="we"
        )
        ttk.Label(frame, text="Interval (s):").grid(
            row=1, column=0, padx=4, pady=6, sticky="w"
        )
        self.interval_var = tk.IntVar(value=30)
        self.interval_spin = ttk.Spinbox(
            frame,
            from_=5,
            to=3600,
            increment=5,
            width=8,
            textvariable=self.interval_var,
        )
        self.interval_spin.grid(row=1, column=1, padx=4, pady=6, sticky="w")
        self.start_btn = ttk.Button(frame, text="Start", command=self._on_start)
        self.start_btn.grid(row=1, column=2, padx=4, pady=6)
        self.stop_btn = ttk.Button(
            frame, text="Stop", command=self._on_stop, state="disabled"
        )
        self.stop_btn.grid(row=1, column=3, padx=4, pady=6)
        self.refresh_btn = ttk.Button(
            frame, text="Refresh now", command=self._on_refresh
        )
        self.refresh_btn.grid(row=1, column=4, padx=4, pady=6, sticky="w")
        frame.columnconfigure(1, weight=1)

    def _build_stats_bar(self) -> None:
        frame = ttk.LabelFrame(self, text="Summary")
        frame.pack(fill="x", padx=8, pady=4)
        self.stat_vars = {}
        specs = [
            ("total_speed", "Total speed"),
            ("pool_speed", "Pool reported"),
            ("present", "Online"),
            ("active", "Active"),
            ("idle", "Idle"),
            ("gone", "Gone"),
            ("total", "Tracked"),
            ("due", "Amount due"),
        ]
        for col, (key, label) in enumerate(specs):
            cell = ttk.Frame(frame)
            cell.grid(row=0, column=col, padx=10, pady=6, sticky="w")
            ttk.Label(cell, text=label, style="Stat.TLabel", foreground="#555").pack(
                anchor="w"
            )
            var = tk.StringVar(value="-")
            self.stat_vars[key] = var
            ttk.Label(cell, textvariable=var, style="StatValue.TLabel").pack(anchor="w")
            frame.columnconfigure(col, weight=1)

    def _build_table(self) -> None:
        outer = ttk.LabelFrame(self, text="Workers")
        outer.pack(fill="both", expand=True, padx=8, pady=4)
        filter_bar = ttk.Frame(outer)
        filter_bar.pack(fill="x", padx=4, pady=4)
        ttk.Label(filter_bar, text="Filter by name:").pack(side="left")
        self.filter_var = tk.StringVar()
        self.filter_var.trace_add("write", lambda *_: self._render_table())
        ttk.Entry(filter_bar, textvariable=self.filter_var, width=24).pack(
            side="left", padx=(4, 16)
        )
        ttk.Label(filter_bar, text="Status:").pack(side="left")
        self.status_filter_var = tk.StringVar(value="All")
        status_combo = ttk.Combobox(
            filter_bar,
            textvariable=self.status_filter_var,
            values=["All", "ACTIVE", "IDLE", "NEW", "GONE"],
            state="readonly",
            width=10,
        )
        status_combo.pack(side="left", padx=4)
        status_combo.bind("<<ComboboxSelected>>", lambda *_: self._render_table())
        self.match_var = tk.StringVar(value="")
        ttk.Label(filter_bar, textvariable=self.match_var, foreground="#555").pack(
            side="right"
        )
        table_frame = ttk.Frame(outer)
        table_frame.pack(fill="both", expand=True, padx=4, pady=4)
        columns = [c[0] for c in COLUMNS]
        self.tree = ttk.Treeview(
            table_frame, columns=columns, show="headings", selectmode="browse"
        )
        for col_id, heading, width, anchor, _numeric in COLUMNS:
            self.tree.heading(
                col_id, text=heading, command=lambda c=col_id: self._on_sort(c)
            )
            self.tree.column(
                col_id, width=width, anchor=anchor, stretch=(col_id == "name")
            )
        for status, color in ROW_COLORS.items():
            self.tree.tag_configure(status, background=color)
        yscroll = ttk.Scrollbar(table_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=yscroll.set)
        self.tree.pack(side="left", fill="both", expand=True)
        yscroll.pack(side="right", fill="y")

    def _build_events(self) -> None:
        outer = ttk.LabelFrame(self, text="Events (newest first)")
        outer.pack(fill="both", expand=False, padx=8, pady=4)
        self.events_tree = ttk.Treeview(
            outer, columns=("time", "worker", "event"), show="headings", height=6
        )
        self.events_tree.heading("time", text="Time")
        self.events_tree.heading("worker", text="Worker")
        self.events_tree.heading("event", text="Event")
        self.events_tree.column("time", width=160, anchor="center", stretch=False)
        self.events_tree.column("worker", width=200, anchor="w", stretch=False)
        self.events_tree.column("event", width=400, anchor="w", stretch=True)
        self.events_tree.tag_configure("appeared", foreground="#1a7f37")
        self.events_tree.tag_configure("returned", foreground="#1a7f37")
        self.events_tree.tag_configure("disappeared", foreground="#b42318")
        escroll = ttk.Scrollbar(
            outer, orient="vertical", command=self.events_tree.yview
        )
        self.events_tree.configure(yscrollcommand=escroll.set)
        self.events_tree.pack(side="left", fill="both", expand=True, padx=4, pady=4)
        escroll.pack(side="right", fill="y")

    def _build_statusbar(self) -> None:
        self.statusbar_var = tk.StringVar(
            value="Idle. Enter a wallet address and press Start."
        )
        bar = ttk.Frame(self)
        bar.pack(fill="x", side="bottom")
        ttk.Label(
            bar, textvariable=self.statusbar_var, anchor="w", relief="sunken"
        ).pack(fill="x", padx=4, pady=2)

    # -- control actions ------------------------------------------------------
    def _on_start(self) -> None:
        address = self.address_var.get().strip()
        if not address:
            messagebox.showwarning(
                "Missing address", "Please enter a Monero wallet address."
            )
            return
        try:
            interval = max(5, int(self.interval_var.get()))
        except (tk.TclError, ValueError):
            interval = 30
            self.interval_var.set(30)
        # Switch tracker/state file when the address changes.
        new_state_path = state_path_for(address)
        if new_state_path != self.state_path:
            self.tracker = WorkerTracker()
            self.tracker.load(new_state_path)
            self.state_path = new_state_path
            # Mark all previously known workers as not-present until re-confirmed.
            for worker in self.tracker.workers.values():
                worker.present = False
            self._render_table()
            self._render_events()
        self.poller = Poller(self.client, address, interval, self.queue)
        self.poller.start()
        self.start_btn.configure(state="disabled")
        self.stop_btn.configure(state="normal")
        self.address_entry.configure(state="disabled")
        self.interval_spin.configure(state="disabled")
        self._set_status(f"Monitoring started. Polling every {interval}s ...")

    def _on_stop(self) -> None:
        if self.poller:
            self.poller.stop()
            self.poller = None
        self.start_btn.configure(state="normal")
        self.stop_btn.configure(state="disabled")
        self.address_entry.configure(state="normal")
        self.interval_spin.configure(state="normal")
        self._set_status("Monitoring stopped.")

    def _on_refresh(self) -> None:
        if self.poller:
            self.poller.refresh_now()
            self._set_status("Refreshing ...")
        else:
            self._on_start()

    def _on_sort(self, column: str) -> None:
        if self.sort_column == column:
            self.sort_reverse = not self.sort_reverse
        else:
            self.sort_column = column
            self.sort_reverse = column in ("speed", "total", "last_share", "tracked")
        self._render_table()

    # -- queue draining -------------------------------------------------------
    def _drain_queue(self) -> None:
        try:
            while True:
                kind, payload = self.queue.get_nowait()
                if kind == "snapshot":
                    self._handle_snapshot(payload)
                elif kind == "error":
                    self._set_status(f"Error: {payload}")
        except queue.Empty:
            pass
        finally:
            self.after(200, self._drain_queue)

    def _handle_snapshot(self, snapshot) -> None:
        self.tracker.update(snapshot)
        if self.state_path:
            try:
                self.tracker.save(self.state_path)
            except OSError:
                pass
        self._render_table()
        self._render_events()
        self._update_stats(snapshot)
        self._set_status(
            f"Updated {format_timestamp(time.time())} - "
            f"{len(snapshot.workers)} workers reported by pool."
        )

    # -- rendering ------------------------------------------------------------
    def _render_table(self) -> None:
        name_filter = self.filter_var.get().strip().lower()
        status_filter = self.status_filter_var.get()
        rows = []
        for worker in self.tracker.workers.values():
            if name_filter and name_filter not in worker.name.lower():
                continue
            if (
                status_filter != "All"
                and STATUS_LABELS.get(worker.status) != status_filter
            ):
                continue
            rows.append(worker)
        rows.sort(key=self._sort_key, reverse=self.sort_reverse)
        self.tree.delete(*self.tree.get_children())
        now = time.time()
        for worker in rows:
            values = (
                STATUS_LABELS.get(worker.status, worker.status),
                worker.name,
                format_hashrate(worker.hashrate),
                format_count(worker.total_hashes),
                format_age(worker.last_share_ts, now),
                format_age(worker.first_seen, now),
            )
            self.tree.insert(
                "", "end", iid=worker.name, values=values, tags=(worker.status,)
            )
        self._update_sort_indicator()
        self.match_var.set(
            f"Showing {len(rows)} of {len(self.tracker.workers)} workers"
        )

    def _sort_key(self, worker):
        column = self.sort_column
        if column == "name":
            return worker.name.lower()
        if column == "status":
            return worker.status
        if column == "speed":
            return worker.hashrate
        if column == "total":
            return worker.total_hashes
        if column == "last_share":
            return worker.last_share_ts
        if column == "tracked":
            return worker.first_seen
        return worker.name.lower()

    def _update_sort_indicator(self) -> None:
        arrow = " \u25bc" if self.sort_reverse else " \u25b2"
        for col_id, heading, _w, _a, _n in COLUMNS:
            text = heading + (arrow if col_id == self.sort_column else "")
            self.tree.heading(col_id, text=text)

    def _render_events(self) -> None:
        self.events_tree.delete(*self.events_tree.get_children())
        for event in reversed(self.tracker.events[-200:]):
            self.events_tree.insert(
                "",
                "end",
                values=(format_timestamp(event.timestamp), event.worker, event.message),
                tags=(event.kind,),
            )

    def _update_stats(self, snapshot) -> None:
        counts = self.tracker.counts()
        self.stat_vars["total_speed"].set(
            format_hashrate(self.tracker.total_hashrate())
        )
        self.stat_vars["pool_speed"].set(format_hashrate(snapshot.pool_hashrate))
        self.stat_vars["present"].set(str(counts.get("present", 0)))
        self.stat_vars["active"].set(str(counts.get(STATUS_ACTIVE, 0)))
        self.stat_vars["idle"].set(str(counts.get(STATUS_IDLE, 0)))
        self.stat_vars["gone"].set(str(counts.get(STATUS_GONE, 0)))
        self.stat_vars["total"].set(str(counts.get("total", 0)))
        self.stat_vars["due"].set(format_xmr(snapshot.amount_due))

    def _set_status(self, text: str) -> None:
        self.statusbar_var.set(text)

    def _on_close(self) -> None:
        if self.poller:
            self.poller.stop()
            self.poller = None
        if self.state_path:
            try:
                self.tracker.save(self.state_path)
            except OSError:
                pass
        self.destroy()


def main() -> None:
    app = XmrMonitorApp()
    app.mainloop()

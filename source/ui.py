"""Tkinter desktop dashboard for live BLE evidence collection."""

from __future__ import annotations

import os
from pathlib import Path
import queue
import threading
import tkinter as tk
from tkinter import messagebox, ttk
from datetime import datetime

from ble_parser import BleParser, BleRecord
from config import DEFAULT_BAUD_RATE, DEFAULT_EVIDENCE_DIR, DEFAULT_PORT, SERIAL_TIMEOUT_SECONDS
from evidence_logger import EvidenceLogger
from serial_handler import SerialConnectionError, SerialHandler
from serial.tools import list_ports


BG = "#F5F2E9"
PANEL = "#FFFFFF"
PANEL_ALT = "#EEF1EA"
TEXT = "#26332F"
MUTED = "#75817B"
ACCENT = "#19866A"
GREEN = "#25865A"
RED = "#D9534F"
FOREST = "#173F35"
GOLD = "#C69B50"
BORDER = "#E5E5DA"


class EvidenceLoggerApp:
    """Responsive dashboard; serial I/O runs on a daemon worker thread."""

    PAGES = ("Dashboard", "Live BLE Monitoring", "Evidence Logs", "RSSI Analysis", "About Project")

    def __init__(self) -> None:
        self.root = tk.Tk()
        self.root.title("BLE Proximity Evidence Logger")
        self.root.geometry("1440x900")
        self.root.minsize(980, 680)
        self.root.configure(bg=BG)
        self.events: queue.Queue[tuple] = queue.Queue()
        self.serial: SerialHandler | None = None
        self.reader: threading.Thread | None = None
        self.connection_buttons: list[tuple[ttk.Button, ttk.Button]] = []
        self.connection_status_labels: list[tk.Label] = []
        self.connected = False
        self.collecting = False
        self.logger: EvidenceLogger | None = None
        self.latest_record: BleRecord | None = None
        self.records: list[BleRecord] = []
        self.csv_path: Path | None = None
        self.hash_path: Path | None = None
        self.hash_value = ""
        self.status_var = tk.StringVar(value="Disconnected")
        self.port_var = tk.StringVar(value=DEFAULT_PORT)
        self.session_var = tk.StringVar(value="Unavailable  disconnected")
        self.collection_metric_var = tk.StringVar(value="Unavailable")
        self.session_var.trace_add("write", self._sync_collection_metric)
        self.count_var = tk.StringVar(value="0")
        self.filename_var = tk.StringVar(value="No active session")
        self.hash_status_var = tk.StringVar(value="No hash generated")
        self.clock_var = tk.StringVar()
        self.unique_var = tk.StringVar(value="0")
        self.strong_var = tk.StringVar(value="0")
        self.medium_var = tk.StringVar(value="0")
        self.weak_var = tk.StringVar(value="0")
        self.average_var = tk.StringVar(value="—")
        self._configure_style()
        self._build_shell()
        self._build_pages()
        self.refresh_ports()
        self._navigate("Dashboard")
        self._tick()
        self.root.after(100, self._drain_events)
        self.root.protocol("WM_DELETE_WINDOW", self._close)

    def _configure_style(self) -> None:
        style = ttk.Style(self.root)
        style.theme_use("clam")
        style.configure("TFrame", background=BG)
        style.configure("Panel.TFrame", background=PANEL, relief="flat")
        style.configure("TLabel", background=BG, foreground=TEXT, font=("Segoe UI", 10))
        style.configure("Muted.TLabel", background=PANEL, foreground=MUTED, font=("Segoe UI", 9))
        style.configure("Title.TLabel", background=BG, foreground=TEXT, font=("Segoe UI", 15, "bold"))
        style.configure("Section.TLabel", background=PANEL, foreground=TEXT, font=("Segoe UI", 12, "bold"))
        style.configure("Metric.TLabel", background=PANEL, foreground=FOREST, font=("Segoe UI", 20, "bold"))
        style.configure("Eyebrow.TLabel", background=PANEL, foreground=MUTED, font=("Segoe UI", 8, "bold"))
        style.configure("Accent.TButton", font=("Segoe UI", 10, "bold"), padding=(14, 9), background=ACCENT, foreground="white")
        style.map("Accent.TButton", background=[("active", "#14745B"), ("disabled", "#B7C8C0")])
        style.configure("TButton", font=("Segoe UI", 10), padding=(11, 8), background=PANEL_ALT, foreground=TEXT)
        style.map("TButton", background=[("active", "#DFE8E1")])
        style.configure("TCombobox", padding=7, fieldbackground=PANEL, background=PANEL, foreground=TEXT)
        style.configure("Treeview", background=PANEL, fieldbackground=PANEL, foreground=TEXT, rowheight=34, borderwidth=0, font=("Segoe UI", 10))
        style.configure("Treeview.Heading", background="#F0F1E9", foreground=MUTED, font=("Segoe UI", 9, "bold"), relief="flat", padding=10)
        style.map("Treeview", background=[("selected", "#D8E9DF")], foreground=[("selected", FOREST)])

    def _sync_collection_metric(self, *_args) -> None:
        status = self.session_var.get().lower()
        if "active" in status:
            label = "Active"
        elif "unavailable" in status or "disconnected" in status:
            label = "Unavailable"
        else:
            label = "Stopped"
        self.collection_metric_var.set(label)

    def _build_shell(self) -> None:
        self.root.columnconfigure(1, weight=1)
        self.root.rowconfigure(0, weight=1)
        self.sidebar = tk.Frame(self.root, bg=FOREST, width=238)
        self.sidebar.grid(row=0, column=0, sticky="ns")
        self.sidebar.grid_propagate(False)
        tk.Label(self.sidebar, text="  BLE EVIDENCE", bg=FOREST, fg="white", font=("Segoe UI", 14, "bold"), anchor="w").pack(fill="x", padx=20, pady=(27, 4))
        tk.Label(self.sidebar, text="FORENSIC WORKSPACE", bg=FOREST, fg="#B8C9C0", font=("Segoe UI", 8, "bold"), anchor="w").pack(fill="x", padx=22, pady=(0, 30))
        self.nav_buttons: dict[str, tk.Button] = {}
        icons = {"Dashboard":"", "Live BLE Monitoring":"", "Evidence Logs":"", "RSSI Analysis":"", "About Project":""}
        for page in self.PAGES:
            btn = tk.Button(self.sidebar, text=f"{icons[page]}    {page}", anchor="w", relief="flat", bd=0, padx=16, pady=13,
                            bg=FOREST, fg="#D1DDD6", activebackground="#285B4D", activeforeground="white",
                            font=("Segoe UI", 10), command=lambda value=page: self._navigate(value))
            btn.pack(fill="x", padx=10, pady=3)
            self.nav_buttons[page] = btn
        tk.Frame(self.sidebar, bg="#42695C", height=1).pack(side="bottom", fill="x", padx=18, pady=(0, 12))
        self.sidebar_status = tk.Label(self.sidebar, text="  Disconnected", bg=FOREST, fg="#E59A91", font=("Segoe UI", 10), anchor="w")
        self.sidebar_status.pack(side="bottom", fill="x", padx=20, pady=(0, 22))
        tk.Label(self.sidebar, text="SERIAL LINK", bg=FOREST, fg="#B8C9C0", font=("Segoe UI", 8, "bold"), anchor="w").pack(side="bottom", fill="x", padx=20, pady=(0, 3))
        self.main = ttk.Frame(self.root, padding=(24, 18, 24, 18))
        self.main.grid(row=0, column=1, sticky="nsew")
        self.main.columnconfigure(0, weight=1)
        self.main.rowconfigure(1, weight=1)
        header = ttk.Frame(self.main)
        header.grid(row=0, column=0, sticky="ew", pady=(0, 18))
        header.columnconfigure(0, weight=1)
        self.page_title = ttk.Label(header, text="Dashboard", style="Title.TLabel")
        self.page_title.grid(row=0, column=0, sticky="w")
        right = ttk.Frame(header)
        right.grid(row=0, column=1, sticky="e")
        self.header_status = tk.Label(right, text="  Disconnected", bg=BG, fg=RED, font=("Segoe UI", 10, "bold"))
        self.header_status.pack(side="left", padx=(0, 18))
        ttk.Label(right, textvariable=self.clock_var).pack(side="left")
        self.page_host = ttk.Frame(self.main)
        self.page_host.grid(row=1, column=0, sticky="nsew")
        self.page_host.columnconfigure(0, weight=1)
        self.page_host.rowconfigure(0, weight=1)

    def _panel(self, parent: tk.Misc, title: str, subtitle: str = "") -> ttk.Frame:
        frame = ttk.Frame(parent, style="Panel.TFrame", padding=18)
        if title:
            ttk.Label(frame, text=title, style="Section.TLabel").pack(anchor="w")
        if subtitle:
            ttk.Label(frame, text=subtitle, style="Muted.TLabel").pack(anchor="w", pady=(4, 12))
        return frame

    def _build_pages(self) -> None:
        self.pages: dict[str, ttk.Frame] = {}
        for name in self.PAGES:
            page = ttk.Frame(self.page_host)
            page.grid(row=0, column=0, sticky="nsew")
            page.columnconfigure(0, weight=1)
            page.rowconfigure(1, weight=1)
            self.pages[name] = page
        self._build_dashboard(self.pages["Dashboard"])
        self._build_monitor(self.pages["Live BLE Monitoring"])
        self._build_logs(self.pages["Evidence Logs"])
        self._build_analysis(self.pages["RSSI Analysis"])
        self._build_about(self.pages["About Project"])

    def _build_connection(self, parent: ttk.Frame) -> ttk.Frame:
        panel = self._panel(parent, "Device connection", "ESP32-S3 serial interface  115200 baud")
        port_row = ttk.Frame(panel, style="Panel.TFrame")
        port_row.pack(fill="x")
        ttk.Label(port_row, text="COM PORT", style="Muted.TLabel").pack(side="left", padx=(0, 10))
        combo = ttk.Combobox(port_row, textvariable=self.port_var, width=16, state="normal")
        combo.pack(side="left", padx=(0, 8))
        if not hasattr(self, "port_combos"):
            self.port_combos: list[ttk.Combobox] = []
        self.port_combos.append(combo)
        if not hasattr(self, "port_combo"):
            self.port_combo = combo
        ttk.Button(port_row, text="Refresh", command=self.refresh_ports).pack(side="left", padx=(0, 14))
        baud_row = ttk.Frame(panel, style="Panel.TFrame")
        baud_row.pack(fill="x", pady=(8, 0))
        ttk.Label(baud_row, text="BAUD RATE", style="Muted.TLabel").pack(side="left")
        ttk.Label(baud_row, text=f"{DEFAULT_BAUD_RATE} baud", style="Section.TLabel").pack(side="left", padx=(10, 0))
        action_row = ttk.Frame(panel, style="Panel.TFrame")
        action_row.pack(fill="x", pady=(10, 0))
        connect_btn = ttk.Button(action_row, text="Connect", style="Accent.TButton", command=self.connect)
        connect_btn.pack(side="left", padx=(0, 8), fill="x", expand=True)
        disconnect_btn = ttk.Button(action_row, text="Disconnect", command=self.disconnect, state="disabled")
        disconnect_btn.pack(side="left", fill="x", expand=True)
        self.connection_buttons.append((connect_btn, disconnect_btn))
        status = tk.Label(panel, textvariable=self.status_var, bg=PANEL, fg=MUTED, font=("Segoe UI", 9), anchor="w", justify="left", wraplength=420)
        status.pack(anchor="w", fill="x", pady=(10, 0))
        self.connection_status_labels.append(status)
        return panel

    def _build_table(self, parent: ttk.Frame, height: int = 9) -> ttk.Treeview:
        cols = ("id", "name", "address", "time", "rssi")
        table_frame = ttk.Frame(parent, style="Panel.TFrame")
        table_frame.pack(fill="both", expand=True, pady=(12, 0))
        table_frame.columnconfigure(0, weight=1)
        table_frame.rowconfigure(0, weight=1)
        tree = ttk.Treeview(table_frame, columns=cols, show="headings", height=height)
        hscroll = ttk.Scrollbar(table_frame, orient="horizontal", command=tree.xview)
        tree.configure(xscrollcommand=hscroll.set)
        tree.grid(row=0, column=0, sticky="nsew")
        hscroll.grid(row=1, column=0, sticky="ew")
        labels = {"id": "Record ID", "time": "Timestamp", "name": "Device Name", "address": "BLE Device Address", "rssi": "RSSI (dBm)"}
        widths = {"id": 85, "time": 190, "name": 190, "address": 205, "rssi": 100}
        for col in cols:
            tree.heading(col, text=labels[col])
            tree.column(col, width=widths[col], anchor="w" if col in ("time", "name", "address") else "center")
        tree.tag_configure("odd", background="#FFFFFF")
        tree.tag_configure("even", background="#FAFAF6")
        return tree

    def _build_dashboard(self, page: ttk.Frame) -> None:
        page.columnconfigure(0, weight=1)
        page.rowconfigure(1, weight=1)
        stats = ttk.Frame(page)
        stats.grid(row=0, column=0, sticky="ew", pady=(0, 14))
        for col in range(4): stats.columnconfigure(col, weight=1, uniform="metric")
        self.total_var = tk.StringVar(value="0")
        for col, (label, var) in enumerate((("TOTAL BLE RECORDS", self.total_var), ("UNIQUE DEVICES", self.unique_var), ("AVERAGE RSSI", self.average_var), ("COLLECTION STATUS", self.collection_metric_var))):
            card = self._panel(stats, "")
            card.grid(row=0, column=col, sticky="nsew", padx=(0 if col == 0 else 6, 0 if col == 3 else 6))
            ttk.Label(card, text=label, style="Eyebrow.TLabel").pack(anchor="w")
            ttk.Label(card, textvariable=var, style="Metric.TLabel", wraplength=140, justify="left").pack(anchor="w", fill="x", pady=(5, 0))
        card.configure(padding=12)
        content = ttk.Frame(page)
        content.grid(row=1, column=0, sticky="nsew")
        content.columnconfigure(0, weight=2, minsize=420)
        content.columnconfigure(1, weight=1, minsize=280)
        content.rowconfigure(0, weight=1)
        live = self._panel(content, "Live BLE monitoring", "Latest ESP32-S3 records  laptop timestamps")
        live.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        live.rowconfigure(1, weight=1)
        self.dashboard_table = self._build_table(live, 12)
        right = ttk.Frame(content)
        right.grid(row=0, column=1, sticky="nsew")
        right.columnconfigure(0, weight=1)
        connection = self._build_connection(right)
        connection.configure(padding=12)
        connection.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        evidence = self._panel(right, "Evidence collection", "New CSV and SHA-256 sidecar per session")
        evidence.configure(padding=12)
        evidence.grid(row=1, column=0, sticky="nsew", pady=(0, 10))
        ttk.Label(evidence, textvariable=self.session_var, style="Muted.TLabel").pack(anchor="w", pady=(4, 3))
        ttk.Label(evidence, text="Records collected", style="Muted.TLabel").pack(anchor="w", pady=(6, 0))
        ttk.Label(evidence, textvariable=self.count_var, style="Metric.TLabel").pack(anchor="w")
        buttons = ttk.Frame(evidence, style="Panel.TFrame")
        buttons.pack(fill="x", pady=(8, 0))
        self.start_btn = ttk.Button(buttons, text="Start Evidence Collection", style="Accent.TButton", command=self.start_collection)
        self.start_btn.pack(side="left", padx=(0, 8))
        self.stop_btn = ttk.Button(buttons, text="Stop Collection", command=self.stop_collection, state="disabled")
        self.stop_btn.pack(side="left")
        recent = self._panel(right, "Recent evidence", "Latest session integrity and storage")
        recent.configure(padding=12)
        recent.grid(row=2, column=0, sticky="ew")
        ttk.Label(recent, text="LATEST CSV", style="Muted.TLabel").pack(anchor="w")
        ttk.Label(recent, textvariable=self.filename_var, style="Section.TLabel", wraplength=390).pack(anchor="w", pady=(3, 7))
        ttk.Label(recent, textvariable=self.hash_status_var, style="Muted.TLabel", wraplength=320).pack(anchor="w", pady=(0, 8))
        ttk.Button(recent, text="Open Evidence Folder", command=self.open_folder).pack(anchor="w")
        self.dashboard_stats = stats
        self.dashboard_content = content
        self.dashboard_live = live
        self.dashboard_right = right
        self.dashboard_connection = connection
        self.dashboard_evidence = evidence
        self.dashboard_recent = recent
        self.root.bind("<Configure>", self._adapt_dashboard, add="+")
        self._build_table_metrics = None

    def _adapt_dashboard(self, event: tk.Event) -> None:
        if event.widget is not self.root or not hasattr(self, "dashboard_content"):
            return
        compact = event.width < 1220
        if compact:
            # Two real columns use the full card row width; no phantom columns.
            self.dashboard_stats.columnconfigure(0, weight=1, uniform="metric")
            self.dashboard_stats.columnconfigure(1, weight=1, uniform="metric")
            self.dashboard_stats.columnconfigure(2, weight=0, uniform="")
            self.dashboard_stats.columnconfigure(3, weight=0, uniform="")
            for col, card in enumerate(self.dashboard_stats.winfo_children()):
                card.grid_configure(row=col // 2, column=col % 2,
                                    padx=(0, 6) if col % 2 == 0 else (6, 0), pady=(0, 6))
        else:
            for col in range(4):
                self.dashboard_stats.columnconfigure(col, weight=1, uniform="metric")
            for col, card in enumerate(self.dashboard_stats.winfo_children()):
                card.grid_configure(row=0, column=col,
                                    padx=(0, 6) if col < 3 else (6, 0), pady=0)
        if compact:
            self.dashboard_content.columnconfigure(0, weight=1, minsize=0)
            self.dashboard_content.columnconfigure(1, weight=0, minsize=0)
            self.dashboard_live.grid_configure(row=0, column=0, columnspan=2, padx=0, pady=(0, 12))
            self.dashboard_right.grid_configure(row=1, column=0, columnspan=2, sticky="ew")
            self.dashboard_right.columnconfigure(0, weight=1, uniform="control")
            self.dashboard_right.columnconfigure(1, weight=1, uniform="control")
            self.dashboard_connection.grid_configure(row=0, column=0, sticky="nsew", padx=(0, 6), pady=0)
            self.dashboard_evidence.grid_configure(row=0, column=1, sticky="nsew", padx=(6, 0), pady=0)
            self.dashboard_recent.grid_configure(row=1, column=0, columnspan=2, sticky="ew", pady=(8, 0))
        else:
            self.dashboard_content.columnconfigure(0, weight=2, minsize=420)
            self.dashboard_content.columnconfigure(1, weight=1, minsize=280)
            self.dashboard_live.grid_configure(row=0, column=0, columnspan=1, padx=(0, 12), pady=0)
            self.dashboard_right.grid_configure(row=0, column=1, columnspan=1)
            self.dashboard_right.columnconfigure(0, weight=1)
            self.dashboard_right.columnconfigure(1, weight=0)
            self.dashboard_connection.grid_configure(row=0, column=0, sticky="ew", padx=0)
            self.dashboard_evidence.grid_configure(row=1, column=0, sticky="nsew", padx=0)
            self.dashboard_recent.grid_configure(row=2, column=0, columnspan=1, sticky="ew", pady=0)

    def _metric_row(self, parent: ttk.Frame, label: str, value: tk.StringVar) -> None:
        row = ttk.Frame(parent, style="Panel.TFrame")
        row.pack(fill="x", pady=4)
        ttk.Label(row, text=label, style="Muted.TLabel").pack(side="left")
        ttk.Label(row, textvariable=value, style="Section.TLabel").pack(side="right")

    def _build_monitor(self, page: ttk.Frame) -> None:
        page.rowconfigure(1, weight=1)
        self._build_connection(page)
        panel = self._panel(page, "Live BLE monitoring", "Only validated records received from the selected ESP32-S3 serial port are shown.")
        panel.grid(row=1, column=0, sticky="nsew")
        panel.rowconfigure(2, weight=1)
        self.monitor_table = self._build_table(panel, 13)
        ttk.Label(panel, text="Serial stream", style="Muted.TLabel").pack(anchor="w", pady=(12, 4))
        self.serial_output = tk.Text(panel, height=5, wrap="word", bg="#F7F8F3", fg=TEXT, relief="flat", font=("Consolas", 9), state="disabled")
        self.serial_output.pack(fill="x")

    def _build_logs(self, page: ttk.Frame) -> None:
        panel = self._panel(page, "Evidence logs", "Session files are retained in the evidence storage folder.")
        panel.grid(row=0, column=0, sticky="nsew")
        panel.columnconfigure(0, weight=1)
        panel.rowconfigure(1, weight=1)
        buttons = ttk.Frame(panel, style="Panel.TFrame")
        buttons.pack(fill="x", pady=(3, 12))
        ttk.Button(buttons, text="Open Evidence Folder", command=self.open_folder).pack(side="left", padx=(0, 8))
        ttk.Button(buttons, text="Refresh files", command=self.refresh_files).pack(side="left", padx=(0, 8))
        ttk.Button(buttons, text="Open selected CSV", command=self.open_selected_csv).pack(side="left", padx=(0, 8))
        ttk.Button(buttons, text="View SHA-256", command=self.show_hash).pack(side="left")
        self.files_list = tk.Listbox(panel, bg="#0f1928", fg=TEXT, selectbackground="#174a60", relief="flat", borderwidth=0, font=("Segoe UI", 10), activestyle="none")
        self.files_list.pack(fill="both", expand=True, pady=(0, 12))
        ttk.Label(panel, text="Latest evidence", style="Muted.TLabel").pack(anchor="w")
        ttk.Label(panel, textvariable=self.filename_var, style="Section.TLabel", wraplength=800).pack(anchor="w", pady=(3, 12))
        ttk.Label(panel, text="SHA-256 status", style="Muted.TLabel").pack(anchor="w")
        ttk.Label(panel, textvariable=self.hash_status_var, style="Section.TLabel", wraplength=800).pack(anchor="w", pady=(3, 0))
        self.refresh_files()

    def _build_analysis(self, page: ttk.Frame) -> None:
        panel = self._panel(page, "RSSI analysis", "Live session summary using the project's existing thresholds. RSSI is a radio signal measurement, not an exact distance.")
        panel.grid(row=0, column=0, sticky="new")
        panel.configure(padding=24)
        for label, var in [("Total unique BLE addresses", self.unique_var), ("Strong records (≥ −60 dBm)", self.strong_var), ("Medium records (−75 to < −60 dBm)", self.medium_var), ("Weak records (< −75 dBm)", self.weak_var), ("Average RSSI", self.average_var)]:
            self._metric_row(panel, label, var)
        ttk.Label(panel, text="Signal classification is based on observed record RSSI; it does not estimate physical distance.", style="Muted.TLabel", wraplength=700).pack(anchor="w", pady=(18, 0))

    def _build_about(self, page: ttk.Frame) -> None:
        panel = self._panel(page, "About project", "Bluetooth Low Energy evidence collection system")
        panel.grid(row=0, column=0, sticky="new")
        body = ("This desktop application receives BLE observation records from an ESP32-S3 over USB serial. "
                "Validated records can be written to a timestamped CSV evidence session and protected with a SHA-256 digest.\n\n"
                "Collection uses the laptop's local clock for evidence timestamps. The serial stream retains the existing firmware format. "
                "RSSI classifications summarize radio signal strength and do not represent exact physical distance.\n\n"
                f"Evidence storage location:\n{DEFAULT_EVIDENCE_DIR}")
        ttk.Label(panel, text=body, background=PANEL, foreground=TEXT, font=("Segoe UI", 11), wraplength=760, justify="left").pack(anchor="w", pady=(14, 0))

    def _navigate(self, page_name: str) -> None:
        self.pages[page_name].tkraise()
        self.page_title.configure(text=page_name)
        for name, button in self.nav_buttons.items():
            button.configure(bg="#285B4D" if name == page_name else FOREST, fg="white" if name == page_name else "#D1DDD6")
        if page_name == "Evidence Logs":
            self.refresh_files()

    def refresh_ports(self) -> None:
        ports = sorted({port.device for port in list_ports.comports()}, key=lambda value: (value.upper() != DEFAULT_PORT, value.upper()))
        for combo in getattr(self, "port_combos", [self.port_combo]):
            combo["values"] = ports
        # Retain COM7 as the default even when the ESP32 is not currently attached.
        if not self.port_var.get().strip():
            self.port_var.set(DEFAULT_PORT)

    def connect(self) -> None:
        port = self.port_var.get().strip()
        if not port:
            messagebox.showerror("Select a port", "Choose or enter a serial port before connecting.", parent=self.root)
            return
        if self.connected:
            return
        handler = SerialHandler(port, DEFAULT_BAUD_RATE, SERIAL_TIMEOUT_SECONDS)
        try:
            handler.open()
        except SerialConnectionError as exc:
            messagebox.showerror("Connection failed", str(exc), parent=self.root)
            self.status_var.set(f"Disconnected · {exc}")
            return
        self.serial = handler
        self.connected = True
        self.status_var.set(f"Connected · {port} · ESP32-S3 at {DEFAULT_BAUD_RATE} baud")
        self._set_connection_ui()
        self.reader = threading.Thread(target=self._reader_loop, args=(handler,), daemon=True, name="ble-serial-reader")
        self.reader.start()

    def _reader_loop(self, handler: SerialHandler) -> None:
        parser = BleParser()
        try:
            while self.connected and self.serial is handler:
                line = handler.read_line()
                if not line:
                    continue
                self.events.put(("serial_line", line))
                record = parser.parse_line(line)
                if record is not None:
                    self.events.put(("record", record))
        except SerialConnectionError as exc:
            self.events.put(("serial_error", handler, str(exc)))

    def disconnect(self) -> None:
        self.connected = False
        handler, self.serial = self.serial, None
        reader, self.reader = self.reader, None
        if handler:
            handler.close()
        if reader and reader is not threading.current_thread() and reader.is_alive():
            reader.join(timeout=SERIAL_TIMEOUT_SECONDS + 0.5)
        if self.collecting:
            self.stop_collection()
        self.status_var.set("Disconnected")
        self.session_var.set("Unavailable  disconnected")
        self._set_connection_ui()

    def _set_connection_ui(self) -> None:
        state = self.connected
        for connect_btn, disconnect_btn in self.connection_buttons:
            connect_btn.configure(state="disabled" if state else "normal")
            disconnect_btn.configure(state="normal" if state else "disabled")
        color = GREEN if state else RED
        label = "Connected" if state else "Disconnected"
        self.header_status.configure(text=f"●  {label}", fg=color)
        self.sidebar_status.configure(text=f"●  {label}", fg=color)

    def start_collection(self) -> None:
        if self.collecting:
            return
        if not self.connected or self.serial is None:
            self.session_var.set("Unavailable  connect to ESP32-S3")
            messagebox.showwarning("Connection required", "Connect to the ESP32-S3 before starting evidence collection.", parent=self.root)
            return
        try:
            self.logger = EvidenceLogger(DEFAULT_EVIDENCE_DIR)
        except OSError as exc:
            messagebox.showerror("Could not start collection", str(exc), parent=self.root)
            return
        self.collecting = True
        self.csv_path = self.logger.csv_path
        self.hash_path = self.logger.hash_path
        self.hash_value = ""
        self.count_var.set("0")
        self.filename_var.set(self.csv_path.name)
        self.hash_status_var.set("Hash will be generated when collection stops")
        self.session_var.set("Collection active · awaiting serial records" if self.connected else "Collection active · connect to ESP32-S3")
        self.start_btn.configure(state="disabled")
        self.stop_btn.configure(state="normal")
        self.refresh_files()

    def stop_collection(self) -> None:
        if not self.collecting or not self.logger:
            return
        logger, self.logger = self.logger, None
        self.collecting = False
        self.start_btn.configure(state="normal")
        self.stop_btn.configure(state="disabled")
        self.session_var.set("Stopped  ready to collect" if self.connected else "Unavailable  disconnected")
        try:
            hash_path = logger.finalize()
            self.hash_path = hash_path
            self.hash_value = self._read_digest(hash_path)
            self.hash_status_var.set(f"SHA-256 generated · {self.hash_value}")
        except OSError as exc:
            self.hash_status_var.set(f"Hash generation failed: {exc}")
            messagebox.showerror("Evidence finalization failed", str(exc), parent=self.root)
        self.refresh_files()

    @staticmethod
    def _read_digest(path: Path) -> str:
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.startswith("SHA-256:"):
                return line.partition(":")[2].strip()
        return "Digest unavailable"

    def _handle_record(self, record: BleRecord) -> None:
        self.records.append(record)
        if hasattr(self, "total_var"):
            self.total_var.set(str(len(self.records)))
        self.latest_record = record
        if self.collecting and self.logger:
            try:
                self.logger.write_record(record)
                self.count_var.set(str(self.logger.record_count))
                self.session_var.set("Collection active")
            except OSError as exc:
                messagebox.showerror("CSV write failed", str(exc), parent=self.root)
                self.stop_collection()
        values = (len(self.records), record.name or "Unknown", record.address, datetime.now().astimezone().isoformat(timespec="seconds"), f"{record.rssi} dBm")
        for table in (self.dashboard_table, self.monitor_table):
            table.insert("", 0, values=values, tags=("odd" if len(self.records) % 2 else "even",))
            children = table.get_children()
            if len(children) > 250:
                table.delete(children[250:])
        self._update_analysis()

    def _update_analysis(self) -> None:
        by_address: dict[str, list[int]] = {}
        for item in self.records:
            by_address.setdefault(item.address, []).append(item.rssi)
        values = [item.rssi for item in self.records]
        self.unique_var.set(str(len(by_address)))
        self.strong_var.set(str(sum(value >= -60 for value in values)))
        self.medium_var.set(str(sum(-75 <= value < -60 for value in values)))
        self.weak_var.set(str(sum(value < -75 for value in values)))
        self.average_var.set(f"{sum(values) / len(values):.1f} dBm" if values else "—")

    def _drain_events(self) -> None:
        while True:
            try:
                event = self.events.get_nowait()
            except queue.Empty:
                break
            if event[0] == "serial_line":
                if hasattr(self, "serial_output"):
                    self.serial_output.configure(state="normal")
                    self.serial_output.insert("end", event[1] + "\n")
                    lines = int(self.serial_output.index("end-1c").split(".")[0])
                    if lines > 80:
                        self.serial_output.delete("1.0", "2.0")
                    self.serial_output.see("end")
                    self.serial_output.configure(state="disabled")
            elif event[0] == "record":
                self._handle_record(event[1])
            elif event[0] == "serial_error" and self.serial is event[1]:
                self.connected = False
                self.serial.close()
                self.serial = None
                self.status_var.set(f"Disconnected · {event[2]}")
                self._set_connection_ui()
                if self.collecting:
                    self.session_var.set("Collection active · serial disconnected")
        self.root.after(100, self._drain_events)

    def refresh_files(self) -> None:
        if not hasattr(self, "files_list"):
            return
        self.files_list.delete(0, tk.END)
        try:
            paths = sorted(DEFAULT_EVIDENCE_DIR.glob("*.csv"), key=lambda path: path.stat().st_mtime, reverse=True)
        except OSError:
            paths = []
        for path in paths:
            self.files_list.insert(tk.END, path.name)

    def open_folder(self) -> None:
        try:
            DEFAULT_EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
            os.startfile(str(DEFAULT_EVIDENCE_DIR))
        except (OSError, AttributeError) as exc:
            messagebox.showerror("Could not open evidence folder", str(exc), parent=self.root)

    def open_selected_csv(self) -> None:
        if not self.files_list.curselection():
            messagebox.showinfo("Evidence logs", "Select a CSV file from the list first.", parent=self.root)
            return
        path = DEFAULT_EVIDENCE_DIR / self.files_list.get(self.files_list.curselection()[0])
        try:
            os.startfile(str(path))
        except (OSError, AttributeError) as exc:
            messagebox.showerror("Could not open CSV", str(exc), parent=self.root)

    def show_hash(self) -> None:
        path = self.hash_path
        if self.files_list.curselection():
            selected = self.files_list.get(self.files_list.curselection()[0])
            path = DEFAULT_EVIDENCE_DIR / f"{Path(selected).stem}.sha256.txt"
        if path is None or not path.exists():
            messagebox.showinfo("SHA-256", "No generated SHA-256 file is available yet. Stop a collection session first.", parent=self.root)
            return
        try:
            content = path.read_text(encoding="utf-8").strip()
        except OSError as exc:
            messagebox.showerror("Could not read hash", str(exc), parent=self.root)
            return
        messagebox.showinfo("Evidence SHA-256", content, parent=self.root)

    def _tick(self) -> None:
        self.clock_var.set(datetime.now().astimezone().strftime("%A, %d %b %Y  ·  %H:%M:%S %Z"))
        self.root.after(1000, self._tick)

    def _close(self) -> None:
        self.disconnect()
        if self.collecting:
            self.stop_collection()
        self.root.destroy()

    def run(self) -> None:
        self.root.mainloop()

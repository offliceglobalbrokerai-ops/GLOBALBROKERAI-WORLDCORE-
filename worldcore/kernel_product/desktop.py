"""Multi-panel Tkinter control center for local Kernel Core inspection."""
from __future__ import annotations

import json
import platform
import tkinter as tk
from datetime import datetime, timezone


def _execution_lease_state(execution: dict, *, now: datetime | None = None) -> str:
    """Describe persisted lease expiry without claiming a worker process is alive."""
    if execution.get("status") != "running":
        return "—"
    expiry = execution.get("lease_expires_at")
    if not isinstance(expiry, str) or not expiry.strip():
        return "UNKNOWN"
    try:
        parsed = datetime.fromisoformat(expiry.replace("Z", "+00:00"))
    except ValueError:
        return "UNKNOWN"
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return "UNKNOWN"
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None or current.utcoffset() is None:
        raise ValueError("now must be timezone-aware")
    return "EXPIRED" if parsed <= current else "VALID"
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from worldcore.kernel_product.service import KernelProduct


class KernelDashboard:
    """Desktop control center; all kernel-facing operations are read-only."""

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.product = KernelProduct()
        self.report: dict = {}
        self.database_report: dict = {}
        self.filter_var = tk.StringVar()
        self.refresh_interval_var = tk.StringVar(value="15 seconds")
        self.refresh_job: str | None = None
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.title("GLOBALBROKERAI — Kernel Control Center")
        root.geometry("1180x780")
        root.minsize(900, 620)
        self._configure_style()
        self._build_shell()
        self.refresh()

    def _configure_style(self) -> None:
        style = ttk.Style(self.root)
        style.configure("AppTitle.TLabel", font=("TkDefaultFont", 18, "bold"))
        style.configure("Section.TLabel", font=("TkDefaultFont", 12, "bold"))
        style.configure("Metric.TLabel", font=("TkDefaultFont", 17, "bold"))
        style.configure("Muted.TLabel", foreground="#64748b")
        style.configure("Treeview", rowheight=27)
        style.configure("Treeview.Heading", font=("TkDefaultFont", 9, "bold"))

    def _build_shell(self) -> None:
        shell = ttk.Frame(self.root, padding=16)
        shell.pack(fill="both", expand=True)

        header = ttk.Frame(shell)
        header.pack(fill="x", pady=(0, 12))
        title_area = ttk.Frame(header)
        title_area.pack(side="left", fill="x", expand=True)
        ttk.Label(
            title_area, text="GLOBALBROKERAI KERNEL CORE", style="AppTitle.TLabel"
        ).pack(anchor="w")
        ttk.Label(
            title_area,
            text="CONTROL CENTER  /  LOCAL INSPECTION MODE",
            style="Muted.TLabel",
        ).pack(anchor="w", pady=(3, 0))

        ttk.Button(header, text="Export report", command=self.export_report).pack(
            side="right", padx=(8, 0)
        )
        ttk.Button(header, text="Select database", command=self.select_database).pack(
            side="right", padx=(8, 0)
        )
        ttk.Button(header, text="Copy status", command=self.copy_status).pack(
            side="right", padx=(8, 0)
        )
        ttk.Button(header, text="Refresh", command=self.refresh).pack(side="right")
        ttk.Label(header, text="Auto refresh:").pack(side="right", padx=(10, 4))
        refresh_choice = ttk.Combobox(
            header, textvariable=self.refresh_interval_var,
            values=("Off", "5 seconds", "15 seconds", "30 seconds"),
            state="readonly", width=11,
        )
        refresh_choice.pack(side="right")
        refresh_choice.bind("<<ComboboxSelected>>", lambda _event: self._schedule_refresh())

        self.status_banner = ttk.Label(
            shell, text="Loading kernel status…", style="Section.TLabel"
        )
        self.status_banner.pack(fill="x", pady=(0, 10))

        self.tabs = ttk.Notebook(shell)
        self.tabs.pack(fill="both", expand=True)
        self.overview_tab = ttk.Frame(self.tabs, padding=14)
        self.components_tab = ttk.Frame(self.tabs, padding=14)
        self.runtime_tab = ttk.Frame(self.tabs, padding=14)
        self.workers_tab = ttk.Frame(self.tabs, padding=14)
        self.security_tab = ttk.Frame(self.tabs, padding=14)
        self.diagnostics_tab = ttk.Frame(self.tabs, padding=14)
        self.audit_tab = ttk.Frame(self.tabs, padding=14)
        self.configuration_tab = ttk.Frame(self.tabs, padding=14)

        for frame, label in (
            (self.overview_tab, "Overview"),
            (self.components_tab, "Components"),
            (self.runtime_tab, "Runtime"),
            (self.workers_tab, "Workers"),
            (self.security_tab, "Security"),
            (self.diagnostics_tab, "Diagnostics"),
            (self.audit_tab, "Audit & Events"),
            (self.configuration_tab, "Configuration"),
        ):
            self.tabs.add(frame, text=label)

        self._build_overview()
        self._build_components()
        self._build_runtime()
        self._build_workers()
        self._build_security()
        self._build_diagnostics()
        self._build_audit()
        self._build_configuration()

        footer = ttk.Frame(shell)
        footer.pack(fill="x", pady=(10, 0))
        ttk.Label(
            footer,
            text="SAFE MODE · No module execution · No privilege changes · No remote access",
            style="Muted.TLabel",
        ).pack(side="left")
        self.last_refresh = ttk.Label(footer, text="", style="Muted.TLabel")
        self.last_refresh.pack(side="right")

    def _build_overview(self) -> None:
        frame = self.overview_tab
        ttk.Label(frame, text="Kernel overview", style="Section.TLabel").pack(
            anchor="w", pady=(0, 10)
        )
        metrics = ttk.Frame(frame)
        metrics.pack(fill="x", pady=(0, 14))
        self.metric_values: dict[str, ttk.Label] = {}
        for key, label in (
            ("components", "COMPONENTS PRESENT"),
            ("expected", "EXPECTED COMPONENTS"),
            ("execution", "EXECUTION"),
            ("sandbox", "SANDBOX"),
        ):
            card = ttk.LabelFrame(metrics, text=label, padding=12)
            card.pack(side="left", fill="both", expand=True, padx=(0, 8))
            value = ttk.Label(card, text="—", style="Metric.TLabel")
            value.pack(anchor="w")
            self.metric_values[key] = value

        ttk.Label(frame, text="System summary", style="Section.TLabel").pack(
            anchor="w", pady=(2, 6)
        )
        self.overview_text = self._text_panel(frame, height=13)

    def _build_components(self) -> None:
        frame = self.components_tab
        toolbar = ttk.Frame(frame)
        toolbar.pack(fill="x", pady=(0, 8))
        ttk.Label(toolbar, text="Find component:").pack(side="left")
        search = ttk.Entry(toolbar, textvariable=self.filter_var, width=34)
        search.pack(side="left", padx=(8, 0))
        self.filter_var.trace_add("write", lambda *_: self._populate_components())

        split = ttk.Panedwindow(frame, orient="horizontal")
        split.pack(fill="both", expand=True)
        left = ttk.Frame(split, padding=(0, 0, 8, 0))
        right = ttk.Frame(split, padding=(8, 0, 0, 0))
        split.add(left, weight=2)
        split.add(right, weight=3)

        self.component_tree = ttk.Treeview(
            left, columns=("state", "path"), show="tree headings", selectmode="browse"
        )
        self.component_tree.heading("#0", text="COMPONENT")
        self.component_tree.heading("state", text="STATE")
        self.component_tree.heading("path", text="SOURCE FILE")
        self.component_tree.column("#0", width=190)
        self.component_tree.column("state", width=85, anchor="center")
        self.component_tree.column("path", width=190)
        self.component_tree.pack(fill="both", expand=True)
        self.component_tree.bind("<<TreeviewSelect>>", self._show_component_detail)

        ttk.Label(right, text="Component details", style="Section.TLabel").pack(
            anchor="w", pady=(0, 6)
        )
        self.component_detail = self._text_panel(right, height=20)

    def _build_runtime(self) -> None:
        frame = self.runtime_tab
        ttk.Label(frame, text="Runtime inventory", style="Section.TLabel").pack(
            anchor="w", pady=(0, 8)
        )
        ttk.Label(
            frame,
            text=(
                "Persisted metadata read from the configured SQLite database in "
                "read-only mode. No module code is imported or executed."
            ),
            wraplength=900,
        ).pack(anchor="w", pady=(0, 10))
        self.runtime_text = self._text_panel(frame, height=22)

    def _build_workers(self) -> None:
        frame = self.workers_tab
        ttk.Label(frame, text="Worker and execution inventory", style="Section.TLabel").pack(
            anchor="w", pady=(0, 8)
        )
        ttk.Label(
            frame,
            text=(
                "Live view of persisted execution records. Tenant identifiers, request "
                "payloads, lease tokens and execution results are not exposed. "
                "This panel cannot start, stop or modify workers."
            ),
            wraplength=900,
        ).pack(anchor="w", pady=(0, 10))
        toolbar = ttk.Frame(frame)
        toolbar.pack(fill="x", pady=(0, 8))
        ttk.Label(toolbar, text="Filter status:").pack(side="left")
        self.worker_status_var = tk.StringVar(value="All")
        worker_filter = ttk.Combobox(
            toolbar, textvariable=self.worker_status_var,
            values=("All", "Queued", "Running", "Succeeded", "Failed", "Interrupted", "Cancelled"),
            state="readonly", width=14,
        )
        worker_filter.pack(side="left", padx=(8, 0))
        worker_filter.bind("<<ComboboxSelected>>", lambda _event: self._populate_workers())
        columns = ("status", "module", "priority", "created", "heartbeat", "lease", "lease_state", "error")
        self.worker_tree = ttk.Treeview(frame, columns=columns, show="headings", height=12)
        headings = {
            "status": "STATUS", "module": "MODULE", "priority": "PRIORITY",
            "created": "CREATED", "heartbeat": "LAST HEARTBEAT",
            "lease": "LEASE EXPIRES", "lease_state": "LEASE STATE", "error": "ERROR CODE",
        }
        widths = {
            "status": 105, "module": 160, "priority": 75, "created": 155,
            "heartbeat": 155, "lease": 155, "lease_state": 105, "error": 145,
        }
        for column in columns:
            self.worker_tree.heading(column, text=headings[column])
            self.worker_tree.column(column, width=widths[column], anchor="w")
        self.worker_tree.pack(fill="both", expand=True)
        self.worker_tree.bind("<<TreeviewSelect>>", self._show_worker_detail)
        ttk.Label(frame, text="Selected execution", style="Section.TLabel").pack(
            anchor="w", pady=(10, 5)
        )
        self.worker_detail = self._text_panel(frame, height=6)
        self.worker_summary = ttk.Label(frame, text="No execution records loaded.", style="Muted.TLabel")
        self.worker_summary.pack(anchor="w", pady=(8, 0))

    def _build_security(self) -> None:
        frame = self.security_tab
        ttk.Label(frame, text="Security center", style="Section.TLabel").pack(
            anchor="w", pady=(0, 8)
        )
        ttk.Label(
            frame,
            text=(
                "The product currently reports security readiness; it does not certify "
                "operating-system isolation or authorize execution."
            ),
            wraplength=900,
        ).pack(anchor="w", pady=(0, 12))
        self.security_text = self._text_panel(frame, height=16)
        actions = ttk.LabelFrame(frame, text="Restricted controls", padding=12)
        actions.pack(fill="x", pady=(12, 0))
        ttk.Button(
            actions, text="Start execution (locked)", state="disabled"
        ).pack(side="left", padx=(0, 8))
        ttk.Button(
            actions, text="Change security policy (locked)", state="disabled"
        ).pack(side="left")
        ttk.Label(
            actions,
            text=(
                "Controls remain unavailable until identity, authorization, audit "
                "and sandbox gates pass."
            ),
            style="Muted.TLabel",
        ).pack(anchor="w", pady=(8, 0))

    def _build_diagnostics(self) -> None:
        frame = self.diagnostics_tab
        ttk.Label(frame, text="Environment diagnostics", style="Section.TLabel").pack(
            anchor="w", pady=(0, 8)
        )
        self.diagnostics_text = self._text_panel(frame, height=22)

    def _build_audit(self) -> None:
        frame = self.audit_tab
        ttk.Label(frame, text="Audit and events", style="Section.TLabel").pack(
            anchor="w", pady=(0, 8)
        )
        self.audit_text = self._text_panel(frame, height=20)

    def _build_configuration(self) -> None:
        frame = self.configuration_tab
        ttk.Label(frame, text="Configuration", style="Section.TLabel").pack(
            anchor="w", pady=(0, 8)
        )
        self.configuration_text = self._text_panel(frame, height=20)
        ttk.Label(
            frame,
            text=(
                "Configuration editing is intentionally unavailable in this release. "
                "This screen is an inspection view, not a configuration writer."
            ),
            style="Muted.TLabel",
            wraplength=900,
        ).pack(anchor="w", pady=(8, 0))

    @staticmethod
    def _text_panel(parent: ttk.Widget, height: int = 12) -> tk.Text:
        panel = tk.Text(parent, height=height, wrap="word", state="disabled")
        panel.pack(fill="both", expand=True)
        return panel

    @staticmethod
    def _set_text(widget: tk.Text, value: str) -> None:
        widget.configure(state="normal")
        widget.delete("1.0", "end")
        widget.insert("1.0", value)
        widget.configure(state="disabled")

    def _populate_components(self) -> None:
        if not self.report:
            return
        selected = self.filter_var.get().strip().casefold()
        for item in self.component_tree.get_children():
            self.component_tree.delete(item)
        for index, component in enumerate(self.report["components"]):
            searchable = " ".join(
                (component["name"], component["path"], component["purpose"])
            ).casefold()
            if selected and selected not in searchable:
                continue
            self.component_tree.insert(
                "",
                "end",
                iid=str(index),
                text=component["name"],
                values=(
                    "PRESENT" if component["present"] else "MISSING",
                    Path(component["path"]).name,
                ),
            )

    def _show_component_detail(self, _event: tk.Event | None = None) -> None:
        selection = self.component_tree.selection()
        if not selection:
            return
        component = self.report["components"][int(selection[0])]
        path = Path(component["path"])
        metadata = {
            "name": component["name"],
            "source": str(path),
            "present": component["present"],
            "purpose": component["purpose"],
        }
        if path.is_file():
            stat = path.stat()
            metadata.update(
                {
                    "size_bytes": stat.st_size,
                    "modified_utc": datetime.fromtimestamp(
                        stat.st_mtime, timezone.utc
                    ).isoformat(),
                }
            )
        self._set_text(self.component_detail, json.dumps(metadata, indent=2))

    def _populate_workers(self) -> None:
        if not hasattr(self, "worker_tree"):
            return
        for item in self.worker_tree.get_children():
            self.worker_tree.delete(item)
        executions = self.database_report.get("executions", [])
        selected_status = self.worker_status_var.get().casefold()
        active = sum(
            str(item.get("status", "")).casefold() in {"queued", "running"}
            for item in executions
        )
        failed = sum(
            str(item.get("status", "")).casefold() in {"failed", "interrupted"}
            for item in executions
        )
        visible = 0
        for execution in executions:
            status = str(execution.get("status", "unknown"))
            if selected_status != "all" and status.casefold() != selected_status:
                continue
            self.worker_tree.insert(
                "", "end", iid=str(visible),
                values=(
                    status.upper(), execution.get("module_id", ""),
                    execution.get("priority", 0), execution.get("created_at", ""),
                    execution.get("heartbeat_at") or "—",
                    execution.get("lease_expires_at") or "—",
                    _execution_lease_state(execution),
                    execution.get("error_code") or "—",
                ),
            )
            visible += 1
        self.worker_records = [
            item for item in executions
            if selected_status == "all"
            or str(item.get("status", "")).casefold() == selected_status
        ]
        self._set_text(self.worker_detail, "Select an execution to inspect its safe metadata.")
        self.worker_summary.configure(
            text=(
                f"Showing: {visible}/{len(executions)}  ·  Active: {active}  ·  "
                f"Failed/interrupted: {failed}  ·  Database: "
                f"{'READ ONLY' if self.database_report.get('available') else 'UNAVAILABLE'}"
            )
        )

    def _show_worker_detail(self, _event: tk.Event | None = None) -> None:
        selection = self.worker_tree.selection()
        if not selection:
            return
        index = int(selection[0])
        if index < 0 or index >= len(self.worker_records):
            return
        execution = self.worker_records[index]
        safe_fields = (
            "execution_id", "module_id", "status", "priority", "created_at",
            "updated_at", "heartbeat_at", "lease_expires_at", "error_code",
        )
        details = {key: execution.get(key) for key in safe_fields if key in execution}
        self._set_text(self.worker_detail, json.dumps(details, indent=2))

    def refresh(self) -> None:
        self.report = self.product.status()
        self.database_report = self.product.database_snapshot()
        components = self.report["components"]
        present = self.report["components_present"]
        expected = self.report["components_expected"]
        self.status_banner.configure(
            text=(
                f'{self.report["status"].replace("_", " ").upper()}  ·  '
                f"{present}/{expected} components detected"
            )
        )
        self.metric_values["components"].configure(text=str(present))
        self.metric_values["expected"].configure(text=str(expected))
        self.metric_values["execution"].configure(text="DISABLED")
        self.metric_values["sandbox"].configure(text="UNVERIFIED")

        summary = {
            key: value for key, value in self.report.items() if key != "components"
        }
        summary["platform"] = platform.platform()
        summary["python"] = platform.python_version()
        summary["database_read_only"] = self.database_report.get("available", False)
        self._set_text(self.overview_text, json.dumps(summary, indent=2))
        self._set_text(
            self.security_text,
            "\n".join(
                [
                    "Execution enabled: NO",
                    "Sandbox verified: NO",
                    "Remote control: NOT AVAILABLE",
                    "Privilege changes: NOT AVAILABLE",
                    "",
                    "Security notes:",
                    *[f"• {note}" for note in self.report["notes"]],
                ]
            ),
        )
        diagnostic_lines = [
            f"Platform: {platform.platform()}",
            f"Python: {platform.python_version()}",
            f"Kernel source directory: {self.product.kernel_dir}",
            f"Directory exists: {self.product.kernel_dir.is_dir()}",
            "",
            "Component file checks:",
        ]
        for item in components:
            path = Path(item["path"])
            detail = f"{path.stat().st_size} bytes" if path.is_file() else "missing"
            diagnostic_lines.append(
                f"{'OK' if path.is_file() else 'MISSING'}  {path.name}  ({detail})"
            )
        self._set_text(self.diagnostics_text, "\n".join(diagnostic_lines))
        runtime_view = {
            "database_available": self.database_report.get("available", False),
            "database_path": self.database_report.get("path"),
            "sqlite_integrity": self.database_report.get("sqlite_integrity"),
            "counts": self.database_report.get("counts", {}),
            "modules": self.database_report.get("modules", []),
            "capability_grants": self.database_report.get("grants", []),
            "recent_executions": self.database_report.get("executions", []),
        }
        self._set_text(self.runtime_text, json.dumps(runtime_view, indent=2))
        self._populate_workers()
        audit_view = {
            "audit_integrity": self.database_report.get(
                "audit_integrity", {"available": False, "reason": "database_unavailable"}
            ),
            "recent_audit_entries": self.database_report.get("audit", []),
            "recent_events": self.database_report.get("events", []),
        }
        self._set_text(self.audit_text, json.dumps(audit_view, indent=2))
        config_view = {
            "mode": "READ ONLY",
            "database_path": self.database_report.get("path"),
            "configuration_keys": self.database_report.get("config_keys", []),
            "values_exposed": False,
            "credential_management": "NOT IMPLEMENTED",
            "remote_administration": "DISABLED",
        }
        self._set_text(self.configuration_text, json.dumps(config_view, indent=2))
        self._populate_components()
        self.last_refresh.configure(
            text="Last refresh: " + datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S")
        )
        self._schedule_refresh()

    def _schedule_refresh(self) -> None:
        if self.refresh_job is not None:
            try:
                self.root.after_cancel(self.refresh_job)
            except tk.TclError:
                pass
            self.refresh_job = None
        interval = self.refresh_interval_var.get()
        delays = {"5 seconds": 5000, "15 seconds": 15000, "30 seconds": 30000}
        delay = delays.get(interval)
        if delay is not None:
            self.refresh_job = self.root.after(delay, self._auto_refresh)

    def _auto_refresh(self) -> None:
        self.refresh_job = None
        self.refresh()

    def close(self) -> None:
        if self.refresh_job is not None:
            try:
                self.root.after_cancel(self.refresh_job)
            except tk.TclError:
                pass
            self.refresh_job = None
        self.root.destroy()

    def select_database(self) -> None:
        """Select an existing SQLite database for read-only inspection."""
        filename = filedialog.askopenfilename(
            title="Select existing Kernel Core database",
            filetypes=(("SQLite databases", "*.db *.sqlite *.sqlite3"), ("All files", "*.*")),
        )
        if not filename:
            return
        selected = Path(filename).expanduser()
        if not selected.is_file():
            messagebox.showerror("Database unavailable", "Select an existing database file.")
            return
        self.product.database_path = selected.resolve()
        self.refresh()

    def copy_status(self) -> None:
        if not self.report:
            return
        self.root.clipboard_clear()
        export_data = {"status": self.report, "database": self.database_report}
        self.root.clipboard_append(json.dumps(export_data, indent=2))
        self.root.update()
        messagebox.showinfo("Kernel Core", "Status report copied to clipboard.")

    def export_report(self) -> None:
        if not self.report:
            return
        filename = filedialog.asksaveasfilename(
            title="Export Kernel Core status",
            defaultextension=".json",
            filetypes=(("JSON report", "*.json"), ("All files", "*.*")),
            initialfile="worldcore-kernel-status.json",
        )
        if not filename:
            return
        try:
            Path(filename).write_text(
                json.dumps({"status": self.report, "database": self.database_report}, indent=2),
                encoding="utf-8"
            )
        except OSError as exc:
            messagebox.showerror("Export failed", str(exc))
            return
        messagebox.showinfo("Kernel Core", "Status report exported.")


def main() -> None:
    root = tk.Tk()
    KernelDashboard(root)
    root.mainloop()


if __name__ == "__main__":
    main()

"""Tkinter desktop dashboard for local Kernel Core inspection."""
from __future__ import annotations

import json
import tkinter as tk
from tkinter import ttk

from worldcore.kernel_product.service import KernelProduct


class KernelDashboard:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.product = KernelProduct()
        root.title("GLOBALBROKERAI — Kernel Core")
        root.geometry("980x640")
        root.minsize(760, 480)
        style = ttk.Style(root)
        style.configure("Title.TLabel", font=("TkDefaultFont", 18, "bold"))

        shell = ttk.Frame(root, padding=20)
        shell.pack(fill="both", expand=True)
        ttk.Label(shell, text="GLOBALBROKERAI KERNEL CORE", style="Title.TLabel").pack(anchor="w")
        ttk.Label(
            shell, text="Local management console · read-only inspection mode"
        ).pack(anchor="w", pady=(3, 16))

        summary = ttk.Frame(shell)
        summary.pack(fill="x", pady=(0, 12))
        self.status_label = ttk.Label(summary, text="Loading…", font=("TkDefaultFont", 11, "bold"))
        self.status_label.pack(side="left")
        ttk.Button(summary, text="Refresh", command=self.refresh).pack(side="right")

        self.table = ttk.Treeview(
            shell, columns=("component", "state", "purpose"), show="headings", height=13
        )
        columns = (
            ("component", "COMPONENT", 210),
            ("state", "STATE", 100),
            ("purpose", "DESCRIPTION", 560),
        )
        for column, label, width in columns:
            self.table.heading(column, text=label)
            self.table.column(column, width=width)
        self.table.pack(fill="both", expand=True)

        self.details = tk.Text(shell, height=7, wrap="word", state="disabled")
        self.details.pack(fill="x", pady=(12, 0))
        self.refresh()

    def refresh(self) -> None:
        report = self.product.status()
        for item in self.table.get_children():
            self.table.delete(item)
        for component in report["components"]:
            state = "PRESENT" if component["present"] else "MISSING"
            self.table.insert(
                "", "end", values=(component["name"], state, component["purpose"])
            )
        summary = (
            f'{report["status"].replace("_", " ").upper()} · '
            f'{report["components_present"]}/{report["components_expected"]} components'
        )
        self.status_label.configure(text=summary)
        self.details.configure(state="normal")
        self.details.delete("1.0", "end")
        details = {key: value for key, value in report.items() if key != "components"}
        self.details.insert("1.0", json.dumps(details, indent=2))
        self.details.configure(state="disabled")


def main() -> None:
    root = tk.Tk()
    KernelDashboard(root)
    root.mainloop()


if __name__ == "__main__":
    main()

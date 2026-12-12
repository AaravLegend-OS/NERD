"""
NERD GUI: a small Tkinter front end over nerd.core.pipeline.

Pipeline work runs on a background thread so the window never freezes;
progress lines are pushed through a thread-safe queue and drained on the
Tk main loop via .after(), which is the only thread-safe way to touch
Tkinter widgets from work started on another thread.
"""

from __future__ import annotations

import os
import platform
import queue
import subprocess
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from .. import __version__
from ..core.pipeline import Pipeline, PipelineConfig, PipelineError
from ..core.tools import check_tools

APP_TITLE = "NERD – NES ROM Disassembler"

DISCLAIMER = (
    "NERD is a reverse-engineering and educational tool.\n\n"
    "It's meant to help homebrew developers, students, and retro-computing\n"
    "enthusiasts study and modify NES software they legally own or otherwise\n"
    "have the right to use: ROMs dumped from cartridges you own, homebrew,\n"
    "or public-domain releases.\n\n"
    "NERD does not download, host, crack, or distribute copyrighted ROM files.\n"
    "You're responsible for only using it with ROMs you're legally entitled to use."
)


class NerdApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title(APP_TITLE)
        self.geometry("880x640")
        self.minsize(720, 520)

        style = ttk.Style(self)
        if "clam" in style.theme_names():
            style.theme_use("clam")

        self.rom_path = tk.StringVar()
        self.cdl_path = tk.StringVar()
        self.output_dir = tk.StringVar()
        self.status_var = tk.StringVar(value="Ready.")
        self.tools_var = tk.StringVar(value="Checking toolchain...")

        self._log_queue: queue.Queue[str] = queue.Queue()
        self._worker: threading.Thread | None = None
        self._disassembled = False

        self._build_menu()
        self._build_layout()
        self._poll_log_queue()
        self.after(100, self._refresh_tool_status)

    # ------------------------------------------------------------ layout
    def _build_menu(self) -> None:
        menubar = tk.Menu(self)

        file_menu = tk.Menu(menubar, tearoff=0)
        file_menu.add_command(label="Select ROM...", command=self._browse_rom)
        file_menu.add_command(label="Open Output Folder", command=self._open_output_folder)
        file_menu.add_separator()
        file_menu.add_command(label="Exit", command=self.destroy)
        menubar.add_cascade(label="File", menu=file_menu)

        tools_menu = tk.Menu(menubar, tearoff=0)
        tools_menu.add_command(label="Check Dependencies", command=self._refresh_tool_status)
        menubar.add_cascade(label="Tools", menu=tools_menu)

        help_menu = tk.Menu(menubar, tearoff=0)
        help_menu.add_command(label="Educational Use Notice", command=self._show_disclaimer)
        help_menu.add_command(label="About NERD", command=self._show_about)
        menubar.add_cascade(label="Help", menu=help_menu)

        self.config(menu=menubar)

    def _build_layout(self) -> None:
        root = ttk.Frame(self, padding=12)
        root.pack(fill=tk.BOTH, expand=True)

        inputs = ttk.LabelFrame(root, text="1. Inputs", padding=10)
        inputs.pack(fill=tk.X, pady=(0, 10))
        inputs.columnconfigure(1, weight=1)

        ttk.Label(inputs, text="ROM file (.nes):").grid(row=0, column=0, sticky="w", pady=4)
        ttk.Entry(inputs, textvariable=self.rom_path).grid(row=0, column=1, sticky="ew", padx=6)
        ttk.Button(inputs, text="Browse...", command=self._browse_rom).grid(row=0, column=2)

        ttk.Label(inputs, text="CDL file (optional):").grid(row=1, column=0, sticky="w", pady=4)
        ttk.Entry(inputs, textvariable=self.cdl_path).grid(row=1, column=1, sticky="ew", padx=6)
        ttk.Button(inputs, text="Browse...", command=self._browse_cdl).grid(row=1, column=2)

        ttk.Label(inputs, text="Output folder:").grid(row=2, column=0, sticky="w", pady=4)
        ttk.Entry(inputs, textvariable=self.output_dir).grid(row=2, column=1, sticky="ew", padx=6)
        ttk.Button(inputs, text="Browse...", command=self._browse_output).grid(row=2, column=2)

        actions = ttk.LabelFrame(root, text="2. Run", padding=10)
        actions.pack(fill=tk.X, pady=(0, 10))

        self.disasm_btn = ttk.Button(actions, text="Disassemble", command=self._run_disassemble)
        self.disasm_btn.pack(side=tk.LEFT, padx=(0, 8))

        self.verify_btn = ttk.Button(actions, text="Reassemble && Verify", command=self._run_verify, state=tk.DISABLED)
        self.verify_btn.pack(side=tk.LEFT, padx=(0, 8))

        self.full_btn = ttk.Button(actions, text="Run Full Pipeline", command=self._run_full)
        self.full_btn.pack(side=tk.LEFT)

        self.progress = ttk.Progressbar(actions, mode="indeterminate")
        self.progress.pack(side=tk.RIGHT, fill=tk.X, expand=True, padx=(20, 0))

        log_frame = ttk.LabelFrame(root, text="Log", padding=6)
        log_frame.pack(fill=tk.BOTH, expand=True)

        self.log_text = tk.Text(log_frame, wrap="word", state=tk.DISABLED, height=16, font=("Consolas", 10))
        scroll = ttk.Scrollbar(log_frame, command=self.log_text.yview)
        self.log_text.configure(yscrollcommand=scroll.set)
        self.log_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scroll.pack(side=tk.RIGHT, fill=tk.Y)

        status_bar = ttk.Frame(self, relief=tk.SUNKEN)
        status_bar.pack(fill=tk.X, side=tk.BOTTOM)
        ttk.Label(status_bar, textvariable=self.status_var, anchor="w").pack(side=tk.LEFT, padx=8, pady=2)
        ttk.Label(status_bar, textvariable=self.tools_var, anchor="e").pack(side=tk.RIGHT, padx=8, pady=2)

    # ------------------------------------------------------------ browse handlers
    def _browse_rom(self) -> None:
        path = filedialog.askopenfilename(
            title="Select NES ROM", filetypes=[("NES ROM", "*.nes"), ("All files", "*.*")]
        )
        if path:
            self.rom_path.set(path)
            if not self.output_dir.get():
                self.output_dir.set(f"{Path(path).with_suffix('')}_nerd")

    def _browse_cdl(self) -> None:
        path = filedialog.askopenfilename(
            title="Select Mesen 2 CDL file", filetypes=[("CDL file", "*.cdl"), ("All files", "*.*")]
        )
        if path:
            self.cdl_path.set(path)

    def _browse_output(self) -> None:
        path = filedialog.askdirectory(title="Select output folder")
        if path:
            self.output_dir.set(path)

    def _open_output_folder(self) -> None:
        out = self.output_dir.get()
        if not out or not Path(out).exists():
            messagebox.showinfo(APP_TITLE, "Output folder does not exist yet.")
            return
        system = platform.system()
        if system == "Windows":
            os.startfile(out)  # type: ignore[attr-defined]
        elif system == "Darwin":
            subprocess.run(["open", out])
        else:
            subprocess.run(["xdg-open", out])

    # ------------------------------------------------------------ disclaimers
    def _show_disclaimer(self) -> None:
        messagebox.showinfo("Educational Use Notice", DISCLAIMER)

    def _show_about(self) -> None:
        messagebox.showinfo(
            "About NERD",
            f"NERD – NES ROM Disassembler v{__version__}\nMIT License\n\n"
            "Splits a ROM, converts a Mesen 2 CDL log into da65 RANGE data,\n"
            "disassembles with da65, and reassembles with ca65/ld65,\n"
            "verifying the rebuild is bit-for-bit identical to the original.\n\n" + DISCLAIMER,
        )

    # ------------------------------------------------------------ tool status
    def _refresh_tool_status(self) -> None:
        statuses = check_tools()
        missing = [name for name, s in statuses.items() if not s.found]
        self.tools_var.set("Missing: " + ", ".join(missing) if missing else "cc65 toolchain: OK")

    # ------------------------------------------------------------ logging
    def _log(self, message: str) -> None:
        self._log_queue.put(message)

    def _poll_log_queue(self) -> None:
        try:
            while True:
                line = self._log_queue.get_nowait()
                self.log_text.configure(state=tk.NORMAL)
                self.log_text.insert(tk.END, line + "\n")
                self.log_text.see(tk.END)
                self.log_text.configure(state=tk.DISABLED)
        except queue.Empty:
            pass
        self.after(100, self._poll_log_queue)

    # ------------------------------------------------------------ validation
    def _validate_inputs(self) -> PipelineConfig | None:
        if not self.rom_path.get():
            messagebox.showwarning(APP_TITLE, "Please select a ROM file first.")
            return None
        rom = Path(self.rom_path.get())
        if not rom.exists():
            messagebox.showerror(APP_TITLE, f"ROM file not found:\n{rom}")
            return None
        if not self.output_dir.get():
            self.output_dir.set(f"{rom.with_suffix('')}_nerd")
        out = Path(self.output_dir.get())
        cdl = Path(self.cdl_path.get()) if self.cdl_path.get() else None
        if cdl and not cdl.exists():
            messagebox.showerror(APP_TITLE, f"CDL file not found:\n{cdl}")
            return None
        return PipelineConfig(rom_path=rom, output_dir=out, cdl_path=cdl)

    # ------------------------------------------------------------ actions
    def _set_running(self, running: bool) -> None:
        state = tk.DISABLED if running else tk.NORMAL
        self.disasm_btn.configure(state=state)
        self.full_btn.configure(state=state)
        self.verify_btn.configure(state=(tk.NORMAL if (not running and self._disassembled) else tk.DISABLED))
        if running:
            self.progress.start(12)
        else:
            self.progress.stop()

    def _run_disassemble(self) -> None:
        cfg = self._validate_inputs()
        if cfg:
            self._start_worker(lambda: self._task_disassemble(cfg))

    def _run_verify(self) -> None:
        cfg = self._validate_inputs()
        if cfg:
            self._start_worker(lambda: self._task_verify(cfg))

    def _run_full(self) -> None:
        cfg = self._validate_inputs()
        if not cfg:
            return

        def task() -> None:
            self._task_disassemble(cfg)
            self._task_verify(cfg)

        self._start_worker(task)

    def _start_worker(self, fn) -> None:
        if self._worker and self._worker.is_alive():
            return
        self.status_var.set("Running...")
        self._set_running(True)

        def runner() -> None:
            try:
                fn()
                self.after(0, lambda: self.status_var.set("Done."))
            except PipelineError as e:
                msg = str(e)
                self._log(f"ERROR: {msg}")
                self.after(0, lambda: self.status_var.set("Failed."))
                self.after(0, lambda: messagebox.showerror(APP_TITLE, msg))
            except Exception as e:  # noqa: BLE001, catches everything so the GUI never hangs silently
                msg = str(e)
                self._log(f"Unexpected error: {msg}")
                self.after(0, lambda: self.status_var.set("Failed."))
                self.after(0, lambda: messagebox.showerror(APP_TITLE, f"Unexpected error:\n{msg}"))
            finally:
                self.after(0, lambda: self._set_running(False))

        self._worker = threading.Thread(target=runner, daemon=True)
        self._worker.start()

    def _task_disassemble(self, cfg: PipelineConfig) -> None:
        pipeline = Pipeline(cfg, log=self._log)
        pipeline.run_disassembly()
        self._disassembled = True

    def _task_verify(self, cfg: PipelineConfig) -> None:
        pipeline = Pipeline(cfg, log=self._log)
        pipeline.run_build_and_verify()


def launch() -> None:
    app = NerdApp()
    app.mainloop()


if __name__ == "__main__":
    launch()

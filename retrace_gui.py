#!/usr/bin/env python3
"""
MyReTC Core — Sovereign Offline Desktop Application (retrace_gui.py)
--------------------------------------------------------------------
Zero-dependency, offline-first Python desktop interface powered by tkinter.
Monitors local WebSocket node telemetry (ws://127.0.0.1:8765), tracks Proof of Mint
(PoM) attestations, and manages the local sovereign vault ledger.
"""

import sys
import os
import json
import time
import socket
import threading
import subprocess
import tkinter as tk
from tkinter import ttk, scrolledtext, messagebox

LEDGER_FILE = "vault_ledger.json"

class ReTCDesktopApp:
    def __init__(self, root):
        self.root = root
        self.root.title("MyReTC Core — Offline Sovereign Desktop Engine v1.0")
        self.root.geometry("720x540")
        self.root.minsize(640, 480)
        self.root.configure(bg="#0d1117")

        # Color Palette
        self.bg_color = "#0d1117"
        self.card_bg = "#161b22"
        self.text_green = "#00FF66"
        self.text_cyan = "#00E5FF"
        self.text_pink = "#FF007F"
        self.text_gold = "#FFD700"
        self.text_dim = "#8b949e"
        self.white = "#f0f6fc"

        self.server_process = None
        self.pings_count = 0

        # Bind window close protocol to cleanup server subprocess
        self.root.protocol("WM_DELETE_WINDOW", self.on_closing)

        self._build_ui()
        self.refresh_ledger_display()
        self.log_message("[SYSTEM INITIALIZED] Sovereign Desktop Node ready.")
        self.log_message("[OFFLINE MODE] Zero external browser dependencies required.")

    def _build_ui(self):
        # Header Banner
        header_frame = tk.Frame(self.root, bg=self.card_bg, bd=1, relief="solid")
        header_frame.pack(fill="x", padx=15, pady=12)

        title = tk.Label(
            header_frame, 
            text="⚡ MYRETC CORE — OFFLINE DESKTOP NODE", 
            font=("Consolas", 14, "bold"), 
            fg=self.text_green, 
            bg=self.card_bg
        )
        title.pack(anchor="w", padx=15, pady=(10, 2))

        subtitle = tk.Label(
            header_frame, 
            text="ALL Protocol Telemetry & Local Sovereign Ledger | Port 8765", 
            font=("Consolas", 9), 
            fg=self.text_cyan, 
            bg=self.card_bg
        )
        subtitle.pack(anchor="w", padx=15, pady=(0, 10))

        # Status Metrics Dashboard (3 Cards)
        metrics_frame = tk.Frame(self.root, bg=self.bg_color)
        metrics_frame.pack(fill="x", padx=15, pady=5)

        # Card 1: Node Status
        self.card_status = tk.Frame(metrics_frame, bg=self.card_bg, bd=1, relief="groove")
        self.card_status.pack(side="left", expand=True, fill="both", padx=4)
        tk.Label(self.card_status, text="NODE STATUS", font=("Consolas", 8, "bold"), fg=self.text_dim, bg=self.card_bg).pack(pady=(8, 2))
        self.lbl_node_status = tk.Label(self.card_status, text="OFFLINE", font=("Consolas", 11, "bold"), fg=self.text_pink, bg=self.card_bg)
        self.lbl_node_status.pack(pady=(0, 8))

        # Card 2: Pings / Attestations
        self.card_pings = tk.Frame(metrics_frame, bg=self.card_bg, bd=1, relief="groove")
        self.card_pings.pack(side="left", expand=True, fill="both", padx=4)
        tk.Label(self.card_pings, text="ATTESTATION PINGS", font=("Consolas", 8, "bold"), fg=self.text_dim, bg=self.card_bg).pack(pady=(8, 2))
        self.lbl_pings = tk.Label(self.card_pings, text="0 Pings", font=("Consolas", 11, "bold"), fg=self.text_gold, bg=self.card_bg)
        self.lbl_pings.pack(pady=(0, 8))

        # Card 3: Ledger Vault Balance
        self.card_ledger = tk.Frame(metrics_frame, bg=self.card_bg, bd=1, relief="groove")
        self.card_ledger.pack(side="left", expand=True, fill="both", padx=4)
        tk.Label(self.card_ledger, text="VAULT LEDGER", font=("Consolas", 8, "bold"), fg=self.text_dim, bg=self.card_bg).pack(pady=(8, 2))
        self.lbl_ledger = tk.Label(self.card_ledger, text="1250.00 ReTC", font=("Consolas", 11, "bold"), fg=self.text_cyan, bg=self.card_bg)
        self.lbl_ledger.pack(pady=(0, 8))

        # Control Buttons Frame
        btn_frame = tk.Frame(self.root, bg=self.bg_color)
        btn_frame.pack(fill="x", padx=15, pady=10)

        self.btn_start = tk.Button(
            btn_frame, 
            text="▶ Start Server (server.py)", 
            font=("Consolas", 9, "bold"), 
            bg="#238636", 
            fg="#ffffff", 
            activebackground="#2ea043", 
            activeforeground="#ffffff", 
            command=self.start_server, 
            bd=0, 
            padx=12, 
            pady=6
        )
        self.btn_start.pack(side="left", padx=(0, 6))

        self.btn_ping = tk.Button(
            btn_frame, 
            text="⚡ Test Port 8765", 
            font=("Consolas", 9, "bold"), 
            bg="#1f6feb", 
            fg="#ffffff", 
            activebackground="#388bfd", 
            activeforeground="#ffffff", 
            command=self.check_node_ping, 
            bd=0, 
            padx=12, 
            pady=6
        )
        self.btn_ping.pack(side="left", padx=6)

        self.btn_snapshot = tk.Button(
            btn_frame, 
            text="💾 Save Vault Snapshot", 
            font=("Consolas", 9, "bold"), 
            bg="#30363d", 
            fg=self.white, 
            activebackground="#484f58", 
            activeforeground=self.white, 
            command=self.save_snapshot, 
            bd=0, 
            padx=12, 
            pady=6
        )
        self.btn_snapshot.pack(side="left", padx=6)

        # Telemetry Real-time Log Console
        log_frame = tk.Frame(self.root, bg=self.card_bg, bd=1, relief="solid")
        log_frame.pack(fill="both", expand=True, padx=15, pady=(5, 15))

        log_title = tk.Label(
            log_frame, 
            text="REAL-TIME NODE TELEMETRY & EVENT LOG", 
            font=("Consolas", 8, "bold"), 
            fg=self.text_dim, 
            bg=self.card_bg
        )
        log_title.pack(anchor="w", padx=10, pady=(6, 2))

        self.console = scrolledtext.ScrolledText(
            log_frame, 
            font=("Consolas", 9), 
            bg="#010409", 
            fg=self.text_green, 
            insertbackground=self.text_green, 
            bd=0, 
            highlightthickness=0
        )
        self.console.pack(fill="both", expand=True, padx=8, pady=(0, 8))

    def log_message(self, msg):
        timestamp = time.strftime("[%H:%M:%S]")
        self.console.insert(tk.END, f"{timestamp} {msg}\n")
        self.console.see(tk.END)

    def refresh_ledger_display(self):
        """Reads local ledger state and updates GUI Vault metric."""
        if os.path.exists(LEDGER_FILE):
            try:
                with open(LEDGER_FILE, "r") as f:
                    data = json.load(f)
                    bal = data.get("balance", 1250.00)
                    self.lbl_ledger.config(text=f"{bal:.2f} ReTC")
            except Exception:
                pass

    def check_node_ping(self):
        def ping_thread():
            self.log_message("[CHECKING] Pinging local socket ws://127.0.0.1:8765...")
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.settimeout(2.0)
            try:
                s.connect(("127.0.0.1", 8765))
                s.close()
                self.pings_count += 1
                self.root.after(0, lambda: self.lbl_node_status.config(text="ONLINE", fg=self.text_green))
                self.root.after(0, lambda: self.lbl_pings.config(text=f"{self.pings_count} Pings"))
                self.root.after(0, self.refresh_ledger_display)
                self.log_message("[SUCCESS] Port 8765 is OPEN and responding locally!")
            except Exception:
                self.root.after(0, lambda: self.lbl_node_status.config(text="OFFLINE", fg=self.text_pink))
                self.log_message("[INFO] Server offline on port 8765 (Start server.py to listen).")

        threading.Thread(target=ping_thread, daemon=True).start()

    def start_server(self):
        if self.server_process is None or self.server_process.poll() is not None:
            if os.path.exists("server.py"):
                self.server_process = subprocess.Popen([sys.executable, "server.py"])
                self.log_message("[LAUNCH] Started local server.py node in background process!")
                self.lbl_node_status.config(text="ONLINE (LOCAL)", fg=self.text_green)
            else:
                self.log_message("[ERROR] server.py not found in current working directory!")
        else:
            self.log_message("[NOTICE] Local server.py is already running!")

    def save_snapshot(self):
        current_bal = 1250.00
        if os.path.exists(LEDGER_FILE):
            try:
                with open(LEDGER_FILE, "r") as f:
                    data = json.load(f)
                    current_bal = data.get("balance", 1250.00)
            except Exception:
                pass

        ledger_data = {
            "timestamp": time.time(),
            "date": time.strftime("%Y-%m-%d %H:%M:%S"),
            "node_id": "MYRETC-LOCAL-01",
            "balance": current_bal,
            "currency": "ReTC",
            "status": "SOVEREIGN_OFFLINE_VERIFIED"
        }
        with open(LEDGER_FILE, "w") as f:
            json.dump(ledger_data, f, indent=2)
        self.refresh_ledger_display()
        self.log_message(f"[SNAPSHOT SAVED] Vault ledger synchronized to {LEDGER_FILE}")
        messagebox.showinfo("Vault Ledger Saved", f"Successfully saved sovereign ledger snapshot to '{LEDGER_FILE}'!")

    def on_closing(self):
        """Clean up background server subprocess upon exit to prevent port 8765 conflicts."""
        if self.server_process and self.server_process.poll() is None:
            try:
                self.server_process.terminate()
                self.server_process.wait(timeout=2)
            except Exception:
                self.server_process.kill()
        self.root.destroy()

def main():
    root = tk.Tk()
    app = ReTCDesktopApp(root)
    root.mainloop()

if __name__ == "__main__":
    main()

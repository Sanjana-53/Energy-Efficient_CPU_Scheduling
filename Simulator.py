"""
=============================================================================
  EAAS CPU Scheduler — Tkinter GUI Simulator  (FIXED VERSION)
  Energy-Aware Adaptive Scheduling for Mobile / Embedded Systems
=============================================================================
  Run:   python gui_simulator.py
  Needs: Python 3.8+  (tkinter is included in all standard Python installs)

  FIXES in this version:
    1. Process table columns now properly aligned using ttk.Treeview for
       the input grid — headers and values are guaranteed to line up.
    2. Bar chart redrawn with an after() callback so the canvas has its
       real pixel width before drawing, preventing the tiny/squashed chart.
    3. Window defaults to 1280x820 for a more comfortable layout.
=============================================================================
"""

import tkinter as tk
from tkinter import ttk, messagebox

# ── import the scheduling engine (must be in same folder) ─────────────────
from scheduler import (
    Process, FCFSScheduler, RoundRobinScheduler, EAASScheduler,
    SimResult, GanttEntry,
)

# ── colour palette ─────────────────────────────────────────────────────────
PALETTE = [
    "#4E79A7", "#F28E2B", "#E15759", "#76B7B2",
    "#59A14F", "#EDC948", "#B07AA1", "#FF9DA7",
    "#9C755F", "#BAB0AC",
]
IDLE_COLOR   = "#BDBDBD"
BG_COLOR     = "#F0F4F8"
HEADER_BG    = "#1E3A5F"
HEADER_FG    = "#FFFFFF"
ACCENT       = "#2980B9"
BTN_RUN      = "#27AE60"
BTN_RESET    = "#7F8C8D"
CARD_BG      = "#FFFFFF"
BORDER_CLR   = "#CBD5E0"


# ───────────────────────────────────────────────────────────────────────────
# ROOT WINDOW
# ───────────────────────────────────────────────────────────────────────────

class SchedulerApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("EAAS — Energy-Efficient CPU Scheduler Simulator")
        self.geometry("1280x820")
        self.minsize(900, 600)
        self.configure(bg=BG_COLOR)
        self._build_header()
        self._build_notebook()

    def _build_header(self):
        hdr = tk.Frame(self, bg=HEADER_BG, pady=12)
        hdr.pack(fill="x")
        tk.Label(hdr, text="⚡  Energy-Efficient CPU Scheduler Simulator  ⚡",
                 font=("Helvetica", 17, "bold"), bg=HEADER_BG, fg="white").pack()
        tk.Label(hdr, text="EAAS Project — B.Tech Operating Systems",
                 font=("Helvetica", 10), bg=HEADER_BG, fg="#A0C4E8").pack()

    def _build_notebook(self):
        style = ttk.Style()
        style.configure("TNotebook.Tab",
                        font=("Helvetica", 10, "bold"), padding=[14, 6])
        self.nb = ttk.Notebook(self)
        self.nb.pack(fill="both", expand=True, padx=10, pady=(6, 10))

        self.input_tab  = InputTab(self.nb, self)
        self.result_tab = ResultTab(self.nb)
        self.gantt_tab  = GanttTab(self.nb)
        self.energy_tab = EnergyTab(self.nb)

        self.nb.add(self.input_tab,  text="  ▶  Input & Run  ")
        self.nb.add(self.result_tab, text="  📊  Results  ")
        self.nb.add(self.gantt_tab,  text="  📅  Gantt Chart  ")
        self.nb.add(self.energy_tab, text="  🔋  Energy Comparison  ")


# ───────────────────────────────────────────────────────────────────────────
# TAB 1 — INPUT & RUN   (fixed column alignment via ttk.Treeview)
# ───────────────────────────────────────────────────────────────────────────

class InputTab(tk.Frame):

    SAMPLES = [(0,8,2),(1,4,1),(2,9,3),(3,5,2),(4,2,1)]

    def __init__(self, parent, app):
        super().__init__(parent, bg=BG_COLOR)
        self.app   = app
        self._data = []          # list of [arrival, burst, priority]
        self._build_settings()
        self._build_table()
        self._build_buttons()
        self._load_samples()

    # ── settings bar ────────────────────────────────────────────────────
    def _build_settings(self):
        sf = tk.LabelFrame(self, text="  Simulation Settings  ",
                           bg=BG_COLOR, font=("Helvetica", 10, "bold"),
                           fg=HEADER_BG, pady=8, padx=12)
        sf.pack(fill="x", padx=15, pady=(10, 5))

        # row 0 — controls
        tk.Label(sf, text="Processes:", bg=BG_COLOR,
                 font=("Helvetica", 10)).grid(row=0, column=0, sticky="w", padx=(0,4))
        self.num_var = tk.IntVar(value=5)
        tk.Spinbox(sf, from_=1, to=20, textvariable=self.num_var,
                   width=4, font=("Helvetica",10)).grid(row=0, column=1, padx=4)
        tk.Button(sf, text="Update Rows", command=self._update_rows,
                  bg=ACCENT, fg="white", font=("Helvetica",9,"bold"),
                  relief="flat", padx=8, pady=2,
                  cursor="hand2").grid(row=0, column=2, padx=10)

        tk.Label(sf, text="Algorithm:", bg=BG_COLOR,
                 font=("Helvetica",10)).grid(row=0, column=3, padx=(20,4), sticky="w")
        self.algo_var = tk.StringVar(value="Compare All 3")
        cb = ttk.Combobox(sf, textvariable=self.algo_var, width=22,
                          state="readonly", font=("Helvetica",10))
        cb["values"] = ["FCFS","Round Robin","EAAS (Proposed)","Compare All 3"]
        cb.grid(row=0, column=4, padx=4)

        tk.Label(sf, text="RR Quantum (ms):", bg=BG_COLOR,
                 font=("Helvetica",10)).grid(row=0, column=5, padx=(20,4), sticky="w")
        self.quantum_var = tk.IntVar(value=3)
        tk.Spinbox(sf, from_=1, to=30, textvariable=self.quantum_var,
                   width=4, font=("Helvetica",10)).grid(row=0, column=6, padx=4)

        tk.Label(sf, text="EAAS Short-Burst ≤:", bg=BG_COLOR,
                 font=("Helvetica",10)).grid(row=0, column=7, padx=(20,4), sticky="w")
        self.threshold_var = tk.IntVar(value=5)
        tk.Spinbox(sf, from_=1, to=50, textvariable=self.threshold_var,
                   width=4, font=("Helvetica",10)).grid(row=0, column=8, padx=4)

        # row 1 — hint
        tk.Label(sf, text="💡 Double-click any row to edit its values",
                 bg=BG_COLOR, font=("Helvetica",9,"italic"),
                 fg="#5D6D7E").grid(row=1, column=0, columnspan=9,
                                   sticky="w", pady=(6,0))

    # ── process table — ttk.Treeview for perfect column alignment ────────
    def _build_table(self):
        tf = tk.LabelFrame(self, text="  Process Input Table  ",
                           bg=BG_COLOR, font=("Helvetica",10,"bold"),
                           fg=HEADER_BG, padx=10, pady=8)
        tf.pack(fill="both", expand=True, padx=15, pady=4)

        # ── style ───────────────────────────────────────────────────────
        st = ttk.Style()
        st.configure("Input.Treeview",
                     font=("Helvetica",11), rowheight=34,
                     background=CARD_BG, fieldbackground=CARD_BG)
        st.configure("Input.Treeview.Heading",
                     font=("Helvetica",11,"bold"),
                     foreground=HEADER_BG, background="#D6E4F7",
                     relief="flat")
        st.map("Input.Treeview",
               background=[("selected","#AED6F1")])

        # ── columns ─────────────────────────────────────────────────────
        cols = ("pid","arrival","burst","priority")
        self.tree = ttk.Treeview(tf, columns=cols, show="headings",
                                 selectmode="browse",
                                 style="Input.Treeview")

        # FIXED widths — values always under correct header
        cfg = {
            "pid":      ("Process ID",        140, "center"),
            "arrival":  ("Arrival Time (ms)", 240, "center"),
            "burst":    ("Burst Time (ms)",   240, "center"),
            "priority": ("Priority",          160, "center"),
        }
        for cid,(hdr,w,anch) in cfg.items():
            self.tree.heading(cid, text=hdr)
            self.tree.column(cid, width=w, minwidth=80, anchor=anch, stretch=True)

        self.tree.tag_configure("odd",  background="#EBF5FB")
        self.tree.tag_configure("even", background=CARD_BG)

        vsb = ttk.Scrollbar(tf, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")

        self.tree.bind("<Double-1>", self._on_double_click)

    # ── run / reset buttons ─────────────────────────────────────────────
    def _build_buttons(self):
        bf = tk.Frame(self, bg=BG_COLOR)
        bf.pack(pady=12)
        tk.Button(bf, text="  ▶  RUN SIMULATION  ",
                  command=self._run,
                  bg=BTN_RUN, fg="white",
                  font=("Helvetica",13,"bold"),
                  relief="flat", padx=20, pady=10,
                  cursor="hand2").pack(side="left", padx=12)
        tk.Button(bf, text="  🔄  Reset Sample Data  ",
                  command=self._load_samples,
                  bg=BTN_RESET, fg="white",
                  font=("Helvetica",10),
                  relief="flat", padx=12, pady=10,
                  cursor="hand2").pack(side="left", padx=6)

    # ── data helpers ────────────────────────────────────────────────────
    def _load_samples(self):
        self.num_var.set(5)
        self._data = [[a,b,p] for a,b,p in self.SAMPLES]
        self._refresh_tree()

    def _update_rows(self):
        n = self.num_var.get()
        while len(self._data) < n:
            self._data.append([len(self._data), 5, 1])
        self._data = self._data[:n]
        self._refresh_tree()

    def _refresh_tree(self):
        self.tree.delete(*self.tree.get_children())
        for i,(arr,bst,pri) in enumerate(self._data):
            tag = "odd" if i%2 else "even"
            self.tree.insert("","end", iid=str(i),
                             values=(f"P{i+1}", arr, bst, pri),
                             tags=(tag,))

    # ── double-click popup editor ────────────────────────────────────────
    def _on_double_click(self, event):
        item = self.tree.identify_row(event.y)
        if not item:
            return
        idx = int(item)
        arr, bst, pri = self._data[idx]

        dlg = tk.Toplevel(self)
        dlg.title(f"Edit P{idx+1}")
        dlg.geometry("340x210")
        dlg.resizable(False, False)
        dlg.configure(bg=BG_COLOR)
        dlg.grab_set()

        labels = ["Arrival Time (ms):", "Burst Time (ms):", "Priority:"]
        vals   = [str(arr), str(bst), str(pri)]
        entries = []
        for r,(lbl,val) in enumerate(zip(labels, vals)):
            tk.Label(dlg, text=lbl, bg=BG_COLOR,
                     font=("Helvetica",10)).grid(row=r, column=0,
                                                 padx=20, pady=10, sticky="w")
            e = tk.Entry(dlg, font=("Helvetica",11), width=12, justify="center")
            e.insert(0, val)
            e.grid(row=r, column=1, padx=10)
            entries.append(e)

        def _save():
            try:
                na = int(entries[0].get())
                nb = int(entries[1].get())
                np = int(entries[2].get())
                if nb <= 0: raise ValueError("Burst must be > 0")
                if na < 0:  raise ValueError("Arrival must be ≥ 0")
                self._data[idx] = [na, nb, np]
                self._refresh_tree()
                dlg.destroy()
            except ValueError as err:
                messagebox.showerror("Invalid Input", str(err), parent=dlg)

        tk.Button(dlg, text="  Save  ", command=_save,
                  bg=BTN_RUN, fg="white", font=("Helvetica",10,"bold"),
                  relief="flat", padx=16, pady=6).grid(
            row=3, column=0, columnspan=2, pady=10)

    # ── run ─────────────────────────────────────────────────────────────
    def _run(self):
        if not self._data:
            messagebox.showwarning("No Data","Add at least one process.")
            return
        procs = [Process(pid=i+1, arrival=a, burst=b, priority=p)
                 for i,(a,b,p) in enumerate(self._data)]
        algo      = self.algo_var.get()
        quantum   = self.quantum_var.get()
        threshold = self.threshold_var.get()

        if algo == "FCFS":
            results = [FCFSScheduler().run(procs)]
        elif algo == "Round Robin":
            results = [RoundRobinScheduler(quantum=quantum).run(procs)]
        elif algo == "EAAS (Proposed)":
            results = [EAASScheduler(short_burst_threshold=threshold).run(procs)]
        else:
            results = [
                FCFSScheduler().run(procs),
                RoundRobinScheduler(quantum=quantum).run(procs),
                EAASScheduler(short_burst_threshold=threshold).run(procs),
            ]

        self.app.result_tab.display(results)
        self.app.gantt_tab.display(results)
        self.app.energy_tab.display(results)
        self.app.nb.select(1)


# ───────────────────────────────────────────────────────────────────────────
# TAB 2 — RESULTS TABLE
# ───────────────────────────────────────────────────────────────────────────

class ResultTab(tk.Frame):

    def __init__(self, parent):
        super().__init__(parent, bg=BG_COLOR)
        tk.Label(self, text="Run a simulation to see results here.",
                 bg=BG_COLOR, font=("Helvetica",11), fg="#7F8C8D").pack(pady=40)

    def display(self, results):
        for w in self.winfo_children():
            w.destroy()

        outer = tk.Frame(self, bg=BG_COLOR)
        outer.pack(fill="both", expand=True)
        vsb = ttk.Scrollbar(outer, orient="vertical")
        vsb.pack(side="right", fill="y")
        cv  = tk.Canvas(outer, bg=BG_COLOR,
                        yscrollcommand=vsb.set, highlightthickness=0)
        cv.pack(fill="both", expand=True)
        vsb.config(command=cv.yview)
        inner = tk.Frame(cv, bg=BG_COLOR)
        win = cv.create_window((0,0), window=inner, anchor="nw")
        inner.bind("<Configure>",
                   lambda e: cv.configure(scrollregion=cv.bbox("all")))
        cv.bind("<Configure>",
                lambda e: cv.itemconfig(win, width=e.width))

        for r in results:
            self._draw_block(inner, r)

    def _draw_block(self, parent, result):
        card = tk.LabelFrame(parent, text=f"  {result.algorithm}  ",
                             bg=CARD_BG, fg=HEADER_BG,
                             font=("Helvetica",11,"bold"),
                             relief="groove", padx=10, pady=8)
        card.pack(fill="x", padx=15, pady=8)

        cols = ("pid","arrival","burst","start","finish",
                "wait","tat","energy","freq")
        hdrs = ("PID","Arrival","Burst","Start","Finish",
                "Wait (ms)","TAT (ms)","Energy","Freq")
        wids = (60,75,75,75,75,80,80,80,60)

        st = ttk.Style()
        st.configure("Res.Treeview",
                     font=("Helvetica",10), rowheight=28,
                     background=CARD_BG, fieldbackground=CARD_BG)
        st.configure("Res.Treeview.Heading",
                     font=("Helvetica",10,"bold"),
                     foreground=HEADER_BG, background="#D6E4F7")

        tree = ttk.Treeview(card, columns=cols, show="headings",
                            height=min(len(result.processes)+1, 10),
                            style="Res.Treeview")
        for col,hdr,w in zip(cols,hdrs,wids):
            tree.heading(col, text=hdr)
            tree.column(col, width=w, anchor="center", minwidth=50)

        tree.tag_configure("avg", background="#D5F5E3",
                           font=("Helvetica",10,"bold"))
        tree.tag_configure("odd",  background="#EBF5FB")
        tree.tag_configure("even", background=CARD_BG)

        freq_map = {g.pid: g.freq_level for g in result.gantt if g.pid >= 0}
        for i,p in enumerate(result.processes):
            tag = "odd" if i%2 else "even"
            tree.insert("","end", tags=(tag,), values=(
                f"P{p.pid}", p.arrival, p.burst,
                p.start_time, p.finish_time,
                p.waiting_time, p.turnaround_time,
                f"{p.energy_consumed:.2f}",
                f"{freq_map.get(p.pid,1.0):.2f}",
            ))
        tree.insert("","end", tags=("avg",), values=(
            "AVG","","","","",
            f"{result.avg_waiting:.2f}",
            f"{result.avg_turnaround:.2f}",
            f"{result.total_energy:.2f}","",
        ))

        hsb = ttk.Scrollbar(card, orient="horizontal", command=tree.xview)
        tree.configure(xscrollcommand=hsb.set)
        tree.pack(fill="x")
        hsb.pack(fill="x")

        tk.Label(card,
                 text=(f"CPU Utilisation: {result.cpu_utilisation:.1f}%   │   "
                       f"Avg Wait: {result.avg_waiting:.2f} ms   │   "
                       f"Avg TAT: {result.avg_turnaround:.2f} ms   │   "
                       f"Total Energy: {result.total_energy:.2f} units"),
                 bg=CARD_BG, font=("Helvetica",9,"italic"),
                 fg="#2C3E50").pack(pady=(4,2))


# ───────────────────────────────────────────────────────────────────────────
# TAB 3 — GANTT CHART
# ───────────────────────────────────────────────────────────────────────────

class GanttTab(tk.Frame):

    def __init__(self, parent):
        super().__init__(parent, bg=BG_COLOR)
        tk.Label(self, text="Run a simulation to see the Gantt chart.",
                 bg=BG_COLOR, font=("Helvetica",11), fg="#7F8C8D").pack(pady=40)

    def display(self, results):
        for w in self.winfo_children():
            w.destroy()

        vsb = ttk.Scrollbar(self, orient="vertical")
        hsb = ttk.Scrollbar(self, orient="horizontal")
        vsb.pack(side="right", fill="y")
        hsb.pack(side="bottom", fill="x")
        cv = tk.Canvas(self, bg="white",
                       yscrollcommand=vsb.set, xscrollcommand=hsb.set,
                       highlightthickness=0)
        cv.pack(fill="both", expand=True)
        vsb.config(command=cv.yview)
        hsb.config(command=cv.xview)

        ROW_H   = 52
        LABEL_W = 230
        SCALE   = 32
        GAP     = 30
        y       = 16

        pid_colors = {}
        color_idx  = 0
        max_time   = max((g.end for r in results for g in r.gantt), default=10)

        for result in results:
            # algorithm label box
            cv.create_rectangle(0, y-2, LABEL_W-10, y+ROW_H+2,
                                fill="#E8F0FE", outline="#AEC6CF")
            cv.create_text(8, y+ROW_H//2,
                           text=result.algorithm, anchor="w",
                           font=("Helvetica",9,"bold"), fill=HEADER_BG,
                           width=LABEL_W-18)

            # faint vertical time guides
            step = max(1, max_time//20)
            for t in range(0, max_time+1, step):
                tx = LABEL_W + t*SCALE
                cv.create_line(tx, y-2, tx, y+ROW_H+2,
                               fill="#E8E8E8", dash=(2,4))

            # bars
            for g in result.gantt:
                x1 = LABEL_W + g.start*SCALE
                x2 = LABEL_W + g.end*SCALE
                y1, y2 = y+4, y+ROW_H-4

                if g.pid < 0:
                    fill, tc, lbl = IDLE_COLOR, "#555", "IDLE"
                else:
                    if g.pid not in pid_colors:
                        pid_colors[g.pid] = PALETTE[color_idx%len(PALETTE)]
                        color_idx += 1
                    fill, tc, lbl = pid_colors[g.pid], "white", f"P{g.pid}"

                cv.create_rectangle(x1,y1,x2,y2, fill=fill,
                                    outline="white", width=2)
                bw   = x2-x1
                midx = (x1+x2)//2
                midy = (y1+y2)//2
                if bw >= 22:
                    cv.create_text(midx, midy-(6 if g.pid>=0 and bw>42 else 0),
                                   text=lbl, font=("Helvetica",9,"bold"),
                                   fill=tc)
                    if g.pid>=0 and g.freq_level<1.0 and bw>42:
                        cv.create_text(midx, midy+10,
                                       text=f"f={g.freq_level:.2f}",
                                       font=("Helvetica",7), fill="white")
                # time tick
                cv.create_text(x1, y2+9, text=str(g.start),
                               font=("Helvetica",7), fill="#444")

            if result.gantt:
                last = result.gantt[-1]
                cv.create_text(LABEL_W+last.end*SCALE, y+ROW_H+9,
                               text=str(last.end),
                               font=("Helvetica",7), fill="#444")
            y += ROW_H+GAP

        # legend
        y += 10
        cv.create_text(8, y, text="Legend:", anchor="w",
                       font=("Helvetica",9,"bold"), fill=HEADER_BG)
        lx = 72
        for pid,clr in sorted(pid_colors.items()):
            cv.create_rectangle(lx,y-8,lx+22,y+8, fill=clr, outline="white")
            cv.create_text(lx+28, y, text=f"P{pid}", anchor="w",
                           font=("Helvetica",9), fill=HEADER_BG)
            lx += 60
        cv.create_rectangle(lx,y-8,lx+22,y+8, fill=IDLE_COLOR, outline="white")
        cv.create_text(lx+28, y, text="IDLE", anchor="w",
                       font=("Helvetica",9), fill="#555")

        total_w = LABEL_W + max_time*SCALE + 60
        cv.configure(scrollregion=(0, 0, total_w, y+30))


# ───────────────────────────────────────────────────────────────────────────
# TAB 4 — ENERGY COMPARISON  (bar chart drawn after layout is settled)
# ───────────────────────────────────────────────────────────────────────────

class EnergyTab(tk.Frame):

    def __init__(self, parent):
        super().__init__(parent, bg=BG_COLOR)
        self._results    = []
        self._bar_canvas = None
        tk.Label(self, text="Run a simulation to see energy comparison.",
                 bg=BG_COLOR, font=("Helvetica",11), fg="#7F8C8D").pack(pady=40)

    # ── display ─────────────────────────────────────────────────────────
    def display(self, results):
        self._results = results
        for w in self.winfo_children():
            w.destroy()

        outer = tk.Frame(self, bg=BG_COLOR)
        outer.pack(fill="both", expand=True, padx=18, pady=12)

        # bar chart card
        bar_card = tk.LabelFrame(
            outer,
            text="  Total Energy Consumption  (lower = better)  ",
            bg=CARD_BG, fg=HEADER_BG,
            font=("Helvetica",10,"bold"),
            relief="groove", pady=10)
        bar_card.pack(fill="both", expand=True, pady=(0,12))

        self._bar_canvas = tk.Canvas(
            bar_card, bg="white", height=300,
            highlightthickness=1, highlightbackground=BORDER_CLR)
        self._bar_canvas.pack(fill="both", expand=True, padx=10, pady=8)

        # ── KEY FIX: schedule draw AFTER widget is mapped & sized ───────
        self._bar_canvas.after(80, self._draw_bar_chart)

        # summary table card
        tbl_card = tk.LabelFrame(
            outer,
            text="  Performance Metrics Summary  ",
            bg=CARD_BG, fg=HEADER_BG,
            font=("Helvetica",10,"bold"),
            relief="groove", pady=8)
        tbl_card.pack(fill="x")
        self._draw_summary_table(tbl_card)

    # ── bar chart ────────────────────────────────────────────────────────
    def _draw_bar_chart(self):
        canvas  = self._bar_canvas
        results = self._results
        if canvas is None or not results:
            return

        canvas.delete("all")
        canvas.update_idletasks()

        W = canvas.winfo_width()
        H = canvas.winfo_height()

        # If the canvas still reports tiny size, wait and retry
        if W < 100 or H < 80:
            canvas.after(80, self._draw_bar_chart)
            return

        PAD_L = 75
        PAD_R = 30
        PAD_T = 45
        PAD_B = 75    # room for algorithm names below bars

        cw = W - PAD_L - PAD_R   # chart area width
        ch = H - PAD_T - PAD_B   # chart area height

        energies = [r.total_energy for r in results]
        max_e    = max(energies) if max(energies) > 0 else 1
        n        = len(results)

        # Spread bars evenly across full chart width
        # bar_w = 45% of each slot; gap fills the rest
        slot_w = cw / n
        bar_w  = max(40, int(slot_w * 0.55))

        # ── Y-axis grid & labels ─────────────────────────────────────────
        STEPS = 5
        for s in range(STEPS+1):
            frac = s / STEPS
            val  = max_e * frac
            gy   = PAD_T + ch * (1 - frac)
            # grid line
            canvas.create_line(PAD_L, gy, W-PAD_R, gy,
                               fill="#EAECEE", dash=(4,4), width=1)
            # y-tick
            canvas.create_text(PAD_L-6, gy, text=f"{val:.1f}",
                               anchor="e", font=("Helvetica",8), fill="#555")

        # ── axes ─────────────────────────────────────────────────────────
        canvas.create_line(PAD_L, PAD_T, PAD_L, H-PAD_B,
                           fill="#444", width=2)
        canvas.create_line(PAD_L, H-PAD_B, W-PAD_R, H-PAD_B,
                           fill="#444", width=2)

        # Y-axis title (rotated text)
        canvas.create_text(16, PAD_T + ch//2,
                           text="Energy (units)",
                           font=("Helvetica",9,"bold"),
                           fill=HEADER_BG, angle=90)

        base_e = energies[0] if energies[0] > 0 else 1

        # ── draw each bar ────────────────────────────────────────────────
        for i, result in enumerate(results):
            e     = result.total_energy
            frac  = e / max_e
            bh    = frac * ch

            # Centre bar inside its slot
            slot_x = PAD_L + i * slot_w
            mid_x  = slot_x + slot_w / 2
            x1 = mid_x - bar_w / 2
            x2 = mid_x + bar_w / 2
            y2 = H - PAD_B
            y1 = y2 - bh

            color = PALETTE[i % len(PALETTE)]
            light = _lighten(color, 0.35)

            # drop shadow
            canvas.create_rectangle(x1+4, y1+4, x2+4, y2+4,
                                    fill="#CCCCCC", outline="")
            # main bar
            canvas.create_rectangle(x1, y1, x2, y2,
                                    fill=color, outline="white", width=2)
            # highlight stripe
            sh = min(bh*0.2, 16)
            canvas.create_rectangle(x1+3, y1+3, x2-3, y1+sh,
                                    fill=light, outline="")

            # energy value label on top of bar
            canvas.create_text(mid_x, y1-12,
                               text=f"{e:.2f}",
                               font=("Helvetica",10,"bold"),
                               fill=HEADER_BG)

            # saving % above value
            if i > 0:
                saving = (base_e - e) / base_e * 100
                clr    = "#1E8449" if saving >= 0 else "#C0392B"
                arrow  = "▼" if saving >= 0 else "▲"
                canvas.create_text(mid_x, y1-28,
                                   text=f"{arrow}{abs(saving):.1f}%",
                                   font=("Helvetica",10,"bold"),
                                   fill=clr)

            # algorithm name below bar
            short = result.algorithm.split("(")[0].strip()
            canvas.create_text(mid_x, y2+12,
                               text=short,
                               font=("Helvetica",9,"bold"),
                               fill=HEADER_BG,
                               width=int(slot_w)-4,
                               justify="center",
                               anchor="n")

            # coloured dot
            canvas.create_oval(mid_x-6, y2+58, mid_x+6, y2+70,
                               fill=color, outline="")

    # ── summary table ────────────────────────────────────────────────────
    def _draw_summary_table(self, parent):
        results = self._results
        if not results:
            return

        st = ttk.Style()
        st.configure("Enrg.Treeview",
                     font=("Helvetica",10), rowheight=30,
                     background=CARD_BG, fieldbackground=CARD_BG)
        st.configure("Enrg.Treeview.Heading",
                     font=("Helvetica",10,"bold"),
                     foreground=HEADER_BG, background="#D6E4F7")

        cols = ("algo","wait","tat","energy","util","saving")
        hdrs = ("Algorithm","Avg Wait (ms)","Avg TAT (ms)",
                "Total Energy","CPU Util (%)","Energy Saving")
        wids = (310,120,120,120,110,120)

        tree = ttk.Treeview(parent, columns=cols, show="headings",
                            height=len(results), style="Enrg.Treeview")
        for col,hdr,w in zip(cols,hdrs,wids):
            tree.heading(col, text=hdr)
            tree.column(col, width=w, anchor="center", minwidth=80)

        tree.tag_configure("best", background="#D5F5E3",
                           font=("Helvetica",10,"bold"))
        tree.tag_configure("odd",  background="#EBF5FB")
        tree.tag_configure("even", background=CARD_BG)

        base_e   = results[0].total_energy if results[0].total_energy>0 else 1
        best_idx = min(range(len(results)),
                       key=lambda i: results[i].total_energy)

        for i,r in enumerate(results):
            saving = (base_e - r.total_energy) / base_e * 100
            tag    = "best" if i==best_idx else ("odd" if i%2 else "even")
            tree.insert("","end", tags=(tag,), values=(
                r.algorithm,
                f"{r.avg_waiting:.2f}",
                f"{r.avg_turnaround:.2f}",
                f"{r.total_energy:.2f}",
                f"{r.cpu_utilisation:.1f}",
                f"{saving:.1f}%",
            ))

        tree.pack(fill="x", padx=10, pady=5)
        tk.Label(parent,
                 text=("★ Green row = lowest energy   |   "
                       "Saving % relative to FCFS (first algorithm)"),
                 bg=CARD_BG, fg="#5D6D7E",
                 font=("Helvetica",8,"italic")).pack(pady=(0,6))


# ───────────────────────────────────────────────────────────────────────────
# COLOUR UTILITY
# ───────────────────────────────────────────────────────────────────────────

def _lighten(hex_color: str, factor: float = 0.35) -> str:
    """Return a lighter shade of a hex colour string."""
    h = hex_color.lstrip("#")
    r,g,b = (int(h[i:i+2],16) for i in (0,2,4))
    r = min(255, int(r + (255-r)*factor))
    g = min(255, int(g + (255-g)*factor))
    b = min(255, int(b + (255-b)*factor))
    return f"#{r:02x}{g:02x}{b:02x}"


# ───────────────────────────────────────────────────────────────────────────
# ENTRY POINT
# ───────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    app = SchedulerApp()
    app.mainloop()
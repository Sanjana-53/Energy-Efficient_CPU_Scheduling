"""
=============================================================================
  Energy-Aware Adaptive Scheduling (EAAS) - CPU Scheduler Simulator
  B.Tech Final Year Project | Operating Systems
=============================================================================
  Author : [Your Name]
  Purpose: Simulate FCFS, Round Robin, and EAAS scheduling algorithms
           with energy consumption modelling for mobile/embedded systems.
=============================================================================
"""

import math
from dataclasses import dataclass, field
from typing import List, Tuple


# ---------------------------------------------------------------------------
# DATA MODEL
# ---------------------------------------------------------------------------

@dataclass
class Process:
    """Represents a single process in the scheduling simulation."""
    pid: int            # Unique process ID
    arrival: int        # Arrival time (ms)
    burst: int          # CPU burst time needed (ms)
    priority: int = 1   # Lower number = higher priority (default = 1)

    # --- filled in by the scheduler after simulation ---
    start_time: int = 0
    finish_time: int = 0
    waiting_time: int = 0
    turnaround_time: int = 0
    energy_consumed: float = 0.0


@dataclass
class GanttEntry:
    """One time-slot in the Gantt chart."""
    pid: int        # -1 means CPU is IDLE
    start: int
    end: int
    freq_level: float = 1.0   # DVFS frequency level (0.5 = half speed, 1.0 = full)


# ---------------------------------------------------------------------------
# ENERGY MODEL
# ---------------------------------------------------------------------------

class EnergyModel:
    """
    Simple energy model inspired by DVFS research:

        P_active  = P_base × f²          (dynamic power ∝ frequency²)
        P_idle    = P_base × P_IDLE_RATIO (leakage / static power)
        E         = P × Δt

    where f is the normalised frequency [0.5 … 1.0].
    """
    P_BASE       = 1.0    # Baseline power at full frequency (Watts, normalised)
    P_IDLE_RATIO = 0.1    # Idle power is 10 % of full active power

    @classmethod
    def active_energy(cls, duration: int, freq: float) -> float:
        """Energy consumed while CPU is actively running a process."""
        power = cls.P_BASE * (freq ** 2)
        return power * duration

    @classmethod
    def idle_energy(cls, duration: int) -> float:
        """Energy consumed while CPU is idle."""
        power = cls.P_BASE * cls.P_IDLE_RATIO
        return power * duration


# ---------------------------------------------------------------------------
# HELPER UTILITIES
# ---------------------------------------------------------------------------

def _make_gantt_text(entries: List[GanttEntry]) -> str:
    """Build a simple text-based Gantt chart string."""
    bar = ""
    time_line = ""
    for e in entries:
        label = f"P{e.pid}" if e.pid >= 0 else "IDLE"
        width = max(e.end - e.start, len(label) + 2)
        bar += f"|{label:^{width}}"
        time_line += f"{e.start:<{width + 1}}"
    bar += "|"
    time_line += str(entries[-1].end)
    return bar + "\n" + time_line


def _clone_processes(processes: List[Process]) -> List[Process]:
    """Return deep copies so the originals are not mutated."""
    return [Process(p.pid, p.arrival, p.burst, p.priority) for p in processes]


# ---------------------------------------------------------------------------
# RESULT CONTAINER
# ---------------------------------------------------------------------------

@dataclass
class SimResult:
    """All output produced by one scheduler run."""
    algorithm: str
    processes: List[Process]
    gantt: List[GanttEntry]
    total_energy: float
    cpu_utilisation: float   # 0-100 %
    gantt_text: str = ""

    # Aggregate metrics (computed after init)
    avg_waiting: float = 0.0
    avg_turnaround: float = 0.0

    def __post_init__(self):
        n = len(self.processes)
        if n:
            self.avg_waiting    = sum(p.waiting_time    for p in self.processes) / n
            self.avg_turnaround = sum(p.turnaround_time for p in self.processes) / n
        self.gantt_text = _make_gantt_text(self.gantt)


# ---------------------------------------------------------------------------
# ALGORITHM 1: FCFS (First-Come, First-Served) — Baseline
# ---------------------------------------------------------------------------

class FCFSScheduler:
    """
    Non-preemptive FCFS scheduler.
    CPU always runs at FULL frequency → highest energy consumption.
    """

    def run(self, processes: List[Process]) -> SimResult:
        procs = _clone_processes(processes)
        procs.sort(key=lambda p: (p.arrival, p.pid))

        gantt: List[GanttEntry] = []
        time = 0
        total_energy = 0.0
        busy_time = 0

        for p in procs:
            # Insert IDLE slot if CPU is free before process arrives
            if time < p.arrival:
                idle_dur = p.arrival - time
                gantt.append(GanttEntry(pid=-1, start=time, end=p.arrival, freq_level=0.0))
                total_energy += EnergyModel.idle_energy(idle_dur)
                time = p.arrival

            p.start_time      = time
            p.finish_time     = time + p.burst
            p.waiting_time    = p.start_time - p.arrival
            p.turnaround_time = p.finish_time - p.arrival
            p.energy_consumed = EnergyModel.active_energy(p.burst, freq=1.0)

            gantt.append(GanttEntry(pid=p.pid, start=time, end=p.finish_time, freq_level=1.0))
            total_energy += p.energy_consumed
            busy_time    += p.burst
            time          = p.finish_time

        total_time    = time if time > 0 else 1
        cpu_util      = (busy_time / total_time) * 100

        return SimResult(
            algorithm="FCFS",
            processes=procs,
            gantt=gantt,
            total_energy=total_energy,
            cpu_utilisation=cpu_util,
        )


# ---------------------------------------------------------------------------
# ALGORITHM 2: Round Robin (RR) — Baseline
# ---------------------------------------------------------------------------

class RoundRobinScheduler:
    """
    Preemptive Round Robin with configurable time quantum.
    CPU still runs at FULL frequency — no energy awareness.
    """

    def __init__(self, quantum: int = 2):
        self.quantum = quantum

    def run(self, processes: List[Process]) -> SimResult:
        procs   = _clone_processes(processes)
        n       = len(procs)
        remaining = {p.pid: p.burst for p in procs}
        started   = {p.pid: False    for p in procs}

        gantt: List[GanttEntry] = []
        queue: List[Process] = []
        time  = 0
        total_energy  = 0.0
        busy_time     = 0
        finished      = 0
        proc_map      = {p.pid: p for p in procs}
        added_to_queue = set()

        # Add processes that arrive at time 0
        for p in sorted(procs, key=lambda x: x.arrival):
            if p.arrival == 0:
                queue.append(p)
                added_to_queue.add(p.pid)

        while finished < n:
            if not queue:
                # CPU is idle — advance time to next arrival
                future = [p for p in procs if p.pid not in added_to_queue]
                if not future:
                    break
                next_arrival = min(p.arrival for p in future)
                idle_dur = next_arrival - time
                gantt.append(GanttEntry(pid=-1, start=time, end=next_arrival, freq_level=0.0))
                total_energy += EnergyModel.idle_energy(idle_dur)
                time = next_arrival
                for p in procs:
                    if p.arrival <= time and p.pid not in added_to_queue:
                        queue.append(p)
                        added_to_queue.add(p.pid)
                continue

            current = queue.pop(0)
            pid     = current.pid
            run_for = min(self.quantum, remaining[pid])

            if not started[pid]:
                proc_map[pid].start_time = time
                started[pid] = True

            gantt.append(GanttEntry(pid=pid, start=time, end=time + run_for, freq_level=1.0))
            energy = EnergyModel.active_energy(run_for, freq=1.0)
            proc_map[pid].energy_consumed += energy
            total_energy += energy
            busy_time    += run_for
            time         += run_for
            remaining[pid] -= run_for

            # Admit newly-arrived processes
            for p in sorted(procs, key=lambda x: x.arrival):
                if p.arrival <= time and p.pid not in added_to_queue:
                    queue.append(p)
                    added_to_queue.add(p.pid)

            if remaining[pid] == 0:
                proc_map[pid].finish_time     = time
                proc_map[pid].waiting_time    = time - proc_map[pid].arrival - proc_map[pid].burst
                proc_map[pid].turnaround_time = time - proc_map[pid].arrival
                finished += 1
            else:
                queue.append(current)  # re-enqueue

        total_time = time if time > 0 else 1
        cpu_util   = (busy_time / total_time) * 100

        return SimResult(
            algorithm=f"Round Robin (Q={self.quantum})",
            processes=procs,
            gantt=gantt,
            total_energy=total_energy,
            cpu_utilisation=cpu_util,
        )


# ---------------------------------------------------------------------------
# ALGORITHM 3: EAAS — Energy-Aware Adaptive Scheduling (PROPOSED)
# ---------------------------------------------------------------------------

class EAASScheduler:
    """
    Energy-Aware Adaptive Scheduling (EAAS)
    ========================================
    Core ideas:
      1. SHORT-BURST FIRST  — processes with burst ≤ threshold run first
         (minimises waiting time AND reduces high-frequency runtime).
      2. DVFS               — frequency is scaled to burst workload:
              freq = clamp(0.5 + 0.5 × (burst / max_burst), 0.5, 1.0)
         Lighter tasks run at reduced voltage/frequency → quadratic energy savings.
      3. IDLE SLEEP         — when queue is empty, CPU enters deep-sleep (10 % power).
      4. LOAD BATCHING      — if multiple processes arrive close together,
         they are sorted by burst before dispatch (SJF within window).

    Parameters
    ----------
    short_burst_threshold : int
        Burst time (ms) below which a process is classified as "short".
        Short processes are dispatched before long ones.
    """

    def __init__(self, short_burst_threshold: int = 5):
        self.threshold = short_burst_threshold

    # ------------------------------------------------------------------ #
    def _compute_freq(self, burst: int, max_burst: int) -> float:
        """DVFS: scale frequency 0.5 – 1.0 based on relative burst length."""
        if max_burst == 0:
            return 1.0
        ratio = burst / max_burst
        freq  = 0.5 + 0.5 * ratio          # linearly scale in [0.5, 1.0]
        return round(min(max(freq, 0.5), 1.0), 3)

    # ------------------------------------------------------------------ #
    def run(self, processes: List[Process]) -> SimResult:
        procs     = _clone_processes(processes)
        n         = len(procs)
        max_burst = max(p.burst for p in procs) if procs else 1

        remaining   = {p.pid: p.burst for p in procs}
        proc_map    = {p.pid: p        for p in procs}

        gantt: List[GanttEntry] = []
        time          = 0
        total_energy  = 0.0
        busy_time     = 0
        finished      = set()

        # Pending pool — all processes not yet finished
        pending = sorted(procs, key=lambda p: p.arrival)

        while len(finished) < n:
            # ── collect all processes that have arrived ──────────────────
            available = [p for p in pending
                         if p.arrival <= time and p.pid not in finished]

            if not available:
                # CPU is idle — find next arrival
                future = [p for p in pending if p.pid not in finished]
                if not future:
                    break
                next_t   = min(p.arrival for p in future)
                idle_dur = next_t - time
                gantt.append(GanttEntry(pid=-1, start=time, end=next_t, freq_level=0.0))
                total_energy += EnergyModel.idle_energy(idle_dur)
                time = next_t
                continue

            # ── EAAS dispatch policy ─────────────────────────────────────
            # Separate short and long bursts
            short_procs = [p for p in available if remaining[p.pid] <= self.threshold]
            long_procs  = [p for p in available if remaining[p.pid] >  self.threshold]

            # Within each group, pick the one with the smallest remaining burst (SJF-like)
            if short_procs:
                current = min(short_procs, key=lambda p: (remaining[p.pid], p.arrival))
            else:
                current = min(long_procs,  key=lambda p: (remaining[p.pid], p.arrival))

            pid        = current.pid
            burst_left = remaining[pid]
            freq       = self._compute_freq(burst_left, max_burst)

            # Record start time on first execution
            if proc_map[pid].start_time == 0 and time >= proc_map[pid].arrival:
                proc_map[pid].start_time = time

            # Run the entire remaining burst (non-preemptive within EAAS)
            gantt.append(GanttEntry(pid=pid, start=time, end=time + burst_left, freq_level=freq))
            energy = EnergyModel.active_energy(burst_left, freq=freq)
            proc_map[pid].energy_consumed  = energy
            total_energy                  += energy
            busy_time                     += burst_left
            time                          += burst_left
            remaining[pid]                 = 0

            proc_map[pid].finish_time      = time
            proc_map[pid].waiting_time     = time - proc_map[pid].arrival - proc_map[pid].burst
            proc_map[pid].turnaround_time  = time - proc_map[pid].arrival
            finished.add(pid)

        total_time = time if time > 0 else 1
        cpu_util   = (busy_time / total_time) * 100

        return SimResult(
            algorithm="EAAS (Energy-Aware Adaptive Scheduling)",
            processes=procs,
            gantt=gantt,
            total_energy=total_energy,
            cpu_utilisation=cpu_util,
        )


# ---------------------------------------------------------------------------
# PRETTY PRINTER
# ---------------------------------------------------------------------------

def print_result(result: SimResult) -> None:
    """Print a formatted summary of a scheduling simulation result."""
    print(f"\n{'='*65}")
    print(f"  Algorithm : {result.algorithm}")
    print(f"{'='*65}")

    # Per-process table
    header = f"{'PID':>4} {'Arrive':>7} {'Burst':>6} {'Start':>6} {'Finish':>7} " \
             f"{'Wait':>5} {'TAT':>5} {'Energy':>8}"
    print(header)
    print("-" * 65)
    for p in result.processes:
        print(f"{p.pid:>4} {p.arrival:>7} {p.burst:>6} {p.start_time:>6} "
              f"{p.finish_time:>7} {p.waiting_time:>5} {p.turnaround_time:>5} "
              f"{p.energy_consumed:>8.2f}")

    print("-" * 65)
    print(f"  Avg Waiting Time    : {result.avg_waiting:.2f} ms")
    print(f"  Avg Turnaround Time : {result.avg_turnaround:.2f} ms")
    print(f"  Total Energy        : {result.total_energy:.2f} units")
    print(f"  CPU Utilisation     : {result.cpu_utilisation:.1f} %")
    print(f"\n  Gantt Chart:")
    print(f"  {result.gantt_text}")


# ---------------------------------------------------------------------------
# DEMO — run this file directly to see sample output
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    sample_processes = [
        Process(pid=1, arrival=0,  burst=8,  priority=2),
        Process(pid=2, arrival=1,  burst=4,  priority=1),
        Process(pid=3, arrival=2,  burst=9,  priority=3),
        Process(pid=4, arrival=3,  burst=5,  priority=2),
        Process(pid=5, arrival=4,  burst=2,  priority=1),
    ]

    print("\n" + "="*65)
    print("  ENERGY-EFFICIENT CPU SCHEDULING SIMULATOR")
    print("  EAAS Project — Sample Run")
    print("="*65)

    fcfs_result = FCFSScheduler().run(sample_processes)
    rr_result   = RoundRobinScheduler(quantum=3).run(sample_processes)
    eaas_result = EAASScheduler(short_burst_threshold=5).run(sample_processes)

    for res in [fcfs_result, rr_result, eaas_result]:
        print_result(res)

    # Energy comparison summary
    print(f"\n{'='*65}")
    print("  ENERGY COMPARISON SUMMARY")
    print(f"{'='*65}")
    print(f"  {'Algorithm':<40} {'Energy':>10}  {'Saving vs FCFS':>14}")
    print(f"  {'-'*40} {'-'*10}  {'-'*14}")
    base = fcfs_result.total_energy
    for res in [fcfs_result, rr_result, eaas_result]:
        saving = ((base - res.total_energy) / base) * 100
        print(f"  {res.algorithm:<40} {res.total_energy:>10.2f}  {saving:>13.1f}%")
    print()
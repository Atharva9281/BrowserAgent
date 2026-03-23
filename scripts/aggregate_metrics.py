#!/usr/bin/env python3
"""
Aggregate basic metrics from recorded agent runs in dataset/.

Metrics reported (best-effort, skips if data missing):
- Total runs and status breakdown
- Success count and percentage
- Average/median steps for successful runs
- Average/median duration (seconds) for successful runs when timestamps are present
- Action frequency across recorded steps
"""

import json
import statistics
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path


def load_runs(dataset_dir: Path):
    """Load run metadata and step files from dataset directory."""
    runs = []
    for run_dir in dataset_dir.iterdir():
        if not run_dir.is_dir():
            continue
        meta_path = run_dir / "metadata.json"
        if not meta_path.exists():
            continue
        try:
            meta = json.loads(meta_path.read_text())
        except Exception as exc:  # pragma: no cover - diagnostic only
            print(f"⚠️  Skipping {run_dir.name}: bad metadata.json ({exc})")
            continue

        # Load step files if present
        step_files = sorted(run_dir.glob("step_*.json"))
        steps = []
        for step_file in step_files:
            try:
                steps.append(json.loads(step_file.read_text()))
            except Exception as exc:  # pragma: no cover - diagnostic only
                print(f"⚠️  Skipping step file {step_file.name}: {exc}")
        runs.append(
            {
                "dir": run_dir,
                "meta": meta,
                "steps": steps,
            }
        )
    return runs


def summarize(runs):
    status_counter = Counter(run["meta"].get("status", "unknown") for run in runs)
    successes = [run for run in runs if run["meta"].get("status") == "success"]

    # Steps stats
    step_counts = [
        len(run["steps"])
        for run in successes
        if run["steps"]
    ]

    # Duration stats (needs timestamps on steps)
    durations = []
    for run in successes:
        if len(run["steps"]) < 2:
            continue
        try:
            first = datetime.fromisoformat(run["steps"][0]["timestamp"])
            last = datetime.fromisoformat(run["steps"][-1]["timestamp"])
            durations.append((last - first).total_seconds())
        except Exception:
            continue

    # Action frequency
    action_freq = Counter()
    for run in successes:
        for step in run["steps"]:
            action = step.get("action", {}).get("action") or step.get("action", {}).get("type")
            if action:
                action_freq[action] += 1

    # Collect a few recent runs
    recent = sorted(
        runs,
        key=lambda r: r["meta"].get("started_at") or "",
        reverse=True,
    )[:5]

    return {
        "total_runs": len(runs),
        "status_counts": status_counter,
        "successes": len(successes),
        "step_counts": step_counts,
        "durations": durations,
        "action_freq": action_freq,
        "recent": recent,
    }


def print_summary(stats):
    total = stats["total_runs"]
    successes = stats["successes"]
    status_counts = stats["status_counts"]
    print(f"Runs: {total}")
    print(f"Status counts: {dict(status_counts)}")
    if total:
        print(f"Success rate: {successes}/{total} ({(successes/total)*100:.1f}%)")
    else:
        print("Success rate: N/A (no runs found)")

    # Steps
    if stats["step_counts"]:
        mean_steps = statistics.mean(stats["step_counts"])
        median_steps = statistics.median(stats["step_counts"])
        print(f"Steps (success only): avg={mean_steps:.2f}, median={median_steps}")
    else:
        print("Steps (success only): no step data available")

    # Durations
    if stats["durations"]:
        mean_dur = statistics.mean(stats["durations"])
        median_dur = statistics.median(stats["durations"])
        print(f"Duration seconds (success only): avg={mean_dur:.2f}, median={median_dur:.2f}")
    else:
        print("Duration seconds (success only): no timestamp data available")

    # Actions
    if stats["action_freq"]:
        common = stats["action_freq"].most_common(5)
        print("Top actions (success only):")
        for action, count in common:
            print(f"  - {action}: {count}")
    else:
        print("Top actions: no action data available")

    # Recent runs
    print("Recent runs:")
    for run in stats["recent"]:
        meta = run["meta"]
        print(f"  - {meta.get('started_at')} | {meta.get('status')} | {meta.get('task')}")


def main():
    dataset_dir = Path(__file__).resolve().parent.parent / "dataset"
    if not dataset_dir.exists():
        print(f"❌ dataset directory not found at {dataset_dir}")
        return

    runs = load_runs(dataset_dir)
    if not runs:
        print("No runs found.")
        return

    stats = summarize(runs)
    print_summary(stats)


if __name__ == "__main__":
    main()

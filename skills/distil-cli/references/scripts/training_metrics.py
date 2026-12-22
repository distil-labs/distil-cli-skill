import ast
import json
import re
import sys

LINE = re.compile(r"(\d{4}-\d\d-\d\d \d\d:\d\d:\d\dZ) \w+ +(\{.*\})\s*$")
ANSI = re.compile(r"\x1b\[[0-9;]*m")
COLUMNS = ["loss", "learning_rate", "grad_norm", "mean_token_accuracy"]
ROWS = 10


def read_entries(lines):
    seen, steps, summary = set(), [], None
    for line in lines:
        match = LINE.search(ANSI.sub("", line))
        if not match or match.group(0) in seen:
            continue
        seen.add(match.group(0))
        try:
            entry = ast.literal_eval(match.group(2))
        except (ValueError, SyntaxError):
            continue
        if not isinstance(entry, dict):
            continue
        entry = {"time": match.group(1), **entry}
        if "train_loss" in entry:
            summary = entry
        elif "loss" in entry:
            steps.append(entry)
    return steps, summary


def mean(values):
    return sum(values) / len(values) if values else None


def cell(value):
    return "-" if value is None else f"{value:.4g}"


def print_table(steps):
    columns = [c for c in COLUMNS if any(c in s for s in steps)]
    rows = min(ROWS, len(steps))
    widths = [max(len(c) + 2, 12) for c in columns]
    print(("epoch".ljust(8) + "steps".ljust(7) + "".join(c.ljust(w) for c, w in zip(columns, widths))).rstrip())
    for i in range(rows):
        chunk = steps[i * len(steps) // rows : (i + 1) * len(steps) // rows]
        values = []
        for c in columns:
            if c == "learning_rate":
                values.append(chunk[-1].get(c))
            else:
                values.append(mean([s[c] for s in chunk if c in s]))
        line = cell(chunk[-1].get("epoch")).ljust(8) + str(len(chunk)).ljust(7)
        print((line + "".join(cell(v).ljust(w) for v, w in zip(values, widths))).rstrip())


def main():
    args = sys.argv[1:]
    every_step = "--all" in args
    paths = [a for a in args if a != "--all"]
    if len(paths) > 1:
        sys.exit("usage: training_metrics.py [--all] [log-file]")
    if paths and paths[0] != "-":
        with open(paths[0]) as f:
            steps, summary = read_entries(f)
    else:
        steps, summary = read_entries(sys.stdin)
    if every_step:
        for entry in steps + ([summary] if summary else []):
            print(json.dumps(entry))
        return
    if not steps:
        sys.exit("no training steps in the log yet")
    print(f"{len(steps)} logged steps, last at {steps[-1]['time']}, epoch {cell(steps[-1].get('epoch'))}")
    print_table(steps)
    if summary:
        print(
            f"finished: train_loss {cell(summary['train_loss'])}, train_runtime {cell(summary.get('train_runtime'))}s"
        )


if __name__ == "__main__":
    main()

import sys
from pathlib import Path

SPLITS = {
    "train.jsonl": 128,
    "test.jsonl": 32,
    "turn_by_turn_train.jsonl": 128,
    "turn_by_turn_test.jsonl": 32,
}


def trim(directory):
    """Keep the longest rows of each split of a downloaded Dataset, and remove
    traces.jsonl, which training does not read."""
    directory = Path(directory)
    for name, count in SPLITS.items():
        path = directory / name
        if not path.exists() or path.stat().st_size == 0:
            continue
        lines = [line for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
        longest = sorted(lines, key=len, reverse=True)[:count]
        path.write_text("".join(f"{line}\n" for line in longest), encoding="utf-8")
        print(f"{name}: kept the {len(longest)} longest of {len(lines)} rows")
    traces = directory / "traces.jsonl"
    if traces.exists():
        traces.unlink()
        print("traces.jsonl: removed")


def main():
    if len(sys.argv) != 2:
        sys.exit("usage: smoke_data.py <downloaded-dataset-dir>")
    trim(sys.argv[1])


if __name__ == "__main__":
    main()

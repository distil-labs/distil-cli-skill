import json
import sys
from collections import defaultdict


def text(content):
    if isinstance(content, list):
        return " ".join(part.get("text", "") for part in content)
    return content or ""


def key(messages):
    return [(m["role"], text(m.get("content"))) for m in messages if m["role"] != "system"]


def load_rows(path):
    with open(path) as f:
        rows = [json.loads(line) for line in f if line.strip()]
    return [(key(row["messages"]), row["groups"]) for row in rows]


def groups_of(prompt, row_keys):
    prefix = key(prompt)
    hits = {tuple(groups) for row_key, groups in row_keys if row_key[: len(prefix)] == prefix}
    return list(hits.pop()) if len(hits) == 1 else None


def score(path, metric, row_keys):
    scores, unmatched = defaultdict(list), 0
    with open(path) as f:
        for line in f:
            if not line.strip():
                continue
            prediction = json.loads(line)
            groups = groups_of(prediction["prompt"], row_keys)
            if groups is None:
                unmatched += 1
                continue
            for group in ["all", *groups]:
                scores[group].append(prediction[metric])
    print(f"{path} (unmatched: {unmatched})")
    for group, values in sorted(scores.items()):
        print(f"  {group}: {sum(values) / len(values):.3f} (n={len(values)})")


def main():
    if len(sys.argv) < 4:
        sys.exit("usage: score_by_group.py <groups-file> <metric> <predictions-file>...")
    groups_file, metric, *paths = sys.argv[1:]
    row_keys = load_rows(groups_file)
    for path in paths:
        score(path, metric, row_keys)


if __name__ == "__main__":
    main()

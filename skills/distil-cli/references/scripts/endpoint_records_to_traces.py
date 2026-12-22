import json
import sys


def convert(record):
    if record["metadata"].get("status") != 200:
        return None
    request = json.loads(record["input"])
    reply = json.loads(record["output"])["choices"][0]["message"]
    if not reply.get("content") and not reply.get("tool_calls"):
        return None
    assistant = {"role": "assistant", "content": reply.get("content") or ""}
    if reply.get("tool_calls"):
        assistant["tool_calls"] = reply["tool_calls"]
    converted = {"messages": [*request["messages"], assistant]}
    if request.get("tools"):
        converted["tools"] = request["tools"]
    return converted


def main():
    if len(sys.argv) != 3:
        sys.exit("usage: endpoint_records_to_traces.py <records-file> <traces-file>")
    source, destination = sys.argv[1:]
    kept = skipped = 0
    with open(source, encoding="utf-8") as src, open(destination, "w", encoding="utf-8") as dst:
        for line in src:
            if not line.strip():
                continue
            converted = convert(json.loads(line))
            if converted is None:
                skipped += 1
                continue
            kept += 1
            dst.write(json.dumps(converted, ensure_ascii=False) + "\n")
    print(f"kept {kept}, skipped {skipped}")


if __name__ == "__main__":
    main()

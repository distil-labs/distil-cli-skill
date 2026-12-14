# Data Preparation: Traces

The trace file, `traces.jsonl`: one production conversation per line. It is the input of
relabelling and the context of synthetic data generation (`../platform.md` § The expand
operations), and it reaches the platform in one of three ways:

- `distil traces upload --traces traces.jsonl`, then `distil dataset create-from-traces` with a
  config and a job description (`../execution/cli.md` § Creating the job inputs);
- `distil dataset create --traces traces.jsonl` next to the config, the job description and any
  `train.jsonl` or `test.jsonl` (`overview.md`);
- `distil traces create-from-inference-endpoint`, where the platform pulls an endpoint's records
  and no file is written by hand.

The config's `trace_processing.observation_format` must name the shape of the lines.

## Observation formats (`trace_processing.observation_format`)

**`openai_messages`** (default): each line has a `messages` array, with roles `system`,
`user`, `assistant` and `tool`. Assistant turns can carry `tool_calls`. For chat completion a
line can carry the request's `tools` list (§ Tools in traces).

```jsonl
{"messages": [{"role": "system", "content": "..."}, {"role": "user", "content": "..."}, {"role": "assistant", "content": "..."}]}
```

A line may also end on the user's turn, with no answer: relabelling then writes the answer
instead of correcting one.

**`openai_messages_with_images`**: the same, but user content can be a list of
`{"type": "text", ...}` / `{"type": "image_url", "image_url": {"url": ...}}` parts. Requires
`base.visual_task: true`; images are data URIs on user messages only (`../visual-tasks.md`
§ Data format).

**`unstructured_with_openai_messages`**: each line has a `context` field whose string wraps
a messages array. Set only by `../migrating-old-entities.md`; never written by hand.

**`langfuse`**: the records of a distil labs inference endpoint, as a traces object created
directly from the endpoint stores them (`../execution/cli.md` § Traces from an endpoint). Never
written by hand; set it in the config of the Dataset created from that traces object. It
rejects image content.

## From an inference endpoint

An inference endpoint's records become a traces object either directly, with
`observation_format: langfuse` and no conversion, or by download, conversion and upload. When
to use which: `../inference-endpoints.md` § From records to a traces object. This section is the
conversion for the download route (`../execution/cli.md` § Download the traces, or
`../execution/backend-api.md` § Read the traces and § Export the traces to a file).

A downloaded record is one call, not an observation format. The fields that matter:

| Field | What it holds |
|---|---|
| `input` | The request body as a JSON string: `model`, `messages`, and `tools` when the caller sent any |
| `output` | The chat completions response as a JSON string; the reply is `choices[0].message` |
| `metadata.status` | The HTTP status the caller received |
| `metadata.source` | Which model answered: `fallback`, or `primary` when a trained model is fronting the endpoint |
| `start_time`, `latency` | When the call started and how long it took, in seconds |

The rest is identifiers. Read one record before converting.

> When `tools.py` will be composed (`../../playbooks/compose-tools-py.md`), read no record and
> check no converted line. Check only the counts of kept and skipped records. A record that you
> read can be one that the compose playbook holds out.

Conversion, per line: parse `input` and `output`, append `choices[0].message` as the assistant
turn to the request's `messages`, carry `tools` across when present, and write one
`{"messages": [...]}` object. Skip the records that should not become training data:

- **Failed calls.** Keep `metadata.status == 200` only.
- **Empty replies.** Skip a response with neither `content` nor `tool_calls`: the call
  produced no answer to keep.
- **The wrong model's answers**, once a student sits in front of the fallback: filter on
  `metadata.source` for the answers the next iteration should learn from.
- **Earlier steps of an agent loop** need no filtering: an agent makes one call per step, and
  for chat completion the platform drops a trace whose messages are a prefix of
  another trace's, so each loop counts once.

```python
import json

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

kept = skipped = 0
with open("<endpoint-name>-traces.jsonl") as src, open("traces.jsonl", "w") as dst:
    for line in src:
        converted = convert(json.loads(line))
        if converted is None:
            skipped += 1
            continue
        kept += 1
        dst.write(json.dumps(converted, ensure_ascii=False) + "\n")
print(f"kept {kept}, skipped {skipped}")
```

Check the first converted line and the kept count against the download before uploading
(`distil dataset create --traces traces.jsonl …`, with `observation_format: openai_messages`). The
reply can carry `reasoning` next to `content` when the fallback is a reasoning model; the
conversion keeps `content`, which is what the application used.

## Conversion guidance

- **The system prompt moves to the job description.** Leading system messages are replaced by
  the job description's prompt, so the system prompt's content belongs in `task_description`,
  which says the same thing (`../job-description.md`). With `base.variable_system_prompt` on,
  each trace keeps its own system message instead (`../variable-system-prompts.md`). Variable input →
  user message, model output → assistant message.
- Every trace is a multi-turn conversation rewritten whole. A simple exchange is a two-turn
  conversation.
- `synthgen.validation_max_total_length` applies to relabelled rows
  (`../configuration.md`); raise it when traces embed documents or schemas.
- Emit clean JSONL: strip control characters and unicode line separators (U+2028/U+2029).

## Tools in traces

A chat completion trace with a `tools` list keeps it, like a row with its own tools
(`chat-completion.md` § Tools per row): relabelling shows the teacher those tools, validates the
calls against them, and the relabelled row keeps them (also with `relabel: false`). Without the
key the trace gets the job description's tools; `[]` means none. A trace whose `tools` do not
parse is dropped, and so is one that calls a tool, or uses an argument name, the job description
does not declare. A log records only the last request's tools, so a trace with its own list is
also offered the job description's definition of any tool its earlier messages call that the
list lacks. Relabelled `question-answering` rows get no tools.

Any task type can train from traces. Traces with retrieved text: `../task-types.md` § Choosing
a task type.

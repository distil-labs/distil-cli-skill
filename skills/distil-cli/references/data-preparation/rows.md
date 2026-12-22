# Data Preparation: Rows

Train and test rows are whole conversations in one `messages` array. The same format covers a
model that answers once per input, a chat model without tools, a model whose calls your code
runs without feeding results back, and an agent loop that reads tool results. A model calls
tools when `job_description.json` declares them (§ Tools).

Rows must start with a user message and end with an assistant message (§ Flexible conversation
structure relaxes this). Assistant turns carry `content`, `tool_calls`, or both (at least one;
parallel calls allowed).

`role: "tool"` results are admitted only after an assistant turn that made tool calls. After a
tool result: another `tool` result, an `assistant` turn, or the next `user` turn. A tool result
anywhere else has no dedicated error: it fails as an invalid `user -> tool` (or `assistant ->
tool`) transition. A job without tools has no calls, so its rows have no tool results.

A content turn, a content+call turn whose result is not fed back, and a call-only turn:

```jsonl
{"messages": [{"role": "user", "content": "Hi, can you help me plan a trip?"}, {"role": "assistant", "content": "Of course. Where to?"}, {"role": "user", "content": "Paris. What's the weather?"}, {"role": "assistant", "content": "Let me check.", "tool_calls": [{"id": "call_1", "type": "function", "function": {"name": "get_weather", "arguments": {"location": "Paris"}}}]}]}
{"messages": [{"role": "user", "content": "Search for events in Berlin."}, {"role": "assistant", "tool_calls": [{"type": "function", "function": {"name": "search", "arguments": {"query": "events in Berlin"}}}]}]}
```

A full loop with a chained call, the results fed back:

```jsonl
{"messages": [{"role": "user", "content": "Look up the tallest building, then tell me the weather there."}, {"role": "assistant", "tool_calls": [{"id": "call_1", "type": "function", "function": {"name": "search", "arguments": {"query": "tallest building"}}}]}, {"role": "tool", "tool_call_id": "call_1", "content": "Burj Khalifa, Dubai"}, {"role": "assistant", "tool_calls": [{"id": "call_2", "type": "function", "function": {"name": "get_weather", "arguments": {"location": "Dubai"}}}]}, {"role": "tool", "tool_call_id": "call_2", "content": "34C, sunny"}, {"role": "assistant", "content": "The Burj Khalifa in Dubai, where it's 34C and sunny."}]}
```

Conversation rules (validated at parse):

- Roles: user / assistant (+ tool, after an assistant turn with calls). NO system messages; `task_description`
  becomes the generated system prompt. With `base.variable_system_prompt` on, one leading
  system message is allowed (`../variable-system-prompts.md`). Strict alternation otherwise: user → assistant,
  assistant → user. `base.flexible_conversation_structure` relaxes both (§ Flexible conversation
  structure).
- Assistant turns: `content`, `tool_calls`, or both; a turn with neither fails.
  `function.arguments` is a JSON object, not a string.
- `tools` in job_description.json: optional. Every call validates against the schemas (or the
  row's own list, § Tools per row), and tool calls or tool results in the data with no tools
  declared fail the create.
- `tool_call_id` on results must match the calls of the preceding assistant turn. A single
  call/result pair is fixed up automatically; parallel calls need matching ids. Results are
  optional per call (fewer results than calls is fine, more fails).

## Conversation length

`base.max_assistant_turns` (default `64`) is the most assistant messages a conversation is
meant to have. Each assistant message is one model call, so an answer that calls a tool and then
replies from its result counts as two. Synthetic generation, relabelling, row validation and the
rollout jobs (rollout simulation, the rollout evaluations and rollout RL, which play
conversations) read it.

| Value | Effect |
|---|---|
| `1` | Exact. Generation and relabelling write exactly one assistant message, a row with more fails validation, and a played conversation ends after the model's one answer. § Single-answer rows |
| above `1` | A soft limit. Generation and relabelling are told to write at most that many assistant messages, and a longer trace is still relabelled. Validation does not count them. A played conversation ends after the assistant turn that reaches it (`../rollout-specs.md` § What a played scenario returns) |
| `null` | No limit |

Take the value from the data. Set `1` when every conversation in the rows and traces has one
assistant message; otherwise keep the default. With no data, set `1` when the user describes a
model that answers once per input. The value is not fixed for the project: the config of any
later Dataset can carry another one. Raising it is always accepted; `1` is refused for a Dataset
whose rows hold more than one assistant message.

## Single-answer rows

A model that answers once per input (an extraction, a transformation, a generated text, a label,
one tool call) has `base.max_assistant_turns: 1` in its config. Each row is one user message, the input, and
one assistant message, the expected output:

```jsonl
{"messages": [{"role": "user", "content": "What is the capital of France?"}, {"role": "assistant", "content": "Paris"}]}
```

- When the input carries a document or retrieved text, put it inside the user message.
- Synthgen generates the pairs from `task_description` and the rows in the train split. Add
  `synthetic_data_generation_instructions` to job_description.json (fields:
  `../job-description.md`) to describe the generated inputs: formats, domains, variation,
  noise.
- For JSON outputs set `synthgen.output_is_json: true`. Every assistant answer must then
  parse as JSON; the JSON goes into `content` as a string. It needs a job description without
  tools.
- Traces left in the Dataset are sampled as inspiration for generation
  (`../platform.md` § The expand operations).
- Inputs that are images (`base.visual_task: true`) carry them as an `images` list on the user
  message, and there is no synthgen: `../visual-tasks.md`. They need
  `base.max_assistant_turns: 1` and a job description without tools.

## Labels from a fixed set

A model that returns one label from a fixed set is a single-answer model (§ Single-answer
rows) with these conventions:

- **Rows**: user = the input text, assistant = the label and nothing else.
- **`task_description`**: the labels, a definition of each, and "Answer with the label only."
  It is the only place the teacher and the student read the labels from.
- **One mutator over all the labels**, with one value per label. Each value completes the
  sentence "Generated examples should be {value}" (`../mutators.md` § Prompt composition):

  ```yaml
  synthgen:
    mutators:
      - name: label
        description: which label the message has
        values:
          - "a message whose correct label is billing"
          - "a message whose correct label is technical_issue"
  ```

  Generation is then spread roughly evenly over the labels. `method: adaptive` evens it
  further, at the cost of a teacher call per surviving row it classifies (`../mutators.md` § Adaptive mutators). This mutator is the
  normal exception to the advice of 3-10 values per mutator (`../mutators.md` § How many, and
  in what proportions).
- **The metric**: the judge, read on `llm-as-a-judge`, which shows the judge the reference
  label. Write `llm_as_a_judge_instructions` that score 1 only when the answer is exactly one
  label of the set and the correct one for the input, and equals the reference when one is
  shown. No metric key reports exact match: count the accuracy and the per-label errors from
  the predictions file with a scorer you write (`prediction.content` equals
  `completion.content`, whitespace stripped; both fields are assistant messages). Phase 2 decides which of the two is the primary metric
  (`../evaluation-metrics.md` § Primary metric).
- **The test set**: nothing checks that every label is present, so a test set the user
  supplies may miss rare labels. Count the labels in `test.jsonl` and tell the user which are
  missing.
- **Nothing checks that an answer is a label.** Count the labels of the generated rows in the
  smoke, and treat an answer outside the label set as a defect of the run.

## Tools

A model calls tools only when `job_description.json` declares them (`../job-description.md`).
Tool definitions written into the text of a row (for example as JSON in a per-row system
message, with the call as a JSON answer) are not tools to the platform: it treats the row as
ordinary text, and nothing warns about it. Synthetic generation then has the teacher write new
tool definitions as text for every row, and nothing checks them; on a BFCL-style benchmark about
half came out as invalid JSON. Two setups work: the tools declared in the job description, or no
strict tool calls, where the answer picks an option from a list given in the input, as a label.

A single call for a single user message is a two-message row, one user message and one assistant
turn with `tool_calls`.

### Tools per row

A row (train, test) or trace can carry its own `tools` list next to `messages`, in the OpenAI
tools format, for applications that offer different tools per request:

```jsonl
{"messages": [{"role": "user", "content": "What's the weather in Oslo?"}, {"role": "assistant", "tool_calls": [{"id": "call_1", "type": "function", "function": {"name": "get_weather", "arguments": {"location": "Oslo"}}}]}], "tools": [{"type": "function", "function": {"name": "get_weather", "parameters": {"type": "object", "properties": {"location": {"type": "string"}}, "required": ["location"]}}}]}
```

- No `tools` key: the row gets the job description's tools. `[]`: the row offers no tools.
- The row's calls validate against its own list, and training, teacher and student evaluation,
  the tool-call metrics and relabelling all use it.
- The job description still defines the tools: every call must name one of its tools and use
  only argument names it declares (unless `additionalProperties: true`), else the row fails to
  load (`Tool '<name>' is not one of the job description's tools`). A row's list can narrow the
  job's tools, not add callable ones.
- Synthetic rows get the job description's tools.

Traces: `traces.md` § Tools in traces.

## Flexible conversation structure

`base.flexible_conversation_structure: true` (default `false`; requires
`base.variable_system_prompt: true`) accepts histories as production agents send them: later
system messages, an assistant greeting as the first turn, and consecutive turns of one role. The
generation and relabelling prompts tell the teacher these shapes are valid. A conversation still
needs a user message and still ends with an assistant turn; a tool result still cannot open it
and still follows an assistant turn with calls (or another tool result) with no system message
between. Expansion only makes examples of assistant turns after the first user turn.

Students: rejected at config load for base Qwen3.5, Qwen3.6 and Qwen3.8 models and for Gemma 3
(their chat templates reject a non-first system message). For Qwen, three
`-flexible-chat-template` variants are supported instead: `Qwen3.5-4B-flexible-chat-template`,
`Qwen3.6-35B-A3B-flexible-chat-template` and `Qwen3.8-27B-flexible-chat-template`
(`../model-catalog.md`); other Qwen3.5 sizes and Gemma 3 have no flexible variant. Granite 4.2,
Llama 3, LFM2.5, LFM3 and FunctionGemma render all three shapes. Qwen3 and Gemma 4 are accepted but
train incorrectly on two assistant turns in a row.

Use it only when the user's production histories have these shapes; otherwise keep the default.

## Synthetic data with tools

Synthgen does not target tools one at a time: every generation call sees all the declared
tools, so the teacher decides which tool each example uses, and some tools can end up rare or
missing. When the job description declares tools, add a mutator with one value per tool, so
every generation call is asked for a specific tool:

```yaml
synthgen:
  mutators:
    - name: tool
      values:
        - "the conversation calls get_weather"
        - "the conversation calls search"
        - "the conversation calls book_table"
```

Also add a value such as "the assistant answers in text with no tool
call" when the model should sometimes answer without a tool. Set `target_distribution:
match_seed` to follow the tool mix of the split's rows instead of an even split, or give one
weight per value (`../mutators.md`). Check the tool counts in the smoke output.

## Tool calls per turn

Synthetic generation caps tool calls per generated assistant turn at
`synthgen.max_tool_calls_per_turn` (default: 1 with tools declared, 0 without). Set an integer
or `"unlimited"` for parallel calls; it must stay consistent with whether tools exist
(`../configuration.md` § Cross-field validation).

Turn expansion: by default a conversation becomes one example per assistant turn, each
predicted from the full prefix (tool results included), for training and evaluation. The model
learns the intermediate calls and the final answers, and evaluation counts more lines than
uploaded rows. Settings: `../configuration.md` § Conversation expansion.

Evaluation reports `rouge`, the tool-call metrics and the LLM judge (`../evaluation-metrics.md`).
Parallel calls are compared positionally, so reference call order matters. Turns with no calls
on either side score 1 on the tool metrics; the judge carries the text quality signal.

Model constraints with tools declared: `../model-catalog.md` § Tool-calling compatibility.

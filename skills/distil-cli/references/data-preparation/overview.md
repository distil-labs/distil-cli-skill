# Data Preparation: Overview

The Dataset directory contract. Read it before any task-specific page.

## The Dataset directory

```
input-dir/
├── config.yaml                 # training configuration (../configuration.md)
├── job_description.json        # task definition (../job-description.md)
├── train.jsonl                 # training rows the user supplied (optional; relabelling and generation add the rest)
├── test.jsonl                  # held-out test rows (optional)
├── traces.jsonl                # production traces (optional; ../data-preparation/traces.md)
└── tools.py                    # the code of the job's tools, for rollout simulation (optional; ../../protocols/port-tools-py.md)
```

The same files are what every Dataset on the platform holds (`tools.py` only when the job has
one) and what `dataset download` writes, so a downloaded directory is accepted unchanged by
`dataset create --data`. `tools.py` is uploaded only with `--data`: it has no per-file flag.
The config and the job description are required. Each data file is optional: a missing one is an empty
split, and the expand operations fill the empty ones (`../platform.md` § The expand
operations). All data files are JSONL.

## Row format

Train and test rows are chat-format conversations.

| Task | Row shape |
|---|---|
| `question-answering` | `{"messages": [<user>, <assistant>]}` |
| `chat-completion` | `{"messages": [<user>, <assistant>, ...]}`, assistant turns carry content, `tool_calls`, or both, and `<tool>` results may follow a turn with calls |

- `<user>` and `<assistant>` are `{"role": ..., "content": "<non-empty>"}`. The final assistant
  message carries the answer or label as `content`.
- Chat completion rows, tool calls and role rules: `chat-completion.md`.
- An assistant message may carry `reasoning_content` for a reasoning student
  (`../reasoning-models.md`); it is dropped on load unless `base.enable_thinking` is true.
- A row may start with one `system` message. It is kept only when
  `base.variable_system_prompt` is true, and replaced by the job description's prompt otherwise
  (`../variable-system-prompts.md`).
- Flat `{"question": ..., "answer": ...}` rows are refused.

Trace rows follow `trace_processing.observation_format` (`traces.md`).

Full examples: the task-specific pages.

## Validation rules

Enforced at upload and before every expand, so check before submitting.

- [ ] every message `content` is non-empty, except a chat completion assistant turn that
      carries only `tool_calls`
- [ ] per row, total length <= `synthgen.validation_max_total_length` (`../configuration.md`)
- [ ] train and test share NO identical rows (exact duplicates fail; images are compared by
      position only, `../visual-tasks.md` § Identical rows)
- [ ] chat completion: the conversation rules in `chat-completion.md`; rows with parallel tool
      calls need `synthgen.max_tool_calls_per_turn` of 2 or more
- [ ] `visual_task` matches whether the rows carry images, and every image is a
      `data:image/...;base64` URI (`../visual-tasks.md` § Data format)
- [ ] `traces.jsonl` parses in the configured `observation_format`

There is no minimum row count, and you never add rows from outside the platform to reach one:
new rows come from relabelling and synthetic generation. With only a few user rows, put the
coverage they miss into mutators (`../mutators.md`) and `synthetic_data_generation_instructions`
(`../job-description.md`). The test set covers the production distribution.

## Empty splits

A missing or empty data file says "no data of this kind". A populated split is held to every
rule above. What each job does with an empty split:

| Job | Empty split | Behavior |
|---|---|---|
| relabel traces | train or test | Fills it. The job needs traces, not rows |
| synthetic data generation | the split it fills | Runs zero-shot, and the output becomes the split |
| synthetic data generation | traces | Runs without context (`../platform.md` § The expand operations) |
| teacher evaluation | test | Fails: there is nothing to score the teacher against |
| teacher evaluation | train | Runs: teacher evaluation is always zero-shot |
| model training | train | Fails: there is nothing to train on |
| model training | test | Runs and produces a model, but no evaluation results at all |

Tell the user before they build on an empty split:

- **No test set means no scores**: no teacher evaluation, no base-vs-tuned comparison, no
  verdict. `slm metrics` returns null scores, which is not a failed job. The workflow builds
  the test set first for that reason.
- **No train set means synthetic data generation must run before training**: it fills the
  split from the task description, the tool definitions and the traces, with no rows
  to imitate.

The two failures, in the job log:

```
Teacher evaluation scores the teacher against a test set, and this job has none:
test.jsonl is empty. Provide test examples, or skip this stage.

Finetuning needs a training set, and this job has none: train.jsonl is empty.
Generate synthetic data first, or provide training examples.
```

## Validate before submitting

Creating the Dataset is the validator (`../execution/cli.md` § The Dataset): it parses the
directory exactly as the jobs will and rejects an invalid bundle with the reason, before any
job is created. Every expand validates the Dataset it writes with the same rules, so what you
write by hand is the only thing to check.

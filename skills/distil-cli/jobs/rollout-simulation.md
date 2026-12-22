# Job: Rollout Simulation

Adds simulated conversations to one split. The teacher writes rollout specs (scenarios), and each
one is played turn by turn: a simulated user, the teacher as the assistant, and the Dataset's
`tools.py` answering the tool calls. The job writes a new Dataset with three things added to the
split (`../references/platform.md` § The expand operations); the parent is unchanged:

- the conversations that passed validation, as rows of `<split>.jsonl`;
- one turn-by-turn row for each assistant turn of those conversations
  (`turn_by_turn_<split>.jsonl`), which training and turn-by-turn evaluation read;
- the scenarios they were played from (`<split>_rollout_specs.jsonl`), which rollout
  evaluations (test split) and rollout RL (train split) read.

| | |
|---|---|
| **Called by** | the make-rows playbook with source `rollouts`, for the test split (test-set phase) or the train split (model-iteration phase), as a smoke or a full run |
| **Needs** | a Dataset whose config sets the split's target above 0 (`synthgen.test_generation_target` defaults to 0, so a run into the test split with an unchanged config adds nothing); `tools.py` when the job description has tools (`../references/tools-py-contract.md`), and no `tools.py` when it has none |
| **Price** | the dry run prints it (`../references/billing.md`) |

The job does not read traces. Relabelling turns traces into rows (`relabel-traces.md`).

## Settings that control the output

| Setting | File | What it changes |
|---|---|---|
| `rollouts.spec_generation_additional_instructions` | `config.yaml` | Instructions for the teacher that writes the scenarios, after the task description: which users, goals and situations to write, and what the records behind the tools should look like. It moves every scenario the same way. The job description's `synthetic_data_generation_instructions` are read too, before these |
| `synthgen.mutators` | `config.yaml` | The dimensions the scenarios are spread over, one value sampled per scenario, weighted when the mix matters (`../references/mutators.md`). They fit coverage: kinds of conversation, user behaviours, tools, languages. Each scenario records its values in `metadata.mutators` |
| `rollouts.general_user_simulator_instructions` | `config.yaml` | How the simulated user behaves in every generated scenario: how they write, how much they volunteer, when they stop. The default plays a person who types to an AI assistant. Change it when production users write differently, for example in a voice transcript |
| `rollouts.spec_validation_instructions` | `config.yaml` | An LLM validator of each generated scenario, before it is played: reject records that contradict the user's story, or goals the tools cannot reach. It reads the scenario and the system prompt, not the tool definitions or `tools.py`, so the instructions have to say what the tools can do. Its model is `rollouts.spec_validation_model_name` |
| `synthgen.validation_instructions` | `config.yaml` | An LLM validator of each played conversation: reject conversations in which the assistant did something the data should not teach. Its model is the judge model (`evaluation.llm_as_a_judge_model_name`). A scenario is kept only with its conversation, so on the test split this also selects the scenarios |
| `synthgen.train_generation_target`, `synthgen.test_generation_target` | `config.yaml` | About how many conversations the run adds to the split: it works in whole batches, so it can add up to one batch more |
| `base.max_assistant_turns` | `config.yaml` | The number of assistant messages (model calls) after which a conversation ends (default 64). A conversation that ends with `max_turns` is dropped (at `1` it ends as `complete` after the one answer and is kept). The same setting caps the conversations of every rollout evaluation. Rollout scores measured at two values do not compare, so do not change it for a single data run |
| `base.teacher_model_name` | `config.yaml` | Who plays the assistant, and by default who writes the scenarios and plays the user. `rollouts.spec_generation_model_name` and `rollouts.user_model_name` name other models for those two roles |
| `synthgen.teacher_temperature` | `config.yaml` | The sampling temperature of the assistant and of the simulated user (default 0.7) |
| `synthgen.validation_similarity_threshold` | `config.yaml` | How alike two conversations may be before the newer one is dropped as a duplicate (default 0.95) |
| `base.llm_num_parallel_requests` | `config.yaml` | How many conversations are played at one time |
| the split's rows | the parent Dataset | Examples for the scenario writer |
| `tools.py` | the parent Dataset | What every tool call returns. The scenario writer reads it, so that the `initial_state` it writes fits `init_state` |
| `tools_data/` | the parent Dataset | The data files that `tools.py` reads. The scenario writer sees only their names and sizes, so the docstring of `tools.py` describes them (`../references/tools-py-writing-rules.md` § Put shared data in tools_data/) |

`task_description` and `tools` are not among them: they define the task and stay fixed. The full
list of `rollouts` settings: `../references/configuration.md` § rollouts.

## Which conversations are kept

A played conversation becomes rows when all of these hold. The job log counts what each check
dropped.

- It ended because the user was done (or, at `base.max_assistant_turns: 1`, after the model's
  one answer). A conversation that ended with `max_turns`, or in which the assistant failed a
  turn, is dropped.
- No simulator failed: the user simulator returned a message every time, and the tools' code
  could run. A tool that raises or gets wrong arguments does not drop the conversation: the
  assistant sees the error and the conversation goes on. The same holds for a tool that leaves
  a state that is not plain JSON. The conversation is dropped when `init_state` fails or
  returns a state that is not plain JSON, when a call changes data outside the state, or when
  more calls are lost to a timeout or a crash than `rollouts.sandbox.max_call_retries` allows
  (`../references/tools-py-contract.md`).
- It is a valid conversation for the task, with at least one assistant turn to train on.
- It differs enough from the conversations already in the split, in this run and in the other
  split, so a scenario generated into test never repeats a train conversation, and the reverse.
- The LLM validator accepts it, when `synthgen.validation_instructions` is set.

Only the scenarios of kept conversations are added to `<split>_rollout_specs.jsonl`. Before a
generated scenario is played, `init_state` runs on its `initial_state`, and a scenario it fails
on is skipped.

The run stops early, and still succeeds, when 8 batches in a row keep no conversation or after
24 hours. It then adds fewer conversations than the target: compare the count (Step 5).

## Working directory

```
rollout-simulation-<split>/
├── smoke-1/
│   ├── input/        # the config and job description sent
│   ├── output/       # the new Dataset, downloaded, and the parent's split for the diff
│   ├── review/       # filled by the blind review
│   └── run.md        # parent id, change tested, price, new Dataset id, result
├── smoke-2/
└── full-1/
```

## Step 1: Prepare the input

The input is a Dataset id. Read its config and job description into `input/`, edit the settings
for this run, and keep the whole files: an override replaces each file whole
(`../references/execution/cli.md` § Overrides).

```bash
distil dataset download-metadata -d rollout-simulation-<split>/smoke-1/input <dataset-id>
```

A **smoke** is the same override with the split's target set to the smoke size from the run log
header, on the parent. A **full run** sends the settings of the last passing smoke on that smoke's
Dataset, with the planned target less the conversations the smoke added (Step 3).

## Step 2: Price it

If the CLI answers that `rollout-simulation-<split>` is an unknown command, run `distil update`. If the command is still unknown, price and submit this job through
the REST API (`../references/execution/backend-api.md` § Rollout simulation), with the same
config and job description, and do Steps 4 and 5 with the CLI as written.

```bash
distil dataset rollout-simulation-<split> --dry-run --config <input>/config.yaml \
  --job-description <input>/job_description.json <dataset-id>
```

Add the price to the run log's spending and to the run's `run.md`. If the balance does not cover
the price, the submission would be refused with 402: report both numbers to the user with
https://app.distillabs.ai/billing.

## Step 3: Submit

Submit a smoke on the parent, and the full run on the last passing smoke's Dataset. That Dataset
holds the parent's files and the smoke's reviewed conversations and scenarios, so the full run is
priced from real conversations, even when the parent holds none, and appends to them:

- Set the target to the planned count less the conversations the smoke added: the target counts
  what a run adds.
- The scenario writer reads the smoke's conversations as examples, and a new conversation too
  alike to one of them is dropped as a duplicate.
- Its config carries the smoke target; the full run's override replaces it (Step 1).

```bash
distil dataset rollout-simulation-<split> --output json --config <input>/config.yaml \
  --job-description <input>/job_description.json <dataset-id> | jq -r .id
```

Check the exit code (an error prints `{"error": …}`). Record the new Dataset id in the run log's
lineage, with the Dataset it was submitted on as the parent, and give the user
https://app.distillabs.ai/datasets/<new-id>.
To stop it before it finishes: `../references/execution/cli.md` § Cancel a job.

## Step 4: Wait and pull

Wait with `bash poll.sh dataset <new-id>` (`../references/execution/cli.md` § Wait for a job).
On `JOB_FAILURE`, search the log for the first error (`../references/platform.md` § Job status).
A `tools.py` that fails to load, or that is over 100,000 bytes, stops the job before any conversation is played. On success,
download the new Dataset, the parent and the job log into `output/`:

```bash
distil dataset download -d rollout-simulation-<split>/smoke-1/output/new <new-id>
distil dataset download -d rollout-simulation-<split>/smoke-1/output/parent <dataset-id>
distil dataset logs --output json <new-id> | jq -r .logs > rollout-simulation-<split>/smoke-1/output/job.log
```

## Step 5: Read the output

The new conversations are the lines of `<split>.jsonl` after the parent's, and the new scenarios
are the lines of `<split>_rollout_specs.jsonl` after the parent's. Both are appended in the same
order: the first new conversation was played from the first new scenario.

- **Count.** The conversations added against the target. Falling short means the checks above
  dropped many: the job log says which. Many conversations at the length cap means the
  simulated user never finishes, or the cap is too low for this task.
- **The scenarios.** Read a handful of specs. Each needs a user with a clear goal, records in
  `initial_state` that fit the story, and a goal the tools can reach.
- **The simulated user.** Read a handful of conversations for the user's side: does the user
  write like the scenario inventory says, give information only when asked, and stop when the
  goal is met?
- **The assistant.** The teacher's turns are what the student learns. Check that it follows the
  task description and the policies, calls the tools with arguments that fit the records, and
  claims no action it did not make. Whether each conversation is right is verified by the blind
  review the calling playbook runs.
- **Requested slices present.** Count the conversations per mutator value, from
  `metadata.mutators` of each scenario: a value is a request and can produce nothing.
- **Tool errors.** Search the tool messages for errors `tools.py` raised. An error production
  also returns is fine. One that comes from a bug in `tools.py`, or from an `initial_state` the
  code does not expect, is a defect to fix before the full run.

Record the counts and findings in `run.md` and the run log.

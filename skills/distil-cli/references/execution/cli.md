# distil CLI

The commands that run each platform job. How the platform behaves (entities, expand operations, job
status, smoke runs, overrides, outputs): `../platform.md`; prices and limits: `../billing.md`. Installing the CLI and
signing in: `README.md` § Set up the CLI.

This is the default backend and `backend-api.md` is the alternative. Take that one when the
user prefers it, or when the work is already scripted in Python. `README.md` § Choose the backend
decides between the two, and the choice goes in the run log. Two things differ from the API
backend: the CLI stages and uploads the files for you, so a directory is one argument, and an
override is a file path rather than a JSON body.

Check `distil --help` and `distil <group> --help` before trusting a flag; `distil update`
installs the latest release.

Contents:

- Prerequisites
- The entity model (which commands speak JSON, supplying files)
- Billing
- Creating the job inputs (the traces object, the Dataset)
- Submitting jobs (relabel traces, synthetic data generation, overrides, teacher evaluation,
  model training)
- Monitor (job logs, cancelling a job; wait for a job)
- Output layout (reading a Dataset)
- Fetch metrics
- Fetch model artifacts
- Reuse the data for training-only runs
- Inference endpoints (deploy an SLM, create an endpoint, keys, the call the application makes,
  download the traces, traces from an endpoint)
- Product feedback for distil labs

## Prerequisites

```bash
distil whoami                                        # prints the current user
distil access-token                                  # prints a fresh access token for the API backend
distil logout
```

The snippets also use `jq`. Each command runs in its own shell, so nothing carries state from
one command to the next: record each entity id in the run log and pass it back as a literal
argument. Paths in the snippets are illustrative; the calling phase chooses the working
directories.

## The entity model

| Job | Entity | Submit | Read | Override |
|---|---|---|---|---|
| (job input) | PreparedTraces | `distil traces upload --traces <file>`, or `distil traces create-from-inference-endpoint <unique-endpoint-name>` | `distil traces {list,show,download}` | no config of its own |
| (job input) | Dataset | `distil dataset create --data <dir>`, or `distil dataset create-from-traces --config <file> --job-description <file> <traces-id>` | `distil dataset {list,show,status,logs,metrics,download,download-metadata}` | the files on disk |
| relabel-traces | Dataset → Dataset | `distil dataset relabel-traces-{train,test} <dataset-id>` | same | yes |
| synthetic-data-generation | Dataset → Dataset | `distil dataset generate-synthetic-data-{train,test} <dataset-id>` | same | yes |
| rollout-simulation | Dataset → Dataset | `distil dataset rollout-simulation-{train,test} <dataset-id>` | same | yes |
| teacher-evaluation | TeacherEvaluation | `distil teacher-evaluation create-from-dataset [--evaluation-type turn-by-turn\|rollouts] <dataset-id>` | `distil teacher-evaluation {list,show,status,logs,metrics,download-metadata,download-predictions}` | yes |
| student-evaluation | StudentEvaluation | `distil student-evaluation create-from-dataset [--evaluation-type turn-by-turn\|rollouts] [--slm <slm-id>] <dataset-id>` | `distil student-evaluation {list,show,status,logs,metrics,download-metadata,download-predictions}` | job description; config only without `--slm` |
| model-training | SLM | `distil slm create-from-dataset [--training-type rollout-rl [--continue-from <slm-id>]] <dataset-id>` | `distil slm {list,show,status,logs,metrics,download,download-metadata,download-predictions}` | yes |
| inference-endpoint | Deployment, InferenceEndpoint | `distil deployment create-from-slm <slm-id>`, then `distil inference-endpoint create-from-deployment <deployment-id>`; or `distil inference-endpoint create` with no SLM | `distil deployment {status,logs}`, `distil inference-endpoint {list,show,download-traces}` | no config of its own |

Seed datasets and training datasets: `../migrating-old-entities.md`. If `rollout-simulation-*`
is an unknown command: `../../jobs/rollout-simulation.md`
§ Step 2.

### Which commands speak JSON

`--output json` (`-o`) is registered on every command that reads, creates, deletes, cancels,
links or downloads, and prints one JSON object or array on stdout:

- reads and creates print the entity as the API returns it, so `| jq -r .id` reads a new id;
- deletes print `{"id": ..., "deleted": true}` (`name` for `api-keys delete`), and
  `link-api-key` / `unlink-api-key` print `{"unique_endpoint_name", "api_key_name", "linked"}`;
- cancels print `{"id": ..., "cancellation_requested": true}`;
- downloads print `{"files": [...]}`, the files written;
- `feedback` prints `{"submitted": true}`.

An error prints `{"error": "..."}` and exits 1. It is not registered on `auth`, `signup`,
`logout`, `access-token`, `update`, `docs` or `skill`.

Without `--output json` a read prints a panel for a human reader. Parse the JSON form.

### Supplying files

The CLI does the presigned-URL exchange that the API backend does by hand. `--data <dir>` names
a directory, and the CLI uploads the files in it by name:

| Command | Required in `--data <dir>` | Optional |
|---|---|---|
| `distil traces upload` | `traces.jsonl` | none |
| `distil dataset create` | `config.yaml`, `job_description.json` | `train.jsonl`, `test.jsonl`, `traces.jsonl`; a missing one is stored as an empty split. With `--data` also `tools.py`, `test_rollout_specs.jsonl`, `train_rollout_specs.jsonl`, the two `turn_by_turn_*.jsonl` files and every file under `tools_data/`, when the directory holds them |
| `distil slm create` | `model.tar`, `config.yaml` | none |

`config.yml` is accepted for `config.yaml`. The per-file flags (`--traces`, `--train`, `--test`,
`--config`, `--job-description`, `--model`) replace one path each, and combining them with
`--data` is refused; with per-file flags, `dataset create` needs `--config` and
`--job-description` and any of the other three. `tools.py`, `tools_data/`, the scenario files and the turn-by-turn files travel only with `--data`. Only
the files given are uploaded: the platform reads a missing data file as "this Dataset has none
of this kind". A file named but not found is reported before anything uploads.

`dataset create --data` uploads every file under `<dir>/tools_data/` at its path relative to `tools_data/`, and skips `__pycache__` directories and files whose names start with a dot. The API checks the files with the platform's rules when it creates the dataset (`../tools-py-contract.md` § File): a `tools.py` next to them, at most 1,000 files and 64 MiB, and no `.py` file. If a file breaks a rule, `dataset create` fails and names the reason. A SQLite file in WAL mode is rejected later, when a job loads the dataset.

The download commands write these same names, and `dataset download` writes the files of `tools_data/` at their relative paths, so a downloaded directory is accepted unchanged
by `dataset create --data`. That is how a change to the rows is made, since no override reaches
the data. Pass `--parent <dataset-id>` with the id of the downloaded Dataset to keep the chain:
the new Dataset's `parent_dataset_id` is that id, its `operation` stays `direct_upload`, and
nothing else is taken from the parent. Without it the new Dataset has no parent. The parent must be one of your Datasets, in any status;
an unknown id exits 1 and creates no Dataset. `--parent` works with `--data` and with the
per-file flags.

`distil dataset create-from-traces` takes `--config` and `--job-description` as required
inputs, because a PreparedTraces holds neither file. `distil slm create --data <dir>` registers
an existing `model.tar` and `config.yaml` as an SLM; it does not train one.

## Billing

```bash
distil billing balance
# Balance: $187.60
```

`--output json` returns `{"balance": {"usd": 187.6, "label": "$187.60"}}`. `distil billing
manage` opens the billing page, https://app.distillabs.ai/billing, in the browser, where the user
adds funds; when no browser opens, it prints the URL.

The commands that start a billed job take `--dry-run`: `teacher-evaluation
create-from-dataset`, `student-evaluation create-from-dataset`, the six `dataset` expand commands (`relabel-traces-*`, `rollout-simulation-*`,
`generate-synthetic-data-*`), `slm create-from-dataset` and `deployment create-from-slm`. It
prices the job and starts nothing. It combines with `--config` and `--job-description`, so
price the exact submission:

```bash
distil slm create-from-dataset --dry-run --config sweep/student.yaml <dataset-id>
# Dry run, nothing was started.
# Estimated Cost:                         $12.40
# Balance:                                $187.60
# SFT Training Tokens:                    4,812,000 (medium tier)
```

Each line names the student's tier, or for a teacher job the model it's priced as, such as
`(zai.glm-5.3)` for `zai.glm-5.3-high-thinking`, with a thinking variant's tokens counted
2 or 4 times. A warning follows when the balance does not cover the price. With `--output json` it prints
the estimate instead of an entity:

```json
{"charges": [{"event": "sft_training_tokens", "pricing_group": "medium", "quantity": 4812000}],
 "price": {"usd": 12.4, "label": "$12.40"},
 "balance": {"usd": 187.6, "label": "$187.60"}, "sufficient_balance": true}
```

What each job is charged for: `../billing.md`.

## Creating the job inputs

### The traces object

```bash
distil traces upload --traces traces.jsonl                          # prints the PreparedTraces id
distil traces create-from-inference-endpoint <unique-endpoint-name> # prints the PreparedTraces id
distil traces list --output json
```

`traces upload` checks only that the file is there. A malformed trace fails the first expand
that reads it, and the job log names the cause. Which endpoint records `create-from-inference-
endpoint` includes, and when: `../inference-endpoints.md` § From records to a traces object.

### The Dataset

From a traces object, with the config and the job description written first:

```bash
distil dataset create-from-traces --config input/config.yaml \
  --job-description input/job_description.json <traces-id>         # prints the Dataset id
```

No job runs: the traces are copied, train and test are empty, and the Dataset is ready at
once. The trace file's shape must match `trace_processing.observation_format` in the config
(`../data-preparation/traces.md`): `langfuse` for a traces object from an endpoint. A
`traces.jsonl` downloaded from such a traces object uploads again with `dataset create
--traces` and the same `langfuse` setting, which is how a test set is put next to new
endpoint traces in one Dataset.

From files on disk (`../data-preparation/overview.md`), any subset of the three data files:

```bash
distil dataset create --data input          # Upload successful. Dataset ID: <id>
distil dataset create --config input/config.yaml \
  --job-description input/job_description.json --traces traces.jsonl --test test.jsonl
```

`dataset create` validates the bundle before creating anything: the files are parsed exactly
as the jobs will parse them, and an invalid bundle exits 1 with the reason on stderr and
creates nothing (a file missing from the directory is caught locally; an invalid config or a
row in the wrong shape comes back from the platform with the row named).

## Submitting jobs

Every job is created by naming the id of its parent. Nothing uploads, because the parent's files
are already on the platform.

### Relabel traces

```bash
distil dataset relabel-traces-test --output json <dataset-id> | jq -r .id     # the new Dataset
distil dataset relabel-traces-train --output json <dataset-id> | jq -r .id
distil dataset status --output json <new-dataset-id> | jq -r .status
```

The count comes from `trace_processing.num_test_relabelled` or `num_train_relabelled` in the
parent's config, or from the override (§ Overrides). A smoke is an override that sets it to 128
(`../platform.md` § Smoke runs):

```bash
distil dataset relabel-traces-test --output json \
  --config relabel/smoke-1/config.yaml <dataset-id> | jq -r .id
```

### Synthetic data generation

```bash
distil dataset generate-synthetic-data-train --output json <dataset-id> | jq -r .id
distil dataset generate-synthetic-data-test --output json <dataset-id> | jq -r .id
distil dataset generate-synthetic-data-train --output json \
  --config synthgen/smoke-2/config.yaml <dataset-id> | jq -r .id
```

The target comes from `synthgen.train_generation_target` or `test_generation_target` in the
parent's config, or from the override; a smoke's override sets it to 128.

### Overrides

Nine creates accept `--config <file>` (`-c`) and `--job-description <file>`: the six expand
commands, `teacher-evaluation create-from-dataset`, `student-evaluation create-from-dataset`
(`--config` only without `--slm`) and `slm create-from-dataset`. Both flags are
optional and independent; an omitted one is inherited from the parent. Each file replaces the
parent's whole (`../platform.md` § Overrides), so read the parent's file, edit it, and send it
back:

```bash
distil dataset download-metadata -d synthgen/smoke-1 <dataset-id>   # free
# edit synthgen/smoke-1/config.yaml
distil dataset generate-synthetic-data-train --output json \
  --config synthgen/smoke-1/config.yaml <dataset-id> | jq -r .id
```

`dataset download-metadata` writes `config.yaml` and `job_description.json` and nothing else.
The config of a Dataset written by an expand is fully expanded: every default written out, keys
sorted, comments dropped. A Dataset from `dataset create --data` returns its config as uploaded;
one from `dataset create-from-traces` returns it normalised (comments dropped).

A config with a `base` section but no `synthgen` or `tuning` section is accepted, and those
sections take their defaults with no error: against a parent with `train_generation_target: 512`
and a list of `mutators`, a base-only override runs with `train_generation_target: 1000` and
no mutators. A config without a `base` section is refused with `Invalid config: ... base Field
required`.

To check what a submission ran with, read the new Dataset's config back and compare:

```bash
distil dataset download-metadata -d check <new-dataset-id>
diff synthgen/smoke-1/config.yaml check/config.yaml
```

### Teacher evaluation

```bash
distil teacher-evaluation create-from-dataset --output json <dataset-id> | jq -r .id
distil teacher-evaluation status --output json <teacher-evaluation-id> | jq -r .status
```

A different teacher is a config override and different judge instructions a job-description
override, both on the same Dataset:

```bash
distil dataset download-metadata -d te/iter-2 <dataset-id>
# te/iter-2/config.yaml           → base.teacher_model_name
# te/iter-2/job_description.json  → llm_as_a_judge_instructions
distil teacher-evaluation create-from-dataset --output json \
  --config te/iter-2/config.yaml \
  --job-description te/iter-2/job_description.json <dataset-id> | jq -r .id
```

### Model training

```bash
distil slm create-from-dataset --output json <dataset-id> | jq -r .id
distil slm status --output json <slm-id> | jq -r .status
```

Training takes its config from the Dataset. A sweep is one submission per config against the
same Dataset. On an account that runs several jobs at once, submit them together:

```bash
distil dataset download-metadata -d sweep <dataset-id>
# copy sweep/config.yaml once per student, changing base.student_model_name in each

for config in sweep/student-*.yaml; do
  distil slm create-from-dataset --output json --config "$config" <dataset-id> | jq -r .id
done
```

On an account that runs one job at a time, submit each config when the one before has ended
(§ Wait for a job). Which kind of account it is: `../billing.md` § Several jobs at once.

A smoke trains one epoch on an uploaded Dataset of the longest rows (`../platform.md` § Smoke
runs). Build it once per Dataset, then train on it with each student's config, set to
`tuning.num_train_epochs: 1`. Copy `references/scripts/smoke_data.py` into the project root once. It
keeps the 128 longest rows of `train.jsonl` and `turn_by_turn_train.jsonl` and the 32 longest of
`test.jsonl` and `turn_by_turn_test.jsonl` (training reads the turn-by-turn files when they have
rows), and removes `traces.jsonl`, which training does not read:

```bash
distil dataset download -d smoke-data <dataset-id>                    # free
python3 smoke_data.py smoke-data
distil dataset create --data smoke-data       # Upload successful. Dataset ID: <smoke-dataset-id>

# edit smoke-qwen3.5-4b/config.yaml from the student's config: tuning.num_train_epochs: 1
distil slm create-from-dataset --output json \
  --config smoke-qwen3.5-4b/config.yaml <smoke-dataset-id> | jq -r .id
```

## Monitor

```bash
distil <group> status --output json <id> | jq -r .status
distil <group> logs --output json <id> | jq -r .logs
distil <group> list --output json
```

`status` answers `{"status": "JOB_RUNNING"}`; the values and what they mean:
`../platform.md` § Job status. A Dataset that no job produced (an upload, or one from traces)
answers `JOB_SUCCESS` at once and has empty logs. Deployments answer
`{"deployment_status": …, "endpoint_status": …}` with no `status` field, so read
`.deployment_status` for them.

Read the `status` field, not the exit code: a status command that reaches the platform exits 0
whatever the job did. Creates and downloads report through the exit code: a rejected bundle, an
invalid config or a download of something not produced yet exits 1 with the reason on stderr
(`Dataset <id> is not ready. Its job status is JOB_RUNNING.`). With `--output json` an error is
printed to stdout as `{"error": …}` and the command exits 1, so `| jq -r .id` prints `null`:
check the exit code.

`logs` returns `{"logs": "…"}`, the whole job log as one string. It fills while the job runs;
in the first seconds it reads `No logs for this dataset.`

`list` returns one object per entity, newest first, with `id`, `created_at` and the parent's id
under its own key (`dataset_id`, `slm_id`, and so on). A Dataset also carries its `operation`
and its parent as `parent_dataset_id` or `parent_prepared_traces_id`; a PreparedTraces its
`source`. `dataset show <id>` prints the same for one Dataset, plus its status (`JOB_SUCCESS` at once
for a Dataset no job produced). `list` recovers a lost id, and `show` walks a chain back to its root.

**Job logs.**

```bash
distil dataset logs --output json <dataset-id> | jq -r .logs
distil slm logs --output json <slm-id> | jq -r .logs
```

The job log of an expand says how many rows were dropped and why. With
`synthgen.validation_instructions` set, it has lines such as `Synthetic example LLM
validation: 94/103 accepted` (`../configuration.md` § LLM validation).

**Training metrics.** The job log of a training run writes one line per logged step with the
loss, learning rate, gradient norm, token accuracy and epoch, and at the end one line with the
run's `train_loss`. Training metrics come only from this log; the student's scores come from a
student evaluation (`../../jobs/student-evaluation.md`). To read the training metrics, copy
`references/scripts/training_metrics.py` into the project root once, and pipe a log into that
copy, while the job runs or after it finished:

```bash
distil slm logs --output json <slm-id> | jq -r .logs | python training_metrics.py
```

```text
99 logged steps, last at 2026-12-18 13:47:15Z, epoch 3.982
epoch   steps  loss        learning_rate  grad_norm   mean_token_accuracy
0.362   9      0.2223      4.787e-05      1.088       0.9317
0.7643  10     0.1584      4.258e-05      0.6282      0.945
…
3.982   10     0.03776     2.374e-07      1.03        0.9856
finished: train_loss 0.1022, train_runtime 2451s
```

It splits the logged steps into up to ten slices in order and prints each slice's mean, with the
learning rate at the slice's end; the `finished` line appears once training is over. Loss and
accuracy are on the train set, so a falling loss shows the student learning, not generalizing.
`python training_metrics.py --all <log-file>` prints every step as one JSON object with all
the keys the trainer logged, for a plot or a closer look. A log the CLI streamed twice repeats
lines, and the script counts each step once. It exits 1 with `no training steps in the log yet`
before the first step.

### Wait for a job

One loop waits for every job. Copy `references/scripts/poll.sh` into the project root once, and run
that copy as `bash poll.sh <group> <id>`, where `<group>` is `dataset`, `teacher-evaluation`,
`student-evaluation`, `slm` or `deployment`:

```bash
bash poll.sh slm <slm-id>
# JOB_SUCCESS
```

It reads the status once a minute. Only `JOB_SUCCESS`, `JOB_FAILURE` and `JOB_STOPPED` end it
(`../platform.md` § Job status). Every other status, a status read that fails and an empty
answer keep it polling. It stops itself after about 8 minutes, so one run fits in one agent tool
call. It prints the last status and exits 0 on `JOB_SUCCESS`, 1 on `JOB_FAILURE` or
`JOB_STOPPED` (read the `logs` next), and 2 when it stopped with the job still running: run it
again until it exits 0 or 1.

A job that takes hours (`../platform.md` § Job status) is many runs of the loop. Record the id in
the run log before the first run and the last status after each one, and tell the user where the
job is between runs. After each run that exits 2, give them one line, not the loop's output: the
status, the time since you submitted, and what the job log shows when it is cheap to read (§ Job
logs). For example: "Generation is still running, 25 minutes in."

With several jobs, such as a sweep or the evaluations of `../../playbooks/target-and-noise.md`,
run one loop per job and tell the user about each job as it ends, with its result, rather than once when
all have ended: "The 4B model finished training: 0.90 on the test set. The 0.8B is still
training."

### Cancel a job

A teacher evaluation, a student evaluation, a dataset expansion (relabelling, synthetic data
generation or rollout simulation) or a training can be cancelled any time before it finishes. Cancel only when the user asks for it or agrees to
it: the job's work is lost.

```bash
distil teacher-evaluation cancel --force --output json <teacher-evaluation-id>
distil student-evaluation cancel --force --output json <student-evaluation-id>
distil dataset cancel --force --output json <dataset-id>
distil slm cancel --force --output json <slm-id>
```

Always pass `--force`. Without it the command asks for confirmation, and with no terminal to
answer it exits 1 with `Cannot confirm in a non-interactive terminal`. The job doesn't stop at
once: run `poll.sh` until it exits 1 with `JOB_STOPPED`, and record that in `run.md`. Cancelling
a job that has already finished, or a Dataset no job produced, exits 1 with the reason. A job
cancelled within 30 minutes of submitting it is refunded in full (`../billing.md`).
Deployments can't be cancelled; `distil deployment delete` shuts one down.

## Output layout

What each entity produces, and when: `../platform.md` § What each entity produces.

| Entity | Metrics | Data files | Config + job description | Predictions |
|---|---|---|---|---|
| PreparedTraces | none | `traces download` | none | none |
| Dataset | `dataset metrics` (byte sizes) | `dataset download` | `dataset download-metadata` | none |
| TeacherEvaluation | `teacher-evaluation metrics` | none | `teacher-evaluation download-metadata` | `teacher-evaluation download-predictions` |
| StudentEvaluation | `student-evaluation metrics` | none | `student-evaluation download-metadata` | `student-evaluation download-predictions` |
| SLM | none | `slm download` | `slm download-metadata` | none |
| Deployment | none | none | none | none |

Every command that writes a directory takes `--destination <dir>` (`-d`) and otherwise names one
after the entity: `<id>-traces`, `<id>-data`, `<id>-slm`, `<id>-metadata`. The commands that
write a single file (the `*-predictions` downloads, `inference-endpoint download-traces` and
`download-traces-export`) take `--file-name <path>`; all but `traces download-predictions`
also take `-d` as its alias. The `*-predictions` downloads default to
`<id>-<kind>-predictions.jsonl` in the current directory. Downloads overwrite what is there. A
download before the job has produced its output names the state (`SLM is still training`, or
`SLM is waiting for compute resources to be provisioned` while it is `JOB_PENDING`) and exits 1.

### Reading a Dataset

```bash
distil dataset download -d data <dataset-id>                          # free
wc -l data/train.jsonl data/test.jsonl data/traces.jsonl
distil dataset metrics --output json <dataset-id>
# {"train_data_size_bytes": …, "test_data_size_bytes": …, "traces_size_bytes": …}
```

`dataset download` writes every file the Dataset holds (`../data-preparation/overview.md` § The Dataset directory); an empty split is an empty file. The rows of a split are the parent's rows followed by the ones the expand
added; to see only the new rows, download the parent too and diff.

## Fetch metrics

```bash
distil teacher-evaluation metrics --output json <teacher-evaluation-id> | jq .teacher_performance
# {"rouge": 0.91, "tool_call_equivalence": 1, "binary_tool_call": 1, "staged_tool_call": 1, "llm-as-a-judge": 0.82, "llm-as-a-judge-reference-free": 0.86}

distil student-evaluation metrics --output json <student-evaluation-id> | jq .student_performance

distil teacher-evaluation download-predictions <teacher-evaluation-id>
distil student-evaluation download-predictions <student-evaluation-id>
```

Both `download-predictions` commands write `<id>-<kind>-predictions.jsonl` into the current
directory, whatever the run directory is. Run them from the directory the file belongs in, or
give the path with `--file-name`.

Without `--output json`, `metrics` prints every metric, `llm-as-a-judge-reference-free`
included. The `*_performance` object maps
metric name to score (`../evaluation-metrics.md` § Turn-by-turn metrics). A metric the run did not compute is `null`
rather than absent, so filter nulls before averaging.

Two things about a predictions file:

- It is JSONL, one line per assistant turn of a test row, with `prompt`, `completion`,
  `prediction` and that turn's score under each metric name. `prompt` is the test row's
  messages up to that turn, system message first, and `completion` and `prediction` are
  assistant messages. A row with three assistant turns gives three lines; match lines across
  files on `prompt` without its system message (`../group-scoring.md` § 4). Read one line and
  work from what is there.
- Download predictions from the base and tuned student evaluations separately.

## Fetch model artifacts

```bash
distil slm download --destination model <slm-id>
```

Writes `model.tar` and `config.yaml`. The tarball's contents: `../deployment.md` § Artifacts.
The command checks free disk space before it starts writing.

### The inference client on its own

```bash
distil slm download-metadata --destination model <slm-id>
# model/config.yaml, model/job_description.json, model/model_client.py
```

A few kilobytes instead of the tarball; `model_client.py` is there once the SLM reaches
`JOB_SUCCESS`. How to use the client: `../deployment.md`.

## Reuse the data for training-only runs

Retrain the same Dataset under a new config; nothing is downloaded or regenerated:

```bash
distil dataset download-metadata -d retrain <dataset-id>
# in retrain/config.yaml, under tuning:
#   num_train_epochs: 6
distil slm create-from-dataset --output json --config retrain/config.yaml <dataset-id> | jq -r .id
```

## Inference endpoints

How endpoints behave: `../inference-endpoints.md`.

```bash
distil inference-endpoint create --name <prefix> --fallback-model <owner/model>
distil inference-endpoint create-from-deployment --name <prefix> --fallback-model <owner/model> <deployment-id>
distil inference-endpoint list --output json
distil inference-endpoint show --output json <unique-endpoint-name>
distil inference-endpoint link-api-key <unique-endpoint-name> <key-name>
distil inference-endpoint unlink-api-key <unique-endpoint-name> <key-name>
distil inference-endpoint download-traces <unique-endpoint-name>
distil traces create-from-inference-endpoint <unique-endpoint-name>
```

### Deploy an SLM

```bash
distil deployment create-from-slm --output json <slm-id> | jq -r .id
distil deployment status --output json <deployment-id> | jq -r .deployment_status
distil deployment delete <deployment-id>
```

Wait for `deployment_status` to reach `JOB_SUCCESS` with `bash poll.sh deployment
<deployment-id>` (§ Wait for a job) before creating the endpoint; `create-from-deployment`
refuses earlier with `Deployment is not ready`. After
`deployment delete`, `deployment_status` stays `JOB_SUCCESS`; `endpoint_status` reading
`stopped` confirms the deployment is down.

### Create an endpoint

```bash
distil inference-endpoint create --name support --fallback-model "openai/gpt-4.1-mini"
# Endpoint Name:   support-yeOdAS
# Endpoint:        https://inference.distillabs.ai/v1/chat/completions

distil inference-endpoint create-from-deployment --output json --name support-slm \
  --fallback-model "openai/gpt-4.1-mini" <deployment-id> | jq -r .unique_endpoint_name
# support-slm-Qk3bZ1
```

`create` makes a collecting endpoint, `create-from-deployment` a serving one. `--name` is the
prefix; record the unique endpoint name the command prints. `--fallback-model` is an OpenRouter
slug in `owner/model` form. `--trace-sample-rate <0-1>` sets the fraction of calls recorded,
default 1; `show` reports it as `trace_sampling_rate`.

`create` also takes `--primary-url` and `--primary-api-key`, which connect a model already
deployed elsewhere as the primary. The workflow does not use them.

### Keys

```bash
distil api-keys create <key-name> > /dev/null   # writes <key-name>.json
distil api-keys list --output json
distil api-keys delete <key-name>
```

`create` prints the secret once and writes `<key-name>.json` into the current directory, with
the fields `id`, `name`, `message` and `secret`; the key itself is `secret`. Send the command's
output to `/dev/null` so the secret stays out of the transcript; the file keeps it, and
`jq -r .secret <key-name>.json` reads it into a variable or a request without printing it.
`--no-file` skips the file, for a key that goes straight into a secret store. Never print the
secret, or write it into the transcript or the run log; name the file instead.

### The call the application makes

```bash
curl https://inference.distillabs.ai/v1/chat/completions \
  -H "Authorization: Bearer <api-key>" \
  -H "Content-Type: application/json" \
  -d '{"model": "support-yeOdAS", "messages": [{"role": "user", "content": "Say hi."}]}'
```

`model` carries the unique endpoint name; the rest is an ordinary chat completions request. A
trained model behind a serving endpoint is queried with its own client:

```bash
distil slm download-metadata -d model <slm-id>
uv run model/model_client.py --base-url https://inference.distillabs.ai/v1 \
  --api-key <endpoint-api-key> --model support-slm-Qk3bZ1 \
  --conversation '[{"role": "system", "content": "<system prompt>"}, {"role": "user", "content": "…"}]'
```

### Download the traces

```bash
distil inference-endpoint download-traces <unique-endpoint-name>                  # last day, newest 1000
distil inference-endpoint download-traces --from-start-time 2026-09-01 --all <unique-endpoint-name>
distil inference-endpoint download-traces --count 5000 <unique-endpoint-name>     # -c
distil inference-endpoint download-traces --file-name raw-traces.jsonl <unique-endpoint-name>
```

Writes JSONL, one record per call, to `<unique-endpoint-name>-traces.jsonl` unless `--file-name`
says otherwise. `--from-start-time` and `--to-start-time` take an ISO 8601 date or date-time;
the default window is the last day. Within it, `--count` caps the records (default 1000) and
`--all` takes every one; passing both is refused. With no records in the window, no file is
written.

The file is endpoint records, not a trace file: convert it per
`../data-preparation/traces.md` § From an inference endpoint, then upload the result with
`distil traces upload --traces` or `distil dataset create --traces`.

### Traces from an endpoint

```bash
distil traces create-from-inference-endpoint <unique-endpoint-name>
# Prepared traces created. ID: <traces-id>
```

Creates a PreparedTraces from the endpoint's records; the platform pulls them, so nothing is
downloaded or converted. The next step is `dataset create-from-traces` with a config whose
`trace_processing.observation_format` is `langfuse`. Which records it includes, and when:
`../inference-endpoints.md` § From records to a traces object.

## Product feedback for distil labs

```bash
distil feedback "$(cat <<'EOF'
{"actor": "agent", "agent": "Claude Code 2.1.3", "model": "claude-opus-5-5", "sentiment": "positive", "phase": "3 Test set", "message": "..."}
EOF
)"
# Feedback sent. Thank you!
```

Sends one report to the distil labs team as text, here a JSON string. The quoted heredoc passes the
JSON through unchanged, apostrophes and `$` included. The CLI adds the time, its own and the
skill's version, the signed-in user and the platform, so the report needs none of them. It needs a
signed-in session like any other command. If `feedback` is an unknown command, the CLI predates
it: `distil update`.

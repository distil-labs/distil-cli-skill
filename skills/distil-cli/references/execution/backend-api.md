# Execution Backend: distil labs API

How platform jobs run through the REST API. Every job's result is an
entity created through the REST API, and every entity is created either by staging files or
by running a job over the entity before it. The prerequisites are a distil labs account and the
`distil` CLI signed in to it, because the CLI mints the access tokens. There is no API route that
creates an account: sign up with `distil signup`.

`cli.md` is the default backend and this one is the alternative. Take it when the user
prefers it, or when the work is already scripted in Python. `README.md` § Choose the backend
decides between them, and the choice goes in the run log.

Contents:

- Prerequisites
- Preamble
- The entity model (supplying files)
- Billing
- Creating the job inputs (the traces object, the Dataset, the SLM from staged files)
- Submitting jobs (relabel traces, synthetic data generation, overrides, teacher evaluation,
  model training)
- Monitor (wait for a job)
- Output layout (reading a Dataset)
- Fetch metrics
- Fetch model artifacts (the inference client on its own)
- Reuse the data for training-only runs (deploy an SLM)
- Inference endpoints (create an endpoint, keys, the call the application makes, read the
  traces, export the traces to a file, traces from an endpoint, serve the student behind an
  endpoint)
- Product feedback for distil labs

## Prerequisites

```bash
pip install requests pyyaml
distil whoami                                        # prints the current user
```

Install the CLI and sign in per `README.md` § Set up the CLI. The API is
`https://api.distillabs.ai` and takes a bearer token from `distil access-token`, which refreshes
the CLI session and prints a new access token each time it runs. Override the URL for
development, with a CLI signed in to the same environment:

```bash
export DL_PLATFORM_URL=https://api-dev.distillabs.ai
```

Access tokens are short-lived, so the preamble below fetches a token per request rather than
holding one. `pyyaml` is needed because a config
is read back as `config.yaml` text and sent as a JSON object.

## Preamble

Every snippet in this file assumes this block.

```python
import json
import os
import subprocess
import time
from pathlib import Path

import requests
import yaml

PLATFORM_URL = os.getenv("DL_PLATFORM_URL", "https://api.distillabs.ai")
POLL_INTERVAL_SECONDS = 60
POLL_BUDGET_SECONDS = 8 * 60

# A staging response names each file by extension; a create body names it by
# field. These maps are the only place that difference is spelled out.
DATASET_FIELDS = {
    "config": "config_yaml",
    "job_description": "job_description_json",
    "train_data": "train_data_jsonl",
    "test_data": "test_data_jsonl",
    "traces": "traces_jsonl",
    "tools_py": "tools_py",
    "test_rollout_specs": "test_rollout_specs_jsonl",
    "train_rollout_specs": "train_rollout_specs_jsonl",
    "turn_by_turn_train": "turn_by_turn_train_jsonl",
    "turn_by_turn_test": "turn_by_turn_test_jsonl",
}
PREPARED_TRACES_FIELDS = {"traces_jsonl": "traces_jsonl"}
SLM_FIELDS = {"model": "model_tar", "config": "config_yaml"}


def auth():
    """Tokens are short-lived, so this is called per request rather than cached. A failure carries the CLI's message,
    such as `Not logged in or session expired`."""
    result = subprocess.run(
        ["distil", "access-token"], capture_output=True, text=True
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip())
    return {"Authorization": f"Bearer {result.stdout.strip()}"}


def raise_with_body(response):
    """raise_for_status hides the response body, which is where validation
    errors live. Print it before raising."""
    try:
        response.raise_for_status()
    except requests.exceptions.HTTPError:
        print(f"{response.status_code}: {response.text[:2000]}")
        raise


def get(path):
    response = requests.get(f"{PLATFORM_URL}{path}", headers=auth())
    raise_with_body(response)
    return response.json()


def post(path, body):
    response = requests.post(
        f"{PLATFORM_URL}{path}",
        data=json.dumps(body),
        headers={"content-type": "application/json", **auth()},
    )
    raise_with_body(response)
    return response.json()


def stage(staging_route, files, fields, tools_data=None):
    """PUT each local file to its presigned URL and return the create body.
    Only the files given are staged and named: a Dataset file left out is an
    empty split. `tools_data` is a local tools_data/ directory. Its files go
    to the one presigned POST of the same staging response, and the create
    body does not name them."""
    urls = get(staging_route)
    body = {}
    for field, filepath in files.items():
        url = urls[fields[field]]
        put = requests.put(url, data=Path(filepath).read_bytes())
        put.raise_for_status()
        body[field] = url
    if tools_data is not None:
        upload = urls["directory_uploads"]["tools_data"]
        root = Path(tools_data)
        for path in sorted(root.rglob("*")):
            relative = path.relative_to(root)
            hidden = any(part.startswith(".") or part == "__pycache__" for part in relative.parts)
            if path.is_file() and not hidden:
                key = upload["key_prefix"] + relative.as_posix()
                response = requests.post(
                    upload["url"],
                    data={**upload["fields"], "key": key},
                    files={"file": path.read_bytes()},
                )
                raise_with_body(response)
    return body


def metadata_url(collection, entity_id, field):
    """Presigned URL for a parent's config or job description.

    For a Dataset an expand produced, download-metadata fills these only
    once its job has finished; while it runs, both are null. Raise something that names the
    entity and its status, because passing the null on to requests.get
    fails with "Invalid URL 'None': No scheme supplied", which names
    neither and sends you hunting for a bug in your URL building.
    """
    url = get(f"/{collection}/{entity_id}/download-metadata")[field]
    if url is None:
        status = get(f"/{collection}/{entity_id}/status")["status"]
        raise RuntimeError(
            f"{collection}/{entity_id}: {field} is not available yet "
            f"(status {status}). Wait for JOB_SUCCESS before reading it."
        )
    return url


def config_of(collection, entity_id):
    """Fetch a parent's whole config as a dict.

    An override replaces the config rather than merging into it, so every
    override starts here: fetch, edit one field, send the whole thing back.
    """
    response = requests.get(metadata_url(collection, entity_id, "config_url"))
    response.raise_for_status()
    return yaml.safe_load(response.text)


def job_description_of(collection, entity_id):
    """Fetch a parent's whole job description as a dict. Same rule as
    config_of: it is replaced wholesale, not merged."""
    response = requests.get(
        metadata_url(collection, entity_id, "job_description_url")
    )
    response.raise_for_status()
    return response.json()


def balance():
    """The account balance: {"usd": 187.6, "label": "$187.60"}."""
    return get("/billing/balance")["balance"]


def price(path, body):
    """Price a billed job without starting it: the same POST and body, with
    ?dry_run=true. Returns charges, price, balance and
    sufficient_balance."""
    return post(f"{path}?dry_run=true", body)


def poll(collection, entity_id, status_field="status"):
    """Read the job's status once a minute for at most POLL_BUDGET_SECONDS.
    Return JOB_SUCCESS, raise with the tail of the job log on JOB_FAILURE or
    JOB_STOPPED, and return None when the job is still running at the end:
    call it again. A status read that fails counts as still running."""
    deadline = time.time() + POLL_BUDGET_SECONDS
    while time.time() < deadline:
        try:
            status = get(f"/{collection}/{entity_id}/status").get(status_field)
        except (requests.exceptions.RequestException, RuntimeError) as error:
            status = f"status read failed ({error})"
        if status == "JOB_SUCCESS":
            return status
        if status in ("JOB_FAILURE", "JOB_STOPPED"):
            logs = get(f"/{collection}/{entity_id}/logs")["logs"]
            raise RuntimeError(f"{collection}/{entity_id} {status}:\n{logs[-4000:]}")
        print(f"{collection}/{entity_id}: {status}", flush=True)
        time.sleep(POLL_INTERVAL_SECONDS)
    print(f"{collection}/{entity_id}: still running after {POLL_BUDGET_SECONDS}s", flush=True)
    return None
```

## The entity model

The routes for each job. What the entities are and how they chain: `../platform.md`
§ Entities and jobs. The `Override` column says whether a job's configuration can be varied at
submission. See § Overrides.

| Job | Entity | Submit | Read | Override |
|---|---|---|---|---|
| (job input) | PreparedTraces | `POST /prepared-traces`, from a staged `traces.jsonl` or an endpoint's name | `GET /prepared-traces[/<id>]`, `GET /prepared-traces/<id>/download` | no config of its own |
| (job input) | Dataset | `POST /datasets` from staged files, or `POST /datasets/from-prepared-traces` with a config and a job description inline | `GET /datasets[/<id>]`, `GET /datasets/<id>/{status,logs,metrics,sample,download,download-metadata}` | staged files only |
| relabel-traces | Dataset → Dataset | `POST /datasets/from-datasets` with `operation: relabel_traces_{train,test}` | same | yes |
| synthetic-data-generation | Dataset → Dataset | `POST /datasets/from-datasets` with `operation: generate_synthetic_data_{train,test}` | same | yes |
| rollout-simulation | Dataset → Dataset | `POST /datasets/from-datasets` with `operation: rollout_simulation_{train,test}` | same | yes |
| teacher-evaluation | TeacherEvaluation | `POST /teacher-evaluations` with `from_dataset_id`, and `evaluation_type: rollout` to roll out the test rollout specs instead of the default `turn_by_turn` | `GET /teacher-evaluations[/<id>]`, `GET /teacher-evaluations/<id>/{status,logs,metrics,download-metadata}` | yes |
| student-evaluation | StudentEvaluation | `POST /student-evaluations` with `from_dataset_id`, and `slm_id` to evaluate a trained SLM instead of the base student, and `evaluation_type: rollout` to roll out the test rollout specs instead of the default `turn_by_turn` | `GET /student-evaluations[/<id>]`, `GET /student-evaluations/<id>/{status,logs,metrics,download-metadata}` | job description; config only without `slm_id` |
| model-training | SLM | `POST /slms/from-datasets`, or `POST /slms` from a staged tarball | `GET /slms[/<id>]`, `GET /slms/<id>/{status,logs,download,download-metadata}` | yes |
| inference-endpoint | Deployment, InferenceEndpoint | `POST /deployments/from-slms`, then `POST /inference-endpoints` with the deployment as `primary`; or `POST /inference-endpoints` with no primary | `GET /deployments/<id>/{status,endpoint,logs}`, `DELETE /deployments/<id>`, `GET /inference-endpoints[/<name>]` | no config of its own |

Seed datasets, training datasets and 410 responses: `../migrating-old-entities.md`.

### Supplying files

Staging files is a three-step exchange: `GET /staging-<kind>-s3-urls` returns a presigned PUT
URL per file, each file is PUT to its URL, and those URLs are posted back as the create body.
`stage()` in the preamble does all three. The staging response names a file by extension
(`train_data_jsonl`) while the create body names it by field (`train_data`), and the maps in
the preamble are the only place that mapping is spelled out.

`GET /staging-datasets-s3-urls` also returns `directory_uploads["tools_data"]`: one presigned POST for the whole `tools_data/` directory, with `url`, `fields` and `key_prefix`. For each file, send a form POST to `url` with `fields`, `key` set to `key_prefix` plus the file's path relative to `tools_data/` (for example `db/shop.db`), and the file last. The create body has no field for the directory: the platform takes the files from the staging location of the same response.

`download-metadata` returns presigned URLs for an entity's `config.yaml` and
`job_description.json`. `GET /slms/<id>/download-metadata` returns a third
field, `model_client_url`. A PreparedTraces has no config or job description.

## Billing

`balance()` reads the balance. `price()` posts a billed job's body with `?dry_run=true`,
which prices it and starts nothing. The billed routes are `POST /teacher-evaluations`,
`/student-evaluations`, `/datasets/from-datasets`, `/slms/from-datasets` and `/deployments/from-slms`. Price the exact body the submission
will send, overrides included:

```python
estimate = price("/slms/from-datasets", {"from": dataset_id, "config": config})
# {"charges": [{"event": "sft_training_tokens", "pricing_group": "medium", "quantity": 4812000}],
#  "price": {"usd": 12.4, "label": "$12.40"},
#  "balance": {"usd": 187.6, "label": "$187.60"}, "sufficient_balance": True}
if not estimate["sufficient_balance"]:
    ...  # tell the user the price and the balance, and ask them to add funds
```

A charge's `pricing_group` is the student's tier (`low`, `medium` or `high`) for training and deployment.
For `teacher_eval_tokens`, `rollout_eval_tokens`, `relabel_tokens` and `synth_data_tokens` it's
the model the teacher is priced as, such as `"zai.glm-5.3"` for `zai.glm-5.3-high-thinking`, and
`quantity` counts a thinking variant's tokens 2 or 4 times when it costs 2 or 4 times as much.

`usd` is the exact amount. `label` is rounded to the cent for display: up for the price, down
for the balance.

A submission the balance does not cover fails 402 with
`This job costs $12.40 and your balance doesn't cover it. Please top up to start it.` and
creates nothing. What each job is charged for: `../billing.md`.

## Creating the job inputs

### The traces object

```python
body = stage("/staging-prepared-traces-s3-urls", {"traces_jsonl": "traces.jsonl"}, PREPARED_TRACES_FIELDS)
prepared_traces_id = post("/prepared-traces", body)["id"]
```

The create checks only that the file is there. A malformed trace fails the first expand that
reads it, and the job log names the cause. An endpoint's records go in the same route with
`inference_endpoint_name` in place of `traces_jsonl` (§ Traces from an endpoint).

### The Dataset

From a traces object, with the config and the job description inline as JSON objects:

```python
dataset_id = post("/datasets/from-prepared-traces", {
    "from": prepared_traces_id,
    "config": yaml.safe_load(Path("config.yaml").read_text()),
    "job_description": json.loads(Path("job_description.json").read_text()),
})["id"]
```

No job runs: the traces are copied, train and test are empty, and the Dataset is ready at
once. The trace file's shape must match `trace_processing.observation_format` in the config
(`../data-preparation/traces.md`).

From files on disk (`../data-preparation/overview.md`), staged file by file. `config` and
`job_description` are required; stage any of `train_data`, `test_data` and `traces`, and leave
out the ones the user does not have. For simulated conversations, also stage `tools_py` and the
scenario files `test_rollout_specs` and `train_rollout_specs`, and pass the `tools_data/` directory as `tools_data` when it exists. Check its files first, as the CLI does (`../tools-py-contract.md` § File and § Data): at most 1,000 files and 64 MiB, no `.py` file, and no SQLite file in WAL mode (bytes 18 and 19 of the file are 2 in WAL mode and 1 in rollback mode). A file that breaks a rule fails the create, or the first job that loads the Dataset. A downloaded Dataset also has
`turn_by_turn_train` and `turn_by_turn_test`: stage them again unchanged. When you edited a split, leave its
turn-by-turn file out, so that the platform rebuilds it; for rows from rollout simulation, edit
the turn-by-turn file instead (`../data-preparation/overview.md` § The Dataset directory):

```python
body = stage(
    "/staging-datasets-s3-urls",
    {
        "config": "config.yaml",
        "job_description": "job_description.json",
        "train_data": "train.jsonl",
        "test_data": "test.jsonl",
        # "traces": "traces.jsonl",
        # "tools_py": "tools.py",
        # "test_rollout_specs": "test_rollout_specs.jsonl",
        # "train_rollout_specs": "train_rollout_specs.jsonl",
    },
    DATASET_FIELDS,
    # tools_data="tools_data",
)
dataset_id = post("/datasets", body)["id"]
```

`POST /datasets` validates the bundle and returns 400 with the validation error when it fails.
`raise_with_body` is what makes the message visible instead of a bare `HTTPError`.

### The SLM from staged files

An SLM is normally *produced* by training. An existing one, such as a `model.tar` and
`config.yaml` downloaded from another SLM, is registered by staging the two files. This trains
nothing:

```python
body = stage("/staging-slms-s3-urls", {"model": "model.tar", "config": "config.yaml"}, SLM_FIELDS)
slm_id = post("/slms", body)["id"]
poll("slms", slm_id)
```

The tarball must hold the LoRA adapter under `model-adapter/`, as `GET /slms/<id>/download`
produces it (`../deployment.md` § Artifacts); the config travels beside it, not inside. The
platform expands the tarball into the layout a trained SLM has, which is the job `poll()`
waits on. Files that do not form a valid SLM answer 400.

## Submitting jobs

Every job is created by posting the id of the entity before it. Nothing is uploaded at this
point, because the parent's files are already on the platform.

### Relabel traces

One route runs all six expand operations, relabelling, generation and rollout simulation alike (`../platform.md` § The expand operations). The body names the parent
and the operation; the new Dataset's `parent_dataset_id` is the parent and its `operation` is
the one sent:

```python
test_relabelled_id = post("/datasets/from-datasets", {
    "from": dataset_id, "operation": "relabel_traces_test",
})["id"]

# after poll("datasets", test_relabelled_id) returned JOB_SUCCESS:
train_relabelled_id = post("/datasets/from-datasets", {
    "from": test_relabelled_id, "operation": "relabel_traces_train",
})["id"]

# after poll("datasets", train_relabelled_id) returned JOB_SUCCESS:
train_generated_id = post("/datasets/from-datasets", {
    "from": train_relabelled_id, "operation": "generate_synthetic_data_train",
})["id"]
```

Record each id in the run log as the create returns it, and wait for its job (§ Wait for a job)
before the next expand names it as `from`.

The count comes from the parent's config, `trace_processing.num_{split}_relabelled`, or from
the `config` override. A smoke is an override that sets the count to 128 (`../platform.md`
§ Smoke runs).

### Synthetic data generation

The same route and body with `operation: generate_synthetic_data_train` or
`generate_synthetic_data_test`; the target is `synthgen.{split}_generation_target`, and a
smoke's override sets it to 128:

```python
config = config_of("datasets", dataset_id)
config["synthgen"]["train_generation_target"] = 128

smoke_id = post("/datasets/from-datasets", {
    "from": dataset_id, "operation": "generate_synthetic_data_train", "config": config,
})["id"]
poll("datasets", smoke_id)
```

The smoke's Dataset is a side branch; the full run is posted on the same parent. Errors: 400 for
a config that fails validation, 404 for a missing parent, 409 for a parent whose job has not
succeeded, 402 when the balance does not cover the job (§ Billing), 429 when the account already
runs a job (`../billing.md` § Several jobs at once). A job that fails validation of the Dataset it produced
ends in `JOB_FAILURE` with the cause in the log.

### Rollout simulation

The same route and body with `operation: rollout_simulation_train` or `rollout_simulation_test`.
The target is `synthgen.{split}_generation_target`, counted in conversations, and the parent
needs `tools.py` when the job description has tools (`../../jobs/rollout-simulation.md`):

```python
config = config_of("datasets", dataset_id)
config["synthgen"]["train_generation_target"] = 40

body = {"from": dataset_id, "operation": "rollout_simulation_train", "config": config}
estimate = price("/datasets/from-datasets", body)
smoke_id = post("/datasets/from-datasets", body)["id"]
poll("datasets", smoke_id)
```

### Overrides

Every job create accepts optional `config` and `job_description` objects inline, alongside
`from`: `POST /datasets/from-datasets`, `POST /teacher-evaluations` (alongside
`from_dataset_id`) and `POST /slms/from-datasets`. The two are independent, and there
is no staging step for either. An omitted one is read from the parent Dataset's own files.

Each replaces the parent's file whole, and anything you leave out reverts to a library default
(`../platform.md` § Overrides). So an override is read-edit-resend, never hand-built:

```
config_of("datasets", id)  →  edit one field  →  POST it whole
```

`config_of()` and `job_description_of()` do the read. Two shapes to know:

- A config naming only one field under `base`, such as
  `{"config": {"base": {"student_model_name": …}}}` (the shape most people guess), is a 400.
  `base` is required and has no default, so that is not a config.
- A config carrying a valid `base` but omitting `synthgen` or `tuning` is *accepted*, and those
  sections take defaults. Dropping one field from a section you do send reverts that field the
  same way. Nothing errors.

Check what you are about to send against what you read, before you spend anything:

```python
parent = config_of("datasets", dataset_id)
config = json.loads(json.dumps(parent))          # a copy to edit
config.setdefault("synthgen", {})["train_generation_target"] = 512

dropped = {
    f"{section}.{key}"
    for section, values in parent.items() if isinstance(values, dict)
    for key in values if key not in config.get(section, {})
}
assert not dropped, f"these would revert to defaults: {dropped}"
```

An expand that ran with an override writes the overridden files into the Dataset it produces,
so `config_of("datasets", child_id)` reads them back.

### Teacher evaluation

```python
teacher_evaluation_id = post("/teacher-evaluations", {"from_dataset_id": dataset_id})["id"]
poll("teacher-evaluations", teacher_evaluation_id)
```

Another teacher, or sharper judge instructions, is the same Dataset with an override:

```python
config = config_of("datasets", dataset_id)
config["base"]["teacher_model_name"] = "<production-model>"

baseline_id = post("/teacher-evaluations", {
    "from_dataset_id": dataset_id, "config": config,
})["id"]
poll("teacher-evaluations", baseline_id)
```

### Model training

Training reads its config from the Dataset. Setting sensible `tuning` values before the
expands means the common case needs no override:

```python
slm_id = post("/slms/from-datasets", {"from": dataset_id})["id"]
poll("slms", slm_id)
```

Rollout RL (`../../jobs/rollout-rl.md`) is the same request with `training_type`, and with
`continue_from_slm` to train a fine-tuned SLM's adapter further:

```python
rl_slm_id = post("/slms/from-datasets", {
    "from": dataset_id, "training_type": "rollout_rl", "continue_from_slm": slm_id,
})["id"]
poll("slms", rl_slm_id)
```

A smoke trains one epoch on an uploaded Dataset of the longest rows (`../platform.md` § Smoke
runs). Build it once per Dataset from the downloaded splits (§ Reading a Dataset), then train
on it with the config the full run will use, since the student and the batch size are what it
checks:

```python
smoke_dir = Path("smoke-data")
smoke_dir.mkdir(exist_ok=True)
download = get(f"/datasets/{dataset_id}/download")
smoke_files = [
    ("train_data", "train_data_url", "train.jsonl", 128),
    ("test_data", "test_data_url", "test.jsonl", 32),
    ("turn_by_turn_train", "turn_by_turn_train_url", "turn_by_turn_train.jsonl", 128),
    ("turn_by_turn_test", "turn_by_turn_test_url", "turn_by_turn_test.jsonl", 32),
]
staged = {}
for key, field, name, count in smoke_files:
    if not download.get(field):
        continue

    lines = [line for line in requests.get(download[field]).text.splitlines() if line]
    (smoke_dir / name).write_text("".join(f"{line}\n" for line in sorted(lines, key=len, reverse=True)[:count]))
    staged[key] = smoke_dir / name
config = config_of("datasets", dataset_id)
(smoke_dir / "config.yaml").write_text(yaml.safe_dump(config))
(smoke_dir / "job_description.json").write_text(json.dumps(job_description_of("datasets", dataset_id)))
smoke_dataset_id = post("/datasets", stage("/staging-datasets-s3-urls", {
    "config": smoke_dir / "config.yaml",
    "job_description": smoke_dir / "job_description.json",
    **staged,
}, DATASET_FIELDS))["id"]

config["base"]["student_model_name"] = "<student-a>"
config.setdefault("tuning", {})["num_train_epochs"] = 1
smoke_id = post("/slms/from-datasets", {"from": smoke_dataset_id, "config": config})["id"]
poll("slms", smoke_id)
```

A sweep is N submissions against the same Dataset, one per student. Read the Dataset's config
once, then vary one field per submission:

```python
base_config = config_of("datasets", dataset_id)
students = ["<student-a>", "<student-b>"]

slm_ids = {}
for student in students:
    config = json.loads(json.dumps(base_config))  # a copy per submission
    config["base"]["student_model_name"] = student
    slm_ids[student] = post("/slms/from-datasets", {"from": dataset_id, "config": config})["id"]
print(slm_ids)
```

The deep copy matters: mutating one dict across iterations would send every student the last
one's value. `per_device_train_batch_size`, `memory_optimized_training` and `use_qlora` vary
the same way (read, edit, resend), which is how OOM is handled without touching the data.
On an account that runs several jobs at once, the submissions run side by side: record the ids,
then wait for each one in its own call (§ Wait for a job). On an account that runs one job at a
time, the second `post` fails 429: post each student when the one before has ended
(`../billing.md` § Several jobs at once).

## Monitor

`GET /<collection>/<id>/status` returns the job's status; the values and what they mean:
`../platform.md` § Job status. On failure, `GET /<collection>/<id>/logs` returns the job log.

### Wait for a job

`poll()` in the preamble is the one loop that waits for every job, the same loop as `cli.md`
§ Wait for a job:

```python
poll("datasets", train_generated_id)
```

It reads the status once a minute. Only `JOB_SUCCESS`, `JOB_FAILURE` and `JOB_STOPPED` end it;
every other status and a status read that fails keep it polling. It returns `JOB_SUCCESS`,
raises with the tail of the job log on `JOB_FAILURE` or `JOB_STOPPED`, and returns `None` after
8 minutes with the job still running, so one call fits in one agent tool call: call it again
until it returns or raises. Deployments report `deployment_status` rather than `status`, so they
need `poll(..., status_field="deployment_status")`.

Submit and wait in separate calls, so that calling `poll()` again never submits the job twice.
A job that takes hours (`../platform.md` § Job status) is many calls. Record the id in the run
log before the first call and the last status after each one, and tell the user where the job is
between calls. After each call that returns `None`, give them one line, not the output: the
status, the time since you submitted, and what the job log shows when it is cheap to read. With
several jobs, call `poll()` once per job and tell the user about each job as it ends, with its
result, rather than once when all have ended (examples: `cli.md` § Wait for a job).

`GET /<collection>` lists every entity in a collection, newest first, and recovers a lost id.
Each item has `id`, `created_at` and the parent's id under its own key (`dataset_id`, `slm_id`).
A Dataset also carries its `operation` and either `parent_dataset_id` or
`parent_prepared_traces_id`; a PreparedTraces its `source` (`direct_upload` or
`inference_endpoint`). The list carries no status; `GET /<collection>/<id>` returns the same
fields with `status` added (`JOB_SUCCESS` at once for a Dataset no job produced). Walking `parent_dataset_id` from a child recovers the whole chain.

```python
slms = get("/slms")
from_dataset = [slm["id"] for slm in slms if slm.get("dataset_id") == dataset_id]
```

### Cancel a job

A teacher evaluation, a student evaluation, a dataset expansion (relabelling, synthetic data
generation or rollout simulation) or a training can be cancelled any time before it finishes, with
`POST /teacher-evaluations/<id>/cancel`, `POST /student-evaluations/<id>/cancel`,
`POST /datasets/<id>/cancel` or `POST /slms/<id>/cancel`. Cancel only when the user asks for it
or agrees to it: the job's work is lost.

```python
response = requests.post(f"{PLATFORM_URL}/slms/{slm_id}/cancel", headers=auth())
raise_with_body(response)
```

The route takes no request body, so call `requests.post` directly rather than `post()`. It
answers `202 Accepted` and the job stops shortly after: call `poll()` until it raises with
`JOB_STOPPED`, and record that in `run.md`. An unknown id answers 404; a job that has already
finished, or a Dataset no job produced, answers 409. A job cancelled within 30 minutes of
submitting it is refunded in full (`../billing.md`). Deployments can't be cancelled;
`DELETE /deployments/<id>` shuts one down.

## Output layout

Nothing is fetched by object-storage path. Outputs arrive either as JSON in the response or as
presigned URLs. A `/download` route returns one URL per file; a Dataset returns one for every
file it holds, an empty split as an empty file, and `null` for a file it does not hold. Which
outputs each entity produces, and the conditions on them: `../platform.md` § What each entity
produces.

| Entity | `/metrics` | `/download` | `/download-metadata` | Other |
|---|---|---|---|---|
| PreparedTraces | none | `traces_url` | none | none |
| Dataset | `train_data_size_bytes`, `test_data_size_bytes`, `traces_size_bytes` | `train_data_url`, `test_data_url`, `traces_url`, `config_url`, `job_description_url`; and when it holds the file, `tools_py_url`, `test_rollout_specs_url`, `train_rollout_specs_url`, `turn_by_turn_train_url`, `turn_by_turn_test_url`; `directory_urls`, a dict of relative path (`tools_data/shop.db`) to URL, empty without `tools_data/`; free | free | `/sample`: up to 128 train rows |
| TeacherEvaluation | `teacher_performance`, `predictions_download_url` | none | free | none |
| StudentEvaluation | `student_performance`, `predictions_download_url` | none | free | none |
| SLM | none | `model_url`, `config_url` | free; also `model_client_url` | none |
| Deployment | none | none | none | none |

A field that is not ready yet reads `null`. `config_of()` turns that null into an error naming
the entity and its status, because the raw failure (`Invalid URL 'None'`) names neither.

### Reading a Dataset

```python
download = get(f"/datasets/{dataset_id}/download")
for field, name in [("train_data_url", "train.jsonl"), ("test_data_url", "test.jsonl"), ("traces_url", "traces.jsonl")]:
    Path(name).write_bytes(requests.get(download[field]).content)
optional_files = [
    ("tools_py_url", "tools.py"),
    ("test_rollout_specs_url", "test_rollout_specs.jsonl"),
    ("train_rollout_specs_url", "train_rollout_specs.jsonl"),
    ("turn_by_turn_train_url", "turn_by_turn_train.jsonl"),
    ("turn_by_turn_test_url", "turn_by_turn_test.jsonl"),
]
for field, name in optional_files:
    if download.get(field):
        Path(name).write_bytes(requests.get(download[field]).content)
for relative_path, url in download["directory_urls"].items():
    path = Path(relative_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(requests.get(url).content)
```

An empty split is an empty file. The rows of a split are the parent's rows followed by the ones
the expand added, and nothing in a row says which; download the parent too and diff to isolate
the new rows. `/sample` returns `{"rows": [...]}`, up to 128 rows of the train split, for a
quick look without the download.

## Fetch metrics

Aggregated metrics arrive as the `*_performance` object in a `/metrics` response: a
metric-name-to-score dict. The per-example
detail is behind the presigned `predictions_download_url` alongside it.

```python
metrics = get(f"/teacher-evaluations/{teacher_evaluation_id}/metrics")
print(metrics["teacher_performance"])

base_metrics = get(f"/student-evaluations/{base_evaluation_id}/metrics")
tuned_metrics = get(f"/student-evaluations/{tuned_evaluation_id}/metrics")
print(base_metrics["student_performance"], tuned_metrics["student_performance"])

predictions = requests.get(tuned_metrics["predictions_download_url"]).text
```

Use `GET /student-evaluations?slm_id=<slm-id>` to list the tuned evaluations for an SLM.

The production model's score is the `teacher_performance` of the teacher evaluation that ran
with it as the teacher.

The predictions file is JSONL, one line per assistant turn of a test row, with `prompt` (the
row's messages up to that turn), `completion`, `prediction` and that turn's own scores. A row
with three assistant turns gives three lines; match lines across files on `prompt` without its
system message (`../group-scoring.md` § 4). Read a line and work from what is there.

## Fetch model artifacts

```python
download = get(f"/slms/{slm_id}/download")
Path("model.tar").write_bytes(requests.get(download["model_url"]).content)
Path("config.yaml").write_bytes(requests.get(download["config_url"]).content)
```

The tarball expands to the layout `../deployment.md` § Artifacts describes.

### The inference client on its own

`download-metadata` presigns `model_client.py` separately from the tarball, a few kilobytes
rather than several gigabytes. This is the only `download-metadata` response with three fields.
Every other entity returns `config_url` and `job_description_url` alone.

```python
client_url = metadata_url("slms", slm_id, "model_client_url")
Path("model_client.py").write_text(requests.get(client_url).text)
```

`model_client_url` is null until the SLM reaches `JOB_SUCCESS`, and `metadata_url()` turns that
null into an error naming the entity and its status. It misreads one case: an SLM created by
`POST /slms` whose tarball carried no client is null permanently, and the helper still says to
wait. When the status is already `JOB_SUCCESS`, the file is not there to wait for.

What the client is for and how to call it: `../deployment.md`.

## Reuse the data for training-only runs

Retrain the same Dataset by id under a config override. Nothing is downloaded, copied or
reassembled:

```python
config = config_of("datasets", dataset_id)
config.setdefault("tuning", {})["num_train_epochs"] = 6

retrained = post("/slms/from-datasets", {"from": dataset_id, "config": config})["id"]
```

This is the same call as the sweep in § Submitting jobs, with one field changed instead of
the student.

### Deploy an SLM

```python
deployment_id = post("/deployments/from-slms", {"from": slm_id})["id"]
poll("deployments", deployment_id, status_field="deployment_status")
```

A deployment is never called directly. Once it reaches `JOB_SUCCESS`, an inference endpoint with
the deployment id as its `primary` serves it (§ Serve the student behind an endpoint). Query that
endpoint through the model's own client, not a hand-built request: `../deployment.md` § Serving
hosted has the call and says why.

```python
requests.delete(f"{PLATFORM_URL}/deployments/{deployment_id}", headers=auth())
```

The job does not return until vLLM answers, so `JOB_SUCCESS` means serving rather than merely
scheduled. After the delete, `deployment_status` stays `JOB_SUCCESS`. `endpoint_status` going
to `stopped` is what confirms the deployment is down. Delete the deployment when the student should stop answering, and
check that field to confirm it.

## Inference endpoints

An inference endpoint is an OpenAI-compatible gateway in front of the model the user already runs
in production. Their application calls the endpoint instead of the provider, the fallback model
answers as before, and the platform keeps a copy of every call. Those copies are the traces the
Dataset is built from, so this is the route for a user who wants a distilled model but has no
trace file to start from.

This is not a Deployment. It is permanent, has no idle timeout, cannot be edited or deleted, and
serves no trained model of its own until one is set as its primary (§ Serve the student behind an
endpoint).

### Create an endpoint

```python
endpoint = post("/inference-endpoints", {
    "name-prefix": "support",
    "fallback": {"model": "openai/gpt-4.1-mini"},
    "trace-sample-rate": 1,
})
name = endpoint["unique_endpoint_name"]     # "support-yeOdAS"
```

`name-prefix` is a prefix, not the name. The platform appends a suffix and returns
`unique_endpoint_name`, which every other route takes and which a request body carries. Record it
in the run log. `get(f"/inference-endpoints/{name}")` reads one back, and
`get("/inference-endpoints")` lists them newest first, which is how a lost name is recovered.

`fallback.model` takes an OpenRouter model slug in `owner/model` form
(https://openrouter.ai/models lists every slug it accepts). It must name the model the user
already calls in production, so ask rather than guess. If they are undecided, these are the ones
distil labs runs today: `openai/gpt-4.1-mini` (small, cheap, the most common), `openai/gpt-5.4`,
`google/gemini-2.5-flash`, `google/gemini-3.1-flash-lite`.

`trace-sample-rate` is the fraction of calls the endpoint records, 0 to 1. The API defaults to
0.01, one call in a hundred, while the CLI sends 1, so always set the field: 1 unless the
traffic is very high. The response's `trace_sampling_rate` says what an existing one does.

### Keys

```python
key = post("/api-keys", {"api-key-name": "support-prod"})
secret = key["secret"]      # returned by this response and by nothing else

requests.put(
    f"{PLATFORM_URL}/inference-endpoints/{name}/api-keys/support-prod", headers=auth()
).raise_for_status()
```

`GET /api-keys` lists names and creation dates, never secrets, and nothing reissues one. Tell the
user where the secret is going before creating it, and never echo it into the transcript or
the run log. `DELETE` on the link path unlinks; `DELETE /api-keys/<name>` revokes the key
everywhere.

Key changes take up to a minute to propagate. A 409 from either link route means the endpoint's
datastore has not caught up with a write moments earlier, and a link that answered 204 can take a
moment longer before the endpoint honours the key. Wait and retry rather than reporting a
failure, and do not have the user move traffic onto a new key, or revoke the key it replaces,
inside that minute.

### The call the application makes

The endpoint is a different host from `PLATFORM_URL` and takes the key's secret, not an access
token:

```python
requests.post(
    "https://inference.distillabs.ai/v1/chat/completions",
    headers={"Authorization": f"Bearer {secret}", "Content-Type": "application/json"},
    json={"model": name, "messages": [{"role": "user", "content": "Say hi."}]},
)
```

`model` carries the unique endpoint name rather than a model name. Everything else is an ordinary
chat completions request, so an existing OpenAI client changes three strings: base URL, key and
model. Send one call like this with the user before they touch their application. Then it waits:
traces accumulate at the rate of their traffic, and the test set and the train set want hundreds,
so the next step of the workflow is days or weeks away rather than minutes. Say that plainly when proposing this
route.

### Read the traces

```python
def traces(endpoint_name, limit=None, **window):
    """Yield an endpoint's traces, newest first, a page at a time."""
    cursor, yielded, seen = None, 0, set()
    while True:
        params = dict(window, **({"pagination-cursor": cursor} if cursor else {}))
        response = requests.get(
            f"{PLATFORM_URL}/inference-endpoints/{endpoint_name}/traces",
            params=params,
            headers=auth(),
        )
        raise_with_body(response)
        page = response.json()
        for trace in page["traces"]:
            yield trace
            yielded += 1
            if limit is not None and yielded >= limit:
                return
        cursor = page["pagination_cursor"]
        if cursor is None or cursor in seen:
            return
        seen.add(cursor)
```

The page size is the platform's, so `limit` caps what is kept and not what is transferred.
Terminate on `pagination_cursor` being `null` and on nothing else, because an empty page can
still carry a cursor; the `seen` guard stops a repeated cursor looping forever.

`from-start-time` and `to-start-time` set the window as ISO 8601 timestamps. Always send both:

```python
recent = list(traces(
    name,
    limit=1000,
    **{"from-start-time": "2026-09-01T00:00:00Z", "to-start-time": "2026-10-01T00:00:00Z"},
))
```

**What comes back is not a trace file.** It is the platform's record of each call:
identifiers, timings and metadata around the request and the response. Relabelling wants one
`{"messages": [...]}` object per line. Inspect a record before writing any conversion, unless `tools.py` will be composed
(`../data-preparation/traces.md` § From an inference endpoint). Convert per
`../data-preparation/traces.md` § From an inference endpoint, then stage the result as
`traces_jsonl` of a traces object or as `traces` of a Dataset like any other trace file.

Each record holds the request and the response as JSON strings under `input` and `output`, and
`metadata` carries the HTTP `status` and `source`, which names whether the `fallback` or the
`primary` answered.

### Export the traces to a file

A traces export writes the endpoint's records in a window to one file, rather than pages:

```python
export = post(f"/inference-endpoints/{name}/traces-exports", {
    "from-start-time": "2026-09-01T00:00:00Z",
    "to-start-time": "2026-10-01T00:00:00Z",
})
Path("raw-traces.jsonl").write_bytes(requests.get(export["download_url"]).content)
```

The create answers 201 with `id`, `created_at`, the window it used and a presigned
`download_url`. The window follows the same rule as `/traces`: send both bounds. Earlier exports
are listed by `GET /inference-endpoints/<name>/traces-exports` and read back one at a time by
`GET /inference-endpoints/<name>/traces-exports/<export-id>`, both with the same fields. Read a
record of the file before writing a conversion, as with `/traces`: it is not a trace file until
converted.

### Traces from an endpoint

`POST /prepared-traces` also takes the endpoint's records directly, with nothing downloaded,
converted or staged:

```python
prepared_traces_id = post("/prepared-traces", {"inference_endpoint_name": name})["id"]
```

Send `traces_jsonl` or `inference_endpoint_name`, not both. The Dataset created from it
(§ The Dataset) needs `trace_processing.observation_format: langfuse` in its config, since the
records are not `{"messages": [...]}` lines. Which records go in, how fresh they are, and when
to take this route over the download: `../inference-endpoints.md` § From records to a traces
object.

### Serve the student behind an endpoint

The same route puts a trained model in front of the traffic. Deploy the student (§ Deploy an
SLM), wait for `JOB_SUCCESS`, then create a new endpoint with the deployment id as
`primary`:

```python
endpoint = post("/inference-endpoints", {
    "name-prefix": "support-slm",
    "fallback": {"model": "openai/gpt-4.1-mini"},
    "primary": deployment_id,
    "trace-sample-rate": 1,
})
```

The route answers 409 until the deployment has reached `JOB_SUCCESS`. Smoke-test a few test-set
rows through `model_client.py` pointed at the endpoint before the application moves, and confirm
in the downloaded records that `source` reads `primary` for them.

For a server the user runs themselves, `primary` is an object instead:
`{"url": "https://<server>", "api-key": "<key>"}`, the base URL without `/v1`, since the endpoint
appends `/v1/chat/completions` itself; both fields or neither.
`primary.readiness-gate-timeout-ms` is optional and for internal use. The endpoint calls the primary first and falls back to `fallback.model` whenever
the primary fails, a timeout included. An endpoint cannot be edited, so this is always a new
endpoint with a new unique name, and the application's `model` string moves to it. The hosted
deployment stops on its own, after which every call goes to the fallback and `source` reads
`fallback`; a permanent primary is a request to contact@distillabs.ai. The new endpoint records
like the first one, and its records are the traces for the next iteration.

## Product feedback for distil labs

```python
url = get("/user-feedback-s3-url")["url"]
requests.put(url, data=json.dumps(report)).raise_for_status()
```

`report` is the feedback as a JSON object. The URL takes one upload, so fetch a new one for each
report.

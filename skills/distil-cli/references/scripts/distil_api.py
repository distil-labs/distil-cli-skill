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

# A staging response names each file by extension, a create body by field and
# a Dataset directory by file name. These maps are the only place that
# difference is spelled out.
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
DATASET_FILES = {
    "config": "config.yaml",
    "job_description": "job_description.json",
    "train_data": "train.jsonl",
    "test_data": "test.jsonl",
    "traces": "traces.jsonl",
    "tools_py": "tools.py",
    "test_rollout_specs": "test_rollout_specs.jsonl",
    "train_rollout_specs": "train_rollout_specs.jsonl",
    "turn_by_turn_train": "turn_by_turn_train.jsonl",
    "turn_by_turn_test": "turn_by_turn_test.jsonl",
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


def download_dataset(dataset_id, directory):
    """Write every file the Dataset holds into `directory`, as
    `distil dataset download -d <directory>` does. An empty split is an empty
    file; a file the Dataset does not hold is not written."""
    root = Path(directory)
    root.mkdir(parents=True, exist_ok=True)
    download = get(f"/datasets/{dataset_id}/download")
    for field, name in DATASET_FILES.items():
        if download.get(f"{field}_url"):
            (root / name).write_bytes(requests.get(download[f"{field}_url"]).content)
    for relative_path, url in download["directory_urls"].items():
        path = root / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(requests.get(url).content)


def create_dataset(directory):
    """Stage every Dataset file in `directory`, and its tools_data/ when it
    has one, and return the new Dataset's id, as `distil dataset create
    --data <directory>` does."""
    root = Path(directory)
    files = {field: root / name for field, name in DATASET_FILES.items() if (root / name).exists()}
    tools_data = root / "tools_data"
    body = stage(
        "/staging-datasets-s3-urls",
        files,
        DATASET_FIELDS,
        tools_data=tools_data if tools_data.is_dir() else None,
    )
    return post("/datasets", body)["id"]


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

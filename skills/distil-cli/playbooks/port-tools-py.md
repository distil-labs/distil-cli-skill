# Playbook: Port Tools to tools.py

Ports the user's tool code to one `tools.py`. A `tools.py` is the code that answers the job's tool calls during rollout simulation: one Python file, standard library only, with one function per tool in the job description. Rollout simulation is the job that rolls out dialogues: simulated conversations in which a teacher plays the user and the assistant, and `tools.py` runs every tool call. A spec (rollout spec) describes one dialogue to roll out, including its `initial_state`, the data that the tools start from. A worker is the sandboxed Python process that imports `tools.py` and runs each call, under the limits of the contract.

```
 1 inventory ─► 2 state ─► 3 errors ─► 4 ◆ port plan ─► 5 write ─► 6 review against the contract
                                                                          │
   ┌──────────────────────────────────────────────────────────────────────┘
   ▼
 7 run in plain Python ─► 8.1 ◆ test calls ─► 8.2 compare ─► 10 ◆ differences ─► 11 upload ─► Dataset with tools.py
   ▲         │                                     │               │                 │
   │         ▼                                     ▼               ▼                 ▼
   └──────── 9 repair ◄────────────────────────────┴───────────────┴─────────────────┘
```

The user approves three times: the port plan (step 4), the test calls (step 8.1) and the differences (step 10). These are the decisions that the code does not show: how production behaves, which edge cases matter and which differences are acceptable. Between the approvals, stop and ask only when an error is about intent (step 9). The checks are execution: running the port and comparing it with the original. A review of the file helps, but it cannot tell whether the port behaves like the original.

Read these before step 1:

- `references/tools-py-contract.md`: the rules that a `tools.py` follows, and the limits.
- `references/tools-py-porting.md`: the layout of a port and the shims per kind of dependency.
- `references/tools-py-example.md`: a complete port, with a sample of each approval.

## Inputs

| Input | Values |
|---|---|
| source files | the user's tool code: every file that defines a tool, and the files that they import |
| tools | the tools in the job description (`job_description.json`): names, argument schemas and descriptions |
| `initial_state` | the user's data that the tools start from, for example the mock data of the original, or a sample of the records that production reads |
| traces | the user's production traces with tool calls and results, if they have them |

Keep the port, the test code and its output in `<model-name>/tools-py/` of the project directory (`playbooks/run-log.md` § The project directory).

> Never import or run an original tool whose code reaches a network service or a database with its real client, at any step. A call that writes something changes production data, and a client that connects when it is built reaches the service when the module is imported. To learn what such a tool does, read its code, or run it with a fake in place of the client (`references/tools-py-porting.md` § Shims per dependency).

## Step 1: Inventory

List the source files, the tools in the job description and the dependencies of each tool. Learn what each tool does from its code. Import or run an original tool here only if it reaches no network service and no database, or with a fake in place of the client (the warning under Inputs). Classify each dependency with the table in `references/tools-py-porting.md` § Shims per dependency: plain Python and mock data, an agent framework, a database or a network service.

List every top-level name across the files: functions, classes, constants and imported names. Plan a rename for each duplicate that is not a tool (`references/tools-py-porting.md` § Names). A duplicate tool name goes to the user in the port plan, because the job description holds one tool per name.

List the built-in tools of the framework that the model calls in production. An example is a tool that the framework offers to store what the user said. A rollout offers only the tools of the job description, so a tool that needs a value only a built-in writes always fails without it. Search the code for state that no tool writes, and for configuration that marks state as set by the model. Port each built-in that a tool depends on as a tool of its own. Its code is usually not in the project, so ask the user in the port plan for its arguments and its results on success and on failure. A production trace with a call of the built-in shows both.

## Step 2: Design the state

Propose the shape of `initial_state`, and say which data stays as constants (`references/tools-py-porting.md` § State and constants). Data that a tool changes goes into the state. Data that no call changes stays as module constants, unless it belongs to the caller or to one conversation in production. Propose that data for `initial_state`, so that rollout specs can vary it. Plan the conversions to plain JSON: `str` keys, lists for tuples and sets, plain dicts.

Shared data that is more than a short literal goes in `tools_data/` next to `tools.py` (`references/tools-py-writing-rules.md` § Put shared data in tools_data/). Move a large literal of the original into a data file there, and move a data file that the original loads, such as a JSON catalog or a SQLite database, there too. `tools.py` is at most 100,000 bytes, and the scenario writer reads all of it. The port reads each file through a path built from `__file__`, for example `Path(__file__).with_name("tools_data") / "catalog.json"`, in place of the original's path. Describe the data in the docstring of `tools.py`, because the scenario writer sees only the names and sizes of the data files. Put a SQLite file in rollback mode with `PRAGMA journal_mode=DELETE`, and open it as § Use SQLite read-only says. A script that writes the data files and the description keeps them in step. Keep it in `<model-name>/tools-py/`.

## Step 3: Decide the errors

For each tool, decide whether a failure is returned as a value or raised, the same way the production API does it (`references/tools-py-porting.md` § Errors). For a database or network dependency, decide how the shim answers the cases that the original code does not show, for example an unknown id.

## Step 4: ◆ Approval 1, the port plan

Show the user one summary of steps 1 to 3:

- The tools in scope and their source files.
- The renames, and any duplicate tool name for the user to resolve.
- The built-in tools of the framework that the port adds, and your questions about their behavior.
- The shape of the state, the constants, and the data files that go in `tools_data/`. Name the data that no tool changes but that differs per caller in production, and ask whether it stays fixed or moves into `initial_state`.
- The error behavior of each tool.
- The shim answers for the cases that the original code does not show.

The user approves or corrects the plan before you write any tool. A wrong state or a wrong error behavior passes every check and still teaches the student the wrong behavior. `references/tools-py-example.md` § Approval 1: the port plan shows a sample.

Log the plan, the user's answer and every correction in the run log (`playbooks/run-log.md` § 5. Log).

## Step 5: Write tools.py

Write the file in the layout of `references/tools-py-porting.md` § Layout of a port: imports, shims, constants, `init_state`, then the tool bodies grouped by source file. Keep each tool body as close to the original as the contract allows, and put the changes in the shims. A reviewer can then compare each body with its original line by line.

## Step 6: Review the file against the contract

Go through `references/tools-py-contract.md` one section at a time. This review helps you, but it is not a gate: steps 7 and 8 are the checks.

- [ ] File: at most 100,000 bytes, standard library imports only (other imports only as optional imports), no relative import, and no thread, child process, open file, signal handler or interval timer left by the module-level code.
- [ ] Data: shared data in `tools_data/`, read through a path built from `__file__` and described in the docstring, no file written under it, and a SQLite file in rollback mode.
- [ ] Functions: a top-level function for every tool in the job description, no `async def`, and no two top-level `def` statements with the same name.
- [ ] State: `init_state(initial_state)` with one parameter, `_state` as the first parameter of every tool, no `global` statement, and no module-level collection that a call changes.
- [ ] Arguments and results: every schema property accepted by name (or through `**kwargs`), and every parameter without a default in the schema's `required` list.
- [ ] Errors: each failure returned or raised as the port plan says.
- [ ] Randomness: ids from `random` or `uuid.uuid4`, which the worker seeds, not from `uuid.uuid1`, `secrets` or `os.urandom`.
- [ ] What a tool cannot do: no network, no other program, no new process.
- [ ] Calls: no code that expects two calls of one dialogue to run at the same time.
- [ ] Limits: no call that needs more time, memory, CPU time, file size or open files than the table allows.

## Step 7: Run the port in plain Python

Write a test script that imports the port and calls it. Run it with `python3 -S`, which leaves out site-packages as the worker does, so that an import of a package outside the standard library fails here too.

1. Call `init_state` on the user's `initial_state`.
2. Call each tool with realistic arguments, including arguments that fail. Call it as the worker does, `tool(state, **arguments)`.
3. Run each call through `run_call` below. It runs the call on a deep copy of the state, and the test keeps the copy only when the tool returns: the worker throws away the state changes of a call that raises. `run_call` raises `PortBreak` when the call changes the module globals (the rollout drops the dialogue) or runs over `call_timeout_s` or `call_cpu_time_s` (the rollout loses the call). A tool's own exception rises as it is.
4. After `init_state` and after every call, check the state against the contract's State rules. `json.dumps` working is not enough: it accepts tuples and int keys, and the worker rejects them.
5. Check every result against `max_result_chars`.

The limits come from the table in `references/tools-py-contract.md` § Limits. A check that follows the State rules, the module globals rule and the limits on results and time:

```python
import copy
import json
import math
import time
from collections import deque

PLAIN_TYPES = (dict, list, str, int, float, bool, type(None))


def check_state(state, max_chars=1_000_000):
    """Raise ValueError at the first break of the contract's State rules."""
    if type(state) is not dict:
        raise ValueError("the state is not a dict")
    seen = set()

    def check_value(value, path):
        if type(value) not in PLAIN_TYPES:
            raise ValueError(f"{path}: {type(value).__name__} is not plain JSON")
        if type(value) is float and not math.isfinite(value):
            raise ValueError(f"{path}: {value} is not a finite float")
        if type(value) in (dict, list):
            if id(value) in seen:
                raise ValueError(f"{path}: this dict or list is in the state in two places")
            seen.add(id(value))
        if type(value) is dict:
            for key, item in value.items():
                if type(key) is not str:
                    raise ValueError(f"{path}: the key {key!r} is not a str")
                check_value(item, f"{path}[{key!r}]")
        elif type(value) is list:
            for index, item in enumerate(value):
                check_value(item, f"{path}[{index}]")

    check_value(state, "state")
    if (size := len(json.dumps(state))) > max_chars:
        raise ValueError(f"the state is {size} characters, over {max_chars}")


def check_result(result, max_chars=20_000):
    """Raise at a result that the worker turns into a tool error."""
    text = result if type(result) is str else json.dumps(result, default=str)
    if len(text) > max_chars:
        raise ValueError(f"the result is {len(text)} characters, over {max_chars}")


class PortBreak(Exception):
    """A call that the rollout drops or loses, not a tool error that the model sees."""


def fingerprint(value):
    """Return a value that changes when the object, or a container inside it, changes."""
    kind = type(value).__name__
    if isinstance(value, dict):
        return (kind, tuple((fingerprint(k), fingerprint(v)) for k, v in value.items()))
    if isinstance(value, (set, frozenset)):
        return (kind, frozenset(fingerprint(item) for item in value))
    if isinstance(value, (list, tuple, deque)):
        return (kind, tuple(fingerprint(item) for item in value))
    if isinstance(value, bytearray):
        return (kind, bytes(value))
    if isinstance(value, (str, int, float, bytes, type(None))):
        return (kind, value)
    return (kind, id(value))


def snapshot_globals(module):
    """Map each module global to its object and its contents."""
    return {
        name: (id(value), fingerprint(value))
        for name, value in vars(module).items()
        if not name.startswith("__")
    }


def run_call(module, tool_name, state, arguments, call_timeout_s=10, call_cpu_time_s=30):
    """Run one call on a copy of the state, and return the result and the copy."""
    before = snapshot_globals(module)
    trial = copy.deepcopy(state)
    wall_start, cpu_start = time.perf_counter(), time.process_time()
    try:
        result = getattr(module, tool_name)(trial, **arguments)
    finally:
        wall, cpu = time.perf_counter() - wall_start, time.process_time() - cpu_start
        after = snapshot_globals(module)
        if changed := sorted(n for n in before.keys() | after.keys() if before.get(n) != after.get(n)):
            raise PortBreak(f"{tool_name} changed the module globals {changed}")
        if wall > call_timeout_s or cpu > call_cpu_time_s:
            raise PortBreak(f"{tool_name} took {wall:.1f} s, {cpu:.1f} s of CPU time")
    return result, trial
```

Run `init_state` through `run_call` too, with the user's `initial_state` in place of the state and `{}` as the arguments. The result is the dialogue's state. A changed global in `init_state` also drops the dialogue.

`type(value) is ...` rejects subclasses such as `defaultdict`, `OrderedDict` or `IntEnum`, as the contract does. This script is an approximation of the worker. The upload and the worker are the final word on the contract and the limits.

> The test script calls no live service and no live database, and neither does the original when it runs (the warning under Inputs).

## Step 8: Compare the behavior

### Step 8.1: ◆ Approval 2, the test calls

Show the user the calls that the comparison will run, in order, with what each call tests. Include calls that fail. The user adds the edge cases that they know from production. This matters most when the comparison uses traces, because traces cover only what happened in production. `references/tools-py-example.md` § Approval 2: the test calls shows a sample.

Log the calls, the user's answer and the calls they added in the run log (`playbooks/run-log.md` § 5. Log).

### Step 8.2: Run the calls

Run the approved calls through the port, in order, on one state, with the deep copy of step 7.

- Where the original code runs (plain Python, or a framework that a shim replaces), run the original and the port on the same calls. Compare the results and the state after each call. For a framework, run the original with a stand-in for the framework.
- Where the original needs a database or a network service, compare the port against the tool calls and results in the user's traces, if they have traces. Without traces, the shim answers of the port plan are the reference. To compare the tool bodies, run the original with a fake in place of the client that answers as the port's shim does. The fake raises the original's own exception classes (`references/tools-py-porting.md` § Shims per dependency).
- Where the port adds a built-in tool whose code is not in the project, the user's description of it is the reference. Tell the user at step 10 that the comparison did not check the built-in against the framework.

Expect a difference wherever a tool reads the clock or draws an id. Record each difference for step 10.

## Step 9: Repair

Steps 7, 8.2, 10 and 11 drive the fixes. Fix the port, then go back to step 7.

- After two failed fixes of the same error, rewrite the function instead of patching it a third time. A fresh attempt often beats a third patch.
- Stop and ask the user when the error is about intent, not code. An example is a behavior of the original that the port plan did not cover.
- The approved test calls stay approved. If you add a call during a repair, show it to the user at the next approval.

## Step 10: ◆ Approval 3, the differences

Before the upload, show the user every difference that remains between the original and the port, and every change to a tool body outside the shims. The user marks each difference as acceptable or as a bug. An example of an acceptable difference is a new uuid from the seeded generator. `references/tools-py-example.md` § Approval 3: the differences shows a sample.

Fix the bugs and go back to step 7. On a later round, show only the differences and the body changes that are new since the last approval.

Write the list of differences and the list of body changes outside the shims, with the user's decision on each, and the fixes, into the run log (`playbooks/run-log.md` § 5. Log). A long list can go into a file in `<model-name>/tools-py/` that the run log names. A reviewer can then check Approval 3 from the log.

## Step 11: Upload the Dataset with tools.py

Only for a request to port `tools.py` alone. Inside the workflow, skip this step: Phase 2 uploads `tools.py` with the root Dataset.

Put `tools.py`, and its `tools_data/` when it has one, in the Dataset directory, next to `config.yaml` and `job_description.json`, and upload them (`jobs/create-dataset.md`). If the upload reports an error, fix it and go back to step 7.

The upload needs `config.yaml` and `job_description.json`. If either is missing, for example after a request to port the tools only, return to the workflow of `SKILL.md` (§ The workflow) before you upload. Phases 0 to 2 draft the configuration and the job description, and the user agrees them.

> A clean upload proves only that the port meets the static contract: the upload parses `tools.py`, but it does not import it. A worker imports the file when rollout simulation starts, before the teacher runs, so the start of a rollout proves the import. Neither proves that the port behaves like the original. Rollout simulation does not stop on the breaks below, and steps 7 and 8 test for each of them on the calls that they run:
>
> - A state that is not plain JSON, or a result over `max_result_chars`, is a tool error. The model sees `Error: ...`, the dialogue goes on, and the student trains on the error turn.
> - A spec that `init_state` rejects is logged and skipped.
> - A call that changes a module global drops its dialogue. A call over `call_timeout_s` or `call_cpu_time_s` is lost, and a dialogue that loses more than `max_call_retries` calls is dropped. No threshold stops the job, so a bad port gives fewer rows after it spends teacher calls.
> - A port that meets the contract but behaves differently from the original runs without an error.
>
> Steps 7 and 8 do not measure memory, catch a crash or test the specs that the teacher writes. They test `init_state` only on the user's `initial_state`.

## Output

The Dataset id with `tools.py`, recorded in the run log's lineage. The port, the test script and the outputs of steps 7 and 8 stay in `<model-name>/tools-py/`. The run log holds the three approvals, with the user's answers and corrections.

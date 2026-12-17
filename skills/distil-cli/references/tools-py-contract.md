<!-- Generated file. Do not edit it: change the source and export it again. -->

# The tools.py contract

## File

- A job has one `tools.py`. Every dialogue runs the same file.
- A job with a `tools.py` can have a `tools_data/` directory of data files, in subdirectories too. Every worker has it next to `tools.py`. It holds at most 1,000 files and 64 MiB (67,108,864 bytes) in total. No file in it is a Python file (`.py`). A job without a `tools.py` has no `tools_data/`. Hidden files and `__pycache__` directories in it are left out.
- A job with tools has a `tools.py`. A job without tools has none.
- The file is Python that uses the standard library only. The worker runs Python without site-packages, so importing any other package fails when the worker imports the file. An optional import of another package is allowed, because the file still works without the package. An optional import is one in a `try` block whose `except` handles the missing package, for example `try: import orjson as json` followed by `except ImportError: import json`. An import under `if TYPE_CHECKING:` is allowed, because it never runs. A relative import is rejected. The files in `tools_data/` are data, not modules.
- The file is at most 100,000 bytes in UTF-8, because the scenario writer (the teacher that writes the specs) reads the whole file. Otherwise rollout simulation stops at its dry run, before it calls the teacher.
- The file is parsed when the dataset loads. It is not imported or run at that point.
- The worker imports the file once when it starts. Before a job calls the teacher or rolls out a dialogue, it starts one worker. If that import fails, the job stops. If a later import fails, the dialogue is dropped.
- The module-level code leaves no thread running, and no child process, running or exited, when the import ends. Otherwise the worker does not start, as when the import fails.
- The module-level code leaves no file open when the import ends. A socket or a pipe counts as an open file. Read what you need at import, or open the file in the tool. Otherwise the worker does not start, as when the import fails.
- The module-level code sets no signal handler and no interval timer.

## Data

- Put data that every dialogue shares in `tools_data/`, for example a product catalog, a SQLite database or a corpus to search. Read it with a path built from `__file__`, such as `Path(__file__).with_name("tools_data") / "shop.db"`. That path works at import and in a call. A relative path such as `tools_data/shop.db` works only at import, because each call runs in a directory of its own.
- Read the data at import into module globals, or open a file in a call. Close the file before the import or the call ends. For SQLite, open the file in a call with `sqlite3.connect(f"file:{path}?mode=ro&immutable=1", uri=True)`, or read its bytes at import and `deserialize` them into a new connection in each call. A SQLite database in WAL mode opens from the read-only `tools_data/` only with `immutable=1`, so it is rejected when the dataset loads. Run `PRAGMA journal_mode=DELETE` on it before you add it.
- A tool cannot change the data. Writing, adding or removing a file under `tools_data/` raises an `OSError`, such as a `PermissionError`, so the call is a tool error.
- The scenario writer reads `tools.py` and the names and sizes of the data files, not their contents. Describe the data in a docstring or a comment of `tools.py`: tables, columns, id ranges, allowed values, and a few real rows in a short literal. If a script writes the data, let it write the description too.
- The description counts toward the 100,000 bytes of `tools.py` (see File).
- Data that differs between dialogues goes in the spec's `initial_state`, not in `tools_data/`.

## Functions

- Every tool in the job description has a top-level function with the same name. A file with functions for only some of the tools is rejected, so a job cannot mix code tools with tools that a model simulates.
- A call can run only the job's tools. `init_state`, other top-level functions (helpers) and imported functions cannot be called.
- No function is an `async def`.
- No two top-level `def` statements have the same name.

## State

- `init_state(initial_state)` takes one parameter and returns the dialogue's state.
- `init_state` runs once per dialogue, on the spec's `initial_state`. If it raises or returns a state that breaks a rule below, the dialogue is dropped. Before a spec is rolled out, a worker runs `init_state` on it, and a spec that fails is rejected. This holds for the specs that the teacher writes and for the specs in a dataset's specs file, which can be older than the file.
- Every tool takes the state as its first parameter, named `_state`.
- `_state` is not in the tool's schema, so the model never sees it. A schema argument named `_state` is rejected.
- A tool changes the state in place. The state that the tool leaves is kept only if the tool returns.
- The state is plain JSON: a `dict` with `str` keys at the top, holding `dict` with `str` keys, `list`, `str`, `int`, finite `float`, `bool` and `None`. Subclasses of these types are rejected, for example `defaultdict`, `OrderedDict` or `IntEnum`. Tuples, sets, int keys, `nan` and infinity are rejected.
- The state nests dicts and lists at most 100 levels deep, the state's own dict included. A deeper state is rejected like one that is not plain JSON. Rollouts carry the state, and pydantic cannot write JSON much deeper than 200 levels.
- Each `dict` or `list` is in the state in one place only. Store ids or copies, not a second reference.
- The state, encoded as JSON, is at most `max_state_chars` characters. If a tool leaves a longer state, the call is a tool error and its state changes are thrown away. If `init_state` returns a longer state, the dialogue is dropped.
- Anything that must outlive a call goes in the state. Each call runs in a new working directory of its own, which is also where `tempfile` writes. The next call does not see the files in it. The import runs in another directory, so a call does not find a file that the import wrote by its relative path. Keep data that the import builds in module globals. Module globals and files are not part of the state: a later call does not see a changed global, and a rollback does not undo a file. A function that declares `global`, or that changes a module-level collection during a call, is rejected when the dataset loads. Code that fills a collection at import is accepted, for example a registry of tools. Every worker runs the import, so every worker starts with the same globals. A call or `init_state` that changes the module globals when it runs drops the dialogue. A value that becomes an equal value of another type, such as `1` becoming `True`, is a change.

## Arguments and results

- A tool is called as `tool(_state, **arguments)`.
- A tool accepts every property of its schema by name, or takes `**kwargs`.
- A parameter without a default is in the schema's `required` list.
- A call with arguments that do not fit the function's signature is a tool error, and the tool does not run.
- A `str` result goes to the model as it is. Any other result goes as JSON, with `str()` for values that JSON cannot encode. A `nan` in a result goes as `NaN`. A result that JSON cannot encode at all, for example a `dict` with tuple keys, is a tool error.
- The result is at most `max_result_chars` characters. A longer result is a tool error, not truncated.

## Errors

- A tool reports a failure that the model should see, for example "no such order", in one of two ways. Use the way of the API that the tool stands for, so that the model learns the errors it will meet in production. In both, the dialogue goes on.
- A tool can return the error as its result, for example `{"error": "no such order"}`. The model sees it as it sees any result, and the state that the tool left is kept, as for any result. So a tool that returns an error leaves the state as the failed action would leave it, usually unchanged.
- A tool can raise an exception. The model sees `Error: <exception type>: <message>`, clipped to 2000 characters, and the state changes of that call are thrown away.
- A result or a state that breaks a limit is a tool error, and the state changes of that call are thrown away.
- Going past the memory, file size or open files limit raises `MemoryError` or `OSError` in the tool, so the call is a tool error.
- A call that times out, uses up the CPU time limit, calls `sys.exit` or crashes loses the call. The CPU time limit counts per call, from zero in each call. The call runs again with the same state and seed, and the model never sees the lost attempt. A dialogue that loses more than `max_call_retries` calls is dropped.

## Randomness

- `random` and `uuid.uuid4` are seeded for every call, from the dialogue's seed and the number of the call. The same call on the same state with the same seed draws the same values in any worker.
- The order of a set of strings is the same in every worker.
- The clock is not frozen, and `secrets` and `os.urandom` are not seeded. Use `uuid.uuid4` for ids, not `uuid.uuid1`.

## What a tool cannot do

- Use the network or a socket. It gets a `PermissionError`.
- Run another program or start a process. It gets a `PermissionError`. Threads are allowed.
- Go past the limits on memory, CPU time, file size, open files, the time per call, the result length and the state length. These limits are fixed, and a job cannot change them. A job sets only `max_call_retries` and `start_timeout_s` in `rollouts.sandbox`.

## Calls

- The calls of one dialogue run one at a time, in the order that they arrive.

## Limits

| Limit | Meaning | Value |
| --- | --- | --- |
| `call_timeout_s` | The longest one call can run | 10 seconds |
| `max_result_chars` | The longest result of one call | 20,000 characters |
| `max_state_chars` | The longest state, encoded as JSON | 1,000,000 characters |
| `memory_mib` | The most memory one process can use: the worker, or one call | 512 MiB |
| `call_cpu_time_s` | The most CPU time one call can use | 30 seconds |
| `max_file_mib` | The largest file a tool can write | 16 MiB |
| `max_open_files` | The most files a worker can have open, its own included | 64 files |

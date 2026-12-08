<!-- Generated file. Do not edit it: change the source and export it again. -->

# The tools.py contract

## File

- A job has one `tools.py`. Every dialogue runs the same file.
- A job with tools has a `tools.py`. A job without tools has none.
- The file is Python that uses the standard library only. The worker runs Python without site-packages, so importing any other package fails when the worker imports the file. An optional import of another package is allowed, because the file still works without the package. An optional import is one in a `try` block whose `except` handles the missing package, for example `try: import orjson as json` followed by `except ImportError: import json`. An import under `if TYPE_CHECKING:` is allowed, because it never runs. A relative import is rejected.
- The file is parsed when the dataset loads. It is not imported or run at that point.
- The worker imports the file once when it starts. Before a job calls the teacher or rolls out a dialogue, it starts one worker. If that import fails, the job stops. If a later import fails, the dialogue is dropped.
- The module-level code leaves no thread running, and no child process, running or exited, when the import ends. Otherwise the worker does not start, as when the import fails.
- The module-level code leaves no file open when the import ends. A socket or a pipe counts as an open file. Read what you need at import, or open the file in the tool. Otherwise the worker does not start, as when the import fails.
- The module-level code sets no signal handler and no interval timer.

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

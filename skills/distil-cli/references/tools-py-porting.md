# Porting tools to a tools.py

A port turns a customer's tool code into one `tools.py` that follows the contract (`tools-py-contract.md`). This file holds the patterns of a port. `tools-py-example.md` shows a complete port that uses each of them.

## Layout of a port

A ported `tools.py` has five parts, in this order:

1. Imports, from the standard library only (`tools-py-contract.md` § File).
2. Shims: short classes and functions that replace the framework and third-party names that the tool bodies use. A shim keeps the original name, so the body that calls it does not change.
3. Read-only reference data as module constants, or the path to it in `tools_data/` when it is more than a short literal. No call changes them.
4. `init_state(initial_state)`, which builds the dialogue's state.
5. The tool bodies, grouped by source file. Each group starts with a comment that names the source file.

The tool bodies stay as close to the original as the contract allows, and the shims hold the changes. A reviewer can then compare each body with its original line by line, and every difference outside the shims is one that the contract forced. The example shows the five parts, with a comment line over each (`tools-py-example.md` § The port).

## Shims per dependency

Classify each dependency of a tool by what the original depends on. Each kind has its own port.

| The original depends on | The port |
| --- | --- |
| Plain Python and mock data | The data that tools change goes into `initial_state`. The rest stays as constants. |
| An agent framework | A shim with the framework's names over `_state`. The tool bodies stay as they are. `async def` becomes `def`. |
| A database | Tables become lists or dicts in `_state`, keyed by `str`. Queries become lookups in a shim. Tables that no tool changes can go into a read-only SQLite file in `tools_data/` instead (`tools-py-writing-rules.md` § Use SQLite read-only). |
| A network service | The client becomes a shim that reads and writes `_state`. Errors follow the real API: the same error values or exceptions that production returns. |

Plain Python and mock data. A mock dict that a tool changes moves into the state, and the body reads it from `_state`:

```python
# original: STOCK[plant_id] -= quantity
_state["stock"][plant_id] -= quantity
```

An agent framework. The shim gives the injected context and the decorator the framework's names, and the context reads the state. Each body builds the context from `_state` in its first line. The contract allows no `async def` (`tools-py-contract.md` § Functions). After the port no tool waits for real I/O, so each `await` goes.

```python
class ToolContext:
    def __init__(self, state):
        self.store = state

def tool(function):
    return function
```

A database. Each table becomes a dict in `_state` keyed by the row's id as a `str`, or a list when the table has no key. The shim answers the queries that the tools make with lookups:

```python
class OrdersDb:
    def __init__(self, state):
        self.rows = state["db"]["orders"]

    def fetch_order(self, order_id):
        return self.rows.get(str(order_id))
```

A network service. The client becomes a shim with the same class name and method names, over a part of the state that holds the service's data. It raises the same exception type with the same message as the real API, also for cases that the original code does not show, for example an unknown id. The user's approval or the customer's traces give those answers.

```python
class CourierClient:
    def __init__(self, state):
        self.data = state["courier"]

    def get_slots(self, postcode):
        if postcode not in self.data["slots"]:
            raise CourierError(f"no service in postcode {postcode}")
        return self.data["slots"][postcode]
```

Neither the port nor any test calls a live service or a live database. A tool cannot use the network (`tools-py-contract.md` § What a tool cannot do). When the agent compares the port with an original that needs a database or a network service, the original runs with a fake in place of the real client: a class with the client's name that holds the logic of the port's shim. Put the fake in place before the original module is imported, for example as a fake module under the client library's name on the path, because a client can connect when the module builds it. That comparison checks the tool bodies only. The fake raises the original's own exception classes, the ones that the original imports from the client library and catches, for example the client's decline exception. The original's `except` clauses then run as they do in production. An exception class that the port's shim defines has the same name but is a different class, so the original's `except` clause does not catch it. The example has a framework shim and a network shim (`tools-py-example.md` § The port), and it says how its original ran (`tools-py-example.md` § Approval 3: the differences).

## State and constants

Data that a tool changes goes into `initial_state`, and `init_state` puts it into the state. Data that no call changes stays as module constants. This keeps the state small, under `max_state_chars` (`tools-py-contract.md` § Limits), because the state goes with every call and only the changed data must go there.

Data that no tool changes can still belong in `initial_state`. Sort it by its scope in production. Data that is the same for every conversation, for example a product catalog, fares or a policy, stays as constants. Data that in production belongs to the caller or to one conversation, for example their account, orders or device, varies between real conversations. The original often holds one fixed caller, because its data is a mock or a test fixture. As constants, that caller is the same in every rollout. In `initial_state`, each rollout spec can describe a different caller, so the dialogues vary as production does. The cost is a larger state on every call. Propose the split in the port plan, and the user decides. If the user does not decide, keep the data as the original holds it.

Constants that are more than a short literal go into a data file in `tools_data/`, and so does a data file that the original loads. `tools.py` is at most 100,000 bytes, and the scenario writer reads all of it. The docstring of `tools.py` then describes the data, because the scenario writer sees only the names and sizes of the data files (`tools-py-writing-rules.md` § Put shared data in tools_data/).

`init_state` copies the data that it keeps from `initial_state`, for example with `copy.deepcopy`, and does not return the caller's dicts or lists. It raises an exception when `initial_state` does not fit the state shape, so a bad spec fails at `init_state` and not at a later call.

The split also follows the contract rule on module globals (`tools-py-contract.md` § State). A function that changes a module-level collection is rejected when the dataset loads, and a later call does not see a changed global. So a mutable module global of the original, for example a stock dict, cannot stay a global in the port when a tool changes it. In the original such a global is often one object for the whole process, so every conversation shares it. In the port each dialogue starts from its own `initial_state`. That is a change in behavior, and the user decides whether it is acceptable.

The state is plain JSON. Convert the data that moves into it:

- Int keys become `str` keys.
- Tuples and sets become lists.
- A `defaultdict` or `OrderedDict` becomes a plain `dict`.
- A second reference to a `dict` or `list` becomes its id or a copy.

The example keeps `PLANTS` as a constant and moves `STOCK` into the state (`tools-py-example.md` § The port). Its port plan gives the reason for each (`tools-py-example.md` § Approval 1: the port plan).

## Errors

A tool reports a failure the same way as the production API that it stands for, so that the model learns the errors it will meet in production (`tools-py-contract.md` § Errors). Read the original to find which failures it returns and which it raises. For a database or network shim, the user or the customer's traces say how production answers.

| The tool | The model sees | The state |
| --- | --- | --- |
| Returns the error, for example `{"error": "no such order"}` | The result, as any result | The tool's changes stay |
| Raises an exception | `Error: <exception type>: <message>`, clipped to 2000 characters | The call's changes are thrown away |

A framework can turn an exception into a result of its own, for example `{"error": "<type>: <message>"}`. The port has no such framework, so the same exception reaches the model as the text above. The type and the message stay the same, but the format and the state differ. If the user wants the framework's format, catch the exception in the tool and return the framework's result. The state changes of that call then stay, as in the original.

The example has a tool that returns an error and a tool that lets the shim's exception rise (`tools-py-example.md` § The port). It also shows how the two formats differ (`tools-py-example.md` § Approval 3: the differences).

## Names

A port joins several source files into one module, so names from different files can collide. List every top-level name of every source file before joining them: functions, classes, constants and imported names. The contract rejects two top-level `def` statements with the same name, but it does not detect a class or an assignment that hides a function (`tools-py-contract.md` § Functions). A hidden name changes behavior without an error.

- If two names that are not tools collide, rename each with a prefix from its source file, for example `catalog_format_price` and `delivery_format_price`, and change every call in that file's bodies. Rename them also when they do the same thing, so that a reviewer can see which file each call came from.
- If an imported name collides with a name of another file, rename it the same way.
- If two tools have the same name, send the collision to the user. The job description holds one tool per name, and a call can run only a tool that has a function with its name. Only the user knows which tool the job keeps, or which new name a tool gets in the job description.

The example has a `format_price` in each file (`tools-py-example.md` § The original project), and its port renames them (`tools-py-example.md` § The port).

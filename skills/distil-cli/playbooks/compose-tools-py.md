# Playbook: Compose tools.py

Writes a `tools.py` for a user who has the tool definitions but no tool code that can be ported:
the tools call services you cannot read, or the code does not exist yet. A `tools.py` is the code
that answers the job's tool calls during a simulated conversation: one Python file, standard
library only, with one function per tool in the job description. When the user has tool code or
a mock backend, port it instead (`playbooks/port-tools-py.md`).

```
 1 inventory ─► 2 ◆ behaviour and state ─► 3 write ─► 4 check against the contract
                                                                │
   ┌────────────────────────────────────────────────────────────┘
   ▼
 5 run in plain Python ─► 6 ◆ sample calls ─► 7 upload ─► Dataset with tools.py
   ▲                           │
   └────────── repair ◄────────┘
```

The user approves twice: how the tools behave and what the state holds (step 2), and the results
of a set of sample calls (step 6). No code shows how the user's production systems behave, so
both approvals are about facts only the user has.

Read `references/tools-py-contract.md` before step 1. `references/tools-py-example.md` shows a
finished file.

> Never call a live service, at any step. The file you write uses no network, and you learn how
> a tool behaves from the user, from its definition and from traces, not by calling it.

## Inputs

| Input | Values |
|---|---|
| tools | the tools in the job description (`job_description.json`): names, argument schemas and descriptions |
| the scope | the item "The tools and their data" from Phase 1: what each tool reads and changes, the records behind them, the errors production returns |
| traces | the user's production traces with tool calls and results, if they have them. They show real arguments, real results and real errors |

Keep the file, the test code and its output in `<model-name>/tools-py/` of the project directory
(`playbooks/run-log.md` § The project directory).

## Step 1: Inventory

For each tool in the job description, write down: what it reads, what it changes, what it
returns on success (the exact fields), and each error production returns and when. Take this
from the tool's description, the user's answers and the traces. Mark every point you had to
guess.

## Step 2: ◆ Behaviour and state

Design the state: one plain JSON object that holds every record the tools read or change
(`references/tools-py-contract.md` § State). Decide which parts a scenario sets through
`initial_state` (the customer, their orders, the stock) and which are the same in every
conversation.

Present to the user, in one message: the inventory of step 1 with your guesses marked, the shape
of the state with one filled example, and what a scenario can set. The user corrects it and
approves. Their answers are the specification of the file, so record them in the run log.

## Step 3: Write tools.py

- `init_state(initial_state)` builds the state from a scenario's `initial_state`, fills in
  defaults for what the scenario leaves out, and raises on an `initial_state` production could
  not be in. The platform then skips a generated scenario with such a state, and you can check
  the scenarios you write with the same function.
- One top-level function per tool, with the tool's name, `_state` as its first parameter and the
  schema's properties as the others. It reads and changes `_state` in place.
- Each error is reported the way production reports it: returned as a result, or raised.
- Keep each tool as simple as the behaviour the user approved. Do not add behaviour nobody
  described.

## Step 4: Check the file against the contract

Go through `references/tools-py-contract.md` rule by rule: standard library only, no `async def`,
a function for every tool, a state of plain JSON, results and state within the limits, no network
and no other program.

## Step 5: Run it in plain Python

Write a small test script that builds a state with `init_state` from an example `initial_state`
and calls each tool as `tool(state, **arguments)`: a normal call, a call for each error, and a
sequence in which one tool changes what another returns. Check that the state is still plain
JSON after every call. Two rules of the contract do not show in a plain call, so test them
directly: when a tool raises, the platform throws away the state changes of that call, so a tool
must not rely on a change it made before raising; and no call may change data outside `_state`
(a module-level list or dict), which ends the conversation on the platform.

## Step 6: ◆ Sample calls

Show the user the calls and their results, grouped by tool, and ask whether production would
answer the same. Repair what they correct and run the script again, until they approve.

## Step 7: Upload the Dataset with tools.py

Only for a request to write `tools.py` alone. Inside the workflow, skip this step: Phase 2
uploads `tools.py` with the root Dataset.

`tools.py` gets into a Dataset only by an upload: put it into the Dataset's directory with the
other files and create the Dataset (`jobs/create-dataset.md`). The upload checks the form of the
file and does not run it.

## Output

`tools.py` in the project directory, and in a Dataset when Step 7 ran; the user's two approvals
and the list of what a scenario can set, in the run log.

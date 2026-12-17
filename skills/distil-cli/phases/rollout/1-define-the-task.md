# Phase 1: Define the Task (rollout track)

| | |
|---|---|
| **Input** | the first Dataset; whatever the user has given (a written spec, tool code, test scenarios, traces, a description in chat) |
| **Output** | the scope in the run log; a draft `job_description.json` with the fields that define the task; `tools.py` when the model calls tools |
| **Gate** | the user confirms the task definition. `tools.py` gets its own approvals inside the playbook that writes it |
| **Uses** | `references/job-description.md`, `references/data-preparation/overview.md`, `references/rollout-specs.md`, `references/tools-py-contract.md`, `playbooks/port-tools-py.md`, `playbooks/compose-tools-py.md` |

## Goal

Understand the conversations well enough to simulate them: who talks to the model and what they
want, which tools the model has and what data is behind them, and what must be true at the end
for a conversation to count as a success. On this track the model is trained and scored on whole
conversations that are played out against a simulated user and the tools' code. Three written
results carry the definition, and every later step reads them: the job description, `tools.py`,
and the meaning of "goal reached".

Every session gets there differently. Some users hand over a specification and their agent's
code, some upload evaluation scenarios or logs, and some explain the problem in conversation.
Read everything the user gave first, then ask only for what is still missing, a few questions at
a time. Record what is unknown as an open question rather than filling it in yourself.

When `tools.py` is to be composed (`playbooks/compose-tools-py.md`), do not read traces and seed
rows here. Take only their counts until step 2 of the compose playbook.

## What this phase must produce

### The scope

Write these into the scope file that the run log header names. Phase 3 checks the test scenarios
against them, so state each one concretely.

| Item | Done when you can state |
|---|---|
| **The job** | what the assistant is for, who talks to it and through which channel (typed chat, a voice transcript, another program), and which mistakes are costly (for example an action on the wrong record against a refusal of a valid request) |
| **The scenario inventory** | every kind of conversation production has: what the user wants, how they open, what they know and what the assistant has to ask for, and how the conversation ends. Include how users behave: cooperative, vague, changing their mind, asking for two things, leaving in the middle. Give the languages and the usual number of turns. Mark each kind as common, or rare but important |
| **The tools and their data** | for each tool: what it reads, what it changes, and the errors production returns. For the data behind the tools: which records exist (accounts, orders, appointments), and what differs from one conversation to the next. A model without tools has no such item |
| **The policies** | the rules the assistant must follow whatever the user asks: what to confirm before an action that cannot be undone, what to verify first, when to hand over to a person, what never to disclose |
| **The out-of-scope requests** | what users ask for that the assistant should not handle, how often, and what it should do then |
| **Goal reached** | for each kind of conversation, what must be true at its end: the right tool called on the right record with the right arguments, correct information given, no action claimed that was not made, no policy broken. This is what the judge checks |
| **The available data** | the tool code or a mock backend, written test scenarios and who wrote them, traces, the production model and how good it is, and a production system prompt the model must keep using, if there is one |

The scenario inventory is the item most often left incomplete, because the user's examples show
the conversations that go well. Ask directly: "What do users ask for besides these?", "How do
conversations go wrong?", "Which conversations are rare but matter most?"

With no scenarios and no logs from the user, the inventory comes only from their answers, so ask
about every item, and ask for one example conversation of each common kind, typed or pasted in
the chat.

**Check the track.** The scope now shows how long a conversation is and how hard the task is.
When it shows a short and easy task (one or two user turns, few rules, a strong LLM that is
almost always right), go back to `phases/0-start.md` Step 2 before the gate.

When you notice a conversation a reasonable person could judge either way (the user got what they
asked for, but the assistant skipped a confirmation), ask the user how to judge it, with a short
example, instead of deciding it yourself.

### The job description

Write a draft of the fields of `job_description.json` that define the task (format and rules:
`references/job-description.md`).

| Field | What goes in it |
|---|---|
| `task_description` | what the assistant does and how it behaves, as the user understands it: the user's own specification or system prompt as written, or a draft you write from the conversation. Check that it covers every kind of conversation in the inventory and every policy, or that the kind is out of scope. Every rule in it comes from the user. Record the source of each rule in the run log, and ask instead of inventing a rule for a case nobody covered |
| `tools` | the tool definitions the model may call, with the names and parameters production uses |
| `llm_as_a_judge_instructions` | what "goal reached" means, written for the judge that reads a finished conversation: what must have happened, and what fails a conversation even when the user left satisfied. The judge sees the conversation with its tool calls and results, and the scenario's own criteria when it has any (`references/rollout-specs.md` § Evaluation criteria). It is part of saying what "correct" means, so it is written here |

The fields that say how to make data are written later, for each run that makes rows
(`playbooks/make-rows.md`).

### tools.py

A job with tools needs one `tools.py`: plain Python that answers every tool call during a
simulated conversation, from a state it builds for each conversation
(`references/tools-py-contract.md`). A job without tools has none.

- **The user has tool code or a mock backend:** port it with `playbooks/port-tools-py.md`. Code
  that holds only records, constants or default states, and no tool function, is not tool code:
  it is a document for `playbooks/compose-tools-py.md`.
- **The user has only the tool definitions:** write it with `playbooks/compose-tools-py.md`, from
  the scope item "The tools and their data".

Both playbooks hold their own approvals by the user, and neither calls a live service. Their
last step uploads a Dataset with `tools.py`. Skip that step here: the root Dataset that Phase 2
creates carries `tools.py` and its `tools_data/`, and the platform checks the files when that Dataset is created. Record which parts of
the state a scenario can set (`initial_state`), because Phase 3 writes test scenarios with them.

## Exit

Present the task definition to the user in one message:

- the scenario inventory as a list, each kind marked common or rare;
- the tools, the data behind them, and what a scenario can set;
- the policies and the out-of-scope requests;
- what "goal reached" means;
- the available data;
- the draft job description, and where the approved `tools.py` is;
- the open questions.

The user confirms or corrects it. Save the draft and `tools.py` in the project directory, write
the scope into the run log header (`playbooks/run-log.md` § 1. Header), and mark Phase 1 done.
The user agrees the job description at the end of Phase 2, after the teacher check. Once agreed,
it is not changed.

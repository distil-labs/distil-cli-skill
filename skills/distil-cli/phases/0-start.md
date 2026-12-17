# Phase 0: Start

| | |
|---|---|
| **Input** | what the model does; what the user has: an LLM in production, files, both, or only a task |
| **Output** | the project directory and run log; the task type and the track; the first Dataset id; whether traces, labelled rows and train rows exist |
| **Gate** | the user agrees to how the model will be built |
| **Uses** | `jobs/inference-endpoint.md`, `jobs/create-dataset.md`, `playbooks/run-log.md` |

## Step 1: Set up

Install or update the CLI and this skill and sign in (`references/execution/README.md` § Set up
the CLI), choose the backend, and create the project directory and `log.md` (`playbooks/run-log.md`). Copy the user's
files into `raw-inputs/` unchanged.

Read the balance (`distil billing balance`, or `balance()` on the REST API), tell the user what
the work costs (`SKILL.md` § What the work costs), and write the balance in the run log.

## Step 2: Choose the task type and the track

The skill builds a model on one of two tracks. You choose the track; the user is not expected to
know what the tracks are, and they do not need to learn it.

- **One-shot track.** The model is built and scored on single answers: one input, or one turn
  after a fixed history, compared with a reference. It is the faster and cheaper track.
- **Rollout track.** The model is built and scored on whole conversations, played against a
  simulated user and the tools' code, and the score says whether each conversation reached its
  goal. It takes longer and costs more, and it is the only track on which this workflow trains
  with RL.

Ask what the model does before asking what data exists. Five questions, all about facts the user
knows:

1. What does one request to the model contain, and what does the model return?
2. Does the model call tools? If it does, does the application send each tool's result back to
   the model, so that the model continues from it?
3. How many times does a user usually speak in one conversation?
4. How well does the current model, or a strong LLM, do this today, and where does it fail?
5. Which matters more for the first model: having it soon, or the best score it can reach?

Questions 3 and 4 decide the track, and question 5 decides one case of the table below. The
answers to questions 1 and 2 give the task type, and Phase 1 builds the scope on them.

Two things decide the track: how long a conversation is, and how hard the task is.

| | An easy task | A hard task |
|---|---|---|
| **One or two user turns** | one-shot | rollout |
| **More than two user turns** | rollout; one-shot when the user answers question 5 with "soon" | rollout |

- **Length sets the default.** A model that answers once, or within one or two user turns, goes
  on the one-shot track. A longer conversation goes on the rollout track.
- **Difficulty can change it, in both directions.** A hard task goes on the rollout track even
  when it has one turn, because the workflow trains with RL only there. An easy task with more
  turns goes on the one-shot track when the user wants the first model soon.
- **Signs of a hard task:** strong LLMs still get it wrong, many tools or tools that change
  records, several model steps after one user message (tool calls that build on each other),
  policies with conditions, long reasoning before the answer, or success that depends on how the
  whole conversation ends. One clear sign is enough. **Signs of an easy task:** a fixed set of
  labels or a short answer, few rules, at most one tool, and a strong LLM that gets it right
  almost every time. A task with none of the hard signs is easy.
- **A hard task with one turn** is played as a conversation with one user message: the simulated
  user writes the request a scenario describes, the model answers (after its tool calls, when it
  has tools), and the conversation ends.
- **When you cannot tell how hard it is, go by the length.** A project that starts on the
  one-shot track can move to the rollout track later, when fine-tuning stays below the target:
  its train rows carry over, because both tracks fine-tune on the same rows.

Longer conversations are usually also the harder tasks, so the two usually agree.

The track then gives the task type (`references/task-types.md`):

| Track | The model returns | Task type |
|---|---|---|
| one-shot | text or a label for one input | `question-answering` |
| one-shot | a conversational turn or a tool call | `chat-completion` |
| rollout | anything | `chat-completion`: this workflow uses no other task type on the rollout track. A single-turn task is a conversation with one user turn |

**Inputs with images** always go on the one-shot track: a visual task is `question-answering`,
and every row comes from a relabelled trace or from the user's own rows
(`references/visual-tasks.md`).

What the user has does not decide the track. Traces are relabelled into rows on both tracks. On
the one-shot track they become test rows and train rows. On the rollout track they become train
rows and test rows that give a second score, and the test scenarios come from the user or are
generated: say so to a user who has only logs.

◆ Tell the user how the model will be built, in two or three plain sentences, and get their
agreement. Do not use the track names and do not explain the tracks. Say what will happen and
what you need from them:

- one-shot: "I will build the model from examples of single requests with their correct answers,
  and score each answer. I will need examples or logs if you have them, and your rules for what
  a correct answer is."
- rollout, a model with tools: "I will build the model by playing out whole conversations between
  a simulated user and the model, with your tools reproduced in code, and score whether each
  conversation reaches its goal. It takes longer and costs more than scoring single answers, and
  it measures what your users will see. I will need you to tell me how your tools behave."
- rollout, a model without tools: the same without the part about tools. Say instead: "I will
  need you to tell me what your users ask for and when a conversation counts as successful."

When the user wants the faster and cheaper way instead, use the one-shot track and record their
decision.

Phase 1 checks the choice again once the scope is written, and comes back to this step when the
scope shows other answers to questions 3 and 4. Nothing has been built by then. When the task
type changes with it, upload the first Dataset again with the new `base.task`, and get the user's
agreement again.

From here on, read only the phase files of the chosen track: `phases/one-shot/` or
`phases/rollout/`.

## Step 3: Choose the entry point

Ask what the user has. Every entry ends in a Dataset; the later phases do not depend on which.

| The user has | Entry |
|---|---|
| An LLM in production, called by an application through an OpenAI-compatible chat API that can be pointed at another base URL | A |
| An endpoint that already holds traffic | A, from Step A3 |
| Files: labelled rows, train rows, unlabelled inputs, logs, or any mix | B |
| On the rollout track, only tool code or written test scenarios, and no rows or logs | C, from Step C2: neither file goes into the first Dataset |
| Only a task: the user can say what goes in and what a correct answer is, and has no data | C |

The production model does not have to be one OpenRouter serves. The endpoint forwards each call to
a fallback model, which is named by an OpenRouter slug: the production model itself when OpenRouter
serves it, otherwise the closest model it does serve (for example for a private fine-tune). Tell the
user that the fallback, not their own model, answers through the endpoint until a trained student is
in place.

A user with files and a production LLM can do both: upload the files now (B) and put an endpoint in
place for the next cycle.

## Entry A: inference endpoint

The production model's traffic becomes **traces**: real inputs that can be relabelled into test
and train rows.

1. **A1.** Create a collecting endpoint with the production model, or its closest OpenRouter
   equivalent, as the fallback (`jobs/inference-endpoint.md`).
2. **A2.** The user moves the application onto it. Wait until there are enough traces. The test
   set, the first train set and the generation context all draw on them, and each trace is used
   once (`references/platform.md` § The expand operations): plan for a few hundred for the test
   set, a few hundred for the first train rows, and more as generation context. Agree with the
   user when to come back, and stop until then. On the rollout track, do not stop: traces are
   needed only for the second score in Phase 3 and for train rows in Phase 4, and there is no
   generation context. Create the first Dataset as in Entry C (Step C2) and continue with
   Phase 1 while the traces collect.
3. **A3.** Create a traces object from the endpoint's records, and a Dataset from it
   (`jobs/create-dataset.md`), with a draft config and job description: the task type
   (`references/task-types.md`), the user's description of the task, and the defaults. Phase 1
   and Phase 2 settle the real values.

The traces hold the production model's answers, not verified labels. They become test or train
rows only through relabelling (Phase 3, Phase 4).

## Entry B: dataset upload

1. **B1.** Sort the user's files by what they are:
   - rows with answers the user vouches for → candidate test rows (`test.jsonl`), and train rows
     (`train.jsonl`) if there are many;
   - inputs without trusted answers (logs, exported production calls) → `traces.jsonl`, to be
     relabelled later;
   - the task's specification, policies or examples of correct behaviour → material for the job
     description (Phase 1);
   - on the rollout track, the tools' code or a mock backend → material for `tools.py` (Phase 1),
     and written test scenarios → candidate test scenarios (Phase 3). Neither goes into the first
     Dataset. Code that holds only records, constants or default states, and no tool function,
     is a document for `playbooks/compose-tools-py.md`, not code to port.
2. **B2.** Convert them into the Dataset format (`references/data-preparation/overview.md` and the
   file for the task type). Remove fields that leak the answer, such as a rationale. When
   `tools.py` will be composed (`playbooks/compose-tools-py.md`), read no record of the traces
   or rows. Check only the counts of kept and skipped records.
3. **B3.** Upload with a draft config and job description (`jobs/create-dataset.md`).

## Entry C: a task, no data

The platform can make every row: generation into an empty split runs zero-shot from the job
description (`references/data-preparation/overview.md` § Empty splits).

1. **C1.** Tell the user what this means: every row is generated, so the scores show how well the
   student learns the teacher's reading of the task, not how it does on production inputs. Real
   rows make the scores closer to production. Say once that inputs they write with their correct
   answers, or an open dataset they choose, can go in through Entry B instead, and that an LLM in
   production can sit behind an endpoint (Entry A). Do not press: the choice is theirs. On the
   rollout track, say instead that every test scenario is generated, and that scenarios the
   user writes themselves make the scores closer to production.
2. **C2.** Upload a config and a draft job description with no data files
   (`jobs/create-dataset.md`): the task type (`references/task-types.md`), the user's
   description of the task, and the defaults.

Whichever entry, check the task type against the answer format before the first upload
(`references/task-types.md`): an answer that calls tools is `chat-completion`, never
`question-answering`. Tools written into the row text of a question-answering task are just text to
the platform, so nothing warns about it.

## Step 4: Record

Write to the run log: the task type, the track and the user's answers it was chosen from, the
entry, the first Dataset id in the lineage, and the counts of labelled rows, train rows and
distinct traces. On the rollout track, also record whether tool code and written test scenarios
exist, and their paths in `raw-inputs/`. Phase 1 needs to know what data exists, Phase 2 whether labelled rows exist for the teacher check, Phase 3
whether there is a candidate test set and traces, and Phase 4 whether there are traces for the
first iteration.

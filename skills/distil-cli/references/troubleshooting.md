# Troubleshooting: the job succeeded and the result is wrong

Read this when a job ends in `JOB_SUCCESS` and what it made is not what was asked: rows of the
wrong length or format, too few rows, a job far slower than its size, a trained model no better
than the base model. Most of these leave no error, so the log alone does not say what to change.

How to use it:

1. **Name the symptom from the output, not from the log.** Measure the rows: count, length,
   format, labels (`../jobs/generate-synthetic-data.md` Step 5).
2. **Find the cause before you change a setting.** Each symptom below lists its causes, most
   likely first, with the cheapest check for each. Run the checks in order. A check reads rows
   or a log you already have, so it costs nothing.
3. **Change the lever for the cause you found**, and confirm it on a small run sized to the
   request (§ Small runs).

Changing one setting per run without a cause in mind is the slow path: with jobs that take tens
of minutes, six guesses are an afternoon.

## Rows shorter or longer than asked

| Cause | Check | Lever |
|---|---|---|
| The teacher copies the length of the example rows | the new rows are about as long as the existing rows | ask for the length in `synthetic_data_generation_instructions` (`job-description.md`) as something the teacher can count: "at least 100 speaker turns", "8 to 12 emails". Or ask the user for a few longer examples |
| Several rows per teacher call share one reply | `synthgen.generation_in_single_call` is above 1 and the rows are long | `synthgen.generation_in_single_call: 1` |
| The reply is cut at the token cap | rows end mid-sentence, or batches come back empty | raise `synthgen.teacher_max_tokens` |
| Rows of the right length are dropped by the length cap | the log lists `Serialized conversation exceeds max length` | raise `synthgen.validation_max_total_length`; it counts the whole row, reasoning included |
| Rows have more assistant messages than the model gives in production | count the assistant messages per row | `base.max_assistant_turns: 1` in the next Dataset's config, when every real conversation has one (`data-preparation/rows.md` § Conversation length) |
| The teacher cannot hold the length | the levers above are set and the rows are still short or lose their thread | a stronger teacher (`../playbooks/make-rows.md` § A stronger teacher) |

Rows that vary widely around the target are normal. Generate more than the target and keep the
rows inside the range with a script (`SKILL.md` § Rules: fixing data locally is a normal option).

## Rows in the wrong format, or with missing or extra fields

| Cause | Check | Lever |
|---|---|---|
| The format is taken from the split's existing rows, not from the task description | the new rows look like the old rows, and the task description says something else | change the existing rows to the new format first: download, rewrite with a script, upload as a new Dataset, then generate on it |
| The teacher wraps the answer in prose or adds fields | read five rows | state the exact format in the generation instructions and reject the rest with `synthgen.validation_instructions` |
| The task description contradicts itself | read it as the teacher would | fix the job description (a user decision after Phase 2) |

## Far fewer rows than asked, or none

A run that adds no valid row for 8 batches in a row stops and still succeeds. Its log lists the
most common validation errors of the last batch.

| Cause | Check | Lever |
|---|---|---|
| A structural check rejects the rows | the log names the error | the setting the error names: length cap, format, tool calls |
| The log says `No row of the last batch failed validation` and nothing was kept | the rows were lost before or after the structural checks | replies that do not parse: `synthgen.generation_in_single_call: 1`, a higher `synthgen.teacher_max_tokens`, or another teacher. Near-duplicates: add mutators so the rows differ. The LLM validator: next row |
| The LLM validator rejects most rows | the log line `Synthetic example LLM validation: x/y accepted` is low. The reasons are not in the log | run the same small run once with `synthgen.validation_instructions` removed and read the rows it would have rejected. Then fix what the teacher writes (instructions, or a stronger teacher), or the validator's wording when it rejects good rows |
| Teacher requests fail | the log has `LLM call failed` lines | lower `base.llm_num_parallel_requests`, or another teacher |

## A job much slower than its size suggests

| Cause | Check | Lever |
|---|---|---|
| Few requests in parallel | `base.llm_num_parallel_requests` is at its default of 4 | raise it, for example to 16. It changes speed, not the rows |
| Each call writes one long row | rows are long and `generation_in_single_call` is 1 | this is the price of long rows: plan the time, and run the full job in the background |
| Most rows are thrown away | the count grows slowly although batches finish | fix the rejection first (§ Far fewer rows): a run that keeps one row in five takes five times as long |
| A high-effort or busy teacher | the same run with another teacher is faster | weigh it against label quality |

Before a full run, take the time of the small run and scale it to the full target. If the
estimate is hours, say so in the run log, raise the parallelism, and keep working on something
else while it runs.

## A trained model no better than the base model

| Cause | Check | Lever |
|---|---|---|
| A reasoning student learned to skip its reasoning where the task needs it | the wrong answers are mostly the ones with an empty thinking block, and the train split has rows without `reasoning_content` on inputs like those (often rows the user supplied). Empty reasoning on easy inputs is normal | relabel those rows so the teacher adds the reasoning, or leave them out of the train split, then retrain |
| Answers cut off in evaluation | predictions end mid-answer; training logged that `tuning.max_completion_length` is below the longest completion | raise `tuning.max_completion_length` |
| The training rows are wrong | score the teacher that wrote them on the test set: it is low too | fix the rows, usually with a stronger teacher |
| The test set and the training rows differ in kind | compare a handful of each side by side | generate rows like the test rows (`../playbooks/error-analysis.md`) |
| The metric cannot see the improvement | read ten predictions against their references | a deterministic check for tasks with one right answer |

## Small runs

A small run exists to check one change cheaply. Size it to the request:

- The default smoke is 128 rows (`platform.md` § Smoke runs). When the whole request is smaller
  than a few hundred rows, use a tenth of the request, and at least 8 rows.
- Long rows cost time, not much money. Eight rows of 2,000 words tell you as much about length
  and format as 128 do.
- When a small run passes, go to the full run. Do not spend another small run on a second
  improvement that the first did not show was needed.

## Moves beyond settings

- **Generate more than the target and filter locally** when a share of rows is good and the
  rest fails a check you can code.
- **Split the job in two** when one call cannot do both parts well: generate the inputs first,
  then label them in a second run (upload the inputs and relabel them).
- **Ask the user for a few better example rows** when the examples are what holds the rows back
  (too short, one format only). Do not write example rows yourself unless the user asks
  (`SKILL.md` § Rules).
- **Read the documentation** when a setting does not behave as this skill says:
  https://www.distillabs.ai/docs. Then report the gap (`SKILL.md` § Feedback).

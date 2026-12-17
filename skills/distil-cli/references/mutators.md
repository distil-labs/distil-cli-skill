# Mutators

Mutators control the diversity of synthetic data: each generation call samples one value per
configured mutator and adds it as a directive to the generation prompt. They are configured in
`synthgen.mutators` in `config.yaml`. None are applied by default: without mutators every
example comes from the same prompt, and the only variation is the teacher temperature and the
sampled in-context exemplars.

## The shape

`synthgen.mutators` is a list, one entry per dimension to vary:

```yaml
synthgen:
  mutators:
    - name: complexity
      values: [simple, medium, complex]
    - name: topic
      values:
        - "about billing disputes: refunds, double charges, invoice errors"
        - "about account cancellation: downgrades and win-back attempts"
        - "about technical support: setup problems and integration errors"
```

| Field | Required | Notes |
|---|---|---|
| `name` | yes | The dimension. Unique across mutators: it labels the sampled value and seeds the mutator's own random stream |
| `values` | no | The values, each a plain string. Leave the field out to have the teacher detect them, which requires a `description` (§ Auto-detected values). An empty list is a config error |
| `method` | no | `fixed` (default) samples from the target distribution. `adaptive` measures what survived validation and samples more of the values that fall behind (§ Adaptive mutators). Any other value is rejected |
| `target_distribution` | no | `uniform` (default), `match_seed` (§ Matching the split's distribution), or one weight per listed value, e.g. `[5, 3, 2]` (normalised) |
| `description` | no | What the dimension means. Required when `values` is left out. Otherwise read only by the classifier, so it matters with `adaptive` and `match_seed` |
| `auto_detect_sample_size` | no | Seed examples the detector sees when `values` is left out. Default `50` |
| `beta` | no | `adaptive` only, 0 to 1, default `0.9`. How far sampling may move away from the target (§ Adaptive mutators) |

Unknown fields are rejected. A weight list needs exactly one weight per value.

A value is one string. Put the detail of a value into the same string after a colon, and quote
it so YAML reads a string: `- "simple: minimal reasoning required"` is a value, while
`- simple: minimal reasoning required` is a YAML mapping and is rejected.

## Prompt composition

Active mutators render one line each under a shared prelude:

```
Important! Make sure to follow those guidelines:
Generated examples should be simple
Generated examples should be about billing disputes: refunds, double charges, invoice errors
```

Every line is `Generated examples should be ` followed by the value verbatim, so phrase values
to finish that sentence (`about billing disputes`, not `billing`).

Each mutator draws from its own random stream, derived from `base.random_seed` and the mutator
name, so a config reproduces its own draws and renaming a mutator changes them.

## How many, and in what proportions

- One mutator per independent dimension. Two mutators of three values each cover a 3x3 grid
  without enumerating nine combinations.
- Only the dimensions that matter for the task, usually 1-3 mutators of 3-10 values each
  (labels are the exception, § Mutators for labels). More values give each value fewer
  generation calls; fewer limit diversity.
- To skew the mix, give one weight per value: `values: [English, French]` with
  `target_distribution: [3, 1]` asks for English in about three calls out of four.
- A single-value mutator applies the same directive to every call: a constant extra generation
  instruction (for example output length) that leaves the job description unchanged.

## Auto-detected values

When the dimension is known but its values are not, leave `values` out and describe the
dimension. The teacher proposes the values once, at the start of the run:

```yaml
synthgen:
  mutators:
    - name: topic
      description: which part of the product the customer is asking about
```

- The detector reads the job description and a random sample of up to `auto_detect_sample_size`
  the split's rows, and works with an empty split too. It aims at what the task meets in
  production, so expect values the split's rows lack, typically 3-8.
- One teacher call per detecting mutator. An unparsable or empty answer fails the run.
- The detected values are logged (`Detected <name> values from the job description and N
  examples: [...]`) and not written back into the config.
- A weight list is a config error here, since there are no listed values to weight.

Read the detected values in the smoke's log, then copy them into `values` to edit or fix them.
Listed values need no teacher call and give the same values on every run.

## Adaptive mutators

A fixed mutator never checks what came back. The teacher can ignore a directive and validation
drops examples unevenly, so the data can end up short on the values the mutator was added for.
An adaptive mutator measures that and corrects the sampling. Use it when a fixed mutator left
the generated data unbalanced.

```yaml
synthgen:
  mutator_update_frequency: 2
  mutators:
    - name: topic
      method: adaptive
      description: which part of the product the customer is asking about
      target_distribution: [0.5, 0.3, 0.2]
      values:
        - "about billing disputes: refunds, double charges, invoice errors"
        - "about account cancellation: downgrades and win-back attempts"
        - "about technical support: setup problems and integration errors"
```

- Every `synthgen.mutator_update_frequency` batches, the teacher labels each surviving example
  with the value it matches, or "other". Counts for the batches in between are extrapolated.
  Each labelled example is one teacher call, so a higher frequency costs less and measures less
  often.
- Sampling moves towards the values furthest behind the target. The weights are
  `(1 - beta) * target + beta * correction`, so with the default 0.9 every value keeps at least
  a tenth of its target share. Lower `beta` when one value is rejected again and again and the
  mix matters more than reaching it.
- Always write the `description`: the classifier decides from the values and the description
  alone.
- The classifier sees validated examples only, so a value that validation keeps rejecting
  (format, length) is asked for again and again. Fix the value instead; adapting only spends
  teacher calls on it.
- Set the frequency from the run's size. A run makes about
  `ceil(train_generation_target / generation_iteration_size)` batches, and an update after the
  last batch changes nothing, so it updates about `(batches - 1) // mutator_update_frequency`
  times. Aim for at least 3 updates; with 2 or fewer the job logs a warning and the sampling
  barely adapts. At the defaults (1,000 rows, 128 per batch, every 2 batches) a run makes 8
  batches and updates 3 times. A 500-row run (4 batches) updates only once: set
  `mutator_update_frequency: 1` (3 updates). A 10,000-row run updates 39 times, and `5` (15
  updates) spends fewer teacher calls. Rejected examples add batches, so the count is a lower
  bound.
- A smoke (128 examples, one batch at the default `generation_iteration_size`) ends before the
  first classifier run. Set `generation_iteration_size: 32` and `mutator_update_frequency: 1` in
  the smoke config to see it adapt, and restore both for the full run.

## Matching the split's distribution

`target_distribution: match_seed` has the teacher classify the split's rows along the dimension
once, at the start of the run, and uses the proportions it finds as the target. It works with
either `method` and costs one teacher call per row in the split.

- Values absent from the split's rows get zero weight and are never asked for. To get a value the
  split lacks, give explicit weights.
- With no rows in the split, or none that matches any value, the mutator samples uniformly.
- It works per mutator, on any task and any dimension.

## Mutators for labels

A task whose answer is one label from a fixed set takes one mutator over all the labels, one
value per label (`data-preparation/question-answering.md` § Classifying with
question-answering). It is the normal exception to § How many, and in what proportions. A
second mutator whose values bear on the label (a severity, a station, a category) can lead the
teacher to the wrong label. Prefer second mutators that leave the label alone (style, length,
phrasing), and check the labels of the generated rows in the smoke.

## Tool mutator for chat completion

For chat completion with tools, add a mutator with one value per tool:
`data-preparation/chat-completion.md` § Synthetic data with tools.

## System-prompt mutator

With `base.variable_system_prompt` on, add a mutator whose values describe a system message that
changes the correct answer: `variable-system-prompts.md` § Generation.

## Recipes

Three general-purpose mutators to copy. Use one of them at a time: their directives conflict
when combined.

```yaml
synthgen:
  mutators:
    - name: complexity
      values:
        - "simple: straightforward, minimal reasoning required"
        - "medium: some reasoning, a few factors to consider"
        - "complex: multiple factors, nuance, or ambiguity involved"
    - name: length            # or this one, not both
      values:
        - "short: 1-2 sentences, essentials only"
        - "medium: 3-5 sentences, covers main points"
        - "detailed: multiple paragraphs, includes context and nuance"
    - name: specificity       # or this one
      values:
        - "generic: avoid specific references and concrete terms"
        - "specific: use realistic terms and references"
        - "very specific: use precise, domain-heavy terms and references"
```

## Patterns that work

Learned on a classification task with 82 labels; they apply to any task.

- **One value per label, or per slice to cover.** A value that stands for many labels ("one of
  the billing labels") leaves the teacher to choose among them, and the mix comes out uneven.
- **One mutator per dimension, each with its own weights.** Typical dimensions: the answer (the
  label), the message form (a single issue, very short, with typos, several issues, a long
  email), and the language. Separate mutators let each mix be set and checked on its own.
- **Hard cases as their own values, with the deciding facts fixed.** When the teacher gets a
  kind of case wrong because it must work the answer out (a count near a threshold, a date
  computation), write that case as its own value that fixes the deciding facts and the answer
  together ("written between 21:30 and 21:58, before the 22:00 cutoff, so the answer is X"), and
  keep the numbers in the other values away from the hard region. Stating an answer in a value
  only holds when the value fixes everything the answer depends on: the text the teacher writes
  around it can still contradict the stated answer. So the validator re-derives the answer from
  the generated input, and the smoke review checks these rows first.
- **No value flags the answer.** A value worded as "the main thing" or "the real reason I'm
  writing" marks the winning issue in the input, and the student learns the marker instead of
  the rule that decides between issues.
- **Exact days and times, not relative time words.** Relative words in a value can produce
  inputs that contradict themselves ("cancelled last night at 22:15 for tomorrow's order").
  Name the weekday and the exact time instead.
- **Look-alikes next to a value that teaches a decision.** A value aimed at one side of a
  decision needs a value that shares its surface features (wording, framing, topic, order) but
  gets the other answer, for example a request introduced with "First" that still loses to a
  higher-priority one. Without it the student learns the surface feature instead of the deciding
  fact.
- **A new value on an existing train set.** What matters is the mix of the whole train set after
  the top-up, not of the top-up alone. A small top-up (a few hundred rows on a few thousand) can
  put most of its weight on the new value, because the whole set barely shifts. A larger one gives
  the new value a moderate weight and keeps the other values at their usual weights, because
  cutting the other forms shrinks their share of the whole set and can make the model worse on
  them.
- **A smoke that tests a new value: about 70% weight on it**, so the review sees enough of its
  rows. The full run uses the weights above.

## Which option for which problem

- Values unknown: § Auto-detected values. A value comes up short: `method: adaptive` or a
  heavier weight. Proportions should follow the split's rows: `target_distribution: match_seed`.
- Wrong length or difficulty profile: a § Recipes mutator. Near-duplicates of the split's rows:
  `synthgen.validation_similarity_threshold` (`configuration.md`), not a mutator.
- The teacher mislabels rows near a threshold, or rows of one shape: § Patterns that work.

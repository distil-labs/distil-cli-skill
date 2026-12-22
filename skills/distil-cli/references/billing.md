# Billing

What a job costs, how it is charged and refunded, and how many jobs run at once. The commands
are in `execution/cli.md` § Billing.

## Charges and refunds

Long-running jobs are paid from one prepaid balance in US dollars. Everything else is free:
uploads, traces objects, Datasets from traces, model uploads, inference endpoints, API keys,
downloads and reads. A billed job is priced from its data and config when it is submitted, and
the balance is charged then. The charge is the estimate. When a
job fails, its charge is refunded in full to the balance automatically, and the refund shows as
its own line on the billing page. Deployments are the exception: a failed deployment is not
refunded. A job cancelled within 30 minutes of submitting it is refunded in full the same way; a
job cancelled later isn't. A new account starts with $50 of signup credit, which expires 30 days
after signup: whatever is left of it then comes off the balance.

## Prices

| Job | Usage event | Quantity | Priced by |
|---|---|---|---|
| Teacher evaluation | `teacher_eval_tokens` | The tokens in the test set | The teacher |
| Rollout teacher evaluation | `rollout_eval_tokens` | One conversation per test scenario, at the average tokens of a row | The teacher |
| Student evaluation | `teacher_eval_tokens` | The judge's tokens: the tokens in the test set | The judge model (`evaluation.llm_as_a_judge_model_name`) |
| Rollout student evaluation | `teacher_eval_tokens` | The judge's tokens: one conversation per test scenario, at the average tokens of a row | The judge model (`evaluation.llm_as_a_judge_model_name`) |
| Relabel traces, smoke or full | `relabel_tokens` | The relabelled traces times their average tokens, once per teacher in the committee | Each relabelling teacher |
| Synthetic data generation, smoke or full | `synth_data_tokens` | The generation target times the average tokens of a row | The teacher |
| Rollout simulation, smoke or full | `synth_data_tokens` | Two conversations per conversation in the generation target, at the average tokens of a row, for each model that takes part: the teacher (assistant and scenario writer), the user model, and the judge when `synthgen.validation_instructions` is set | Each of those models' synthetic data generation price |
| SFT, smoke or full | `sft_training_tokens` | The train set's tokens times the epochs | The student's tier |
| Rollout RL training | `rl_training_tokens`, `teacher_eval_tokens` | One conversation per train scenario, at the average tokens of a row, once for each event; not multiplied by `num_generations` or epochs | The student's tier; the reward judge (`rollout_rl.judge_model_name`) |
| Deployment | `deployment_created` | 1 | The student's tier |

Every teacher value has its own price, and every student is in the `low`, `medium` or `high`
tier. The teacher choice moves the price of every expand after it, and the student choice the
price of training and deployment. Prices in USD.

The prices are in US dollars per million tokens, with the thinking multiplier already
included in each price. A dry run shows the multiplied token count, billed at the base
model's rate.

#### Teachers for distillation

| Teacher | Teacher evaluation | Rollout teacher evaluation | Relabel traces | Synthetic data generation |
|---|---:|---:|---:|---:|
| `openai.gpt-oss-120b-low-thinking` | $0.63 | $2.20 | $1.50 | $1.80 |
| `openai.gpt-oss-120b-medium-thinking` | $1.26 | $4.40 | $3.00 | $3.60 |
| `openai.gpt-oss-120b-high-thinking` | $1.26 | $4.40 | $3.00 | $3.60 |
| `nvidia.nemotron-3.5-super-vl` | $0.95 | $3.20 | $2.20 | $2.60 |
| `nvidia.nemotron-3.5-super-vl-default-thinking` | $1.90 | $6.40 | $4.40 | $5.20 |
| `zai.glm-5.3-flash-low-thinking` | $0.95 | $3.20 | $2.20 | $2.60 |
| `zai.glm-5.3-flash-high-thinking` | $3.80 | $12.80 | $8.80 | $10.40 |
| `zai.glm-5.3-low-thinking` | $7.40 | $25.00 | $17.00 | $20.00 |
| `zai.glm-5.3-high-thinking` | $29.60 | $100.00 | $68.00 | $80.00 |
| `Qwen3.8-2.4T-A95B-low-thinking` | $12.00 | $40.00 | $28.00 | $32.00 |
| `Qwen3.8-2.4T-A95B-medium-thinking` | $24.00 | $80.00 | $56.00 | $64.00 |
| `moonshotai.kimi-k3.1-pro` | $16.00 | $56.00 | $36.00 | $48.00 |
| `moonshotai.kimi-k3.1-pro-low-thinking` | $16.00 | $56.00 | $36.00 | $48.00 |
| `moonshotai.kimi-k3.1-pro-high-thinking` | $64.00 | $224.00 | $144.00 | $192.00 |
| `moonshotai.kimi-k3.1-pro-max-thinking` | $64.00 | $224.00 | $144.00 | $192.00 |
| `moonshotai.kimi-k3` | $24.00 | $84.00 | $54.00 | $72.00 |
| `moonshotai.kimi-k3-low-thinking` | $24.00 | $84.00 | $54.00 | $72.00 |
| `moonshotai.kimi-k3-high-thinking` | $96.00 | $336.00 | $216.00 | $288.00 |
| `moonshotai.kimi-k3-max-thinking` | $96.00 | $336.00 | $216.00 | $288.00 |

#### Additional teachers for evaluation

Use proprietary teachers for evaluation. Confirm the GLM-5.4 license before using it for
distillation.

| Teacher | Teacher evaluation | Rollout teacher evaluation |
|---|---:|---:|
| `anthropic.claude-haiku-5-5` | $0.80 | $2.80 |
| `anthropic.claude-haiku-5-5-low-thinking` | $0.80 | $2.80 |
| `anthropic.claude-haiku-5-5-medium-thinking` | $1.60 | $5.60 |
| `anthropic.claude-haiku-5-5-high-thinking` | $3.20 | $11.20 |
| `openai.gpt-6-luna` | $0.80 | $2.80 |
| `openai.gpt-6-luna-low-thinking` | $0.80 | $2.80 |
| `openai.gpt-6-luna-medium-thinking` | $1.60 | $5.60 |
| `openai.gpt-6-luna-high-thinking` | $3.20 | $11.20 |
| `google.gemini-3.1-flash-lite` | $2.30 | $8.00 |
| `google.gemini-3.1-flash-lite-minimal-thinking` | $2.30 | $8.00 |
| `google.gemini-3.1-flash-lite-low-thinking` | $2.30 | $8.00 |
| `google.gemini-3.1-flash-lite-medium-thinking` | $4.60 | $16.00 |
| `google.gemini-3.1-flash-lite-high-thinking` | $9.20 | $32.00 |
| `openai.gpt-5-mini-minimal-thinking` | $2.80 | $10.00 |
| `openai.gpt-5-mini-low-thinking` | $2.80 | $10.00 |
| `openai.gpt-5-mini-medium-thinking` | $5.60 | $20.00 |
| `openai.gpt-5-mini-high-thinking` | $11.20 | $40.00 |
| `google.gemini-3.5-flash-lite-minimal-thinking` | $3.40 | $13.00 |
| `google.gemini-3.5-flash-lite-low-thinking` | $3.40 | $13.00 |
| `google.gemini-3.5-flash-lite-medium-thinking` | $6.80 | $26.00 |
| `google.gemini-3.5-flash-lite-high-thinking` | $13.60 | $52.00 |
| `google.gemini-3.8-flash-low-thinking` | $6.60 | $24.00 |
| `google.gemini-3.8-flash-medium-thinking` | $13.20 | $48.00 |
| `google.gemini-3.8-flash-high-thinking` | $26.40 | $96.00 |
| `openai.gpt-6.1-terra` | $8.00 | $28.00 |
| `openai.gpt-6.1-terra-low-thinking` | $12.00 | $42.00 |
| `openai.gpt-6.1-terra-medium-thinking` | $16.00 | $56.00 |
| `openai.gpt-6.1-terra-high-thinking` | $32.00 | $112.00 |
| `qwen.qwen4-max` | $8.60 | $29.00 |
| `qwen.qwen4-max-low-thinking` | $8.60 | $29.00 |
| `qwen.qwen4-max-high-thinking` | $34.40 | $116.00 |
| `zai.glm-5.4-low-thinking` | $8.60 | $29.00 |
| `zai.glm-5.4-high-thinking` | $34.40 | $116.00 |
| `google.gemini-3.5-flash-minimal-thinking` | $14.00 | $48.00 |
| `google.gemini-3.5-flash-low-thinking` | $14.00 | $48.00 |
| `google.gemini-3.5-flash-medium-thinking` | $28.00 | $96.00 |
| `google.gemini-3.5-flash-high-thinking` | $56.00 | $192.00 |
| `anthropic.claude-sonnet-5-5-low-thinking` | $16.00 | $56.00 |
| `anthropic.claude-sonnet-5-5-medium-thinking` | $32.00 | $112.00 |
| `anthropic.claude-sonnet-5-5-high-thinking` | $64.00 | $224.00 |
| `openai.gpt-6.1-sol-low-thinking` | $16.00 | $56.00 |
| `openai.gpt-6.1-sol-medium-thinking` | $32.00 | $112.00 |
| `openai.gpt-6.1-sol-high-thinking` | $64.00 | $224.00 |
| `openai.gpt-6.2-sol-low-thinking` | $16.00 | $56.00 |
| `openai.gpt-6.2-sol-medium-thinking` | $32.00 | $112.00 |
| `openai.gpt-6.2-sol-high-thinking` | $64.00 | $224.00 |
| `google.gemini-3.1-pro-preview-low-thinking` | $18.00 | $64.00 |
| `google.gemini-3.1-pro-preview-medium-thinking` | $36.00 | $128.00 |
| `google.gemini-3.1-pro-preview-high-thinking` | $36.00 | $128.00 |
| `openai.gpt-5.2` | $20.00 | $70.00 |
| `openai.gpt-5.2-low-thinking` | $20.00 | $70.00 |
| `openai.gpt-5.2-medium-thinking` | $40.00 | $140.00 |
| `openai.gpt-5.2-high-thinking` | $40.00 | $140.00 |
| `anthropic.claude-opus-5-5-low-thinking` | $32.00 | $120.00 |
| `anthropic.claude-opus-5-5-medium-thinking` | $64.00 | $240.00 |
| `anthropic.claude-opus-5-5-high-thinking` | $128.00 | $480.00 |

Students:

| Tier | SFT training per 1M tok | Rollout RL training per 1M tok | Deployment | Students |
|---|---|---|---|---|
| `low` | $0.10 | $0.60 | $5.00 | `Qwen3.5-0.8B`, `Llama-3.2-1B-Instruct`, `Qwen3-0.6B`, `LFM2-350M`, `LFM2.5-350M`, `functiongemma-270m-it`, `gemma-3-270m-it`, `gemma-3-1b-it`, `SmolLM2-135M-Instruct` |
| `medium` | $0.25 | $1.50 | $5.00 | `Qwen3.5-4B`, `Qwen3.5-4B-flexible-chat-template`, `Qwen3.5-2B`, `Llama-3.2-3B-Instruct`, `Qwen3-1.7B`, `Qwen3-4B-Instruct-2507`, `LFM2-1.2B`, `LFM2-2.6B`, `LFM2.5-1.2B-Instruct`, `gemma-4-E2B-it`, `gemma-3-4b-it`, `SmolLM2-1.7B-Instruct`, `LFM3-1.7B` |
| `high` | $0.50 | $3.00 | $5.00 | `Qwen3.5-9B`, `Llama-3.1-8B-Instruct`, `Qwen3-8B`, `gemma-4-E4B-it`, `Qwen3.6-35B-A3B`, `Qwen3.6-35B-A3B-flexible-chat-template`, `Qwen3.8-27B`, `Qwen3.8-27B-flexible-chat-template`, `Granite-4.2-8B`, `Nemotron-3.5-Lightning-30B-A3B`, `Qwen4-35B-A3B` |

The dry run is the source of truth: quote its price, not one worked out from these tables.

## Pricing a submission

Every submission is priced with `--dry-run` before it is submitted (`execution/cli.md`
§ Billing), and the price is compared with the balance. A dry run is free, starts nothing, and
takes the same config and job-description overrides as the real submission, so price the exact
run. Read the balance against the whole plan rather than the next submission:
a test set, a train set and a model take at least four full expand runs and a training run.
Training can only be priced once its train set exists, so before generating data, leave room
for it.

A submission the balance does not cover is refused with 402 and creates nothing:
`This job costs $12.40 and your balance doesn't cover it. Please top up to start it.` Never
submit to find out. When the price is over the balance, tell the user both numbers and ask them
to add funds on the billing page, https://app.distillabs.ai/billing. Give them the link: a
browser that `distil billing manage` opens is on the machine the agent runs on, which may not be
in front of the user.

## Several jobs at once

An account runs one job at a time until the user first adds funds. While one of its jobs has not
finished, the platform refuses the next submission and creates nothing. The first top-up on the
billing page lifts the limit for good, and so does a contract with distil labs; the signup credit
does not. Nothing reports which kind of account the user has: the first two jobs submitted
together tell.

The limit applies to every long-running job, smoke or full: teacher and student
evaluations, the expand operations, training and rollout RL, and deployments. A model upload
(`distil slm create`) is refused too while a job runs, although it is free. A job holds the
account's one place from its submission until it ends in `JOB_SUCCESS`, `JOB_FAILURE` or `JOB_STOPPED`
(`platform.md` § Job status), so a cancelled job frees it once it shows `JOB_STOPPED`. A
deployment frees it once its model answers, so a serving deployment holds none. Everything else runs
beside a job: dry runs, uploads, Datasets from traces, downloads, status and logs, inference
endpoints and keys. So price the next job while the current one runs.

The refusal is HTTP 429 with `{"code": "job_limit_reached", "error": "You have reached the
maximum number of jobs for your current account. Wait for a running job to finish, or top up to
remove the limit."}`. The CLI exits 1 and prints `Your account is already running as many jobs
as it can at once.`, then how to add funds (as `{"error": …}` with `--output json`). Nothing is
charged.

**Planning several jobs.** Where the workflow runs jobs side by side (a range of students, the
evaluations that measure the target and the noise, two trainings with different seeds, the
evaluations of the teacher, the base student and a trained model), submit the first, then the
second as soon as the first has its id:

- **Accepted:** the account has no limit. Submit the rest at once.
- **Refused:** submit each next job when the one before has ended
  (`execution/cli.md` § Wait for a job), in the order the work needs its results. Do not
  submit to test the limit again.

Until a second job has been accepted, estimate time as if the jobs run one after another: the time of
a plan is the sum of its jobs' times.

**On a refusal**, do not retry in a loop: wait for the running job to end, then submit the same
job again. The refusal created nothing, so there is nothing to clean up. Tell the user once per
project that their account runs one job at a time until they add funds, with
https://app.distillabs.ai/billing, unless they heard it when you explained the costs. Adding funds
is their decision: carry on one job at a time until they say they have.

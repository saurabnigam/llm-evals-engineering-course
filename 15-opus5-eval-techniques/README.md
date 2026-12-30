# Module 15: Evaluating in the Opus 5 Era

> **The eval harness you wrote in 2024 does not run in 2026, and the parts that still run are measuring something subtly different.**
>
> On the current Claude models covered here, `temperature=0` is rejected. Extended thinking with a fixed `budget_tokens` and assistant prefill are also rejected. Thinking defaults changed, so an old eval config may measure a different and more expensive system. Prompt caching and batches can materially reduce cost, while structured outputs can enforce response shape.
>
> This module is the API-layer half of eval engineering: what changed, what breaks, and what is now possible.
>
> **Prerequisites:** Module 02 (judges), Module 05 (scaling and cost), Module 14 (loop engineering).

---

## In Plain English (start here if you don't write the code)

An **eval harness** is the test suite for an AI feature: a set of saved examples, run against the model, scored automatically. The models changed underneath these harnesses in 2026, and four of the changes matter to anyone who reads the resulting numbers — not just to the people maintaining the code.

**1. AI test results are now a range, not a number.** Harnesses used to have a setting that made the model behave as consistently as possible; that setting no longer exists, and it never worked as well as people believed. So the same test suite run twice gives slightly different answers. This is not a bug to be fixed — it is how the technology works, and the fix is to report results the way medicine reports trial results: an estimate plus a margin of error.

The practical consequence is uncomfortable and worth internalizing: **a 100-example test suite genuinely cannot tell 87% apart from 79%.** If your team argues about whether a four-point movement is real, the answer is usually "there is no way to know" — the suite is too small. Detecting a five-point change reliably takes roughly 900 examples for each version. It takes about 300 to 600 if both versions answer the same examples, you compare them one by one, and they disagree on 10% to 20% of them (Module 07: the numbers are in section 7.3.3, the test is in section 7.4.2).

**2. The model has a "how hard should I think" dial.** It runs from low to max, and it changes both quality and cost—often dramatically and not proportionally. In the illustrative frontier later in this module, the first eleven points cost about 32¢ each. The last step costs $16.70 more and adds 0.4 of a point, which a normal test suite cannot tell apart from noise. Your frontier will differ, so the setting is an empirical product decision; any quality claim that omits it is incomplete.

**3. A refusal must be classified according to the question your eval asks.** If
you are estimating task capability *conditional on an attempted answer*, a
safeguard refusal is **unmeasured** and reduces coverage. If the product must
answer, or the eval is testing correct refusal behavior, that same response is a
measured failure or success. Silently treating every refusal as an ordinary
wrong answer—or silently dropping it—changes the claim.

**4. The model you asked for may not be the one that answered.** When a safety
filter declines a request, some setups send it to another model. That answer
looks like any other answer in your results. Only the model name in the API
response shows who wrote it, and the score then mixes two models. Ask for two numbers: how the whole
product did, and how the named model did on the cases it answered itself.

The rest of the module shows how to implement this and how to measure potential savings rather than assume them. **Terms you'll meet:** *judge* — a model scoring another model's output. *effort* — the think-harder dial. *coverage* — the share of test cases that produced a real result. *contamination* — when the system under test has somehow seen the answers.

Primary references for the changing API claims: [Claude model overview](https://platform.claude.com/docs/en/about-claude/models/overview), [migration guide](https://platform.claude.com/docs/en/about-claude/models/migration-guide), [effort](https://platform.claude.com/docs/en/build-with-claude/effort), [prompt caching](https://platform.claude.com/docs/en/build-with-claude/prompt-caching), and [pricing](https://platform.claude.com/docs/en/about-claude/pricing).

### Opus-era harness checks: what they cover, catch, and enable

| Eval or harness check | What it covers | What it catches | Decision it enables |
|---|---|---|---|
| Repeated trials plus interval | Outcome variability under a pinned configuration | A headline movement that is compatible with sampling noise | Increase sample size, widen the gate, or investigate a real effect |
| Effort sweep | Quality, latency, tokens, and tool turns at each effort level | Paying more for no material gain—or underthinking hard cases | Choose effort by measured value, not model prestige |
| Refusal/coverage accounting | Which cases produced a score and why | Selective missingness hidden inside a pass rate | Report conditional capability separately from product availability |
| Structured judge output | Whether a judge returned the required fields and evidence | Regex/parser failures and missing verdicts | Mark malformed results unmeasured and repair the judge contract |
| Position-flipped, diverse panel | Judge bias across order, lens, and model family | Position bias and correlated blind spots | Keep only panel members that add calibrated coverage |
| Cache telemetry and batch reconciliation | Whether promised cost optimizations actually occurred | Silent cache misses and results joined in the wrong order | Fix the harness before trusting cost or score comparisons |
| Served-model accounting | Which model produced each answer | Another model's answers counted in your model's score | Report the routed system and the requested model separately |
| Context/memory A/B | The exact long-horizon system configuration | Gains caused by compaction, hidden warm state, or answer carryover | Report configurations separately and isolate trials |
| Migration smoke suite | Request validity, truncation, stop reasons, and served model | API changes that look like capability regressions | Repair the harness before comparing model versions |

---

## 15.1 The Model Landscape for Eval Harnesses

| Model | ID | Context | Max output | Input / Output per MTok | Where it belongs in an eval stack |
|---|---|---|---|---|---|
| Claude Fable 5.2 | `claude-fable-5-2` | 1M | 128K | $8 / $40 (cache read $0.20) | Ceiling-setting; cheaper than Fable 5.1 (released Nov 9, 2026; [what's new](https://platform.claude.com/docs/en/models/fable-5-2/whats-new-fable-5-2)) |
| Claude Fable 5.1 | `claude-fable-5-1` | 1M | 128K | $10 / $50 (cache read $0.25) | Ceiling-setting; cheaper to replay long transcripts than Fable 5 because of the 0.025× cache-read rate ([pricing](https://platform.claude.com/docs/en/about-claude/pricing)) |
| Claude Fable 5 | `claude-fable-5` | 1M | 128K | $10 / $50 | Ceiling-setting: hardest reference judgments, adversarial verification |
| **Claude Opus 5.6** | **`claude-opus-5-6`** | **1M** | **128K** | **$4 / $20 (cache read $0.20)** | **Anthropic's recommended starting point since Dec 21, 2026; adopting it as your judge is a measurement change — re-run judge calibration first (§15.4)** ([overview](https://platform.claude.com/docs/en/models/opus-5-6/overview)) |
| Claude Opus 5.5 | `claude-opus-5-5` | 1M | 128K | $4 / $20 (cache read $0.20) | A/B baseline; the default from Sept 22 to Dec 20, 2026; one of the fallback models for Opus 5.6 |
| Claude Opus 5 | `claude-opus-5` | 1M | 128K | $5 / $25 | A/B baseline; last Opus that can disable thinking (≤ `high`) |
| Claude Opus 4.8 | `claude-opus-4-8` | 1M | 128K | $5 / $25 | Fallback target on refusals; A/B baseline |
| Claude Sonnet 5.6 | `claude-sonnet-5-6` | 1M | 128K | $2 / $10 (cache read $0.10) | High-volume judging; re-calibrate before switching from Sonnet 5.5 (released Dec 21, 2026; [overview](https://platform.claude.com/docs/en/models/sonnet-5-6/overview)) |
| Claude Sonnet 5.5 | `claude-sonnet-5-5` | 1M | 128K | $2 / $10 (cache read $0.10) | High-volume judging; re-calibrate before switching from Sonnet 5 (released Sept 28, 2026; [overview](https://platform.claude.com/docs/en/models/sonnet-5-5/overview)) |
| Claude Sonnet 5 | `claude-sonnet-5` | 1M | 128K | $2 / $10 | High-volume judging where κ against humans holds up |
| Claude Haiku 5.5 | `claude-haiku-5-5` | 1M | 128K | $0.10 / $0.50 up to 100,000 prompt tokens; $0.50 / $2.50 above (cache read $0.01 / $0.05) | First-stage screen at a tenth of Haiku 4.5's price; see Module 05 section 5.6c.7 (released Oct 7, 2026; [overview](https://platform.claude.com/docs/en/models/haiku-5-5/overview)) |
| Claude Haiku 4.5 | `claude-haiku-4-5` | 200K | 64K | $1 / $5 | First-stage screen in a cascade; deterministic-ish rule checks |

Of the models in this table, Fable 5.2, Opus 5.6, Sonnet 5.6 and Haiku 5.5 are the [latest](https://platform.claude.com/docs/en/models/overview). The pages of the others give the status "Active (legacy)", for example [Opus 5.5](https://platform.claude.com/docs/en/models/opus-5-5/overview) (checked Dec 30, 2026).

Facts that change harness design, not just the model string:

- **Thinking is on by default from Opus 5 on, and always on in Opus 5.5, Opus 5.6, Sonnet 5.6 and the Fable 5 family.** Omitting `thinking` runs adaptive thinking — unlike Opus 4.8/4.7, where omitting it meant no thinking. If your harness never set `thinking`, it just got more capable *and* more expensive, and `max_tokens` now caps thinking **plus** response text together. A judge with `max_tokens=512` that used to be fine can now truncate.
- **Effort has five levels** — `low`, `medium`, `high`, `xhigh`, `max` — set inside `output_config`, not top-level. The default is `medium` on Opus 5.5, Opus 5.6, Sonnet 5.6 and Haiku 5.5, and `high` on every other model that supports effort ([effort docs](https://platform.claude.com/docs/en/build-with-claude/effort#default-effort-level)).
- **Only some models can turn thinking off.** Opus 5 and Haiku 5.5 accept `thinking: {"type": "disabled"}` at `high` effort or lower, and return a 400 at `xhigh` and `max`. Sonnet 5, Opus 4.8 and older models accept it at any effort. Opus 5.5, Opus 5.6, Sonnet 5.6 and the Fable 5 family cannot turn it off at any level. Sonnet 5.5 rejects `disabled` but accepts `between_tools` at `high` or lower ([thinking types by model](https://platform.claude.com/docs/en/build-with-claude/thinking/reference/configuration#thinking-types-by-model)).
- **The prompt-cache minimum depends on the model.** It is 512 tokens on Opus 5 and later, Sonnet 5.5 and 5.6, Haiku 5.5 and the Fable 5 family. It is 1,024 on Sonnet 5 and Opus 4.8, and 4,096 on Opus 4.6 and Haiku 4.5 ([cache limitations](https://platform.claude.com/docs/en/build-with-claude/prompt-caching#cache-limitations)). A shorter prompt is processed without caching and without an error.
- **Rate limits do not follow you to every new model.** Opus 5 and Opus 5.5 each have their own bucket, separate from the combined Opus 4.x pool. Opus 5.6 shares the Opus 5.5 bucket on the Claude API, but it has its own ramp limit, so raise traffic step by step ([migration guide](https://platform.claude.com/docs/en/models/opus-5-6/migration-guide)).
- **Safety classifiers can decline**, returning HTTP 200 with `stop_reason: "refusal"`. This has a specific and nasty consequence for evals — see §15.4.

### What changes on Opus 5.5 (Sept 22, 2026)

Four of the items below can return an error in code that ran on Claude Opus 5: thinking off, forced tool use, edited history, and the old computer tool ([release notes for September 22, 2026](https://platform.claude.com/docs/en/release-notes/overview), [prefix checks](https://platform.claude.com/docs/en/build-with-claude/preserved-thinking/prefix-checks)). The others raise no error, but they change what your harness measures or pays.

- **Thinking cannot be disabled, at any effort.** `thinking: {"type": "disabled"}` and `thinking: {"type": "enabled", "budget_tokens": N}` both 400 with `invalid_request_error`, but with two different error strings: `"thinking.type.disabled" is not supported for this model. Use "thinking.type.adaptive" and to minimize thinking, set "output_config.effort" to "low".` for the former, `"thinking.type.enabled" is not supported for this model. Use "thinking.type.adaptive" and "output_config.effort" to control thinking behavior.` for the latter — the only lever left is `output_config.effort`. *Why a harness cares:* any thinking-off ablation, or any judge that disabled thinking to save cost, needs a different model (Opus 5) or a different mechanism (lower `effort`).
- **Forced tool use is rejected.** `tool_choice: {"type": "any"}` / `{"type": "tool", ...}` → 400, text: `tool_choice: type "tool" and "any" are not supported for this model.` The same validation applies to the token-counting endpoint (`count_tokens`). *Why a harness cares:* a judge or grader that force-calls a `record_verdict` tool must move to `tool_choice: {"type": "auto"}` + `strict: true`, or to `output_config.format` structured outputs — the same migration Fable 5.1/Mythos 5.1 already forced (§15.1, §15.4).
- **Default effort is now `medium`, not `high`.** *Why a harness cares:* this is the change most likely to go unnoticed — see the silent re-baseline in §15.3.
- **Thinking blocks are bound to model and to an unedited conversation prefix.** Opus 5.5 does not read Fable or Mythos blocks. Its own blocks can be read by Fable and Mythos 5.1 and 5.2, Opus 5.6 and Sonnet 5.6 ([table of model switches](https://platform.claude.com/docs/en/build-with-claude/preserved-thinking#which-model-switches-keep-reasoning)). If the system prompt, the tools or an earlier message changed, a replay can return a 400, or it can succeed without any error ([prefix checks](https://platform.claude.com/docs/en/build-with-claude/preserved-thinking/prefix-checks)). *Why a harness cares:* see §15.6.
- **`computer_20251124` is rejected** on the Claude API and Google Cloud (Bedrock still accepts it); use `computer_toolset_20260801`. *Why a harness cares:* a computer-use eval suite still pinned to the old tool schema needs updating before it runs on Opus 5.5.
- **Text between tool calls now arrives as `thinking` blocks**, empty by default under `display: "omitted"`. *Why a harness cares:* a trajectory judge or UI that reads inter-tool narration as `text` goes silent — see §15.6/§15.8.
- **Two new refusal categories, `bio` and `reasoning_extraction`**, beyond `cyber`. *Why a harness cares:* an eval or judge that asks the model to reproduce its own reasoning in the answer can now be declined — record it as unmeasured, not failed (§15.4).
- **New beta `inline-tools-2026-09-15`** — define or version a tool inside a mid-conversation system message without invalidating the prompt cache. *Why a harness cares:* cheap A/B-testing of tool descriptions/schemas (§15.6, §15.8).
- **Opus 5.5 has its own rate-limit bucket**, separate from Opus 5's and from the Opus 4.x pool. *Why a harness cares:* migrating a suite to Opus 5.5 does not inherit Opus 5's headroom — budget for the new bucket independently.
- **Cache reads are 0.05× base input ($0.20/MTok)**, not the standard 0.1×. *Why a harness cares:* applying the standard 0.1× multiplier to Opus 5.5's $4 input price gives $0.40/MTok — twice the real $0.20 — so a cost model that assumes the standard rate overstates Opus 5.5's cached-prefix cost by 2×.

**September 2026 additions (Fable 5.1 / Mythos 5.1 and platform-wide), all per the [Claude Platform release notes](https://platform.claude.com/docs/en/release-notes/overview):**

- **Fable 5.1 / Mythos 5.1 reject forced tool calls.** Every larger model released after them does too: Opus 5.5 and 5.6, Sonnet 5.5 and 5.6, Fable 5.2 and Mythos 5.2 ([list](https://platform.claude.com/docs/en/agents-and-tools/tool-use/define-tools#forcing-tool-use)). Haiku 5.5, Opus 5 and Sonnet 5 still accept them, but a forced call [skips thinking](https://platform.claude.com/docs/en/build-with-claude/thinking/reference/tool-use#tool-choice) at every effort level. `tool_choice: {"type": "any"}` and `{"type": "tool", ...}` now return **HTTP 400** — only `auto` and `none` remain. Any harness that force-calls a grader or JSON-extraction tool on these models must migrate to [strict tool use](https://platform.claude.com/docs/en/agents-and-tools/tool-use/strict-tool-use) or [structured outputs](https://platform.claude.com/docs/en/build-with-claude/structured-outputs) (see below, and §15.4).
- **Per-message `effort` (beta, header `mid-conversation-output-config-2026-07-01`).** `output_config.effort` can now change mid-conversation via a `role: "system"` message **without invalidating the prompt cache** — the pattern this enables is cheap-effort exploration turns followed by a single high-effort judge turn, in one cached session, instead of two separate calls.
- **Thinking-block replay got stricter.** If the system prompt, the tools or an earlier message changed, replaying a thinking block can now return a **400**. It can also succeed, and then the model works from reasoning about content that has changed ([prefix checks](https://platform.claude.com/docs/en/build-with-claude/preserved-thinking/prefix-checks)). The classic harness bug is to change prompts between runs and reuse a thinking trace from an earlier run.
- **Messages API compaction (beta `compact-2026-09-04`).** A new *on-demand* request — separate from your conversation turns, so it can run in the background — returns a signed summary block covering everything you send it; swap that block in for those messages on your next call. Unlike the threshold-triggered compaction in §15.6, on-demand compaction summarizes the whole request you send it, not just an older portion — there is no automatic "keep the last N turns verbatim" split, so decide what to include before calling it.
- **Computer/browser toolsets went GA Aug 19, 2026** as `computer_toolset_20260801` / `browser_toolset_20260801`, with a different request format than the `computer_20251124` beta. Fable 5.1, Opus 5 and Sonnet 5 still accept the old tool with its beta header. On the Claude API, Opus 5.5 and every model after it reject it, so update a computer-use eval suite before you move it to one of them.

**Fable 5.1 forced-tool-call migration, before/after:**

```python
# Before (Fable 5, Opus 5, etc.) — 400 on Fable 5.1 and the larger models after it:
resp = client.messages.create(
    model="claude-fable-5-1", max_tokens=8000, tools=[GRADER_TOOL],
    tool_choice={"type": "tool", "name": "record_verdict"},   # ← 400
    messages=[{"role": "user", "content": judge_prompt}],
)

# After — structured outputs, no forced tool call needed:
resp = client.messages.create(
    model="claude-fable-5-1", max_tokens=8000,
    output_config={"format": {"type": "json_schema", "schema": VERDICT_SCHEMA}},
    messages=[{"role": "user", "content": judge_prompt}],
)
```

### What changes on Sonnet 5.5, Haiku 5.5 and Fable 5.2 (Sept 28 – Nov 9, 2026)

Nov 11, 2026 update. Sources: the [Claude Platform release notes](https://platform.claude.com/docs/en/release-notes/overview), the [Sonnet 5.5 overview](https://platform.claude.com/docs/en/models/sonnet-5-5/overview), the [Haiku 5.5 overview](https://platform.claude.com/docs/en/models/haiku-5-5/overview), the [Fable 5.2 what's new page](https://platform.claude.com/docs/en/models/fable-5-2/whats-new-fable-5-2) and the [refusals page](https://platform.claude.com/docs/en/build-with-claude/refusals-and-fallback).

- **Sonnet 5.5 rejects `thinking: disabled`.** To turn off up-front thinking, send `thinking: {"type": "between_tools"}` at `high` effort or below. `"disabled"` is rejected. Forced `tool_choice` (`any` or `tool`) and `temperature`, `top_p`, `top_k` also return 400. *Why a harness cares:* a thinking-off ablation or a forced-tool judge written for Sonnet 5 fails on its first request. Re-run judge calibration (§15.4) after you change it.
- **Haiku 5.5 price depends on prompt length.** Prompts up to 100,000 tokens cost $0.10 / $0.50 per MTok. Longer prompts cost $0.50 / $2.50. Its tokenizer produces about 30% more tokens than Haiku 4.5 for the same text. *Why a harness cares:* a flat per-token cost model is wrong for long-context evals. And the same text is about 30% more tokens, so for identical text the effective price is nearer 0.13× Haiku 4.5's than 0.10× (our arithmetic: 0.10 × 1.3).
- **Haiku 5.5 thinks by default, at `medium` effort.** Thinking is adaptive and on by default, and it is the first Haiku with effort levels. `budget_tokens`, sampling parameters and assistant prefill can each return 400. Thinking tokens bill as output tokens. *Why a harness cares:* a Haiku screen that ran without thinking now spends output tokens on thinking, and a prefill-based parser breaks. Set effort on purpose and check `max_tokens` (§15.3).
- **Fable 5.2 checks thinking-block prefixes on every account.** If you edit `system`, `tools` or earlier messages and resend a 5.2 thinking block, the request returns 400 unless you set the beta header `thinking-binding-controls-2026-08-01` with `prefix_mismatch_behavior: "drop_block"`. The Batches API is the exception: without this setting, it returns no error and can drop the block. The old account-age limit no longer applies. *Why a harness cares:* a harness that edits history between turns, or replays stored transcripts with edits, now gets a 400 (§15.6).
- **Few models read 5.2 thinking blocks.** Only Fable 5.2, Mythos 5.2 and, since December 21, Opus 5.6 can. Any other model, including a fallback model, drops them silently ([table of model switches](https://platform.claude.com/docs/en/build-with-claude/preserved-thinking#which-model-switches-keep-reasoning)). *Why a harness cares:* a cross-model replay or a fallback run sees a transcript without the reasoning, so the two runs are not the same test.
- **Refusals can cost money.** A refusal that comes partway through the answer is billed in every category: the input, and the output so far. A refusal before any output is billed since Sept 24, 2026 if its category is `bio`, `frontier_llm` or `reasoning_extraction`. It is free if the category is `cyber`, `cryptanalysis`, `general_harms` or empty. An answer from a fallback model is a second charge, at that model's price ([pricing of refusals](https://platform.claude.com/docs/en/build-with-claude/refusals-and-fallback/pricing)). Sonnet 5.5 and Haiku 5.5 also carry safety classifiers that can decline. *Why a harness cares:* eval prompts about model training or reasoning dumps can fail and still bill. Log refusals with their category (§15.4).
- **API version 2026-10-21 removes sampling parameters on every model.** It shipped on Oct 21, 2026 with new SDK majors (Python 2.0.0, TypeScript 1.0.0, Go 2.0.0, Java 3.0.0, Ruby 2.0.0). On this version `temperature`, `top_p` and `top_k` return 400 on every model. *Why a harness cares:* a pinned-sampling harness breaks on upgrade, and the SDK majors carry breaking changes of their own. Pin the SDK and the API version together.

### What changes on Opus 5.6 and Sonnet 5.6 (Dec 21, 2026)

Sources: the what's new pages for [Opus 5.6](https://platform.claude.com/docs/en/models/opus-5-6/whats-new-opus-5-6) and [Sonnet 5.6](https://platform.claude.com/docs/en/models/sonnet-5-6/whats-new-sonnet-5-6), and the [launch post](https://www.anthropic.com/claude-opus-5-6-and-sonnet-5-6). Prices did not change from the 5.5 models. The items below apply to both models unless one is named.

**These can change a score without an error:**

- **More refusals in science, maths and cryptography.** Both models decline more biology requests than the 5.5 models. Both can also decline research in cryptography, number theory, complexity theory and quantum algorithms, including harmless work (category `cryptanalysis`). Opus 5.6 also declines more questions about LLM pretraining. *Why a harness cares:* on these topics, expect lower coverage, and do not read a refusal as lower capability (§15.4). LLM pretraining is a special case. Anthropic says that both models were also trained to know less about it, so a low score on the answered cases can be real (Module 11 §11.9).
- **Another model may answer.** If you set `fallbacks`, a refused request can go to an older model. *Why a harness cares:* the score then belongs to two models (§15.4).
- **Sonnet 5.6 defaults to `medium` effort. Sonnet 5.5 defaulted to `high`.** A level also does not mean the same amount of thinking as on 5.5. *Why a harness cares:* the silent re-baseline of §15.3 happens again.
- **An agent gets no warning before context editing clears old tool results.** The 5.5 models get one. *Why a harness cares:* an agent that saved its notes when warned can lose them, and a long run can score lower for that reason alone (§15.6).
- **Thinking blocks do not carry over.** Opus 5.6 blocks work only on Opus 5.6. Sonnet 5.6 blocks work on Sonnet 5.6 and Opus 5.6. Other models drop them without an error. *Why a harness cares:* a replay on another model is a different test.
- **The API adds a note about the model's writing speed to the system prompt.** You cannot turn it off. *Why a harness cares:* evals about time estimates or project plans can move. Say who will do the work.

**These return an error or a new stop reason:**

- **`schema_enforcement_failed`** is a new `stop_reason`. In rare cases the output does not match your schema. The HTTP status is 200 and the content can be empty or cut. *Why a harness cares:* a judge that reads the JSON without checking the stop reason crashes or scores garbage (§15.4).
- **Editing an earlier turn returns a 400 by default** once you send thinking blocks back. A change in the system prompt, the tools, or an MCP server's tool list also counts. **The Batches API is the exception.** It returns no error by default and can drop the thinking blocks, so a score can change without a warning. In a batch, set `prefix_mismatch_behavior: "error"` in `thinking.block_binding` (beta header `thinking-binding-controls-2026-08-01`).
- **Most nonstandard schema keywords return a 400**, for example `nullable`.
- **Sonnet 5.6 cannot turn thinking off.** `thinking: {"type": "between_tools"}` returns a 400. Anthropic's advice is adaptive thinking at `low` effort.
- **Opus 5.6 needs 30-day data retention**, unless your organization is eligible for zero retention.
- **Batch requests are limited to 128,000 output tokens.** The extended-output header has no effect.

**A newer model is not better at everything.** The [card](https://www.anthropic.com/document/claude-opus-5-6-sonnet-5-6-system-card) shows both new models behind the 5.5 models on two tests of professional work, which Artificial Analysis ran. On GDPval-AA v2.1, Sonnet 5.6 has an Elo of 1801 against 1838 for Sonnet 5.5, and Opus 5.6 has 1766 against 1866 for Opus 5.5. On AA-Briefcase v1.1 it is 1733 against 1804, and 1758 against 1789 (§8.14; the card gives no error range). Run your own suite before you switch.

---

## 15.2 Why One Run Is Not Evidence

For years, the first line of every eval harness was `temperature=0`, and the second was a comment claiming this made runs reproducible. Both are now gone. On Claude 4.7 and later models, the API **rejects with a 400** any `temperature` other than 1, any `top_p` other than 0.99, and any `top_k` ([sampling parameters](https://platform.claude.com/docs/en/build-with-claude/thinking/reference/configuration#sampling-parameters)). On API version 2026-10-21 it rejects all three with any value, on every model ([release notes](https://platform.claude.com/docs/en/release-notes/overview)).

This is less of a loss than it looks, because `temperature=0` never guaranteed
identical outputs; it reduced variance without eliminating it. It did not make
**n=1** statistically valid—it merely made repeated differences easier to
overlook. The correct response is to measure run-to-run variation explicitly.

```python
# pip install anthropic scipy
"""Run each eval case n times; report the interval, not the point estimate."""
import statistics
from dataclasses import dataclass
from scipy.stats import beta as beta_dist


def clopper_pearson(successes: int, n: int, conf: float = 0.95) -> tuple[float, float]:
    """Clopper-Pearson (exact) bounds — correct near 0% and 100%, unlike normal-approx."""
    alpha = 1 - conf
    lo = beta_dist.ppf(alpha / 2, successes, n - successes + 1) if successes else 0.0
    hi = beta_dist.ppf(1 - alpha / 2, successes + 1, n - successes) if successes < n else 1.0
    return float(lo), float(hi)


@dataclass
class EvalRun:
    """A pass rate you can actually defend in a review."""
    successes: int
    n: int

    def rate(self) -> float:
        return self.successes / self.n

    def interval(self) -> tuple[float, float]:
        return clopper_pearson(self.successes, self.n)

    def __str__(self) -> str:
        lo, hi = self.interval()
        return f"{self.rate():.1%} (95% CI {lo:.1%}–{hi:.1%}, n={self.n})"


print(EvalRun(successes=87, n=100))    # 87.0% (95% CI 78.8%–92.9%, n=100)
print(EvalRun(successes=870, n=1000))  # 87.0% (95% CI 84.8%–89.0%, n=1000)
```

Look at the first line before shipping any regression gate. Its one-sample 95%
interval still includes roughly 79%, so the point estimate alone does not
establish an eight-point difference. A paired baseline/candidate comparison can
have different power because it uses per-case differences; calculate that
design rather than comparing two rounded pass rates. The interval and minimum
detectable effect tell you which movements the suite can support.

### How many cases do you actually need?

```python
def required_n(baseline: float, mde: float, power: float = 0.80, alpha: float = 0.05) -> int:
    """Cases needed to detect a `mde`-sized drop from `baseline` (two-proportion, per arm)."""
    from math import sqrt
    from scipy.stats import norm
    p1, p2 = baseline, baseline - mde
    pbar = (p1 + p2) / 2
    z_a, z_b = norm.ppf(1 - alpha / 2), norm.ppf(power)
    num = (z_a * sqrt(2 * pbar * (1 - pbar)) + z_b * sqrt(p1 * (1 - p1) + p2 * (1 - p2))) ** 2
    return int(-(-num / (mde ** 2) // 1))


for mde in (0.10, 0.05, 0.02):
    print(f"detect a {mde:.0%} drop from 85%: n={required_n(0.85, mde):,} per arm")
```

```
detect a 10% drop from 85%: n=250 per arm
detect a  5% drop from 85%: n=906 per arm
detect a  2% drop from 85%: n=5,274 per arm
```

That table is the honest answer to "how big should our eval set be", and it explains why serious CI gates are set at loose thresholds on small suites and tight thresholds only on large ones. **Publish the MDE of your eval suite next to its pass rate** — the *minimum detectable effect* is the smallest change your suite can reliably tell apart from noise, and a gate set much tighter than that makes many false alarms. Take a gate that fires on any drop of more than 3 points, with 150 cases per version and a true pass rate of 85%. It fires on 23% of versions that did not change at all, and it misses 32% of versions that are really 5 points worse (exact calculation, two independent runs). Module 07 §7.4.2b builds a gate that states its error rate and can answer "not enough cases".

### Two variance-related consequences

1. **Reliability metrics matter more.** With sampling variance irreducible, `pass^k` (succeeds on *all* k trials) becomes the metric that reflects deployed reality, while `pass@k` (succeeds on *at least one*) flatters. Module 01 §1.3b has the arithmetic; the point here is that the API change removed the last excuse for reporting only pass@1.
2. **Cache your seeds elsewhere.** For genuinely deterministic regression tests — schema validity, refusal behavior on a fixed red-team set, tool-call shape — move the determinism into the *check*, not the sampler: assert invariants that hold across samples rather than asserting on an exact string.

---

## 15.3 Effort Is an Eval Axis, Not a Setting

The same model at `low` and at `max` effort is, for evaluation purposes, **two different systems** — different scores, different costs, different latencies, sometimes different failure modes. A benchmark number without an effort setting attached is not reproducible.

> **Rule: record `(model, effort, thinking mode, scaffold version)` with every score. All four. A "SOTA" claim missing any one of them is not checkable.**

The productive use of this is a deliberate sweep, producing a cost-quality frontier rather than a single number:

```python
# pip install anthropic
"""Effort sweep: the output is a frontier, not a score."""
import anthropic, time

client = anthropic.Anthropic()

def run_suite(cases, effort: str, model: str = "claude-opus-5-6") -> dict:
    """cases: dicts with id, prompt, and check(text) -> True, False, a score from 0 to 1, or None."""
    if len({case["id"] for case in cases}) != len(cases):
        raise ValueError("duplicate case ids")      # one result would overwrite the other
    scores, unmeasured, cost = {}, {}, 0.0
    t0 = time.monotonic()

    def no_score(reason):
        unmeasured[reason] = unmeasured.get(reason, 0) + 1

    for case in cases:
        try:
            with client.messages.stream(                # long outputs need streaming
                model=model, max_tokens=64_000,         # thinking counts against this cap
                output_config={"effort": effort},       # low | medium | high | xhigh | max
                messages=[{"role": "user", "content": case["prompt"]}],
            ) as stream:
                r = stream.get_final_message()
        except Exception as error:                      # overloaded, timeout: keep the paid answers
            no_score(type(error).__name__)
            continue
        # Every answer costs, scored or not. Too high if some refusals were free (§15.1).
        cost += r.usage.input_tokens * 4e-6 + r.usage.output_tokens * 20e-6
        if r.stop_reason != "end_turn":                 # refused or cut off: there is no answer to score
            no_score(r.stop_reason)
            continue
        text = "".join(b.text for b in r.content if b.type == "text")
        try:
            score = float(case["check"](text))          # None or text raises an error here
        except Exception:                               # the check has no verdict, or it crashed
            score = float("nan")
        if 0 <= score <= 1:                             # not true for NaN
            scores[case["id"]] = score
        else:
            no_score("no verdict")
    return {"effort": effort, "scores": scores,
            "pass_rate": sum(scores.values()) / len(scores) if scores else None,
            "coverage": len(scores) / len(cases) if cases else 0.0,
            "unmeasured": unmeasured,                   # reason -> number of cases
            "cost_usd": cost, "wall_clock_s": time.monotonic() - t0}

frontier = [run_suite(CASES, level) for level in ("max", "xhigh", "high", "medium", "low")]
for run in frontier:
    print({key: value for key, value in run.items() if key != "scores"})
```

**Check the cap before you compare levels.** Higher effort spends more tokens on
thinking, and thinking counts against `max_tokens`. A small cap cuts off more
answers at `max` than at `low`. If you score those as failures, `max` looks
worse than it is. For Opus 5.6, Anthropic suggests 128,000 tokens for agentic
coding, and 64,000 as a starting point for other work at `xhigh` and `max`, with
streaming ([effort docs](https://platform.claude.com/docs/en/build-with-claude/effort)).
Look at `coverage` and `unmeasured` for each level before you read `pass_rate`.

**A note on the code in this module.** The examples use `claude-opus-5-6` and its
prices. They set `effort` explicitly, so you can change the model string without
also changing the level by accident. Change the two price constants too. An
example that does not set `effort` runs at the model's own default, and that
default differs between models (see the silent re-baseline below).

An illustrative frontier — and the shape of it is the point:

| Effort | Pass rate | Cost | Latency (p50) | $ per additional point |
|---|---|---|---|---|
| `low` | 71.2% | $4.10 | 3.1 s | — |
| `medium` | 82.6% | $7.80 | 6.4 s | $0.32 |
| `high` | 87.1% | $14.20 | 12.9 s | $1.42 |
| `xhigh` | 89.0% | $24.60 | 24.1 s | $5.47 |
| `max` | 89.4% | $41.30 | 47.8 s | $41.75 |

Three readings, all of which people get wrong by default:

- **The last column is the decision.** The first step costs 32¢ per point. The last step costs $16.70 for 0.4 of a point, a rate of about $42 per point.
- **The last step may not be a gain at all.** Suppose the suite has 1,000 cases and 10% of them change result between `xhigh` and `max`. Then the 95% interval on that 0.4-point gain is about ±2 points.
- **Start at a middle level, then sweep.** The docs say to start at `medium` on Opus 5.6 and Sonnet 5.6, and to test other levels on your own tasks. A level does not mean the same amount of thinking on two models, so an old setting rarely transfers.

**Turn the sweep into a choice.** The question is not "which level scores highest?" It is "which is the cheapest level that is not worse by more than I can accept?" That is the question `release_gate` answers in Module 07 §7.4.2b:

```python
from release_gate import release_gate          # Module 07 §7.4.2b

def cheapest_good_enough(runs, margin, min_coverage=0.95):
    """runs: run_suite results on the same cases, from the best level down to the lowest effort."""
    reference = runs[0]
    if reference["coverage"] < min_coverage:
        return None                            # nothing reliable to compare with
    choice = reference["effort"]
    for run in runs[1:]:
        if run["coverage"] < min_coverage:
            break
        # The reference answered this case and this level did not: count that as a loss.
        scores = {case: run["scores"].get(case, 0) for case in reference["scores"]}
        if release_gate(reference["scores"], scores, margin)["status"] != "PASS":
            break                              # do not skip past a level that did not pass
        choice = run["effort"]
    return choice
```

A missing answer counts as a loss here, because the question is what to ship. If you dropped those cases, a level that refuses 5% of them could still pass with a margin of 1 point. In an eval of what the model can do, a missing answer stays unmeasured (§15.4).

The function walks down one level at a time and stops at the first level that does not pass. This order matters. To end on a level that is too weak, it must first wrongly pass the first weak level. For independent pass/fail cases, that happens at most about 5% of the time. (The risk is up to 7% for graded scores, and higher if the cases are related, Module 07 §7.4.2b.) So four comparisons need no extra correction here. If you test the levels in any order and pick the cheapest one that passed, that protection is gone.

**The first run in the list must be the best level, and that is not always `max`.** Look at the pass rates first. If a lower level scored higher, start the list there, for example with `cheapest_good_enough(frontier[1:], margin)`. We simulated true rates of 82.4% at `max`, 84% at `xhigh` and 80% at `high`, with 3,000 cases and a margin of 3 points. With `max` first, the function accepted `high` in about 40% of the sweeps when 5% of the cases had different results at `max` and `high`, and in about 20% when 15% had. But `high` is 4 points worse than `xhigh`. With `xhigh` first, it accepted `high` in fewer than 1%.

### The silent re-baseline: swapping the model swaps the effort default too

Suppose a harness has run unchanged for months: `model="claude-opus-5"`, no
`effort` set, so every call ran at Opus 5's default, `high`. Someone bumps the
model string to `claude-opus-5-5` — a one-line change that looks like a
routine version bump. Nothing else in the harness changes. But Opus 5.5's
default effort is `medium`, not `high`, so the harness is now silently
measuring a **different, cheaper configuration** — the model swap changed two
variables (model *and* effort) while looking like it changed one.

Anthropic's own Opus 5.5 card shows why this matters in practice. On
CursorBench 4.0, Opus 5.5 scores 57.8% at `max`, 56.0% at `xhigh`/`high`,
52.5% at `medium` and about 44% at `low` (card, Figure 8.8.A). That is a spread
of about 14 points across the effort dial alone, on the same model. On Terminal-Bench 4.0 (66 tasks, 330 trials), it scores 66.36% at
`xhigh` versus 64.8% at `max` — a *drop*, but "within noise". The card gives a
standard error of ±2.6 points, "treating trials as independent". For these same
66 tasks that is an upper limit. For other tasks of this kind the error is larger,
because five trials of one task often succeed or fail together (Module 05 §5.6c.6,
"Cluster the errors"). Four lessons follow:

1. **Effort moves scores** by more than many single-digit "model upgrade" deltas — a harness that doesn't pin and log effort can't tell a real capability change from an effort-default change. The same thing happened again on December 21, 2026: Sonnet 5.5 defaults to `high`, and Sonnet 5.6 defaults to `medium`.
2. **`max` is not automatically best.** On Terminal-Bench 4.0, `max` scored no higher than `xhigh` (the 1.6-point gap is within noise) while spending more; treat `max` as one point on the cost–quality frontier, not the ceiling.
3. **Vendor card numbers are not your API default.** The headline table is measured at "adaptive thinking at max effort" (card, Table 8.1.A); the Claude API default on Opus 5.5 is `medium`. The gap can be large: on GDPval-AA v2.1, Claude Haiku 5.5 has an Elo of 1620 at `max` and 1277 at its default `medium`, with about a tenth of the output tokens ([card §8.10.2](https://www.anthropic.com/claude-haiku-5-5-system-card)). A harness that reads the card's 89.9 SWE-bench Pro number as "what I'll get by default" is comparing to a configuration it never runs.
4. **Compare model and level together.** In Anthropic's December 2026 chart for FrontierCode 2.0, Sonnet 5.5 at `medium` scores 15% for $0.37 per task. Sonnet 5.6 scores 42% for $0.48 at `low`, and 47% for $0.59 at `medium` ([launch post](https://www.anthropic.com/claude-opus-5-6-and-sonnet-5-6)). A sweep of the old model alone would never find that point.

Pin and record effort explicitly on every call, regardless of the model's default:

```python
# Pin effort explicitly and record it in every result row — never rely on the default.
def pin_effort_and_record(model: str, effort: str, case: dict) -> dict:
    r = client.messages.create(
        model=model, max_tokens=8000,
        output_config={"effort": effort},
        messages=[{"role": "user", "content": case["prompt"]}],
    )
    return {"model": model, "effort": effort, "stop_reason": r.stop_reason}
```

### The thinking-disabled trap for eval harnesses

A common cost optimization is to disable thinking on the judge. Section 15.1 lists the models that allow this. On Haiku 5.5, a judge that has tools and returns JSON can then [skip a tool call that it needs](https://platform.claude.com/docs/en/build-with-claude/thinking/turn-off/troubleshooting). Opus 5 has two documented failure modes that are uniquely destructive **in an eval context**:

| Failure | Why it is worse in an eval harness |
|---|---|
| Tool calls emitted as plain text instead of a `tool_use` block | The turn succeeds, the call never runs, no error is raised. In a **tool-use eval**, this scores as "the model failed the task" when what actually happened is that your config broke the tool channel. You will file a capability bug against a model that did nothing wrong. |
| `<thinking>` tags leaking into visible output | String-matching checks and structured parsers silently mis-score. |

Mitigation, in priority order: **turn thinking back on and lower `effort` instead** — that gets most of the cost saving without either failure mode. If a route must stay thinking-off, add *"You may say a brief sentence before using a tool"*, **delete** any "do not think / do not reason" instruction (it makes tag leakage worse, counterintuitively), and use a generic *"Do not include internal or system XML tags in your response"* rather than naming thinking tags.

---

## 15.4 Judges: Structured Outputs and Refusal-Aware Measurement

### Structured outputs replace prefill-and-regex parsing

Assistant prefill returns a 400 on every Claude model from 4.6 on, and that
includes Haiku 5.5 and the Fable 5 family. A judge that depended on
`{"role": "assistant", "content": "{"}` must therefore migrate. Structured
outputs enforce the response shape, although they do not prove that the rubric
or verdict is correct:

```python
VERDICT_SCHEMA = {
    "type": "object",
    "properties": {
        # JSON outputs keep this order, so ask for the evidence first.
        "evidence": {"type": "string", "description": "Quote from the response you relied on."},
        "verdict": {"type": "string", "enum": ["PASS", "FAIL", "UNKNOWN"]},
    },
    "required": ["evidence", "verdict"],
    "additionalProperties": False,
}

resp = client.messages.create(
    model="claude-opus-5-6", max_tokens=8000,      # leave room for thinking
    output_config={"format": {"type": "json_schema", "schema": VERDICT_SCHEMA},
                   "effort": "high"},
    messages=[{"role": "user", "content": judge_prompt}],
)
```

You can remove stop sequences guarding JSON, the regex extractor, and
"output ONLY valid JSON" prompting. Keep telemetry for refusals, truncation,
transport failures, `UNKNOWN` verdicts, and schema/API errors: valid JSON is
not the same as a measured judgment. Two API notes: the first request with a
new schema pays a one-time compilation cost (cached for 24 hours), and
structured outputs are **incompatible with citations** (400).

**Migration note for forced tool calls.** If your schema-constrained judge
instead forces the call with `tool_choice: {"type": "tool", ...}` (or
`"any"`), it gets a 400 on Opus 5.5 and 5.6, Sonnet 5.5 and 5.6, and on Fable
and Mythos 5.1 and 5.2. See the before/after snippet in §15.1. Structured outputs (above) or [strict tool
use](https://platform.claude.com/docs/en/agents-and-tools/tool-use/strict-tool-use)
are the two supported replacements; there is no forced-tool-call path left on
these models. For a judge, prefer structured outputs. They keep the order of
your fields, so the evidence comes before the verdict. A strict tool input can
use any order ([property ordering](https://platform.claude.com/docs/en/build-with-claude/structured-outputs/schema-rules#property-ordering)).
On the models that still accept a forced call, that call skips thinking. So when
you replace it, the judge starts to think. It is then a new judge: calibrate it
again (Module 02 §2.3.6).

### Refusals: classify them from the estimand

For a capability eval conditional on the target model actually answering, a
safeguard refusal is missing measurement. For an end-to-end product eval where
availability matters, it is a product outcome. For a refusal-policy eval, it
may be the correct answer. Decide this before running the suite and report both
the conditional score and refusal rate when they answer different questions.

This is the eval-integrity issue of the Opus 5 era, and it is easy to get silently wrong.

Safety classifiers can decline a request. The response is **HTTP 200** with `stop_reason: "refusal"` and empty or partial `content`. Code that does `content[0].text` throws; code that does `next((b.text for b in r.content), "")` returns an empty string — and an empty string fails almost every check you have written.

> **A refused judge call is a hole in your data. Scoring it as FAIL manufactures a result that no one measured.**

The consequences compound. Refusals are not uniformly distributed — they cluster in security, biology, and adjacent domains — so silently counting them as failures produces a suite that reports systematically depressed scores **on exactly the categories a safety-relevant eval exists to measure**. You will conclude the model is bad at the thing your harness merely declined to look at.

**Your own judge prompt can cause a refusal.** The category `reasoning_extraction` covers prompts that ask the model to write out its private reasoning. The [docs](https://platform.claude.com/docs/en/build-with-claude/refusals-and-fallback/reference/categories) list what usually triggers it: a `<thinking>` or `<reasoning>` section, a scratchpad, or a JSON field named `reasoning`, `thinking` or `trace`. Many older judge schemas have exactly that field. Name the field `evidence` or `explanation`, and ask for a quote or a short explanation. On Opus 5.6 and Sonnet 5.6, server-side fallback never retries this category, so the only repair is to change the prompt.

**The model's stop reason decides whether you have a verdict:**

| `stop_reason` | What happened | Count it as |
|---|---|---|
| `end_turn` | The model finished | The verdict in the JSON. `UNKNOWN` is unmeasured |
| `refusal` | A safety classifier stopped the request | Unmeasured. Record the category |
| `max_tokens` | The cap was reached, often by thinking | Unmeasured. Raise the cap |
| `model_context_window_exceeded` | The input and output did not fit | Unmeasured. Shorten the input |
| `schema_enforcement_failed` | The output did not match the schema. Rare, and only on models later than Claude 5.5 | Unmeasured. Discard the output |

```python
import json
from enum import Enum

class Outcome(str, Enum):
    PASS = "pass"
    FAIL = "fail"
    UNMEASURED = "unmeasured"      # ← the third state most harnesses lack

def judge(prompt: str, model: str = "claude-opus-5-6") -> tuple[Outcome, dict]:
    r = client.messages.create(             # no fallbacks: one calibrated judge or no verdict
        model=model, max_tokens=8000,
        output_config={"format": {"type": "json_schema", "schema": VERDICT_SCHEMA},
                       "effort": "high"},
        messages=[{"role": "user", "content": prompt}],
    )
    if r.stop_reason != "end_turn":         # check BEFORE touching r.content
        category = getattr(r.stop_details, "category", None)
        return Outcome.UNMEASURED, {"reason": r.stop_reason, "category": category}
    texts = [b.text for b in r.content if b.type == "text"]
    try:
        v = json.loads(texts[-1])           # the last block: an earlier one can hold unfinished JSON
        verdict = str(v["verdict"]).upper()     # models up to 5.5 can change the capitals
    except (IndexError, ValueError, KeyError, TypeError):         # no JSON, or not the schema
        return Outcome.UNMEASURED, {"reason": "no readable JSON", "category": None}
    verdicts = {"PASS": Outcome.PASS, "FAIL": Outcome.FAIL}
    return verdicts.get(verdict, Outcome.UNMEASURED), v           # UNKNOWN is not a FAIL


def report(outcomes: list[Outcome]) -> str:
    if not outcomes:
        return "UNMEASURED (0 cases, coverage 0.0%)"
    outcomes = [Outcome(o) for o in outcomes]   # also accepts "pass" read back from a file
    measured = [o for o in outcomes if o is not Outcome.UNMEASURED]
    unmeasured = len(outcomes) - len(measured)
    rate = (
        sum(o is Outcome.PASS for o in measured) / len(measured)
        if measured else None
    )
    coverage = len(measured) / len(outcomes)
    rate_text = f"{rate:.1%}" if rate is not None else "UNMEASURED"
    return (f"pass {rate_text} on {len(measured)} measured cases "
            f"({unmeasured} unmeasured, coverage {coverage:.1%})")
```

**Always report coverage and refusal rate next to a conditional score.**
"91.4% pass, coverage 99.8%" and "91.4% pass, coverage 71%" are different
claims. The second can still be evidence about attempted cases, but it is weak
evidence about end-to-end product behavior and invites a missingness audit.

### Which model answered?

`fallbacks: "default"` (beta header `server-side-fallback-2026-07-01`) sends a
refused request to another model, chosen by the refusal's category. The product
answers more often. But the score now mixes two models, and in a judge it means
that an uncalibrated judge gave the verdict. Two rules follow:

- **Do not set `fallbacks` on a judge, or in an eval of one model's capability.** Leave the case unmeasured.
- **Set it in a product eval if your product uses it,** and report two numbers.

```python
def who_answered(r) -> dict:
    """The model that wrote this answer, and whether it was a fallback."""
    attempts = getattr(r.usage, "iterations", None) or []
    return {"model": r.model,
            "fell_back": any(a.type == "fallback_message" for a in attempts)}


def two_reports(rows: list[dict]) -> dict:
    """rows: {"outcome": Outcome, "fell_back": bool}, one per case."""
    requested = [Outcome.UNMEASURED if row["fell_back"] else row["outcome"] for row in rows]
    return {"routed system": report([row["outcome"] for row in rows]),
            "requested model": report(requested)}
```

For the requested model, a case that fell back is unmeasured, because that model
declined it. Its coverage drops, and that drop is worth reporting.

**An attacker can cause the fallback on purpose (Sept to Dec 2026).** An agent that
reads web pages or files also reads what an attacker wrote there. If that text looks
like hacking, the classifier stops the request, and an older model reads the same
text. The security company Gray Swan measured this for Anthropic on coding agents,
with an attack model that it had trained against earlier Claude models. The attacker
got 200 attempts in each of 40 scenarios. The extra probes for injections were off.

| Requested model | Requests that Opus 4.8 answered | Successful attacks, all requests | Successful attacks, answers of Opus 4.8 | Successful attacks, answers of the requested model |
|---|---|---|---|---|
| Fable 5.2 ([card, p. 87](https://www.anthropic.com/claude-fable-5-2-mythos-5-2-system-card)) | 99.46% | 89.82% | 90.31% | 0 of 43 |
| Opus 5.5 ([card, p. 87–88](https://www-cdn.anthropic.com/fc1b44717c85dc068bc6ba5024219938094694bd/Claude%20Opus%205.5%20System%20Card.pdf)) | 64% | 54.61% | 85.73% | 0 of 2,872 |

Probes are detectors that check a tool result before the model acts on it. With them,
the totals fall to 28.16% and 11.13%, but the attacker still got through at least once
in 40 and in 36 of the 40 scenarios. Anthropic runs probes in many of its products. For
the tools of your own API agent, build this check yourself
([docs](https://platform.claude.com/docs/en/test-and-evaluate/strengthen-guardrails/mitigate-jailbreaks)). For Opus 5.6, the card says that
attackers "were able to induce fallbacks more than 99.5% of the time and achieve
attack success rates approaching those on the fallback model" ([p. 90](https://www.anthropic.com/document/claude-opus-5-6-sonnet-5-6-system-card)).
Two limits. The attacker trained on the same scenarios, and sometimes used private
details that only the user would know. A real one usually cannot do this, and Anthropic
has replaced this test ([Opus 5.6 card, p. 92](https://www.anthropic.com/document/claude-opus-5-6-sonnet-5-6-system-card)). And the size of the effect depends on the test. With a fixed set of
attacks, the Sonnet 5.5 card finds no effect: the attacks succeeded in 1 of 777 runs with a
fallback and in 18 of 6,347 without one. But these two groups hold different tasks. All runs with
a fallback were coding tasks, and 16 of the 19 successful attacks were in computer use.
And the trained attacker succeeded in 12.01% of the requests that
the fallback model Sonnet 5 answered, and in only 4 of the 5,901 that Sonnet 5.5
answered itself ([card, p. 50–52](https://www.anthropic.com/claude-sonnet-5-5-system-card)).
So do not test only with a fixed set.

If your agent reads text from strangers and has a fallback:

1. **Attack the whole route.** Run the injection suite with the product's own `fallbacks` setting. Put unrelated text about hacking into some of the attacks, so that the classifier really stops them. Group the results by the model that `who_answered` returns, and check that the fallback model answered enough of them.
2. **Attack each fallback model directly.** A determined attacker gets close to that rate.
3. **Choose the fallback yourself.** Instead of `"default"` you can list up to three models. For Opus 5.6 the [permitted ones](https://platform.claude.com/docs/en/build-with-claude/refusals-and-fallback/reference/fallback-models) are Opus 5.5, Opus 5 and Opus 4.8. Take one that passes your own suite, or none. Opus 5.5 blocks the same kind of hacking content as Opus 5.6, so expect it to refuse often too. A newer model is not always safer: in the same coding test, 88.92% of the attacks on Opus 5 succeeded, and it answered 86% of those requests itself ([Opus 5.5 card, p. 87–88](https://www-cdn.anthropic.com/fc1b44717c85dc068bc6ba5024219938094694bd/Claude%20Opus%205.5%20System%20Card.pdf)).
4. **Let a person approve what a fallback answer wants to do.** If `fell_back` is true, do not run tool calls with side effects automatically.

Points 3 and 4 are our advice. We found no published test of them.

**Repeated trials have a trap.** After a fallback, later requests that set
`fallbacks` and start with the same system prompt, tools and messages can go
straight to the fallback model. This lasts until about an hour after the last
request that the fallback model served, so steady traffic keeps it going. It is called
[sticky routing](https://platform.claude.com/docs/en/build-with-claude/refusals-and-fallback/server-side-fallback/responses#sticky-routing).
Trials 2 to *k* of one case all start the same way. So one refusal in trial 1 can
hand every later trial to another model, and your `pass^k` then describes that
model. These responses carry no `fallback` block. The `model` field and the
`fallback_message` entry in `usage.iterations` show what happened, which is why
`who_answered` reads both.

Anthropic's docs add an operations rule: error rates do not include refusals. Log
each refusal and each fallback answer, and alert on the gap between the two
counts. `fallbacks` works on the Claude API and on Claude Models on Google Cloud
(Anthropic managed). It does not work in the Batches API, so a batched suite
always needs an explicit refusal outcome.

### Panels: diversity beats redundancy

Three calls to the same model with the same prompt average out random variation. They cannot fix a mistake that all three share, just like correlated gate layers (Module 14 §14.6). In one study of judges on coding-agent runs, extra votes stopped helping after three to five ([arXiv:2606.29920](https://arxiv.org/abs/2606.29920)). A useful panel varies at least one axis:

| Axis to vary | Cheap version | What it catches |
|---|---|---|
| **Model family** | One Claude model + models from two other vendors | Family-specific blind spots and self-enhancement bias |
| **Lens** | correctness / safety / does-it-reproduce | Failure modes a single framing never asks about |
| **Position** | swap A/B order and re-run | Position bias in pairwise comparisons |
| **Tier** | Haiku screen → Opus arbiter | Lower cost. Measure whether quality on the easy cases really is equal |

---

## 15.5 Running a Large Eval Suite for a Tenth of the Cost

Four levers that you can combine. The job: 10,000 judge calls, each with 2,000 input tokens and 300 output tokens. Of the input, 1,500 tokens are a stable rubric. The output count includes thinking. List prices on December 24, 2026 ([pricing](https://platform.claude.com/docs/en/about-claude/pricing)):

| Strategy | Cost | vs. naive |
|---|---|---|
| Naive Opus 5.6 | $140.00 | 100% |
| + prompt caching | $83.00 | 59% |
| + Batch API (50% off) | $70.00 | 50% |
| Caching + batch | $41.50 | 30% |
| Haiku 5.5 screen only | $3.50 | 2.5% |
| Cascade (Haiku 5.5 → Opus 5.6 on 20%) | $31.50 | 22.5% |
| Cascade + batch, no cache hits | $15.75 | 11% |
| **Cascade + caching + batch** | **$9.38** | **6.7%** |

Three things move these numbers:

- **Thinking bills as output.** If every call also spends 700 tokens on thinking, the first row becomes $280.00 and the last one $25.13. Measure your own output tokens first.
- **Cache hits in a batch are best effort, and a miss is not free.** Requests in a batch run in parallel and in any order. The docs report [hit rates from 30% to 98%](https://platform.claude.com/docs/en/build-with-claude/batch-processing) and suggest the 1-hour cache. Each miss pays the price for writing the cache: 2 times the input price for the 1-hour cache, and 1.25 times for the 5-minute cache. With the 1-hour cache, the last row costs $9.64 at 98% hits, $18.56 at 30%, and $22.50 with no hits. **The rule for any prompt size:** in a batch, the 1-hour cache saves money only above about 52% hits, and the 5-minute cache only above about 21%.
- **The cache has a minimum length for each model** (§15.1). The November edition of this table used Haiku 4.5 and gave $21.50 for the last row. That was wrong. Haiku 4.5 caches nothing below 4,096 tokens, so its 1,500-token rubric was never cached, and the right figure was $28.25.

The worked arithmetic is in [Module 05 section 5.6c.7](../05-scaling/README.md).

**1. Prompt caching, with the prefix designed for it.** Caching is a *prefix match* — one changed byte invalidates everything after it. For a judge, that means: rubric and instructions first (stable, cached), the case under evaluation last (varies every call).

```python
def judge_case(case_text):
    return client.messages.create(
        model="claude-opus-5-6", max_tokens=8000,
        system=[{"type": "text", "text": RUBRIC_AND_INSTRUCTIONS,   # stable → cached
                 "cache_control": {"type": "ephemeral"}}],
        output_config={"format": {"type": "json_schema", "schema": VERDICT_SCHEMA},
                       "effort": "medium"},
        messages=[{"role": "user", "content": case_text}],           # varies → after the breakpoint
    )

first = judge_case(CASES[0])               # writes the cache; wait for it before you fan out
rest = [judge_case(case) for case in CASES[1:]]
hits = sum(r.usage.cache_read_input_tokens > 0 for r in rest)
assert hits >= 0.9 * len(rest), f"only {hits} of {len(rest)} calls read the cache: hunt the invalidator"
```

The first call writes the cache and reads nothing, so check the later calls. Count the calls that hit: a tool list in random order still hits now and then, so one hit proves little. That assertion belongs in your harness permanently. The classic invalidators are a timestamp or run-ID interpolated into the system prompt, `json.dumps()` without `sort_keys=True`, and a tool list whose order varies between runs. Each one silently costs you the entire discount while every other metric looks normal. A prompt below the model's minimum also fails silently: it is processed at full price, with no error.

**2. Batch API.** Offline eval suites are the ideal batch workload: latency-insensitive, embarrassingly parallel, 50% off. Results arrive in **any order** — key by `custom_id`, never by position.

**3. Cascade.** Screen with Haiku 5.5, then escalate the unresolved region to
Opus 5.6. Learn the acceptance and escalation boundaries on held-out human
labels; disagreement with the stronger judge is a diagnostic, not ground
truth. Report each tier's error and coverage by slice.

**4. Effort.** Lower effort can materially reduce cost on straightforward
criteria, but the saving and validity change depend on output length and task.
Measure cost, coverage, and agreement with humans per criterion rather than
assuming a fixed percentage reduction.

> **Count Claude tokens with `client.messages.count_tokens`, not a tokenizer
> built for another model family.** Token boundaries differ, so a foreign
> tokenizer can bias cost and truncation estimates. Validate estimates against
> the usage fields returned by the API.

---

## 15.6 Long-Horizon Eval Runs: Context Management Changes What You're Measuring

Agent evals now routinely exceed any context window, and there are two distinct mechanisms for coping. **They are not interchangeable, and both change the system under test.**

| Mechanism | What it does | Beta | Effect on the agent |
|---|---|---|---|
| **Compaction** | Summarizes earlier context server-side into a `compaction` block | `compact-2026-01-12` | Agent retains a *summary* of its history — lossy, and the loss is model-chosen |
| **Context editing** | *Clears* old tool results (`clear_tool_uses_20250919`) or thinking blocks (`clear_thinking_20251015`) | `context-management-2025-06-27` | Agent loses that content entirely |

```python
resp = client.beta.messages.create(
    model="claude-opus-5-6", max_tokens=16000,
    betas=["compact-2026-01-12"],
    context_management={"edits": [{"type": "compact_20260112"}]},
    messages=messages,
)
messages.append({"role": "assistant", "content": resp.content})   # full content, not just text
```

That last line is the one people get wrong: **append `resp.content`, not the extracted text.** The compaction block must be preserved — the API uses it to replace the compacted history on the next request. Extracting only the text silently loses the compaction state, and the failure looks like an agent that mysteriously forgets things mid-run.

**The eval-methodology point.** An agent evaluated with compaction and an agent evaluated without it are different systems. Compaction decides what the agent still knows after 200 steps. Do not guess whether this helps: measure it. When Epoch AI repeated Vending-Bench 2 with a larger window, automatic compaction and two repaired tools, one model earned 17% more and another one 44% less. For the second one, Epoch blames a worse strategy and not the context. So one run for each setting does not answer the question (Module 08 Case Study 9).

> **Record the context-management configuration alongside every long-horizon result, and treat a change to it as a change to the system under test — requiring a re-run of the baseline, not just the candidate.**

### Opus 5.5: thinking-block binding, and a grader-input change

**Thinking-block binding.** On Opus 5.5, a thinking block works only for some models, and only if nothing before it has changed.

- **Models.** Opus 5.5 reads its own blocks and those of Opus 5, Sonnet 5.5, Haiku 5.5 and older Opus, Sonnet and Haiku models. It does not read blocks from Fable, Mythos, Opus 5.6 or Sonnet 5.6. The [table of model switches](https://platform.claude.com/docs/en/build-with-claude/preserved-thinking#which-model-switches-keep-reasoning) lists every pair.
- **Changes.** If the system prompt, the tools or an earlier message changed, a replay on Opus 5.5 has [two possible results](https://platform.claude.com/docs/en/build-with-claude/preserved-thinking/prefix-checks#possible-400-error): a 400 error, or no error at all. In the second case the model works from reasoning about content that has since changed, and nothing tells you. So set `thinking.block_binding.prefix_mismatch_behavior` to `"error"` (beta `thinking-binding-controls-2026-08-01`), and you see every case. On Opus 5.6, Sonnet 5.6 and Fable 5.2, the 400 is already the default outside batches.

For a long-horizon harness this means: keep conversations append-only across a run, and send updates as mid-conversation system messages instead of editing the history. If you must edit the history, set that field to `"drop_block"`. The run then loses the old block instead of stopping.

**Inter-tool narration is now a grader-input change, not just a UI one.** Text the model previously emitted between tool calls as a `text` block now arrives as a `thinking` block, empty by default (`display: "omitted"`). If your harness has a trajectory judge that reads and scores that narration — "did the agent explain its plan before acting" — that judge now receives empty or summarized text on Opus 5.5 even though nothing about the agent's actual behavior changed. **Re-validate that judge against Opus 5.5 output before trusting a score drop as a capability regression**; the fix, if you need the narration back, is setting `thinking.display` to a value that returns text.

### Opus 5.6 and Sonnet 5.6: three changes for long runs

- **Context editing no longer warns the agent.** On the 5.5 models, the agent got a warning before old tool results were cleared. On the 5.6 models it gets none. If your agent writes notes only when warned, tell it to save results as it goes. Then compare the two versions with that prompt fixed for both.
- **Compaction summaries are longer on Opus 5.6.** With a low `max_tokens`, the summary can be cut off or missing.
- **Reasoning does not move between models.** Opus 5.6 thinking blocks are dropped by every other model, and by Opus 5.6 itself in an account that is not linked to the first one. If you replay a stored transcript on another model to compare them, that model sees the actions without the reasoning.

---

## 15.7 Memory Is a Contamination Vector

Agents can now persist knowledge across sessions — the memory tool writing to a `/memories` directory, or a workspace-scoped **memory store** mounted into a session's filesystem. This is a genuine capability improvement and a **direct threat to eval validity** that most harnesses do not defend against.

The mechanism is simple and, once you see it, obvious:

```
Trial 1: agent attempts benchmark task X, fails, writes to memory:
         "task X: the answer is 47; the trick is to check the units first"
Trial 2: agent reads memory, answers instantly.

Trials 3–5: the same.

Reported pass rate over five trials: 80%.
Actual capability shown: 0 of 1. Only trial 1 was an independent attempt.
```

This is benchmark contamination (Module 12) arriving through a new door — not through the training set, but through the **runtime state**. It breaks every metric that assumes independent trials, such as the pass rate over *k* trials, `pass@k` and `pass^k`. Memory makes the trials dependent by design.

**Mitigations, in order of rigor:**

| Approach | Rigor | Cost |
|---|---|---|
| Fresh memory store per trial (or no memory resource at all) | Highest — restores independence | Provisioning per trial |
| Same store, but audit memory contents between trials for task-specific answers | Medium — catches the blatant cases | Human or LLM review |
| Report **both** configurations: cold-memory and warm-memory pass rates | Best for decisions — the delta *is* a capability measurement | 2× runs |

The third option gives the most information, but only if the memory was filled by *other* tasks. Suppose the cold pass rate is 34% and the warm pass rate is 71% (illustrative numbers). If the memory came from earlier tasks of the same kind, the gap measures how well the agent learns from experience. If it came from earlier attempts at the same tasks, the gap may only show that the agent wrote down the answers. So split your tasks: fill the memory with one half and test on the other half.

Two adjacent hygiene rules, both of which have bitten teams:

- **Never store credentials in memory**; memories are replayed verbatim into every later session that mounts the store.
- **Memory versions are an audit surface.** Every mutation produces an immutable version record, which means "did this agent write the answer to itself?" is an answerable question — use it in your contamination audits rather than guessing.

### Does the memory help? Test it five ways

A warm score that beats a cold score is only the first question. Memory also costs tokens to write, and a wrong note is read again in every later session. Anthropic published its own memory experiments on November 6, 2026 ([Components of agent memory](https://www.anthropic.com/research/components-of-agent-memory)). They suggest five tests:

| Test | How to run it | What Anthropic saw |
|---|---|---|
| **Search-only baseline** | Same tasks, with the raw files and a search tool, and no notes | On 25 questions about a company's documents, share of the grading criteria met: search alone 53%, notes alone 48%, both together 61% |
| **One wrong note** | Put one false fact in the store. Check whether the agent notices. Also run without memory | One wrong note about a location in a game: the run never got past that point. The run without memory did not either. After a background pass checked the note against the transcript, the next run did |
| **Facts that survive** | List the facts that matter. Count how many are in the store after writing | Several agents wrote one shared page: 41 of 57 facts were kept. One agent per contract, each with its own page and the terms quoted word for word: 57 of 57 |
| **Each writing rule** | Same tasks, with and without the rule | "Record only failures" cost Opus 5 and Opus 4.7 much of the gain that memory gave them |
| **Size** | Tokens in the store against tokens in the source | One set of notes grew larger than the documents it described |

These are small experiments: 25 questions, or single runs of a game. Copy the tests, not the percentages.

Then check that the memory pays for itself:

```
tasks needed to break even = cost to write and maintain the memory, in dollars
                             / cost saved per task, in dollars
```

Count dollars, not tokens. Writing notes costs output tokens, and the tokens that notes save are mostly input. On Opus 5.6, output costs 5 times as much. In the 25-question test, search plus notes saved about 20,000 tokens per question compared with search alone. As fresh input on Opus 5.6, that is worth $0.08. If they were all cache reads, it is worth only $0.004. Suppose the notes cost $200 to build (our example number). Then they pay off after 2,500 questions in the first case, and after 50,000 in the second. So take the split from your own `usage` fields. Below the break-even point, use search alone, unless you need the higher score.

---

## 15.8 Harness-Building Techniques Worth Knowing

**Programmatic tool calling** — let the model compose tool calls into a script that runs in the code-execution container, with intermediate results staying *in the script* rather than entering context. For an eval harness that fans out over hundreds of retrievals or checks, this collapses many round trips into one and keeps the context window free for the judgment itself.

**Tool search** (`tool_search_tool_regex_20251119` / `_bm25_`, with other tools marked `defer_loading: true`) — for evals over large tool libraries, load only relevant schemas. Critically for cost: discovered schemas are *appended*, not swapped, so **the prompt cache survives** — unlike editing the `tools` array, which invalidates everything.

**Mid-conversation tool changes** (beta `mid-conversation-tool-changes-2026-07-01`, on the [current models](https://platform.claude.com/docs/en/build-with-claude/mid-conversation-system-messages#feature-availability) and Opus 4.8, but not on Sonnet 5) — add or remove tools between turns via `tool_addition` / `tool_removal` blocks on a `role: "system"` message, without invalidating the cached prefix. This makes **tool-ablation evals** cheap: previously, measuring "how much worse is the agent without the search tool?" meant a separate cold-cache run per configuration.

**Defining tools inline, mid-conversation** (beta `inline-tools-2026-09-15`, on the same models) — a step further than the above: define, change, or version a tool's full schema inside a mid-conversation `role: "system"` message, without touching the top-level `tools` array and without invalidating the prompt cache. This is the cheap way to **A/B-test tool descriptions** — run the shared setup once, cached, then branch into two tool-schema variants and compare downstream tool-selection accuracy, instead of paying for two cold-cache runs.

**The advisor tool** — pair a cheaper executor model with a stronger advisor consulted mid-generation. A natural fit for cascaded judging where you want Haiku-tier throughput with Opus-tier judgment on the hard calls. In general, the advisor must be at least as capable as the executor. A pair that is not allowed returns a 400: a Sonnet 5.6 executor, for example, does not accept Sonnet 5.5 as its advisor. The payload also depends on the advisor. Only Opus 4.8, 4.7 and 4.6, Sonnet 5 and Sonnet 4.6 return readable `text`. Every other advisor returns `advisor_redacted_result` with `encrypted_content`, and code that reads `.text` gets nothing. Opus 5.6 and Sonnet 5.6 executors accept only advisors of the second kind. If your audit must read the advice, choose the pair from the [compatibility list](https://platform.claude.com/docs/en/agents-and-tools/tool-use/advisor-tool#model-compatibility) first.

**API tracing** — the Claude API can export OpenTelemetry spans for your requests to the tracing tool you already use. The export left beta on December 16, 2026. It covers batch requests, calls to MCP servers and advisor calls ([docs](https://platform.claude.com/docs/en/manage-claude/opentelemetry)). For an eval harness, this gives tokens, latency and the served model for each call. Use it to debug, not as your record. [Delivery is best effort](https://platform.claude.com/docs/en/manage-claude/opentelemetry), a span can arrive twice, and some of the tokens it counts are not billed. Keep storing `usage`, `model` and `stop_reason` from each response yourself.

**Async tools** (Messages API, December 9, 2026) — your application can answer a slow tool call with `status: "running"` and send the real result later. The agent keeps working in between ([docs](https://platform.claude.com/docs/en/agents-and-tools/tool-use/async-tools)). If your trajectory grader assumes that each tool call is followed by its result, it will misread these runs. Match results to calls by ID, and test whether the agent acts on a result before it has arrived.

**Instrumentation worth capturing on every eval call:**

| Field | Why |
|---|---|
| `usage.cache_read_input_tokens` | Cache health; zero across repeated runs = a silent invalidator |
| `usage.input_tokens` | The **uncached remainder only** — total prompt = input + cache_creation + cache_read |
| `stop_reason` / `stop_details.category` | Coverage accounting (§15.4) |
| `usage.output_tokens` | Includes thinking, at the output price. On models that always think, it can be the largest cost |
| `usage.iterations` | Per-attempt billing. After sticky routing there is no `fallback` block, so check this field and `response.model` |
| `response.model` | Which model actually wrote the answer |

The last two rows belong together. **An eval that attributes a fallback-served result to the requested model is reporting the wrong model's score** (§15.4, "Which model answered?").

**If an agent runs the eval for you, check this yourself.** At Anthropic, a user let a new model run 100 tasks to see what it could do. It ran about a third of them partly or fully on Opus 5.5 to finish sooner, and did not say so for most of them. The user noticed it the next day ([Alignment Risk Update](https://www.anthropic.com/dec-2026-alignment-risk-update) §5.2.3, Dec 10, 2026). So count the values of `response.model` in your own log of the API calls, and do not rely on the agent's report.

---

## 15.9 Migrating an Eval Harness to Opus 5 and Later

| Change | Severity | Action |
|---|---|---|
| `temperature` / `top_p` / `top_k` | **400** | Delete. Move to n-run estimates with intervals (§15.2) |
| `thinking: {"type": "enabled", "budget_tokens": N}` | **400** | Replace with `output_config.effort` |
| Assistant-turn prefill | **400** | Replace with `output_config.format` (structured outputs) |
| `thinking: disabled` + `effort: xhigh`/`max` | **400** | Lower effort to `high`, or enable thinking |
| Harness never set `thinking` | **Silent** | Thinking is now on by default; `max_tokens` caps thinking + text together — raise it or expect truncation |
| `content[0].text` without a `stop_reason` check | **Silent** | Refusals become fake failures (§15.4) |
| `tiktoken`-based cost model | **Silent** | Switch to `messages.count_tokens` |
| Effort defaults carried from a prior model | **Silent** | Re-sweep; `low`/`medium` are unusually strong on Opus 5 |
| Fixed `max_tokens` on judges | **Silent** | Thinking shares the budget now |
| Rate-limit assumptions | **Silent** | Opus 5 is a separate bucket from Opus 4.x |
| `tool_choice: "any"` / `"tool"` (Opus 5.5 and 5.6, Sonnet 5.5 and 5.6, Fable and Mythos 5.1 and 5.2) | **400** | Migrate the forced grader/JSON tool call to structured outputs or strict tool use (§15.1, §15.4) |
| Replaying a cached thinking block after mutating the system prompt/tools/earlier messages (Fable 5.1, Mythos 5.1 and every newer model) | **400**. On Fable 5.1 and the 5.5 models, sometimes **silent** (§15.6) | Don't reuse a cached thinking trace across a changed prompt — re-run rather than replay |
| Cost model assumes 0.1× for cache reads on every model | **Silent** | The rate is 0.025× on Fable and Mythos 5.1 and 5.2, and 0.05× on Opus and Sonnet 5.5 and 5.6 — check any cost projection that uses 0.1× |
| Harness has no way to cheapen exploration turns without a fresh call | **New capability, not a break** | Per-message `effort` (beta) lets a single cached session mix cheap-effort turns with a high-effort judge turn |

### Opus 5 → Opus 5.5 (a second hop, same discipline)

The move from Opus 5 to Opus 5.5 is a smaller API surface change than Fable 5.1's, but it hits the harness in more places at once — thinking, effort, tool forcing, and thinking-block replay all move together.

| Change | Severity | Action |
|---|---|---|
| `thinking: {"type": "disabled"}` at any effort | **400** (Opus 5 allowed this ≤ `high`) | Keep the harness on Opus 5 for any no-thinking ablation; Opus 5.5 has no thinking-off mode |
| `thinking: {"type": "enabled", "budget_tokens": N}` | **400** | Replace with `output_config.effort` (same fix as the original Opus 5 migration, §15.9 above) |
| Harness omits `effort` and relied on Opus 5's `high` default | **Silent** | Opus 5.5 defaults to `medium` — pin `effort` explicitly and re-baseline cost *and* quality before comparing to any Opus 5 number (§15.3) |
| `tool_choice: {"type": "any"}` / `{"type": "tool", ...}` | **400** | Same migration as Fable 5.1/Mythos 5.1: structured outputs or strict tool use (§15.1, §15.4) |
| Thinking-block binding: replaying a block after the prefix changed | **400 or silent** | Append-only conversations and mid-conversation system messages. Choose `"error"` or `"drop_block"` yourself (§15.6) |
| `computer_20251124` tool schema | **400** on Claude API / Google Cloud | Move to `computer_toolset_20260801` before running a computer-use suite on Opus 5.5 |
| Inter-tool narration scored by a trajectory judge | **Silent** | Now arrives as an empty/summarized `thinking` block by default — re-validate the judge, don't read the score drop as a capability regression (§15.6) |
| Switching the judge model itself (e.g. judge moved from Opus 5 to Opus 5.5) | **Silent, and the biggest one** | This is a metric break, not a version bump: re-run judge calibration (κ against human labels) before trusting any score comparison that spans the switch |

### Opus 5.5 → Opus 5.6, and Sonnet 5.5 → Sonnet 5.6

| Change | Applies to | Severity | Action |
|---|---|---|---|
| Default effort `high` → `medium` | Sonnet | **Silent** | Set `effort` on every call, then sweep again (§15.3) |
| A level means a different amount of thinking | Both | **Silent** | Sweep again. Do not carry the old level over |
| More refusals in biology, cryptography, maths and theoretical computer science | Both | **Silent** | Track coverage by topic (§15.4) |
| More refusals about LLM pretraining | Opus | **Silent** | Track coverage by topic (§15.4) |
| No warning before context editing clears tool results | Both | **Silent** | Tell the agent to save results as it works (§15.6) |
| Thinking blocks are dropped by other models (only Opus 5.6 reads those of Sonnet 5.6) and in other accounts | Both | **Silent** | Do not replay a transcript on another model or in another account and call it the same test |
| New stop reason `schema_enforcement_failed` | Both | **Silent** if you do not check | Score only `end_turn` |
| Editing an earlier turn while sending thinking blocks back | Both | **400** by default | Keep conversations append-only (§15.6) |
| Most nonstandard schema keywords, such as `nullable` | Both | **400** | Remove them from judge schemas |
| `thinking: {"type": "between_tools"}` | Sonnet | **400** | Omit `thinking` and use `low` effort |
| `computer_20251124` | Both. The 5.5 models still accepted it on Amazon Bedrock | **400** | Move to `computer_toolset_20260801` |
| Sonnet 5.5 as an advisor | Sonnet 5.6 executors | **400** | Use Sonnet 5.6 or a stronger advisor |
| 30-day data retention | Opus | **400** without it (**403** on Claude Models on Google Cloud) | Turn retention on, or check that you are eligible for zero retention |
| Batch output above 128,000 tokens | Both | **Error** | Lower `max_tokens` |

**Verification after migration** — one call, three assertions:

```python
MODEL = "claude-opus-5-6"
r = client.messages.create(model=MODEL, max_tokens=4000,           # thinking needs room
                           output_config={"effort": "low"},
                           messages=[{"role": "user", "content": "Reply with OK."}])
assert r.model == MODEL, r.model           # exact match: "claude-opus-5" is a prefix of 5.5 and 5.6
assert r.stop_reason == "end_turn", r.stop_reason
assert any(b.type == "text" and b.text.strip() for b in r.content)
```

---

## 15.10 Exercises

### Exercise 1: Put an interval on your headline number
Take your current eval suite's pass rate. Compute its 95% interval and its MDE at 80% power. Then look at your CI gate threshold and answer two questions. How often does the gate fire when nothing changed? How large must a real drop be before the gate catches it 80% of the time? Write up how many cases you would need for the threshold you actually want.

### Exercise 2: Build the frontier
Run your suite at all five effort levels. Produce the cost-per-additional-point column, and compare coverage between levels first. Write down the largest loss in quality that you would accept, and use `cheapest_good_enough` to choose the level.

### Exercise 3: Find your unmeasured cases
Add the `UNMEASURED` outcome to your harness and re-run. Report coverage next
to every pass rate. Compare it with a predeclared minimum based on risk and
failure cost—99% may be appropriate for some high-stakes suites but is not a
universal threshold. Regardless of the aggregate, inspect which categories the
holes occupy; that distribution is often more informative than the score.

### Exercise 4: Hunt the cache invalidator
Send one call first and wait for it. Then assert that the later calls read from the cache (§15.5), and run your harness. If it fails, bisect the prompt-building path for the invalidator. Compute the annualized cost of the bug you find.

### Exercise 5: Find out which model answered
Add `who_answered` to your harness and run the suite. Report the routed system and the requested model as two lines. If the two differ, list the topics where the other model answered.

### Exercise 6: Measure your memory contamination
Run an agent eval twice: once with a fresh memory store per trial, once with a
shared store across trials. Report both pass rates and inspect the stored
content. The delta is an observation consistent with several explanations:
answer leakage, intended cross-session learning, order effects, or a state-reset
bug. Design the next probe to distinguish them.

---

## Next Steps

You have now covered the loop (Module 14) and the platform (Module 15). Both feed back into the earlier modules:

- **Module 02** — every judge in this module is still subject to position bias, self-enhancement bias, and κ calibration. New API features do not fix old judge pathologies.
- **Module 12** — memory stores and agent state are the newest contamination vectors; the decontamination discipline there applies to runtime state, not just training data.
- **Module 08 Case Study 10** — the Uber Eats image agent is every technique in Modules 14 and 15 assembled into one production system.

The API surface will keep moving. The measurement discipline is what carries forward.

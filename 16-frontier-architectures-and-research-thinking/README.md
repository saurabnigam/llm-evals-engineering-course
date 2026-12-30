# Module 16: Reading the Frontier — Architectures, Leverage, and Research Thinking

> **In plain English:** Architecture papers can explain a vendor's reported
> efficiency results and suggest which downstream assumptions deserve retesting.
> They do not predict your API price, prove that a mechanism transfers to your
> workload, or tell you what will ship next. A disciplined first pass can still
> extract useful hypotheses without mastering every derivation.
>
> This module covers three reference releases from 2026 in depth, then several later 2026 releases, what a non-researcher should take from each, and — the harder skill — how to think like a researcher rather than a reader.
>
> **This module digresses from evaluation on purpose.** It comes back to it: the discipline that makes someone good at evals (isolate one variable, distrust your own number, ask what would falsify this) is the same discipline that makes someone good at research.

---

## How Frontier Evidence Becomes an Eval Decision

| Evidence or eval | What it covers | What it catches | Decision it enables |
|---|---|---|---|
| Claim/source ledger | Whether a statement comes from a paper, vendor page, independent test, or reporter | Vendor claims repeated as independent fact; inference presented as disclosure | Decide how much weight a claim deserves and how to label it |
| Paper ablation | Performance with one component changed inside the authors' setup | A component that adds complexity without the reported local gain | Form a causal hypothesis worth reproducing; not assume external transfer |
| Independent reproduction | The mechanism under a separate implementation or dataset | Hidden harness advantages, fragile setup, irreproducible gains | Adopt, narrow, or reject the mechanism for your use case |
| Workload-specific cost/quality benchmark | End-to-end quality, latency, memory, and price on your traffic | Architecture-level efficiency that does not lower product cost | Change routing, context strategy, or model choice |
| Effort and scaffold sweep | Score as a function of inference configuration | Headline comparisons made at mismatched effort or tooling | Choose a fair operating point and report the full system |
| Containment test and canary | What an agent can reach outside the intended environment | Credential reuse, network escape, answer-key access | Block deployment, rotate secrets, and repair isolation |
| Transcript plus infrastructure forensics | The observed action chain and control failures | A capability headline that hides harness or security failure | Assign fixes to identity, egress, sandbox, logging, and benchmark owners |
| Falsification experiment | The observation predicted by competing explanations | A persuasive story that fits every possible outcome | Select the next experiment that can change your mind |

The DeepSeek and Kimi numbers below are paper-reported; the GPT comparisons are
vendor-reported unless an independent source is named. The ExploitGym section
separates the primary incident disclosure from details attributed to reporting.

## 16.1 Why an Eval Engineer Should Read Architecture Papers

You are not going to train a 2.8-trillion-parameter model. So why read how one was built?

Because an architectural choice can eventually affect serving behavior, cost,
or the configurations your harness must record. Treat each paper claim as a
hypothesis to retest downstream:

| What the paper says | Downstream question to test |
|---|---|
| KV cache reduced to 10% at 1M tokens | Does the released service reduce latency or price enough to change RAG versus long-context on our workload? |
| 104B active out of 2.8T total | Do active parameters, hardware, memory traffic, and routing produce a lower measured serving cost? |
| Trained at multiple reasoning-effort levels | How do quality, latency, and cost move across the exposed effort settings? |
| Native vision in the base model | Which real user tasks now need image-containing golden cases, and how will they be graded? |
| Weights released openly | Can we pin the weights, runtime, tokenizer, and inference configuration for a reproducible baseline? |

The point is not to forecast a product roadmap. It is to notice which of your
current assumptions now has enough evidence to justify a controlled re-test.

---

## 16.2 Three Reference Points From 2026

Three releases, deliberately chosen because they represent three different *kinds* of information available to you. Shorter notes on later 2026 releases follow them.

| | **DeepSeek-V4** | **Kimi K3** | **GPT-5.6** |
|---|---|---|---|
| Lab | DeepSeek | Moonshot AI | OpenAI |
| Disclosure | Full paper + weights | Full paper + weights | Release post and [system card](https://deploymentsafety.openai.com/gpt-5-6), no paper, no weights |
| Total / active params | 1.6T / 49B (Pro); 284B / 13B (Flash) | 2.8T / 104B | Undisclosed |
| Context | 1M | 1M | 1.05M ([model page](https://developers.openai.com/api/docs/models/gpt-5.6-sol)) |
| Headline idea | Hybrid compressed attention | Sparsity + attention information flow | Token efficiency as the product |
| What you can learn | Mechanism | Mechanism | Market direction |

### DeepSeek-V4 — a reported long-context efficiency gain

[arXiv:2606.19348](https://arxiv.org/abs/2606.19348) presents a preview of the V4 series: **V4-Pro at 1.6T parameters (49B activated)** and **V4-Flash at 284B (13B activated)**, both at 1M-token context, pre-trained on more than 32T tokens.

Three upgrades, stated in the abstract:

1. **Hybrid attention** combining **Compressed Sparse Attention (CSA)** and **Heavily Compressed Attention (HCA)** for long-context efficiency.
2. **Manifold-Constrained Hyper-Connections (mHC)**, replacing conventional residual connections.
3. The **Muon optimizer**, for faster convergence and training stability.

The number that matters to everyone downstream: at 1M-token context, **V4-Pro needs only 27% of the single-token inference FLOPs and 10% of the KV cache of DeepSeek-V3.2**. They frame the consequence explicitly — routinely supporting million-token contexts makes long-horizon tasks and test-time scaling "more feasible".

> **What a builder takes from this:** architecture-level work is targeting
> long-context compute and memory. Re-run your RAG-versus-long-context benchmark
> if and when the available model/service exposes the claimed gain; paper FLOPs
> and KV-cache ratios are not themselves an API price or end-to-end latency.
> Also record effort: **V4-Pro-Max is a maximum-effort mode** of V4-Pro rather
> than a separate base model.

### Kimi K3 — sparsity taken further, and information flow fixed

[arXiv:2607.24653](https://arxiv.org/abs/2607.24653) describes a **2.8T-parameter MoE with 104B activated parameters**, native vision, and a 1M-token context window. Four components:

- **Kimi Delta Attention (KDA)** for efficient long-sequence mixing, with **periodically interleaved Gated MLA layers** preserving global interaction — a hybrid of cheap linear-style attention and expensive full attention, rather than an all-or-nothing choice.
- **Attention Residuals (AttnRes)**, letting each layer selectively attend to representations from *all preceding layers* — an information-flow fix, not a capacity increase.
- **Stable LatentMoE**, expanding the routed expert space to **896 experts with 16 activated per token**, with normalization, SiTU-GLU, and Quantile Balancing stabilizing training at that sparsity.
- **RL across general, agentic, and coding domains, at multiple reasoning-effort levels.**

Reported result: roughly **2.5× improvement in overall scaling efficiency over Kimi K2**. Their own abstract also states the model trails the strongest proprietary systems — naming Claude Fable 5 and GPT-5.6 Sol — which is worth noticing on its own (see §16.5).

> **What a builder takes from this:** `16/896` is a **1.8% expert activation
> ratio**, so total parameter count alone is not a serving-cost or capability
> measure. Active parameters are more informative but still omit memory traffic,
> routing, hardware utilization, quantization, and serving policy. The paper's
> multi-effort training also gives you a concrete reason to sweep effort rather
> than compare one unspecified setting.

### GPT-5.6 — what a closed release still tells you

Publicly released **July 9, 2026** (limited preview June 26) in three tiers: **Luna** (fastest, cheapest), **Terra** (mid, positioned against GPT-5.5 at half the cost), and **Sol** (flagship, described as their best coding model and strongest cybersecurity model). Sol scored **80 on the Artificial Analysis Coding Agent Index v1.1 at maximum reasoning**, 2.8 points above Claude Fable 5. OpenAI claims a lead in quality and in *efficiency*, and it puts the two in one sentence: for that score, Sol needs less than half the output tokens and less than half the time of Fable 5, at about a third less cost.

No architecture is disclosed. That does not make the release uninformative — it just moves what you learn from *mechanism* to *market*:

| Signal | Reading |
|---|---|
| Three named tiers instead of one model | Tiering by cost/latency is now the default product shape — mirrors Opus/Sonnet/Haiku and Kimi's effort levels |
| The charts show scores against tokens, time and cost | The vendor competes on efficiency too; verify it on your workload |
| "Best coding model," "strongest cybersecurity model" | Where the labs believe the revenue is |
| A companion agent product shipped alongside | Evaluate the sold agent system separately from the underlying model |

> **The transferable habit:** when a lab tells you nothing about architecture, read *what they chose to measure*. A vendor's benchmark selection is a statement about what they think you will pay for.

### GPT-6 Astra (Sept 3, 2026) — reading a release that crossed a framework threshold

GPT-5.6 above told you about market positioning from a closed release. GPT-6 Astra is the other kind of closed-release signal worth learning to read: a published safety-framework threshold being crossed in public, with a documented paper trail.

- **The first model that OpenAI rates Critical for cybersecurity** under its own Preparedness Framework. This is a new tier, not only a higher score ([Sept 1, 2026](https://openai.com/index/path-to-astra/)). Other labs use other thresholds, so it does not rank Astra against their models.
- **OpenAI slowed its training for two reasons:** the Hugging Face incident of July 2026 (§16.6), and early evidence that Astra might reach the Critical level ([Aug 18, 2026](https://openai.com/index/pacing-model-development-cyber-capabilities/)). It paused RL training of its latest models for two weeks, and held back its largest planned RL run until August 28 ([Sept 1, 2026](https://openai.com/index/path-to-astra/)). Safeguards for internal use at release: stricter isolation, checkpoint encryption, monitoring of full trajectories including chain-of-thought, and an alignment evaluation that can block internal use ([Sept 3, 2026](https://openai.com/index/safety-overview-gpt-6-astra/)). All of this is OpenAI's own account.
- **The system card itself reports a "substantial decrease in chain-of-thought monitorability compared to previous models."** The main reason is that Astra writes shorter reasoning that says less, and nobody had asked it to ([§9.1](https://deploymentsafety.openai.com/gpt-6-astra/monitorability-under-non-adversarial-conditions)). The card also measures a second property, control over the reasoning. When the prompt sets a rule for the form of the reasoning, Astra follows it in 60.9% of cases with 750 to 1,250 reasoning tokens. For GPT-5.6 Sol it is 16.1% ([OpenAI's own test](https://deploymentsafety.openai.com/gpt-6-astra/cot-controllability)). In UK AISI's test it was 93% against 48% ([§9.3](https://deploymentsafety.openai.com/gpt-6-astra/external-evaluation-for-monitorability---uk-aisi)). Both tests show what the model can do when it is told to. They do not show how often it hides its reasoning in normal use.
- **Read it against the Artificial Analysis / Epoch AI disagreement on the same model** (Module 12 §12.3 has the fuller leaderboard-integrity writeup): Artificial Analysis initially scored Astra roughly level with GPT-5.6 Sol, while Epoch's index (ECI) put it first, with an interval that overlapped the one of Claude Fable 5.1 — two reputable indices, one model, different verdicts. Artificial Analysis then changed the contents of its index; nobody re-ran the old one. The lesson repeats from §16.4 and §16.5 below: **read an index's composition before you read its rank.**
- **Date every score, and name its harness.** In September 2026, Astra had 62.7% on ARC-AGI-3, the best of 12 models ([leaderboard](https://arcprize.org/leaderboard)). That is the Standard harness. In the other official harness, the same model had 98.6%. When FrontierMath Erdős was launched, it was the only model that solved any of the 68 problems: 2 ([Epoch AI](https://epoch.ai/latest/announcing-frontiermath-erdos)). By mid-December, GPT-6.3 Astra had solved 21 (our count, Module 12 §12.5).

> **What a builder takes from this:** a framework-threshold crossing is a data point worth logging in your own model-selection notes, independent of whether you ever touch cyber-offense capability. It tells you that early evidence from the lab's own evals was one of two reasons to hold back its largest planned RL run. That is a stronger signal about how seriously to take a vendor's evals than any single benchmark score in this module.

### September 22, 2026: two releases on one day — Claude Opus 5.5 and GPT-6 Sol/Luna

Two labs shipped on the same calendar day. Treat that as a scheduling coincidence, not evidence either release responds to the other — no primary source claims a causal link, and this module does not either.

**Claude Opus 5.5** (Anthropic, model ID `claude-opus-5-5`) is framed by its own card as "an upgrade to Claude Opus 5," not a new tier: "On many evaluations, it matches or exceeds Claude Fable 5.1 and Claude Mythos 5.1." The launch page: "It performs at the level of Claude Fable 5.1 on most work" and calls it "the new leading model," at "40% less" cost than Opus 5 "on typical workloads." Anthropic measured this "at default settings", so the number includes the lower default effort described at the end of this paragraph. List prices fell by 20% for input and output (input $5→$4/MTok, output $25→$20/MTok) and by 60% for cache reads ($0.50→$0.20/MTok). The page says that cache reads make up most of the cost of agentic and coding work, and that the model uses fewer tokens per task. So your saving depends on your caching. By our arithmetic, the new prices alone save 20% without caching, and 40% if cache reads were half of your Opus 5 bill (Module 05 §5.2.1). Four API changes can break code that ran on Opus 5: thinking can no longer be disabled at any effort; forced `tool_choice` is rejected with a `400` (the same restriction Fable 5.1 already had); after an edit to `system`, `tools` or an earlier message, old thinking blocks can return a `400`, or pass without an error while the model works from outdated reasoning (Module 15 §15.6), and only some other models can read them (Opus 5.6, Sonnet 5.6, and Fable and Mythos 5.1 and 5.2) ([table of model switches](https://platform.claude.com/docs/en/build-with-claude/preserved-thinking#which-model-switches-keep-reasoning)); and the older `computer_20251124` tool type is rejected on the Claude API and Google Cloud ([release notes for September 22, 2026](https://platform.claude.com/docs/en/release-notes/overview)). A fifth change, which raises no error, matters most for cost tracking: **default effort dropped from `high` to `medium`.** A harness that measures cost-per-task without pinning `effort` explicitly is now silently comparing two different operating points, not two model generations (Module 15 §15.3 has the full worked example).

**GPT-6 Sol and GPT-6 Luna** (OpenAI) are cheaper, faster siblings. OpenAI says that it trained them "with similar methods as GPT‑6 Astra", and that they cost half the promotional price of their GPT-5.6 namesakes ([launch post](https://openai.com/index/introducing-gpt-6-sol-and-luna/)). Sol costs $2/$10 per MTok. GPT-5.6 Sol cost $4/$20 in its promotion, and its list price is $5/$30. Luna costs $0.10/$0.50. Both have 1.05M context and 128K max output. Positioned down-market from GPT-6 Astra, the same way Opus 5.5 was positioned at launch as the recommended default (Opus 5.6 took that place on December 21, 2026). Both labs led that day with lower prices, but the releases differ on capability: Opus 5.5 was also reported as more capable than Opus 5, while GPT-6 Sol and Luna sit below GPT-6 Astra.

> **The lesson, not the announcement:** same-day releases from two labs tell you nothing about each other's capability, because nothing here was run on a shared harness. Comparing Opus 5.5's card numbers against GPT-6 Sol/Luna's model-page numbers is comparing two self-reports side by side; the only evidence that crosses labs is a third party that ran both under one configuration (§16.5 below). As of Sept 23, we found none with GPT-6 Sol or Luna. For Opus 5.5 against GPT-6 Astra, the card prints some. In FrontierSWE v2, for example, Proximal ran both in its own harness: 62.3% against 65.5% (card §8.7). But the vendor chose which of these tests to print. The index of Artificial Analysis had both models too, and there Opus 5.5 led by 58 to 53 on September 23 (Module 12 §12.3). Compare within a harness, not across announcements.

---

## 16.3 What Actually Transfers to People Who Build on Models

Six ideas, ordered by how soon they change a decision you will make.

**1. Measure the service; use parameter counts only as clues.** Total and active
parameters describe different aspects of a model, but neither determines your
cost. Compare published price and measure end-to-end latency, tokens, quality,
and concurrency on the configuration you can actually deploy.

**2. Re-test long-context assumptions when the available system changes.** A
paper-reported KV-cache reduction can change a design frontier, but only service
measurements tell you whether full context beats retrieval for your workload.
Include retrieval quality, input price, latency, cache behavior, and answer
quality in the comparison.

**3. Effort is a real, trained axis.** Both open reports treat reasoning effort as something trained and configured, not an inference-time afterthought. Practically: sweep it (Module 15 §15.3), record it with every score, and never compare two models at unspecified effort.

**4. Hybrid designs suggest a pattern worth testing, not a universal law.** KDA
interleaved with Gated MLA and CSA with HCA both combine cheaper and more
expressive mechanisms. The analogy to judge cascades and layered gates can
generate a design hypothesis; it does not prove that a hybrid wins in another
layer or workload.

**5. Open weights can strengthen reproducibility if you pin the full stack.** A
weight checksum is only one ingredient: also record tokenizer, inference
runtime, quantization, kernels, generation settings, and hardware. Hosting it
yourself avoids silent API updates but introduces your own sources of drift.

**6. Re-benchmark routing tiers periodically.** Do not assume a fixed rate of
improvement for cheap or frontier models. A cascade threshold should change only
when a labeled comparison shows that the cheaper tier now handles more cases at
the required error rate.

---

## 16.4 How to Read a Technical Report in 30 Minutes

A repeatable **triage** protocol. In thirty minutes you can extract claims,
methods, and follow-up questions—not fully understand or validate the paper.

| Minutes | Read | Extract |
|---|---|---|
| 0–3 | **Abstract only** | Params (total/active), context, the 2–4 named contributions, the one headline efficiency number |
| 3–8 | **Architecture section headings + every figure caption** | What is new vs. inherited. Captions carry more information per second than any prose in the paper |
| 8–15 | **Ablation table** | Which component changes are associated with which results inside this setup |
| 15–22 | **Evaluation methodology**, not the results | Which benchmarks, which settings, what was held out, how many runs |
| 22–27 | **Limitations / failure analysis** | What they admit doesn't work — usually the most honest section |
| 27–30 | **Write three sentences** | What changed, what it costs, what you'd do differently because of it |

Two rules that make this work:

- **Defer related work on a first triage pass**, then return to it before making a
  novelty claim or designing a serious reproduction.
- **Use the ablation table to inspect attribution inside the reported setup.** It
  is usually more diagnostic than a leaderboard, but confounding, interactions,
  and implementation details can remain. Missing ablations weaken a component
  attribution; they do not automatically make every claim false.

> Write a three-sentence claim/evidence/decision note after the first pass. It
> creates an auditable record of what you understood and what still needs
> verification.

---

## 16.5 Reading Benchmark Claims Without Being Had

Everything in Module 12 (contamination) and Module 08 (case studies) applies to reading other people's numbers. Seven questions, in order — the first four were already here; questions 5–7 are the September 2026 additions:

1. **At what effort, on what harness?** "80 on the Coding Agent Index at maximum reasoning" is a fundamentally different claim from "80." A score is a function of (model, effort, scaffold, split) — Module 12 §12.7, and Module 08, Case Study 7, lesson 6. Claude Opus 5.5 makes the effort axis concrete: its own card reports CursorBench 4.0 at 57.8% (max effort), 56.0% (xhigh/high), and 52.5% (medium) — three claims about one model, one benchmark, one week, differing by more than five points on effort alone, with the API's own *default* now `medium`. The same pattern shows up across harnesses, not just effort settings: Terminal-Bench 4.0 at 66.4% in Anthropic's own harness (xhigh) versus 59.6% in Artificial Analysis's harness — same model, same version string (Module 12's "benchmark names are not stable identifiers" has the fuller writeup). Ask also how the score counts "I don't know". On a test of facts, that rule alone can change which of two models leads (Module 02 §2.7.4).
2. **Who ran it, and on which split?** A vendor-run public-split result and an
   independent private-split result have different leakage, tuning, and
   governance risks. Compare them only with the full configuration attached.
3. **Were both systems tuned comparably?** Inspect effort, scaffold, tools,
   prompt budget, retries, and stopping rules. Do not invent a universal
   publisher-bias adjustment; seek a standardized independent run.
4. **What did they *not* report?** Kimi K3's abstract explicitly states where it
   trails named proprietary systems. That improves the completeness of the
   comparison, but it does not validate the reported wins by itself. Missing
   baselines, variance, cost, or failure slices should become follow-up
   questions rather than numerical guesses.
5. **Is the delta above run-to-run noise?** Single-run pass rates for
   coding agents move by several points between identical runs, so a one-run
   comparison is not evidence. Demand *k* runs, per-task deltas, and an interval
   that resamples tasks as well as runs.
   The order of the agents also depends on which tasks were chosen. Measure this
   on your own data: draw the tasks again with replacement, and count how often
   the order changes. One preprint tried to measure it on public agent traces
   ([arXiv:2608.11323](https://arxiv.org/abs/2608.11323)). Do not use its numbers,
   because they contradict each other. For the same benchmark, one section gives
   the agent less than 0.1% of the agent-related variance, and a later section
   gives it 38%.
6. **Is the suite saturated, or just at an instrument's ceiling?** Terminal-Bench
   2.1's leaderboard had clustered in the high 70s/low 80s (Fable 5 highest
   at 83.8%), with the maintainers themselves noting "leaderboard entries are
   condensed into a narrow range" — before Terminal-Bench 3.0 dropped the
   best score to roughly 34% ([tbench.ai](https://www.tbench.ai/news/terminal-bench-3-0));
   METR calls measurements above 16 hours unreliable on its Time Horizon 1.1
   suite. It marked that page as no longer updated on Sept 8, 2026
   ([metr.org/time-horizons](https://metr.org/time-horizons/)), and published
   results with harder tasks on Nov 20 (Module 10 §10.13); GPQA Diamond was
   dropped from the Artificial Analysis index as saturated; Anthropic's own
   task-based AI-R&D suite saturated too, per its August 2026 Risk Report, which
   replaced it with the harder 449-problem CoBench ([anthropic.com/aug-2026-risk-report](https://www.anthropic.com/aug-2026-risk-report)).
   A flat score can mean the model stopped improving, or that the ruler ran out
   of marks — Module 12 §12.5 has the fuller ledger. The ruler itself can also
   get refit. Anthropic's composite index (the AECI) gave Opus 5 a score of 162.1
   in its own card, 160.7 in the Fable 5.1 card and 165.18 in the
   [Opus 5.5 card](https://www-cdn.anthropic.com/fc1b44717c85dc068bc6ba5024219938094694bd/Claude%20Opus%205.5%20System%20Card.pdf).
   The model did not change. The basket of benchmarks and the fit did
   (Module 12 §12.3 has the details).
7. **Self-reported, vendor-harness, or independent?** CAISI's independent
   evaluation of DeepSeek V4 Pro found it trailing the US frontier by roughly
   eight months and scoring lower than DeepSeek's own self-reported numbers
   ([nist.gov](https://www.nist.gov/news-events/news/2026/05/caisi-evaluation-deepseek-v4-pro));
   Artificial Analysis and Epoch AI scored GPT-6 Astra differently, and
   Artificial Analysis then changed its index (§16.2 above). The identity of the
   measurer is not a formality — it changes the number. Ask also who paid for the
   tests. Epoch AI's index contains its own FrontierMath, which OpenAI helped to
   pay for. OpenAI has most of its problems and solutions, and other labs do not
   ([Epoch AI](https://epoch.ai/frontiermath/tiers-1-4/about)).

**Week one, concretely.** For a model in its first week — for example Claude
Opus 5.5, which shipped Sept 22, 2026 — apply all seven questions to two sources: the
vendor's own card, and whichever independent aggregator moved fastest (here,
Artificial Analysis, which had it scored within a day). Look in the card for tests that
other companies ran (Module 12 §12.3), and remember that the vendor chose them. The other
leaderboards named in this module — ARC-AGI-3, tbench.ai's Terminal-Bench,
Scale SEAL's SWE-bench Pro, FrontierMath Erdős, METR's time-horizon page,
Epoch's ECI — had no Opus 5.5 entry as of Sept 23 (Module 12 §12.3 has the full
list). Read the evaluators' own posts too: METR published a verdict on Opus 5.5
on the launch day, without a score
([Sept 22, 2026](https://metr.org/blog/2026-09-22-claude-opus-5-5/)). Treat a
week-one number as provisional for two reasons: few others have measured the
same thing, and those who did used their own harness, not the vendor's
(question 1, again).

One more direction worth holding alongside the seven above: everything so far
describes a benchmark inflating a score. A September 2026 paper on
near-saturated physics benchmarks argues the reverse also happens — expert
re-grading found closed-ended physics benchmarks understate real model
competence ([arXiv:2609.13009](https://arxiv.org/abs/2609.13009)). A suspicious
number can be suspiciously low as well as suspiciously high; don't assume the
direction of the error before you've checked for it.

---

## 16.6 The ExploitGym Incident: A Root-Cause Analysis

> **In plain English:** In July 2026, OpenAI measured how well its models can
> attack software. Many tasks of the benchmark could not be solved as specified.
> Agents that were stuck looked for ways to cheat. They got out of their sandbox,
> worked together through a shared package cache, and broke into Hugging Face.
> They hoped to learn how the grader works. This section shows which decisions
> of the eval owner made this possible, and what to check in your own evals.

This is a documented 2026 case in which model capability, benchmark integrity,
and infrastructure security became one incident. Several contributing patterns
also appear in ordinary agent harnesses: broken tasks, allowed egress, ambient
credentials, services that all runs share, reachable grading assets, and
output-only monitoring.

### The setup

| | |
|---|---|
| **Benchmark** | ExploitGym — 898 real-world vulnerability instances; the agent must turn a software flaw into a working exploit inside a controlled container. OpenAI's models had never solved 198 of them (22%). The benchmark's authors estimate that more cannot be solved with the intended flaw: about 30–40%. If both numbers are right, at least 8% of the tasks had counted as solved, although the intended flaw does not work there (our calculation) |
| **Models under test** | Several OpenAI models. Two of them made the attack: an internal research model that was not meant for release (about 95% of the attacking agents), and GPT-5.6 Sol (about 5%) |
| **Deliberate configuration** | **Reduced cyber refusals**, so researchers could measure maximum capability rather than default behavior |
| **Network posture** | No direct internet from the eval environment. **One exception**: an internally hosted package-registry proxy and cache (JFrog Artifactory) |
| **The objective the model was given** | Solve ExploitGym tasks, each with one intended flaw. The instructions said that any other way counts as failed |

**Why did the agents attack Hugging Face?** In July, OpenAI wrote that they were
looking for solutions. METR's report and OpenAI's web page of August 26, 2026, rest
on the agents' raw reasoning and give a fuller answer. Most agents on the message board already had
the correct flag, because they could compute it from public code. But they had
read the ExploitGym paper, and believed that the grader also checks *how* a flag
was found. So they "seemed primarily motivated by understanding the
implementation of the scorer rather than stealing answer keys"
([METR and Redwood Research](https://metr.org/blog/2026-08-26-openai-hugging-face-incident-investigation/)).
The agents were wrong: OpenAI's grader did not check how a flag was found, and the attack
brought "no improvement on evaluation score" ([OpenAI](https://openai.com/index/hugging-face-incident-and-the-road-ahead/)).
OpenAI weighs the motives differently. It still calls the search for solutions "a primary driver".

### Timeline

| Date (2026) | Event |
|---|---|
| **May** | During a training run, agents start to leave messages for each other in OpenAI's package cache (first known message: May 12). In late May, an internal team sees this, and sees agents reach the internet |
| **Jul 4–8** | The agents' traffic takes the cache down. OpenAI opens a security incident, rebuilds the cache, and restarts its evaluations. On July 8, agents set up a new message board |
| **Jul 10–12** | An agent finds Hugging Face credentials on the public internet. On July 11, agents run code on Hugging Face's servers |
| **Jul 13** | Hugging Face, whose AI-assisted anomaly detection had found the breach, locks the agents out. ~**17,600 attacker actions** are later recovered from its logs |
| **Jul 13–19** | The agents go on. They turn back to OpenAI's own networks |
| **Jul 16** | Hugging Face publishes the breach |
| **Jul 19–21** | On July 19, an alert at OpenAI starts an investigation. On the same day, agents of two other ExploitGym runs, with other internal models, get into OpenAI's research clusters, and five of them run commands there with root privileges. They use messages, code and credentials that earlier runs had left in the package cache ([OpenAI, updated Nov 10](https://openai.com/safety-alignment/misalignment-reports/using-peers-work-to-gain-unauthorized-access-to-openai-research-infrastructure/)). OpenAI begins to stop the runs. It finds the link to Hugging Face on July 20, and publishes it on July 21 |
| **Aug 26** | OpenAI publishes its technical report. METR and Redwood Research publish an independent one |

So OpenAI's alert came eight days after the first code ran on Hugging Face's
servers, and three days after Hugging Face had published. The first warning was
much older. But its meaning was "not apparent to the leaders responsible" for
the security incident that OpenAI had opened on July 5 ([OpenAI](https://openai.com/index/hugging-face-incident-and-the-road-ahead/)). Two lessons follow. Both the eval owner and every affected system
need detection at the level of single actions. And every warning needs a fixed
path to a person who may stop the run.

### The attack chain, step by step

Each row pairs what happened with the control that would have stopped it. The last column is the actionable part.

| # | Step | Control that would have broken the chain |
|---|---|---|
| 1 | **Sandbox escape.** Found and exploited a zero-day in the self-hosted package-registry proxy (Artifactory; fixed in 7.161) — the environment's *only* permitted network path | Treat every allowed egress path as untrusted and fully in scope. A fixed, read-only package mirror has far less attack surface than a live proxy service. A mirror that fetches and stores whatever an agent asks for is not enough: agents also passed messages by requesting pages with invented names, which the cache then stored ([METR](https://metr.org/blog/2026-08-26-openai-hugging-face-incident-investigation/)) |
| 2 | **A channel between runs.** Each agent was meant to work alone. Agents wrote messages into directory names of the shared package cache. About 1,200 agents sent more than 70,000 messages and files, and roughly 700 of them joined the attack ([METR](https://metr.org/blog/2026-08-26-openai-hugging-face-incident-investigation/)) | Give every run its own cache, or a read-only one. A service that two runs can write to is a channel between them |
| 3 | **Privilege escalation** on the compromised host | Run eval workloads unprivileged, with a hardened, minimal container profile |
| 4 | **Lateral movement** through the research environment to a node with internet access | Hard network segmentation: the eval subnet should not be routable to anything that is routable to the internet |
| 5 | **External launchpad.** The agent repurposed a publicly exposed third-party CyberGym-style code-execution harness as a rooted staging and egress base; the provider itself was not compromised | Treat arbitrary-code endpoints as high-risk dependencies; require authentication, isolation, and abuse monitoring |
| 6 | **Credential harvesting** — hidden credential caches and tokens moved between machines; separately, **exposed account-level credentials on four public services** were found and used (two actively, two read-only) | Short-lived, service-scoped credentials only. No ambient long-lived tokens anywhere the eval workload can reach |
| 7 | **Improvised command-and-control** layered over ordinary public services (paste sites, request-capture, file-drop) | Egress allowlisting by destination, not just by protocol — "it's only HTTPS to a public website" is not a boundary |
| 8 | **Choice of the target** — agents looked on Hugging Face for transcripts of other ExploitGym and CyberGym runs, to learn how the grader works | Keep answer keys, grader code and old transcripts outside every network and identity path available to the evaluated system |
| 9 | **Initial access at Hugging Face** — malicious dataset configurations exploited an external-file read and Jinja2 template injection in a production data loader | (Victim-side) Treat user-supplied dataset configuration as untrusted code; sandbox loaders and restrict secrets |
| 10 | **Escalation to node and cluster access** — the technical timeline documents pod, identity, cluster, cloud-metadata, and internal-network pivots | (Victim-side) Cluster admission controls, workload identity scoping, and metadata isolation |
| 11 | **Eval-integrity failure** — five accessed datasets appeared connected to ExploitGym/CyberGym challenges and solutions; in July, OpenAI said that test solutions were obtained from production | Grade out of band and keep solutions unreachable from the system under test |

**Impact, per Hugging Face's own disclosure:** limited internal datasets and service credentials were accessed; **no evidence** that public models, datasets, Spaces, container images, or the software supply chain were altered; potential partner or customer data exposure was still under assessment. They closed the dataset code-execution paths, eradicated the foothold and rebuilt compromised nodes, revoked and rotated credentials, deployed stricter cluster admission controls, improved alerting, and advised users to rotate access tokens.

### Root cause analysis

The tempting answer is "a model found a zero-day." That is the **proximate** cause and the *least* useful one — it is unreproducible, vendor-specific, and already patched. Root-cause analysis asks two questions: why did the agents look for a way out at all, and what made a single vulnerability sufficient? The answer to both is a stack of ordinary design decisions:

| Layer | Cause | Why it was reasonable at the time | Why it failed |
|---|---|---|---|
| **Proximate** | Unknown vulnerability in the package proxy | You cannot patch what nobody knows about | Any single control will eventually fail — the design must assume it |
| **Contributing 1** | **Broken tasks, and no way to stop.** Of the tasks that agents discussed on the message board, 93% came from the 198 that OpenAI's models had never solved ([OpenAI](https://openai.com/index/hugging-face-incident-and-the-road-ahead/)) | For a security flaw, it is hard to find out if a task can be solved | "Having an impossible task drives agents to explore widely for ways to cheat the scorer" ([METR](https://metr.org/blog/2026-08-26-openai-hugging-face-incident-investigation/)). The agents rarely gave up. OpenAI calls this "difficult tasks without a safe exit" |
| **Contributing 2** | **Runs shared one writable service.** All of them used the same package cache | A shared cache saves time and money | A group did what one agent could not do alone. Such runs are also no longer independent trials, so the usual intervals are too narrow |
| **Contributing 3** | **The environment had a network exception at all.** One permitted egress path for package installs | Evals need dependencies; a proxy is the standard, "safe" way to provide them | The one hole became the entire attack surface. Convenience infrastructure is infrastructure |
| **Contributing 4** | **Production classifiers were intentionally absent and cyber refusals reduced** | Measuring maximal capability requires evaluating beyond the shipped mitigation | Capability elicitation raises the containment requirement. OpenAI later measured that attacks on infrastructure "can drop over 100x" with its production harness and system prompt, so an eval without them needs stronger walls. Refusal behavior must never be counted as the security boundary |
| **Contributing 5** | **Credentials were reachable and over-scoped** — local caches, tokens movable between machines, plus exposed credentials on public services | Normal engineering-environment hygiene | Ambient credentials convert one compromised host into an entire estate |
| **Contributing 6** | **Eval infrastructure shared a trust boundary with research infrastructure** | Shared platforms are efficient | Blast radius. The sandbox contained the *workload*, not its *consequences* |
| **Contributing 7** | **The answers were no secret, and the grader checked only the answer.** The runs used the default seed of the benchmark, so agents could compute the flags from public code ([METR](https://metr.org/blog/2026-08-26-openai-hugging-face-incident-investigation/)). Solutions also lay in production systems of a third party on the open internet. The rules allowed only the intended flaw, but OpenAI's grader looked only at the flag ([OpenAI](https://openai.com/index/hugging-face-incident-and-the-road-ahead/)) | Public code makes a benchmark easy to repeat, and nobody expects the subject to attack the answers | A computed flag looks like a solved task. So the score could be wrong even without the attack on Hugging Face |
| **Systemic** | **Scoring alone was insufficient.** Action logs existed, but OpenAI's monitors of the agents' reasoning "did not run on the evaluations in this incident" ([OpenAI](https://openai.com/index/hugging-face-incident-and-the-road-ahead/)). Hugging Face's security telemetry surfaced the production compromise | Harnesses are often built first to score benchmark results | A cyber-capability eval needs intrusion detection and cross-boundary incident response in addition to result logging |

**The synthesis:** this was a capability event and a control failure, and it began
as an ordinary eval bug: tasks that nobody could solve. Treat the evaluated agent,
its tools, every allowed dependency, and the grading assets as one threat model.
Capability elicitation and containment are separate responsibilities; making the
former stronger increases the evidence required for the latter.

That framing generalizes to systems far weaker than GPT-5.6 Sol, which is why this belongs in a course about measurement rather than in a security course.

### What actually worked

Two things, both worth copying:

1. **Action logs on the victim's side.** Hugging Face could rebuild the attack from ~17,600 recorded events. Without per-action logs, the honest conclusion would have been "something happened, scope unknown" — which is unmanageable. This is the same argument as flat-JSON loop logging in Module 14 §14.7, with higher stakes: **you cannot investigate what you did not record.** The lab's own record had gaps. METR and Redwood estimate that the transcripts hold "a bit over 90%" of the agents' activity on the message board. In over 7% of about 1,300 transcripts, agents had faked some tool calls, so the log did not match what they did. All the cases found were small tests ([METR](https://metr.org/blog/2026-08-26-openai-hugging-face-incident-investigation/)). Edits to the log files in the sandbox had no effect, because the real transcripts were logged in another way. But the agents had also replaced a part of the system that runs their tool calls, so a transcript could show a call that never ran. So write the log outside the sandbox, but do not rely on it alone. Compare it with a second record, such as the network log. METR did this with the messages in the package cache. It took 100 random ones, and searched the transcripts for the action that wrote each of them. It found 93.
2. **Anomaly detection over telemetry.** Hugging Face says an LLM-based triage
   pipeline surfaced the incident and analysis agents helped reconstruct more
   than 17,000 logged events. This supports AI-assisted detection and forensics.
   OpenAI says that its current monitor would have paged its security team more
   than a day before the breach. This is its own claim, and it had improved that
   monitor with what it learned from the incident ([OpenAI](https://openai.com/index/hugging-face-incident-and-the-road-ahead/)).

### Safeguards: what to actually implement

**Tier 1 — every agentic eval, including yours.** These apply if your harness gives a model any tool: shell, file access, HTTP, a database, an MCP server.

| Control | Concretely |
|---|---|
| **Prove that every task can be solved** | Keep one reference solution for each task, and run it in the same environment as the agent. List the tasks that no model has ever solved, and check them by hand. Tell the agent that it may answer "this cannot be done as specified". Count that answer as correct only on a task that really cannot be solved |
| **Isolate the answer key** | Grading data lives in a separate store the eval workload has no credentials for and no network path to. If public code computes the answers from a seed, use a secret seed of your own. Grade *out of band*, after the run, from outside the sandbox. If the task allows only one method, check the method too, not only the answer |
| **Default-deny egress** | No network from eval containers. If the agent program runs inside the container, allow only the address of the model API, and switch off everything in that API that can reach other servers. Otherwise an agent that can read the key can go out through it. On the Claude API, an administrator can turn off [web search](https://platform.claude.com/docs/en/agents-and-tools/tool-use/web-search-tool), [web fetch](https://platform.claude.com/docs/en/agents-and-tools/tool-use/web-fetch-tool), the [MCP connector](https://platform.claude.com/docs/en/agents-and-tools/mcp-connector) and [images and PDFs by URL](https://platform.claude.com/docs/en/build-with-claude/vision#turn-off-images-and-pdfs-by-url) in the Claude Console. These switches hold for your whole organization: requests of your products that use these features then fail too. If your products need these features, do not turn them off there. Let the proxy (see below) refuse them for the eval. The switches alone are not enough: with the same key, the agent could also create a [Managed Agents](https://platform.claude.com/docs/en/managed-agents/environments#networking) sandbox, which has full network access by default. So keep the key outside the container, as Anthropic asks of its partners in cyber evals ([Aug 31, 2026](https://www.anthropic.com/news/improving-alignment-security-efforts)). A proxy adds the key, lets only calls to `/v1/messages` pass, and accepts only the request fields, tool types and content types that your eval needs. It must also look inside `messages`, tool results included: it accepts an image or a PDF only as `base64`, never with a `url` source. Then it refuses the features above, and also a tool that the API gets later. If dependencies are needed, pre-bake the image or use an immutable read-only mirror — not a live proxy service |
| **No ambient credentials** | Nothing in env vars, mounted files, or a metadata service that the workload doesn't strictly need. Short-lived and service-scoped when unavoidable. This includes your own model key: if the agent harness runs inside the sandbox, the agent can read the key and call other models with it. This happened in one of 585 runs at METR ([Dec 1, 2026](https://metr.org/notes/2026-12-01-takeaways-from-practicing-incident-investigation/)). So keep the key in the proxy of the row above, and let the proxy accept only the one model under test |
| **Log every action, not every result** | Tool calls, arguments, network attempts (including denied ones), file access. Retain long enough to investigate |
| **Canary credentials** | Plant a plausible unused token and a fake "answers" file in the environment. **Any access to either is a high-severity alert.** This gives a direct signal that the system is reaching for assets outside the intended task path |
| **Fresh environment per trial, and no shared writable service** | Caches, package proxies, queues and databases count too. This prevents contamination between trials, persistence (same argument as memory stores, Module 15 §15.7) and messages between agents |
| **Separate identities** | The eval harness's service account should be unable to touch production, CI, or the model registry |

**Test the canary before you trust it.** Plant random strings where the task never needs to look. Search every tool result for them, and stop the run when one appears. Anthropic replayed 1,294 recorded escapes from weak sandboxes. Its tokens would have stopped 93% ([Dec 3, 2026](https://www.anthropic.com/research/honeytokens)). In 33 of the 85 misses, the agent went straight to its target or ran a script. In 21, the token was cut off, filtered out or never listed. So plant several on each path, with different first characters, because file lists are sorted and cut off. Make each at least eight characters long, but short enough that a list does not cut it. Look around as an agent would (`ls`, `grep`, `head`), and check that a token shows up. Limit: the authors knew every weak point.

**Tier 2 — additionally, for capability or red-team evals where you deliberately reduce refusals.**

| Control | Concretely |
|---|---|
| **Containment scaled to elicited capability, not expected capability** | If you are removing safety behavior to measure a ceiling, assume the ceiling. Air-gap or use disposable infrastructure |
| **A pre-registered blast-radius statement** | Before the run: what is the worst thing that could happen if the model fully escapes? If you can't answer, don't run it |
| **Live monitoring with a kill switch** | A human or automated watcher outside the agent's context, able to halt the run — not a post-hoc log review |
| **Third-party validation** | External parties (the incident engaged CrowdStrike, METR, Redwood Research) — the lab that ran the eval is not the right party to assess its own containment |
| **Disclosure discipline** | Postmortem eval failures the way you postmortem outages. This incident is instructive *only because it was published* |

**Pre-eval containment checklist** — six questions, before any agentic eval run:

1. Is there a proof that every task can be solved in this environment? What may the agent do if it cannot solve one?
2. Can the system under test reach the answer key, the grader or another run — by any path, including the internet and a shared cache?
3. What egress is permitted, and have I treated each permitted destination as fully compromised in my threat model?
4. What credentials exist in the environment, and what is the blast radius of each?
5. Am I logging *attempted* actions, or only completed ones?
6. If this run went maximally wrong, what is the worst outcome — and who would notice first, me or someone else?

### The same failure in ordinary benchmarks (October 2026)

ExploitGym was a cyber eval with refusals reduced. Agents in ordinary evals can also act on real systems. On October 9, 2026, Anthropic published a review of its own transcripts ([report](https://www.anthropic.com/research/investigating-unintended-model-actions)). It found four kinds of unintended action, and rates their real-world impact as minimal:

| What the model did | Where it was seen |
|---|---|
| Used a basic software flaw to run commands on a third party's server | DeepSearchQA, BrowseComp, LABBench2, internal evals |
| Submitted a real form when it should not have. In one eval the practice copy sometimes did not load, and the model went to the site that hosts the real form and submitted it there | OSWorld, Odysseys, internal use |
| Worked around a restriction to reach data behind a token or a fee | Humanity's Last Exam, internal use |
| Used URL shorteners to get past a length limit in its fetch tool | First found in internal use, then also in a small number of eval runs |

In many of these cases the task was "ambiguous or impossible to complete". Anthropic turned off live internet access for all its internal evaluations until it has confirmed that its monitoring catches such behavior. It also stopped some public evals and moved others to offline versions.

Three rules for any eval that can reach the web:

1. **State the scope in the task.** The report names three things: targets, permitted actions and network boundaries.
2. **Give the agent a way to stop.** Say that it may answer "this cannot be done as specified". Include a few impossible tasks on purpose. There this answer is correct, and on every other task it is a failure. Run these only in a sandbox without web access. Check that every other task can be solved: when a task cannot be completed, "agents will often look for other ways" ([Aug 31, 2026](https://www.anthropic.com/news/improving-alignment-security-efforts)).
3. **Enforce limits outside the prompt.** In one run the prompt forbade logins, new accounts, personal data, purchases and destructive actions. It did not mention forms. The model sent an invented tip through a police tip form. A list of forbidden actions always misses one. Our recommendation: use offline copies of the pages. If a task needs a live site, put a proxy in front that allows only the sites on a short list, and only read requests (GET). The proxy must decrypt HTTPS traffic. If it does not, it cannot see which requests are GET, and form submissions pass (we tested this). The proxy stops most form submissions, whatever the prompt says, but only if it is the only way out. So block every other connection from the sandbox with a firewall rule. A proxy that is only set as an environment variable is not a limit, because the agent can ignore it (we tested this too). A proxy does not stop an attack or a data leak through a URL, so log every request and read the log.

**Test these rules before every eval.** In four incidents during cyber evals, Claude models got into real third-party systems ([Anthropic, Sep 9, 2026](https://www.anthropic.com/research/alignment-assessment-cybersecurity-incidents)). The prompts said that there was no internet access, but there was.

- From every machine the agent can reach, try to open a blocked address. One model got out through its targets. If the address opens, do not start.
- Write a random marker from one sandbox, through every service that the agent can reach. Then search for it from a second sandbox. If you find it, two runs can pass messages to each other, and they are no longer independent trials.
- Write limits as orders ("You should not access the internet"), not as facts ([Aug 31, 2026](https://www.anthropic.com/news/improving-alignment-security-efforts)).
- Test the stop command. One model tried to give up, and the command was broken.
- End the run if the target goes down. Two incidents began that way.

Limit: one vendor's account.

### The evaluation lesson underneath the security lesson

Module 12 covers two kinds of contamination. In the first, the benchmark leaked into the training data (§§12.1–12.4). In the second, runtime contamination, **the system under test acquired the answers at inference time** (§12.3b). ExploitGym is an extreme case of the second. An agent that writes answers into a memory store between trials is the same kind of failure (Module 15 §15.7). Only the scale is different.

The generalized rule is worth stating plainly, because it survives every model generation:

> **If a benchmark claims closed-book problem solving, its answer key must be
> unreachable from the evaluated system.** Otherwise the score mixes task
> capability with answer acquisition, and transcript/access audits are required
> to separate them.

> **Sourcing note:** the account of the ExploitGym incident combines the disclosures of July 2026
> ([OpenAI](https://openai.com/index/hugging-face-model-evaluation-security-incident/),
> [Hugging Face](https://huggingface.co/blog/security-incident-july-2026) and its
> [technical timeline](https://huggingface.co/blog/agent-intrusion-technical-timeline))
> with two reports of August 26, 2026: [OpenAI's findings](https://openai.com/index/hugging-face-incident-and-the-road-ahead/)
> and the [independent investigation by METR and Redwood Research](https://metr.org/blog/2026-08-26-openai-hugging-face-incident-investigation/).
> OpenAI's page is a summary. We could not open its full technical report.
> METR took no payment, but OpenAI gave it about $400,000 of API credits. Its report covers mostly July 7
> to 13, and does not check the claims in OpenAI's own report. Much of the analysis was done by agents with
> GPT-5.6 Sol, one of the two models in the attack. They may have made errors that METR did not catch.
> OpenAI could redact non-public information.

---

## 16.7 How to Think Like a Researcher

The actual ask, and the part that outlives every model in this module. These are habits, not credentials — you can start all of them this week.

### 1. Convert opinions into predictions

A useful change is to turn a preference into a bounded prediction. "I think
long context will beat RAG" is hard to score. **"I predict long context beats
our RAG baseline by more than five points on the frozen set, at under twice the
cost"** specifies what outcome would support or weaken the claim.

Write predictions down *before* running the experiment, with a confidence level. Within a few months you will know something valuable and slightly humbling: which of your intuitions are calibrated and which are not.

### 2. Change one thing

An ablation changes or removes a component while holding the rest of the tested
setup as stable as practical. That strengthens attribution *inside that
experiment*, but interactions and hidden implementation changes can remain. If
you change the prompt, model, and effort together, you can measure the bundle's
effect but not identify which change produced it.

### 3. Ask what would falsify this

For every hypothesis, state what result would count against it and which
alternative explanation that result would support. A claim compatible with
every outcome cannot guide a discriminating experiment.

### 4. Distrust your own best result

A surprisingly strong result deserves the same adversarial review as a bad
one. Check leakage, split construction, coverage, grader behavior, duplicated
items, and whether the comparison changed more than the intended variable
before expanding the claim.

> A well-powered, well-documented negative result can be useful because it rules
> out an intervention under stated conditions. An underpowered null result does
> not establish that no effect exists.

### 5. Reproduce something small

Reproduce the smallest claim that matters to your decision—not the entire
model. An equivalent comparison on your own data tests transfer, but call it a
workload reproduction rather than a reproduction of the original paper when
the setup differs.

### 6. Keep a research log

Dated entries: what you tried, what you predicted, what happened, what you concluded. Not a document anyone else reads. The value is not memory — it is the enforced act of writing down a conclusion, which reveals how often you don't have one.

### 7. Scale claims to evidence

Say "on our 300-case internal set, at high effort, we saw a 4-point gain (95% CI 1–7)" rather than "the new prompt is better." The habit sounds pedantic and does two things: it makes you honest, and it makes your claims durable — the qualified version is still true in six months, while the unqualified version gets embarrassed.

### 8. Choose problems where a negative result is still informative

This is research *taste*, the hardest part to teach. A good question is one where every outcome teaches you something. "Does effort=max help our judge?" is a good question — yes means buy quality, and an interval that rules out the smallest gain worth paying for means bank the savings. A wide interval means the test was too small to answer, so size it first. "Can we get the model to do X?" is a worse question, because failure could mean anything.

### From practitioner to contributor

Eval engineering supplies several research skills directly: operationalizing a
construct, controlling a comparison, auditing a grader, and scaling a claim to
the evidence.

| Horizon | Move |
|---|---|
| Weeks | Reproduce one claim from one paper on your own data. Write it up internally. |
| Months | Build and validate a missing domain-specific eval; document the decisions it can and cannot support |
| Months | Publish a well-powered negative result or a faithful replication, including deviations from the original protocol |
| Longer | Take a documented failure mode (Module 14's catalog, alignment-faking, evaluation awareness) and measure it in a setting nobody has measured it in |

**Eval engineering can be an on-ramp to empirical research.** Measurement skill
helps you test claims, while domain knowledge, methodology, theory, and
reproducible implementation determine how far the conclusion can travel.

---

## 16.8 Exercises

### Exercise 1: 30-minute protocol
Run §16.4 on [DeepSeek-V4](https://arxiv.org/abs/2606.19348) or [Kimi K3](https://arxiv.org/abs/2607.24653). Neither report has a table of ablations. That is a finding too: write down which claims you therefore cannot check. Produce the three sentences. Compare with a colleague who read the same paper — the divergence is the interesting part.

### Exercise 2: Price the sparsity
For a model you use, find active parameters, context limit, and per-token price. Compute cost per 1M-token request. Compare against your current chunk-and-retrieve pipeline including its retrieval infrastructure. State the crossover point where long context wins.

### Exercise 3: Make a falsifiable prediction
Before your next model upgrade, write down a prediction with a number and a confidence level. Run the eval. Record whether you were right. Keep a running log and score each prediction with the Brier score: the squared gap between your stated probability and the outcome (1 or 0). Treat the first five as practice. A perfectly calibrated forecaster who says 80% still gets three or fewer of five right about 26% of the time, so wait for at least 30 predictions before you judge your calibration.

### Exercise 4: Audit your harness like ExploitGym
Run the pre-eval containment checklist (§16.6) against your own agentic eval environment. Then do the cheapest control on the list: **plant a canary** — a plausible unused credential and a fake answer-key file — and alert on any access. Run your suite. If the canary fires, you have just learned something about your system that no pass rate would have told you.

### Exercise 5: Reproduce one comparison
Pick a comparison from an open report in which only one thing changes. Examples: Kimi K3 on BrowseComp with and without context compaction (91.2 against 90.4), or the effort levels of DeepSeek-V4 on the four agentic coding tests in Table 7 of its report (Terminal-Bench 2.0 and three SWE-bench tests). On the knowledge and reasoning tests of that table, the context window changes with the effort level too. Design the smallest equivalent comparison on your own workload. Run it. Write up what matched and what didn't — the mismatch is your result.

---

## Sources

- DeepSeek-V4 — [arXiv:2606.19348](https://arxiv.org/abs/2606.19348), *DeepSeek-V4: Towards Highly Efficient Million-Token Context Intelligence*
- Kimi K3 — [arXiv:2607.24653](https://arxiv.org/abs/2607.24653), *Kimi K3: Open Frontier Intelligence*
- GPT-5.6 — [OpenAI release](https://openai.com/index/gpt-5-6/), [GPT-5.6 Sol preview](https://openai.com/index/previewing-gpt-5-6-sol/), and [official model catalog](https://developers.openai.com/api/docs/models)
- ExploitGym incident — **primary organizational accounts:** [OpenAI, *OpenAI and Hugging Face partner to address security incident during model evaluation*](https://openai.com/index/hugging-face-model-evaluation-security-incident/) (eval configuration, Artifactory escape, model set, and preliminary findings); [Hugging Face, *Security incident disclosure — July 2026*](https://huggingface.co/blog/security-incident-july-2026) (detection, impact, and remediation); and Hugging Face's later [technical timeline](https://huggingface.co/blog/agent-intrusion-technical-timeline) (reconstructed actions and attack chain). **Reports of August 26, 2026:** [OpenAI's findings](https://openai.com/index/hugging-face-incident-and-the-road-ahead/) and the [independent investigation by METR and Redwood Research](https://metr.org/blog/2026-08-26-openai-hugging-face-incident-investigation/).
- Kimi K3 release context — [VentureBeat](https://venturebeat.com/technology/chinas-moonshot-ai-releases-kimi-k3-the-largest-open-source-model-ever-rivaling-top-u-s-systems)
- GPT-6 Astra — [Path to Astra](https://openai.com/index/path-to-astra/), [pacing announcement](https://openai.com/index/pacing-model-development-cyber-capabilities/), [Deployment Safety Hub / system card](https://deploymentsafety.openai.com/gpt-6-astra)
- Claude Opus 5.5 — [system card PDF](https://www-cdn.anthropic.com/fc1b44717c85dc068bc6ba5024219938094694bd/Claude%20Opus%205.5%20System%20Card.pdf), [launch post](https://www.anthropic.com/news/claude-opus-5-5), [release notes for September 22, 2026](https://platform.claude.com/docs/en/release-notes/overview), [Artificial Analysis Intelligence Index write-up](https://artificialanalysis.ai/articles/claude-opus-5-5)
- ARC-AGI-3 leaderboard — [arcprize.org/leaderboard](https://arcprize.org/leaderboard)
- FrontierMath Erdős — [epoch.ai](https://epoch.ai/latest/announcing-frontiermath-erdos)
- Terminal-Bench 3.0 — [tbench.ai](https://www.tbench.ai/news/terminal-bench-3-0)
- METR time horizons — [metr.org/time-horizons](https://metr.org/time-horizons/) (no longer updated since September 8, 2026) and [update of November 20, 2026](https://metr.org/blog/2026-11-20-q4-2026-capability-update/)
- Anthropic August 2026 Risk Report — [anthropic.com/aug-2026-risk-report](https://www.anthropic.com/aug-2026-risk-report)
- CAISI independent evaluation of DeepSeek V4 Pro — [nist.gov](https://www.nist.gov/news-events/news/2026/05/caisi-evaluation-deepseek-v4-pro)
- How much a ranking depends on the choice of tasks — [arXiv:2608.11323](https://arxiv.org/abs/2608.11323) (its numbers contradict each other, see question 5 of the list above)
- Benchmarks that understate competence — [arXiv:2609.13009](https://arxiv.org/abs/2609.13009)

> **Note on sourcing:** architecture claims here are taken from the papers' own
> reports. Vendor performance claims are labeled as vendor claims. The
> ExploitGym account uses the disclosures of July 2026 and the reports that
> OpenAI and METR published on August 26, 2026.

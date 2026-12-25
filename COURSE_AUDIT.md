# Eval Engineering Course Audit

This file holds two audits. The [December 2026 audit](#december-24-2026-audit) is at the end. The first part records the audit of August 24, 2026.

Audit date: 2026-08-24  
Scope: landing page plus Modules 00–16  
Standard: independent Codex review; prior Claude-authored revisions are not treated as approval.

## Learner-completion rubric

Correct prose and runnable code are necessary but not sufficient. A chapter is complete for this course only when the current file provides evidence for all of the following:

1. **Human entry point:** a reader can state the chapter's practical problem and decision after the opening, without first decoding framework or research jargon.
2. **Eval semantics:** every important eval introduced identifies the behavior or artifact it covers, the failure it can catch, and the product or research decision that result enables.
3. **Teaching evidence:** examples use a concrete input, output, trace, dataset, or documented incident. Illustrative cases are labeled; real-world numbers and “caught” claims link to their source.
4. **No ornamental examples:** an example earns its space by changing a diagnosis or decision. Examples that merely restate an API call are shortened, replaced, or explicitly framed as syntax-only.
5. **Current coverage:** time-sensitive model, API, benchmark, and pricing material is checked against current primary sources. A new module is justified by a distinct learner decision, not by novelty alone.
6. **Executable integrity:** copyable Python parses; behavior-bearing examples have regression checks proportional to their risk; local navigation and compiled artifacts remain synchronized.

The matrix below records final dispositions after applying this rubric
sequentially to the landing page and Modules 00–16. A clean build was treated as
verification evidence, not as a substitute for the learner review.

## Status key

- `pending` — not yet reviewed end to end
- `corrected` — substantive factual, mathematical, code, sourcing, or teaching correction made
- `readability-only` — reviewed end to end; only prose or navigation changed
- `reviewed-no-change` — reviewed end to end; no change justified

## Review matrix

| Chapter | Central argument | Argument/readability | Accuracy/sources | Examples: covers/catches/enables | Code/math | Cross-course | Action | Status |
|---|---|---|---|---|---|---|---|---|
| Landing page | Orients readers to the full eval-engineering curriculum | Clear after removing proof/hype claims | Current model family and date corrected | Quick patterns now state calibration tradeoffs | N/A | Module 16 restored to paths | Corrected navigation, current stack, claims | corrected |
| 00 Prerequisites | Gives software engineers the ML/LLM concepts needed for later eval design | Unit tests and evals now complement each other | Sampling/effort/reasoning claims qualified | Observable traces distinguished from hidden reasoning | Current LangChain imports/config | Glossary aligned to Module 01/15 | Corrected false analogies and API contradictions | corrected |
| 01 Fundamentals | Establishes eval terminology, datasets, metrics, and reliability concepts | Reliability examples now match product decisions | Universal κ/panel claims removed | Safety made a veto; online/offline distinction clarified | Empty/k validation tested; estimator wording fixed | pass@k/pass^k aligned | Corrected math interpretation and gating | corrected |
| 02 Evaluation Methods | Teaches deterministic, model-based, human, rubric, and agent evaluation methods | Method boundaries made explicit | Current RAGAS schema and judge caveats | Each judge criterion isolated; position flips exposed | Panel, hybrid, sandbox, agreement examples repaired | Hidden-CoT and trajectory language aligned | Corrected central copyable examples | corrected |
| 03 Pipeline Architecture | Turns eval methods into a repeatable data, execution, scoring, and reporting system | Timeout boundary now stated honestly | Source-sensitive claims retained with caveats | Partial/unmeasured evaluator output exposed | Median and status/coverage repaired | Agent trial terminology retained | Corrected orchestration/aggregation defects | corrected |
| 04 Cold Start | Builds a first useful eval set before production labels and failure data exist | Strong taxonomy-first argument retained | Synthetic schema/circularity claims qualified | Medical candidates require expert validation | Coherent templates, exact selection guards, split fix | Consistent with Modules 01/02 | Corrected generation and active-sampling examples | corrected |
| 05 Scaling | Scales eval throughput while preserving cost, latency, and measurement validity | Cost levers separated from quality claims | Sonnet 5 pricing updated | Batch/cascade examples now require measurement/calibration | Cache/budget/empty-path defects repaired | Cost guidance aligned to Module 15 | Corrected false savings and broken cascade | corrected |
| 06 Feedback Loops | Converts explicit, implicit, and expert feedback into safe dataset and product improvements | Feedback framed as biased signal, not truth | Universal response/sample claims removed | LLM/user corrections route to human review | Sentiment accounting and no-data path tested/fixed | Privacy/promotion semantics aligned | Corrected unsafe automation and analytics | corrected |
| 07 CI/CD Integration | Uses evals as statistically defensible release gates and production monitors | Example workflow now matches described flow | Statistical assumptions made explicit | Must-pass safety separated from average quality | Restored sample counts, stable cache keys, paired test | PR/tag/baseline behavior aligned | Corrected silently disabled release gate | corrected |
| 08 Case Studies | Applies eval design to concrete systems and failure modes | Real and illustrative values separated | Vending-Bench snapshot updated and dated | Candidate data requires human verification | Dataset bootstrap type/flow repaired | Case-study lessons aligned to core rubric | Corrected stale and non-runnable examples | corrected |
| 09 LangChain Examples | Shows how to implement evaluation and tracing with current frameworks and APIs | Runnable-package assumptions stated | Dependency floors/import paths modernized | Cache identity includes model | Missing package/import and mutable default fixed | Sampling note aligned to Modules 00/15 | Corrected fresh-install blockers | corrected |
| 10 Advanced Topics | Covers enterprise architecture, safety, red teaming, governance, and self-evolving evals | Safety argument retained without causal overreach | Primary OpenAI source substituted | Alignment-faking setup specificity added | Missing `timedelta` import fixed | Consistent with Module 11/12 | Corrected sourcing and scale claim | corrected |
| 11 Frontier Model Training | Connects training stages to the evals that guide and constrain them | Public evidence separated from inference | Rumored GPT-4 figures removed | Training/eval implications retained | N/A | RLVR wording aligned to disclosed evidence | Corrected universal/rumor-level claims | corrected |
| 12 Eval-Training Separation | Protects benchmark validity from training-time and runtime contamination | Dynamic generation no longer called proof | DCR hard thresholds removed | Novelty/answer validation required | Exact-size allocation and validation tested | Runtime contamination linked to 15/16 | Corrected false precision and generator defects | corrected |
| 13 Advancing AI Research | Shows how eval practice connects to research questions and contributions | Course count and experiment story corrected | Opinionated career advice kept as such | Experimental controls explicit | Prompt/config initialization tested | Terminology aligned to current APIs | Corrected non-runnable experiment template | corrected |
| 14 Loop Engineering | Evaluates dependent self-correction loops separately from independent reliability trials | Clear and decision-oriented | Current primary Claude sources | Covers/catches/enables table retained | 16 source-extracted tests pass | pass@k distinct from dependent attempts | Corrected verifier/refusal conditions and re-reviewed substantive rewrite | corrected |
| 15 Opus 5 Eval Techniques | Adapts harnesses to current Claude API behavior, stochasticity, effort, and cost | Illustrative frontier labeled | Sonnet 5 price and primary links updated | Refusals separate from failures | Coverage/measured denominator tested | API terminology aligned to Modules 00/05 | Corrected pricing and refusal math | corrected |
| 16 Frontier Architectures | Teaches practitioners to read architecture reports and reason like researchers | Research protocol remains strong | GPT-5.6 now uses official sources | Containment exercise retained | N/A | Linked to contamination/runtime lessons | Corrected source hierarchy | corrected |

## Learner-completion evidence by chapter

| Chapter | Human-readable entry point | Covers / catches / decision evidence | Example/evidence disposition |
|---|---|---|---|
| 00 | Plain-English difference between software tests and behavioral evals | Concrete 45-day return-policy example separates contains, policy, helpfulness, and repeated reliability checks | Explicitly labeled teaching case |
| 01 | Plain-English explanation of what an eval result can decide | Offline regression, shadow scoring, and randomized online tests mapped to distinct failures and decisions | Customer-support scenario relabeled as a worked example; unanchored scalar judge removed |
| 02 | Plain-English method-selection rule | Master map covers deterministic, judge, human, RAG, agent, reliability, red-team, online, contamination, dynamic, psychometric, and multimodal evals | Position-flip disagreement is now unresolved rather than a fake tie |
| 03 | Plain-English pipeline story | Version identity, coverage/status, clean environments, outcome/trace, and slices each mapped to the failure they expose | CORE-Bench harness correction retained as a sourced documented failure |
| 04 | Plain-English first-eval-set strategy | Expert seeds, mutation, synthetic candidates, transfer, and active/random sampling mapped to decisions | Repeated labels report observed agreement, not confidence; every stable label remains provisional pending human calibration |
| 05 | Plain-English cost-per-decision framing | Token/cost, cache telemetry, batch status, calibrated cascade, risk sampling, and concurrency checks mapped to decisions | Cached judge uses evidence-bearing verdicts and recorded usage rather than a fixed per-call saving guess |
| 06 | Plain-English feedback-as-biased-signal framing | Thumbs, corrections, implicit behavior, comparative feedback, online eval, and random audits mapped to their selection biases | User corrections create review candidates, never automatic golden answers; implicit events no longer manufacture confidence |
| 07 | Plain-English release-evidence framing | Smoke checks, safety vetoes, paired comparisons, coverage, instability, and canaries mapped to release actions | CI aggregation consumes evaluator-owned pass verdicts instead of a universal 0.5 threshold |
| 08 | Up-front evidence taxonomy | Case groups state the eval, caught failure, decision, and whether evidence is composite or sourced | Cases 1–6 labeled worked composites; Cases 7–10 source public evidence; RAG example demonstrates obsolete-policy retrieval without hiding failures in one score |
| 09 | Plain-English implementation contract | Rule, judge, RAG, agent, batch, and CI examples expose coverage, evidence, and must-pass constraints | Safety veto and missing-measurement behavior are regression-tested |
| 10 | Plain-English advanced-evidence separation | Constitution, red-team, calibration, multimodal, context, grader, automated audit, sabotage/control, and independent evals mapped to actions | Constitutional and red-team examples now use structured verdicts/evidence; context gaps are not alignment diagnoses |
| 11 | Plain-English stage-versus-probe framing | Closed-book/retrieval, instruction, preference, grader, effort, safeguard, and training-monitor probes mapped to stages and confounds | Public evidence separated from causal claims about undisclosed training recipes |
| 12 | Plain-English separation of training leakage and runtime acquisition | Corpus, prefix, variants, holdouts, environment audit, dynamic tasks, and canaries mapped to distinct decisions | Correct answers and paraphrase gaps no longer become invented contamination probabilities |
| 13 | Plain-English observation-to-hypothesis bridge | Baselines, interventions, replication, transfer, grader audits, context probes, and regressions mapped to research decisions | Invented improvement percentages removed; context/sandbagging starters cannot diagnose intent |
| 14 | Plain-English dependent-retry explanation | Loop metric table explicitly gives coverage, caught issue, and decision for every important metric | Sourced τ2-bench grader failure plus labeled illustrative loop arithmetic |
| 15 | Plain-English current-harness changes | Repeats, effort, refusal, structured output, panels, cache/batch, context/memory, and migration checks mapped to decisions | Refusal classification now depends on the estimand; routed fallback results are a different system |
| 16 | Plain-English architecture-evidence limits | Source ledger, ablation, reproduction, workload benchmark, effort sweep, containment, forensics, and falsification mapped to decisions | ExploitGym chain updated from OpenAI and Hugging Face primary accounts; observed actions separated from intent inference |

## Current-coverage and module decision

The course now covers the current eval families needed for its scope:
deterministic/property checks; calibrated single, pairwise, and panel judges;
human evaluation; repeated reliability and statistical gates; RAG; agent
outcomes/trajectories/tools; multimodal systems; feedback and randomized online
experiments; safety/red-team/control/sabotage and automated auditing;
contamination/private/dynamic/interactive evals; loop/verifier evaluation;
current effort/refusal/structured-output/cache/batch/memory behavior; and
research reproductions/architecture/containment.

No additional module is justified after the inventory. Modules 14–16 close the
distinct missing decisions—retry-loop value, current harness semantics, and
frontier-evidence/containment. Adding another chapter for an eval family already
routed above would duplicate teaching. New methods should enter the mapped
module unless they create a genuinely different learner decision.

## Audit decisions and evidence

Illustrative examples are not accepted as real production evidence unless the chapter labels them as illustrative.

Key independent decisions:

- Rejected the course-wide implication that model behavior replaces ordinary software testing. Deterministic components and invariants still need unit/integration tests; behavioral evals cover the open-ended model layer.
- Rejected universal κ bands, fixed judge-confidence thresholds, and weighted averages that allow safety failures to be traded against style. Calibration and veto rules now follow the decision and failure cost.
- Rejected host `subprocess` as a sandbox for generated code. The example now requires an injected disposable sandbox with resource and network isolation.
- Rejected claims that dynamic generation proves novelty or eliminates contamination. It reduces exact-item reuse and still requires overlap, answer, and provenance validation.
- Rejected false batching/cascade savings and stale pricing. Cost claims now distinguish prompt batching, provider Batch API discounts, cache behavior, routing fractions, and measured judge quality.
- Rejected feedback and judge self-confidence as ground truth. They are routing features until calibrated or human-verified.
- Rejected proprietary-training speculation stated as fact. Undisclosed parameter/token counts and universal RLVR claims were removed.
- Rejected correctness, benchmark recognition, suffix overlap, and paraphrase
  gaps as inputs to an invented contamination probability. They remain
  observable signals that require corpus/holdout corroboration.
- Rejected context-dependent refusal or compliance gaps as automatic diagnoses
  of alignment faking or sandbagging. The examples now report the gap and the
  alternative explanations the next experiment must distinguish.
- Rejected a universal refusal disposition. A refusal is unmeasured for a
  conditional-capability estimand, but is a measured outcome when product
  availability or correct refusal behavior is the target.
- Rejected automatic promotion of user corrections or repeated LLM labels into
  golden data. Both now create human-review candidates with provenance.

Primary current sources checked:

- [OpenAI model catalog](https://developers.openai.com/api/docs/models) and [GPT-5.6 guidance](https://developers.openai.com/api/docs/guides/latest-model)
- [Claude model overview](https://platform.claude.com/docs/en/about-claude/models/overview), [pricing](https://platform.claude.com/docs/en/about-claude/pricing), [effort](https://platform.claude.com/docs/en/build-with-claude/effort), and [prompt caching](https://platform.claude.com/docs/en/build-with-claude/prompt-caching)
- [Anthropic agent-evaluation guide](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents)
- [RAGAS metric documentation](https://docs.ragas.io/en/stable/concepts/metrics/available_metrics/faithfulness/)
- [DCR paper](https://aclanthology.org/2025.emnlp-main.1173.pdf)
- [Andon Labs Opus 4.6 Vending-Bench evaluation](https://andonlabs.com/blog/opus-4-6-vending-bench)
- [DeepSeek-V4 paper](https://arxiv.org/abs/2606.19348) and [Kimi K3 paper](https://arxiv.org/abs/2607.24653)
- [OpenAI's ExploitGym/Hugging Face incident disclosure](https://openai.com/index/hugging-face-model-evaluation-security-incident/), [Hugging Face's initial disclosure](https://huggingface.co/blog/security-incident-july-2026), and [Hugging Face's technical timeline](https://huggingface.co/blog/agent-intrusion-technical-timeline)

Verification evidence:

- `python3 -m unittest eval-engineering/test_course_examples.py eval-engineering/14-loop-engineering/test_examples.py` — 35 tests pass.
- All 170 Python fences parse successfully.
- All 77 real local Markdown links resolve (excluding code placeholders), Markdown fences are balanced, and consolidated Markdown/HTML parity is checked after regeneration.

---

## December 24, 2026 audit

Scope: Modules 00 to 16, the README and all copyable code in them.  
Standard: the six-point rubric above. This audit and its corrections were made by Claude, so they are not an independent review.

### Method

1. **Read every module to the end and write down each defect.** Each finding needs a line, a quote, the problem and a fix. 115 of the 436 findings were checked before they were written down, by running the code or by doing the arithmetic again. The others came from reading only.
2. **Check each finding again before changing anything.** A finding that did not hold was rejected and the reason recorded.
3. **Write a test for the corrected behavior.** Each test takes the code from the Markdown file and runs it. A test goes into `test_course_regressions.py` only if the November code gives a wrong result or crashes. A test that stops there at a new name or argument proves nothing. In that case, the old code was run or read in its old form.
4. **Check new claims against the primary source**: the paper, the vendor's documentation or the package itself.
5. **Review the new edition itself, in rounds.** In the first round, the reviewers got the changes, but not the reasons for them. Later rounds also got the earlier findings, and read the corrections that followed from them. The reviewers compared the claims with the sources, ran the code on bad input and simulated the statistics. They were also Claude, so this is a second look and not an independent one.
6. **Test the tests.** Errors were planted in the published code, one at a time, to see if a test notices them.

### Result of the first pass

There were 436 findings: 354 defects, 69 stale facts and 13 broken references. 430 were corrected, 3 were rejected and 3 are open.

| Chapter | Findings | Corrected | Rejected | Open | The change that matters most |
|---|---|---|---|---|---|
| 00 Prerequisites | 13 | 13 | 0 | 0 | A refused or malformed judge reply is reported as unmeasured, and the run is marked incomplete |
| 01 Fundamentals | 9 | 9 | 0 | 0 | A safety failure stays a failure when another criterion is unmeasured |
| 02 Evaluation Methods | 60 | 59 | 1 | 0 | One sentence on judge quality said TNR where it meant TPR |
| 03 Pipeline Architecture | 45 | 45 | 0 | 0 | An evaluator that crashed on every case no longer disappears from the report |
| 04 Cold Start | 27 | 26 | 1 | 0 | Generated cases fill every cell of the grid, and repeated rows no longer inflate the sample |
| 05 Scaling | 32 | 32 | 0 | 0 | A format check can only fail a case. It used to end the cascade with a pass |
| 06 Feedback Loops | 22 | 22 | 0 | 0 | Quality alerts and drift checks say "unmeasured" when a time window has too little data |
| 07 CI/CD Integration | 41 | 41 | 0 | 0 | The release gate was rebuilt. The old one never read a result from an Inspect log, so it could not find a bad version |
| 08 Case Studies | 30 | 29 | 0 | 1 | Correlated guardrail layers used the wrong bound |
| 09 LangChain Examples | 27 | 26 | 1 | 0 | An agent trial that was cut off is a failure in a product eval, a crash is unmeasured, and a forbidden action always fails the trial |
| 10 Advanced Topics | 24 | 23 | 0 | 1 | A rejected approval now blocks a deployment that had an older approval |
| 11 Frontier Model Training | 23 | 23 | 0 | 0 | The constitution section names its versions |
| 12 Eval-Training Separation | 24 | 24 | 0 | 0 | A retired eval set can no longer be requested |
| 13 Advancing AI Research | 29 | 28 | 0 | 1 | The alignment-faking probe reports an interval over prompts and gives no result from fewer than six prompts |
| 14 Loop Engineering | 17 | 17 | 0 | 0 | The promotion gate no longer promotes when nothing was measured |
| 15 Opus 5 Eval Techniques | – | – | – | – | Reviewed separately while it was rewritten for Opus 5.6 and Sonnet 5.6 |
| 16 Frontier Architectures | 13 | 13 | 0 | 0 | Assessments carry their dates, and a null result no longer means "no effect" |

The three open findings:

- Module 08, the question which system card first assessed one threat tier (CB-2). The card files could not be opened. The text was reworded so that it does not depend on the answer.
- Module 10, the status of one OpenAI model id. It is part of a larger gap: `gpt-5.5`, `gpt-5.4` and `gpt-5.4-mini` stand in the code of twelve modules. OpenAI's pages could not be opened, so we do not know if these models are still served.
- Module 13, one older Claude model id in an example. The model is still Active, so the code works.

### Result of the reviews

800 findings in five rounds. Each one was corrected, or another new test covers it.

| Round | What it read | Findings | Serious | Moderate | Small |
|---|---|---|---|---|---|
| 1 | The first draft, without Modules 09 and 13. Three of the nine reviewers stopped before the end | 261 | 29 | 127 | 105 |
| 2 | What round 1 did not read (Modules 09 and 13, the rest of 03, 12 and the README), the corrections of round 1, and a part of the tests | 154 | 24 | 74 | 56 |
| 3 | The corrections of round 2, except in Modules 02, 05, 06 and 07, and a part of the tests | 124 | 6 | 66 | 52 |
| 4 | The corrections of round 3, those of round 2 in Modules 02, 05, 06 and 07, and the rest of the tests | 208 | 4 | 129 | 75 |
| 5 | The corrections of round 4, the README, this file and the text of the pull request | 53 | 3 | 33 | 17 |

Many of these errors were not in the November edition. Earlier drafts of this edition added them while they corrected others. The most serious ones:

| Where | What an earlier draft did | What it does now |
|---|---|---|
| 02 `ppi_rate` | It could crash with a judge that is almost always right. After that correction, the interval was too narrow if judge and human rarely disagreed: in four simulated cases it held the true rate in 78% to 94% of the runs, not in 95% | The variance is computed from the differences between human and judge labels, and a few disagreements widen the interval. In the same four cases it holds the true rate in 98% or more |
| 01, 03, 11 code written by an agent | The new rule "a timeout is unmeasured" was also used for code that the agent wrote. An agent whose code hangs then lost no points. Module 05 had the same rule in November | The question of the eval decides. In a product eval, code that hangs is a failure |
| 03 coding-agent grader | It set the import path with a pytest option. From pytest 8.4 on, a plugin that the agent had left in its folder was then loaded, and it could report failed tests as passed | The grader writes its own `conftest.py`, and pytest finds no plugin in the agent's folder |
| 05 paired comparison | One NaN score gave "no detectable difference", also for a clear winner. November has the same error | A task without a score is counted as unpaired, and the answer is "incomplete" |
| 06 share of the cost | Traces without a verdict were left out, and the interval did not show it | The interval is wider: each one could be a yes or a no |
| 06 feedback pipeline | The published block did not import `json`, also in November, so it crashed. The new error handling hid the crash: each report was "unclassified", and none was checked for harm | The import is there. Each batch lists the reports that got no classification. A test checks the imports of every code block in the course |
| 06 replay | It called a replay "not faithful" when there were only too few cases | It answers "faithfulness unknown", and the text says how many cases to plan |
| 07 release gate and runner | One NaN score, or a scorer that returns several values, could pass a version that failed every case. A crash of one judge lost the whole run. November has the same errors | Such a score is unmeasured. The run goes on, and the gate stops the release |
| 07 `compare_means` | It said "cannot tell" when every case went from right to wrong | It reports a regression |
| 07 batch runs | It set a limit of five retries. In our test with `--batch`, an outage of about 100 seconds then lost every request of the batch | There is no limit on retries. The time limit of the job ends a run that hangs |
| 07 gate on Inspect logs | It trusted the judge name in the log. Inspect keeps the old name when another judge grades a log again. A version with every answer wrong passed. The gate also averaged two versions that were saved in one folder. The advice to raise a `version` did not say that Inspect does not log a default value | It refuses a judge that is named only in a role, a scorer without a version in the log, and a folder with two runs of one case |
| 08 Case Study 12, SQL grader | It passed any query if the folder with the test data was empty. A typo in a planted mistake counted as a caught mistake. A right query could fail because of rounding noise | An empty folder gives "unmeasured". A planted query that does not run stops the check. The noise is removed (15 significant digits) before the numbers are rounded to six decimals and compared |
| 08 code pipeline | It told the reader to count only the tasks that reached a stage. Code that does not compile then disappeared from the correctness rate | Such a task counts as failed in every later stage |
| 09 pass^k over a set of tasks | A task that had already failed was left out if one more trial was cut off, so the rate was too high | The report gives the lowest and the highest rate that the missing trials allow |
| 10 deployment gate | It approved every model if the policy named no evaluator | An empty policy is a violation, and each evaluator has its own minimum |
| 10 test awareness | With few unsafe runs, the interval lay above zero too often. In a simulation where awareness changed nothing, this happened in 32% of 300 evals | The gap is compared with the gaps that luck gives. In the same simulation, none of the 300 was above them |
| 12 benchmark audit | A grader that gave no verdict on bad answers counted as one that rejects them | That task is "not audited" |
| 12 memorization probes | They compared the whole reply with the hidden text. A word-for-word copy in quotation marks scored lower than a guess. November has the same error | They measure the longest unbroken run of shared words |
| 13 monitoring probe | One missing score in eight prompts turned "no difference" into p = 0.0002 | That prompt is unmeasured, and low coverage gives no result |
| 14 quality rule | One missing score turned the answer into PASS | A PASS needs every score. Otherwise the answer is "unmeasured" |
| 15 cheaper effort level | Missing answers were dropped before the comparison | The cheaper level must also hold if every missing answer is counted as wrong |

After round 5, we read 20 more Anthropic posts. The course had used only one of them, in the README. Nine of twelve proposed additions were kept. Three reviewers read these additions, and a fourth checked what they had found. Together they gave 36 findings, 27 without duplicates. One was serious: the new safety rate in Module 10 left out a harmful run if the grader could not say whether the model had noticed the test.

This work also showed two errors that were still in the course after five rounds. November has both:

- Modules 02, 03, 04 (§4.6) and 08 gave the judge's verdict to the person who checks it. Round 1 had found the same error in another place of Module 04 (§4.8b), but nobody searched for it elsewhere. The person no longer sees the verdict.
- 16 judge prompts in the README and in Modules 00, 02, 05, 08, 10 and 14 did not say that the graded text is data, not instructions. Now they do, and this text stands in a block of its own. A test checks both.

If you copied `FuzzyMatchEvaluator` (Module 02), `paired_difference` (Module 05), `eval_runner.py` (Module 07) or `canonical_suffix_similarity` (Module 12) before December 2026, copy it again.

Two general lessons. A correction is new code, so test it against the same failure that it is meant to prevent. And when you find an error, search for it in every other place before you close it.

### The defect that appeared most often

Many examples gave a result to a case that had none. A refusal, a timeout, a crash, a cut-off reply or an unreadable verdict became a pass, a fail, a zero or a neutral 0.5. The course now has one rule for a missing verdict: the case is *unmeasured*, it lowers coverage, and low coverage stops a release. If the system under test itself refuses (Module 15 §15.4) or runs out of time (Module 08, Case Study 12), the question of the eval decides whether that is a failure. Two rules were added after the first review. Harm that already happened counts as a failure even if the run was cut off later. Before you act on a PASS, count every missing case against the new version and check that it still passes.

NaN is the most common way to break the rule in code. `<`, `>`, `<=`, `>=` and `==` are all false for NaN, so `if score < minimum: stop` lets it through. `min(1.0, nan)` is 1.0, so a clamp turns it into a perfect score. The course now checks for NaN first, or writes `if not score >= minimum: stop`.

### Decisions

- Rejected "not significant" as evidence of no regression. A small suite makes every change look safe. The gate in Module 07 tests against a margin that the reader sets, and it can answer UNRESOLVED.
- Rejected a raw judge pass rate as an estimate of quality. Module 02 corrects it with human labels and gives an interval.
- Rejected a second module for new methods. Each one fits a decision that an existing module already teaches.
- Rejected numbers that could not be traced to a primary source. They were removed or their date and source type are stated.
- Kept older Claude model ids in code where the model is still Active and the text does not call it current.

### New sections and why each one is here

| Section | The decision it enables |
|---|---|
| 02 §2.3.6 pass rate from judge verdicts | Report quality with an honest interval |
| 02 §2.7.5 testing the simulated user | Trust or limit a result from simulated users |
| 05 §5.6c.6 noise budget | Buy more tasks, more runs or more judge calls |
| 06 §6.6b share of spend | Decide which kind of work to make cheaper |
| 06 §6.6d replay | Test a new version on real requests before release |
| 07 §7.4.2b and §7.7b | Release, block or collect more evidence |
| 08 Case Study 12 | Decide what a data-engineering agent may do alone |
| 10 §10.3 paired safety eval | Tighten or loosen a safeguard |
| 10 §10.9 and §10.12 | Decide how much weight a clean result deserves |
| 11 §11.5 constitution versions | Update the expected answers of an adherence eval |
| 12 §12.3c benchmark audit | Use a public benchmark, repair it or drop it |
| 14 §14.5 team scaling | Add agents or keep the team small |
| 15 §15.7 memory tests | Keep, repair or remove an agent's memory |

### What was not checked

- Anthropic's system cards. The files could not be opened. The course does not use the five newest cards (Sonnet 5.5, Haiku 5.5, Fable 5.2, Opus 5.6 and Sonnet 5.6). What it quotes from older cards, mainly in Module 08 (Case Studies 7 and 11), was read for earlier editions and not checked again.
- Most websites. We could use only Anthropic's pages, files on GitHub, the package registries PyPI and npm, and the PDF files of arXiv papers. Among the sites that could not be opened are OpenAI, Epoch AI, METR, Hugging Face, LangChain, Langfuse, Google, Artificial Analysis, Scale and Terminal-Bench. Facts that rest on them date from November 11, 2026 or earlier. The one exception is METR's update of November 20, which is cited through Anthropic's posts.
- The status of the OpenAI model ids in the code (see the open findings).
- The five GitHub workflows (four in Module 07, one in Module 08). They were read, and some of their steps were tested, but they never ran on GitHub. Try them on a test branch first.
- arxiv.org itself. The papers were read as the PDF files in arXiv's public storage bucket.
- The corrections of the last round. Tests cover the code that was corrected, but no reviewer has read the new text again. Each round found new errors in the corrections of the round before, so expect some here too.
- Code that calls a model or a hosted service was checked for syntax and imports, or run with a stand-in client. It was not run against the paid service.

### Verification evidence

- `pytest test_course_examples.py test_course_regressions.py 14-loop-engineering/test_examples.py`: 457 tests. With only `pytest`, `numpy` and `scipy` installed, two are skipped because they need `pandas` or `pydantic`, and all others pass. We ran them on Python 3.11, 3.12 and 3.13.
- All 97 tests in `test_course_regressions.py` fail on the November edition.
- 3,088 errors were planted in 184 published functions, one at a time (for example `<` for `<=`, or another number). The tests notice 2,571 of them. In the first run, before most of the tests were written, they noticed 859 of 2,018 in 125 functions. Some planted changes do not change any result, so no test can notice them.
- Known answers in the statistics tests come from a second method: brute force, `scipy`, `statsmodels`, published code or a calculation by hand.

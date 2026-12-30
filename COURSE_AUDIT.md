# Eval Engineering Course Audit

This file holds two audits. The [December 2026 audit](#december-2026-audit-finished-on-december-30) is at the end. The first part records the audit of August 24, 2026.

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

- [OpenAI model catalog](https://developers.openai.com/api/docs/models) and [GPT-5.6 guidance](https://developers.openai.com/api/docs/guides/latest-model?model=gpt-5.6)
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

## December 2026 audit (finished on December 30)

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

There were 436 findings: 354 defects, 69 stale facts and 13 broken references. 432 were corrected, 3 were rejected and 1 is open.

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
| 08 Case Studies | 30 | 30 | 0 | 0 | Correlated guardrail layers used the wrong bound |
| 09 LangChain Examples | 27 | 26 | 1 | 0 | An agent trial that was cut off is a failure in a product eval, a crash is unmeasured, and a forbidden action always fails the trial |
| 10 Advanced Topics | 24 | 24 | 0 | 0 | A rejected approval now blocks a deployment that had an older approval |
| 11 Frontier Model Training | 23 | 23 | 0 | 0 | The reward for code no longer gives full marks to a solution that skips tests |
| 12 Eval-Training Separation | 24 | 24 | 0 | 0 | A retired eval set can no longer be requested |
| 13 Advancing AI Research | 29 | 28 | 0 | 1 | The alignment-faking probe reports an interval over prompts and gives no result from fewer than six prompts |
| 14 Loop Engineering | 17 | 17 | 0 | 0 | The promotion gate no longer promotes when nothing was measured |
| 15 Opus 5 Eval Techniques | – | – | – | – | Reviewed separately while it was rewritten for Opus 5.6 and Sonnet 5.6 |
| 16 Frontier Architectures | 13 | 13 | 0 | 0 | Assessments carry their dates, and a null result no longer means "no effect" |

The open finding is an older Claude model id in the examples of Module 13. The model is still Active, and Anthropic will not retire it before February 17, 2027, so the code works.

Two findings were open until December 28, because the sources could not be opened:

- Module 08, the question which system card first assessed one threat tier (CB-2). The oldest card in which we found the term is the one for Claude Mythos Preview (April 7, 2026).
- Module 10, the status of one OpenAI model id. `gpt-5.5`, `gpt-5.4` and `gpt-5.4-mini` stand in the code of twelve modules. All three are active, and OpenAI's [deprecations page](https://developers.openai.com/api/docs/deprecations) announces no shutdown for them.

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
| 02 `ppi_rate` | It could crash with a judge that is almost always right. After that correction, the interval was too narrow if judge and human rarely disagreed: in four simulated cases it held the true rate in 78% to 94% of the runs, not in 95% | The variance is computed from the differences between human and judge labels, and with fewer than five disagreements the interval is made wider. In the same four cases it then holds the true rate in 99% to 100% of the runs |
| 01, 03, 11 code written by an agent | The new rule "a timeout is unmeasured" was also used for code that the agent wrote. An agent whose code hangs then lost no points. Module 05 had the same rule in November | The question of the eval decides. In a product eval, code that hangs is a failure |
| 03 coding-agent grader | It set the import path with a pytest option. From pytest 8.4 on, a plugin that the agent had left in its folder was then loaded, and it could report failed tests as passed | The grader writes its own `conftest.py`, and pytest finds no plugin in the agent's folder |
| 05 paired comparison | One NaN score gave "no detectable difference", even for a clear winner. November has the same error | A task without a score is counted as unpaired, and the answer is "incomplete" |
| 06 share of the cost | Traces without a verdict were left out, and the interval did not show it | The interval is wider: each one could be a yes or a no |
| 06 feedback pipeline | The published block did not import `json`, so it crashed. November has the same error. The new error handling hid the crash: each report was "unclassified", and none was checked for harm | The import is there. Each batch lists the reports that got no classification. A test checks the imports of every code block in the course |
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

If you copied code from an edition before December 2026, copy all of it again. Of the 226 functions and classes in the November edition, 223 kept their names, and 160 of these have other code now. So the name does not show the change. Examples are `FuzzyMatchEvaluator` (Module 02), `paired_difference` (Module 05), `EvalRunner` (Module 07) and `canonical_suffix_similarity` (Module 12).

Two general lessons. A correction is new code, so test it against the same failure that it is meant to prevent. And when you find an error, search for it in every other place before you close it.

### Check against the sources (December 28)

Until December 24, many sites could not be opened. On December 28, we could open the pages of OpenAI, METR and Epoch AI and the files of Anthropic's system cards. Four reviewers compared 468 statements of the course with these sources. 164 had a problem: 60 were imprecise, 47 out of date and 49 wrong, 7 were not in the cited source, and one link was broken. 141 were corrected at once, and the other 23 on December 29 (see the second check below). The errors that can change a decision:

| Where | What the course said | What the source says |
|---|---|---|
| 16 §16.6, ExploitGym incident | The agents looked for the answers. Nothing about runs that worked together | METR's report and OpenAI's web page of August 26, 2026: about 1,200 agents (METR's count) shared messages through a package cache. METR concludes that they mainly wanted to know how the grader works. OpenAI also names the search for solutions |
| 02, 03, 10, 11 and 12, OpenAI's graders | One grader serves OpenAI's hosted evals and its fine-tuning | OpenAI closed the first on November 30, 2026, and self-serve fine-tuning on December 15 |
| 08 (Case Study 11), 10, 11 and 13, risk terms | The Opus 5.5 card replaced the "ASL" label with new terms, and only the vocabulary changed. An earlier draft of this edition said so too | The new terms are older than this card, and the card does not say why the label is missing. Since version 3.0 of its [policy](https://www.anthropic.com/responsible-scaling-policy) (February 24, 2026), Anthropic uses "ASL" only for groups of safeguards, not for thresholds. The new terms (such as CB-1 and CB-2) are in every card that we counted from Mythos Preview (April 2026) to Fable 5.2 (November 2026). And the protections of Opus 5.5 did change |
| 08 and 12, benchmark names | Terminal-Bench 4.0 is FrontierBench v0.1 with a new name | The first has 66 tasks, the second 74. Their scores cannot be compared |
| 08 and 10, test awareness | The Opus 5.5 card does not say if awareness makes the model look better or worse | "Changes to improve realism generally improved Opus 5.5's observed behavior" |
| 08 and 10, METR | The Opus 5.5 card does not give METR's findings | Its section 2.3.6 prints METR's own summary |
| 08 (Case Study 8), GDPval-AA | Fable 5 scored 1932 and Opus 4.8 scored 1769, a gain of 163 points | 1769 is the score of GPT-5.5. Opus 4.8 scored 1890, so the gain was 42 points |
| 12 §12.5, saturated tests | One of Anthropic's cyber tests was saturated because the models got good | The test scores the safeguard classifiers. They catch every example in it, and this says nothing about the skill of the model |

General lesson: a statement about a document that you cannot open is a guess, even if an earlier edition states it. Say so in the text, and check it when the document can be opened.

We also read what these organizations and Anthropic published on evaluation in November and December, and added the points that change a decision. Six reviewers then read all module text that this check and these additions had changed (about 14,800 new words), with the sources at hand. They gave 184 findings: 4 serious, 89 moderate and 91 small. Two others divided these findings between them and tried to refute each one. They rejected 2. The other 182 are corrected. For 78 of these, they had confirmed the problem, but not the proposed text. The serious ones: Module 16 did not name two causes of the ExploitGym incident, answers that anybody can compute from public code and a grader that does not ask how they were found; Module 10 described Anthropic's policy as it was before February 2026; a list in Module 08 named 6 dropped benchmarks, but there are at least 13; and Module 13 gave $6,000 as the best result of a benchmark whose best average is $16,484. A second, smaller review read the corrected text again. A usage limit stopped two of its four reviewers before the end. It gave 39 more findings, 11 moderate and 28 small. All are corrected.

On the same day, we read the two documents with which Anthropic updated its Risk Report on December 10 (131 pages). Anthropic now says that it has crossed its threshold for automated AI R&D, so Modules 08, 10, 11 and 13 say it too. One result also showed an error in our own method. On cases from the training of other models, a new model hid problems less often than nine others. On cases from its own training, it was only in the middle. The course had the same problem: production failures of the old version went into the set on which the release gate compares two versions. We tested the gate of Module 07 with a version that is 5 points worse. On a random sample, it passes in 4% of the runs. With one such case in five, it passes in up to 98%, and more often when the two versions have different weak points (table in Module 06 §6.5). The course now keeps these cases apart (Modules 01, 02, 03, 06, 07, 08 and 10). November has the same error.

Four reviewers then read this last part and some corrections before it. They gave 98 findings: 4 serious, 40 moderate and 54 small. Some problems were reported by more than one of them. Others checked each finding against the sources. They confirmed 55, and for 43 they confirmed the problem, but not the proposed text. All of them are corrected. The four serious ones are one error, and it was our own. The new rule said that known failures of the old version do not count. Read literally, it also removes the failures from a random sample. In our simulation, an equally good new version then passed in only 24% to 55% of the runs, instead of 91% to 94%. The review also found that two of the 164 statements above had not been fully corrected. More were found the next day.

### Second check against the sources (December 29)

The first check had gaps. We know of four.

**The corrections themselves.** On December 28, this file said that all 164 statements were corrected. That was wrong. Four readers compared each of them with its source again, together with every other place where the course says the same. 23 were not fully right. 20 were corrected only in part, often because a second copy stood in another module. 3 had a new error.

**The older papers.** This file also said that the papers had been read. That was true for the 39 papers that this edition had added. Of the 62 older ones, 52 had not been opened. Five readers compared 372 statements with the text of these 62 papers. 249 were right. 120 were not: 77 were imprecise, 21 wrong, 20 not in the paper and 2 out of date. 3 could not be decided.

**Statements without a link.** The first check followed the links. 364 other passages name a model, an organization, a number or a date, but have no link of their own. Readers compared all of them. The passages hold 750 statements about an outside source. 601 were right. 89 were not: 47 were imprecise, 22 wrong, 12 out of date and 8 not in the source. 4 could not be decided. For the other 56, we could not open the source.

**Links to other pages.** The first check covered only OpenAI, METR, Epoch AI and the Claude system cards. Ten posts by Anthropic that the course cites were not in it. We compared them on December 29. The passages about nine of them fit. Those about the tenth, Anthropic's guide to agent evals, needed corrections in Modules 02, 03, 08 and 14 and in the README. 196 other passages of the November edition link to documentation, tools, benchmarks and news. In the first audit, one reviewer per module read them, but nobody compared each one with its source. We did that on December 30, together with two more passages that also cite one of the ten posts. 216 statements could be compared with a saved source. 185 were right. 30 were not: 15 were imprecise, 8 out of date, 6 wrong and 1 not in the source. 1 could not be decided. For 72 others, we could not open the source.

The errors that can change a decision:

| Where | What the course said | What the source says |
|---|---|---|
| 13 §13.3, alignment faking | Test if the model still refuses when it thinks that no one is watching. The code of the test named no training goal | Claude 3 Opus refused more when it expected no training, 97% against 86%. Without a training goal that conflicts with its preferences, the difference was 1.2 points. So our test would probably have found nothing |
| 12 §12.2, clean training data | Anthropic does not publish how it removes test items from its training data | It does, in section 2.2 of the Opus 4.5 card. The card also says that rephrased AIME questions stayed in the data |
| 12 §12.3, SWE-bench Pro | 89.9 (Anthropic) and 61.50 (Scale) cannot be compared, because they come from different splits | The card names no split. For an earlier model, Anthropic gave 731 problems, the size of the public set. So the split is probably the same. The two numbers still cannot be compared: the models differ, and the card names no scaffold |
| 12 §12.4, old and new contests | Models score much lower on MathArena's unpublished problems | MathArena has no unpublished set. It tests a model on a contest as soon as the contest is published. On the older AIME 2024, many models scored 10% to 20% above the expected level |
| 11 §11.8b, DeepSeek | The technical reports of DeepSeek and Qwen have no section on safety evaluations | The current version of DeepSeek's R1 paper has one (Supplementary D.3). For Qwen, we could not check it |
| 11 §11.6, classifiers | They have a low rate of false positives and defend against universal jailbreaks | Anthropic gives numbers. In its 2025 test, the success rate of the attacks fell from 86% to 4.4%, and the classifiers cost 23.7% more compute |
| 11 §11.4, AI feedback | It is comparable to human feedback on most tasks | That is one study with three tasks. In a second one, almost all of the gain came from a weak teacher in the step before |
| 15 §15.3, effort | On CursorBench 4.0, the effort settings of Opus 5.5 are 5.3 points apart | That is only the difference between `max` and `medium`. With `low`, it is about 14 points |
| 16 §16.5, two indices | Both are independent of OpenAI | Epoch AI's index contains FrontierMath. OpenAI helped to pay for this benchmark, and has most of its problems and solutions. Other labs do not have them |

**A last look.** Eight reviewers then read the 237 passages that this second check had changed in the modules and the tests, 7,528 new words. They gave 57 findings: 14 moderate and 43 small. 54 were right, and we corrected them. We rejected 3. Two of these said that Anthropic does not call its older models "legacy", but the page of each older model does. One was about a file that is not in the repository.

On December 30, two more reviewers read everything that had changed after that: 117 passages with 2,373 new words. They gave five findings, one moderate and four small. All five were right, and we corrected them. The moderate one was about our rule for the proxy in front of the model API (Module 16 §16.6). The proxy did not look inside the messages. So an agent could still have reached another server with an image by URL.

General lesson: check a correction like a new claim, and search for every copy of the old sentence. And do not write "all" before you have counted.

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
| 02 §2.7.4 "I don't know" as an answer | Choose between a version that guesses more and one that declines more |
| 02 §2.7.5 testing the simulated user | Trust or limit a result from simulated users |
| 02 §2.7.5 testing a team of agents | Decide if a rule for the team still holds when one agent is silent or new |
| 05 §5.6c.6 noise budget | Buy more tasks, more runs or more judge calls |
| 06 §6.2.2 silence of the user | Decide which sessions may become a positive label |
| 06 §6.5 old failures as a test set | Decide what a good score on known failures may prove |
| 06 §6.6b share of spend | Decide which kind of work to make cheaper |
| 06 §6.6d replay | Test a new version on real requests before release |
| 07 §7.3.4 retirement of the judge's model | Change the judge while both models still answer |
| 07 §7.4.2b and §7.7b | Release, block or collect more evidence |
| 07 §7.7b test of a skill, a plugin or an MCP server | Ship the add-on, repair it or remove it |
| 08 Case Study 12 | Decide what a data-engineering agent may do alone |
| 10 §10.3 paired safety eval | Tighten or loosen a safeguard |
| 10 §10.9 and §10.12 | Decide how much weight a clean result deserves |
| 10 §10.12 step 5, test of the whole pipeline | Repair the stage that loses the most attacks: the monitor, the report or the reader |
| 11 §11.5 constitution versions | Update the expected answers of an adherence eval |
| 11 §11.9 a model that was trained to know less about a topic | Decide which topics get their own score, and check the judge on them |
| 12 §12.3 trend over many benchmarks | Act on "we improve twice as fast", or check the method first |
| 12 §12.3c benchmark audit | Use a public benchmark, repair it or drop it |
| 12 §12.8 an eval that chose the fix | Decide which cases may still measure a change |
| 13 §13.8 polls about speed | Decide which numbers about "faster with AI" may enter a plan |
| 14 §14.5 team scaling | Add agents or keep the team small |
| 14 §14.5 remaining budget | Show it to the agent or not, and compare only runs with the same setting |
| 14 §14.7 cause of one bad run | Decide whether a change really repairs the failure |
| 15 §15.4 which model answered | Decide whether a score belongs to the model that you asked for, or to the whole routed system |
| 15 §15.7 memory tests | Keep, repair or remove an agent's memory |
| 16 §16.6 ordinary web benchmarks | Decide which systems an agent under test may reach |

### What was not checked

- The newest Claude system cards as a whole (Sonnet 5.5, Haiku 5.5, Fable 5.2, Opus 5.6 and Sonnet 5.6). We read the parts that the course cites, and searched the rest.
- Sites that could not be opened. Among them are Hugging Face, LangChain, Langfuse, Google, Artificial Analysis, Scale and Terminal-Bench. Facts that rest on them date from November 11, 2026 or earlier.
- PDF files on cdn.openai.com, such as the papers on GDPval and HealthBench and OpenAI's full report on the ExploitGym incident. The numbers from the first two were read for earlier editions. For the incident, we used OpenAI's web page and METR's report.
- The five GitHub workflows (four in Module 07, one in Module 08). They were read, and some of their steps were tested, but they never ran on GitHub. Try them on a test branch first.
- arxiv.org itself. The papers were read as the PDF files in arXiv's public storage bucket.
- 128 statements whose source we could not open: 56 that name a source but have no link, and 72 with a link.
- The corrections that came out of the last review, on December 30. They are few and short, but no reviewer has read them.
- Code that calls a model or a hosted service was checked for syntax and imports, or run with a stand-in client. It was not run against the paid service.

### Verification evidence

- `pytest test_course_examples.py test_course_regressions.py 14-loop-engineering/test_examples.py`: 472 tests. With only `pytest`, `numpy` and `scipy` installed, two are skipped because they need `pandas` or `pydantic`, and all others pass. We ran them on Python 3.11, 3.12 and 3.13.
- All 97 tests in `test_course_regressions.py` fail on the November edition.
- 3,117 errors were planted in 186 published functions, one at a time (for example `<` for `<=`, or another number). The tests notice 2,600 of them. In the first run, before most of the tests were written, they noticed 859 of 2,018 in 125 functions. Some planted changes do not change any result, so no test can notice them.
- Known answers in the statistics tests come from a second method: brute force, `scipy`, `statsmodels`, published code or a calculation by hand.

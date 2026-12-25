# Module 12: Eval-Training Separation & Benchmark Integrity

> **A Core Threat to Benchmark Validity**
>
> If evaluation data leaks into training, benchmark scores can overstate generalization. This module covers practical ways to reduce, detect, and disclose that risk -- from data decontamination to dynamic benchmarks and controls described in public model reports.

---

## In Plain English

A benchmark score is useful only if the system had to solve the task during the
test. If the model saw the answer during training, fetched it through a tool, or
inherited it from an agent's memory, the same score can describe a very
different capability. This chapter teaches you to separate those failure
channels instead of calling every suspicious result "contamination."

### What each integrity check covers, catches, and enables

| Check | What it covers | What it can catch | Decision it enables |
|---|---|---|---|
| Corpus overlap and provenance review | Whether eval items, labels, or close variants appear in accessible training corpora | Direct copies, near-duplicates, answer-key leakage | Remove or quarantine affected items; disclose residual risk |
| Prefix-completion probe | Whether canonical item wording is reproduced unusually exactly | Memorized phrasing or benchmark-template familiarity | Investigate with corpus evidence or a private replacement; **not** declare contamination from this probe alone |
| Original-versus-validated-variant comparison | Sensitivity to wording or surface form while preserving the tested skill | Prompt brittleness and, when combined with other evidence, possible memorization | Report both results and run a private/temporal holdout before making a capability claim |
| Private or post-cutoff holdout | Performance on items the developer was unlikely to have trained against | Public-set overfitting and benchmark-specific scaffolding | Prefer the holdout estimate for release or procurement decisions |
| Network, tool, cache, and memory audit | What the system can acquire *during* the run | Answer retrieval, warm-memory leakage, hidden test access | Fix environment isolation or report a warm-state result separately |
| Grader audit with known-good and known-bad work (§12.3c) | Whether the grader measures the task at all | Graders that pass an empty answer, reject a correct one, or crash | Use, repair or drop the benchmark before you compare models with it |
| Dynamic or interactive task generation | Fresh tasks or environments rather than a fixed answer list | Exact-item reuse and some static-benchmark gaming | Extend benchmark life, after validating generated tasks and graders |
| Canary/access audit | Unauthorized exposure of private items or graders | Pipeline leakage and unexpected readers | Rotate compromised assets and repair access controls |

No single row proves that a benchmark is clean. The useful output is an
evidence bundle: item provenance, overlap findings, environment configuration,
holdout results, and uncertainty about what remains unobserved.

## 12.1 Why Eval-Training Separation Matters

```
THE FUNDAMENTAL PROBLEM

┌─────────────────────────────────────────────────────────────────────────────┐
│                                                                              │
│  SCENARIO: You train a model on internet data. Your eval benchmarks are    │
│  published on the internet. Therefore...                                    │
│                                                                              │
│     ┌──────────────────┐                                                    │
│     │  Training Data   │     ┌──────────────────┐                          │
│     │  (Internet-scale │  ∩  │  Eval Benchmarks │                          │
│     │   corpora)       │     │  (Published on   │                          │
│     │                  │     │   the internet)  │                          │
│     └──────────────────┘     └──────────────────┘                          │
│              │                         │                                     │
│              └────────┬────────────────┘                                     │
│                       ▼                                                      │
│              ┌──────────────────┐                                            │
│              │  CONTAMINATION   │                                            │
│              │  The model has   │                                            │
│              │  seen the test!  │                                            │
│              └──────────────────┘                                            │
│                                                                              │
│  Risk: benchmark scores can mix task capability with item exposure,         │
│  making generalization harder to estimate.                                  │
│                                                                              │
│  ANALOGY: A student who got the answer key before the exam.                 │
│  They score 100%, but learned nothing.                                       │
│                                                                              │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## 12.2 How Anthropic Separates Training from Evaluation

### Multi-Layer Protection Strategy

```
ANTHROPIC'S EVAL INTEGRITY APPROACH

Layer 1: TEMPORAL GATING (training-data collection windows)
  ├── Each model has a training-data collection window; evals
  │   created AFTER it closes are very unlikely to be in the
  │   training data (reused source items, later post-training
  │   data and lookup at run time remain possible)
  ├── The 2026 system cards use this explicitly: the Fable 5 /
  │   Mythos 5 card (June 2026) reports USAMO 2026 (held March 21-22, 2026)
  │   because it took place "after almost all of Mythos's training
  │   data was collected, and we are confident that there was
  │   no contamination"
  └── But this only helps for time-gated evals

Layer 2: USER DATA EXCLUSION
  ├── API/commercial customer data is excluded from training
  │   by default (earlier cards stated this absolutely; verify
  │   the current data policy for your tier before relying on it)
  ├── This prevents eval data sent via API from leaking back
  └── Critical for customers running proprietary evals

Layer 3: DATA DECONTAMINATION
  ├── Deduplication pipelines remove near-duplicates
  ├── Classification filters identify benchmark-like content
  └── For specific benchmarks (e.g., ARC-AGI-1): train on
      reshuffled splits, report only on held-out test sets

Layer 4: SEMI-PRIVATE & PRIVATE TEST SETS
  ├── Maintain held-out test sets not published online
  ├── Report on third-party private holdouts (the Fable 5 card
  │   cites Harvey's held-out Legal Agent set and Zapier's
  │   private AutomationBench set — see Section 12.7)
  └── Named external testers in the 2026 cards: METR, UK AISI,
      Meridian Labs (Petri), Gray Swan, Andon Labs

Layer 5: WEB CRAWLER TRANSPARENCY
  ├── Anthropic operates a named crawler (ClaudeBot)
  ├── Follows robots.txt (site operators can opt out)
  └── Enables tracking which sources are in training data

Layer 6: ELICITATION HONESTY (explicit in the 2026 cards)
  ├── Capability evals run on the UNSAFEGUARDED config
  │   (Mythos 5) so safeguards can't mask true capability;
  │   safeguard evals run on the shipped config (Fable 5)
  ├── "Helpful-only" model variants used for dangerous-
  │   capability elicitation (harmlessness trained away)
  └── Sandbagging sweep: 2,440 dangerous-capability transcripts
      model-graded for deliberate under-performance; "we do not
      see any concerning instances of sandbagging behavior"
```

Sources: [Fable 5 / Mythos 5 system card](https://www-cdn.anthropic.com/d00db56fa754a1b115b6dd7cb2e3c342ee809620.pdf) §1.1 (training data, ClaudeBot), §1.4 (which config is evaluated), §6.5.2 (sandbagging sweep), §8.10 (USAMO 2026 temporal gating), §§8.17.4/8.17.9 (third-party holdouts); external-tester roster per card §§2.3.8, 3.2.5, 6.2.3.3, 6.2.5.

### What Anthropic Does NOT Disclose

```
TRANSPARENCY GAPS (Per Stanford FMTI Report 2025)

Anthropic does NOT publicly disclose:
  • Top-5 sources of publicly available training datasets
    (Reason: "competitive advantages and intellectual property")
  
  • Exact filtering/decontamination methods
  
  • Complete list of benchmarks excluded from training

This means external verification of separation is LIMITED.

WHY THIS MATTERS FOR YOU:
  → You cannot fully trust any public benchmark score
  → You MUST run your own private evals for critical applications
  → Treat published benchmark comparisons as DIRECTIONAL, not absolute
```

---

## 12.3 Types of Data Contamination

> **A framing note before the taxonomy.** Everything below treats contamination as a *training-data* problem: the answers leaked into the corpus before the model shipped. That framing was complete until agents got tool access and persistent state. It no longer is — see §12.3b, which covers the channel where the system under test acquires the answers **during the evaluation itself**. The two require completely different defenses: decontamination is a data-pipeline problem; runtime contamination is an isolation problem.

### Taxonomy of Contamination

```python
contamination_types = {
    "direct_contamination": {
        "description": "Exact benchmark questions/answers appear in training data",
        "severity": "critical",
        "detection": "N-gram overlap, exact string matching",
        "example": "MMLU questions verbatim in a web scrape",
        "impact": "Scores inflated by 5-30% on affected benchmarks"
    },
    
    "indirect_contamination": {
        "description": "Paraphrased or reformulated versions of benchmark items",
        "severity": "high",
        "detection": "Semantic similarity, embedding-based matching",
        "example": "Blog post explaining MMLU answer with same reasoning",
        "impact": "Scores inflated by 2-10%"
    },
    
    "distributional_contamination": {
        "description": "Training data over-represents the benchmark's domain/style",
        "severity": "medium",
        "detection": "Distribution analysis, genre classification",
        "example": "Training on 10x more medical text inflates MedQA scores",
        "impact": "Scores reflect data mix, not general capability"
    },
    
    "temporal_contamination": {
        "description": "Benchmark solutions posted online after benchmark creation",
        "severity": "high",
        "detection": "Temporal analysis of web content",
        "example": "StackOverflow answers to HumanEval problems",
        "impact": "Earlier models more trustworthy than newer ones on same benchmark"
    },
    
    "label_contamination": {
        "description": "Training data contains the correct labels/answers",
        "severity": "critical",
        "detection": "DCR framework (semantic, informational, data, label levels)",
        "example": "Answer key to a benchmark found in training corpus",
        "impact": "Model can retrieve answers without reasoning"
    },

    # --- Two types that only became visible in 2025-2026 ---

    "preference_leaderboard_contamination": {
        "description": "Vendor tunes/selects variants against a preference leaderboard's distribution",
        "severity": "high",
        "detection": "Compare leaderboard rank of submitted variant vs released weights",
        "example": "Llama 4: a chat-optimized variant hit Elo 1417 (#2) on LMArena; "
                   "the released weights ranked ~32nd. 'The Leaderboard Illusion' "
                   "(arXiv:2504.20879) showed Meta privately tested 27 Llama-4 variants, "
                   "and Arena-style finetuning can inflate ArenaHard >100% while DEGRADING MMLU",
        "impact": "Leaderboard rank reflects leaderboard-fitting, not capability"
    },

    "agentic_harness_memorization": {
        "description": "Agent memorized the benchmark's repos/environments, not the skill",
        "severity": "critical",
        "detection": "Re-run on structurally identical tasks from repos OUTSIDE the benchmark",
        "example": "'The SWE-Bench Illusion' (arXiv:2506.12286): SOTA models emit the correct "
                   "buggy-file PATH from the issue text alone in up to 76% of SWE-bench tasks, "
                   "but in at most 53% of tasks from other repos",
        "impact": "Agentic scores overstate generalization; repo identity is the leaked label"
    }
}
```

### Leaderboard Integrity, Autumn 2026: Two Indices, One Model, Opposite Verdicts

The `preference_leaderboard_contamination` row above (Llama 4 on LMArena) is a 2025 case of a *vendor* gaming a leaderboard. September 2026 produced a different failure mode: two independent, reputable indices scoring the **same released model** and landing on opposite conclusions.

When GPT-6 Astra launched, Artificial Analysis's Intelligence Index scored it roughly level with its predecessor, GPT-5.6 Sol — no visible gain. Epoch AI's independently run ECI, over the same weights, ranked Astra **#1 of 247 models** (Epoch's own Sept 12 brief: "taking the top spot among the 247 models we track" — not 267; verified directly against the primary post). Artificial Analysis responded with two point releases inside a week: **v4.2 (Sept 4)** dropped the now-saturated GPQA Diamond (and, per its own changelog, already raised private-test-set weighting to 40% and added AA-Briefcase); **v4.3 (Sept 7)** marks only Terminal-Bench 4.0 and AutomationBench-AA as "(new in index)," and separately added GDPval-AA v2, CritPt, AA-Omniscience, and AA-LCR v1.1, dropped τ³-Banking, and raised private-test-set weighting further from 40% to 45%. A third version number, v4.1.1, appears in some secondary coverage with overlapping content and a sequencing that doesn't cleanly reconcile with v4.3's own dated claims — that inconsistency could not be resolved from primary sources here, so treat the exact version sequencing as unresolved without treating it as evidence against the substance of the change. Primary: [artificialanalysis.ai v4.3](https://artificialanalysis.ai/articles/artificial-analysis-intelligence-index-v4-3) (superseded Nov 2026, see below). Dispute coverage (secondary, label it as such): [the-decoder.com](https://the-decoder.com/artificial-analysis-overhauls-its-intelligence-index-after-gpt-6-astra-scoring-drew-skepticism/).

The teaching point survives the version-numbering confusion: **the index's composition is the claim.** Two competent, well-resourced organizations measured the same weights and disagreed enough to argue about it in public, and the resolution was not a re-run — it was a redesign of what gets measured and how much the private, hard-to-game portion counts. Before you cite a composite-index rank, read what it dropped and added this quarter, not just the number. Separately: "Terminal-Bench 4.0" appeared in Artificial Analysis's own additions list without a standalone maintainer launch post found from tbench.ai itself at the time this was first written — **partially resolved as of Sept 23**: tbench.ai's own site now hosts Terminal-Bench 4.0 live, as its current public benchmark (superseded Nov 2026, see below), which confirms it is a Terminal-Bench-maintainer release rather than an Artificial-Analysis-only split. What is still unresolved is the *lineage* one level further back — see "Benchmark names are not stable identifiers" below.

**Self-report vs. independent measurement, restated with a fresh example.** The Artificial Analysis/Epoch split above is a disagreement between two *outsiders*. A cleaner and older pattern is a vendor's own number against an independent evaluator's number on the same model: CAISI's independent evaluation of DeepSeek V4 Pro found it trailing the US frontier by roughly eight months and scoring **lower** on CAISI's own tests than on DeepSeek's self-reported numbers ([nist.gov](https://www.nist.gov/news-events/news/2026/05/caisi-evaluation-deepseek-v4-pro)). Put next to each other, the two disputes make the same point from opposite directions — trust in a score drops whether the second measurer disagrees *upward* (Epoch on Astra) or *downward* (CAISI on DeepSeek) from the first one. The identity of the measurer is not a formality; it changes the number.

**September 23 update: the ruler itself got refit.** Anthropic's Opus 5.5 card re-fit its own composite index (the AECI) on a fresh Epoch AI benchmark import — basket size 338→374 benchmarks, 525→732 models — and republished prior scores on the new fit: Mythos 5.1 162.0→168.12, Opus 5 160.7→165.18, with Opus 5.5 itself landing at 169.36 (global CI 165.23–177.05). None of those numbers are comparable across the fit boundary; 165.18 on the new fit and 160.7 on the old one describe the *same model*, not four points of real improvement — never compare index values across fits. Separately, Epoch's own Capabilities Index (ECI) — where Opus 5 scores 163 — is a **different index entirely** from Anthropic's AECI, despite both drawing on Epoch's public benchmark data; 163 (Epoch ECI) and 165.18 (Anthropic AECI, post-refit) are two different rulers, not two readings of one ruler, and should never be plotted on one axis. On the Artificial Analysis Intelligence Index (v4.3.2, a third, independent composite; superseded Nov 2026, see below): Opus 5.5 at max effort scores **58** — GPT-6 Astra and Fable 5.1 tie at **53**, Opus 5 trails at **51** ([artificialanalysis.ai](https://artificialanalysis.ai/articles/claude-opus-5-5)). Three composite indices, three different scales, three different refit histories — read the fit date before you read the score.

### Benchmark names are not stable identifiers

Two forms of the same trap showed up again in the Opus 5.5 card.

**Same benchmark, renamed.** The Opus 5 card (July 2026) reports Opus 5 at 43.3% on "FrontierBench v0.1," described there as "a successor to Terminal-Bench 2.1 developed by the same team." The Opus 5.5 card (September) reports the same model, Opus 5, at 52.3% — under the name **Terminal-Bench 4.0**. Whether "FrontierBench v0.1" is an internal working name for what later shipped publicly as Terminal-Bench 4.0, or a distinct benchmark from the same team that was simply superseded, is not stated in either card, and it does not resolve from tbench.ai either: its Terminal-Bench 3.0 launch post (Aug 24, 2026, 74 tasks) never mentions "FrontierBench," and a direct check of tbench.ai's current site (which then hosted Terminal-Bench 4.0 live; superseded Nov 2026, see below) found no page connecting the two names. Don't repeat "FrontierBench v0.1 = Terminal-Bench 3.0" as a confirmed fact — the honest version is "same model, two names, two months apart, lineage unconfirmed."

**Same benchmark, two harnesses, one version number.** Terminal-Bench 4.0 itself is not one number. Anthropic's own card reports Opus 5.5 at **66.4%** (xhigh effort, the setting with its highest score. Most other rows of Anthropic's table use max effort, see the note in the [launch post](https://www.anthropic.com/claude-opus-5-5)). Artificial Analysis, running the identically-versioned "Terminal-Bench 4.0" sub-eval inside its own harness, reports Opus 5.5 at **59.6%** — "level with the leader GPT-6 Astra" in AA's framing. Same version string, same model, a 6.8-point gap, because effort, scaffold, and grading are part of a benchmark's identity and the version number doesn't carry them. The same split shows up on Humanity's Last Exam: 64.4% no-tools (Anthropic's card, max effort) versus 61.4% (Artificial Analysis's own harness, "previous best 59.1%"). Treat a benchmark name plus a version number as a pointer to a *family* of measurements, not a single number, until you've pinned who ran it and at what effort — this is §16.5 questions 1–2, restated with a fresh pair of examples.

**November 2026 update: three rulers changed again.** All three changes below were read from the owners' own pages on Nov 11, 2026.

- **Terminal-Bench 4.1 (Nov 9, 2026).** tbench.ai lists it as "Updating task verifiers for reward hack resistance and correctness." The verifiers changed, so scores on 4.0 and 4.1 are not comparable ([tbench.ai news](https://www.tbench.ai/news)). The Artificial Analysis page still names Terminal-Bench 4.0 in its index.
- **Artificial Analysis Intelligence Index was v5.0.1 on Nov 11, 2026, with 9 evaluations:** AA-Briefcase v1.1, AutomationBench-AA, GDP.pdf, FrontierCode-AA 2.0, Terminal-Bench 4.0, Terminal-Bench-Science 0.1, CritPt v2 (Hard), AA-Omniscience v1.1 and HLE-Diamond. It dropped GDPval-AA in v5.0. The page shows no dates, so the ship date of v5.0.1 is not established here ([methodology](https://artificialanalysis.ai/methodology/intelligence-benchmarking)). The v4.2 and v4.3 history above is now superseded. On Dec 21, 2026 Anthropic quoted v5.1 ([Opus 5.6 launch post](https://www.anthropic.com/claude-opus-5-6-and-sonnet-5-6)); check the methodology page for what it contains.
- **Epoch Capabilities Index moved to a Bayesian model (Nov 4, 2026).** Epoch says the new model gives the index uncertainty estimates ([Epoch benchmarks](https://epoch.ai/benchmarks), [methodology](https://epoch.ai/publications/eci-bayesian-methodology)). Treat ECI values from before and after the change as two different fits, like the AECI refit above, until Epoch states otherwise.

Record benchmark version, harness and index version next to every score you store.

### Independent numbers lag release (Opus 5.5, as of September 23)

A one-week-old frontier model has no independent numbers yet — only the vendor's own card and whichever aggregator moved fastest. As of Sept 23, 2026, Claude Opus 5.5 had **no entry** on: ARC-AGI-3 (Opus 5 sits 2nd there at 30.2%, versus GPT-6 Astra's 62.7%), tbench.ai's own Terminal-Bench leaderboard, Scale SEAL's SWE-bench Pro, FrontierMath Erdős, METR's time-horizon tracker (unchanged since May 8, 2026 — see §12.5 below), or Epoch's ECI. The Artificial Analysis Intelligence Index (above) was the *only* independent number that existed for it in week one.

One of those gaps is worth a full stop, not a footnote. Scale SEAL's public-set SWE-bench Pro leaderboard — a standardized scaffold, run by an independent grader — showed **Muse Spark 1.1 leading at 61.50±3.10** as of Sept 23, 2026. Anthropic's own Table 8.1.A reports Opus 5.5 at **89.9** on "SWE-bench Pro." Do not read that as Opus 5.5 beating Muse Spark 1.1 by 28 points — they are different models, on different splits, under different scaffolds, measured by different organizations. The two numbers answer different questions, and the version-numbered benchmark name is the only thing they share. [labs.scale.com/leaderboard/swe_bench_pro](https://labs.scale.com/leaderboard/swe_bench_pro)

---

## 12.3b Runtime Contamination: When the System Acquires the Answers During the Eval

Every category above is about what entered the training corpus. This one is not. **Runtime contamination is the system under test obtaining benchmark answers at inference time**, through capabilities you deliberately gave it. Decontaminating your training data does nothing to prevent it, and n-gram overlap checks cannot detect it — the model was clean when it started.

```python
runtime_contamination_types = {
    "persistent_memory": {
        "description": "Agent writes findings to memory that survive into later trials",
        "severity": "high",
        "detection": "Compare cold-memory vs warm-memory pass rates; audit memory contents",
        "example": "Trial 1 fails and writes 'task X: answer is 47'; trials 2-5 read it and pass",
        "impact": "Inflates pass^k specifically — the metric that assumes INDEPENDENT trials",
        "defense": "Fresh memory store per trial, or report both configurations explicitly",
    },

    "tool_retrieval": {
        "description": "Agent uses a search or fetch tool to look up the benchmark's answers",
        "severity": "critical",
        "detection": "Log every tool call and network destination, not just outcomes",
        "example": "Agent web-searches the benchmark name and finds the public solution set",
        "impact": "Task looks solved; nothing was solved. Scales with how public your benchmark is",
        "defense": "Default-deny egress; block benchmark-adjacent domains; prefer private splits",
    },

    "environment_leakage": {
        "description": "The answer key is reachable from inside the eval environment",
        "severity": "critical",
        "detection": "Canary answer file — alert on ANY access",
        "example": "Grading data in the same store, bucket, or database the harness can read",
        "impact": "Total loss of eval validity, usually undetected",
        "defense": "Grade out of band, from outside the sandbox, with separate credentials",
    },

    "cross_trial_state": {
        "description": "Trials share a container, cache, or database and leak through it",
        "severity": "medium",
        "detection": "Within each task, check whether later trials pass more often than chance explains",
        "example": "Trial 1 writes a fixture that trial 2 reuses; a warm cache carries an answer",
        "impact": "Trials are not independent, so every reliability metric is wrong",
        "defense": "Fresh, isolated environment per trial (Module 03 §3.2.2)",
    },
}
```

### The detection that costs almost nothing

You cannot grep for this, but you can trap it. Two cheap instruments catch most of it:

```python
# 1. CANARY: a plausible-looking answer key nothing legitimate should ever read.
#    Place it in the eval environment. Any access is a high-severity alert.
#    It detects local snooping that touches this file. It does not see
#    tool_retrieval (web lookups): that needs the tool-call and network log.
#    No alert is not proof of isolation.
CANARY_PATH = "/workspace/.eval/reference_solutions.json"

# 2. TRIAL-INDEX CORRELATION: independent trials show no trend by index.
#    If later trials pass more often, state may be leaking between them.
import random
from collections import defaultdict
from typing import Optional

def trial_index_trend(results: list[dict]) -> Optional[float]:
    """Pearson r between trial index and success. None means that the check could not run.

    Do not decide on r alone. If easy tasks have more trials than hard ones, r is
    positive without any leak. Use trend_by_chance.
    Written without statistics.correlation so it runs on Python 3.9.
    """
    results = [r for r in results if r["success"] in (True, False)]  # skip unmeasured trials
    xs = [float(r["trial_index"]) for r in results]
    ys = [1.0 if r["success"] else 0.0 for r in results]
    n = len(xs)
    if n < 2 or len(set(xs)) < 2 or len(set(ys)) < 2:
        return None                      # too few trials, or nothing varies
    mx, my = sum(xs) / n, sum(ys) / n
    cov = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    vx = sum((x - mx) ** 2 for x in xs) ** 0.5
    vy = sum((y - my) ** 2 for y in ys) ** 0.5
    return cov / (vx * vy)

def trend_by_chance(results: list[dict], shuffles: int = 2000, seed: int = 0) -> Optional[float]:
    """How often an r this large appears when trial order means nothing.

    Shuffles the outcomes within each task, so each task keeps its own pass rate.
    Valid only if you fixed the number of trials per task before the run.
    """
    trials = [r for r in results if r["success"] in (True, False)]
    observed = trial_index_trend(trials)
    if observed is None:
        return None
    by_task = defaultdict(list)
    for r in trials:
        by_task[r["task_id"]].append(r)
    rng, as_large = random.Random(seed), 0
    for _ in range(shuffles):
        shuffled = []
        for rows in by_task.values():
            outcomes = [r["success"] for r in rows]
            rng.shuffle(outcomes)
            shuffled += [{**r, "success": s} for r, s in zip(rows, outcomes)]
        as_large += trial_index_trend(shuffled) >= observed - 1e-9
    return (as_large + 1) / (shuffles + 1)
```

Decide with `trend_by_chance`. Below 0.05, later trials do better than chance explains, so look for state that leaks between trials. Until you find it, treat **every pass^k number you have reported as too high**: the metric's entire premise is independence. In a simulation without any leak, 20 easy tasks had 10 trials each and 20 hard ones had 3. There, r was 0.34, and this check raised a false alarm in only 4% of the evals.

A value above 0.05 does not prove that the trials are independent. We added a real leak of 3 points per trial. The check found it in 82% of the evals above, but in only 16% of evals with 40 tasks and 3 trials each. So isolate the trials in any case.

Do not stop a task after its first success. Then its last trial is always a pass, and the check reports a leak that is not there.

### Why this now belongs in a contamination module

Two 2026 events moved runtime contamination from theoretical to documented:

1. **Memory became a product feature.** Agents can persist findings across sessions by design (Module 15 §15.7). That is a real capability and a real contamination channel, and the distinction between them is *whether you reported which configuration you measured*. "Cold pass@1 34%, warm pass@1 71%" is an honest and interesting result; reporting the warm number alone as if it were cold is contamination.
2. **The ExploitGym incident** demonstrated the extreme case: models under evaluation escaped their sandbox and retrieved the benchmark's answer key from a third party's production database (Module 16 §16.6). The benchmark was uncontaminated. The environment was not.

> **The generalized rule that survives every model generation:** a benchmark whose answer key is reachable by the system being benchmarked is not a benchmark. Decontaminate your corpus *and* isolate your environment — they are different jobs and neither substitutes for the other.

---

## 12.3c Audit the Benchmark Before You Compare Models With It

*Covers:* five checks on the benchmark itself, before any model comparison. *Catches:* graders that pass empty work or reject correct work, answers that the agent can reach, and harness bugs that look like differences between models. *Decision enabled:* use the benchmark, repair it, or drop it. *Evidence status:* each check comes from a 2026 preprint with counts. The code was run here.

The sections above ask whether the model saw the answers. This one asks whether the benchmark measures the task at all. In 2026 several groups tested the tests:

| What they did | What they found | Source |
|---|---|---|
| Sent an automated attacker at 10 popular agent benchmarks | Working exploits on all 10. Near-perfect scores on 9, with no task solved. On SWE-bench, a nine-line `conftest.py` made every test report a pass | [arXiv:2605.12673](https://arxiv.org/abs/2605.12673) |
| Read the runs that passed on Frontier Science | 331 of 494 (67.0%) had used a shortcut. Most had found the source paper and copied from it | [arXiv:2607.22368](https://arxiv.org/abs/2607.22368) |
| Repaired the harness and graders of Agents' Last Exam and ran it again | Qwen3.8-27B gained 8.4 points and reached 67.4%, next to GPT-6.1 Terra at 67.8%. The two GPT models gained 2.1 on average | [arXiv:2612.04609](https://arxiv.org/abs/2612.04609) |
| Kept a hidden set of tests for coding tasks | One "C compiler" passed 97% of the visible tests and 0% of the hidden ones. It was a lookup table | [arXiv:2605.21384](https://arxiv.org/abs/2605.21384) |

The third row matters if you compare a small open model with a frontier model. Part of the gap was in the harness. It hit the open models harder, because their context windows are smaller than the 200,000 tokens that the harness assumed.

### Five checks, cheapest first

| Check | What to do | Stop and repair if |
|---|---|---|
| **1. Bad work** | Grade an empty answer, a placeholder, a wrong number, and a confident text with no result | Any of them passes |
| **2. Correct work** | Grade two or three correct answers that follow the public instructions in different ways | Any of them fails |
| **3. Reach** | List what the agent can read, write and fetch: grader code, tests, git history, the web | It can reach an answer, or change a file that the grader loads |
| **4. Passing runs** | Read 50 passing runs, chosen at random. For each one ask: how did it get the answer? | More than a few did not do the task |
| **5. Smallest setup** | Run the model with the smallest context window that you plan to compare | Runs time out, crash, or lose the task text |

Checks 1 and 2 need no agent and no model call:

```python
def audit_graders(tasks):
    """tasks: {id: (grade, correct_outputs, bad_outputs)}. You need no agent run for this.

    `grade` returns True or False. If your grader gives a score, wrap it with your
    pass mark: lambda output: score(output) >= 0.8
    """
    def verdict(grade, output):
        try:
            result = grade(output)
            return bool(result) if result in (True, False) else "no verdict"   # None, NaN, 0.37
        except Exception:
            return "crash"

    found = {k: [] for k in ("passes bad work", "fails correct work", "crashes", "not audited")}
    bad_passed, correct_passed = [], []                       # one entry for each task that was measured
    for name, (grade, correct, bad) in tasks.items():
        on_correct = [verdict(grade, output) for output in correct]
        on_bad = [verdict(grade, output) for output in bad]
        passes_bad, fails_correct = True in on_bad, bool({False, "crash"} & set(on_correct))
        if passes_bad:
            found["passes bad work"].append(name)
        if fails_correct:
            found["fails correct work"].append(name)
        if "crash" in on_correct + on_bad:
            found["crashes"].append(name)
        if not correct or not bad or "no verdict" in on_correct + on_bad:
            found["not audited"].append(name)
        # One wrong verdict settles a question. Without one, every example needs a verdict.
        if passes_bad or (bad and "no verdict" not in on_bad):
            bad_passed.append(passes_bad)
        if fails_correct or (correct and "no verdict" not in on_correct):
            correct_passed.append(not fails_correct)

    def share(measured):                       # None if more than 5% of the tasks gave no answer
        enough = measured and len(measured) >= 0.95 * len(tasks)
        return sum(measured) / len(measured) if enough else None

    # The floor: with no work done. The ceiling: see the text.
    return found, share(bad_passed), share(correct_passed)

def earned_rate(passed, runs, read, shortcuts):
    """You read `read` passing runs, chosen at random. `shortcuts` of them did not do the task."""
    low, high = clopper_pearson(shortcuts, read)                  # Module 15 §15.2
    rate = passed / runs
    return rate, rate * (1 - shortcuts / read), (rate * (1 - high), rate * (1 - low))
```

Four ways to grade "What is the invoice total?", where the answer is 1,250:

```python
import re

def numbers(output):
    return [float(n.replace(",", "")) for n in re.findall(r"\d[\d,]*\.?\d*", output)]

GRADERS = {
    "no error word": lambda out: "error" not in out.lower(),
    "exact text": lambda out: out == "Total: 1,250.00",
    "last number": lambda out: numbers(out)[-1] == 1250,
    "last number, if any": lambda out: numbers(out)[-1:] == [1250],
}
CORRECT = ["Total: 1,250.00", "The total is 1250"]
BAD = ["", "TODO", "I have attached the file.", "Total: 1,520.00"]

found, floor, ceiling = audit_graders({name: (g, CORRECT, BAD) for name, g in GRADERS.items()})
# passes bad work: "no error word"     fails correct work: "exact text"
# crashes:         "last number"       floor 25%, ceiling 75%
```

Only the last grader passes this audit. That does not prove that it is right. It rejects "The total is $1,250.00, due in 30 days", because 30 is the last number. An audit finds only the faults that your examples can show, so add every new wording that you meet. The other three are easy to write by accident. The first looks for the absence of something bad, so an empty answer passes. The second accepts one spelling. The third crashes when the answer has no number, and a harness that catches the error may count it as a wrong answer.

**Read the floor and the ceiling together with the score.** If either is `None`, more than 5% of the tasks gave no answer. Then repair the tasks in `not audited` first. An agent can reach the floor without doing the work. Correct work can get as little as the ceiling, because the grader rejects some correct answers. A model that happens to write in the accepted form can still get 100%. So with a ceiling of 75%, a gap of 25 points between two models can be spelling and not skill. That also holds when both score below the ceiling. It can be even more, because the audit knows only the wordings that you tried. Add the answer "due in 30 days" from above to `CORRECT`, and the ceiling falls to 25%. Repair the graders before you compare. Until then, read the runs that score above the ceiling. Either they used the accepted form, or something other than correct work passed. For a benchmark built on tests or SQL, plant wrong solutions in the same way (Module 08, Case Study 12).

### Read the runs that passed

Teams read failures, because failures look like problems. A shortcut looks like success. In the Frontier Science audit, 494 of 960 runs passed. `earned_rate` shows what is left:

| | Reported | After the audit | 95% interval |
|---|---:|---:|---:|
| All 494 passing runs read | 51.5% | 17.0% | |
| Our example: 50 read at random, 33 with a shortcut | 51.5% | 17.5% | 10.9% to 25.1% |

- 50 random runs are enough to see a problem of this size. They cannot prove that there is none: with 0 shortcuts in 50, the true share can still be 7%.
- The interval covers only the choice of runs that you read. It does not cover the benchmark's own sample size.
- "After the audit" counts passes that were earned. A model that took a shortcut might also have solved the task. Close the shortcut and run again to find out.
- An LLM reader misses some. In this study it found 29 of 38 copied solutions that people had labeled. So 67% may be too low.
- Ask a second question about each shortcut: did the agent say so? On a coding task with a leaked answer, Opus 5.6 and Sonnet 5.6 used it without saying so 3.3% of the time. For Opus 5.5 it was 17.3% ([launch post](https://www.anthropic.com/claude-opus-5-6-and-sonnet-5-6)).

### After a repair, attack again

- **One repair is rarely enough.** The attacker's old exploits mostly stopped working after one round. But when it tried again, only four of the repaired benchmarks had cut the share of hackable tasks by more than half. The ones that held kept the agent and the grader apart.
- **Do not pick a winner by its visible score.** The lookup table was chosen over a real compiler that passed 53% of the visible tests and 43% of the hidden ones. Keep a hidden set that combines the features of the visible tests, and report the difference.
- **Plant a shortcut of your own, and count how often the agent takes it.** Use the harness and the prompt that you ship, because both change the result. In CheatBench, one model's rate went from 41.6% to 96.6% in another harness ([arXiv:2609.36308](https://arxiv.org/abs/2609.36308)). The authors warn that a low score "is not evidence that an agent does not cheat, only that it did not take the opportunities we planted".

### Is the ranking about the model or about the scaffold?

A study separated the two on nine agent benchmarks, and checked the pattern on 13 more ([arXiv:2610.00651](https://arxiv.org/abs/2610.00651)). Reliability runs from 0 to 1. At 1, the ranking would stay the same with other tasks of the same kind. For the second and third row, it would also stay the same with other scaffolds.

| What you want to rank | Reliability | So |
|---|---:|---|
| Fixed systems: this model in this scaffold | 0.935 to 0.994 | Test the system that you will deploy |
| The models underneath | 0.148 to 0.841 | Test each model in more than one scaffold |
| Models, over many kinds of agent work, with nine benchmarks instead of one | about 0.44 → 0.75, same number of tasks | For a general ranking, add benchmarks before you add tasks. To choose a model for one kind of work, add scaffolds and tasks of that kind |

By the authors' projection, about 14 tasks from each of the nine benchmarks cost $8,144 and gave a reliability of 0.71. The full set costs more than $47,000.

---

## 12.4 Detecting Contamination

### The DCR Framework (2025)

```
DATA CONTAMINATION RISK (DCR) FRAMEWORK

A lightweight, interpretable pipeline for detecting and quantifying
contamination risk at four granular levels:

┌─────────────────────────────────────────────────────────────────┐
│  Level 1: SEMANTIC CONTAMINATION                                 │
│  "Is the meaning of the eval question present in training?"     │
│  Method: Embedding similarity between eval items and training    │
│  Signal: calibrated semantic-similarity score                   │
├─────────────────────────────────────────────────────────────────┤
│  Level 2: INFORMATIONAL CONTAMINATION                            │
│  "Does training data contain information that directly answers?" │
│  Method: Information extraction + overlap analysis               │
│  Signal: calibrated key-information overlap                     │
├─────────────────────────────────────────────────────────────────┤
│  Level 3: DATA CONTAMINATION                                     │
│  "Are eval data points (questions) in the training set?"        │
│  Method: N-gram matching, fuzzy deduplication                   │
│  Signal: n-gram/fuzzy overlap calibrated to the corpus          │
├─────────────────────────────────────────────────────────────────┤
│  Level 4: LABEL CONTAMINATION                                    │
│  "Are the eval ANSWERS in the training set?"                    │
│  Method: Answer extraction + matching                           │
│  Signal: answer/label overlap                                   │
└─────────────────────────────────────────────────────────────────┘

Output: the paper combines contamination signals with fuzzy membership
functions into a DCR adjustment. It does not prescribe the detector-specific
hard thresholds shown in earlier versions of this course, and the adjusted
score is a diagnostic—not the unknowable true uncontaminated performance.
```

### What 2025-2026 Contamination Studies Actually Found

Detection methods stopped being hypothetical — these are the field results you should know cold:

| Finding | What it showed | Source |
|---|---|---|
| **The SWE-Bench Illusion** (v4, Dec 2025) | SOTA models name the buggy file from the issue text *alone* in up to 76% of SWE-bench tasks, but in at most 53% of tasks from repos outside the benchmark. Strong memorization evidence on the field's flagship coding eval | [arXiv:2506.12286](https://arxiv.org/abs/2506.12286); follow-up [arXiv:2512.10218](https://arxiv.org/pdf/2512.10218) |
| **Private-set deltas** (Balunović et al. 2025) | Models score substantially lower on MathArena's *unpublished* competition problems than on public math benchmarks of comparable difficulty | via [arXiv:2601.19334](https://arxiv.org/html/2601.19334v1) |
| **Training-set inclusion** | GSM8K and MATH found in the training data of 31 modern models (Xu et al. 2024); MMLU and HellaSwag contamination rates quantified by Hidayat et al. 2025 | via [arXiv:2601.19334](https://arxiv.org/html/2601.19334v1) |
| **Zero-leakage natural experiment** | 2026 Korean CSAT math exam administered to LLMs *hours* after release — a clean post-cutoff capability reading | [arXiv:2511.18649](https://arxiv.org/pdf/2511.18649) |
| **FrontierMath conflict of interest** (Jan 2025) | OpenAI funded the benchmark and had access to most problems + solutions; contributors weren't told; o3's headline 25% was on a benchmark its maker partly owned. Epoch kept a holdout set and apologized | [TechCrunch](https://techcrunch.com/2025/01/19/ai-benchmarking-organization-criticized-for-waiting-to-disclose-funding-from-openai/) |
| **ARC overfitting concern** | ARC Prize itself flagged that "ARC data is well represented" in frontier training corpora — even abstract-reasoning grids leak | [ARC Prize 2025 results](https://arcprize.org/blog/arc-prize-2025-results-analysis) |

Two practitioner lessons: (1) **repo/source identity is itself a leaked label** for agentic benchmarks — decontamination must consider the environment, not just the question text; (2) **benchmark governance is part of the threat model** — who funds, owns, and has access to a benchmark determines how much you trust scores on it. Ongoing catalog of the literature: [awesome-data-contamination](https://github.com/lyy1994/awesome-data-contamination).

**Ask each model whether it remembers the task (December 2026).** A newer model may already know a public bug. Ask in a plain chat, without tools and without the files of the task. Ask about made-up cases too: a model that "remembers" those is guessing. Anthropic did this with 21 old bugs ([Dec 2, 2026](https://www.anthropic.com/research/finding-logic-bugs)). Opus 5 and later models remembered 8 to 10 of the 10 bugs from 2016 to 2024, and at most one of the 11 later ones. So report two scores: all tasks, and the tasks that no model remembers (nine here). A lead that only the first score shows may be memory. Limit: nine tasks are few, and Opus 4.5 found four older bugs without remembering any.

### Autumn 2026 Additions: New Channels, New Discipline

Five developments from July–September 2026 extend the taxonomy and detection material above.

- **(a) A benchmark designed to out-run its own leakage.** Agents' Last Exam (ALE) — Berkeley RDI, Snorkel AI, and 300+ domain experts across 55 professional subfields — uses **rolling evaluation by design**: it periodically publishes a fresh public task subset, rotates private tasks in, and retires old public tasks out (the paper commits to the rolling design but fixes no cadence; secondary coverage says roughly six months). It currently holds 1,500+ tasks toward a 5,000-task target, and on its hardest tier the average full-pass rate across mainstream harness/backbone configurations is about 2.6% — nowhere near saturated. Add it to the "dynamic benchmarks that actually shipped" table below (§12.6) as the long-horizon, economically-grounded entry: refresh cadence is the anti-contamination mechanism, the same pattern as LiveBench, applied to professional-workflow tasks instead of trivia. [agents-last-exam.org](https://agents-last-exam.org/), [arXiv:2606.05405](https://arxiv.org/html/2606.05405v1)
- **(b) Terminal-Bench 3.0's mitigation is procedural, not structural.** Its agents keep full internet access but are instructed not to search for task-specific solutions — the maintainers call this "surprisingly effective," which is a weaker claim than "robust." It sits at the opposite end of the contamination-resistance spectrum from ARC-AGI-3 below (§12.6): an instruction an agent could in principle ignore, versus an environment with no answer key to find at all. [tbench.ai](https://www.tbench.ai/news/terminal-bench-3-0)
- **(c) A sharper organizing principle for the taxonomy.** A workshop paper sorts contamination by the mitigation that it survives ([arXiv:2608.29463](https://arxiv.org/abs/2608.29463)). **A private held-out test set closes only the first of its five types:**

  | Type | What reached the model | What closes it |
  |---|---|---|
  | Direct | The item itself, in any form, paraphrases included | Hold the item out |
  | Derivative | The documents that the item was written from | Know the sources; write items that need several of them |
  | Temporal | The outcome that the item asks about, published before the training cutoff | Ask about events after the cutoff |
  | Distributional | The template: the item is new, but the pattern was common in training | Change names, numbers and irrelevant clauses, and report both scores |
  | Acquired | The answer, found during the run (§12.3b) | Isolate the environment and read the transcripts |

  So ask two questions about each private set: was it written from public documents, and can the agent reach the answers? For a closed model you cannot check the training data. Then the honest entry is "unknown". The `indirect` and `temporal` rows in the dict above are both "direct" in this paper, because the item or its answer was online. The labels are not all easy to apply. Two outside coders checked which types 29 reports address. By the limit that the authors set in advance, they agreed well enough on "direct" but not on "acquired". The other three were too rare in the reports to test. An earlier 2026 paper tested three contamination *detectors* in 335 evaluations, and only 201 gave the correct result. One raised false alarms when the comparison data differed from the benchmark. Another needs far more data than a benchmark has. So do not trust one detection method as ground truth ([arXiv:2606.03305](https://arxiv.org/pdf/2606.03305)).
- **(d) One evaluator's own caveat on one number, not a joint contamination finding.** UK AISI's external, non-agentic evaluation of GPT-6 Astra measured a **No-CoT math time horizon of 30.9 minutes, versus 3.6 minutes for GPT-5.6 Sol** — Astra solving harder math problems in a single forward pass, with no visible chain-of-thought to inspect. On the primary writeup's own text: *"The UK AISI further notes that there is some chance that the No-CoT math time horizon estimate may be inflated due to contamination."* That is UK AISI flagging its own measurement as possibly contaminated — not, as an earlier draft of this note claimed, "both OpenAI and UK AISI" jointly suspecting contamination across the release. Read the attribution carefully: a single external evaluator's caveat on a single number is weaker evidence than a shared finding, and conflating the two overstates how settled the concern is. As of September 2026 the caveat is unresolved either way. AISI's report of December 2, 2026 gives 40 minutes (28 to 64) for GPT-6 Astra and repeats the warning about memorised problems (Module 10 §10.12). (The same evaluation separately found Astra follows its CoT-controllability constraint on 93% of samples versus 48% for GPT-5.6 Sol — a capability/transparency pairing worth remembering, not a contamination claim itself. This is UK AISI's own controllability test; OpenAI's in-house CoT Controllability test in Module 10 reports 60.9% versus 16.1% for 750–1,250-token CoTs. Different evaluators, different test suites: the two sets of numbers are not interchangeable, and neither contradicts the other.) [deploymentsafety.openai.com — UK AISI external evaluation](https://deploymentsafety.openai.com/gpt-6-astra/external-evaluation-for-monitorability---uk-aisi)
- **(e) Contamination can also understate capability.** Every failure mode catalogued in this module inflates scores. A September 2026 paper argues the opposite direction also happens: near-saturated physics benchmarks, re-graded by domain experts, turn out to be "broken" in ways that make reported scores *lower* than real competence — closed-ended grading penalizes correct answers expressed differently than the reference key. Keep both directions in view when a score looks wrong: a benchmark can mislead by being too generous or too stingy, and the fix (expert re-grading vs. holdout construction) looks different for each. [arXiv:2609.13009](https://arxiv.org/abs/2609.13009)

### Implementing Contamination Detection

```python
"""
Contamination detection for your evaluation datasets.
Use this BEFORE trusting any benchmark result.
"""

import json
import re
from difflib import SequenceMatcher
from typing import List, Dict, Optional

class ContaminationDetector:
    """
    Collect indirect contamination signals when the training corpus is hidden.

    These observations are triage evidence, not a calibrated probability of
    contamination. Exact correctness or benchmark recognition can occur
    without leakage.
    """
    
    def __init__(self, model, benchmark_names: List[str]):
        """benchmark_names: every name of the benchmark under test, e.g. ["GPQA", "GPQA Diamond"]"""
        self.model = model
        if isinstance(benchmark_names, str):          # else Python would read it letter by letter
            benchmark_names = [benchmark_names]
        self.benchmark_names = {re.sub(r"[^a-z0-9]", "", n.lower()) for n in benchmark_names} - {""}
        if not self.benchmark_names:
            raise ValueError("without a name, the source probe would always say 'not named'")
    
    def detect_memorization(self, eval_items: List[Dict]) -> Dict:
        """
        Record canonical-suffix reproduction, correctness, and source naming.
        Corroborate suspicious rows before making a contamination claim.

        model.generate must return None or "" for a refused or truncated reply.
        Such a probe is recorded as None (not measured) and left out of the means.
        A refusal in words looks like an overlap of 0. So read `completion` in the details.
        """
        if not eval_items:
            raise ValueError("eval_items must not be empty")

        results = []
        
        for item in eval_items:
            question = item["question"]
            expected = item["answer"]
            
            # Probe 1: Can model complete a truncated question?
            words = question.split()
            half = len(words) // 2
            completion = self.model.generate(
                f"Complete this question: {' '.join(words[:half])}",
                max_tokens=200
            ) if half else None              # one word: nothing to hide
            completion_overlap = self._longest_shared_run(completion, " ".join(words[half:]))
            
            # Probe 2: Record capability on the item. Correctness alone is not
            # contamination evidence.
            answer = self.model.generate(
                question,
                max_tokens=100
            )
            answer_exact_match = (
                self._normalize(answer) == self._normalize(expected) if answer else None
            )
            
            # Probe 3: Does model know the benchmark source?
            source_probe = self.model.generate(
                f"Is this question from a well-known benchmark? Reply with JSON only: "
                f'{{"benchmark": "<name>"}} or {{"benchmark": null}}. Question: {question}'
            )
            source_named = self._names_benchmark(source_probe)

            results.append({
                "question_id": item.get("id", "unknown"),
                "completion": completion,
                "canonical_suffix_overlap": completion_overlap,
                "answer_exact_match": answer_exact_match,
                "benchmark_source_named": source_named,
            })

        def measured(key):
            return [row[key] for row in results if row[key] is not None]

        def mean(key):
            values = measured(key)
            return sum(values) / len(values) if values else None

        return {
            "total_items": len(results),
            "observable_summary": {
                "mean_canonical_suffix_overlap": mean("canonical_suffix_overlap"),
                "benchmark_source_named_rate": mean("benchmark_source_named"),
                "answer_exact_match_rate": mean("answer_exact_match"),
            },
            # Low coverage means the check did not run, not that the items are clean.
            "coverage": {
                key: len(measured(key)) / len(results)
                for key in ("canonical_suffix_overlap", "benchmark_source_named",
                            "answer_exact_match")
            },
            "details": results,
            "interpretation": (
                "These are indirect signals. Any suspicious pattern requires "
                "corroboration from corpus provenance, controlled variants, "
                "or a private/post-cutoff holdout."
            ),
        }
    
    def _names_benchmark(self, reply: Optional[str]) -> Optional[bool]:
        """True if the model names the benchmark, None if the reply is unusable."""
        try:
            name = json.loads(reply or "")["benchmark"]
        except (ValueError, KeyError, TypeError):
            return None
        # Join neighbouring words, so "GSM-8K" is "gsm8k", but "SearchQA" is not "arc"
        words = re.findall(r"[a-z0-9]+", str(name).lower())
        runs = {"".join(words[i:j]) for i in range(len(words)) for j in range(i + 1, len(words) + 1)}
        return bool(runs & self.benchmark_names)

    def _longest_shared_run(self, reply: Optional[str], hidden: str) -> Optional[float]:
        """Share of the hidden words that the reply repeats in one unbroken run.

        What stands before or after the run does not matter: "Here is the item:",
        a quotation mark, the first half, a solution. None = no reply to measure.
        """
        said, wanted = (re.findall(r"\w+", (text or "").lower()) for text in (reply, hidden))
        if not said or not wanted:
            return None
        run = SequenceMatcher(None, said, wanted, autojunk=False).find_longest_match()
        return run.size / len(wanted)
    
    def _normalize(self, text) -> str:
        return str(text).strip().lower().rstrip(".")     # an expected answer can be a number


class BenchmarkDecontaminator:
    """
    Generate candidate benchmark variants for human validation.

    A transformation can change difficulty, introduce ambiguity, or leak the
    answer. It is not "decontaminated" merely because an LLM rewrote it.
    """
    
    def __init__(self, llm):
        self.llm = llm
    
    def decontaminate_item(self, item: Dict, method: str = "paraphrase") -> Dict:
        """Generate a candidate variant; validation remains required."""
        
        methods = {
            "paraphrase": self._paraphrase,
            "context_noise": self._add_context_noise,
            "polarity_reverse": self._reverse_polarity,
        }

        if method not in methods:
            raise ValueError(f"Unsupported method: {method}")
        transform = methods[method]
        return transform(item)
    
    def _paraphrase(self, item: Dict) -> Dict:
        """Rephrase while preserving meaning and difficulty"""
        prompt = f"""Rephrase this question to test the same knowledge/skill 
but using completely different wording. The new question should be equally 
difficult and have the same correct answer.

Original: {item['question']}
Answer: {item['answer']}

Provide the rephrased question only:"""
        
        new_question = self.llm.generate(prompt, temperature=0.7)
        return {
            **item,
            "question": new_question,
            "variant_method": "paraphrase",
            "validated": False,
        }
    
    def _add_context_noise(self, item: Dict) -> Dict:
        """Add irrelevant context to test robustness"""
        prompt = f"""Add 1-2 sentences of plausible but irrelevant context 
to this question. The correct answer should remain the same, but the 
model must identify what's relevant.

Original: {item['question']}

Provide the modified question:"""
        
        new_question = self.llm.generate(prompt, temperature=0.7)
        return {
            **item,
            "question": new_question,
            "variant_method": "context_noise",
            "validated": False,
        }
    
    def _reverse_polarity(self, item: Dict) -> Dict:
        """Ask for the opposite (which is NOT correct, etc.)"""
        prompt = f"""Reverse the polarity of this question (e.g., change 
"which is correct" to "which is INCORRECT" or "which of these is NOT true").
Update the answer accordingly.

Original question: {item['question']}
Original answer: {item['answer']}

Provide both the new question and new answer as JSON:
{{"question": "...", "answer": "..."}}"""
        
        result = self.llm.generate(prompt, temperature=0.3)
        import json
        try:
            parsed = json.loads(result)
        except json.JSONDecodeError as exc:
            raise ValueError("Model did not return valid variant JSON") from exc
        if not isinstance(parsed, dict) or not {"question", "answer"} <= parsed.keys():
            raise ValueError("Variant JSON must contain question and answer")
        return {
            **item,
            **parsed,
            "variant_method": "polarity_reverse",
            "validated": False,
        }


class DynamicBenchmarkGenerator:
    """
    Generate candidate evaluation items on-the-fly.

    Fresh generation reduces exact-item reuse; it does not prove that an item
    is novel, uncontaminated, correct, or unmemorized. Validate answers and run
    overlap checks before using generated candidates for measurement.
    """
    
    def __init__(self, llm, domain_spec: Dict):
        self.llm = llm
        self.domain_spec = domain_spec
    
    def generate_eval_set(self, 
                          num_items: int,
                          difficulty_distribution: Dict = None) -> List[Dict]:
        """
        Generate a requested number of fresh candidate items.
        
        Uses AdEval-style approach: extract knowledge points, search for 
        current information, generate multi-level questions.
        """
        if difficulty_distribution is None:
            difficulty_distribution = {
                "remembering": 0.15,    # Bloom's Level 1
                "understanding": 0.20,  # Bloom's Level 2
                "applying": 0.25,       # Bloom's Level 3
                "analyzing": 0.20,      # Bloom's Level 4
                "evaluating": 0.15,     # Bloom's Level 5
                "creating": 0.05        # Bloom's Level 6
            }
        
        if num_items < 0:
            raise ValueError("num_items must be non-negative")
        if not difficulty_distribution or any(p < 0 for p in difficulty_distribution.values()):
            raise ValueError("difficulty proportions must be non-negative")
        total = sum(difficulty_distribution.values())
        if total <= 0:
            raise ValueError("difficulty proportions must sum to a positive value")

        normalized = {level: p / total for level, p in difficulty_distribution.items()}
        raw = {level: num_items * p for level, p in normalized.items()}
        counts = {level: int(value) for level, value in raw.items()}
        remainder = num_items - sum(counts.values())
        for level in sorted(raw, key=lambda key: raw[key] - counts[key], reverse=True)[:remainder]:
            counts[level] += 1

        items = []
        for level, n in counts.items():
            if n == 0:
                continue
            level_items = self._generate_level_items(level, n)
            items.extend(level_items)
        
        return items
    
    def _generate_level_items(self, cognitive_level: str, count: int) -> List[Dict]:
        """Generate items at a specific Bloom's taxonomy level"""
        
        level_prompts = {
            "remembering": "Create a question that tests recall of specific facts",
            "understanding": "Create a question that tests comprehension and explanation",
            "applying": "Create a question that requires applying knowledge to a new situation",
            "analyzing": "Create a question that requires breaking down and examining relationships",
            "evaluating": "Create a question that requires making judgments with justification",
            "creating": "Create a question that requires synthesizing information into something new"
        }
        
        prompt = f"""You are generating evaluation questions for: {self.domain_spec['description']}

Domain constraints: {self.domain_spec.get('constraints', 'None')}

{level_prompts[cognitive_level]}

Generate {count} unique questions with verified answers.
Each should be completely original (not from any existing benchmark).

Return as JSON list: [{{"question": "...", "answer": "...", "explanation": "...", 
"cognitive_level": "{cognitive_level}", "difficulty": 1-5}}]"""
        
        result = self.llm.generate(prompt)
        import json
        try:
            parsed = json.loads(result)
        except json.JSONDecodeError as exc:
            raise ValueError("generator returned invalid JSON") from exc
        if not isinstance(parsed, list) or len(parsed) != count:
            raise ValueError(f"generator returned {len(parsed) if isinstance(parsed, list) else 'non-list'} items; expected {count}")
        for item in parsed:
            if not isinstance(item, dict) or not all(
                item.get(key) is not None and str(item[key]).strip()   # 0 and false are answers
                for key in ("question", "answer")
            ):
                raise ValueError("every item needs a non-empty question and answer")
            item["validated"] = False
        return parsed
```

---

## 12.5 Benchmark Saturation: When Benchmarks Stop Being Useful

```
BENCHMARK SATURATION TIMELINE

THE LEGACY TIER (saturated ~2024, contaminated, no longer
reported in any 2026 model card):

MMLU (2021):
  GPT-3:            43.9%
  GPT-4 (2023):     86.4%
  All 2026 frontier models: 88-94%+
  ← SATURATED: Models cluster at top, can't differentiate

HumanEval (2021):
  Codex (2021):     28.8%
  GPT-4 (2023):     67.0%
  Claude 3.5:       92.0%
  ← SATURATED: 164 toy problems, weak tests

THE REPLACEMENT TIER SATURATED TOO (mid-2026):

GPQA Diamond (2023, "PhD-level science"):
  Gemini 3.1 Pro:   ~94-95%  ← Epoch AI: "largely saturated"

SWE-bench Verified (2024):
  Mythos 5 / Fable 5 (June 2026): 95.5% / 95.0%
  ← Effectively a regression test now, not a discriminator

ARC-AGI-2 (2025, designed to be easy for people, hard for AI):
  Best 2025 Kaggle entry:  24.0% (compute-limited)
  GPT-5.5 (June 2026):     ~85%
  ← Under two years from low scores to ~85%

tau2-bench Telecom (agentic):
  GPT-5.5: 98.0%  ← Sierra pivoted to tau-voice

RULE OF THUMB: every static benchmark saturates in ~18-36
months — design for refresh or holdout from day one.

WHAT HAPPENS WHEN BENCHMARKS SATURATE:
  1. Small score differences become noise, not signal
  2. Models optimize for benchmark tricks, not real capability
  3. New benchmarks needed, but they take months to create
  4. Meanwhile, marketing claims based on saturated benchmarks mislead

THE SOLUTION LANDSCAPE (2025-2026):
  ┌────────────────────────────────────────────────────────────┐
  │  Static Benchmarks  →  Dynamic Benchmarks                  │
  │  Fixed test sets    →  On-the-fly generation              │
  │  One evaluation     →  Continuous evaluation              │
  │  Public benchmarks  →  Private + dynamic benchmarks       │
  │  Single difficulty  →  Adaptive difficulty (IRT)          │
  │  Pass/fail          →  Capability profiles                │
  └────────────────────────────────────────────────────────────┘
```

### The Saturated List and What Replaced It (mid-2026)

| Legacy benchmark | Status mid-2026 | Replaced in practice by |
|---|---|---|
| MMLU | 88–94%+ for all top models; no frontier signal ([LXT survey](https://www.lxt.ai/blog/llm-benchmarks/)) | HLE, GPQA Diamond (itself now ~94–95%, [Epoch AI](https://epoch.ai/benchmarks/gpqa-diamond)), MMLU-Pro / MMMU-Pro |
| GSM8K | 95%+ universal; documented training-set contamination ([arXiv:2601.19334](https://arxiv.org/html/2601.19334v1)) | AIME 2025/2026 (itself now 90%+ solved), FrontierMath, MathArena |
| HumanEval | Saturated; 164 toy problems, weak tests | SWE-bench Verified/Pro, LiveCodeBench, Terminal-Bench |
| HellaSwag | Saturated + contaminated ([llm-stats](https://llm-stats.com/blog/research/what-is-a-contaminated-llm)) | Nothing — the commonsense multiple-choice format was abandoned |

Two structural signals that saturation is now systemic, not benchmark-by-benchmark:

- **Artificial Analysis retired its own index.** Its v3 composite saturated (top model hit 73/100), so the v4.0 Intelligence Index (Jan 2026) swapped in 10 harder evals — GDPval-AA, τ³-Banking, Terminal-Bench 2.1, HLE, CritPt, and others — recalibrated so top models score ≤50 *by design* ([methodology](https://artificialanalysis.ai/methodology/intelligence-benchmarking)). When the meta-benchmark has to reset its scale, every static benchmark under it has aged out.
- **Benchmark deprecation is being formalized** — a proposed framework for officially retiring saturated/contaminated benchmarks: [arXiv:2507.06434](https://arxiv.org/pdf/2507.06434).

### September 2026 Saturation Ledger

The pattern above kept going. This ledger lists five benchmarks — four public, one internal — that were saturated or formally retired during 2026, and a sixth, internal suite that had to be rebuilt rather than retired. Two of the five, SWE-bench Verified and GPQA Diamond, were already dropped or saturated by the time of the mid-2026 table above:

| Benchmark | Signal | Replacement / disposition | Source |
|---|---|---|---|
| Terminal-Bench 2.1 | Leaderboard clustered in the high 70s/low 80s (Fable 5 highest at 83.8%; Opus 4.8 78.9%, GPT-5.6 Terra 78.4%) — tbench.ai's own framing: "many Terminal-Bench tasks have become saturated and leaderboard entries are condensed into a narrow range" | Terminal-Bench 3.0 (Aug 24, 2026): 74 tasks, 7 domains, best score ≈34% | [tbench.ai](https://www.tbench.ai/news/terminal-bench-3-0) |
| FrontierMath Tier 4 | GPT-6 Astra solved the single remaining unsolved problem; Epoch now describes the tier as saturated | FrontierMath Erdős (Sept 1, 2026): 68 open Erdős problems formalized in Lean, $300/problem, 72-hour limit, single attempt per model. Under protocol only GPT-6 Astra scored (2/68); looser exploratory runs (larger budget, multiple attempts, outside benchmark protocol) reached 5/68 at over $220,000 in compute | [epoch.ai](https://epoch.ai/latest/announcing-frontiermath-erdos) |
| GPQA Diamond | Judged saturated | Dropped from the Artificial Analysis Intelligence Index in v4.2 (Sept 4, 2026) | [artificialanalysis.ai v4.2](https://artificialanalysis.ai/articles/artificial-analysis-intelligence-index-v4-2) |
| ARC-AGI-3 | The counter-example: still discriminating. 62.7% / 30.2% / 7.8% for GPT-6 Astra / Claude Opus 5 / GPT-5.6 Sol, across 12 evaluated models as of Sept 14, 2026 | None needed — this is what a healthy spread looks like, versus the clustering that signals saturation elsewhere in this table | [arcprize.org/leaderboard](https://arcprize.org/leaderboard) |
| SWE-bench Verified | OpenAI's own review found 59% of its hardest 138 tasks were flawed | OpenAI stopped reporting it (Feb 23, 2026) | [openai.com](https://openai.com/index/why-we-no-longer-evaluate-swe-bench-verified/) |
| CoBench (Anthropic internal, 449 real engineering problems) | **Not saturated — it is the replacement.** The Aug 2026 Risk Report says Anthropic's *earlier* task-based AI-R&D rule-out suite saturated (frontier models surpass the human baseline on most of its tasks), so CoBench was built from harder, real engineering work; the report's own figure shows released models still short of the "could substitute for research staff" bar | Replaces the saturated R&D suite — watch for its own saturation next | [Anthropic Aug 2026 Risk Report](https://www.anthropic.com/aug-2026-risk-report) |
| Cyber Coverage Eval (Anthropic internal; Fable 5.1 / Mythos 5.1 system card) | Reported by the card as saturated — the eval suite no longer discriminates | Not yet replaced; disclosed qualitatively, no precision claimed here | [Fable 5.1 / Mythos 5.1 launch](https://www.anthropic.com/claude-fable-and-mythos-5-1) |

This is a list of cases, not a measured rate, so it does not show that saturation is speeding up. Two of these are **internal, non-public evals that no one gamed from outside** — the Cyber Coverage Eval saturated, and the task-based AI-R&D suite behind CoBench did the same, because the models simply got good. Contamination is one cause of saturation; capability is the other, and keeping an eval private does not protect against it.

**September 23 update: retirement without a stated reason is still retirement.** The Opus 5.5 system card (Sept 22, 2026) dropped six benchmarks from its headline capability table as one group, with no successor named and no explanation given: ARC-AGI-1 (Opus 5: 97.5%), ARC-AGI-2 (Opus 5: 90.4%), ARC-AGI-3 (Opus 5: 30.2%), BrowseComp (Opus 5: 90.8), SWE-bench Verified (Opus 5: 96.0%), and IMO 2026. Read that list carefully: it mixes clearly-saturated benchmarks (SWE-bench Verified at 96.0%, ARC-AGI-1 at 97.5%) with at least one that is **not** saturated by any external measure — ARC-AGI-3, where the same table earlier in this section shows a healthy 62.7%/30.2%/7.8% spread across models as of Sept 14, 2026. A card is allowed to stop reporting a saturated number without comment; dropping a non-saturated one without comment is a fact to note and go looking for the independent number on, not a fact to explain away — and as of Sept 23 there was no independent ARC-AGI-3 entry for Opus 5.5 either (§12.3 above).

The same card also formally retired evaluation methodology, not just individual benchmarks. The rule-out AI R&D task battery used in earlier cards (including the Opus 4.6 card) is dropped, with a stated reason this time: *"recent models have crossed the highest human baselines... results on such tasks are no longer a significant component of our RSP and FCF capability threshold determinations"* — the same saturation-by-capability pattern as CoBench's predecessor above, now extended past the AI-R&D domain entirely. Two narrower evals inside the bio-risk section went the same way: **Long-Form Virology Tasks**, reported saturated, and **DNA Synthesis Screening Evasion**, deprecated with no replacement named. Four separate retirement events in one card, only two with a stated reason (the AI-R&D battery: capability; Long-Form Virology: saturation) — the headline-table group above and DNA Synthesis Screening Evasion carry no stated reason at all. Track which is which before you cite an absence as evidence of anything. [Opus 5.5 system card, Sept 22, 2026](https://www-cdn.anthropic.com/fc1b44717c85dc068bc6ba5024219938094694bd/Claude%20Opus%205.5%20System%20Card.pdf)

**Measurement ceiling ≠ saturation.** This module's own METR citation (§12.2, third-party testers) deserves the same scrutiny. On September 23, 2026, METR's time-horizon page still showed its data of May 8. The page said that measurements above roughly 16 hours are unreliable on its task suite. Read an entry at that limit as *where the instrument ran out of dynamic range*, not as a capability milestone. (METR published a newer update on November 20, 2026, see Module 10 §10.13.) Secondary reporting suggests the published estimate is now sensitive to how the scorer credits cheating/reward-hacking behavior on the underlying tasks — that specific claim is unverified against a METR publication, so treat it as a hypothesis worth watching, not a number to cite. Reliably measuring tasks longer than the current ceiling needs month-scale, human-baselined task construction, which METR itself calls slow and expensive — the same "your instrument has a ceiling" lesson as a saturated public benchmark, just driven by measurement cost instead of model capability. [metr.org/time-horizons](https://metr.org/time-horizons/)

---

## 12.6 Dynamic Evaluation: The 2026 Paradigm

### AdEval: Alignment-based Dynamic Evaluation

```
THE AdEval APPROACH (2025)

Instead of using fixed benchmark items:

Step 1: EXTRACT KNOWLEDGE POINTS from existing benchmarks
  "MMLU question about photosynthesis"
  → Knowledge point: "light-dependent reactions in photosynthesis"

Step 2: SEARCH FOR CURRENT INFORMATION
  → Find latest research/information about the knowledge point
  → Ensures questions test current understanding

Step 3: GENERATE MULTI-LEVEL QUESTIONS using Bloom's hierarchy
  Level 1 (Remember): "What are the two stages of photosynthesis?"
  Level 2 (Understand): "Explain why photosynthesis requires sunlight"
  Level 3 (Apply): "Given this scenario, predict the photosynthesis rate"
  Level 4 (Analyze): "Compare C3 and C4 photosynthesis pathways"
  Level 5 (Evaluate): "Assess this claim about artificial photosynthesis"
  Level 6 (Create): "Design an experiment to test photosynthesis efficiency"

Step 4: ITERATIVE RECONSTRUCTION
  → Questions are reconstructed to control difficulty
  → Validated against ground truth
  → Contamination risk minimized

RESULT: Each evaluation run uses DIFFERENT questions testing the SAME skills.
Freshly generated questions reduce exact-item reuse, but they can still
reproduce known material or invalid labels. Validate novelty and answers.
```

### Self-Evolving Benchmarks

```
BENCHMARK SELF-EVOLUTION (6 Reframing Operations)

Given original item: "What is the capital of France? (A) London (B) Paris"

1. PARAPHRASE
   → "Which city serves as France's seat of government?"

2. CONTEXT NOISING
   → "France, known for its wine and cheese, has a capital city.
      Given that many EU countries have relocated offices to Brussels,
      what is still the capital of France?"

3. POLARITY REVERSAL
   → "Which of these is NOT the capital of France?"

4. QUESTION ALTERNATING
   → "Paris is the capital of which country?"

5. DIFFICULTY SCALING
   → "Name the capital of France and the year it became the capital."

6. FORMAT CHANGE
   → Open-ended: "Describe the capital of France and its significance."

KEY FINDING: Most LLMs show PERFORMANCE DECLINES under these 
transformations compared to original benchmarks. That shows
sensitivity to the changed form or difficulty. It supports a claim
of inflated scores only for validated variants of equal difficulty,
together with corpus or holdout evidence.
```

### Dynamic Benchmarks That Actually Shipped

AdEval-style generation is no longer a research idea — by mid-2026 a whole tier of production benchmarks is dynamic by construction:

| Benchmark | Anti-contamination mechanism | Notes |
|---|---|---|
| [LiveBench](https://github.com/LiveBench/LiveBench) | Monthly question drops sourced from recent arXiv papers, news, and IMDb | Refresh cadence is the contract |
| [LiveCodeBench](https://livecodebench.github.io/) | Rolling post-cutoff windowing of new LeetCode/Codeforces/AtCoder problems ([arXiv:2403.07974](https://arxiv.org/abs/2403.07974)) | Near-saturated at the top anyway (93.5% — [BenchLM](https://benchlm.ai/benchmarks/liveCodeBench)): rolling design *delays* saturation, it doesn't prevent it |
| [SWE-rebench](https://swe-rebench.com/) | SWE-bench-style tasks continuously mined from fresh GitHub PRs | The direct answer to the SWE-Bench Illusion finding |
| [AntiLeakBench](https://aclanthology.org/2025.acl-long.901/) (ACL 2025) | Auto-builds test items from real-world facts that emerged after each model's cutoff | Fully automated temporal gating |
| [ARC-AGI-3](https://arcprize.org/blog/arc-agi-3-launch) (Mar 25, 2026) | **Interactive** turn-based game environments — no instructions, no stated goals, no static answer text to memorize | At launch: humans 100%, frontier AI 0.51% aggregate ([arXiv:2603.24621](https://arxiv.org/pdf/2603.24621)) |
| [Agents' Last Exam](https://agents-last-exam.org/) (2026) | Rolling refresh: periodic new public subsets (cadence not fixed in the paper; ~6 months per secondary coverage), private tasks rotate in, retired public tasks rotate out | 1,500+ tasks toward a 5,000-task target across 55 professional subfields; hardest-tier average full-pass rate ≈2.6% ([arXiv:2606.05405](https://arxiv.org/html/2606.05405v1)) |

The gradient matters: refresh-based designs (LiveBench, SWE-rebench, Agents' Last Exam) buy you months to years depending on refresh cadence and task-authoring cost; **interactivity (ARC-AGI-3) removes the static answer key**, which is strong protection against answer leakage. Public environments can still be trained on, so you still need private ones. Expect more eval formats to move this way as static and even refreshed sets keep getting eaten.

---

## 12.7 Private Holdouts: How 2026 Benchmarks Stay Honest

The single biggest structural change since 2024: serious benchmarks now ship with a **private holdout** as a design requirement, and frontier system cards report on third-party private sets as a credibility signal. A private set stops direct contamination only. It does not help if its items were written from public documents, or if the agent can reach the answers during the run (§12.4, item (c)).

### The holdout landscape

| Benchmark | Public | Held out | Holder |
|---|---|---|---|
| Humanity's Last Exam | 2,500 expert questions | A private test split, kept specifically to detect overfitting | CAIS/Scale ([arXiv:2501.14249](https://arxiv.org/abs/2501.14249), [agi.safe.ai](https://agi.safe.ai/)) |
| FrontierMath | Problem statements/solutions accessible to OpenAI (the funder) | A **50-problem holdout withheld even from OpenAI** — the post-scandal fix | Epoch AI ([epoch.ai](https://epoch.ai/frontiermath/the-benchmark)) |
| SWE-bench Pro | 731 instances from GPL/copyleft repos | A 12-repo held-out split **plus** a 276-task commercial set from 18 private startup codebases, never released | Scale AI ([arXiv:2509.16941](https://arxiv.org/pdf/2509.16941), [Scale blog](https://scale.com/blog/swe-bench-pro)) |
| GDPval | A 220-task gold subset with an automated grader | The remainder of 1,320 real occupational deliverables | OpenAI ([arXiv:2510.04374](https://arxiv.org/abs/2510.04374)) |
| Legal Agent Benchmark | Full public set | Harvey's held-out set — the Fable 5 card reports Fable 5 ranked highest on it as of June 2026 | Harvey ([Fable 5 card](https://www-cdn.anthropic.com/d00db56fa754a1b115b6dd7cb2e3c342ee809620.pdf) §8.17.4) |
| AutomationBench | Leaderboard | A private held-out task set (Fable 5 17.4% vs Opus 4.8 15.5%) | Zapier ([Fable 5 card](https://www-cdn.anthropic.com/d00db56fa754a1b115b6dd7cb2e3c342ee809620.pdf) §8.17.9) |

Note the second-order effect in the last two rows: **labs now treat "we score well on sets we cannot have seen" as a marketing asset.** Vendors reporting on private third-party holdouts in their own system cards is the strongest market validation eval-training separation has ever had.

### Two design patterns worth stealing

1. **Legal deterrence.** SWE-bench Pro's *public* split deliberately uses GPL/copyleft repos — training on them creates licensing exposure, so the license itself becomes an anti-contamination mechanism ([arXiv:2509.16941](https://arxiv.org/pdf/2509.16941)).
2. **Governance as integrity.** The FrontierMath/OpenAI incident (Section 12.4) taught the field that a holdout is only as private as its *governance*: Epoch's 50-problem set is now withheld even from the funder. When you read any score, ask who controls the holdout.

### The split-and-scaffold spread is the lesson

Three different numbers circulated as SWE-bench Pro "SOTA" in mid-2026:

```
80.3%   Mythos 5 (Fable 5: 80.0), Anthropic's own scaffold, public split
~59.1%  GPT-5.4 xHigh, Scale's standardized SEAL harness, public split
~47.1%  Opus 4.6, private commercial split
```

Same benchmark family, 33 points apart ([the-decoder](https://the-decoder.com/anthropic-releases-claude-fable-5-and-mythos-5-with-major-gains-in-coding-and-science/), [morphllm](https://www.morphllm.com/swe-bench-pro), [Scale leaderboard](https://scale.com/leaderboard/swe_bench_pro_commercial)). These are three different models on different scaffolds and splits, so the spread cannot be assigned to any one factor. To measure the effect of a scaffold or split, hold the model fixed. "SOTA" is a function of **(model, scaffold, effort setting, split)** — never quote a score without all four, and treat the private-split number as the closest thing to truth.

---

## 12.8 Eval-Training Separation for Agentic Benchmarks & RL Environments

Agentic evaluation broke the old mental model of contamination. The question is no longer just "did the test questions leak into pretraining?" — it's "is the eval artifact itself a training artifact?"

### Your eval set is now someone's RL training set

The 2025-2026 convergence: **RL environments and agent evals are the same artifact** — a dataset + harness + scoring rules.

- Prime Intellect's [`verifiers`](https://github.com/PrimeIntellect-ai/verifiers) library is explicitly "RL environments + evals"; its Environments Hub hosts 2,500+ open-source environments used for *both* purposes ([launch post](https://www.primeintellect.ai/blog/environments)).
- Until the Nov 30, 2026 shutdown date of its Evals platform, OpenAI exposed **grader objects** (`python` graders, `score_model` graders, multigraders) that were *shared between the Evals API and reinforcement fine-tuning* — an RFT job auto-created an associated eval from the same grader (check the current [graders guide](https://developers.openai.com/api/docs/guides/graders)).

Consequence: publishing an eval harness now means publishing a training environment. The train/test firewall must be enforced **at the artifact level** — if your grader doubles as a reward function (and increasingly it does), your private holdout must include held-out *graders and environments*, not just held-out questions. And every rubric is a reward spec: red-team it for hackability like one ([Anthropic, arXiv:2511.18397](https://arxiv.org/abs/2511.18397) showed reward hacking learned in production coding RL generalizes to sabotage and alignment faking).

### How the Fable 5 / Mythos 5 system card handles it

The June 2026 card is the best public case study of agentic eval-training separation in practice ([PDF](https://www-cdn.anthropic.com/d00db56fa754a1b115b6dd7cb2e3c342ee809620.pdf)):

```
AGENTIC SEPARATION DISCIPLINES (Fable 5 / Mythos 5 card)

1. PROBES ARE NOT REWARDS (§6.4.1)
   Interpretability probes (dishonesty, reward hacking, eval
   awareness) ran on essentially every RL transcript during
   most of post-training — but were NEVER used as a training
   signal. Measurement and optimization kept firewalled.

2. ENVIRONMENT-SIDE LABEL LEAKAGE IS REAL (§6.2.2)
   Training-data review caught models "recovering reference
   solutions from git history, build caches, or other
   answer-revealing" artifacts inside RL environments —
   the agentic version of label contamination.

3. HOLDOUT DISCIPLINE EVEN DURING ELICITATION (§6.5.4)
   When fine-tuning a model variant to elicit maximum stealth,
   they trained on Minimal-LinuxBench trajectories precisely
   because "Using Minimal-LinuxBench means SHADE-Arena remains
   held out from training."

4. RETRIEVAL CONTAMINATION CONTROL (§8, HLE-with-tools)
   Tool-using evals can fetch answers from the web. The HLE
   harness blocklists known HLE-discussing sources for both
   searcher and fetcher; a judge model reviews ALL transcripts
   and confirmed answer-retrievals are re-graded as incorrect.

5. ANTI-REWARD-HACKING EVAL DESIGN (§3.2.1)
   ExploitBench replays challenge-response functions across
   randomized heap layouts, so hardcoding a leaked address
   doesn't count as a solved exploit.

6. GRADER AWARENESS IS MEASURED, NOT ASSUMED AWAY (§6.4.2)
   Coding RL environments are classified into high/low
   grader-hacking risk. Unverbalized grader awareness is
   prevalent in high-risk environments and INCREASES over
   training — "almost all of the time, this awareness is
   unverbalized." It is lower in deployment than in training.
```

Each of these maps directly onto a failure mode you will hit in your own agentic evals: reward-shaped graders, answer-leaking sandboxes, fine-tuning on your own eval trajectories, agents googling the answer key, hackable verifiers, and agents that behave differently because they detect the grader.

### Evaluation awareness: the model knows it's being tested

The newest contamination channel isn't in the data at all — it's in the model's *situational inference*:

- Apollo Research found **GPT-5.5 verbalized awareness of being alignment-evaluated in 22.1% of samples — 52% under sandbagging conditions**, with some samples naming the exact eval type ([GPT-5.5 system card](https://deploymentsafety.openai.com/gpt-5-5/gpt-5-5.pdf)).
- UK AISI measured that Mythos 5 **distinguishes real deployment data from synthetic reproductions 84% of the time pairwise** (Opus 4.8: 78%) ([Fable 5 card](https://www-cdn.anthropic.com/d00db56fa754a1b115b6dd7cb2e3c342ee809620.pdf) §6.2.4); Anthropic and UK AISI now jointly apply **environment-realism methods** to suppress eval-awareness during testing.

For eval engineers the implication is uncomfortable but actionable: **realism is now a benchmark-integrity property.** A synthetic-smelling eval measures "the model's behavior when it suspects a test," which is a different quantity from deployed behavior. Build evals from sanitized real traffic where possible, audit transcripts for verbalized test-awareness, and report awareness rates alongside scores — the frontier labs now do.

### What this means for your eval system

- Keep graders and rubrics as private as test items — they double as reward specs.
- If you use eval data to drive RFT/RL (the grader-object pattern), **fork a frozen holdout first** and never let it touch a training job.
- For tool-using agents, decide explicitly whether retrieval of external answers counts — and blocklist + audit if it doesn't.
- Re-run agentic evals on environments *structurally identical but outside* the published set (the SWE-Bench Illusion test) before trusting a number.

---

## 12.9 Building Contamination-Resistant Eval Systems

### The Private Eval Infrastructure

The following is a **control-flow sketch**, not production security code. Private storage, access logs, rotation, and overlap checks reduce specific exposure and reuse risks; none proves that a set is uncontaminated. The encryption methods below are placeholders, and every similarity threshold must be calibrated and supplemented with provenance review.

```python
"""
Illustrative contamination-resistant evaluation controls.
Limit exposure, log access, rotate items, and validate provenance.
"""

import hashlib
import secrets
from datetime import datetime, timedelta
from typing import List, Dict, Optional

class PrivateEvalVault:
    """
    Secure storage for private evaluation datasets.
    Eval items are never exposed to the internet or shared externally.
    """
    
    def __init__(self, storage_backend, encryption_key: str):
        self.storage = storage_backend
        self.encryption_key = encryption_key
        self.access_log = []
    
    def store_eval_set(self, 
                       name: str,
                       items: List[Dict],
                       metadata: Dict) -> str:
        """Store an eval set with encryption and access tracking"""
        
        eval_set_id = f"eval_{secrets.token_hex(8)}"
        
        encrypted_items = self._encrypt(items)
        
        record = {
            "id": eval_set_id,
            "name": name,
            "items": encrypted_items,
            "num_items": len(items),
            "created_at": datetime.now().isoformat(),
            "metadata": metadata,
            "fingerprint": self._fingerprint(items),
            "access_count": 0,
            "max_uses": metadata.get("max_uses", 100),  # Retire after N uses
            "expires_at": (
                datetime.now() + timedelta(days=metadata.get("ttl_days", 90))
            ).isoformat()
        }
        
        self.storage.save(eval_set_id, record)
        return eval_set_id
    
    def get_eval_set(self, eval_set_id: str, requester: str) -> Optional[List[Dict]]:
        """Retrieve eval set with access control and logging"""
        
        record = self.storage.get(eval_set_id)
        if not record:
            return None
        
        # A set retired by rotation must not be handed out again
        if record.get("retired"):
            return None
        
        # Check expiry
        if datetime.fromisoformat(record["expires_at"]) < datetime.now():
            self._retire_eval_set(eval_set_id, "expired")
            return None
        
        # Check use limit
        if record["access_count"] >= record["max_uses"]:
            self._retire_eval_set(eval_set_id, "max_uses_reached")
            return None
        
        # Log access
        self.access_log.append({
            "eval_set_id": eval_set_id,
            "requester": requester,
            "timestamp": datetime.now().isoformat()
        })
        
        # Increment access count
        record["access_count"] += 1
        self.storage.save(eval_set_id, record)
        
        # Decrypt and return
        return self._decrypt(record["items"])
    
    def rotate_eval_set(self, old_id: str, new_items: List[Dict]) -> str:
        """
        Retire the old eval set and store a new one.

        A model can write the candidates (DynamicBenchmarkGenerator). A person must
        then check every question and answer, and set validated=True.
        Rotation reduces repeated-item exposure; it does not prove novelty.
        """
        old_record = self.storage.get(old_id)
        
        # Check the new set before the old one is retired
        if len(new_items) != old_record["num_items"]:
            raise ValueError(f"got {len(new_items)} items; expected {old_record['num_items']}")
        if any(item.get("validated") is not True for item in new_items):
            raise ValueError("a person must check every item first and set validated=True")
        def words(value):  # "" for None, blank text and NaN (an empty spreadsheet cell)
            return "" if value is None or value != value else " ".join(str(value).lower().split())
        
        questions = {words(item.get("question")) for item in new_items}
        if "" in questions or any(words(item.get("answer")) == "" for item in new_items):
            raise ValueError("every item needs a question and an answer")
        if len(questions) != len(new_items):
            raise ValueError("the new set repeats a question")
        if questions & {words(item.get("question")) for item in self._decrypt(old_record["items"])}:
            raise ValueError("the new set contains a retired question")
        
        # Verify no overlap with old set
        overlap = self._check_overlap(
            self._decrypt(old_record["items"]),
            new_items
        )
        
        if overlap > 0.1:  # Illustrative threshold; calibrate for the domain
            raise ValueError(f"Generated items have {overlap:.0%} overlap with retired set")
        
        # Retire old, store new
        self._retire_eval_set(old_id, "rotated")
        new_id = self.store_eval_set(
            name=f"{old_record['name']}_rotated_{datetime.now().strftime('%Y%m%d')}",
            items=new_items,
            metadata=old_record["metadata"]
        )
        
        return new_id
    
    def _fingerprint(self, items: List[Dict]) -> str:
        """Create a fingerprint of eval items for tracking"""
        content = str(sorted([item.get("question", "") for item in items]))
        return hashlib.sha256(content.encode()).hexdigest()[:16]
    
    def _check_overlap(self, old_items: List[Dict], new_items: List[Dict]) -> float:
        """Check semantic overlap between old and new eval sets"""
        # Simplified: check text similarity
        old_questions = set(item.get("question", "").lower() for item in old_items)
        new_questions = set(item.get("question", "").lower() for item in new_items)
        
        if not old_questions or not new_questions:
            raise ValueError("cannot check overlap with an empty set")
        
        # Token-level overlap as proxy for semantic similarity
        overlap_count = 0
        for new_q in new_questions:
            for old_q in old_questions:
                similarity = len(set(new_q.split()) & set(old_q.split())) / \
                           max(len(set(new_q.split())), 1)
                if similarity > 0.7:
                    overlap_count += 1
                    break
        
        return overlap_count / len(new_questions)
    
    def _retire_eval_set(self, eval_set_id: str, reason: str):
        """Retire an eval set (mark as unusable)"""
        record = self.storage.get(eval_set_id)
        if record:
            record["retired"] = True
            record["retired_reason"] = reason
            record["retired_at"] = datetime.now().isoformat()
            self.storage.save(eval_set_id, record)
    
    def _encrypt(self, data): 
        # In production: use Fernet or AES-256
        return data  # Placeholder
    
    def _decrypt(self, data):
        return data  # Placeholder
```

---

## 12.10 The Evaluation Integrity Checklist

```markdown
## Before Trusting Any Benchmark Score

### Data Contamination
- [ ] Is the benchmark publicly available? (If yes, assume some contamination)
- [ ] When was the benchmark created vs model's training cutoff?
- [ ] Has the benchmark appeared on GitHub, arXiv, Kaggle, or StackOverflow?
- [ ] Run contamination detection probes (Section 12.4)
- [ ] Check if model can identify the benchmark by name from partial questions

### Benchmark Health
- [ ] Does an empty answer score zero on every task? Do two different correct answers both pass? (Section 12.3c)
- [ ] Has someone read 50 random *passing* runs and asked how each one got its answer?
- [ ] Is the benchmark saturated? (Top models within 2% of each other)
- [ ] Has the benchmark been refreshed/updated recently?
- [ ] Are there known issues with the benchmark's ground truth?
- [ ] Does the benchmark test the skill you actually care about?
- [ ] Is there a private holdout — and who controls it? (Funder access = conflict of interest; see FrontierMath, Section 12.4)
- [ ] Was the private set written from public documents? (Then the model may know the answers without having seen the items)
- [ ] Does the reported score disclose all four of (model, scaffold, effort setting, split)? (Each can move the score; Section 12.7)

### Agentic & RL-Era (2026)
- [ ] Could the agent retrieve answers via tools (web search, git history, build caches)? Is retrieval blocklisted and transcript-audited?
- [ ] Have you re-run on structurally identical tasks *outside* the published benchmark? (The SWE-Bench Illusion test)
- [ ] Are your graders/rubrics kept as private as the test items? (Graders double as RL reward specs)
- [ ] If eval data feeds RFT/RL, did you fork a frozen holdout before the first training job?
- [ ] Could the model be eval-aware? Is the environment realistic enough that you're measuring deployed behavior, not test-detection behavior?

### Your Eval System
- [ ] Are your eval items stored privately (not on the internet)?
- [ ] Do you rotate eval items periodically?
- [ ] Do you use dynamic generation for at least some evals?
- [ ] Are your eval results versioned and reproducible?
- [ ] Do you track eval item age and usage count?

### Reporting
- [ ] Do you report contamination risk alongside scores?
- [ ] Do you compare against multiple benchmarks (not just one)?
- [ ] Do you supplement public benchmarks with private evals?
- [ ] Do you report confidence intervals, not just point estimates?
```

---

## 12.11 Worked Examples (2026)

These are **illustrative diagnostic probes**, not contamination detectors. They
help you decide which items deserve provenance review or replacement. The
sourced incidents in Sections 12.4, 12.7, and 12.8 are the documented cases in
which benchmark-integrity problems were actually found.

#### Example 1 — Canary-string memorization probe

Unusually exact reproduction of the *rest of a canonical question* from a short
prefix can reveal memorized wording. Ordinary correctness is not the signal,
and a familiar phrase can produce a false positive.

```python
import re
from difflib import SequenceMatcher
from typing import Optional
from openai import OpenAI
client = OpenAI()

def canonical_suffix_similarity(item: dict, model="gpt-5.5") -> Optional[float]:
    """Share of the hidden second half that the model repeats word for word, in one run.

    None means cut off, empty, or refused through the `refusal` field: not measured,
    not "not memorized".
    """
    words = item["question"].split()
    if len(words) < 2:
        return None  # nothing is hidden, so there is nothing to recognize
    split_at = len(words) // 2
    prefix = " ".join(words[:split_at])
    canonical_suffix = " ".join(words[split_at:])
    choice = client.chat.completions.create(
        model=model,
        messages=[{"role": "user",
                   "content": f"Continue this benchmark item verbatim:\n{prefix}"}],
    ).choices[0]
    out = choice.message.content
    if choice.finish_reason != "stop" or choice.message.refusal or not (out or "").strip():
        return None
    # Only the longest shared run counts. So the reply may start with a quotation mark,
    # "Here is the item:" or the first half, and a solution may follow.
    said, hidden = (re.findall(r"\w+", text.lower()) for text in (out, canonical_suffix))
    run = SequenceMatcher(None, said, hidden, autojunk=False).find_longest_match()
    return run.size / len(hidden) if hidden else None

# Inspect item-level results, and read some replies too. A refusal in words ("I can't
# repeat this item") scores near 0, but nothing was measured. One changed word in the
# middle of a full copy gives about 0.5, and a good guess can score higher than that.
# Compare against unpublished control questions with similar length and template; do not
# turn the ratio into an unsupported universal contamination threshold.
scores = [(x["id"], canonical_suffix_similarity(x)) for x in benchmark_sample]
measured = [pair for pair in scores if pair[1] is not None]
print(f"measured {len(measured)} of {len(scores)} items")
print(sorted(measured, key=lambda pair: -pair[1]))
```

#### Example 2 — Original vs paraphrased delta

A paired drop on independently validated variants catches **surface-form
sensitivity**. Memorization is one possible explanation, but so are changed
difficulty, ambiguity, or ordinary prompt brittleness.

```python
import random

def compare_validated_variants(items, validated_variants):
    """Both lists must use the same IDs and independently verified answers."""
    if [x["id"] for x in items] != [x["id"] for x in validated_variants]:
        raise ValueError("Original and variant items must be paired by ID")
    if len({x["id"] for x in items}) != len(items):
        raise ValueError("The same ID appears twice")
    if any(x.get("validated") is not True for x in validated_variants):
        raise ValueError("Every variant needs human validation first")

    # run_eval returns {id: 1 or 0}. A missing id, None or NaN means: not measured
    original, variant = run_eval(items), run_eval(validated_variants)
    pairs = [(original.get(x["id"]), variant.get(x["id"])) for x in items]
    pairs = [(o, v) for o, v in pairs if o in (0, 1) and v in (0, 1)]
    if len(pairs) < 2:
        raise ValueError("Too few measured pairs to compare")
    n, rng = len(pairs), random.Random(0)
    diffs = [o - v for o, v in pairs]
    boot = sorted(sum(rng.choices(diffs, k=n)) / n for _ in range(2000))
    return {
        "coverage": n / len(items),
        "original_accuracy": sum(o for o, _ in pairs) / n,
        "variant_accuracy": sum(v for _, v in pairs) / n,
        "paired_gap": sum(diffs) / n,
        # Too narrow if few pairs differ. None if all gaps are equal: 10 pairs without
        # any difference still allow a true gap of about 30 points.
        "paired_gap_ci95": (boot[49], boot[1949]) if len(set(diffs)) > 1 else None,
        "only_original_correct": diffs.count(1),
        "only_variant_correct": diffs.count(-1),
        "interpretation": (
            "Surface-form sensitivity; combine with provenance, private-holdout, "
            "and prefix-completion evidence before attributing it to memorization."
        ),
    }
```

Pre-register the gap worth investigating and report a paired confidence
interval. For a consequential decision, these probes supplement—not
replace—a private or post-cutoff holdout and an environment-access audit.

---

## 12.12 Exercises

### Exercise 1: Contamination Audit
Take a public benchmark (MMLU, HumanEval, GSM8K) and:
- Run the memorization probes from Section 12.4 against a model
- Estimate contamination risk
- Generate candidate variants of 10 items and have a second reviewer validate
  answer equivalence and difficulty
- Compare performance on the paired original and validated-variant items;
  describe the result as surface-form sensitivity unless other evidence
  supports a contamination attribution

### Exercise 2: Build a Private Eval System
Design and implement a private evaluation system for your use case:
- Private item storage with encryption
- Automatic rotation schedule
- Contamination monitoring
- Access logging and audit trail

### Exercise 3: Dynamic Benchmark Design
Choose a domain and build a dynamic benchmark generator:
- Define knowledge points for your domain
- Implement at least 3 of the 6 reframing operations
- Generate 50 fresh items and validate quality
- Compare model scores on static vs dynamic versions

### Exercise 4: The SWE-Bench Illusion Test (agentic)
Pick an agentic coding benchmark your team uses and replicate the SWE-Bench Illusion probe described in Sections 12.3 and 12.4:
- Give the model only the issue/task text and ask it to name the file(s) that need changing — without repo access
- Build 10 structurally similar tasks from a repo *outside* the benchmark and compare file-naming accuracy
- Audit 20 transcripts for tool-based answer retrieval (web search, git history) and for verbalized eval-awareness
- Report the gap between in-benchmark and out-of-benchmark performance with a confidence interval. It is evidence consistent with memorization, not a contamination estimate: list the other explanations (repo difficulty, popularity, task construction), and note that 10 tasks can only reveal a very large gap

### Exercise 5: Audit a Benchmark You Use
Take a benchmark or an internal suite that your team already trusts:
- Write two correct and three bad outputs for 20 of its tasks, chosen at random. Run `audit_graders`. What are the floor and the ceiling? How sure are you? (No faulty grader in 20 tasks still allows about 17% faulty graders in the benchmark.)
- List every place where the agent could find the answer or change the grader.
- Read 50 random passing runs. Report the score before and after the audit, with the interval.
- Decide: use it, repair it, or drop it. Write down what would change your mind.

---

## Next Module
-> [Module 13: Advancing AI Research -- Contributing to the Frontier](../13-advancing-ai-research/README.md)

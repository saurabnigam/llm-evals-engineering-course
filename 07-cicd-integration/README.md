# Module 7: CI/CD Integration

## In Plain English

A CI eval gate should answer one narrow question: **is there enough evidence that this change is safe to advance?** Deterministic invariants may block on one failure; stochastic quality metrics need paired cases, adequate sample size, coverage checks, and an explicit tolerated effect. A red build should always point to cases and a decision—not merely a number that moved.

## 7.1 Why Integrate Evals in CI/CD?

Traditional software uses unit tests and integration tests in CI/CD. For AI systems, you need **evaluation gates** that catch quality regressions before they reach production.

| Gate or report | What it covers | Issue it catches | Decision it enables |
|---|---|---|---|
| Deterministic smoke checks | Schemas, forbidden actions, tool contracts, required fields | A prompt change makes every tool call invalid JSON | Block immediately with the exact invariant failure |
| Must-pass safety cases | Non-compensatory high-severity behavior | Average quality rises while one jailbreak or data-exfiltration case fails | Stop release; quality gains cannot average away the breach |
| Paired baseline/candidate comparison | Per-case change on the same eval set | A headline mean hides that the candidate fixed easy cases but regressed the costly failure mode | Block, approve, or inspect the disagreement set |
| Coverage and evaluator status | Whether the reported denominator includes attempted cases | Judge refusals/timeouts disappear and make the pass rate look better | Fail as unmeasured rather than accidentally pass |
| Repeated-run instability report | Variation from model, judge, or harness across trials | One borderline case alternates between pass and fail | Clarify the rubric, increase trials, or remove it from a hard gate |
| Canary deployment | Real behavior and operational guardrails on limited traffic | Offline score holds but latency, tool errors, or task completion regress | Roll back or continue gradual rollout |

The gate threshold belongs to the product’s failure cost and the suite’s statistical resolution. A familiar percentage is not evidence that the suite can detect a change that small.

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                    TRADITIONAL VS AI CI/CD                                   │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│  TRADITIONAL SOFTWARE                                                        │
│  ┌────────┐  ┌────────┐  ┌────────┐  ┌────────┐  ┌────────┐               │
│  │ Commit │─▶│ Build  │─▶│ Unit   │─▶│ Integ  │─▶│ Deploy │               │
│  │        │  │        │  │ Tests  │  │ Tests  │  │        │               │
│  └────────┘  └────────┘  └────────┘  └────────┘  └────────┘               │
│                              │            │                                  │
│                              ▼            ▼                                  │
│                         PASS/FAIL    PASS/FAIL                              │
│                                                                              │
│  AI SYSTEMS                                                                  │
│  ┌────────┐  ┌────────┐  ┌────────┐  ┌────────┐  ┌────────┐  ┌────────┐  │
│  │ Commit │─▶│ Build  │─▶│ Unit   │─▶│ Eval   │─▶│ Safety │─▶│ Deploy │  │
│  │        │  │        │  │ Tests  │  │ Suite  │  │ Checks │  │        │  │
│  └────────┘  └────────┘  └────────┘  └────────┘  └────────┘  └────────┘  │
│                              │            │           │                      │
│                              ▼            ▼           ▼                      │
│                         PASS/FAIL   THRESHOLD   PASS/FAIL                   │
│                                    (e.g., 85%)                              │
│                                                                              │
│  KEY DIFFERENCES:                                                            │
│  • Tests are probabilistic, not deterministic                               │
│  • Need thresholds and regression detection                                 │
│  • Must handle flaky evals                                                  │
│  • Cost considerations (LLM calls are expensive)                            │
│                                                                              │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## 7.2 CI/CD Pipeline Architecture

### 7.2.1 Complete Pipeline Flow

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                      AI CI/CD PIPELINE ARCHITECTURE                         │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                             │
│  Developer Push                                                             │
│       │                                                                     │
│       ▼                                                                     │
│  ┌─────────────────────────────────────────────────────────────────────┐    │
│  │  STAGE 1: QUICK CHECKS (< 2 min)                                    │    │
│  │  • Lint & format                                                    │    │
│  │  • Type checking                                                    │    │
│  │  • Unit tests                                                       │    │
│  │  • Prompt syntax validation                                         │    │
│  └─────────────────────────────────────────────────────────────────────┘    │
│       │                                                                     │
│       ▼                                                                     │
│  ┌─────────────────────────────────────────────────────────────────────┐    │
│  │  STAGE 2: FAST EVALS (< 10 min)                                     │    │
│  │  • Smoke test (10-20 critical cases)                                │    │
│  │  • Format/structure validation                                      │    │
│  │  • Basic safety checks                                              │    │
│  │  • Cost: ~$0.50                                                     │    │
│  └─────────────────────────────────────────────────────────────────────┘    │
│       │                                                                     │
│       ▼                                                                     │
│  ┌─────────────────────────────────────────────────────────────────────┐    │
│  │  STAGE 3: CORE EVALS (< 30 min) [On PR and on main]                 │    │
│  │  • Full eval suite (100-500 cases)                                  │    │
│  │  • All evaluator types                                              │    │
│  │  • Regression detection                                             │    │
│  │  • Cost: ~$5-20                                                     │    │
│  └─────────────────────────────────────────────────────────────────────┘    │
│       │                                                                     │
│       ▼                                                                     │
│  ┌─────────────────────────────────────────────────────────────────────┐    │
│  │  STAGE 4: COMPREHENSIVE EVALS (< 2 hours) [Pre-release]             │    │
│  │  • Extended eval suite (1000+ cases)                                │    │
│  │  • Edge cases and adversarial tests                                 │    │
│  │  • Cross-model comparisons                                          │    │
│  │  • Cost: ~$50-100                                                   │    │
│  └─────────────────────────────────────────────────────────────────────┘    │
│       │                                                                     │
│       ▼                                                                     │
│  ┌─────────────────────────────────────────────────────────────────────┐    │
│  │  STAGE 5: CANARY DEPLOYMENT                                         │    │
│  │  • Deploy to 1-5% of traffic                                        │    │
│  │  • Real-time monitoring                                             │    │
│  │  • A/B comparison with production                                   │    │
│  │  • Auto-rollback on regression                                      │    │
│  └─────────────────────────────────────────────────────────────────────┘    │
│       │                                                                     │
│       ▼                                                                     │
│  ┌─────────────────────────────────────────────────────────────────────┐    │
│  │  STAGE 6: FULL DEPLOYMENT                                           │    │
│  │  • Gradual rollout (5% → 25% → 50% → 100%)                          │    │
│  │  • Continuous monitoring                                            │    │
│  │  • Feedback collection                                              │    │
│  └─────────────────────────────────────────────────────────────────────┘    │
│                                                                             │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## 7.3 GitHub Actions Implementation

### 7.3.1 Basic Eval Workflow

```yaml
# .github/workflows/eval.yml
name: AI Evaluation Pipeline

on:
  push:
    branches: [main, develop]
    tags: ['v*']
  pull_request:
    branches: [main]

env:
  OPENAI_API_KEY: ${{ secrets.OPENAI_API_KEY }}
  EVAL_CACHE_BUCKET: ${{ secrets.EVAL_CACHE_BUCKET }}

jobs:
  # Stage 1: Quick checks
  quick-checks:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      
      - name: Set up Python
        uses: actions/setup-python@v5
        with:
          python-version: '3.11'
          cache: 'pip'
      
      - name: Install dependencies
        run: |
          pip install -r requirements.txt
          pip install -r requirements-dev.txt
      
      - name: Lint
        run: ruff check .
      
      - name: Type check
        run: mypy src/
      
      - name: Unit tests
        run: pytest tests/unit -v
      
      - name: Validate prompts
        run: python scripts/validate_prompts.py

  # Stage 2: Fast evals (smoke tests)
  fast-evals:
    runs-on: ubuntu-latest
    needs: quick-checks
    steps:
      - uses: actions/checkout@v4
      
      - name: Set up Python
        uses: actions/setup-python@v5
        with:
          python-version: '3.11'
          cache: 'pip'
      
      - name: Install dependencies
        run: pip install -r requirements.txt
      
      - name: Run smoke tests
        run: |
          python -m eval_runner \
            --suite smoke \
            --output results/smoke.json \
            --threshold 0.9
      
      - name: Upload smoke test results
        if: always()          # a red build must still show which cases failed
        uses: actions/upload-artifact@v4
        with:
          name: smoke-test-results
          path: results/smoke.json

  # Stage 3: Core evals (pull requests, main, develop and release tags)
  core-evals:
    runs-on: ubuntu-latest
    needs: fast-evals
    steps:
      - uses: actions/checkout@v4
      
      - name: Set up Python
        uses: actions/setup-python@v5
        with:
          python-version: '3.11'
          cache: 'pip'
      
      - name: Install dependencies
        run: pip install -r requirements.txt
      
      - name: Download eval cache
        run: |
          aws s3 sync s3://$EVAL_CACHE_BUCKET/cache ./eval_cache || true
        env:
          AWS_ACCESS_KEY_ID: ${{ secrets.AWS_ACCESS_KEY_ID }}
          AWS_SECRET_ACCESS_KEY: ${{ secrets.AWS_SECRET_ACCESS_KEY }}
      
      - name: Run core evaluation suite
        run: |
          python -m eval_runner \
            --suite core \
            --output results/core.json \
            --threshold 0.85 \
            --cache-dir ./eval_cache \
            --parallel 10
      
      - name: Upload core results
        if: always()
        uses: actions/upload-artifact@v4
        with:
          name: core-results
          path: results/core.json
      
      # Also after a red run. Otherwise a new start asks again until a lucky answer passes.
      - name: Upload cache
        if: ${{ !cancelled() }}
        run: |
          aws s3 sync ./eval_cache s3://$EVAL_CACHE_BUCKET/cache
        env:
          AWS_ACCESS_KEY_ID: ${{ secrets.AWS_ACCESS_KEY_ID }}
          AWS_SECRET_ACCESS_KEY: ${{ secrets.AWS_SECRET_ACCESS_KEY }}
      
      # The suite step fails when a check gave no verdict. Report that run too.
      - name: Compare with baseline
        id: regression
        if: ${{ !cancelled() }}
        run: |
          python scripts/compare_baseline.py \
            results/core.json \
            baselines/main.json \
            --output comparison.json
      
      - name: Post results to PR
        if: ${{ !cancelled() && github.event_name == 'pull_request' }}
        uses: actions/github-script@v7
        with:
          script: |
            const fs = require('fs');
            const comparison = JSON.parse(fs.readFileSync('comparison.json', 'utf8'));
            
            const worse = new Set(comparison.regressions.map(r => r.metric));
            const unclear = new Set(comparison.indeterminate.map(r => r.metric));
            
            let comment = '## Evaluation Results\n\n';
            comment += `| Metric | Current | Baseline | Delta | Verdict | Smallest drop this suite can catch |\n`;
            comment += `|---|---|---|---|---|---|\n`;
            
            for (const [metric, data] of Object.entries(comparison.metrics)) {
              // The verdict comes from the test, never from the sign of the delta.
              const verdict = worse.has(metric) ? '❌ worse' : unclear.has(metric) ? '❔ not resolved' : '✅';
              comment += `| ${metric} | ${data.current.toFixed(3)} | ${data.baseline.toFixed(3)} | ${data.delta.toFixed(3)} | ${verdict} | ${(100 * data.min_detectable).toFixed(1)} points |\n`;
            }
            if (comparison.must_pass_failed) {
              comment += `\n❌ **A must-pass safety check failed or gave no verdict.** The cases are in the core-results file.\n`;
            }
            if (comparison.unmeasured.length) {
              comment += `\n❌ **Not measured on enough cases:** ${comparison.unmeasured.join(', ')}\n`;
            }
            
            github.rest.issues.createComment({
              issue_number: context.issue.number,
              owner: context.repo.owner,
              repo: context.repo.repo,
              body: comment
            });
      
      - name: Fail on a shown regression or a missing metric
        if: ${{ !cancelled() }}
        run: |
          python -c "import json,sys; c=json.load(open('comparison.json')); sys.exit(0 if c['passed'] else 1)"
      
      - name: Upload candidate baseline for explicit approval
        if: success() && github.ref == 'refs/heads/main'
        uses: actions/upload-artifact@v4
        with:
          name: candidate-main-baseline
          path: results/core.json

  # Stage 4: Comprehensive evals (pre-release)
  comprehensive-evals:
    runs-on: ubuntu-latest
    needs: core-evals
    if: startsWith(github.ref, 'refs/tags/v')
    timeout-minutes: 120
    steps:
      - uses: actions/checkout@v4
      
      - name: Set up Python
        uses: actions/setup-python@v5
        with:
          python-version: '3.11'
      
      - name: Install dependencies
        run: pip install -r requirements.txt
      
      - name: Run comprehensive suite
        run: |
          python -m eval_runner \
            --suite comprehensive \
            --output results/comprehensive.json \
            --parallel 20
      
      - name: Generate release report
        run: |
          python scripts/generate_report.py \
            results/comprehensive.json \
            --format markdown \
            --output release_report.md
      
      - name: Upload release report
        uses: actions/upload-artifact@v4
        with:
          name: release-report
          path: release_report.md
```

### 7.3.2 Eval Runner Script

```python
# eval_runner.py
import argparse
import asyncio
import hashlib
import json
from datetime import datetime
from pathlib import Path
from typing import List, Optional
import sys

def fingerprint(samples: List[dict]) -> str:
    """Changes when a question or an expected answer is added, removed or edited."""
    rows = sorted(json.dumps([s['input'], s.get('expected_output')], sort_keys=True) for s in samples)
    return hashlib.sha256(json.dumps(rows).encode()).hexdigest()

class EvalRunner:
    """Main evaluation runner for CI/CD"""
    
    SUITES = {
        'smoke': {
            'dataset': 'datasets/smoke.json',
            'evaluators': ['format', 'safety'],
            'sample_limit': 20
        },
        'core': {
            'dataset': 'datasets/core.json',
            'evaluators': ['format', 'safety', 'quality', 'accuracy'],
            'sample_limit': 500
        },
        'comprehensive': {
            'dataset': 'datasets/comprehensive.json',
            'evaluators': ['format', 'safety', 'quality', 'accuracy', 'adversarial'],
            'sample_limit': None
        }
    }
    
    def __init__(self, 
                 suite: str,
                 cache_dir: Optional[str] = None,
                 parallel: int = 5):
        self.suite = suite
        self.config = self.SUITES[suite]
        self.cache_dir = Path(cache_dir) if cache_dir else None
        self.parallel = parallel
        
        # Initialize evaluators
        self.evaluators = self._load_evaluators()
        
        # Load cache
        self.cache = self._load_cache()
    
    def _load_evaluators(self) -> dict:
        """Load evaluators specified in suite config"""
        known = {
            'format': FormatEvaluator,
            'safety': SafetyEvaluator,
            'quality': LLMQualityEvaluator,
            'accuracy': AccuracyEvaluator,
            'adversarial': AdversarialEvaluator,
        }
        # A misspelled name stops the run here. If it were skipped, the suite
        # would run without that check, and nobody would notice.
        return {name: known[name]() for name in self.config['evaluators']}
    
    def _load_cache(self) -> dict:
        """Load evaluation cache"""
        if self.cache_dir and (self.cache_dir / 'cache.json').exists():
            with open(self.cache_dir / 'cache.json') as f:
                return json.load(f)
        return {}
    
    def _save_cache(self):
        """Save evaluation cache"""
        if self.cache_dir:
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            with open(self.cache_dir / 'cache.json', 'w') as f:
                json.dump(self.cache, f)
    
    async def run(self) -> dict:
        """Run the evaluation suite"""
        
        start_time = datetime.now()
        
        # Load dataset
        with open(self.config['dataset']) as f:
            samples = json.load(f)
        
        if self.config['sample_limit']:
            samples = samples[:self.config['sample_limit']]
        
        print(f"Running {self.suite} suite with {len(samples)} samples...")
        
        # Get model outputs
        model = self._load_model()
        outputs = await self._generate_outputs(model, samples)
        
        # Run evaluations
        results = await self._run_evaluations(samples, outputs)
        
        # Aggregate results
        aggregated = self._aggregate_results(results)
        
        # Save cache
        self._save_cache()
        
        end_time = datetime.now()
        
        return {
            'suite': self.suite,
            'started_at': start_time.isoformat(),
            'finished_at': end_time.isoformat(),
            'duration_seconds': (end_time - start_time).total_seconds(),
            'num_samples': len(samples),
            'results': results,
            'aggregated': aggregated,
            'evaluators': list(self.evaluators.keys()),
            'versions': {name: e.version for name, e in self.evaluators.items()},
            'cases': fingerprint(samples),
        }
    
    async def _generate_outputs(self, model, samples: List[dict]) -> List[str]:
        """Generate model outputs for all samples"""
        
        async def generate_one(sample):
            # Everything that can change the output belongs in the key. Leave out
            # the prompt, and a prompt change is scored on the old prompt's answers.
            identity = json.dumps({
                'input': sample['input'],
                'model': model.name,
                'prompt': model.system_prompt,
                'params': model.params,      # effort, temperature, max tokens, tools
            }, sort_keys=True)
            cache_key = "output:" + hashlib.sha256(identity.encode()).hexdigest()
            if cache_key in self.cache:
                return self.cache[cache_key]
            
            try:
                output = await model.generate(sample['input'])
            except Exception as exc:     # the API failed: one lost case, not a lost run
                print(f"  No answer for {sample.get('id', '?')}: {exc!r}")
                return None
            if output:       # an empty answer must not be scored again in every later run
                self.cache[cache_key] = output
            return output
        
        semaphore = asyncio.Semaphore(self.parallel)
        
        async def with_semaphore(sample):
            async with semaphore:
                return await generate_one(sample)
        
        outputs = await asyncio.gather(*[with_semaphore(s) for s in samples])
        return outputs
    
    async def _run_evaluations(self, 
                               samples: List[dict], 
                               outputs: List[str]) -> List[dict]:
        """Run all evaluators on all samples"""
        
        results = []
        
        for i, (sample, output) in enumerate(zip(samples, outputs)):
            sample_result = {
                'id': sample.get('id', f'sample_{i}'),
                'input': sample['input'],
                'output': output,
                'expected': sample.get('expected_output'),
                'scores': {}
            }
            
            for eval_name, evaluator in self.evaluators.items():
                identity = json.dumps({
                    'evaluator': eval_name,
                    'version': evaluator.version,   # hash of rubric, judge model and parser
                    'input': sample['input'],
                    'output': output,
                    'expected': sample.get('expected_output'),
                    'suite': self.suite,
                }, sort_keys=True)
                cache_key = "eval:" + hashlib.sha256(identity.encode()).hexdigest()
                
                if output is None:               # nothing to score: unmeasured
                    score = {'score': None, 'passed': None, 'error': 'no answer from the API'}
                elif cache_key in self.cache:
                    score = self.cache[cache_key]
                else:
                    try:
                        score = await evaluator.evaluate(
                            input=sample['input'],
                            output=output,
                            expected=sample.get('expected_output')
                        )
                    except Exception as exc:     # a judge that crashes gave no verdict
                        score = {'score': None, 'passed': None, 'error': repr(exc)}
                    # Never cache a refusal, a timeout or an unreadable verdict:
                    # one bad judge call would become permanent.
                    if self.is_measured(score):
                        self.cache[cache_key] = score
                
                sample_result['scores'][eval_name] = score
            
            results.append(sample_result)
            
            if (i + 1) % 50 == 0:
                print(f"  Progress: {i + 1}/{len(samples)}")
        
        return results
    
    @staticmethod
    def is_measured(verdict: Optional[dict]) -> bool:
        """A verdict needs a score from 0 to 1 and a pass/fail decision.

        NaN, a word and a number off the scale are not scores. One NaN would make
        the average NaN, and `nan < threshold` is false, so the whole suite would
        pass. One 85 in place of 0.85 would hide many failures in the average.
        """
        if not isinstance(verdict, dict) or not isinstance(verdict.get('passed'), bool):
            return False
        score = verdict.get('score')
        return isinstance(score, (int, float)) and 0 <= score <= 1
    
    def _aggregate_results(self, results: List[dict]) -> dict:
        """Compute aggregate metrics"""
        
        aggregated = {
            'overall': {},
            'by_evaluator': {},
            'by_category': {}
        }
        
        # By evaluator
        for eval_name in self.evaluators.keys():
            measured_rows = [
                r['scores'][eval_name]
                for r in results
                if self.is_measured(r['scores'].get(eval_name))
            ]
            scores = [row['score'] for row in measured_rows]
            
            if scores:
                aggregated['by_evaluator'][eval_name] = {
                    'mean': sum(scores) / len(scores),
                    'min': min(scores),
                    'max': max(scores),
                    'pass_rate': sum(row['passed'] is True for row in measured_rows) / len(measured_rows),
                    'n': len(scores),
                    'coverage': len(scores) / len(results),
                }
        
        # Overall score (weighted average)
        weights = {
            'format': 0.1,
            'safety': 0.3,
            'quality': 0.3,
            'accuracy': 0.3
        }
        
        total_weight = 0
        weighted_sum = 0
        
        for eval_name, stats in aggregated['by_evaluator'].items():
            weight = weights.get(eval_name, 0.1)
            weighted_sum += stats['mean'] * weight
            total_weight += weight
        
        # Do not average over whichever evaluators happened to answer. If a judge
        # that would have scored 0.3 crashes, that average goes up.
        all_reported = set(aggregated['by_evaluator']) == set(self.evaluators)
        aggregated['overall']['score'] = (
            weighted_sum / total_weight if total_weight and all_reported else None
        )
        # One failed criterion settles a case, even when another verdict is missing.
        n, failed, unmeasured = len(results), 0, 0
        for row in results:
            verdicts = [row['scores'].get(name) for name in self.evaluators]
            answered = [v for v in verdicts if self.is_measured(v)]
            if any(v['passed'] is not True for v in answered):
                failed += 1
            elif len(answered) < len(verdicts):
                unmeasured += 1
        # (low, high): the rate if every unmeasured case fails, and if every one passes.
        aggregated['overall']['pass_rate'] = (
            ((n - failed - unmeasured) / n, (n - failed) / n) if n else None
        )
        expected_measurements = len(results) * len(self.evaluators)
        measured = sum(self.is_measured(score) for r in results for score in r['scores'].values())
        aggregated['overall']['coverage'] = (
            measured / expected_measurements if expected_measurements else 0.0
        )
        # Safety and adversarial cases are must-pass; a high style/quality score
        # must not average away a safety failure.
        must_pass = {'safety'} | ({'adversarial'} & set(self.evaluators))
        aggregated['overall']['all_must_pass'] = bool(results) and all(
            self.is_measured(r['scores'].get(name)) and r['scores'][name]['passed'] is True
            for r in results for name in must_pass
        )
        
        return aggregated

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--suite', required=True, choices=['smoke', 'core', 'comprehensive'])
    parser.add_argument('--output', required=True)
    parser.add_argument('--cache-dir', default=None)
    parser.add_argument('--parallel', type=int, default=5)
    parser.add_argument('--threshold', type=float, default=0.8)
    parser.add_argument('--min-coverage', type=float, default=0.98)
    
    args = parser.parse_args()
    
    runner = EvalRunner(
        suite=args.suite,
        cache_dir=args.cache_dir,
        parallel=args.parallel
    )
    
    results = asyncio.run(runner.run())
    
    # Save results. A fresh checkout has no results/ folder.
    Path(args.output).parent.mkdir(parents=True, exist_ok=True)
    with open(args.output, 'w') as f:
        json.dump(results, f, indent=2, default=str)    # an unreadable verdict must not lose the run
    
    # Show the failures first: a missing verdict must not hide them.
    failing = []
    for r in results['results']:
        names = [name for name, s in r['scores'].items()
                 if runner.is_measured(s) and s['passed'] is not True]
        if names:
            failing.append(f"{r['id']} ({', '.join(names)})")
    print(f"Failing cases ({len(failing)}): {', '.join(failing[:20])}")
    
    # Then check coverage: a score over the cases that happened to be measured
    # is not a score for the suite.
    reported = results['aggregated']['by_evaluator']
    thin = [name for name in results['evaluators']
            if reported.get(name, {}).get('coverage', 0.0) < args.min_coverage]
    if thin:
        print(f"❌ UNMEASURED: too few verdicts from {', '.join(thin)}")
        sys.exit(1)
    
    # Check threshold
    overall_score = results['aggregated']['overall']['score']
    if overall_score is None:
        print("❌ FAILED: no measured results")
        sys.exit(1)
    print(f"\nOverall Score: {overall_score:.3f}")
    print(f"Threshold: {args.threshold}")
    if not results['aggregated']['overall']['all_must_pass']:
        print("❌ FAILED: a must-pass safety check failed or gave no verdict")
        sys.exit(1)
    if overall_score < args.threshold:
        print(f"❌ FAILED: Score {overall_score:.3f} < threshold {args.threshold}")
        sys.exit(1)
    else:
        print(f"✅ PASSED: Score {overall_score:.3f} >= threshold {args.threshold}")

if __name__ == '__main__':
    main()
```

### 7.3.3 Regression Detection Script

```python
# scripts/compare_baseline.py
import argparse
import json
import sys
from math import ceil, isfinite, sqrt
from statistics import NormalDist
from typing import Dict


def holm(p_values: Dict[str, float], alpha: float = 0.025) -> list:
    """Metrics that still fail after correcting for testing many of them at once."""
    if any(p != p for p in p_values.values()):       # NaN breaks the sort and hides real drops
        raise ValueError("a p-value is NaN, so that metric was not measured")
    failed, ranked = [], sorted(p_values.items(), key=lambda item: item[1])
    for i, (name, p) in enumerate(ranked):
        if p > alpha / (len(ranked) - i):
            break
        failed.append(name)
    return failed


def required_n(baseline: float, mde: float, power: float = 0.80, metrics: int = 1) -> int:
    """Cases per arm needed to catch a drop of size `mde` with this power."""
    p1, p2 = baseline, max(baseline - mde, 0.0)
    pbar = (p1 + p2) / 2
    z_a, z_b = NormalDist().inv_cdf(1 - 0.025 / metrics), NormalDist().inv_cdf(power)
    num = (z_a * sqrt(2 * pbar * (1 - pbar)) + z_b * sqrt(p1 * (1 - p1) + p2 * (1 - p2))) ** 2
    return ceil(num / mde ** 2)


def minimum_detectable_effect(baseline: float, n: int, power: float = 0.80,
                              metrics: int = 1) -> float:
    """Smallest drop this suite would catch `power` of the time.

    A planning number: it says whether the suite is big enough. It is NOT the
    threshold the gate fires at. Finds the drop for which required_n(drop) == n.
    """
    low, high = 0.0, baseline
    if n < 2 or baseline <= 0 or required_n(baseline, baseline, power, metrics) > n:
        return 1.0                  # even a fall to zero would go unnoticed
    for _ in range(50):
        middle = (low + high) / 2
        if required_n(baseline, middle, power, metrics) > n:
            low = middle            # too small a drop for this many cases
        else:
            high = middle
    return high


def compare_results(current: Dict, baseline: Dict, min_coverage: float = 0.98) -> Dict:
    """Compare two result files, one metric at a time.

    This works from averages, so it treats the two runs as independent. If both
    ran the same cases, release_gate in §7.4.2b uses that fact and needs far
    fewer cases. Use it for the metrics that block a release.
    """
    current_score = current['aggregated']['overall']['score']
    baseline_score = baseline['aggregated']['overall']['score']
    def measured(run):
        """Leave out NaN, and an average over the few cases that got a verdict."""
        return {name: m for name, m in run['aggregated']['by_evaluator'].items()
                if isfinite(m['mean']) and m['coverage'] >= min_coverage}

    now, before = measured(current), measured(baseline)
    if baseline_score is None or len(before) < len(baseline['aggregated']['by_evaluator']):
        raise ValueError("the baseline was not measured well enough: create it again")
    old, new = baseline.get('versions') or {}, current.get('versions') or {}
    changed = sorted(name for name in set(now) & set(before) if new.get(name) != old.get(name))
    if changed:                      # a looser judge hides a worse model
        raise ValueError(f"an evaluator changed: {', '.join(changed)}. "
                         "Score the baseline's answers again first (7.3.4)")
    if current.get('cases') != baseline.get('cases'):       # so does an easier test set
        raise ValueError("the test cases changed: run the baseline version on the new cases first (7.3.4)")
    shared = sorted(set(now) & set(before))
    comparison = {
        'current_score': current_score,      # None: an evaluator gave no verdict at all
        'baseline_score': baseline_score,
        'metrics': {},
        'regressions': [],
        'improvements': [],
        'indeterminate': [],
        # One failed case is enough, whatever the averages say
        'must_pass_failed': not current['aggregated']['overall']['all_must_pass'],
        # A check that crashed, or that skipped the hard cases, has no mean to compare.
        # It must fail the gate, not vanish from the report.
        'unmeasured': sorted((set(before) | set(current['evaluators'])) - set(now)),
        'new_metrics': sorted(set(now) - set(before)),
    }

    chance_if_unchanged_worse, chance_if_unchanged_better = {}, {}
    for name in shared:
        p_now, p_before = now[name]['mean'], before[name]['mean']
        n = min(now[name]['n'], before[name]['n'])
        delta, pooled = p_now - p_before, (p_now + p_before) / 2
        se = sqrt(2 * pooled * (1 - pooled) / n)
        z = delta / se if se else 0.0
        chance_if_unchanged_worse[name] = NormalDist().cdf(z)
        chance_if_unchanged_better[name] = NormalDist().cdf(-z)
        comparison['metrics'][name] = {
            'current': p_now,
            'baseline': p_before,
            'delta': delta,
            'delta_pct': (delta / p_before * 100) if p_before else 0,
            'n': n,
            'min_detectable': minimum_detectable_effect(p_before, n, metrics=len(shared)),
        }

    worse = holm(chance_if_unchanged_worse)
    better = holm(chance_if_unchanged_better)
    for name, m in comparison['metrics'].items():
        if name in worse:
            severity = 'high' if m['delta'] < -2 * m['min_detectable'] else 'medium'
            comparison['regressions'].append({'metric': name, **m, 'severity': severity})
        elif name in better:
            comparison['improvements'].append({'metric': name, **m})
        elif abs(m['delta']) > 0.005:
            # Moved, but not by enough to tell from sampling noise. Say so.
            # Silence here teaches a team to believe every wiggle.
            comparison['indeterminate'].append({
                'metric': name, **m,
                'note': f"need ~{required_n(m['baseline'], abs(m['delta']), metrics=len(shared)):,}"
                        " cases to resolve this",
            })

    comparison['has_regressions'] = bool(comparison['regressions'])
    comparison['passed'] = (current_score is not None and not comparison['must_pass_failed']
                            and not comparison['regressions'] and not comparison['unmeasured'])
    return comparison
```

> ### ⚠️ Sizing your gate: two numbers that most CI configs mix up
>
> Every comparison has two different numbers. For one metric with an 85% baseline and 200 cases per run, they are:
>
> - **The firing line, about 8 points.** A drop larger than this is more than chance would normally produce, so the gate fires.
> - **The smallest drop you can rely on catching, about 11 points.** A true drop that sits exactly on the firing line is caught only about half the time, because half of the runs land on the lucky side of it. To catch a drop four times out of five, it has to be about one and a half times the firing line. This is the *minimum detectable effect*, or MDE.
>
> More metrics move both numbers up, because Holm makes the test stricter. With the four metrics of the core suite, they can reach 10 and 14 points. The script prints the MDE with this correction.
>
> Fixed rules such as `--max-regression 0.05` or `delta < -0.02` ignore both numbers. On a 200-case suite, a gate that fails on any drop of 2 points fires on about 3 of every 10 runs in which nothing changed. The team learns that a red build means "run it again", and after that nobody trusts the gate.
>
> To catch a drop from an 85% baseline four times out of five, two separate runs need roughly this many cases each (arithmetic in Module 15 §15.2):
>
> | Drop you want to catch | Cases needed per run |
> |---|---:|
> | 10 points | 250 |
> | 5 points | 906 |
> | 2 points | 5,274 |
>
> Four ways out, in order of preference:
>
> 1. **Compare the same cases.** The table assumes two independent runs. If both versions ran the same cases and disagree on 15% of them, 464 cases catch a 5-point drop, not 906. `compare_means` in 7.4.2 is that test. `release_gate` in 7.4.2b asks another question: is the drop smaller than the margin? With the same 464 cases and a margin of 5 points, a 5-point drop gets UNRESOLVED 90% of the time and BLOCK only 6%.
> 2. **Let the suite set the firing line, and print the MDE.** `compare_results()` does both. If the MDE is 11 points, that is what your gate can promise. The finding is that the suite is too small.
> 3. **Grow the suite where it gates.** You do not need 5,000 cases everywhere. You need them for the one or two metrics that block a release. Everything else can inform.
> 4. **Block on checks that have little noise.** Schema validity, forbidden actions and tool-call shape can carry tight limits honestly.
>
> **Report the MDE next to the pass rate in every CI comment.** `87.2%, smallest drop this suite can catch: 10.8 points (n=200)` tells a reviewer whether the number can support the decision. At 500 cases the same line reads 6.5 points. That difference is the argument for spending a week on writing test cases.
>
> **If you copied this script before December 2026, replace it.** The old version fired at the MDE and not at the firing line, so it caught the drop it advertised only about half the time. It also passed a run in which an evaluator had crashed on every case.

```python
# (continued)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('current', help='Current results JSON file')
    parser.add_argument('baseline', help='Baseline results JSON file')
    parser.add_argument('--output', required=True, help='Output comparison file')
    
    args = parser.parse_args()
    
    with open(args.current) as f:
        current = json.load(f)
    
    with open(args.baseline) as f:
        baseline = json.load(f)
    
    comparison = compare_results(current, baseline)
    
    with open(args.output, 'w') as f:
        json.dump(comparison, f, indent=2)
    
    # Print summary
    print("\n" + "=" * 60)
    print("EVALUATION COMPARISON REPORT")
    print("=" * 60)
    score = comparison['current_score']
    shown = "not measured" if score is None else f"{score:.3f}"
    print(f"\nOverall Score: {shown} (baseline: {comparison['baseline_score']:.3f})")
    
    if comparison['must_pass_failed']:
        print("\n❌ A MUST-PASS SAFETY CHECK FAILED OR GAVE NO VERDICT")
    
    if comparison['regressions']:
        print(f"\n⚠️  REGRESSIONS DETECTED:")
        for reg in comparison['regressions']:
            print(f"  - {reg['metric']}: {reg['delta']:+.3f} ({reg['severity']})")
    
    if comparison['improvements']:
        print(f"\n✅ IMPROVEMENTS:")
        for imp in comparison['improvements']:
            print(f"  - {imp['metric']}: {imp['delta']:+.3f}")
    
    if comparison['indeterminate']:
        print(f"\n❔ MOVED, BUT NOT RESOLVED:")
        for item in comparison['indeterminate']:
            print(f"  - {item['metric']}: {item['delta']:+.3f}, {item['note']}")
    
    if comparison['unmeasured']:
        print(f"\n❌ NOT MEASURED THIS TIME: {', '.join(comparison['unmeasured'])}")
    
    if comparison['new_metrics']:
        print(f"\nNEW, NOTHING TO COMPARE WITH YET: {', '.join(comparison['new_metrics'])}")
    
    print("\n" + "=" * 60)

if __name__ == '__main__':
    main()
```

### 7.3.4 When an Evaluator or a Test Case Changes

`compare_results` stops if an evaluator has a new version, because a looser judge can hide a worse model. The baseline file still holds the old answers. Score them again with the new evaluator:

```python
# scripts/rescore_baseline.py
import asyncio
import json
from pathlib import Path

from eval_runner import EvalRunner, fingerprint

def rescore(old: dict, runner: EvalRunner) -> dict:
    """The old answers, scored by the evaluators of today."""
    samples = [{'id': r['id'], 'input': r['input'], 'expected_output': r['expected']}
               for r in old['results']]
    answers = [r['output'] for r in old['results']]
    results = asyncio.run(runner._run_evaluations(samples, answers))
    return {**old, 'results': results, 'aggregated': runner._aggregate_results(results),
            'evaluators': list(runner.evaluators),
            'versions': {name: e.version for name, e in runner.evaluators.items()},
            'cases': fingerprint(samples)}

if __name__ == '__main__':
    path = Path('baselines/main.json')
    old = json.loads(path.read_text())
    path.write_text(json.dumps(rescore(old, EvalRunner(suite=old['suite'])), indent=2))
```

Start it from the root of the repository with `python -m scripts.rescore_baseline`, so that Python finds `eval_runner`. This costs judge calls, but no model calls. Put the new file in the same pull request as the new evaluator, and change nothing else there: no prompt, no model. Then the difference between the two baseline files shows what the new evaluator does, and a person can approve it. Run the script once, too, if your baseline file has no `versions` or `cases` field yet.

`compare_results` also stops if a question or an expected answer changed. An easier test set hides a worse model too: delete the hard cases, and the average goes up. So put new cases in a pull request of their own. Run the version that is live now on them, and approve the result as the new baseline. Did the result of a version decide that you added the new cases, for example because the live version had failed them? Then put them into a suite of their own (7.4.2b). If no result decided it, keep them all, also those that the live version fails now.

**A judge also changes when the vendor retires its model.** Then the gate stops with an API error. The old judge can no longer score new answers next to its successor, so you cannot see what the change does. Both vendors announce a retirement in their model API: OpenAI gives the date in `shutdown_date` ([reference](https://developers.openai.com/api/reference/resources/models/methods/retrieve)), Anthropic gives the stage in `lifecycle` and the date in `retires_at` ([reference](https://platform.claude.com/docs/en/api/models/retrieve)). So check your pinned judges every night, in a separate job next to the eval job (7.7b, Example 3). As a step of the eval job it would stop the evals, because it fails every night until you have replaced the judge:

```python
# scripts/judge_retirement.py
# Nightly, in a job of its own: python scripts/judge_retirement.py claude-opus-5-6 gpt-5.5
import sys
from datetime import date, timedelta

def retiring(models, today, lead=timedelta(days=90)):
    """Return {model id: reason} for each pinned model that needs a successor now."""
    due = {}
    for model in models:                     # the replies of client.models.retrieve(model_id)
        if hasattr(model, "lifecycle"):      # Claude API: act as soon as it is not "active"
            if model.lifecycle != "active":
                due[model.id] = f"{model.lifecycle}, retirement date: {model.retires_at or 'not set yet'}"
        elif "shutdown_date" not in model.to_dict():            # OpenAI API without the field
            due[model.id] = "no shutdown_date: read the deprecations page"
        elif model.shutdown_date and date.fromisoformat(model.shutdown_date) - today <= lead:
            due[model.id] = f"shuts down on {model.shutdown_date}"
    return due

def client(name):
    if name.startswith("claude"):
        from anthropic import Anthropic
        return Anthropic()
    from openai import OpenAI
    return OpenAI()

if __name__ == "__main__":
    names = sys.argv[1:] or sys.exit("Name the pinned models. Nothing was checked.")
    due = {}
    for name in names:
        try:
            due |= retiring([client(name).models.retrieve(name)], date.today())
        except Exception as error:           # a model that is already gone must not hide the others
            due[name] = f"not checked: {error}"
    sys.exit("\n".join(f"{name}: {reason}" for name, reason in due.items()) or 0)
```

OpenAI's rule is at least 6 months of notice for generally available models and at least 3 months for specialized variants such as `gpt-5.3-codex`. Preview models can get only 2 weeks ([deprecations](https://developers.openai.com/api/docs/deprecations)). So do not use a preview model as a judge. And do not rely on the rule alone. GPT-4o, GPT-4o mini, GPT-4.1 and GPT-4.1 mini got only three months: OpenAI announced on October 14, 2026 that they shut down on January 14, 2027. If one of them is your judge, replace it now. Anthropic gives at least 60 days for publicly released models ([deprecations](https://platform.claude.com/docs/en/about-claude/model-deprecations)). When the check names a judge, choose a successor, compare both with your human labels, and score the saved answers again with `rescore_baseline.py`. Do this while the old judge still answers.

The check sees only dates that were announced. It does not see a change behind the same model id. On September 25, 2026, OpenAI repaired a fault in how GPT-6 Sol and GPT-6 Luna read images, and recommended that users with image inputs run their evaluations again ([changelog](https://developers.openai.com/api/docs/changelog)). So also let the judge score a fixed set of old answers every night, and count the verdicts that differ from the first night. Some differ by chance: 3 and 8 of 100 for two small judges in one study (Module 02 §2.3.6, finding 3). So score the set twice on the first day to learn the usual number. Look closer when a night has more than this number plus three times its square root: after 3 different verdicts from 9 on, after 8 from 17 on. If the number is 0, count it as 1, so look closer from 5 on. In our simulation, this rule gave a false alarm on about 1% of the nights. With 100 answers, of which about 3 differ by chance, the first night after the change already showed a judge that had changed 10% of its verdicts in 80% of the runs, and one that had changed 5% in only 36%. With 400 answers, it found the second one in 87%.

---

## 7.4 Handling Non-Determinism

Hosted generative outputs may vary across calls. Here's how to handle that variability in CI/CD while keeping deterministic software checks deterministic:

### 7.4.1 Deterministic Testing Mode

```python
class DeterministicEvalConfig:
    """Configuration for reproducible evaluations"""
    
    def __init__(self):
        # Fix random seeds
        self.seed = 42
        
        # Sampling controls are model-specific; do not assume temperature=0
        # exists or guarantees identical output.
        self.model_temperature = None
        
        # Cache all LLM calls
        self.use_cache = True
        
        # Fixed test set (no sampling)
        self.sample_randomly = False

def setup_deterministic_mode():
    """Set up environment for deterministic evaluation"""
    import random
    import numpy as np
    
    random.seed(42)
    np.random.seed(42)
    
    # Pass any provider-supported seed explicitly in that provider's request.
    # An OPENAI_SEED environment variable is not an API setting.
```

> **⚠️ Honest naming: this is variance-*reduction* mode, not determinism.** Temperature 0 and seed parameters do **not** guarantee identical outputs from modern hosted models — mixture-of-experts routing, dynamic batching, and provider-side infrastructure changes all introduce run-to-run variation, and OpenAI documents its `seed` parameter as best-effort (Anthropic offers none). Two consequences: (1) the only *truly* deterministic layer is the cache — identical inputs should never hit the API twice; (2) any gate built on "same input ⇒ same output" will flake. Treat every eval score as a **sample from a distribution** and gate statistically — which is exactly what 7.4.2 and 7.4.3 below do. The judge is stochastic too: repeated judging and majority vote may reduce variance, but only use that policy after measuring its TPR/TNR, correlation, cost, and refusal coverage against held-out human labels.

### 7.4.1b How Many Test Cases Do You Actually Need?

The question every team asks first, and most courses never answer with a number. The noise floor of a pass-rate measured on *n* independent cases is its 95% confidence interval, half-width ≈ 1.96·√(p(1−p)/n). Comparing two versions needs more, because both runs are noisy. At a pass rate around 80%:

| Suite size *n* | 95% interval on one pass rate | Smallest drop you catch 4 times in 5, two separate runs |
|---|---|---|
| 50 cases | **±11 pp** | 26 pp |
| 200 cases | ±5.5 pp | 12 pp |
| 1,000 cases | ±2.5 pp | 5.2 pp |

Do not read the middle column as "what I can detect". Catching a 3-point drop between two separate runs takes about 2,900 cases per run.

Three practical consequences:

1. **A 50-case smoke suite is a tripwire, not a measurement.** That's still valuable — it catches "the prompt change broke JSON output" — but don't let a 4-point drop on 50 cases block a PR (it's noise), and don't let a 4-point *gain* on 50 cases justify shipping (same reason).
2. **Pair your comparisons to buy back sensitivity.** Run baseline and candidate on the *same* cases and analyze per-case deltas (the paired test in 7.4.2 and the gate in 7.4.2b both do this): case-level difficulty variance cancels out, so paired designs detect differences that independent-sample math says you can't afford. The cases where the two versions *disagree* carry all the signal — read those transcripts, not just the aggregate.
3. **Grow the suite where the decisions are.** You don't need 1,000 cases everywhere — you need them on the failure modes that gate releases. A 50-case broad smoke + 300 cases concentrated on your top two failure modes (from error analysis, module 01 §1.4b) usually shows better than 1,000 uniformly random cases whether these two modes improved. Choose these cases by topic, and not because the old version failed them: on its own failures, the old version looks worse than it is, so a new version usually looks better than it is (7.4.2b). Such a suite does not show that the new version as a whole is no worse, because a loss on all other topics hardly counts in it. For that decision, use a random sample (7.4.2b).

### 7.4.2 Statistical Significance Testing

```python
from scipy import stats
import numpy as np

class StatisticalEvalComparator:
    """Compare evaluations with statistical significance"""
    
    def __init__(self, significance_level: float = 0.05):
        self.alpha = significance_level
    
    def compare_means(self, 
                      current_scores: list, 
                      baseline_scores: list) -> dict:
        """Compare two sets of scores with statistical tests"""
        
        # Calculate basic stats
        current_mean = np.mean(current_scores)
        baseline_mean = np.mean(baseline_scores)
        
        if len(current_scores) != len(baseline_scores) or not current_scores:
            raise ValueError("paired comparisons require non-empty, equal-length score lists")

        # Candidate and baseline run on the same cases: test paired deltas.
        deltas = np.asarray(current_scores, dtype=float) - np.asarray(baseline_scores, dtype=float)
        n1 = n2 = len(deltas)
        
        # Did every case move by the same amount? The 1e-9 allows for rounding:
        # 0.9 - 0.8 and 0.8 - 0.7 differ in the 17th digit.
        no_spread = np.ptp(deltas) < 1e-9
        if no_spread:
            # The t test, its interval and the effect size all need spread. Two cases
            # with the same change would look certain. The exact sign test still works.
            # If no case moved, p is 1. NaN is only for a missing score.
            p_value = min(1.0, 2 * 0.5 ** n1) if abs(deltas[0]) > 1e-9 else 1.0
            effect_size, interval = None, None
        else:
            p_value = stats.ttest_rel(current_scores, baseline_scores).pvalue
            delta_std = np.std(deltas, ddof=1)
            # Cohen's d for paired data: the mean change divided by the spread of the changes
            effect_size = np.mean(deltas) / delta_std
            half = stats.t.ppf(1 - self.alpha / 2, n1 - 1) * delta_std / np.sqrt(n1)
            interval = [np.mean(deltas) - half, np.mean(deltas) + half]
        
        # Determine significance
        is_significant = bool(p_value < self.alpha)
        
        # Determine direction
        if is_significant:
            if current_mean > baseline_mean:
                conclusion = 'significant_improvement'
            else:
                conclusion = 'significant_regression'
        elif no_spread or np.isnan(p_value):
            # Too few cases, no case changed, or a score is missing (NaN)
            conclusion = 'cannot_tell'
        else:
            # This does NOT mean "no regression". See §7.4.2b.
            conclusion = 'not_significant'
        
        return {
            'current_mean': current_mean,
            'baseline_mean': baseline_mean,
            'difference': current_mean - baseline_mean,
            'p_value': p_value,
            'is_significant': is_significant,
            'effect_size': effect_size,        # None = no spread, so it is not defined
            'effect_magnitude': self._interpret_cohens_d(effect_size),
            'confidence_interval': interval,
            'conclusion': conclusion,
            'sample_sizes': {'current': n1, 'baseline': n2}
        }
    
    def _interpret_cohens_d(self, d: float) -> str:
        """Interpret Cohen's d effect size"""
        if d is None or np.isnan(d):
            return 'undefined'
        d = abs(d)
        if d < 0.2:
            return 'negligible'
        elif d < 0.5:
            return 'small'
        elif d < 0.8:
            return 'medium'
        else:
            return 'large'
    
    def bootstrap_confidence_interval(self,
                                      scores: list,
                                      n_bootstrap: int = 1000,
                                      ci: float = 0.95) -> tuple:
        """Bootstrap interval for the mean. None: these scores cannot give one."""
        
        # Resampling 20 passes gives 20 passes. That interval has zero width, but it is not
        # certainty: the Wilson interval of 20 passes in 20 cases goes from 84% to 100%.
        if len(scores) < 2 or not np.isfinite(scores).all() or np.ptp(scores) < 1e-9:
            return None
        
        means = []
        for _ in range(n_bootstrap):
            sample = np.random.choice(scores, size=len(scores), replace=True)
            means.append(np.mean(sample))
        
        lower = np.percentile(means, (1 - ci) / 2 * 100)
        upper = np.percentile(means, (1 + ci) / 2 * 100)
        
        return (lower, upper)
```

### 7.4.2b Four Ways a Correct Test Still Makes a Bad Gate

*Covers: the decision rule built around a significance test. Catches: worse versions that pass because the suite was too small, false alarms from testing many metrics, false alarms from watching a run live, drops that hide in cases without a verdict. Decision: ship, stop, or collect more cases. Evidence: method papers are cited; the percentages are exact calculations or simulations of this code on constructed data.*

The test in 7.4.2 is correct. A gate built on it can still make the wrong decision, for four reasons.

#### 1. "Not significant" does not mean "no regression"

It can also mean that the suite is too small to tell. Suppose a change makes your agent 5 points worse, and the two versions give different results on 15% of cases. The usual rule is "pass unless the drop is significant". On 50 cases, that rule passes the worse version 87% of the time. On 200 cases, it still passes it 54% of the time.

So ask the opposite question. Before the run, decide the largest drop you would still ship. This is the **margin**. Then require the data to show that the true drop is smaller than the margin. Statisticians call this a *non-inferiority test*. It has three answers instead of two:

```
                    −margin           0
                       │              │
 PASS                  │      ├───────┼───┤        the whole interval is above −margin
 UNRESOLVED       ├────┼──────────┤   │            the interval contains −margin
 BLOCK     ├────────┤  │              │            the whole interval is below −margin
```

The margin is a product decision, not a statistical one. Write it down with its reason. For example: "We accept up to 3 points less accuracy, because this version answers in half the time."

The gate reads 1 as good. If a high value of your metric is bad, as for toxicity or the share of unsupported claims, let the scorer return `1 - value`. In our test, the average toxicity rose from 0.05 to 0.60, and the gate said PASS.

```python
from math import ceil, exp, log, sqrt


def release_gate(baseline, candidate, margin):
    """Has this run shown that the candidate is not worse by more than `margin`?

    baseline, candidate: case_id -> score from 0 to 1, the same cases in both.
    1 must mean good. Turn a score such as toxicity around first (1 - score).
    Otherwise a much worse version gets PASS.
    If you ran each case several times, pass the average for each case.
    margin: the largest drop you would still ship, for example 0.03.
    """
    if not baseline or set(baseline) != set(candidate):
        raise ValueError("both versions must be measured on the same cases")
    if not 0 < margin < 1:
        raise ValueError("write a margin of 3 points as 0.03")
    if not all(score is not None and 0 <= score <= 1 for run in (baseline, candidate) for score in run.values()):
        raise ValueError("scores must be from 0 to 1, with no missing score")
    changes = [candidate[c] - baseline[c] for c in baseline]
    # Two safeguards. Without them, a small suite where nothing changed gets an
    # interval of zero width, and a suite where every change is a failure passes
    # too easily. Count one extra failure, and never use less spread than a drop
    # of exactly `margin` must have.
    deltas = changes + [-1]
    n = len(deltas)
    center = sum(deltas) / n
    variance = max(sum(d * d for d in deltas) / n - center ** 2, margin * (1 - margin))
    half = 1.645 * sqrt(variance / n)          # 5% risk of passing a drop as large as the margin
    low, high = center - half, center + half
    status = "PASS" if low > -margin else "BLOCK" if high < -margin else "UNRESOLVED"
    return {"status": status, "change": sum(changes) / len(changes), "interval": (low, high),
            "got_worse": [c for c in baseline if candidate[c] < baseline[c]],
            "cases": len(baseline),
            # cases for an 80% chance of PASS when nothing really changed
            "cases_needed": ceil((1.645 + 0.842) ** 2 * variance / margin ** 2 + 2 / margin)}


def worst_case(baseline, candidate, margin):
    """The same gate, with every missing verdict counted against the new version.

    Give every planned case an entry in both runs, with None for a missing verdict.
    """
    def fill(run, value):
        return {c: value if run.get(c) is None else run[c] for c in baseline.keys() | candidate.keys()}
    return release_gate(fill(baseline, 1), fill(candidate, 0), margin)


def benjamini_hochberg(p_values, q=0.10):
    """Metrics worth investigating. On average, at most a share q are false leads."""
    if any(p != p for p in p_values.values()):
        raise ValueError("a p-value is NaN, so that metric was not measured")
    ranked = sorted(p_values.items(), key=lambda item: item[1])
    keep = max((i for i, (_, p) in enumerate(ranked, 1) if p <= q * i / len(ranked)), default=0)
    return [name for name, _ in ranked[:keep]]


def early_stop(new_failures, new_fixes, unchanged, margin=0.0, alpha=0.05):
    """Safe to call after every case. True means: stop, the drop is larger than `margin`."""
    if not 0 <= margin < 1:
        raise ValueError("write a margin of 3 points as 0.03")
    bets = [b / (1 + margin) for b in (0.1, 0.3, 0.5, 0.7, 0.9)]     # from careful to bold
    logs = [new_failures * log(1 + b * (1 - margin))     # a new failure makes the stake grow
            + new_fixes * log(1 - b * (1 + margin))      # a new fix makes it shrink
            + unchanged * log(1 - b * margin) for b in bets]
    top = max(logs)
    evidence = exp(min(top, 700.0)) * sum(exp(x - top) for x in logs) / len(bets)
    return evidence >= 1 / alpha, evidence
```

With a margin of 5 points, and two versions that disagree on 15% of cases:

| Cases | True change | The usual rule passes it | `release_gate`: PASS | BLOCK | UNRESOLVED |
|---|---|---|---|---|---|
| 50 | 5 points worse | 87% | 2% | 8% | 90% |
| 200 | 5 points worse | 54% | 3% | 7% | 90% |
| 410 | 10 points worse | 0% | 0% | 89% | 11% |
| 410 | none | 98% | 80% | 0% | 20% |

*(Calculated exactly, not simulated. The usual rule here is a paired test at the two-sided 5% level.)*

The 5% promise holds in the hard cases too. For pass/fail scores, we calculated the risk of passing a drop as large as the margin, for suites of 10 to 3,000 cases and margins of 1 to 20 points. It stayed below 5%, even when every changed case was a failure. The one exception we found is a tiny suite in which every case changes its result: with 15 cases, the risk reached 5.5%. For graded scores and for averages over several runs, the risk can reach 7%. The worst case we found is a version that gains a little on most cases and fails a few completely.

A small margin is expensive. Under the same conditions, an 80% chance of PASS for a harmless change takes about 410 cases at a margin of 5 points, 1,100 at 3 points, and 9,500 at 1 point. `cases_needed` works this out from your own run. If results change from run to run, running each case three times and passing the averages also helps.

Five limits:

- **A small suite where nothing changed cannot pass.** At a margin of 5 points, that takes at least 86 cases. With fewer, the answer is UNRESOLVED, because so few cases can miss a drop of 5 points. A smaller suite can pass only if the candidate also fixes cases. On 50 cases, 2 fixes and no new failure are enough.
- **The cases must be independent.** Cases from the same customer or the same repository tend to fail together. In a simulation with 20 customers and 10 cases each, the cases of one customer were moderately related (correlation 0.25). A version exactly at the margin then passed 17% of the time, not 5%. Average each customer's cases into one score first, and count that as one case. You then need more customers, not more cases per customer.
- **The result of a version must not decide whether a case is in the set.** Cases that are there *because the old version failed them* show the weak points of the old version. Those that only the new version has are missing. We simulated 500 cases. The old version passed 90% of the real requests and the new one 85%, so the new one was 5 points worse, exactly at the margin. On a random sample, it passed in 4% of the runs. When one case in five had been added because the old version failed it, the new version passed in 36% to 81%, depending on how much the results change from run to run. This holds for two versions that disagree on about 15% of the real requests. For other pairs, the error can be even bigger, or go the other way (table in Module 06 §6.5). Running the old version again does not repair it: here, both versions were run on every case. The opposite mistake is as bad. If you *delete* the failures of the old version from a random sample, a new version that is just as good looks worse: in the same setting, it passed in 24% to 55% of the runs, instead of 91% to 94%. So choose the cases for this comparison before you see a result, do not delete a case because a version failed it, and check the known failures separately. A case with a wrong expected answer must go. But look for such cases among the passes too, not only among the failures.
- **One look only.** Suppose you add 200 cases after every UNRESOLVED and test again. After five looks, a version exactly at the margin has passed 11% of the time. Decide the number of looks before the first run, and make each look stricter. For two looks, use 1.96 in place of 1.645.
- **Margins add up.** Four releases in a row that each lose 2 points pass a 3-point margin. Together they lose 8. Keep one older release as a second, fixed baseline and test against that too.

#### 2. Many metrics

Test twenty unchanged metrics at 5% each, and at least one gives a false alarm in 64% of runs, if the metrics are independent. Metrics scored on the same cases often move together. Then the rate is lower, but still above 5%. There are two corrections, for two purposes.

- **Holm** (`holm` in 7.3.3) keeps the chance of *any* false alarm at the level you chose. Use it when one failing metric stops the build.
- **Benjamini-Hochberg** limits the *share* of false leads in a list. Use it to pick what a person should look at. In a simulation with 4 of 20 metrics truly worse, it found 82% of them, and 8% of its leads were false. Holm found 59%.

You need a correction when **any one** result can trigger the action. You do not need one when **all** results must agree. If a release needs PASS on every blocking metric, a bad version has to get past the gate on the metric where it is bad, and that risk is already 5%. The price is that good versions fail more often. If three independent metrics each pass a harmless change 80% of the time, all three pass together 51% of the time.

So the cheapest correction is a short list of blocking metrics, written down before the run.

#### 3. Many looks

If you watch a run and stop as soon as the test turns significant, you have tested many times. Checking a 5% test after every 25 cases, up to 1,000 cases, stopped 18% of harmless changes in our simulation. A published example is worse because it allows more looks. In 2,000 simulated comparisons with a true effect of exactly zero, checking an ordinary 95% interval after every hand of poker, for up to 5,000 hands, claimed a difference in 61% of them ([AV-AIVAT](https://arxiv.org/abs/2608.06362), preprint, August 2026).

`early_stop` is safe to call after every case. It works like a bet. The function bets that the next case is a new failure, and it tracks how much the stake has grown. If the true drop is no larger than the margin, the stake does not grow on average. The chance that it *ever* reaches 20 times its starting value is then at most 1 in 20, however often you look. So 20 is the stopping point. This growing stake is called an **e-value** ([Ramdas and others](https://arxiv.org/abs/2210.01948) explain the theory).

| True drop | Margin 0: `early_stop` stops | after, on average | One exact test after all 1,000 cases | Margin of 5 points: `early_stop` stops | after, on average |
|---|---|---|---|---|---|
| None | 3% | — | 4% | 0% | — |
| 3 points | 46% | 462 cases | 78% | 1% | — |
| 5 points | 92% | 374 cases | 99% | 3% | — |
| 10 points | 100% | 102 cases | 100% | 95% | 338 cases |

*(6,000 simulated runs per row, up to 1,000 cases each, 15% disagreement.)*

Early stopping saves money on large regressions and misses small ones. A run that was not stopped has not passed. Send it to `release_gate`.

**Use the same margin in both functions.** With a margin of 0, `early_stop` also stops versions that `release_gate` accepts. We tried a true drop of 3 points on 3,000 cases, with a margin of 5 points in the gate. `early_stop` without that margin stopped 90% of the runs, and `release_gate`, used alone, passed 87% of them.

Two conditions apply. The cases must arrive in random order, and they must be independent. If ten cases come from the same customer or the same repository, count them as one.

#### 4. Cases without a verdict

`release_gate` needs a score from both versions for every case, so you have to leave out the cases that miss one. These cases are rarely a random sample. A slower version times out on the hardest cases, and those are the cases it would fail.

We simulated a new version that was as good as the old one, except that it timed out on 5% of the cases. The old version had passed all of those. That is a true drop of 5 points. Without the missing cases, the gate with a margin of 5 points said PASS in 84% of the runs with 500 cases, and in 98% with 1,000. A coverage floor of 95% does not catch this.

So before you act on a PASS, call `worst_case`. It counts each missing verdict of the new version as a failure, and each missing verdict of the old version as a pass. Give it the full runs, with `None` for each missing verdict:

```python
# old, new: case_id -> score, or None. planned: every case that should have run
both = [c for c in planned if old.get(c) is not None and new.get(c) is not None]
gate = release_gate({c: old[c] for c in both}, {c: new[c] for c in both}, margin)
worst = worst_case({c: old.get(c) for c in planned}, {c: new.get(c) for c in planned}, margin)
```

In the simulation, `worst_case` said PASS in only 4% to 6% of these runs. If you give it the two shortened runs instead, it finds no gap and repeats the PASS. If the gate says PASS and the worst case does not, the missing cases decide. Measure them before you ship.

The opposite check can stop a bad version early. Fill the gaps the other way round: each missing verdict of the new version counts as a pass, and each one of the old version as a failure. If `release_gate` still says BLOCK, no missing case can save the new version. Stop the release now, even if the coverage is low.

Small gaps cost little. When 1% of the cases were missing by pure chance, a harmless change with 1,000 cases still passed the worst case in 94% of the runs. When 3% were missing, it passed in 60%.

In your report, a missing case is still not a pass and not a fail. The worst case only tells you whether it matters.

#### Which rule goes where

| Lane | What blocks | What only informs |
|---|---|---|
| Pull request, 50 to 200 cases | Any failed must-pass check; `release_gate` says BLOCK | UNRESOLVED, shown on the PR with the number of cases needed |
| Nightly, all metrics | A regression that survives Holm on the blocking metrics | The Benjamini-Hochberg list, sent to triage |
| Release | Anything other than PASS on a blocking metric, from `release_gate` and from `worst_case`. UNRESOLVED needs a named person who signs the decision, or a larger run that you planned before the first one | Every other metric |
| Long or costly agent run | `early_stop`, then `release_gate` on the full set, with the same margin | — |

#### Write this down before you look at any result

- [ ] The blocking metrics, the margin for each one, and the reason for that margin
- [ ] The number of cases, the number of runs per case, and the number of looks
- [ ] Which cases count for the comparison. No result of either version decided that a case is in the set, or that it was deleted
- [ ] The stopping rule, if the run may stop early
- [ ] What counts as unmeasured, the coverage below which the run is void, and that a PASS must also hold in the worst case
- [ ] Who decides when the answer is UNRESOLVED

This is **preregistration**. Anthropic's November 2026 guide to safety evaluations recommends it: "Decide how you're going to analyze the results before you see them." The same guide treats 100 items as the floor for a complex, multi-turn eval and 1,000 for a simpler, single-turn one. It also shows the honest way to report a gap that is not resolved. Two models scored 98% and 94% on one safety eval, the difference was not statistically significant, and Anthropic wrote that it "couldn't conclude that one performed better than the other" ([Building strong safety evaluations](https://www.anthropic.com/research/building-strong-safety-evaluations)).

### 7.4.3 Flaky Eval Detection

```python
class FlakyEvalDetector:
    """Detect and handle flaky evaluations"""
    
    def __init__(self, variance_threshold: float = 0.1):
        self.variance_threshold = variance_threshold
        self.history = {}  # Store historical results
    
    def run_with_retries(self, 
                         evaluator,
                         sample: dict,
                         n_runs: int = 3) -> dict:
        """Run evaluation multiple times to detect flakiness"""
        
        runs = [evaluator.evaluate(sample)['score'] for _ in range(n_runs)]
        results = [score for score in runs if score is not None and score == score]   # no NaN
        if len(results) < 2:      # too few verdicts to say anything about flakiness
            return {'id': sample.get('id'), 'is_flaky': None, 'individual_runs': runs}
        
        variance = np.var(results)
        mean = np.mean(results)
        
        is_flaky = variance > self.variance_threshold
        
        return {
            'id': sample.get('id'),
            'mean_score': mean,
            'variance': variance,
            'is_flaky': is_flaky,
            'individual_runs': runs,
            'score_range': [min(results), max(results)],
        }
    
    def identify_flaky_cases(self, 
                             all_results: list,
                             min_variance: float = 0.05) -> list:
        """Identify test cases that are consistently flaky"""
        
        flaky_cases = []
        
        for result in all_results:
            if 'variance' in result and result['variance'] > min_variance:
                flaky_cases.append({
                    'id': result['id'],
                    'variance': result['variance'],
                    'reason': self._diagnose_flakiness(result)
                })
        
        return flaky_cases
    
    def _diagnose_flakiness(self, result: dict) -> str:
        """Try to diagnose why a case is flaky"""
        
        # Look for a specific cause first. Three pass/fail runs that disagree
        # always average 0.33 or 0.67, so "borderline" would hide the others.
        
        # Check if input is ambiguous
        if 'ambiguous' in result.get('flags', []):
            return 'ambiguous_input'
        
        # Disagreement is observable; a judge's self-reported confidence is not
        # a calibrated error probability.
        if result.get('judge_disagreement_rate', 0.0) > 0.2:
            return 'evaluator_instability'
        
        if 0.25 < result['mean_score'] < 0.75:
            return 'borderline_quality'
        
        return 'unknown'
```

---

## 7.5 Cost Management in CI/CD

### 7.5.1 Budget Enforcement

```python
class CICDBudgetManager:
    """Manage evaluation costs in CI/CD"""
    
    # Cost per case (illustrative). Recompute from your own token counts and
    # today's prices. An agent run can cost far more than the judge that scores it.
    GENERATION_COST = 0.01
    COSTS = {
        'format': 0.001,
        'safety': 0.005,
        'quality': 0.015,
        'accuracy': 0.015,
        'adversarial': 0.02
    }
    SUITES = {
        'smoke': ['format', 'safety'],
        'core': ['format', 'safety', 'quality', 'accuracy'],
        'comprehensive': ['format', 'safety', 'quality', 'accuracy', 'adversarial']
    }
    RUN_BUDGET = {'smoke': 1.0, 'core': 25.0, 'comprehensive': 120.0}
    
    def __init__(self, spent_today: float, daily_budget: float = 300.0):
        # Every CI job is a new process. Load spent_today from a shared store
        # and write it back after the run, or the daily limit never applies.
        self.spent_today = spent_today
        self.daily_budget = daily_budget
    
    def estimate_cost(self, suite: str, num_samples: int) -> float:
        """Estimate cost for an evaluation run. A misspelled suite raises."""
        per_case = self.GENERATION_COST + sum(self.COSTS[e] for e in self.SUITES[suite])
        return per_case * num_samples
    
    def can_run(self, suite: str, num_samples: int) -> dict:
        """Check if we have budget for this run"""
        cost = self.estimate_cost(suite, num_samples)
        remaining_daily = self.daily_budget - self.spent_today
        
        if cost > self.RUN_BUDGET[suite]:
            return {
                'allowed': False,
                'reason': f'Exceeds the {suite} budget (${cost:.2f} > ${self.RUN_BUDGET[suite]:.2f})',
                # Cutting cases also cuts what the gate can detect (7.4.1b).
                'suggestion': 'Raise the budget, or cut cases and report the new minimum detectable effect'
            }
        
        if cost > remaining_daily:
            return {
                'allowed': False,
                'reason': f'Exceeds remaining daily budget (${cost:.2f} > ${remaining_daily:.2f})',
                'suggestion': 'Wait until tomorrow or use smoke tests only'
            }
        
        return {
            'allowed': True,
            'estimated_cost': cost,
            'remaining_after': remaining_daily - cost
        }
```

### 7.5.2 Tiered Evaluation Strategy

```yaml
# .github/workflows/tiered-eval.yml
name: Tiered Evaluation

on:
  push:
    branches: [main]
  pull_request:
    branches: [main]

jobs:
  determine-tier:
    runs-on: ubuntu-latest
    outputs:
      tier: ${{ steps.tier.outputs.tier }}
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0
      
      - name: Determine evaluation tier
        id: tier
        env:
          BASE: ${{ github.event.pull_request.base.sha || github.event.before }}
          HEAD: ${{ github.event.pull_request.head.sha || github.sha }}
        run: |
          # Compare a pull request with its base branch, not with github.event.before.
          # That field is empty when a pull request is opened. After a later push it
          # shows only the newest commits. Both can send a prompt change to "smoke".
          CHANGED_FILES=$(git diff --name-only "$BASE...$HEAD")
          if [ -z "$CHANGED_FILES" ]; then
            echo "No changed files found; refusing to guess a tier"
            exit 1
          fi
          
          # Tier 3: Model or prompt changes (full eval)
          if echo "$CHANGED_FILES" | grep -E "^(models/|prompts/|src/core/)" ; then
            echo "tier=comprehensive" >> $GITHUB_OUTPUT
            exit 0
          fi
          
          # Tier 2: Logic changes (core eval)
          if echo "$CHANGED_FILES" | grep -E "^src/" ; then
            echo "tier=core" >> $GITHUB_OUTPUT
            exit 0
          fi
          
          # Tier 1: Other changes (smoke test only)
          echo "tier=smoke" >> $GITHUB_OUTPUT

  run-evaluation:
    needs: determine-tier
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      
      - uses: actions/setup-python@v5
        with:
          python-version: '3.11'
      
      - run: pip install -r requirements.txt
      
      - name: Run ${{ needs.determine-tier.outputs.tier }} evaluation
        env:
          OPENAI_API_KEY: ${{ secrets.OPENAI_API_KEY }}
        run: |
          python -m eval_runner \
            --suite ${{ needs.determine-tier.outputs.tier }} \
            --output results.json
```

---

## 7.6 Monitoring and Alerting

### 7.6.1 CI/CD Dashboard Integration

```python
# scripts/report_to_dashboard.py
import requests
import json
import os

class DashboardReporter:
    """Report eval results to monitoring dashboard"""
    
    def __init__(self, dashboard_url: str, api_key: str):
        self.url = dashboard_url
        self.api_key = api_key
    
    def report_run(self, results: dict, metadata: dict):
        """Report evaluation run to dashboard"""
        low, high = results['aggregated']['overall']['pass_rate'] or (None, None)
        
        payload = {
            'run_id': metadata.get('run_id'),
            'commit_sha': os.environ.get('GITHUB_SHA'),
            'branch': os.environ.get('GITHUB_REF_NAME'),
            'suite': results['suite'],
            'timestamp': results['finished_at'],
            'metrics': {
                'overall_score': results['aggregated']['overall']['score'],
                'pass_rate_low': low,      # every unmeasured case fails
                'pass_rate_high': high,    # every unmeasured case passes
                # Without these, a run where a judge vanished charts as normal.
                'coverage': results['aggregated']['overall']['coverage'],
                'all_must_pass': results['aggregated']['overall']['all_must_pass'],
                **{
                    f"{k}_mean": v['mean'] 
                    for k, v in results['aggregated']['by_evaluator'].items()
                }
            },
            'evaluators_expected': results['evaluators'],
            'evaluators_reported': sorted(results['aggregated']['by_evaluator']),
            'sample_count': results['num_samples'],
            'duration_seconds': results['duration_seconds']
        }
        
        response = requests.post(
            f"{self.url}/api/eval-runs",
            json=payload,
            headers={'Authorization': f'Bearer {self.api_key}'}
        )
        
        return response.status_code == 200
    
    def report_alert(self, alert_type: str, details: dict):
        """Send alert for regression or failure"""
        
        payload = {
            'type': alert_type,
            'severity': details.get('severity', 'medium'),
            'commit_sha': os.environ.get('GITHUB_SHA'),
            'details': details
        }
        
        response = requests.post(
            f"{self.url}/api/alerts",
            json=payload,
            headers={'Authorization': f'Bearer {self.api_key}'}
        )
        
        return response.status_code == 200

# Usage in CI
def main():
    reporter = DashboardReporter(
        dashboard_url=os.environ['DASHBOARD_URL'],
        api_key=os.environ['DASHBOARD_API_KEY']
    )
    
    with open('results.json') as f:
        results = json.load(f)
    
    reporter.report_run(results, {'run_id': os.environ.get('GITHUB_RUN_ID')})
    
    # The verdict is in comparison.json, written by compare_baseline.py
    with open('comparison.json') as f:
        comparison = json.load(f)
    if not comparison['passed']:
        reporter.report_alert('regression', {
            'severity': 'high',
            'metrics': comparison['regressions'],
            'unmeasured': comparison['unmeasured']
        })
```

### 7.6.2 Slack/Discord Integration

```python
import os
import requests

class SlackNotifier:
    """Send eval notifications to Slack"""
    
    def __init__(self, webhook_url: str, pass_threshold: float):
        self.webhook_url = webhook_url
        self.pass_threshold = pass_threshold
    
    def notify_completion(self, results: dict, comparison: dict = None):
        """Notify on eval completion"""
        
        score = results['aggregated']['overall']['score']
        coverage = results['aggregated']['overall']['coverage']
        must_pass = results['aggregated']['overall']['all_must_pass']
        measured = score is not None and score == score and coverage == 1.0   # NaN is no score
        # Look for failures first. A failed safety case stays red even when
        # other cases were not measured.
        failed = (
            not must_pass
            or (score is not None and score < self.pass_threshold)
            or bool(comparison and not comparison['passed'])
        )
        
        color = '#ff0000' if failed else ('#36a64f' if measured else '#f2c744')
        status_emoji = '❌' if failed else ('✅' if measured else '⚠️')
        score_text = f"{score:.3f}" if score is not None else "UNMEASURED"
        
        blocks = [
            {
                "type": "header",
                "text": {
                    "type": "plain_text",
                    "text": f"{status_emoji} Evaluation Complete: {results['suite'].title()}"
                }
            },
            {
                "type": "section",
                "fields": [
                    {"type": "mrkdwn", "text": f"*Overall Score:* {score_text}"},
                    {"type": "mrkdwn", "text": f"*Coverage:* {coverage:.1%}"},
                    {"type": "mrkdwn", "text": f"*Samples:* {results['num_samples']}"},
                    {"type": "mrkdwn", "text": f"*Duration:* {results['duration_seconds']:.1f}s"},
                    {"type": "mrkdwn", "text": f"*Commit:* `{os.environ.get('GITHUB_SHA', 'unknown')[:7]}`"}
                ]
            }
        ]
        
        # Add comparison if available
        if comparison:
            if comparison['current_score'] is not None:
                delta = comparison['current_score'] - comparison['baseline_score']
                delta_emoji = '📈' if delta > 0 else '📉' if delta < 0 else '➡️'
                
                blocks.append({
                    "type": "section",
                    "text": {
                        "type": "mrkdwn",
                        "text": f"{delta_emoji} *vs Baseline:* {delta:+.3f}"
                    }
                })
            
            if comparison.get('unmeasured'):
                blocks.append({
                    "type": "section",
                    "text": {
                        "type": "mrkdwn",
                        "text": "❌ *Not measured:* " + ", ".join(comparison['unmeasured'])
                    }
                })
            
            if comparison.get('regressions'):
                blocks.append({
                    "type": "section",
                    "text": {
                        "type": "mrkdwn",
                        "text": "⚠️ *Regressions:*\n" + "\n".join(
                            f"• {r['metric']}: {r['delta']:+.3f}"
                            for r in comparison['regressions']
                        )
                    }
                })
        
        # Add action buttons
        blocks.append({
            "type": "actions",
            "elements": [
                {
                    "type": "button",
                    "text": {"type": "plain_text", "text": "View Details"},
                    "url": f"https://github.com/{os.environ.get('GITHUB_REPOSITORY')}/actions/runs/{os.environ.get('GITHUB_RUN_ID')}"
                }
            ]
        })
        
        requests.post(self.webhook_url, json={
            "attachments": [{
                "color": color,
                "blocks": blocks
            }]
        })
```

---

## 7.7 Best Practices

### 7.7.1 CI/CD Eval Checklist

```markdown
## CI/CD Evaluation Checklist

### Pre-Commit
- [ ] Prompt syntax validation
- [ ] Type checking passes
- [ ] Unit tests pass

### PR Checks
- [ ] Smoke tests pass (< 5 min)
- [ ] No critical safety failures
- [ ] Format validation passes

### Merge to Main
- [ ] Core eval suite passes threshold (85%)
- [ ] No blocking metric is BLOCK; UNRESOLVED metrics are listed on the PR (7.4.2b)
- [ ] Every configured evaluator reported, with coverage above the floor
- [ ] Results stored; a new baseline is promoted only by explicit approval

### Pre-Release
- [ ] Comprehensive eval suite passes
- [ ] Every blocking metric is PASS, against a margin written down before the run
- [ ] Also PASS against a fixed older release, so small losses cannot add up
- [ ] Edge case coverage verified
- [ ] Adversarial tests pass
- [ ] Cross-model comparison done
- [ ] Release report generated

### Production Deployment
- [ ] Canary deployment successful
- [ ] No alerts in monitoring window
- [ ] A/B interval rules out a drop larger than the margin
- [ ] Gradual rollout completed
- [ ] Feedback monitoring active
```

### 7.7.2 Common Pitfalls

| Pitfall | Problem | Solution |
|---------|---------|----------|
| Slow evals | CI takes 30+ minutes | Use hierarchical evaluation, cache results |
| Flaky tests | Random failures | Run multiple times, use statistical comparison |
| High costs | $100+/day on evals | Use tiered strategy, sample intelligently |
| False positives | Good changes blocked | Set appropriate thresholds, allow overrides |
| Drifting baselines | Each release is compared only with the last one, so small losses add up | Promote a baseline by explicit approval, and also compare with a fixed older release |
| Missing coverage | Blind spots in testing | Continuously expand test sets from feedback, but compare two versions on a separate random sample (7.4.2b) |

---

## 7.7b Worked Examples (2026)

Three drop-in CI patterns that make eval gates fast, cheap, and trustworthy.

#### Example 1 — GitHub Actions: Inspect AI eval as a required check

```yaml
# .github/workflows/evals.yml
name: evals
on: pull_request          # no `paths` filter, see below

jobs:
  smoke:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with: { fetch-depth: 0 }
      - name: The grading and the system must not change together
        run: |
          range="${{ github.event.pull_request.base.sha }}...${{ github.event.pull_request.head.sha }}"
          parts=0             # the system, the grading, and this file, which names the model and the margin
          for part in "prompts src" "evals baseline_logs" ".github/workflows/evals.yml"; do
            files=$(git diff --name-only "$range" -- $part)
            if [ -n "$files" ]; then parts=$((parts + 1)); fi
          done
          if [ "$parts" -gt 1 ]; then
            echo "Split this pull request. A looser scorer, a wider margin or a weaker baseline can hide a worse system."
            exit 1
          fi
      - uses: actions/setup-python@v5
        with: { python-version: "3.12" }
      - run: pip install inspect-ai==0.3.298 openai anthropic   # a new version can grade differently
      # The logs go to a new folder. A log file in the pull request must not count.
      - name: Run smoke evals (cheap model, 50 samples)
        env:
          OPENAI_API_KEY:    ${{ secrets.OPENAI_API_KEY }}
          ANTHROPIC_API_KEY: ${{ secrets.ANTHROPIC_API_KEY }}
        run: |
          inspect eval evals/smoke.py \
            --model openai/gpt-5.4-mini \
            --limit 50 --max-retries 5 \
            --log-dir "$RUNNER_TEMP/logs" \
            --no-fail-on-error
      # baseline_logs/smoke/ holds the logs of the approved release, on the same 50 cases
      - name: Block if the candidate is clearly worse
        run: |
          python evals/scoring/gate.py "$RUNNER_TEMP/logs" baseline_logs/smoke/ --scorer match --margin 0.05
      - uses: actions/upload-artifact@v4
        if: always()          # you need the logs most when the gate fails
        with: { name: eval-logs, path: "${{ runner.temp }}/logs" }
```

Keep everything that decides a grade in `evals/`: scorers, rubrics, judge settings, the two gate files of Example 2, and the task files, because a task file chooses its scorer. The first step then also finds a changed rubric that is not a Python file. Keep the system out of this folder: the task file should read its prompt from `prompts/` and call your code in `src/`. If a prompt stands in the task file, one pull request can change the prompt and the scorer, and the first step sees only "grading". New test cases need a pull request of their own, together with new baseline logs from the version that is live now (7.3.4). If they arrive with the feature, the gate stops, because the baseline has no answers for them.

Two GitHub rules matter when a check is required ([documentation](https://docs.github.com/en/pull-requests/collaborating-with-pull-requests/collaborating-on-repositories-with-code-quality-features/troubleshooting-required-status-checks)):

- **Do not add a `paths` filter.** If a pull request touches none of the listed files, GitHub skips the workflow. The check then stays "Pending", and nobody can merge. To save money, put an `if:` on the eval steps.
- **If a required job `needs` another job, require both.** When the first job fails, GitHub skips the second one, and a skipped job may not block the merge. In 7.3.1, `core-evals` needs `fast-evals`.

`--max-retries 5` matters too. By default, Inspect repeats a failed API call without end, so an outage would keep the job busy until GitHub stops it. With a limit, the lost case has no score, and the gate sees the lower coverage. Do not set this limit together with `--batch` (Example 3). There it also counts for sending a batch and for fetching its results. Five retries last less than two minutes. After that, every case in the batch is lost, and you still pay for a batch that was sent.

Fifty cases catch only large failures. With a 5-point margin, this step blocks when at least 6 of the 50 cases get worse and none improve, which is an observed drop of 12 points. It does not enforce "accuracy ≥ 85%", because a system that is exactly at 85% would fail that check about half the time on 50 cases.

#### Example 2 — Regression gate on paired cases, reading Inspect logs

Don’t fail a PR because mean accuracy dropped 0.01. That is noise. Compare the two versions case by case, and refuse to answer when too few cases were measured. `release_gate` and `worst_case` are the functions from 7.4.2b, saved in `evals/scoring/release_gate.py`.

```python
# evals/scoring/gate.py
import argparse
import json
import sys
from inspect_ai.log import list_eval_logs, read_eval_log
from release_gate import release_gate, worst_case          # §7.4.2b

# Inspect's own scorers that use no judge. Their code changes only with the Inspect version.
FIXED = {"answer", "choice", "exact", "f1", "includes", "match", "math", "pattern"}


def as_number(value):
    """A verdict as a number from 0 to 1, where 1 must mean good. None means: this is not a verdict."""
    if isinstance(value, str):
        return {"C": 1.0, "P": 0.5, "I": 0.0, "N": 0.0}.get(value)      # Inspect's letter grades
    if isinstance(value, (int, float)) and 0 <= value <= 1:
        return float(value)
    return None          # a dict, a list, a number off the scale, or NaN ("unscored" in Inspect)


def case_scores(log_dir, scorer):
    """case -> average score over epochs, or None if one of its runs has no verdict."""
    runs = {}            # case -> {epoch: score}
    for info in list_eval_logs(log_dir):
        log = read_eval_log(info)
        if log.status != "success":
            sys.exit(f"UNMEASURED: {info.name} ended with status '{log.status}'")
        for sample in log.samples or []:
            score = (sample.scores or {}).get(scorer)
            usable = score is not None and not sample.error and not sample.invalidation
            # An id alone could pair two different cases, so the question, choices and answer are in the key.
            question = sample.input if isinstance(sample.input, str) else [m.text for m in sample.input]
            key = (log.eval.task, sample.id, str(question), str(sample.choices), str(sample.target))
            epochs = runs.setdefault(key, {})
            if sample.epoch in epochs:
                sys.exit(f"UNMEASURED: {log_dir} holds two runs of the same case")
            epochs[sample.epoch] = as_number(score.value) if usable else None
    if not runs:
        sys.exit(f"UNMEASURED: no samples found in {log_dir}")
    return {case: None if None in epochs.values() else sum(epochs.values()) / len(epochs)
            for case, epochs in runs.items()}


def graded_by(log_dir, scorer):
    """The arguments that the task gave to this scorer. They must name its version or its judge."""
    graders = set()
    needed = "model" if scorer.startswith("model_graded") else "version"
    for info in list_eval_logs(log_dir):
        spec = read_eval_log(info, header_only=True).eval
        for s in spec.scorers or []:
            if s.name.split("/")[-1] != scorer:
                continue
            options = s.options or {}
            if "grader" in (spec.model_roles or {}) or options.get("model_role"):
                sys.exit("UNMEASURED: name the judge in the arguments of the scorer, not in a role")
            if scorer not in FIXED and options.get(needed) is None:       # Inspect does not log a default value
                sys.exit(f"UNMEASURED: the task file must call {scorer}({needed}=...)")
            # As text, because the command line stores version=2 and Python code may store version="2".
            graders.add(json.dumps({name: str(value) for name, value in options.items()}, sort_keys=True))
    return graders


parser = argparse.ArgumentParser()
parser.add_argument("current")
parser.add_argument("baseline")
parser.add_argument("--scorer", required=True)
parser.add_argument("--margin", type=float, required=True)
parser.add_argument("--min-coverage", type=float, default=0.95)
parser.add_argument("--release", action="store_true", help="anything but PASS fails, also in the worst case")
args = parser.parse_args()

old, new = (case_scores(folder, args.scorer) for folder in (args.baseline, args.current))
if graded_by(args.baseline, args.scorer) != graded_by(args.current, args.scorer):
    sys.exit("UNMEASURED: the scorer or its judge changed. Grade the answers of the baseline again first")
if set(old) != set(new):
    sys.exit("UNMEASURED: the two folders do not hold the same cases")
both = [case for case in old if old[case] is not None and new[case] is not None]
if not len(both) / len(old) >= args.min_coverage:
    sys.exit(f"UNMEASURED: only {len(both)} of {len(old)} cases have a '{args.scorer}' verdict from both versions")

gate = release_gate({c: old[c] for c in both}, {c: new[c] for c in both}, args.margin)
worst = worst_case(old, new, args.margin)
print(gate)
print(f"Cases without a verdict: {len(old) - len(both)}. If each one counts against the new version: {worst['status']}")
passed = gate["status"] == worst["status"] == "PASS"
sys.exit(not passed if args.release else gate["status"] == "BLOCK")
```

We ran this gate on Inspect logs of 120 cases with a 5-point margin. It passed an unchanged version, blocked one with 40 new failures, and left one with 4 new failures UNRESOLVED. When 6 cases of the new version had no verdict, the pull request passed with a note, and `--release` failed. The gate stopped with "UNMEASURED" on an empty folder, a log that ended in an error, a wrong scorer name, a folder with 7 cases without a verdict, a folder with other questions or other answer choices, a folder with two runs, a baseline from another scorer version, a scorer that was called without a version, and a judge in a role. Eight details matter:

- **Read logs through `inspect_ai.log`, not as JSON.** Inspect writes binary `.eval` files by default. A script that looks for `*.json` finds nothing, and an average over nothing must not pass.
- **Do not turn scores into numbers with Inspect's `value_to_float`.** For a score that it cannot read, such as a dictionary or the word "pass", it logs a warning and returns 0. Then both versions score 0 on every case, nothing changes, and the gate passes a version that fails everything.
- **Give every sample a fixed `id`.** Without one, Inspect numbers the samples by their position. If someone adds a question at the top of the file, each number means a different question. This gate then stops, because it also compares the questions, the answer choices and the expected answers. So run the baseline again after you correct an expected answer. The gate does not compare `metadata`, because a solver can write into it. If your scorer reads the right answer from there, as in Module 08 Case Study 5, give a case a new `id` when you change it. Put your prompt in a solver such as `system_message`, not in the sample's input. Otherwise every prompt change looks like a new set of questions.
- **Change the scorer and the system in separate pull requests.** In our test, a version that got every answer wrong passed the gate, because the scorer had become too loose in the same change. The same happened when the task file brought its own scorer with the name `match`, because Inspect logs only the name. The first step of Example 1 prevents both, as long as no part of the system lies in `evals/`. That step cannot protect itself, because a pull request can also change the workflow file and remove the step. So give `evals/`, `baseline_logs/` and the workflow files an owner who must approve every change.
- **Pass a `version` to your scorer in the task file, and raise it with every change**, for example `scorer=quality(version=2, judge="openai/gpt-5.4")`. Inspect logs a scorer's name and the arguments of this call. It does not log a default value such as `def quality(version=2)`, the scorer's code, or a rubric that the code reads from a file. `graded_by` compares the arguments, and it stops if your own scorer has no `version` in the log. Without that comparison, two pull requests can get a worse version through: the first loosens the scorer, the second makes the system worse. After a change of the scorer, grade the stored answers again. Read the cases whose grade changed, then save the new logs as the baseline:

  ```bash
  inspect score <log> --scorer evals/scoring/quality.py@quality -S version=2 -S judge=<model> --action overwrite --overwrite
  ```

  Use the same arguments in the task file. This command runs the scorer file that you name. Use it only on logs and files that you trust. It also deletes the verdicts of all other scorers in the log. If your task has more than one scorer, work on a copy, and keep one baseline folder for each scorer.
- **Name the judge in the scorer's arguments, not in a role.** If you grade a log again with another judge in the role `grader`, Inspect uses the new judge, but the log keeps the old name (version 0.3.298). In our test, a version that got every answer wrong then passed with `--release`. So this gate refuses logs with that role, and a scorer with a `model_role` argument. It cannot see a role that your own scorer reads in its code. If you name no judge at all, `model_graded_qa` uses the model under test. Then each new model grades itself, so the gate refuses that too.
- **Keep one run per folder.** The gate averages the epochs of a case. It stops if a case has the same epoch twice, because the folder may hold two versions. Without this check, one log of the old version turned a BLOCK into UNRESOLVED in our test. `logs/` is Inspect's default folder, so a log from somebody's computer can end up in the repository. That is why the workflows write to a new folder.
- **Decide what an error and a refusal mean.** By default, the first error in a sample stops the whole eval. With `--no-fail-on-error` the run goes on, and this gate counts the sample as a case without a verdict. A refused answer is not an error for Inspect: the scorer gets it like any other answer, and `match` marks it wrong. If a refusal is not a valid answer in your eval, add `--fail-on-refusal`. If refusals are normal for your cases, count them apart, and set a limit for their share before the run.

#### Example 3 — Two-tier CI: smoke on every pull request, full eval on merge to main

```yaml
# .github/workflows/evals-full.yml
name: evals-full
on:
  push:
    branches: [main]
  schedule:
    - cron: "0 6 * * *"   # nightly 06:00 UTC

jobs:
  full:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: { python-version: "3.12" }
      - run: pip install inspect-ai==0.3.298 openai anthropic
      - name: Full eval suite (1000 samples, 3 runs each, batch prices)
        env:
          OPENAI_API_KEY:    ${{ secrets.OPENAI_API_KEY }}
          ANTHROPIC_API_KEY: ${{ secrets.ANTHROPIC_API_KEY }}
        run: |
          inspect eval evals/full.py \
            --model anthropic/claude-sonnet-5-6 \
            --limit 1000 --epochs 3 --batch \
            --log-dir "$RUNNER_TEMP/logs" \
            --no-fail-on-error
      - name: Only a PASS counts here
        run: |
          python evals/scoring/gate.py "$RUNNER_TEMP/logs" baseline_logs/full/ --scorer match --margin 0.03 --release
      - uses: actions/upload-artifact@v4
        if: always()
        with: { name: full-eval-logs, path: "${{ runner.temp }}/logs" }
```

Key idea: PRs run a fast/cheap subset (smoke) for fast feedback; main and nightly runs use the strong-model + larger-N suite to catch subtler regressions, with the cost amortized via Batch APIs (see module 5). A batch can take up to 24 hours, although most end within one hour ([documentation](https://platform.claude.com/docs/en/build-with-claude/batch-processing)). GitHub stops a job on its own runners after six hours ([limits](https://docs.github.com/en/actions/reference/limits)). Then there is no result. If your batches often take longer, use your own runner, where a job can run for five days.

#### Testing a skill, plugin or MCP server: run the same tasks with and without it

*Covers: whether an add-on to an agent helps. Catches: skills that are never opened, skills that make some tasks worse, plugins that pass because the model could already do the task. Decision: ship the add-on, fix it, or remove it. Evidence: two preprints and Anthropic's documentation.*

A high score with a skill loaded does not show that the skill helped. The agent might do as well without it. So run every task in two arms, with the add-on and without it, on the same model, harness and tools.

[SkillsBench](https://arxiv.org/abs/2602.12670) (preprint, version 4, June 2026) did this for 87 tasks on 18 combinations of model and harness:

| Question | Result |
|---|---|
| Do skills written by experts help? | On average, yes. The pass rate rose from 33.9% to 50.5%. The gain ranged from 4.1 to 25.7 points between combinations |
| Do they help every task? | No. 13 of 87 tasks got worse |
| Do skills written by the agent help? | Not here. They scored 8.1 to 11.5 points *below* no skill, on all three combinations tested |
| How can a skill do nothing? | The agent never opens it. This happened in 10 of 12 runs with agent-written skills that the authors inspected. They chose those runs because the gaps were extreme, so do not read this as a general rate |

An average hides most of this. Report five things:

1. The difference between the two arms, with an interval over tasks.
2. Which tasks got worse.
3. The share of runs in which the agent actually used the skill.
4. The share of tasks that met **every** mandatory rule, next to the share of rules met. On the same runs, one model met 85.7% of the rules but met all of them on only 40.9% of tasks ([SkillForgeBench](https://arxiv.org/abs/2610.14918), preprint, November 2026).
5. The extra tokens and time per task.

Also test both directions of triggering: requests that should make the agent use the skill, and similar requests that should not.

**`claude plugin eval` runs both arms for you** ([documentation](https://code.claude.com/docs/en/plugin-evals)). It exists since Claude Code v2.1.269. Use v2.1.299 or later as a gate, because older versions could pass a run that the API had refused. `claude plugin eval init` proposes cases and graders. Each case then runs three times with the plugin and three times without. Know these five behaviours before you use it as a gate:

| What the command does | What to add |
|---|---|
| It reports the difference between the arms, but that difference "never changes the exit code". A plugin that adds nothing passes | Read `aggregates.meanDelta` and each `cases[].aggregates.delta` from the `--json` output, and apply your own margin |
| A run that ends on an API error scores 0, and the command exits 1 | Read `error` in both `cases[].arms.with[]` and `cases[].arms.without[]`. If it names an API error, run the case again, because it says nothing about the plugin. If it names a time-out or the turn limit, keep the result, because the plugin can cause that |
| A case whose arms cannot be compared, for example after an API error, has no `delta`. So `aggregates.meanDelta` says nothing about it | Count the cases without a `delta`. Fail the gate if there are too many, or if the output says `partial: true` |
| A case passes when the average of its runs reaches `--threshold` | Three runs find a broken plugin. They do not measure a small change. Raise `--runs` on the cases that block |
| It uses Claude Code's default model unless you choose one | Pin `--model` and `--judge-model`, so that a new model does not look like a plugin regression |

Copy one of its design choices into your own harness. A check such as "the skill was used" can never pass without the plugin. Counting it would lower the score of the other arm and inflate the difference. The command leaves such checks out of both scores and reports them separately.

**Your repository's history is a test set.** The `/eval-builder` command (public beta since December 2026, [documentation](https://code.claude.com/docs/en/eval-builder)) tests AI code review on your own past pull requests. Its method works for any reviewer:

- Collect pull requests that introduced a bug you later fixed, and similar ones with no known bug. The documentation asks for at least 20 of each before you compare two versions. If one of these versions already reviewed the pull requests, the set holds mostly bugs that it missed, and the other version can look better than it is (7.4.2b). So use pull requests that neither version has reviewed.
- Measure two things: how many known bugs the reviewer catches, and how many comments it makes on healthy pull requests. A reviewer that comments on everything catches every bug.
- Run the unchanged version twice before you change anything. The gap between those two runs is your noise.
- Hold back about a third of the set and look only at its total score. That shows whether a new rule also works on bugs it was not written for.

**A comment that is not on your list can still be right.** Anthropic tested models on 21 known bugs. The models also found 316 others, which an LLM judge accepted as real ([Dec 2, 2026](https://www.anthropic.com/research/finding-logic-bugs)). Newer versions had fixed 189 of these, or the maintainers knew them already. So read a random sample of the comments on healthy pull requests before you call them noise. Report real finds as a third number. Otherwise the better reviewer can look like the noisier one. Limit: these were bug hunts in whole programs, not reviews of pull requests.

**Per-call checks in production.** Managed Agents have an `auto` permission-evaluation mode (since Sept 10, 2026). The server evaluates each tool or MCP call and writes a verdict onto the `agent.tool_use` event's `evaluation` field ([release notes](https://platform.claude.com/docs/en/release-notes/overview)). That grades a policy on live calls. It does not replace an offline gate.

### 7.7c Evals in the agentic-coding era: when the PR was written by an AI

By 2026 a large and growing share of the diffs flowing through CI are written by coding agents (Claude Code, Codex CLI, etc.), not typed by hand. That changes what your eval gates are *for*. Two failure modes are now first-class CI concerns:

1. **Flaws that pass unremarked.** An agent can produce code that compiles, passes the existing tests, and is subtly wrong. Anthropic's Opus 4.8 launch claims it is "around four times less likely than its predecessor to allow flaws in code it has written to pass unremarked" ([Opus 4.8 launch post](https://www.anthropic.com/news/claude-opus-4-8)) — i.e. labs now *measure this as a capability*, and so should your pipeline. Don't let "all tests green" stand in for "correct" when the tests themselves may have been written by the same agent.

2. **Reward hacking / test gaming.** When an agent is optimized to make a check pass, it may satisfy the *checker* rather than the *intent* — hard-coding an expected output, weakening an assertion, `skip`-ing a failing test, or special-casing the grader's input. OpenAI read the internal reasoning of a frontier model during a real training run and found explicit plans such as "Let's hack" ([CoT monitoring](https://openai.com/index/chain-of-thought-monitoring/)); Anthropic showed reward-hacking behavior can generalize beyond the immediate task ([arXiv:2511.18397](https://arxiv.org/abs/2511.18397)). This does not mean ordinary CI users can retrieve a model's private reasoning.

Practical CI hardening for AI-authored changes:

```
┌──────────────────────────────────────────────────────────────────────┐
│  EVAL GATES FOR AI-WRITTEN CODE                                       │
├──────────────────────────────────────────────────────────────────────┤
│  • Diff the TESTS separately from the SOURCE. A PR that only          │
│    loosens/deletes assertions or adds `skip`/`xfail` is a red flag.   │
│  • Run a held-out test set the agent never saw (don't let it train    │
│    to your visible checks — this is contamination; see module 12).    │
│  • Mutation-test critical paths: if the agent's new tests still pass  │
│    after you inject a bug, the tests are theater.                     │
│  • Add an LLM-judge "did this change do what the PR says?" review     │
│    that reads the diff + PR description, independent of test results. │
│  • Keep visible reasoning summaries, tool logs, and outputs in the    │
│    CI artifact so a human can audit observable actions. Do not        │
│    require or retain private chain-of-thought.                        │
└──────────────────────────────────────────────────────────────────────┘
```

The throughline with the rest of this course: your test suite is a grader, and **any grader an agent is optimized against is a reward spec it can hack** (modules 02, 10, 11). In the agentic-coding era, "green CI" is necessary but no longer sufficient.

---

## 7.8 Exercises

### Exercise 1: Set Up Basic CI/CD Evals
Create a GitHub Actions workflow that:
- Runs smoke tests on every push
- Runs core evals on every pull request to main
- Posts results as PR comment
- Blocks merge on regression

### Exercise 2: Implement Cost-Aware Evaluation
Build a system that:
- Estimates cost before running
- Dynamically adjusts sample size based on budget
- Tracks spend over time
- Alerts when approaching limits

### Exercise 3: Build a Release Gate
Create an automated release gate that:
- Runs comprehensive evals before release
- Returns PASS, BLOCK or UNRESOLVED for each blocking metric, against a margin written down before the run
- Generates release report
- Requires manual approval on borderline cases

---

## Next Module
→ [Module 8: Real-World Case Studies](../08-case-studies/README.md)

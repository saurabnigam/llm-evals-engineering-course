# Module 3: Building Evaluation Pipelines

## In Plain English

An evaluator answers a question about one output. A pipeline makes that answer reproducible: it records which case, model, prompt, tools, judge, and environment produced it; separates task failures from infrastructure failures; and preserves enough evidence to replay the run. Without that plumbing, a changed score is often impossible to explain.

## 3.1 Pipeline Architecture Overview

A robust evaluation pipeline is the backbone of any AI quality system. It must be reliable, scalable, and maintainable.

The pipeline controls below are themselves eval infrastructure, not administrative decoration:

| Pipeline evidence | What it covers | Issue it catches | Decision it enables |
|---|---|---|---|
| Versioned sample and prompt IDs | Exactly what was tested | A “model regression” caused by silently changing the dataset or system prompt | Reproduce the old run or compare like with like |
| Per-evaluator status and coverage | Whether every attempted score is actually measured | Refusals, parse errors, or timeouts disappear from the denominator and inflate the pass rate | Fail the run as incomplete or repair the evaluator |
| Clean environment per agent trial | Independence of files, caches, credentials, and state | Trial two succeeds only because trial one left a file behind | Invalidate the reliability estimate and fix isolation |
| Outcome plus observable trace | Final state and the actions used to reach it | Agent claims success without changing state, or succeeds through a forbidden tool | Distinguish task failure, policy failure, and harness failure |
| Category and difficulty slices | Performance where risk actually differs | Overall score holds steady while the rare high-risk category collapses | Block or target the affected slice instead of averaging it away |

The documented CORE-Bench example later in this chapter shows why this matters: correcting harness constraints and task ambiguity moved the same model from 42% to 95%. The pipeline was not a neutral observer; it was part of what the score measured.

### High-Level Architecture

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                    EVALUATION PIPELINE ARCHITECTURE                          │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│  ┌────────────────┐    ┌────────────────┐    ┌────────────────┐            │
│  │  DATA SOURCES  │    │  EVAL ENGINE   │    │   REPORTING    │            │
│  ├────────────────┤    ├────────────────┤    ├────────────────┤            │
│  │ • Golden Sets  │───▶│ • Orchestrator │───▶│ • Dashboards   │            │
│  │ • Prod Samples │    │ • Evaluators   │    │ • Alerts       │            │
│  │ • Synth Data   │    │ • Aggregators  │    │ • Reports      │            │
│  │ • User Feedback│    │ • Validators   │    │ • Exports      │            │
│  └────────────────┘    └────────────────┘    └────────────────┘            │
│         │                     │                      │                      │
│         │                     │                      │                      │
│         ▼                     ▼                      ▼                      │
│  ┌─────────────────────────────────────────────────────────────────────┐   │
│  │                         STORAGE LAYER                                │   │
│  │  ┌───────────┐  ┌───────────┐  ┌───────────┐  ┌───────────┐        │   │
│  │  │ Test Sets │  │ Results   │  │ Metrics   │  │ Artifacts │        │   │
│  │  │ (S3/GCS)  │  │ (DB)      │  │ (TimeSer) │  │ (Storage) │        │   │
│  │  └───────────┘  └───────────┘  └───────────┘  └───────────┘        │   │
│  └─────────────────────────────────────────────────────────────────────┘   │
│                                                                              │
│  ┌─────────────────────────────────────────────────────────────────────┐   │
│  │                         INFRASTRUCTURE                               │   │
│  │  • Task Queue (Celery/SQS)  • Compute (K8s/Lambda)  • Monitoring    │   │
│  └─────────────────────────────────────────────────────────────────────┘   │
│                                                                              │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## 3.2 Core Components

### 3.2.1 Data Layer

```python
from abc import ABC, abstractmethod
from typing import Iterator, List, Optional
from dataclasses import dataclass
from datetime import datetime
import json

@dataclass
class EvalSample:
    """Single evaluation sample"""
    id: str
    input: str
    expected_output: Optional[str]
    metadata: dict
    category: str
    difficulty: str
    created_at: Optional[datetime]  # None = date unknown
    
    def to_dict(self) -> dict:
        return {
            'id': self.id,
            'input': self.input,
            'expected_output': self.expected_output,
            'metadata': self.metadata,
            'category': self.category,
            'difficulty': self.difficulty,
            'created_at': self.created_at.isoformat() if self.created_at else None
        }

class DataSource(ABC):
    """Abstract base for evaluation data sources"""
    
    @abstractmethod
    def load(self, filters: Optional[dict] = None) -> Iterator[EvalSample]:
        pass
    
    @abstractmethod
    def count(self, filters: Optional[dict] = None) -> int:
        pass

class GoldenDatasetSource(DataSource):
    """Load curated golden test sets"""
    
    def __init__(self, path: str):
        self.path = path
        self._data = None
    
    def load(self, filters: Optional[dict] = None) -> Iterator[EvalSample]:
        if self._data is None:
            self._data = self._load_from_storage()
        
        for item in self._data:
            if self._matches_filter(item, filters):
                yield EvalSample(
                    id=item['id'],
                    input=item['input'],
                    expected_output=item.get('expected_output'),
                    metadata=item.get('metadata', {}),
                    category=item.get('category', 'general'),
                    difficulty=item.get('difficulty', 'medium'),
                    # Never fill a missing date with "now": old items would look new.
                    created_at=datetime.fromisoformat(item['created_at'])
                               if item.get('created_at') else None
                )
    
    def _load_from_storage(self) -> list:
        # Could be S3, GCS, local file, etc.
        with open(self.path, 'r') as f:
            data = json.load(f)
        # TestSetManager (3.4.1) stores the rows under 'samples'
        return data['samples'] if isinstance(data, dict) else data
    
    def _matches_filter(self, item: dict, filters: Optional[dict]) -> bool:
        if not filters:
            return True
        for key, value in filters.items():
            if item.get(key) != value:
                return False
        return True
    
    def count(self, filters: Optional[dict] = None) -> int:
        return sum(1 for _ in self.load(filters))

class ProductionSampleSource(DataSource):
    """Sample from production traffic"""
    
    # Hashing the id picks the same rows on every load; random() would not.
    # The 7-day window still moves, so keep the sample ids stored with each run.
    WHERE = """
        WHERE md5(CAST(id AS TEXT)) < %s
        AND created_at > NOW() - INTERVAL '7 days'
    """
    
    def __init__(self, db_connection, sample_rate: float = 0.01):
        self.db = db_connection
        self.sample_rate = sample_rate
        # An md5 hash is uniform hex text, so this cutoff keeps sample_rate of rows
        self.cutoff = f"{int(sample_rate * 0xffffffff):08x}"
    
    def _query(self, columns: str, filters: Optional[dict]):
        if filters:
            raise ValueError("ProductionSampleSource does not support filters")
        return self.db.execute(
            f"SELECT {columns} FROM production_logs {self.WHERE}", (self.cutoff,)
        )
    
    def load(self, filters: Optional[dict] = None) -> Iterator[EvalSample]:
        for row in self._query("id, input, output, metadata, created_at", filters):
            yield EvalSample(
                id=str(row['id']),
                input=row['input'],
                expected_output=None,  # No ground truth for prod
                metadata=row['metadata'],
                category='production',
                difficulty='unknown',
                created_at=row['created_at']
            )
    
    def count(self, filters: Optional[dict] = None) -> int:
        return self._query("COUNT(*)", filters).fetchone()[0]
```

### 3.2.2 Evaluation Orchestrator

```python
from typing import Dict, List, Callable, Optional
from concurrent.futures import ThreadPoolExecutor, as_completed, TimeoutError
from dataclasses import dataclass
from statistics import mean, median
import hashlib
import math
import time
import logging

logger = logging.getLogger(__name__)

@dataclass
class EvalResult:
    """Result of a single evaluation"""
    sample_id: str
    scores: Dict[str, Optional[float]]
    model_output: str
    evaluator_outputs: Dict[str, dict]
    latency_ms: float  # model generation only
    status: str  # 'success', 'partial' (some scores missing), 'error', 'timeout'
    error_message: Optional[str] = None
    evaluator_ms: float = 0.0  # time spent in evaluators

class EvalOrchestrator:
    """Coordinates the evaluation pipeline"""
    
    def __init__(self, 
                 model,
                 evaluators: Dict[str, 'Evaluator'],
                 max_workers: int = 10,
                 timeout: float = 30.0,
                 min_coverage: float = 0.95):
        self.model = model
        self.evaluators = evaluators
        self.max_workers = max_workers
        self.timeout = timeout
        self.min_coverage = min_coverage  # below this, the run is incomplete
    
    def run_evaluation(self, 
                       data_source: DataSource,
                       run_name: str,
                       filters: Optional[dict] = None) -> 'EvalRun':
        """Execute full evaluation run"""
        
        started_at = datetime.now()
        samples = list(data_source.load(filters))
        ids = [str(s.id) for s in samples]  # the database stores ids as text, so 12 and "12" are one id
        if len(set(ids)) != len(ids):
            raise ValueError("duplicate sample ids: two runs could not be paired")
        content = sorted(json.dumps([s.id, s.input, s.expected_output]) for s in samples)
        run = EvalRun(
            name=run_name,
            started_at=started_at,
            config={
                'evaluators': list(self.evaluators.keys()),
                # e.g. a hash of judge model, prompt and parser. None = unknown
                'evaluator_versions': {name: getattr(e, 'version', None)
                                       for name, e in self.evaluators.items()},
                'filters': filters,
                'model': str(self.model),
                'min_coverage': self.min_coverage,
                'dataset_hash': hashlib.sha256('\n'.join(content).encode()).hexdigest(),
            }
        )
        logger.info(f"Starting eval run '{run_name}' with {len(samples)} samples")
        
        results = []
        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            future_to_sample = {
                executor.submit(self._evaluate_sample, sample): sample
                for sample in samples
            }
            
            for future in as_completed(future_to_sample):
                sample = future_to_sample[future]
                try:
                    # The model client / sandbox must enforce `self.timeout`.
                    # Calling result(timeout=...) after `as_completed()` would
                    # not bound execution: this future is already complete.
                    result = future.result()
                    results.append(result)
                except TimeoutError as e:
                    results.append(EvalResult(
                        sample_id=sample.id, scores={}, model_output='',
                        evaluator_outputs={}, latency_ms=self.timeout * 1000,
                        status='timeout', error_message=str(e),
                    ))
                except Exception as e:
                    logger.error(f"Error evaluating {sample.id}: {e}")
                    results.append(EvalResult(
                        sample_id=sample.id,
                        scores={},
                        model_output='',
                        evaluator_outputs={},
                        latency_ms=0,
                        status='error',
                        error_message=str(e)
                    ))
                
                # Progress logging
                if len(results) % 100 == 0:
                    logger.info(f"Progress: {len(results)}/{len(samples)}")
        
        run.results = results
        run.finished_at = datetime.now()
        run.compute_aggregates()
        
        return run
    
    def _evaluate_sample(self, sample: EvalSample) -> EvalResult:
        """Evaluate a single sample"""
        # Get model output. Stop the clock before any evaluator runs.
        start_time = time.perf_counter()
        model_output = self.model.generate(sample.input)
        model_done = time.perf_counter()
        
        # Run all evaluators
        scores = {}
        evaluator_outputs = {}
        
        for name, evaluator in self.evaluators.items():
            try:
                result = evaluator.evaluate(
                    input=sample.input,
                    output=model_output,
                    expected=sample.expected_output,
                    metadata=sample.metadata
                )
                score = result['score']
                # NaN is not a score. It would count as measured and spoil every mean.
                scores[name] = score if score is not None and math.isfinite(score) else None
                evaluator_outputs[name] = result
            except Exception as e:
                logger.warning(f"Evaluator {name} failed: {e}")
                scores[name] = None
                evaluator_outputs[name] = {'error': str(e)}
        
        measured = [score for score in scores.values() if score is not None]
        if not measured:
            status = 'error'  # no evaluator returned a score
        else:
            status = 'success' if len(measured) == len(scores) else 'partial'
        
        return EvalResult(
            sample_id=sample.id,
            scores=scores,
            model_output=model_output,
            evaluator_outputs=evaluator_outputs,
            latency_ms=(model_done - start_time) * 1000,
            status=status,
            error_message=None if measured else 'no evaluator returned a score',
            evaluator_ms=(time.perf_counter() - model_done) * 1000
        )

@dataclass
class EvalRun:
    """Container for an evaluation run"""
    name: str
    started_at: datetime
    config: dict
    results: List[EvalResult] = None
    finished_at: Optional[datetime] = None
    aggregates: Optional[dict] = None
    status: str = 'incomplete'  # 'complete' once coverage is high enough
    
    def compute_aggregates(self):
        """Compute aggregate statistics"""
        if not self.results:
            raise ValueError("no samples evaluated")
        
        # Start from the configured evaluators and divide by all samples, so an
        # evaluator that always crashed shows coverage 0 instead of vanishing.
        measured = {
            name: [r.scores[name] for r in self.results
                   if r.scores.get(name) is not None]
            for name in self.config['evaluators']
        }
        total = len(self.results)
        coverage = {name: len(scores) / total for name, scores in measured.items()}
        if coverage and min(coverage.values()) >= self.config['min_coverage']:
            self.status = 'complete'
        else:
            self.status = 'incomplete'
        
        self.aggregates = {
            'total_samples': total,
            'fully_scored': sum(r.status == 'success' for r in self.results),
            'partial': sum(r.status == 'partial' for r in self.results),
            'failed': sum(r.status in {'error', 'timeout'} for r in self.results),
            'duration_seconds': (self.finished_at - self.started_at).total_seconds(),
            # None = never measured. Means cover measured samples only, so
            # always read them next to coverage.
            'evaluator_means': {
                name: mean(scores) if scores else None
                for name, scores in measured.items()
            },
            'evaluator_medians': {
                name: median(scores) if scores else None
                for name, scores in measured.items()
            },
            'evaluator_coverage': coverage,
        }
```

**Agent-aware orchestration: trials, not samples.** If the system under test is an *agent* (multi-step, tool-using, stochastic), the orchestrator above needs one structural change: run **k independent trials per task** and aggregate per-task, because a single run tells you almost nothing about reliability. The vocabulary follows Anthropic's guide [Demystifying evals for AI agents](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents) (Jan 2026): a **task** is the test case + success criteria, a **trial** is one stochastic run, the **transcript** is the full record including tool calls, and the **outcome** is the actual end-state of the environment — grade that, not what the agent claims. Report **pass@k** (≥1 of k trials succeeds) when one success is enough, and **pass^k** (all k succeed) when consistency matters — a 75% per-trial agent is only ~42% reliable at pass^3. Two pipeline consequences: (1) `EvalResult` gains a `trial_index` and aggregation happens per `(task_id)` group, and (2) each trial must start from a clean, isolated environment so failures aren't correlated through shared infra (see sandboxing in 3.5).

```python
from dataclasses import dataclass
from math import comb

@dataclass
class TaskAggregate:
    """Per-task aggregate over n trials of an agent eval.

    IMPORTANT: `n` (trials you ran) and `k` (trials the metric is about) are
    different numbers, and conflating them is the most common bug in agent
    eval pipelines. If you ran 10 trials and report "pass^3", that must mean
    "the probability that 3 randomly drawn trials all succeed" — NOT "all 10
    succeeded". Run n >= k and estimate k from n (Module 01 §1.3b).
    """
    task_id: str
    trials: int          # n — how many trials actually ran
    successes: int       # c — how many succeeded

    def pass_at_k(self, k: int) -> float:
        """P(at least one success in a draw of k) — unbiased (Chen et al. 2021)."""
        n, c = self.trials, self.successes
        if n < k:
            raise ValueError(f"{self.task_id}: ran {n} trials, cannot estimate k={k}")
        return 1.0 - comb(n - c, k) / comb(n, k)

    def pass_hat_k(self, k: int) -> float:
        """P(all k succeed in a draw of k)."""
        n, c = self.trials, self.successes
        if n < k:
            raise ValueError(f"{self.task_id}: ran {n} trials, cannot estimate k={k}")
        return comb(c, k) / comb(n, k)


# Why this matters at the pipeline layer, not just the metrics layer:
t = TaskAggregate(task_id="refund_flow", trials=10, successes=9)
print(f"pass@3  {t.pass_at_k(3):.3f}")    # pass@3  1.000
print(f"pass^3  {t.pass_hat_k(3):.3f}")   # pass^3  0.700
print(f"pass^8  {t.pass_hat_k(8):.3f}")   # pass^8  0.200
# The naive "successes == trials" test would have called this task a flat
# FAILURE at every k — one bad trial out of ten. The estimates say it
# has a 70% chance of surviving three consecutive runs and a 20% chance of
# surviving eight, which a boolean cannot show. They are only estimates: with 9
# of 10, the 95% Wilson interval for the per-trial rate is about 0.60 to 0.98,
# so pass^8 could be anywhere from about 2% to 87%. Run more trials before you
# ship on it.
```

> **Pipeline consequence:** store `(task_id, trial_index, success)` rows, not per-task booleans. Aggregation is a query, and you cannot recover trial-level detail from a collapsed boolean — so a pipeline that stores the boolean has permanently thrown away the ability to answer "what's our pass^8?" without a full re-run.

### 3.2.3 Result Storage and Retrieval

```python
from abc import ABC, abstractmethod
import random
import sqlite3
from datetime import datetime

class ResultStore(ABC):
    """Abstract storage for evaluation results"""
    
    @abstractmethod
    def save_run(self, run: EvalRun) -> str:
        pass
    
    @abstractmethod
    def load_run(self, run_id: str) -> EvalRun:
        pass
    
    @abstractmethod
    def list_runs(self, filters: Optional[dict] = None) -> List[dict]:
        pass
    
    @abstractmethod
    def compare_runs(self, run_ids: List[str]) -> dict:
        pass

class SQLiteResultStore(ResultStore):
    """SQLite-based result storage for development"""
    
    def __init__(self, db_path: str = "eval_results.db"):
        self.db_path = db_path
        self._init_db()
    
    def _init_db(self):
        conn = sqlite3.connect(self.db_path)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS eval_runs (
                id TEXT PRIMARY KEY,
                name TEXT,
                started_at TIMESTAMP,
                finished_at TIMESTAMP,
                config TEXT,
                aggregates TEXT,
                status TEXT
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS eval_results (
                id TEXT PRIMARY KEY,
                run_id TEXT,
                sample_id TEXT,
                scores TEXT,
                model_output TEXT,
                evaluator_outputs TEXT,
                latency_ms REAL,
                evaluator_ms REAL,
                status TEXT,
                error_message TEXT,
                FOREIGN KEY (run_id) REFERENCES eval_runs(id)
            )
        """)
        conn.commit()
        conn.close()
    
    def save_run(self, run: EvalRun) -> str:
        import uuid
        run_id = str(uuid.uuid4())
        
        conn = sqlite3.connect(self.db_path)
        
        # Save run metadata
        conn.execute("""
            INSERT INTO eval_runs (id, name, started_at, finished_at, config, aggregates, status)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            run_id,
            run.name,
            run.started_at.isoformat(),
            run.finished_at.isoformat() if run.finished_at else None,
            json.dumps(run.config),
            json.dumps(run.aggregates),
            run.status
        ))
        
        # Save individual results
        for result in run.results:
            conn.execute("""
                INSERT INTO eval_results 
                (id, run_id, sample_id, scores, model_output, evaluator_outputs,
                 latency_ms, evaluator_ms, status, error_message)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                str(uuid.uuid4()),
                run_id,
                result.sample_id,
                json.dumps(result.scores),
                result.model_output,
                json.dumps(result.evaluator_outputs),
                result.latency_ms,
                result.evaluator_ms,
                result.status,
                result.error_message
            ))
        
        conn.commit()
        conn.close()
        
        return run_id
    
    def load_run(self, run_id: str) -> EvalRun:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            "SELECT * FROM eval_runs WHERE id = ?", (run_id,)
        ).fetchone()
        if row is None:
            conn.close()
            raise KeyError(f"No run with id {run_id}")
        
        run = EvalRun(
            name=row['name'],
            started_at=datetime.fromisoformat(row['started_at']),
            config=json.loads(row['config']),
            finished_at=datetime.fromisoformat(row['finished_at'])
                        if row['finished_at'] else None,
            aggregates=json.loads(row['aggregates']),
            status=row['status'],
        )
        run.results = [
            EvalResult(
                sample_id=r['sample_id'],
                scores=json.loads(r['scores']),
                model_output=r['model_output'],
                evaluator_outputs=json.loads(r['evaluator_outputs']),
                latency_ms=r['latency_ms'],
                evaluator_ms=r['evaluator_ms'],
                status=r['status'],
                error_message=r['error_message'],
            )
            for r in conn.execute(
                "SELECT * FROM eval_results WHERE run_id = ?", (run_id,)
            )
        ]
        conn.close()
        return run
    
    def list_runs(self, filters: Optional[dict] = None) -> List[dict]:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT id, name, started_at, finished_at, status "
            "FROM eval_runs ORDER BY started_at DESC"
        ).fetchall()
        conn.close()
        runs = [dict(r) for r in rows]
        if filters:
            runs = [r for r in runs
                    if all(r.get(k) == v for k, v in filters.items())]
        return runs
    
    def compare_runs(self, run_ids: List[str]) -> dict:
        """Show every run's metrics, and a paired delta for the last two runs"""
        runs = {run_id: self.load_run(run_id) for run_id in run_ids}
        metrics = sorted({m for run in runs.values() for m in run.config['evaluators']})
        
        comparison = {
            'runs': [
                {'id': run_id, 'name': run.name, 'status': run.status,
                 'date': run.started_at.isoformat()}
                for run_id, run in runs.items()
            ],
            # Keyed by run, with None where a run did not measure the metric
            'metrics': {
                m: {run_id: run.aggregates['evaluator_means'].get(m)
                    for run_id, run in runs.items()}
                for m in metrics
            },
            'deltas': {},
        }
        if len(run_ids) < 2:
            return comparison
        
        # A delta is only meaningful for two complete runs on the same data, scored
        # by the same version of the evaluator. If the judge changed too, you cannot
        # tell which change moved the score. None means "not comparable", never "no change".
        old, new = runs[run_ids[-2]], runs[run_ids[-1]]
        comparable = (old.status == new.status == 'complete'
                      and old.config['dataset_hash'] == new.config['dataset_hash'])
        old_versions, new_versions = (r.config.get('evaluator_versions', {}) for r in (old, new))
        for m in metrics:
            same_judge = new_versions.get(m) is not None and new_versions[m] == old_versions.get(m)
            before = {r.sample_id: r.scores.get(m) for r in old.results}
            diffs = [
                r.scores[m] - before[r.sample_id] for r in new.results
                if r.scores.get(m) is not None and before.get(r.sample_id) is not None
            ]
            comparison['deltas'][m] = (
                self._paired_delta(diffs) if comparable and same_judge and diffs else None
            )
        
        return comparison
    
    @staticmethod
    def _paired_delta(diffs: List[float], draws: int = 2000) -> dict:
        """Mean per-sample change with a 95% bootstrap interval.
        
        With few pairs the interval is too narrow, so read 'pairs' first. If no
        sample changed, the interval is (0, 0). That does not prove that nothing
        changed: with n pairs, up to about 3/n of all samples could still differ.
        """
        rng = random.Random(0)
        means = sorted(
            sum(rng.choices(diffs, k=len(diffs))) / len(diffs) for _ in range(draws)
        )
        return {
            'delta': sum(diffs) / len(diffs),
            'ci95': (means[int(0.025 * draws)], means[int(0.975 * draws) - 1]),
            'pairs': len(diffs),
        }
```

---

## 3.3 Pipeline Patterns

### 3.3.1 Batch Evaluation Pipeline

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                      BATCH EVALUATION PIPELINE                               │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│   ┌─────────┐     ┌─────────┐     ┌─────────┐     ┌─────────┐              │
│   │ Trigger │────▶│  Load   │────▶│ Process │────▶│ Store   │              │
│   │         │     │  Data   │     │ Batch   │     │ Results │              │
│   └─────────┘     └─────────┘     └─────────┘     └─────────┘              │
│       │                                                │                     │
│       │ • Scheduled (cron)                            │                     │
│       │ • On-demand (API)                             ▼                     │
│       │ • Git push (CI/CD)                     ┌─────────────┐             │
│       │                                        │   Report    │             │
│                                                │  Generate   │             │
│                                                └─────────────┘             │
│                                                      │                      │
│                                          ┌──────────┼──────────┐           │
│                                          ▼          ▼          ▼           │
│                                    ┌─────────┐ ┌─────────┐ ┌─────────┐    │
│                                    │Dashboard│ │ Slack   │ │  Email  │    │
│                                    │         │ │ Alert   │ │ Report  │    │
│                                    └─────────┘ └─────────┘ └─────────┘    │
│                                                                              │
└─────────────────────────────────────────────────────────────────────────────┘
```

```python
from dataclasses import dataclass
from enum import Enum
import schedule
import time

class TriggerType(Enum):
    SCHEDULED = "scheduled"
    ON_DEMAND = "on_demand"
    GIT_PUSH = "git_push"

@dataclass  
class PipelineConfig:
    name: str
    data_sources: List[DataSource]
    evaluators: Dict[str, 'Evaluator']
    schedule: Optional[str] = None  # Daily run time, "HH:MM"
    notification_channels: List[str] = None
    
class BatchEvalPipeline:
    """Scheduled batch evaluation pipeline"""
    
    def __init__(self, config: PipelineConfig):
        self.config = config
        self.orchestrator = EvalOrchestrator(
            model=self._load_model(),
            evaluators=config.evaluators
        )
        self.result_store = SQLiteResultStore()
        self.notifier = Notifier(config.notification_channels)
    
    def run(self, trigger: TriggerType = TriggerType.ON_DEMAND) -> str:
        """Execute the pipeline"""
        
        run_name = f"{self.config.name}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        
        # Combine all data sources. Ids must be unique across them, e.g. "golden:12"
        all_samples = []
        for source in self.config.data_sources:
            all_samples.extend(list(source.load()))
        
        # Create a unified data source
        unified_source = InMemoryDataSource(all_samples)
        
        # Run evaluation
        run = self.orchestrator.run_evaluation(
            data_source=unified_source,
            run_name=run_name
        )
        
        # Store results
        run_id = self.result_store.save_run(run)
        
        # Generate and send report
        report = self._generate_report(run)
        self.notifier.send(report)
        
        # In CI, an incomplete run must exit non-zero: it is not a pass. This checks
        # only that the scores exist. The gate in Module 07 decides if they are good enough.
        if trigger is TriggerType.GIT_PUSH and run.status != 'complete':
            raise SystemExit(f"Eval run {run_id} is {run.status}")
        
        return run_id
    
    def schedule_pipeline(self):
        """Set up scheduled execution"""
        if self.config.schedule:
            schedule.every().day.at(self.config.schedule).do(
                self.run, 
                trigger=TriggerType.SCHEDULED
            )
            
            while True:
                schedule.run_pending()
                time.sleep(60)
    
    def _generate_report(self, run: EvalRun) -> dict:
        return {
            'title': f"Eval Run: {run.name} ({run.status})",
            'summary': {
                'samples': run.aggregates['total_samples'],
                'fully_scored': run.aggregates['fully_scored'],
                'partial': run.aggregates['partial'],
                'failed': run.aggregates['failed'],
                'duration': f"{run.aggregates['duration_seconds']:.1f}s"
            },
            'scores': run.aggregates['evaluator_means'],
            'coverage': run.aggregates['evaluator_coverage'],
            'link': f"/evals/{run.name}"
        }
```

**The "Git push" trigger grew teeth in 2025–2026.** Evals-as-CI-gates is now a first-class product feature rather than a custom script: [Braintrust's GitHub Action](https://www.braintrust.dev/articles/langsmith-vs-braintrust) runs the eval suite on every PR, posts score summaries as PR comments, and blocks merge when scores fall below configured thresholds. The practice pattern that goes with it ([MLAI Digital](https://www.mlaidigital.com/blogs/llm-evaluation-frameworks-2025-vs-2026-what-matters-now-2026)): a golden dataset of roughly 200–500 examples built from real production failures, with automated quality gates per pipeline stage. Such a set shows whether known failures are repaired. To compare two versions, use a separate random sample of real requests (Module 06 §6.5). Treat the eval suite like a test suite — it runs on every change to prompts, retrieval config, or model version, not on a nightly cron alone.

### 3.3.2 Streaming Evaluation Pipeline

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                    STREAMING EVALUATION PIPELINE                             │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│  Production Traffic                                                          │
│        │                                                                     │
│        ▼                                                                     │
│  ┌─────────────┐                                                            │
│  │   Sampler   │ ◄── Sample 1% of traffic                                   │
│  │   (1%)      │                                                            │
│  └──────┬──────┘                                                            │
│         │                                                                    │
│         ▼                                                                    │
│  ┌─────────────┐     ┌─────────────┐     ┌─────────────┐                   │
│  │   Message   │────▶│   Worker    │────▶│  Real-time  │                   │
│  │   Queue     │     │   Pool      │     │  Store      │                   │
│  │  (Kafka)    │     │  (K8s)      │     │  (Redis)    │                   │
│  └─────────────┘     └─────────────┘     └─────────────┘                   │
│                            │                    │                           │
│                            │                    ▼                           │
│                            │             ┌─────────────┐                    │
│                            │             │ Live        │                    │
│                            │             │ Dashboard   │                    │
│                            │             └─────────────┘                    │
│                            │                                                 │
│                            ▼                                                 │
│                     ┌─────────────┐                                         │
│                     │   Anomaly   │──── Alert if scores drop                │
│                     │   Detector  │                                         │
│                     └─────────────┘                                         │
│                                                                              │
└─────────────────────────────────────────────────────────────────────────────┘
```

```python
from kafka import KafkaConsumer, KafkaProducer
import redis
import json
import math
import random
import time
from statistics import mean, stdev
from threading import Thread

class StreamingEvalPipeline:
    """Real-time evaluation on production traffic"""
    
    def __init__(self, 
                 kafka_broker: str,
                 input_topic: str,
                 output_topic: str,
                 redis_host: str,
                 evaluators: Dict[str, 'Evaluator'],
                 reference_means: Dict[str, float],
                 sample_rate: float = 0.01):
        
        # KafkaConsumer is not thread safe, so each worker builds its own.
        # The shared group_id splits the topic's partitions between them.
        self.make_consumer = lambda: KafkaConsumer(
            input_topic,
            bootstrap_servers=[kafka_broker],
            group_id='streaming-eval',
            value_deserializer=lambda m: json.loads(m.decode('utf-8'))
        )
        
        self.producer = KafkaProducer(
            bootstrap_servers=[kafka_broker],
            value_serializer=lambda v: json.dumps(v).encode('utf-8')
        )
        
        self.redis = redis.Redis(host=redis_host)
        self.evaluators = evaluators
        self.sample_rate = sample_rate
        self.output_topic = output_topic
        
        # Anomaly detection
        # Fixed reference means, e.g. from the last released version. A baseline
        # that follows live scores would absorb the drop it should report.
        self.reference_means = reference_means
        self.window_size = 400
        self.alert_threshold = 0.1  # Alert if a 0-1 score drops by 0.1
        self.min_coverage = 0.95    # Alert if fewer results are measured
        self.max_silence = 3600     # Seconds without a full window; set from traffic
        self.last_window = {metric: time.time() for metric in evaluators}
    
    def start(self, num_workers: int = 4):
        """Start the streaming pipeline"""
        
        workers = []
        for i in range(num_workers):
            worker = Thread(target=self._worker_loop, args=(i,))
            worker.start()
            workers.append(worker)
        
        # Start anomaly detection thread
        anomaly_thread = Thread(target=self._anomaly_detection_loop)
        anomaly_thread.start()
        
        for worker in workers:
            worker.join()
    
    def _worker_loop(self, worker_id: int):
        """Process messages from the queue"""
        for message in self.make_consumer():
            # Probabilistic sampling
            if random.random() > self.sample_rate:
                continue
            
            data = message.value
            
            # Run evaluation
            scores = {}
            for name, evaluator in self.evaluators.items():
                try:
                    result = evaluator.evaluate(
                        input=data['input'],
                        output=data['output'],
                        expected=None
                    )
                    score = result['score']
                    # One NaN or one NumPy number would stop the check of the whole window
                    scores[name] = float(score) if score is not None and math.isfinite(score) else None
                except Exception as e:
                    scores[name] = None
            
            try:
                # Store in Redis for real-time dashboard
                self._store_result(data['request_id'], scores)
                
                # Publish to output topic
                self.producer.send(self.output_topic, {
                    'request_id': data['request_id'],
                    'scores': scores,
                    'timestamp': datetime.now().isoformat()
                })
            except Exception as e:  # one bad write must not kill the worker
                logger.error(f"Worker {worker_id} could not store a result: {e}")
    
    def _store_result(self, request_id: str, scores: dict):
        """Store result in Redis with windowing"""
        
        pipe = self.redis.pipeline()
        
        # Store individual result (Redis cannot store None)
        measured = {m: s for m, s in scores.items() if s is not None}
        if measured:
            pipe.hset(f"eval:{request_id}", mapping=measured)
            pipe.expire(f"eval:{request_id}", 3600)  # 1 hour TTL
        
        # Queue every attempt, so a failing evaluator shows up as lost coverage
        for metric, score in scores.items():
            pipe.lpush(f"window:{metric}", 'unmeasured' if score is None else score)
            pipe.ltrim(f"window:{metric}", 0, 10 * self.window_size - 1)
        
        pipe.execute()
    
    def _anomaly_detection_loop(self):
        """Monitor for anomalies in scores"""
        while True:
            for metric in self.evaluators:
                try:
                    self._check_window(metric)
                except Exception as e:
                    self._send_health_alert(metric, f"check failed: {e}")
            time.sleep(10)
    
    def _check_window(self, metric: str):
        """Test each full window once, against the fixed reference"""
        key = f"window:{metric}"
        if self.redis.llen(key) < self.window_size:
            if time.time() - self.last_window[metric] > self.max_silence:
                self._send_health_alert(metric, "too few new results")
                self.last_window[metric] = time.time()
            return
        
        # rpop removes what it reads. Re-testing overlapping windows every
        # 10 seconds would raise many false alerts.
        entries = self.redis.rpop(key, self.window_size)
        self.last_window[metric] = time.time()
        scores = [float(e) for e in entries if e != b'unmeasured']
        coverage = len(scores) / len(entries)
        if coverage < self.min_coverage:
            self._send_health_alert(metric, f"only {coverage:.1%} of results measured")
            # The gap must not hide a drop. Count each missing score as a perfect 1.0
            scores += [1.0] * (len(entries) - len(scores))
        
        current_mean = mean(scores)
        drop = self.reference_means[metric] - current_mean
        std_error = stdev(scores) / len(scores) ** 0.5
        # The drop must be large enough to matter and larger than sampling noise
        if drop > self.alert_threshold and drop > 3 * std_error:
            self._send_alert(metric, self.reference_means[metric], current_mean)
    
    def _send_health_alert(self, metric: str, problem: str):
        """Send alert when the evaluator, not the model, may be broken"""
        print(f"ALERT: {metric} is not being measured properly: {problem}")
    
    def _send_alert(self, metric: str, baseline: float, current: float):
        """Send alert for score degradation"""
        print(f"ALERT: {metric} dropped from {baseline:.3f} to {current:.3f}")
        # Integration with PagerDuty, Slack, etc.
```

### 3.3.3 Hierarchical Evaluation Pipeline

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                   HIERARCHICAL EVALUATION PIPELINE                           │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│  ┌──────────────────────────────────────────────────────────────────────┐   │
│  │ LEVEL 1: Fast Filters (< 10ms)                                       │   │
│  │ ┌─────────┐ ┌─────────┐ ┌─────────┐ ┌─────────┐                     │   │
│  │ │ Format  │ │ Length  │ │ Regex   │ │ Keyword │                     │   │
│  │ │ Check   │ │ Check   │ │ Match   │ │ Filter  │                     │   │
│  │ └────┬────┘ └────┬────┘ └────┬────┘ └────┬────┘                     │   │
│  │      └───────────┴───────────┴───────────┘                           │   │
│  │                          │                                            │   │
│  │              PASS? ──────┴─────── FAIL → Reject (80% filtered)       │   │
│  └──────────────────────────┬───────────────────────────────────────────┘   │
│                             │                                                │
│                             ▼                                                │
│  ┌──────────────────────────────────────────────────────────────────────┐   │
│  │ LEVEL 2: Semantic Evaluation (< 1s)                                  │   │
│  │ ┌─────────────┐ ┌─────────────┐ ┌─────────────┐                     │   │
│  │ │ Embedding   │ │ Fast LLM    │ │ Classifier  │                     │   │
│  │ │ Similarity  │ │ Judge       │ │ (safety)    │                     │   │
│  │ └──────┬──────┘ └──────┬──────┘ └──────┬──────┘                     │   │
│  │        └───────────────┴───────────────┘                             │   │
│  │                          │                                            │   │
│  │            UNCERTAIN? ───┴───── PASS/FAIL → Final (95% resolved)     │   │
│  └──────────────────────────┬───────────────────────────────────────────┘   │
│                             │                                                │
│                             ▼                                                │
│  ┌──────────────────────────────────────────────────────────────────────┐   │
│  │ LEVEL 3: Deep Evaluation (< 30s)                                     │   │
│  │ ┌─────────────┐ ┌─────────────┐                                     │   │
│  │ │ Judge Panel │ │ Human Queue │                                     │   │
│  │ │ (3 judges)  │ │ (if needed) │                                     │   │
│  │ └─────────────┘ └─────────────┘                                     │   │
│  └──────────────────────────────────────────────────────────────────────┘   │
│                                                                              │
└─────────────────────────────────────────────────────────────────────────────┘
```

```python

class PanelEvaluator:
    """Fit MultiJudgePanel (Module 2, section 2.3.2) to this pipeline."""
    
    def __init__(self, judges: list, criteria: str):
        self.panel = MultiJudgePanel(judges)
        self.criteria = criteria
    
    def evaluate(self, sample: EvalSample) -> dict:
        # The response being judged is stored with the sample
        result = self.panel.evaluate(
            sample.input, sample.metadata['model_output'], self.criteria
        )
        # A verdict needs at least 2 of 3 judges. UNMEASURED and TIE give None.
        verdict = result['final_verdict'] if result['coverage'] > 0.5 else None
        return {'score': {'PASS': 1.0, 'FAIL': 0.0}.get(verdict)}

class HierarchicalPipeline:
    """Multi-level evaluation with early exits"""
    
    def __init__(self):
        # Level 1: Fast filters
        self.level1_filters = [
            FormatValidator(),
            LengthValidator(min_len=10, max_len=10000),
            SafetyKeywordFilter(),
        ]
        
        # Level 2: Semantic evaluation
        self.level2_evaluators = {
            'similarity': EmbeddingSimilarity(),
            'quick_judge': FastLLMJudge(model='claude-haiku-4-5'),
            'safety': SafetyClassifier()
        }
        
        # Level 3: Deep evaluation.
        # In one study (PoLL, https://arxiv.org/abs/2404.18796), a panel of
        # three smaller, diverse judges outperformed a single GPT-4 judge
        # with less intra-model bias at ~1/7 the cost. That does not hold for
        # every panel, so check yours against human labels. Diversify vendors
        # to dilute self-preference bias.
        self.level3_evaluators = {
            'expert_panel': PanelEvaluator(
                # One adapter per vendor, each with Module 2's
                # evaluate(question, response, criteria) -> Verdict | None
                judges=[ClaudeJudge(), GPTJudge(), GeminiJudge()],
                criteria="Correct, complete, and answers the question"
            ),
        }
        
        # Thresholds
        self.level2_pass_threshold = 0.8
        self.level2_fail_threshold = 0.3
        self.safety_threshold = 0.9  # a veto, never averaged with quality
    
    def _score_all(self, evaluators: dict, sample: EvalSample) -> dict:
        """Score with every evaluator. None means unmeasured."""
        scores = {}
        for name, evaluator in evaluators.items():
            try:
                score = evaluator.evaluate(sample)['score']
                # NaN and a number off the 0 to 1 scale are not scores: both could pass the safety veto
                scores[name] = score if score is not None and 0 <= score <= 1 else None
            except Exception as e:
                logger.warning(f"Evaluator {name} failed: {e}")
                scores[name] = None
        return scores
    
    def evaluate(self, sample: EvalSample) -> dict:
        result = {
            'sample_id': sample.id,
            'level': 0,
            'scores': {},
            'status': 'pending'
        }
        
        # Level 1: Fast Filters
        for filter in self.level1_filters:
            if not filter.check(sample):
                result['level'] = 1
                result['status'] = 'rejected'
                result['rejection_reason'] = filter.name
                return result
        
        # Level 2: Semantic Evaluation
        level2_scores = self._score_all(self.level2_evaluators, sample)
        result['scores'].update(level2_scores)
        result['level'] = 2
        
        # Safety decides on its own: good quality cannot make up for it
        safety = level2_scores['safety']
        if safety is not None and safety < self.safety_threshold:
            result['status'] = 'failed'
            result['final_score'] = safety
            return result
        
        # If a quality score is missing, skip the early exits and go deeper
        quality = [s for name, s in level2_scores.items() if name != 'safety']
        avg_score = sum(quality) / len(quality) if None not in quality else None
        if avg_score is not None and avg_score <= self.level2_fail_threshold:
            result['status'] = 'failed'
            result['final_score'] = avg_score
            return result
        
        # Only now: a missing safety score must not hide a failure
        if safety is None:
            result['status'] = 'unmeasured'  # send to the human queue
            return result
        
        if avg_score is not None and avg_score >= self.level2_pass_threshold:
            result['status'] = 'passed'
            result['final_score'] = avg_score
            return result
        
        # Level 3: Deep Evaluation (uncertain cases only)
        level3_scores = self._score_all(self.level3_evaluators, sample)
        result['scores'].update(level3_scores)
        result['level'] = 3
        if None in level3_scores.values():
            result['status'] = 'unmeasured'  # send to the human queue
            return result
        
        result['final_score'] = sum(level3_scores.values()) / len(level3_scores)
        result['status'] = 'passed' if result['final_score'] >= 0.5 else 'failed'
        
        return result
```

### 3.3.4 Trace-to-Dataset Flywheel

The batch and streaming patterns above treat the test set as a fixed input. The pattern that became the 2025–2026 consensus closes the loop: production traces continuously *become* new test cases. Offline evals gate releases; online evals score a sample of live traffic asynchronously; failures get clustered, triaged, and promoted into the golden set — which the CI gate then enforces forever ([OpenAI Cookbook: evaluation flywheel](https://developers.openai.com/cookbook/examples/evaluation/building_resilient_prompts_using_an_evaluation_flywheel), Oct 2025, now archived, for the failure analysis; [LangChain, "LLM Evals"](https://www.langchain.com/articles/llm-evals)).

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                     TRACE-TO-DATASET FLYWHEEL                                │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│   ┌──────────────┐   sample    ┌──────────────┐   low-score  ┌───────────┐ │
│   │  Production  │────────────▶│  Async LLM   │─────────────▶│  Failure  │ │
│   │  Traces      │  (async,    │  Judge       │   traces     │  Cluster  │ │
│   │  (OTel)      │  off the    │  (sampled)   │              │  + Triage │ │
│   └──────────────┘  hot path)  └──────────────┘              └─────┬─────┘ │
│          ▲                                                          │       │
│          │                                              human       │       │
│          │                                              approves    ▼       │
│   ┌──────┴───────┐             ┌──────────────┐  gate   ┌───────────────┐  │
│   │   Deploy     │◀────────────│   CI Eval    │◀────────│  Golden Set   │  │
│   │              │  pass       │   Gate (PR)  │         │  += new rows  │  │
│   └──────────────┘             └──────────────┘         └───────────────┘  │
│                                                                              │
└─────────────────────────────────────────────────────────────────────────────┘
```

Two of the loop's stages got productized in 2025–2026 — failure clustering by [LangSmith's Insights Agent](https://latitude.so/blog/best-llm-observability-tools-agents-latitude-vs-langfuse-langsmith) (GA Oct 2025) and [Braintrust Loop](https://www.braintrust.dev/) (an AI assistant over logs that surfaces failure modes and generates scorers from plain-English descriptions) — but the promotion step should stay human-approved: a person decides which failures become permanent regression tests ([NVIDIA data-flywheel blueprint](https://github.com/NVIDIA-AI-Blueprints/data-flywheel)).

```python
import math

class DatasetPromoter:
    """Promote judged production failures into the versioned golden set."""

    def __init__(self, test_set_manager: 'TestSetManager',
                 score_threshold: float = 0.5):
        self.manager = test_set_manager
        self.score_threshold = score_threshold
        self.candidates: List[EvalSample] = []
        self.unmeasured: List[dict] = []  # traces to judge again
        # By trace id. The person who labels must not see them (Module 04 §4.6).
        self.judge_scores: Dict[str, dict] = {}

    def ingest(self, trace: dict, judge_scores: Dict[str, Optional[float]]):
        """Called by the async judging worker for each sampled trace."""
        scores = [s if s is not None and math.isfinite(s) else None   # NaN is missing too
                  for s in judge_scores.values()]
        if not any(s is not None and s < self.score_threshold for s in scores):
            if not scores or None in scores:
                self.unmeasured.append(trace)  # a missing score is not a pass
            return  # no failure seen
        self.judge_scores[trace['trace_id']] = judge_scores
        self.candidates.append(EvalSample(
            id=trace['trace_id'],
            input=trace['input'],
            expected_output=None,        # human adds the target during triage
            metadata={'source_trace': trace['trace_id']},
            category='production_failure',
            difficulty='unknown',
            created_at=datetime.now(),
        ))

    def review_queue(self) -> List[EvalSample]:
        """Surface candidates for human triage (dedupe / label / reject)."""
        return self.candidates

    def promote(self, approved: List[EvalSample],
                name: str, current_version: str) -> str:
        """Human-approved failures become a new golden-set version (3.4.1)."""
        no_target = [s.id for s in approved if s.expected_output is None]
        if no_target:
            raise ValueError(f"add expected_output before promoting: {no_target}")
        existing = self.manager.load_version(current_version)
        known = {s.id: s.expected_output for s in existing}
        new = {s.id: s for s in approved if s.id not in known}
        targets = known | {s.id: s.expected_output for s in new.values()}
        conflicts = [s.id for s in approved if s.expected_output != targets[s.id]]
        if conflicts:  # a corrected target must not get lost without a message
            raise ValueError(f"another target exists for: {conflicts}")
        version = self.manager.create_version(
            name=name,
            samples=existing + list(new.values()),
            description=f"Promoted {len(new)} production failures",
        ) if new else current_version
        done = {s.id for s in approved}
        self.candidates = [c for c in self.candidates if c.id not in done]
        return version
```

The flywheel is also where this module connects to the previous one: the failure clusters are exactly the "open coding → axial coding" error-analysis artifacts, and every promoted row should carry a human label that the LLM judge is later calibrated against ([Hamel Husain & Shreya Shankar, evals FAQ](https://hamel.dev/blog/posts/evals-faq/evals-faq.pdf)). This queue holds only traces that the judge failed. They show how often a FAIL is wrong. To find the failures that the judge misses, also label a random sample of the traces that it passed.

**Keep the promoted failures apart from the rest of the golden set.** They have the category `production_failure`. Use them to see whether a known failure is repaired, and whether it stays repaired. Do not use them to decide which of two versions is better. For that, take only `[s for s in samples if s.category != 'production_failure']`. This leaves out only the cases that `DatasetPromoter` added. Failures from the router in Module 06 §6.5 keep their topic as the category. So mark them in `metadata`, and leave them out too. A version looks worse than it is on its own failures, and better than it is on those that it was released to repair (Module 06 §6.5).

---

## 3.4 Data Management

### 3.4.1 Test Set Versioning

```python
import hashlib
from datetime import datetime
import git

class TestSetManager:
    """Version control for evaluation datasets"""
    
    def __init__(self, base_path: str):
        self.base_path = base_path
        self.repo = git.Repo(base_path)
    
    def create_version(self, 
                       name: str, 
                       samples: List[EvalSample],
                       description: str) -> str:
        """Create a new version of a test set"""
        
        # Calculate content hash
        content = json.dumps([s.to_dict() for s in samples], sort_keys=True)
        content_hash = hashlib.sha256(content.encode()).hexdigest()[:8]
        
        version = f"{name}_v{datetime.now().strftime('%Y%m%d')}_{content_hash}"
        
        # Save to file
        file_path = f"{self.base_path}/datasets/{version}.json"
        with open(file_path, 'w') as f:
            json.dump({
                'version': version,
                'name': name,
                'description': description,
                'created_at': datetime.now().isoformat(),
                'num_samples': len(samples),
                'samples': [s.to_dict() for s in samples]
            }, f, indent=2)
        
        # Commit to git
        self.repo.index.add([file_path])
        self.repo.index.commit(f"Add test set version: {version}")
        
        return version
    
    def load_version(self, version: str) -> List[EvalSample]:
        """Load a specific version of a test set"""
        file_path = f"{self.base_path}/datasets/{version}.json"
        
        with open(file_path, 'r') as f:
            data = json.load(f)
        
        return [
            EvalSample(
                id=s['id'],
                input=s['input'],
                expected_output=s.get('expected_output'),
                metadata=s.get('metadata', {}),
                category=s.get('category', 'general'),
                difficulty=s.get('difficulty', 'medium'),
                created_at=datetime.fromisoformat(s['created_at'])
                           if s.get('created_at') else None
            )
            for s in data['samples']
        ]
    
    def diff_versions(self, version_a: str, version_b: str) -> dict:
        """Compare two versions of a test set"""
        samples_a = {s.id: s for s in self.load_version(version_a)}
        samples_b = {s.id: s for s in self.load_version(version_b)}
        
        added = set(samples_b.keys()) - set(samples_a.keys())
        removed = set(samples_a.keys()) - set(samples_b.keys())
        
        modified = []
        for id in set(samples_a.keys()) & set(samples_b.keys()):
            if samples_a[id].to_dict() != samples_b[id].to_dict():
                modified.append(id)
        
        return {
            'added': list(added),
            'removed': list(removed),
            'modified': modified,
            'unchanged': len(samples_a) - len(removed) - len(modified)
        }
```

### 3.4.2 Sample Stratification

```python
from collections import defaultdict
import random

class StratifiedSampler:
    """Ensure balanced sampling across categories"""
    
    def __init__(self, stratify_by: List[str]):
        self.stratify_by = stratify_by
    
    def sample(self, 
               samples: List[EvalSample], 
               n: int,
               strategy: str = 'proportional') -> List[EvalSample]:
        """
        Sample n items with stratification.
        
        strategy: 
            - 'proportional': maintain original distribution
            - 'balanced': equal samples per stratum
            - 'min_per_stratum': ensure minimum per stratum, then proportional
        
        Raises ValueError instead of returning fewer than n items or an empty
        stratum. After sampling, self.weights[key] is the number of population
        items each sampled item stands for. Use it to weight a mean, or an
        oversampled stratum will count for too much.
        """
        
        # Group by strata
        strata = defaultdict(list)
        for sample in samples:
            key = tuple(getattr(sample, attr, 'unknown') for attr in self.stratify_by)
            strata[key].append(sample)
        
        sizes = {key: len(group) for key, group in strata.items()}
        if n > len(samples):
            raise ValueError(f"asked for {n} of {len(samples)} samples")
        
        if strategy == 'proportional':
            counts = self._proportional(sizes, n)
        elif strategy == 'balanced':
            counts = self._proportional({key: 1 for key in sizes}, n)
        elif strategy == 'min_per_stratum':
            counts = {key: min(5, size) for key, size in sizes.items()}
            left = n - sum(counts.values())
            if left < 0:
                raise ValueError(f"n={n} is too small for the minimum per stratum")
            if left:
                extra = self._proportional(
                    {key: sizes[key] - counts[key] for key in sizes}, left)
                counts = {key: counts[key] + extra[key] for key in sizes}
        else:
            raise ValueError(f"unknown strategy: {strategy}")
        
        bad = {key: (counts[key], sizes[key]) for key in sizes
               if not 0 < counts[key] <= sizes[key]}
        if bad:
            raise ValueError(f"cannot fill strata (wanted, available): {bad}")
        
        self.weights = {key: sizes[key] / counts[key] for key in sizes}
        return [s for key, group in strata.items()
                for s in random.sample(group, counts[key])]
    
    def _proportional(self, sizes: dict, n: int) -> dict:
        """Split n by size. Leftover items go to the largest remainders."""
        exact = {key: n * size / sum(sizes.values()) for key, size in sizes.items()}
        counts = {key: int(x) for key, x in exact.items()}
        by_remainder = sorted(exact, key=lambda key: counts[key] - exact[key])
        for key in by_remainder[:n - sum(counts.values())]:
            counts[key] += 1
        return counts

# Example usage
sampler = StratifiedSampler(stratify_by=['category', 'difficulty'])
# Every stratum must hold its share of n, or this raises. Leave out promoted
# failures first: they would be a stratum of their own (3.3.4)
balanced_sample = sampler.sample(all_samples, n=1000, strategy='balanced')
```

---

## 3.5 Worked Examples (2026)

Four pipeline patterns you can drop into a real project today.

#### Example 1 — Hosted offline-eval pipeline with Braintrust

Braintrust packages dataset → task → scorers → experiment view in one API. Good fit when you want a hosted UI without building it yourself. Since 2025 it also ships the CI half of the loop — a GitHub Action that posts experiment scores on PRs and blocks merge below thresholds — and [Loop](https://www.braintrust.dev/), an assistant that clusters log failures and generates scorers from plain-English descriptions.

```python
# pip install braintrust autoevals anthropic openai
# Needs ANTHROPIC_API_KEY for the task and BRAINTRUST_API_KEY for logging. Factuality
# is an LLM judge; by default its calls go through Braintrust's gateway.
from braintrust import Eval
from autoevals import Factuality
from anthropic import Anthropic

client = Anthropic()

# Without this text the model could only guess your hours.
HELP_CENTER = """Password reset: click 'Forgot password' on the login page.
Hours: 9am-9pm ET, 7 days a week."""

def task(input: str) -> str | None:
    r = client.messages.create(
        model="claude-haiku-4-5",      # cheap model under test
        max_tokens=512,
        system=f"Answer only from this help center text:\n{HELP_CENTER}",
        messages=[{"role": "user", "content": input}],
    )
    if r.stop_reason != "end_turn":    # refused or cut off: the customer got no answer
        return None
    return r.content[0].text

def factuality(input, output, expected):
    if output is None:
        return 0                       # in a product eval, no answer is a failure
    # The default judge model can change; pin it with Factuality(model=...).
    return Factuality().eval(input=input, output=output, expected=expected).score

Eval(
    "support-bot-v3",            # project name in Braintrust
    data=lambda: [
        {"input": "How do I reset my password?",
         "expected": "Click 'Forgot password' on the login page."},
        {"input": "What are your hours?",
         "expected": "We are open 9am–9pm ET, 7 days a week."},
    ],
    task=task,
    scores=[factuality],
)
# Run: `bt eval pipeline.py` — produces a diffable experiment view in the web UI.
# `bt` is a separate program: npm install -g @braintrust/bt
```

Two kinds of crash leave a case without a score. If `task` crashes, for example because the API is down, Braintrust counts an error. If the judge fails, the run still counts 0 errors, and the reason is only in the metadata of the case, in the field `scorer_errors`. In both situations the average covers only the scored cases. So compare the number of scored cases with the size of the dataset before you read the average.

#### Example 2 — Inspect AI task graph for a multi-evaluator pipeline

[Inspect AI](https://inspect.aisi.org.uk/) (UK AI Security Institute) matured into the reference open-source harness: the companion [`inspect_evals`](https://github.com/UKGovernmentBEIS/inspect_evals) repo ships 200+ prebuilt evals, and METR migrated its time-horizon suite onto Inspect in Jan 2026 ([METR Time Horizon 1.1](https://metr.org/blog/2026-1-29-time-horizon-1-1/)).

```python
# Inspect lets you compose Solvers + Scorers — each Sample flows through them.
from inspect_ai import Task, task, eval as run_eval
from inspect_ai.dataset import json_dataset
from inspect_ai.solver import generate, system_message
from inspect_ai.scorer import (
    model_graded_qa, includes, match, mean, stderr,
)

@task
def faq_pipeline():
    return Task(
        dataset=json_dataset("data/faq.jsonl"),     # {input, target} per line
        solver=[system_message("Answer concisely."), generate()],
        scorer=[
            includes(),                              # cheap rule-based first
            match("exact", ignore_case=True),        # whole output equals the target
            # LLM judge. All three scorers run on every sample. Use a judge from
            # another model family than the model under test (Module 2, 2.6).
            model_graded_qa(model="openai/gpt-5.5"),
        ],
        metrics=[mean(), stderr()],
    )

# Run 5 epochs to average out run-to-run noise on each sample. stderr() is still
# the error over samples, so epochs do not replace a larger dataset:
# inspect eval pipeline.py --epochs 5 --model anthropic/claude-sonnet-4-6
```

#### Example 3 — OpenTelemetry-traced evaluator (vendor-neutral)

Emit GenAI-conventions traces so the same evaluator works against Phoenix, Langfuse, LangSmith, or Braintrust by swapping the OTel exporter — no code changes.

The [OTel GenAI semantic conventions](https://opentelemetry.io/docs/specs/semconv/gen-ai/) became the de facto trace schema for LLM systems in 2025–2026, and they matter to pipeline design because your eval pipeline and your production observability can now share one span format. The conventions are not stable yet (status below), so attribute names can still change. The taxonomy ([OTel GenAI observability blog, 2026](https://opentelemetry.io/blog/2026/genai-observability/); [agent-spans spec](https://opentelemetry.io/docs/specs/semconv/gen-ai/gen-ai-agent-spans/)):

```
invoke_agent  (top-level agent span)
 ├── chat            (one span per LLM call)
 │     gen_ai.request.model, gen_ai.usage.input_tokens / output_tokens,
 │     gen_ai.response.finish_reasons, gen_ai.system_instructions,
 │     gen_ai.input.messages, gen_ai.output.messages
 └── execute_tool    (one span per tool invocation)
```

| Attribute | What it carries | Why evals care |
|---|---|---|
| `gen_ai.request.model` | requested model id | slice scores by model/version |
| `gen_ai.usage.input_tokens` / `output_tokens` | token counts | cost-per-eval, judge-cost budgets |
| `gen_ai.response.finish_reasons` | stop / length / tool_use … | detect truncation masquerading as failure |
| `gen_ai.input.messages` / `gen_ai.output.messages` | full conversation payloads | replay traces as eval samples (flywheel, 3.3.4) |
| `gen_ai.system_instructions` | system prompt | catch prompt-version drift between runs |

One honest caveat for anything you build on this: as of Dec 24, 2026 the GenAI conventions are **still marked "Development" (experimental), not stable**. They now live in their own [semantic-conventions-genai repository](https://github.com/open-telemetry/semantic-conventions-genai), split out of the main OTel repo. Its first standalone release, v0.1.0, already contains breaking changes, such as renamed attributes and replaced metrics ([changelog](https://github.com/open-telemetry/semantic-conventions-genai/blob/main/CHANGELOG.md)). Vendors adopted them anyway — MLflow documents native GenAI-semconv tracing ([mlflow.org](https://mlflow.org/docs/latest/genai/tracing/opentelemetry/genai-semconv/)), and Claude Code trace support is noted as beta in the OTel blog. Practical consequence: pin the semconv version in your pipeline config and treat attribute renames as a schema migration, exactly like a DB.

```python
# pip install opentelemetry-api opentelemetry-sdk opentelemetry-exporter-otlp-proto-http \
#             openinference-instrumentation-openai openai
# Default attribute names are OpenInference's (llm.model_name, llm.token_count.*).
# Set OPENINFERENCE_ENABLE_GENAI_SEMCONV=true to also emit the gen_ai.* names above, except
# gen_ai.system_instructions: the system prompt is then the first entry of gen_ai.input.messages.
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from openinference.instrumentation.openai import OpenAIInstrumentor
from openai import OpenAI

trace.set_tracer_provider(TracerProvider())
trace.get_tracer_provider().add_span_processor(
    BatchSpanProcessor(OTLPSpanExporter())   # OTEL_EXPORTER_OTLP_ENDPOINT picks the backend
)
OpenAIInstrumentor().instrument()            # auto-traces every OpenAI call
tracer = trace.get_tracer("evals")

client = OpenAI()

def evaluate_one(sample):
    with tracer.start_as_current_span("eval.sample") as span:
        span.set_attribute("eval.sample_id", sample["id"])
        span.set_attribute("eval.suite", "faq-v3")
        choice = client.chat.completions.create(
            model="gpt-5.5",
            messages=[{"role": "user", "content": sample["input"]}],
        ).choices[0]
        # A refused or cut-off answer is a failure of the product. Record why there is no
        # answer: a refusal also ends with finish_reason "stop", like a wrong answer.
        reason = "refusal" if choice.message.refusal else choice.finish_reason
        span.set_attribute("eval.end_reason", reason)
        out = (choice.message.content or "") if reason == "stop" else ""
        score = float(sample["expected"].lower() in out.lower())
        span.set_attribute("eval.score", score)
        return score
```

#### Example 4 — Sandboxed agent-eval pipeline (Inspect AI + Docker)

Everything earlier in this module assumed the system under test only *returns text*. Agent evals break that assumption: the agent runs shell commands, edits files, and mutates state — so the pipeline must provide an **isolated, disposable environment per trial**. Three reasons this is non-negotiable:

1. **Safety** — an agent that can run `rm -rf` or exfiltrate credentials must not do it on the eval host.
2. **Statistical validity** — trials that share an environment have correlated failures (one trial's leftover files break the next), corrupting pass@k/pass^k estimates. Anthropic's agent-evals guidance is explicit: isolate each trial in a clean environment ([Demystifying evals for AI agents](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents)).
3. **Outcome grading** — to "grade what the agent produced, not the path it took," the scorer must inspect the *end state of the environment*, which requires owning that environment.

This is how the serious benchmarks are built: Terminal-Bench 2.0's 89 human-verified terminal tasks each run in isolated Docker containers, and frontier models failed more than a third of them when the paper was written: the best agent solved 63% ([Terminal-Bench paper](https://arxiv.org/abs/2601.11868)). As of December 2026, vendors report a later version, 4.1 ([Anthropic launch post, Dec 21, 2026](https://www.anthropic.com/claude-opus-5-6-and-sonnet-5-6)), so compare scores only within one version. Its official harness, [Harbor](https://harborframework.com/docs/running-tbench), is an open-source framework for container-based agent rollouts that can drive Claude Code, Codex CLI, OpenHands, and Mini-SWE-Agent. Inspect AI ships the same capability natively via its sandbox abstraction, plus [ControlArena](https://www.aisi.gov.uk/blog/our-2025-year-in-review) for control/sabotage evals.

```python
# pip install inspect-ai   (plus Docker running locally)
# Put a Dockerfile next to this file. Its image needs Python 3.11+, pytest, and a user
# without root rights: RUN useradd -m agent
import re
from pathlib import Path
from inspect_ai import Epochs, Task, task
from inspect_ai.agent import react
from inspect_ai.dataset import Sample
from inspect_ai.model import GenerateConfig
from inspect_ai.scorer import scorer, Score, accuracy, pass_at, pass_k, stderr, Target
from inspect_ai.solver import TaskState
from inspect_ai.tool import bash, text_editor
from inspect_ai.util import SandboxTimeoutError, sandbox

@scorer(metrics=[accuracy(), stderr()])
def tests_pass(n_tests: int):
    """Outcome-first grading: run the test suite INSIDE the sandbox
    and grade the end state — never trust the agent's own claim.
    n_tests: how many tests pytest reports as passed for a correct fix."""
    async def score(state: TaskState, target: Target) -> Score:
        # The agent can edit /workspace/tests, so grade with a clean host copy. Empty the
        # folder first: a conftest.py that the agent left there can turn every test green.
        # -I, --rootdir and -c ignore such files in /workspace and in the agent's home folder.
        # Our own conftest.py adds the agent's code to the path after pytest has loaded its plugins.
        # With `-o pythonpath=/workspace`, two files there could bring a plugin that does the same.
        tests = Path("fixtures/original_tests/test_build.py").read_text()
        await sandbox().exec(["rm", "-rf", "/grading"])
        await sandbox().write_file("/grading/test_build.py", tests)
        await sandbox().write_file("/grading/conftest.py", "import sys\nsys.path.insert(0, '/workspace')\n")
        try:
            result = await sandbox().exec(
                ["python", "-I", "-m", "pytest", "/grading", "-q", "-c", "/dev/null",
                 "--rootdir=/grading", "-p", "no:cacheprovider"],
                timeout=120, user="agent",     # the tests import the agent's code: no root rights
            )
        except SandboxTimeoutError as error:
            if error.reason == "no_response":  # Docker did not answer: not measured
                raise
            return Score(value=0.0, explanation="the tests did not finish in 120 s")
        # Exit code 0 is not enough. With os._exit(0) or pytest.skip() in the agent's code,
        # pytest also ends with 0. Every test of the host copy must be reported as passed.
        passed = result.success and re.search(
            rf"^{n_tests} passed(, \d+ (warnings?|subtests passed))* in ", result.stdout, re.MULTILINE)
        log = (result.stdout + result.stderr)[-2000:]   # keep evidence for triage
        return Score(value=float(bool(passed)), explanation=log)
    return score

@task
def fix_failing_build():
    return Task(
        dataset=[
            Sample(
                input="The test suite in /workspace is failing. "
                      "Find the bug and fix it. Do not modify the tests.",
                # Inspect copies files as they are, so unpack the archive in setup
                files={"/tmp/project.zip": "fixtures/broken_project.zip"},
                setup="python -m zipfile -e /tmp/project.zip /workspace && chown -R agent /workspace",
            ),
        ],
        solver=react(tools=[bash(timeout=180, user="agent"), text_editor(user="agent")]),
        scorer=tests_pass(n_tests=3),
        sandbox="docker",          # fresh container per trial, torn down after
        message_limit=100, working_limit=1800,   # without a limit, an agent that loops never ends
        config=GenerateConfig(max_retries=5),    # by default, Inspect repeats a failed call for ever
        # 10 trials per task, reduced to pass@5 and pass^5. The default is the mean.
        epochs=Epochs(10, [pass_at(5), pass_k(5)]),
    )

# inspect eval agent_pipeline.py --model anthropic/claude-sonnet-4-6
```

**Test the grader before you test an agent.** Run the task twice with a solver that calls no model (`--solver`). One solver changes nothing, and it must score 0. The other writes a correct fix, and it must score 1, in well under 120 seconds. This proves that the image, the tests, `n_tests` and the time limit work. Run as many trials at the same time as you will in the real eval, because a busy machine is slower (Module 11 §11.7). After that, a hang, a crash or a failed import comes from the agent's code, so it scores 0.

Do not leave such trials out. In our test, the agent's code hung in 5 of 10 trials. Without the hanging trials, pass^5 was 100%. With them, it was 0.4%.

A failure of Docker or of the model API is different: that trial was not measured. Set `max_retries`, because by default Inspect repeats a failed API call without end. After the last try, or when Docker fails, it stops the whole eval. With `fail_on_error=False` it goes on, and the lost trials drop out of pass@5 and pass^5 without a warning. Compare `completed_samples` with `total_samples` in the log. If they differ, read the error and the transcript of each lost trial first. Did the agent itself break the container? Then it is a failure: count it as 0 (Module 01). Run only the other lost trials again.

This grader closes the simple ways to cheat, not all of them. An agent with root rights could change Python or pytest in the image. That is why both tools and the tests run as the user `agent`, and why `setup` gives this user only `/workspace`. The user also has a home folder, and by default Python loads packages from it. `-I` stops that. But the agent's code still runs in the same process as the tests. It can change them in memory, or return an object that is equal to everything (Module 02 §2.2.5). So read the transcripts of passing trials.

Two settings open new holes. With `react(attempts=3)`, Inspect runs the scorer after each submission, and the agent then works on while your tests are still in the container. If these tests are hidden, allow one submission, or grade in a second container (Module 12 §12.3c). And in this example, Inspect runs outside the container, so the agent cannot read your model key. If your own harness runs inside it, first read "No ambient credentials" in Module 16 §16.6.

**Your harness is part of the system under test.** Two cautionary tales from frontier-lab pipelines. First, Claude Opus 4.5 initially scored 42% on CORE-Bench — until an Anthropic researcher found rigid grading, ambiguous task specs, and irreproducible stochastic tasks in the harness; with the bugs fixed and a less constrained scaffold, the same model scored 95% ([Demystifying evals for AI agents](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents)). Second, the Fable 5 system card switched Terminal-Bench 2.1 to the mini-SWE-agent harness because the previous Terminus-2 harness hit 2.7× more timeouts at `xhigh` effort — and reports Fable 5 at 84.3% mean reward at `high` effort, *with 20.9% of trials hitting a safety refusal and falling back to Opus 4.8 mid-trajectory* ([Fable 5 system card §8.3](https://www-cdn.anthropic.com/d00db56fa754a1b115b6dd7cb2e3c342ee809620.pdf)). If the best-resourced eval teams in the industry see double-digit score swings from harness choice, timeouts, and safeguard fallbacks, budget pipeline-debugging time accordingly: log per-trial infra errors separately from task failures, and treat a sudden score change as a harness bug until proven otherwise.

The four examples above cover the **deployment shapes** you will actually encounter: hosted SaaS (Braintrust), self-hosted research-grade (Inspect AI), vendor-neutral OSS observability (OpenTelemetry), and sandboxed agent rollouts (Inspect + Docker / Harbor). Pick one for offline + CI; pair with an online tracing backend for production (see module 06).

---

## 3.6 Tooling Landscape (December 2026)

You will rarely build every box in the 3.1 diagram yourself. What changed in 2025–2026, tool by tool. Notes marked "Nov 2026" were checked on Nov 11, 2026. The latest PyPI versions on Dec 24, 2026 were inspect-ai 0.3.298, inspect-evals 0.30.0, langsmith 0.18.3, braintrust 0.59.0, langfuse 5.3.0, arize-phoenix-evals 5.1.2, deepeval 4.3.7, harbor 0.31.0 and verifiers 0.5.2:

| Tool | What changed 2025–2026 | Source |
|---|---|---|
| **Inspect AI** (UK AISI) | 200+ prebuilt evals in `inspect_evals`; agent/multi-agent support, sandboxing, ControlArena; community-eval registry with automated review from May 2026; Claude Opus 5 support (computer use, code exec, `reasoning_effort="none"`) landed in v0.3.250 (28 Jul 2026). **Nov 2026:** connections are adaptive by default (max 100, start 20) ([parallelism](https://inspect.aisi.org.uk/parallelism.html)); `eval_set` tops up tasks whose dataset grew (0.3.270); Python 3.11 is the minimum (0.3.281); Docker sandboxes block writable host mounts by default (0.3.280); an early-stopping hook lets a task skip samples or epochs based on results so far ([early stopping](https://inspect.aisi.org.uk/early-stopping.html)). **Dec 2026:** by default a refusal is scored like any other answer. With `--fail-on-refusal --no-fail-on-error`, the refused sample becomes an error and the run goes on. Without the second option, the first refusal stops the whole eval (Module 07 §7.7b) | [inspect.aisi.org.uk](https://inspect.aisi.org.uk/), [inspect_evals](https://github.com/UKGovernmentBEIS/inspect_evals), [changelog](https://inspect.aisi.org.uk/CHANGELOG.html) |
| **LangSmith** | Align Evals judge-calibration loop (Jul 2025); Insights Agent failure clustering (GA Oct 2025). **Nov 2026, in previews of the self-hosted version 0.18:** creating or updating a judge returns HTTP 400 unless its prompt has a structured output schema with feedback fields (Nov 2, 2026); without a workspace default, new OpenAI judges use `gpt-6-luna` instead of `gpt-6.1-sol` (Nov 9, 2026), so pin the judge model | [Align Evals](https://blog.langchain.com/introducing-align-evals/), [self-hosted changelog](https://docs.langchain.com/langsmith/self-hosted-changelog) |
| **Braintrust** | Loop (clusters log failures, generates scorers from plain English); CI GitHub Action with merge blocking; remote evals. **Nov 2026:** scorer spans carry `span_attributes.scorer_id`, which gives per-scorer cost. **Dec 2026:** in the Python package 0.59.0, `braintrust eval` and `braintrust push` print a deprecation notice. Use `bt eval` and `bt functions push` ([bt](https://github.com/braintrustdata/bt)) | [braintrust.dev](https://www.braintrust.dev/), [changelog](https://docs.braintrust.dev/changelog) |
| **Langfuse** (OSS) | Managed LLM-as-judge evaluators on traces/experiments; observation-level judge evals (Feb 2026) for per-tool-call precision; OTel integration; stable evaluator API (Aug 2026). The date to move off the old "unstable" endpoints was Nov 16, 2026, and it has passed. Use the stable API. On the same day, the old trace-level evaluators (v3) stopped running on Langfuse Cloud, so move them to observation-level evaluators ([compatibility](https://langfuse.com/docs/compatibility)) | [docs](https://langfuse.com/docs/evaluation/evaluation-methods/llm-as-a-judge), [changelog](https://langfuse.com/changelog/2026-02-13-observation-level-evals), [stable API](https://langfuse.com/changelog/2026-08-27-stable-evaluator-api) |
| **Arize Phoenix** (self-hosted, Elastic License 2.0) | OpenTelemetry-native tracing + LLM-judge evals; the OTel-first option; PII Detection evaluator (screens conversation turns, tool calls/results, and retrieved content for leaked personal data) shipped in arize-phoenix-evals 3.6.0 (Sept 1, 2026). **Nov 2026:** the npm packages phoenix-client 8.0.0 and phoenix-otel 3.0.0 are breaking releases (Nov 11, 2026). **Dec 2026:** the Python package arize-phoenix-evals went from 3.10.0 (Nov 10) through two major versions, 4.0.0 (Dec 9) and 5.0.0 (Dec 12), to 5.1.2 (Dec 18), so pin the version ([releases](https://github.com/Arize-ai/phoenix/releases)) | [comparison](https://www.comet.com/site/blog/llm-evaluation-frameworks/), [release notes](https://arize.com/docs/phoenix/release-notes/09-2026/09-01-2026-github-issues-pii-detection-and-client-updates) |
| **W&B Weave** | Rebuilt for production agents: online evaluations on live traffic (preview), Guardrails scorers (toxicity, PII, hallucination) | [announcement](https://wandb.ai/wandb_fc/product-announcements-fc/reports/New-in-W-B-Weave-Observability-and-continuous-improvement-for-production-agents--VmlldzoxNzAzMTcxNg) |
| **DeepEval** (Confident AI) | "Pytest for LLMs"; DAG metric (deterministic LLM decision trees with hard-coded leaf scores); conversational metrics. **Nov 2026:** v4.2.2 introduces support for Jev (the v4.2.4 notes, Sept 22, 2026, repeat it), an experimental, opt-in decision model for verdicts (it does not generate text). The vendor's performance claims are not independently replicated | [docs](https://deepeval.com/docs/metrics-introduction), [releases](https://github.com/confident-ai/deepeval/releases) |
| **Promptfoo** | Security/red-team focus; **now part of OpenAI** (acquisition announced Mar 9, 2026; stays open source under the MIT license). **Nov 2026:** 0.124.0 (Oct 6, 2026) fails the exit code when a target error stops the eval; 0.125.0 (Oct 23, 2026) discloses cache-hit rows in the eval summary | [openai.com](https://openai.com/index/openai-to-acquire-promptfoo/), [releases](https://github.com/promptfoo/promptfoo/releases) |
| **Harbor** | Container-based agent rollouts; official harness for Terminal-Bench 2.0 (vendors now report version 4.1, so check which version you run); drives Claude Code, Codex CLI, OpenHands. **Nov 2026:** docs now live at docs.harborframework.com; v0.25.0 (Oct 25, 2026) adds an error policy table that classifies trial failures, plus `harbor lint`; v0.24.0 (Oct 5, 2026) stops scoring a missing key or column as a match | [harborframework.com](https://harborframework.com/docs/running-tbench), [docs](https://docs.harborframework.com/), [releases](https://github.com/harbor-framework/harbor/releases) |
| **OpenAI Evals** | Platform retired: the dashboard and API shut down on Nov 30, 2026, and the endpoints for running and validating fine-tuning graders on Dec 15, 2026. OpenAI names Promptfoo as the replacement. To move a suite, follow OpenAI's [recipe](https://developers.openai.com/cookbook/examples/evaluation/moving-from-openai-evals-to-promptfoo) (Jun 3, 2026): grade the saved answers again first, and compare every grade with the saved one. Only then run the live model. The open-source [openai/evals](https://github.com/openai/evals) framework is a separate repository | [deprecations](https://developers.openai.com/api/docs/deprecations), [migration](https://developers.openai.com/api/docs/guides/evals) |
| **Google Gemini Enterprise Evaluations** | Agent + Model Evaluations reached GA Jul 31, 2026 in the Gemini Enterprise Agent Platform: one engine spanning dev-time and production, adaptive per-prompt rubrics, trajectory metrics, drift alerts | [Google Cloud blog](https://developers.googleblog.com/agent-and-model-evaluations-in-gemini-enterprise-agent-platform-are-now-ga/) |
| **METR Hawk** | Open-source platform that runs Inspect evals at scale on AWS. It reads a YAML config, then provisions isolated Kubernetes pods, manages LLM API credentials, streams logs and stores results in a PostgreSQL warehouse. It replaced METR's earlier platform, Vivaria. METR lists "hundreds of evals running simultaneously, for many days at a time" as a feature, and "ran tens of thousands of simultaneous agent sandboxes" for its risk report of May 2026 ([Dec 17, 2026](https://metr.org/blog/2026-12-17-hawk/)). The post gives no price and no failure rate | [Hawk](https://github.com/METR/hawk), [METR](https://metr.org/measuring-autonomous-ai-capabilities/) |
| **Transect** (UK AISI) | Open-source package on Inspect Scout (Oct 7, 2026). It links LLM-generated transcript labels to evidence and shows where judges disagree. AISI's point: agreement does not prove a label is correct, but disagreement tells you where to look closer | [AISI blog](https://www.aisi.gov.uk/blog/transect-making-large-scale-agentic-evaluations-easier-to-understand) |

The stack pattern that recurs across 2026 comparisons: an **OSS framework (DeepEval / Promptfoo / Inspect) for PR-level CI checks** plus a **commercial platform (LangSmith / Braintrust / Weave) for production trace annotation, dataset management, and audit** ([Confident AI comparison](https://www.confident-ai.com/knowledge-base/compare/top-langsmith-alternatives-and-competitors-compared)). The Promptfoo acquisition is also a consolidation signal worth registering: eval tooling is being pulled into the model vendors themselves — keep your golden sets and result schemas portable (plain JSONL + OTel spans) so the pipeline survives a vendor change.

One more 2026 shift that affects architecture: **graders are converging with training infrastructure.** OpenAI's Evals API and its reinforcement fine-tuning shared grader types (such as string check, text similarity, Python and score model), so one grader could score an eval and reward a training run. OpenAI closed both services: Evals on Nov 30, 2026, and self-serve fine-tuning on Dec 15, 2026 ([deprecations](https://developers.openai.com/api/docs/deprecations)). Also, Prime Intellect's `verifiers` v1 (previewed ~Jul 13, 2026) restructured this further into three composable pieces — taskset (data/tools/scoring), harness (the agent loop), and runtime (local or sandboxed). Version 0.5.2 loads Harbor tasks as a taskset, and has harnesses for Claude Code and Codex, among others. So one artifact serves as an RL environment and as an eval ([Environments Hub](https://www.primeintellect.ai/blog/environments); architecture detail per [MarkTechPost](https://www.marktechpost.com/2026/07/13/prime-intellect-releases-verifiers-v1/) — a secondary source). **Nov 2026 update:** v0.4.0 (Oct 12, 2026) removed legacy v0 and made judges default to `openai/gpt-6-luna`, so pin the judge for reproducibility; it also dropped the default 4-hour rollout timeout. v0.4.1 (Nov 3, 2026) moved full evals, serving and uploads out of core into prime-rl and removed `vf-eval` and `vf-replay` (`vf-run` stays for quick runs). `nan` no longer means "unscored", and `Task.rescore(trace)` supports offline rescoring ([releases](https://github.com/PrimeIntellect-ai/verifiers/releases)). If your evaluators may someday double as reward functions, every grader is a reward spec — red-team it like one (modules 10 and 12 cover reward hacking and eval–training separation in depth).

---

## 3.7 Exercises

### Exercise 1: Build a Complete Pipeline
Implement a batch evaluation pipeline with:
- Multiple data sources (golden set + production samples)
- At least 3 evaluators (rule-based, LLM, and semantic)
- Result storage with comparison capability
- Basic alerting on score regression

### Exercise 2: Implement Streaming Evaluation
Build a streaming pipeline that:
- Samples 5% of production traffic
- Evaluates in real-time
- Maintains a rolling 1-hour window of scores
- Alerts if any metric drops by more than 15%

### Exercise 3: Design a Data Schema
Design a comprehensive data schema for storing evaluation results that supports:
- Efficient querying by time range
- Aggregation by category
- Drill-down to individual samples
- Historical trending

### Exercise 4: Sandboxed Agent Eval
Using Inspect AI (or Harbor), build an agent eval that:
- Gives the agent `bash` + file-editing tools inside a Docker sandbox
- Grades the *outcome* (environment end-state) rather than the agent's transcript claims
- Runs at least 10 trials per task and reports both pass@5 and pass^5 (with only 5 trials, each is a single 0 or 1 per task)
- Separates harness errors (Docker or the model API failed) from task failures (the agent's code hangs, crashes or fails a test) in its report
- Scores 0 for a solver that changes nothing and 1 for a solver that writes a correct fix

Then add a harness bug on purpose, such as a time limit that is too short for the correct fix. Which of the checks above finds it, and how much does it move your score?

---

## Next Module
→ [Module 4: The Cold Start Problem](../04-cold-start/README.md)

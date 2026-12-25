"""Regression checks for copyable examples used across the course.

Each test extracts the named function or class from its Markdown source so the
README remains the source of truth.
"""

from __future__ import annotations

import ast
import asyncio
from collections import Counter, defaultdict
from contextlib import closing, redirect_stdout
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from enum import Enum
from functools import cache
from importlib.util import find_spec
import io
from itertools import combinations, product
import json
import math
from math import ceil, comb, exp, isfinite, log, prod, sqrt
from pathlib import Path
import random
import re
import sqlite3
from statistics import NormalDist, fmean, stdev
import sys
from types import SimpleNamespace
from typing import Dict, List, Optional
import unittest
from unittest import mock


ROOT = Path(__file__).parent


def load_symbols(readme: Path, *names: str, namespace: dict | None = None):
    """Compile named top-level definitions from one Python fence."""
    blocks = []
    lines = readme.read_text(encoding="utf-8").splitlines()
    i = 0
    while i < len(lines):
        start = re.match(r"^\s*(>?\s*)```python\s*$", lines[i])
        if not start:
            i += 1
            continue
        quoted = ">" in start.group(1)
        i += 1
        body = []
        while i < len(lines) and not re.match(r"^\s*>?\s*```\s*$", lines[i]):
            line = lines[i]
            if quoted:
                line = re.sub(r"^(\s*)>\s?", r"\1", line, count=1)
            body.append(line)
            i += 1
        blocks.append("\n".join(body))
        i += 1

    for block in blocks:
        try:
            tree = ast.parse(block)
        except SyntaxError:
            # Markdown blockquotes retain their leading `>` in the capture.
            continue
        selected = [
            node
            for node in tree.body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
            and node.name in names
        ]
        if len(selected) == len(names):
            scope = {
                "Dict": Dict,
                "List": List,
                "Optional": Optional,
                "comb": comb,
                "dataclass": dataclass,
                "datetime": datetime,
                "defaultdict": defaultdict,
                "json": json,
                "random": random,
                "timedelta": timedelta,
            }
            if namespace:
                scope.update(namespace)
            module = ast.Module(body=selected, type_ignores=[])
            exec(compile(module, readme, "exec"), scope)
            return tuple(scope[name] for name in names)
    raise AssertionError(f"Could not find {names!r} together in {readme}")


class ReliabilityExampleTests(unittest.TestCase):
    README = ROOT / "01-fundamentals" / "README.md"

    def test_reliability_report_rejects_empty_input_and_nonpositive_k(self):
        (report,) = load_symbols(self.README, "reliability_report")

        with self.assertRaisesRegex(ValueError, "trial_results"):
            report([], k=1)
        with self.assertRaisesRegex(ValueError, "positive"):
            report([{"task_id": "t", "success": True}], k=0)


class TemplateGeneratorExampleTests(unittest.TestCase):
    README = ROOT / "04-cold-start" / "README.md"

    def test_correlated_slot_rows_do_not_create_impossible_answers(self):
        (generator_class,) = load_symbols(
            self.README,
            "TemplateBasedGenerator",
            namespace={"Template": __import__("string").Template},
        )
        generator = generator_class()
        generator.add_template(
            name="price",
            input_template="$product costs what?",
            output_template="$product costs $price.",
            rows=[
                {"product": "phone", "price": "$999"},
                {"product": "tablet", "price": "$599"},
            ],
        )

        cases = generator.generate("price", 25)

        valid = {("phone", "$999"), ("tablet", "$599")}
        self.assertTrue(
            all((c["slot_values"]["product"], c["slot_values"]["price"]) in valid for c in cases)
        )

    def test_bootstrap_labeler_reports_observed_agreement_not_confidence(self):
        (labeler_class,) = load_symbols(ROOT / "04-cold-start" / "README.md", "BootstrapLabeler")
        labeler = labeler_class.__new__(labeler_class)
        labeler.num_runs = 3
        labeler.consistency_threshold = 0.8
        verdicts = iter(["PASS", "FAIL", "PASS"])
        labeler._get_label = lambda sample, criteria: {
            "verdict": next(verdicts),
            "evidence": "observed output",
            "issues": [],
        }

        row = labeler.label_batch(
            [{"input": "q", "output": "a"}], "states the policy window"
        )[0]["bootstrap_label"]

        self.assertEqual(row["agreement_rate"], 2 / 3)
        self.assertTrue(row["needs_human_review"])
        self.assertNotIn("repeat_consistency", row)
        self.assertNotIn("confidence", row)


class FeedbackAnalyticsExampleTests(unittest.TestCase):
    README = ROOT / "06-feedback-loops" / "README.md"

    def test_thumbs_are_counted_once_and_consistently(self):
        class FeedbackType(Enum):
            THUMBS_UP = "thumbs_up"
            THUMBS_DOWN = "thumbs_down"
            RATING = "rating"

        (analytics_class,) = load_symbols(
            self.README,
            "FeedbackAnalytics",
            namespace={"FeedbackType": FeedbackType},
        )
        now = datetime.now()
        feedback = [
            SimpleNamespace(
                feedback_type=FeedbackType.THUMBS_UP,
                rating=1.0,
                correction=None,
                category=None,
                timestamp=now,
                comment=None,
                input_text="good",
            ),
            SimpleNamespace(
                feedback_type=FeedbackType.THUMBS_DOWN,
                rating=0.0,
                correction=None,
                category=None,
                timestamp=now,
                comment="bad",
                input_text="bad",
            ),
        ]
        store = SimpleNamespace(get_range=lambda start, end: feedback)

        summary = analytics_class(store).get_summary(now - timedelta(days=1), now)
        daily = next(iter(summary["daily_trend"].values()))

        self.assertEqual(summary["totals"]["positive"], 1)
        self.assertEqual(summary["totals"]["negative"], 1)
        self.assertEqual(summary["totals"]["neutral"], 0)
        self.assertEqual(daily, {"positive": 1, "negative": 1, "total": 2})


class FeedbackPipelineExampleTests(unittest.TestCase):
    README = ROOT / "06-feedback-loops" / "README.md"

    def setUp(self):
        class FeedbackType(Enum):
            THUMBS_UP, THUMBS_DOWN, RATING = "thumbs_up", "thumbs_down", "rating"
            FLAG, CORRECTION, REGENERATE = "flag", "correction", "regenerate"

        class FeedbackCategory(Enum):
            HARMFUL_CONTENT = "harmful_content"

        self.Type, self.Category = FeedbackType, FeedbackCategory
        (self.Priority, _, self.Processor, self.Classifier, self.Router) = load_symbols(
            self.README, "FeedbackPriority", "ProcessedFeedback", "FeedbackProcessor",
            "FeedbackClassifier", "FeedbackRouter",
            namespace={
                "Enum": Enum, "asyncio": asyncio, "ExplicitFeedback": object,
                "FeedbackType": FeedbackType, "FeedbackCategory": FeedbackCategory,
                "SpamDetector": lambda: SimpleNamespace(is_spam=lambda feedback: False),
            })
        self.prompts, self.schemas = [], []

    def report(self, feedback_type, **fields):
        return SimpleNamespace(**{
            "id": "1", "feedback_type": feedback_type, "rating": None, "category": None,
            "comment": None, "correction": None, "input_text": "q", "output_text": "a", **fields})

    def classifier(self, content, finish_reason="stop"):
        async def create(**kwargs):
            self.prompts.append(kwargs["messages"][0]["content"])
            self.schemas.append(kwargs["response_format"]["json_schema"]["schema"])
            message = SimpleNamespace(content=content)
            return SimpleNamespace(
                choices=[SimpleNamespace(finish_reason=finish_reason, message=message)])
        chat = SimpleNamespace(completions=SimpleNamespace(create=create))
        return self.Classifier(SimpleNamespace(chat=chat))

    def run_batch(self, reports, classifier, enrich=None):
        """Return the batch result and the priorities that reached a handler."""
        handled, reviewed = [], []

        class Handler:
            async def handle(self, processed):
                handled.append(processed.priority.name)

        async def no_context(feedback):
            return {}

        async def review(processed):
            reviewed.append(processed.raw_feedback.id)

        router = self.Router()
        for priority in self.Priority:
            router.register_handler(priority, Handler())
        router._flag_for_human_review = router._queue_prompt_review = review
        processor = self.Processor(
            classifier, SimpleNamespace(enrich=enrich or no_context),
            SimpleNamespace(add=lambda processed: None), router)
        self.reviewed = reviewed
        return asyncio.run(processor.process_batch(reports)), handled

    def test_harmful_report_reaches_its_handler_when_the_classifier_fails(self):
        reports = [self.report(self.Type.FLAG, category=self.Category.HARMFUL_CONTENT),
                   self.report(self.Type.THUMBS_DOWN, comment="wrong price")]
        for content, reason in ((None, "stop"), ('{"analysis": "cut', "length")):
            result, handled = self.run_batch(reports, self.classifier(content, reason))
            self.assertEqual(handled, ["CRITICAL", "HIGH"])
            self.assertEqual(len(self.reviewed), 2)
            self.assertEqual(result["failed"], [])
            for processed in result["processed"]:
                self.assertEqual(processed.categories, ["unclassified"])
                self.assertIn("processing_error", processed.enrichments)

    def test_harmful_report_reaches_its_handler_when_the_user_store_is_down(self):
        async def broken(feedback):
            raise ConnectionError("user store")

        report = self.report(self.Type.FLAG, category=self.Category.HARMFUL_CONTENT)
        _, handled = self.run_batch([report], self.classifier("{}"), enrich=broken)
        self.assertEqual(handled, ["CRITICAL"])

    def test_classifier_sees_whether_the_user_was_unhappy(self):
        reply = json.dumps({"analysis": "", "categories": [], "failure_modes": [],
                            "suggested_actions": []})
        self.run_batch([self.report(self.Type.THUMBS_UP), self.report(self.Type.THUMBS_DOWN)],
                       self.classifier(reply))
        self.assertIn("<feedback_type>thumbs_up<", self.prompts[0])
        self.assertIn("<feedback_type>thumbs_down<", self.prompts[1])

    def test_classifier_can_only_return_the_labels_that_the_priority_rule_knows(self):
        self.run_batch([self.report(self.Type.THUMBS_DOWN)], self.classifier(None))
        schema = self.schemas[0]
        self.assertEqual(sorted(schema["required"]), sorted(schema["properties"]))
        self.assertIn("safety", schema["properties"]["categories"]["items"]["enum"])
        self.assertIn("harmful", schema["properties"]["failure_modes"]["items"]["enum"])


class ActiveLearningExampleTests(unittest.TestCase):
    @unittest.skipIf(find_spec("numpy") is None, "needs numpy")
    def test_copies_of_one_uncertain_input_are_picked_once(self):
        import numpy as np

        (selector_class,) = load_symbols(
            ROOT / "06-feedback-loops" / "README.md", "ActiveLearningSelector",
            namespace={"np": np, "SentenceTransformer": lambda name: None})
        selector = selector_class()
        # 30 nearly equal inputs with the highest uncertainty, then 10 different ones
        # with falling uncertainty. The embedding is one axis for each distinct input.
        vectors = {f"copy {i}": [1, 0.001 * i] + [0] * 10 for i in range(30)}
        vectors |= {f"other {i}": [0, 0] + [float(i == j) for j in range(10)] for i in range(10)}
        uncertainty = {name: 1.0 if "copy" in name else 0.9 - 0.05 * int(name[6:])
                       for name in vectors}
        selector.embedder = SimpleNamespace(
            encode=lambda texts: np.array([vectors[text] for text in texts], dtype=float))
        selector.labeled_embeddings = [[0.0] * 12]  # all inputs are equally new
        selector._compute_uncertainty = lambda sample: uncertainty[sample["input"]]
        pool = [{"input": name} for name in vectors]

        picked = [sample["input"] for sample in selector.select_samples(pool, 5)]
        self.assertEqual(sum("copy" in name for name in picked), 1)
        self.assertEqual({name for name in picked if "other" in name},
                         {f"other {i}" for i in range(4)})
        # Only 11 distinct inputs exist, so a request for 20 returns 11.
        self.assertEqual(len(selector.select_samples(pool, 20)), 11)


class FeedbackVolumeExampleTests(unittest.TestCase):
    def status(self, now, before):
        """detect_regressions for two windows, each given as (thumbs up, thumbs down)."""
        class FeedbackType(Enum):
            THUMBS_UP, THUMBS_DOWN = "thumbs_up", "thumbs_down"

        (analytics_class,) = load_symbols(
            ROOT / "06-feedback-loops" / "README.md", "FeedbackAnalytics",
            namespace={"FeedbackType": FeedbackType})

        def rows(up, down):
            return [SimpleNamespace(feedback_type=kind, rating=None, correction=None,
                                    category=None, timestamp=datetime.now())
                    for kind in [FeedbackType.THUMBS_UP] * up + [FeedbackType.THUMBS_DOWN] * down]
        windows = iter([rows(*now), rows(*before)])
        report = analytics_class(
            SimpleNamespace(get_range=lambda a, b: next(windows))).detect_regressions()
        return report["status"], [signal["metric"] for signal in report["signals"]]

    def test_a_wave_of_complaints_is_reported_with_its_rates(self):
        self.assertEqual(self.status((240, 400), (240, 60)),
                         ("triage", ["volume", "positive_rate", "negative_rate"]))
        # The week before had too few rows to compare rates, but the jump is visible.
        self.assertEqual(self.status((40, 400), (80, 20)), ("triage", ["volume"]))

    def test_a_collector_that_stopped_is_reported(self):
        self.assertEqual(self.status((0, 0), (800, 200)), ("triage", ["volume"]))

    def test_normal_changes_in_volume_are_not_reported(self):
        self.assertEqual(self.status((800, 200), (800, 200)), ("no signal", []))
        self.assertEqual(self.status((800, 200), (400, 100)), ("no signal", []))
        self.assertEqual(self.status((60, 20), (20, 5)), ("unmeasured", []))


class ComparisonVoteExampleTests(unittest.TestCase):
    def setUp(self):
        (collector_class,) = load_symbols(
            ROOT / "06-feedback-loops" / "README.md", "ABTestFeedbackCollector",
            namespace={"ComparativeFeedback": SimpleNamespace, "random": random})
        self.rows, self.winners = [], []
        store = SimpleNamespace(save=self.rows.append, get_by_experiment=lambda name: self.rows)
        tracker = SimpleNamespace(
            record_preference=lambda **kwargs: self.winners.append(kwargs["winner_variant"]))
        self.collector = collector_class(store, tracker)
        self.collector._generate_id = lambda: "id"

    def vote(self, first, second, selection):
        options = [{"id": "a", **first}, {"id": "b", **second}]
        return self.collector.record_comparison("e", "r", "u", "q", options, selection)

    def test_two_prompts_on_one_model_need_two_names(self):
        with self.assertRaisesRegex(ValueError, "variant"):
            self.vote({"model": "m"}, {"model": "m"}, {"selected": "a"})
        with self.assertRaisesRegex(ValueError, "variant"):
            self.vote({"text": "x"}, {"text": "y"}, {"selected": "a"})
        self.assertEqual(self.rows, [])
        self.vote({"model": "m", "variant": "old"}, {"model": "m", "variant": "new"},
                  {"selected": "b"})
        self.assertEqual(self.winners, ["new"])

    def test_a_tie_needs_no_selection(self):
        old, new = {"variant": "old"}, {"variant": "new"}
        self.vote(old, new, {"tie": True})
        self.vote(old, new, {"selected": "a"})
        stats = self.collector.compute_win_rates("e")
        self.assertEqual(self.winners, ["old"])
        self.assertEqual({name: (s["wins"], s["total"], s["ties"]) for name, s in stats.items()},
                         {"old": (1, 1, 1), "new": (0, 1, 1)})


class ReplayExampleTests(unittest.TestCase):
    README = ROOT / "06-feedback-loops" / "README.md"

    def setUp(self):
        release_gate, worst_case = load_symbols(
            ROOT / "07-cicd-integration" / "README.md",
            "release_gate",
            "worst_case",
            namespace={"ceil": ceil, "sqrt": sqrt},
        )
        self.RecordedTools, self.decide = load_symbols(
            self.README,
            "RecordedTools",
            "replay_decision",
            namespace={"release_gate": release_gate, "worst_case": worst_case},
        )

    def test_recording_answers_only_calls_production_made(self):
        tools = self.RecordedTools(
            [
                ("status", {"job": 7, "env": "prod"}, "failed"),
                ("restart", {"job": 7}, "ok"),
                ("status", {"env": "prod", "job": 7}, "running"),
            ]
        )
        self.assertEqual(tools.call("status", {"env": "prod", "job": 7}), "failed")
        self.assertEqual(tools.call("status", {"job": 7, "env": "prod"}), "running")
        self.assertEqual(tools.call("status", {"job": 7, "env": "prod"}), "running")
        with self.assertRaises(LookupError):
            tools.call("status", {"job": 8, "env": "prod"})
        self.assertEqual(tools.unknown, [("status", {"job": 8, "env": "prod"})])

    @staticmethod
    def _cases(live_fails, old_fails, new_fails, n=1000, missing=0):
        """The first cases fail in each arm; the last `missing` have no new result."""
        return {
            i: {
                "live": int(i >= live_fails),
                "old": int(i >= old_fails),
                "new": None if i >= n - missing else int(i >= new_fails),
            }
            for i in range(n)
        }

    def test_the_old_version_must_score_the_same_as_it_did_live(self):
        self.assertEqual(self.decide(self._cases(150, 150, 150), 0.05), "PASS")
        # A leaked answer lifts the old version from 85% live to 95% in replay.
        self.assertEqual(self.decide(self._cases(150, 50, 50), 0.05), "NOT FAITHFUL")
        # Missing data does the opposite.
        self.assertEqual(self.decide(self._cases(150, 250, 250), 0.05), "NOT FAITHFUL")
        # Too few cases to show that the replay is faithful, or that it is not.
        self.assertEqual(self.decide(self._cases(8, 8, 8, n=50), 0.05), "FAITHFULNESS UNKNOWN")

    def test_real_drops_block_and_gaps_are_unmeasured(self):
        self.assertEqual(self.decide(self._cases(150, 150, 260), 0.05), "BLOCK")
        self.assertEqual(self.decide(self._cases(150, 150, 150, missing=60), 0.05), "UNMEASURED")
        # 4% missing is above the coverage floor, but the gap could hide a drop of 4 points.
        self.assertEqual(self.decide(self._cases(150, 150, 150, missing=40), 0.05), "UNMEASURED")
        self.assertEqual(self.decide(self._cases(150, 150, 150, missing=5), 0.05), "PASS")
        self.assertEqual(self.decide({}, 0.05), "UNMEASURED")


class DataAgentExampleTests(unittest.TestCase):
    README = ROOT / "08-case-studies" / "README.md"

    def _sql(self):
        return load_symbols(
            self.README,
            "same_rows",
            "run_query",
            "grade_sql",
            "missed_mistakes",
            namespace={"sqlite3": sqlite3, "Counter": Counter, "closing": closing,
                       "Decimal": Decimal, "isfinite": isfinite},
        )

    def _example(self):
        """Run the published example fence, with the published grader in scope."""
        _, _, grade_sql, missed_mistakes = self._sql()
        fences = re.findall(r"```python\n(.*?)```", self.README.read_text(encoding="utf-8"), re.S)
        (source,) = [f for f in fences if f.lstrip().startswith("GOLD = ")]
        printed = []
        scope = {"missed_mistakes": missed_mistakes, "print": printed.append}
        exec(compile(source, "case-study-12", "exec"), scope)  # noqa: S102 - our own text
        return scope, printed, grade_sql

    def test_simple_fixture_misses_every_planted_mistake(self):
        scope, printed, _ = self._example()
        self.assertEqual(printed[0], ["fan-out", "inner join", "missing COALESCE"])
        self.assertEqual(printed[1], [])
        self.assertEqual(set(scope["FIXTURES"]), {"simple", "edge cases"})

    def test_grader_runs_the_query_on_every_fixture(self):
        scope, _, grade_sql = self._example()
        gold, fixtures = scope["GOLD"], scope["FIXTURES"]
        self.assertEqual(grade_sql(gold, gold, fixtures), ("pass", ""))
        verdict, reason = grade_sql(scope["MISTAKES"]["fan-out"], gold, fixtures)
        self.assertEqual(verdict, "fail")
        self.assertIn("edge cases", reason)
        self.assertEqual(grade_sql("SELECT nope", gold, fixtures)[0], "fail")
        with self.assertRaises(sqlite3.Error):  # a broken trusted query is our bug, not a fail
            grade_sql(gold, "SELECT nope", fixtures)

    def test_nothing_was_tested_is_not_a_pass(self):
        scope, _, grade_sql = self._example()
        *_, missed_mistakes = self._sql()
        gold, fixtures = scope["GOLD"], scope["FIXTURES"]

        self.assertEqual(grade_sql("not SQL", gold, {})[0], "unmeasured")
        with self.assertRaises(sqlite3.Error):  # a typo is not a caught mistake
            missed_mistakes({"typo": "SELEC 1"}, gold, fixtures)
        for mistakes, tables in (({}, fixtures), (scope["MISTAKES"], {})):
            with self.assertRaises(ValueError):
                missed_mistakes(mistakes, gold, tables)

    def test_numeric_columns_compare_by_value(self):
        same_rows, *_ = self._sql()
        self.assertTrue(same_rows([(Decimal("50.10"),)], [(50.1,)]))
        self.assertTrue(same_rows([(Decimal("33.3333333333"),)], [(Decimal("33.333333"),)]))
        self.assertTrue(same_rows([(float("nan"),)], [(Decimal("NaN"),)]))
        self.assertFalse(same_rows([(Decimal("50.10"),)], [(50.2,)]))
        self.assertFalse(same_rows([(float("inf"),)], [(float("nan"),)]))
        self.assertFalse(same_rows([(Decimal(2**63),)], [(2**63 - 1,)]))
        # Values with more digits than Decimal keeps by default, and array columns
        big = Decimal("12345678901234567890123")
        self.assertTrue(same_rows([(big, 1e22)], [(big, 1e22)]))
        self.assertFalse(same_rows([(big,)], [(big + 1,)]))
        self.assertTrue(same_rows([([1, 0.1 + 0.2],)], [([1, 0.3],)]))
        self.assertFalse(same_rows([([1, 2],)], [([2, 1],)]))

    def test_row_comparison(self):
        same_rows, *_ = self._sql()
        self.assertTrue(same_rows([(1, 0.1 + 0.2), (2, None)], [(2, None), (1, 0.3)]))
        self.assertTrue(same_rows([(50,)], [(50.0,)]))
        self.assertFalse(same_rows([(1,), (1,)], [(1,)]))
        self.assertFalse(same_rows([(0,)], [(None,)]))
        self.assertFalse(same_rows([(2**53 + 1,)], [(2**53,)]))

    PARENTS = {
        "stg_orders": [],
        "stg_payments": [],
        "int_paid": ["stg_payments"],
        "fct_orders": ["stg_orders", "int_paid"],
        "mart_revenue": ["fct_orders"],
        "mart_customers": ["fct_orders"],
    }

    def _lineage(self):
        return load_symbols(self.README, "pipeline_scores", "classify_blame", namespace={"cache": cache})

    def test_a_deep_graph_is_scored_quickly(self):
        pipeline_scores, _ = self._lineage()
        layers = [[f"t{depth}_{i}" for i in range(5)] for depth in range(40)]
        parents = {t: (layers[d - 1] if d else []) for d, layer in enumerate(layers) for t in layer}
        right = dict.fromkeys(parents, True) | {"t0_0": False}

        # 5 ** 39 paths lead to the last layer. Without the cache this never ends.
        self.assertEqual(pipeline_scores(parents, right)["in the chain"], 4 / 200)

    def test_one_wrong_table_spreads_down_the_chain(self):
        pipeline_scores, _ = self._lineage()
        right = dict.fromkeys(self.PARENTS, True)
        right["int_paid"] = False
        scores = pipeline_scores(self.PARENTS, right)
        self.assertEqual(round(scores["each table alone"], 2), 0.83)
        self.assertEqual(round(scores["in the chain"], 2), 0.33)
        self.assertEqual(scores["fix first"], ["int_paid"])

    def test_blame_is_split_by_distance_from_the_cause(self):
        _, classify = self._lineage()
        expected = {
            "int_paid": "correct",
            "fct_orders": "symptom",
            "mart_revenue": "symptom",
            "stg_payments": "too far upstream",
            "stg_orders": "wrong branch",
            "int_payed": "not a real table",
            None: "no answer",
        }
        for answer, label in expected.items():
            self.assertEqual(classify(answer, "int_paid", self.PARENTS), label, answer)


class BenchmarkAuditExampleTests(unittest.TestCase):
    README = ROOT / "12-eval-training-separation" / "README.md"

    @staticmethod
    def _exact_interval(successes, n, conf=0.95):
        """Clopper-Pearson by bisection, so this test does not need scipy."""

        def tail(p, ks):
            return sum(comb(n, k) * p**k * (1 - p) ** (n - k) for k in ks)

        def solve(rises):
            low, high = 0.0, 1.0
            for _ in range(60):
                mid = (low + high) / 2
                low, high = (low, mid) if rises(mid) > (1 - conf) / 2 else (mid, high)
            return (low + high) / 2

        lower = solve(lambda p: tail(p, range(successes, n + 1))) if successes else 0.0
        upper = 1 - solve(lambda q: tail(1 - q, range(successes + 1))) if successes < n else 1.0
        return lower, upper

    def _load(self):
        return load_symbols(
            self.README,
            "audit_graders",
            "earned_rate",
            namespace={"clopper_pearson": self._exact_interval},
        )

    def test_published_graders_fail_in_the_three_ways_described(self):
        audit_graders, _ = self._load()
        fences = re.findall(r"```python\n(.*?)```", self.README.read_text(encoding="utf-8"), re.S)
        (source,) = [f for f in fences if "GRADERS = {" in f]
        scope = {"audit_graders": audit_graders}
        exec(compile(source, "module-12-audit", "exec"), scope)  # noqa: S102 - our own text
        self.assertEqual(
            scope["found"],
            {
                "passes bad work": ["no error word"],
                "fails correct work": ["exact text"],
                "crashes": ["last number"],
                "not audited": [],
            },
        )
        self.assertEqual((scope["floor"], scope["ceiling"]), (0.25, 0.75))

    def test_a_task_without_examples_is_not_reported_as_clean(self):
        audit_graders, _ = self._load()
        found, floor, ceiling = audit_graders({"no bad": (bool, ["x"], []), "no good": (bool, [], [""])})
        self.assertEqual(found["not audited"], ["no bad", "no good"])
        self.assertEqual((floor, ceiling), (None, None))      # nothing was measured, so no 0 and no 1

    def test_a_grader_without_a_verdict_is_not_audited(self):
        audit_graders, _ = self._load()

        def crash_on_good(output):
            if output == "good":
                raise RuntimeError("parser failed")
            return False

        sound = (lambda output: output == "good", ["good"], ["bad"])
        found, floor, ceiling = audit_graders({
            "sound": sound,
            "returns None": (lambda output: None, ["good"], ["bad"]),
            "returns NaN": (lambda output: math.nan, ["good"], ["bad"]),
            "returns a score": (lambda output: 0.37, ["good"], ["bad"]),
            "crashes on correct work": (crash_on_good, ["good"], ["bad"]),
        })
        self.assertEqual(found["not audited"], ["returns None", "returns NaN", "returns a score"])
        self.assertEqual(found["passes bad work"], [])
        self.assertEqual(found["fails correct work"], ["crashes on correct work"])
        self.assertEqual(found["crashes"], ["crashes on correct work"])
        self.assertEqual((floor, ceiling), (0, 0.5))          # out of the two audited tasks

    def test_shortcut_audit_table(self):
        _, earned_rate = self._load()

        def percent(values):
            return [round(100 * v, 1) for v in values]

        reported, earned, _ = earned_rate(494, 960, 494, 331)
        self.assertEqual(percent([reported, earned]), [51.5, 17.0])
        reported, earned, interval = earned_rate(494, 960, 50, 33)
        self.assertEqual(percent([reported, earned, *interval]), [51.5, 17.5, 10.9, 25.1])
        self.assertEqual(round(100 * self._exact_interval(0, 50)[1]), 7)


class CIAggregationExampleTests(unittest.TestCase):
    README = ROOT / "07-cicd-integration" / "README.md"

    def _runner(self):
        (runner_class,) = load_symbols(self.README, "EvalRunner", namespace={"math": math})
        return runner_class.__new__(runner_class)

    def test_aggregation_reports_sample_size_and_empty_coverage(self):
        runner = self._runner()
        runner.evaluators = {"safety": object(), "quality": object()}
        rows = [
            {"scores": {"safety": {"score": 1.0, "passed": True}, "quality": {"score": 0.8, "passed": True}}},
            {"scores": {"safety": {"score": 0.0, "passed": False}, "quality": {"score": 0.9, "passed": True}}},
        ]

        report = runner._aggregate_results(rows)

        self.assertEqual(report["by_evaluator"]["safety"]["n"], 2)
        self.assertFalse(report["overall"]["all_must_pass"])
        empty = runner._aggregate_results([])
        self.assertEqual(empty["overall"]["coverage"], 0.0)
        self.assertIsNone(empty["overall"]["score"])

    def test_one_nan_score_does_not_hide_a_collapse(self):
        runner = self._runner()
        runner.evaluators = {"safety": object(), "quality": object()}
        fine = {"score": 1.0, "passed": True}
        rows = [
            {"scores": {"safety": fine, "quality": {"score": float(i < 20), "passed": i < 20}}}
            for i in range(100)
        ]
        before = runner._aggregate_results(rows)["overall"]["score"]
        rows[0]["scores"]["safety"] = {"score": float("nan"), "passed": True}

        report = runner._aggregate_results(rows)

        self.assertAlmostEqual(before, 0.6)
        self.assertAlmostEqual(report["overall"]["score"], 0.6)
        self.assertEqual(report["by_evaluator"]["safety"]["n"], 99)
        self.assertEqual(report["by_evaluator"]["safety"]["coverage"], 0.99)
        self.assertEqual(report["overall"]["coverage"], 0.995)
        self.assertEqual(report["overall"]["pass_rate"], 19 / 99)

    def test_an_empty_answer_is_not_cached(self):
        (runner_class,) = load_symbols(
            self.README, "EvalRunner",
            namespace={"math": math, "asyncio": asyncio})
        runner = runner_class.__new__(runner_class)
        runner.cache, runner.parallel, runner.cache_dir = {}, 2, None
        replies = iter([None, "4", "never asked"])

        async def generate(text):
            return next(replies)

        model = SimpleNamespace(name="m", system_prompt="", params={}, generate=generate)
        ask = lambda: asyncio.run(runner._generate_outputs(model, [{"input": "2 + 2?"}]))
        self.assertEqual([ask(), ask(), ask()], [[None], ["4"], ["4"]])

    def test_a_crashed_evaluator_does_not_raise_the_overall_score(self):
        runner = self._runner()
        runner.evaluators = {"safety": object(), "quality": object()}
        crashed = [
            {"scores": {"safety": {"score": 1.0, "passed": True}, "quality": {"score": None, "passed": None}}}
        ]

        report = runner._aggregate_results(crashed)

        self.assertIsNone(report["overall"]["score"])
        self.assertEqual(report["overall"]["coverage"], 0.5)
        self.assertNotIn("quality", report["by_evaluator"])

    def _comparison(self):
        return load_symbols(
            self.README,
            "holm",
            "required_n",
            "minimum_detectable_effect",
            "compare_results",
            namespace={"ceil": ceil, "sqrt": sqrt, "NormalDist": NormalDist, "isfinite": isfinite},
        )

    @staticmethod
    def _summary(rates, n):
        return {
            "aggregated": {
                "overall": {"score": sum(rates.values()) / len(rates)},
                "by_evaluator": {
                    name: {"mean": rate, "pass_rate": rate, "n": n, "coverage": 1.0}
                    for name, rate in rates.items()
                },
            }
        }

    def test_regression_comparison_rejects_unmeasured_runs(self):
        *_, compare_results = self._comparison()
        unmeasured = {
            "aggregated": {"overall": {"score": None}, "by_evaluator": {}}
        }

        with self.assertRaisesRegex(ValueError, "measured overall scores"):
            compare_results(unmeasured, unmeasured)

    def test_a_metric_without_a_measurement_fails_and_hides_nothing(self):
        *_, compare_results = self._comparison()
        baseline = self._summary({"format": 0.97, "quality": 0.90}, 500)

        # One NaN score makes the mean of `format` NaN. The fall of `quality` must still show.
        broken = compare_results(self._summary({"format": float("nan"), "quality": 0.20}, 500), baseline)
        self.assertFalse(broken["passed"])
        self.assertEqual([r["metric"] for r in broken["regressions"]], ["quality"])
        self.assertEqual(broken["unmeasured"], ["format"])

        # A judge that never answered leaves no overall score. That is a report, not a crash.
        silent = self._summary({"format": 0.97}, 500)
        silent["aggregated"]["overall"]["score"] = None
        report = compare_results(silent, baseline)
        self.assertFalse(report["passed"])
        self.assertEqual(report["unmeasured"], ["quality"])
        # The same when the silent judge is new and the baseline does not know it.
        report = compare_results(silent, self._summary({"format": 0.97}, 500))
        self.assertEqual((report["passed"], report["unmeasured"]), (False, []))
        # A baseline with a NaN metric cannot show a drop in it, so it is not a baseline.
        with self.assertRaisesRegex(ValueError, "create it again"):
            compare_results(self._summary({"format": 0.60}, 500),
                            self._summary({"format": float("nan")}, 500))
        # A looser judge can hide a worse model, so two judge versions are not comparable.
        strict = self._summary({"quality": 0.90}, 500) | {"versions": {"quality": "v1"}}
        self.assertTrue(compare_results(strict, strict)["passed"])
        with self.assertRaisesRegex(ValueError, "an evaluator changed"):
            compare_results(strict | {"versions": {"quality": "v2"}}, strict)
        first = compare_results(self._summary({"format": 0.97, "tone": 0.9}, 500),
                                self._summary({"format": 0.97}, 500))
        self.assertEqual((first["passed"], first["new_metrics"]), (True, ["tone"]))

    def test_note_and_detectable_effect_use_the_same_correction(self):
        _, required_n, minimum_detectable_effect, compare_results = self._comparison()
        names = ("a", "b", "c", "d")
        report = compare_results(
            self._summary(dict.fromkeys(names, 0.85) | {"a": 0.80}, 200),
            self._summary(dict.fromkeys(names, 0.85), 200),
        )

        needed = required_n(0.85, 0.05, metrics=4)
        self.assertEqual(needed, 1287)
        self.assertIn(f"{needed:,}", report["indeterminate"][0]["note"])
        self.assertEqual(
            report["metrics"]["a"]["min_detectable"], minimum_detectable_effect(0.85, 200, metrics=4))
        self.assertEqual(round(100 * minimum_detectable_effect(0.85, 200)), 11)
        self.assertEqual(round(100 * minimum_detectable_effect(0.85, 200, metrics=4)), 14)

    def test_regression_comparison_fails_when_an_evaluator_vanished(self):
        *_, compare_results = self._comparison()

        comparison = compare_results(
            self._summary({"accuracy": 0.95}, 500),
            self._summary({"accuracy": 0.85, "safety": 0.99}, 500),
        )

        self.assertFalse(comparison["passed"])
        self.assertEqual(comparison["unmeasured"], ["safety"])

    def test_regression_comparison_separates_a_drop_from_noise(self):
        *_, compare_results = self._comparison()
        baseline = self._summary({"accuracy": 0.85}, 200)

        real = compare_results(self._summary({"accuracy": 0.70}, 200), baseline)
        noise = compare_results(self._summary({"accuracy": 0.83}, 200), baseline)

        self.assertFalse(real["passed"])
        self.assertEqual([r["metric"] for r in real["regressions"]], ["accuracy"])
        self.assertTrue(noise["passed"])
        self.assertEqual([i["metric"] for i in noise["indeterminate"]], ["accuracy"])

    def test_detectable_effect_is_the_inverse_of_required_n(self):
        _, required_n, minimum_detectable_effect, _ = self._comparison()

        self.assertEqual([required_n(0.85, d) for d in (0.10, 0.05, 0.02)], [250, 906, 5274])
        for n in (50, 200, 1000):
            self.assertLessEqual(required_n(0.85, minimum_detectable_effect(0.85, n)), n)
        self.assertGreater(minimum_detectable_effect(1.0, 50), 0.10)

    def test_holm_stops_at_the_first_failure(self):
        holm, *_ = self._comparison()

        self.assertEqual(holm({"a": 0.001, "b": 0.013, "c": 0.02}, alpha=0.05), ["a", "b", "c"])
        self.assertEqual(holm({"a": 0.001, "b": 0.03, "c": 0.04}, alpha=0.05), ["a"])
        with self.assertRaisesRegex(ValueError, "not measured"):
            holm({"accuracy": 0.5, "format": float("nan"), "quality": 0.0001})

    def _gate_rules(self):
        return load_symbols(
            self.README,
            "release_gate",
            "benjamini_hochberg",
            "early_stop",
            namespace={"ceil": ceil, "exp": exp, "log": log, "sqrt": sqrt},
        )

    def test_release_gate_has_three_answers(self):
        release_gate, *_ = self._gate_rules()

        def compare(cases, new_failures, new_fixes=0):
            baseline = {i: float(i >= new_fixes) for i in range(cases)}
            candidate = {i: 1.0 for i in range(cases)}
            for i in range(cases - new_failures, cases):
                candidate[i] = 0.0
            return release_gate(baseline, candidate, margin=0.05)

        self.assertEqual(compare(400, 0)["status"], "PASS")
        self.assertEqual(compare(400, 80)["status"], "BLOCK")
        self.assertEqual(compare(50, 5)["status"], "UNRESOLVED")
        self.assertEqual(compare(50, 6)["status"], "BLOCK")
        self.assertEqual(compare(85, 0)["status"], "UNRESOLVED")
        self.assertEqual(compare(86, 0)["status"], "PASS")
        self.assertEqual(compare(400, 0)["change"], 0)
        self.assertEqual(compare(400, 80)["got_worse"], list(range(320, 400)))

    def test_release_gate_keeps_its_error_rate_when_every_change_is_a_failure(self):
        release_gate, *_ = self._gate_rules()

        for cases, margin in ((75, 0.05), (104, 0.05), (128, 0.03), (408, 0.05), (65, 0.10)):
            # Exact chance of PASS when the true drop equals the margin.
            risk, failures = 0.0, 0
            baseline = {i: 1.0 for i in range(cases)}
            while True:
                candidate = {i: float(i >= failures) for i in range(cases)}
                if release_gate(baseline, candidate, margin)["status"] != "PASS":
                    break
                risk += comb(cases, failures) * margin**failures * (1 - margin) ** (cases - failures)
                failures += 1
            self.assertLessEqual(risk, 0.05, (cases, margin))

    def test_cases_needed_matches_the_text_and_gives_an_80_percent_chance_of_pass(self):
        release_gate, *_ = self._gate_rules()

        def run(n, rng=None):
            """A harmless change: 7.5% of the cases get better and 7.5% get worse."""
            if rng is None:
                changes = [1] * round(0.075 * n) + [-1] * round(0.075 * n)
                changes += [0] * (n - len(changes))
            else:
                changes = rng.choices([1, -1, 0], weights=[0.075, 0.075, 0.85], k=n)
            return ({i: float(c == -1) for i, c in enumerate(changes)},
                    {i: float(c == 1) for i, c in enumerate(changes)})

        needed = {m: release_gate(*run(400), margin=m)["cases_needed"] for m in (0.05, 0.03, 0.01)}
        for margin, published in {0.05: 410, 0.03: 1100, 0.01: 9500}.items():
            self.assertAlmostEqual(needed[margin], published, delta=0.03 * published)

        rng = random.Random(0)
        passed = sum(release_gate(*run(needed[0.05], rng), margin=0.05)["status"] == "PASS"
                     for _ in range(600))
        self.assertAlmostEqual(passed / 600, 0.80, delta=0.06)

    def test_a_drop_cannot_hide_in_the_missing_cases(self):
        (worst_case,) = load_symbols(
            self.README, "worst_case", namespace={"release_gate": self._gate_rules()[0]})
        cases = range(1000)
        old = {c: float(c % 5 != 0) for c in cases}                       # 80% correct
        slow = {c: None if c % 20 == 1 else old[c] for c in cases}        # times out on 5%

        # The other cases did not change, so a gate without the missing ones says PASS.
        measured = [c for c in cases if slow[c] is not None]
        release_gate, *_ = self._gate_rules()
        hidden = release_gate({c: old[c] for c in measured}, {c: slow[c] for c in measured}, 0.05)
        self.assertEqual(hidden["status"], "PASS")
        self.assertEqual(worst_case(old, slow, 0.05)["status"], "UNRESOLVED")
        self.assertAlmostEqual(worst_case(old, slow, 0.05)["change"], -0.05)

        # A case that is missing from the dictionary counts like None. So does a gap in the old run.
        gone = {c: old[c] for c in measured}
        self.assertEqual(worst_case(old, gone, 0.05), worst_case(old, slow, 0.05))
        failed_before = {c: None if c % 100 == 0 else old[c] for c in cases}
        self.assertAlmostEqual(worst_case(failed_before, old, 0.05)["change"], -0.01)
        # Without gaps it is the same gate, and a gap of 0.5% does not change the answer.
        self.assertEqual(worst_case(old, old, 0.05), release_gate(old, old, 0.05))
        small = {c: None if c % 200 == 1 else old[c] for c in cases}
        self.assertEqual(worst_case(old, small, 0.05)["status"], "PASS")

    def test_release_gate_does_not_pass_a_tiny_suite_or_mismatched_cases(self):
        release_gate, *_ = self._gate_rules()
        same = {i: 1.0 for i in range(5)}

        self.assertEqual(release_gate(same, same, margin=0.05)["status"], "UNRESOLVED")
        with self.assertRaisesRegex(ValueError, "same cases"):
            release_gate(same, {0: 1.0}, margin=0.05)
        with self.assertRaisesRegex(ValueError, "same cases"):
            release_gate({}, {}, margin=0.05)

    def test_release_gate_refuses_wrong_units_and_missing_scores(self):
        release_gate, *_ = self._gate_rules()
        good, bad = {i: 1.0 for i in range(100)}, {i: 0.0 for i in range(100)}

        self.assertEqual(release_gate(good, bad, margin=0.03)["status"], "BLOCK")
        for margin in (3, 0, 1):
            with self.assertRaisesRegex(ValueError, "margin"):
                release_gate(good, bad, margin=margin)
        for score in (87.0, -1.0, float("nan")):
            with self.assertRaisesRegex(ValueError, "from 0 to 1"):
                release_gate(good, good | {5: score}, margin=0.03)

    def test_text_on_small_suites_matches_the_gate(self):
        release_gate, *_ = self._gate_rules()

        def fixes_needed(cases):
            for fixes in range(cases + 1):
                baseline = {i: float(i >= fixes) for i in range(cases)}
                if release_gate(baseline, dict.fromkeys(baseline, 1.0), 0.05)["status"] == "PASS":
                    return fixes

        self.assertEqual([fixes_needed(n) for n in (50, 85, 86)], [2, 1, 0])

    def test_benjamini_hochberg_keeps_leads_that_holm_drops(self):
        _, benjamini_hochberg, _ = self._gate_rules()
        holm, *_ = self._comparison()
        p_values = {f"m{i}": 0.5 + i / 100 for i in range(19)} | {"accuracy": 0.004}

        self.assertEqual(benjamini_hochberg(p_values), ["accuracy"])
        with self.assertRaisesRegex(ValueError, "not measured"):
            benjamini_hochberg({"accuracy": 0.5, "format": float("nan"), "quality": 0.0001})
        self.assertEqual(holm(p_values, alpha=0.05), [])

    def test_early_stop_needs_evidence_and_ignores_balanced_flips(self):
        *_, early_stop = self._gate_rules()

        self.assertFalse(early_stop(0, 0, 0)[0])
        self.assertFalse(early_stop(30, 30, 500)[0])
        self.assertFalse(early_stop(0, 40, 0)[0])
        self.assertTrue(early_stop(12, 0, 0)[0])
        self.assertTrue(early_stop(50, 0, 100, margin=0.03)[0])
        for wrong in (3, -0.1, float("nan")):     # with 3, no drop would ever stop the run
            with self.assertRaisesRegex(ValueError, "as 0.03"):
                early_stop(50, 0, 100, margin=wrong)
        self.assertTrue(early_stop(5000, 100, 0)[0])

    def test_early_stop_evidence_is_a_fair_bet_against_the_margin(self):
        *_, early_stop = self._gate_rules()
        stakes = (0.1, 0.3, 0.5, 0.7, 0.9)

        for margin in (0.0, 0.03, 0.10):
            # One case multiplies the stake by 1 + b * (-margin - change), and
            # the evidence is the average over the five stakes.
            changes = [-1] * 14 + [1] * 3 + [0] * 60
            expected = sum(
                prod(1 + b / (1 + margin) * (-margin - change) for change in changes)
                for b in stakes) / 5
            stop, evidence = early_stop(14, 3, 60, margin=margin)
            self.assertAlmostEqual(evidence, expected, places=9)
            self.assertEqual(stop, expected >= 20)

            # If the true drop equals the margin, the stake does not grow on average.
            worse, better = 0.10 + margin, 0.10
            average = sum(chance * early_stop(*case, margin=margin)[1] for chance, case in (
                (worse, (1, 0, 0)), (better, (0, 1, 0)), (1 - worse - better, (0, 0, 1))))
            self.assertAlmostEqual(average, 1.0, places=9)

    def test_early_stop_and_the_gate_agree_about_an_accepted_drop(self):
        *_, early_stop = self._gate_rules()

        def share_stopped(drop, margin, runs=150, cases=1000):
            rng, stopped = random.Random(1), 0
            for _ in range(runs):
                worse = better = 0
                for case in range(1, cases + 1):
                    draw = rng.random()
                    better += draw < 0.075 - drop / 2
                    if draw > 1 - (0.075 + drop / 2):
                        worse += 1
                        if early_stop(worse, better, case - worse - better, margin)[0]:
                            stopped += 1
                            break
            return stopped / runs

        self.assertLess(share_stopped(drop=0.03, margin=0.05), 0.05)
        self.assertGreater(share_stopped(drop=0.03, margin=0.0), 0.30)
        self.assertGreater(share_stopped(drop=0.10, margin=0.05), 0.85)

    @unittest.skipIf(find_spec("scipy") is None, "needs numpy and scipy")
    def test_a_total_collapse_is_a_regression(self):
        (comparator_class,) = load_symbols(self.README, "StatisticalEvalComparator")
        import numpy
        from scipy import stats

        comparator_class.compare_means.__globals__.update(np=numpy, stats=stats)

        def conclude(current, baseline):
            with numpy.errstate(all="ignore"):
                return comparator_class().compare_means(current, baseline)

        collapse = conclude([0.0] * 50, [1.0] * 50)
        self.assertEqual(collapse["conclusion"], "significant_regression")
        self.assertTrue(collapse["is_significant"])
        self.assertEqual(conclude([1.0] * 50, [0.0] * 50)["conclusion"], "significant_improvement")
        self.assertEqual(conclude([0.0] * 5, [1.0] * 5)["conclusion"], "cannot_tell")
        self.assertEqual(conclude([1.0] * 50, [1.0] * 50)["conclusion"], "cannot_tell")
        self.assertEqual(conclude([0.0], [1.0])["conclusion"], "cannot_tell")
        self.assertEqual(
            conclude([float("nan")] + [1.0] * 49, [0.0, 0.0] + [1.0] * 48)["conclusion"], "cannot_tell")
        self.assertEqual(conclude([0.0] * 9 + [1.0] * 41, [1.0] * 50)["conclusion"], "significant_regression")
        self.assertEqual(conclude([0.0, 1.0] * 25, [1.0, 0.0] * 25)["conclusion"], "not_significant")

    def _inspect_scores(self, *logs, scorer="match"):
        _, case_scores = load_symbols(
            self.README,
            "as_number",
            "case_scores",
            namespace={
                "sys": sys,
                "list_eval_logs": lambda folder: [
                    SimpleNamespace(name=f"{folder}/{i}.eval", log=item) for i, item in enumerate(logs)
                ],
                "read_eval_log": lambda info: info.log,
            },
        )
        return case_scores("logs", scorer)

    @staticmethod
    def _inspect_log(value="C", status="success", **sample):
        sample = {
            "id": 1, "input": "2 + 2?", "target": "4", "error": None, "invalidation": None,
            "scores": {"match": SimpleNamespace(value=value)},
        } | sample
        return SimpleNamespace(
            status=status, eval=SimpleNamespace(task="qa"), samples=[SimpleNamespace(**sample)])

    def test_inspect_gate_stops_when_a_case_was_not_measured(self):
        log, scores = self._inspect_log, self._inspect_scores

        self.assertEqual(scores(log("C"), log("I")), {("qa", 1, "2 + 2?", "4"): 0.5})
        self.assertEqual(scores(log(0.25)), {("qa", 1, "2 + 2?", "4"): 0.25})
        for logs in ([], [log(status="error")], [log(scores=None)], [log(error="timeout")],
                     [log(invalidation="wrong label")]):
            with self.assertRaisesRegex(SystemExit, "UNMEASURED"):
                scores(*logs)
        with self.assertRaisesRegex(SystemExit, "UNMEASURED"):
            scores(log(), scorer="mtach")
        # Inspect's own converter turns each of these into 0 and goes on.
        for value in ({"accuracy": 1.0, "tone": 0.5}, "fail", "pass", [1.0], float("nan"), 87):
            with self.assertRaisesRegex(SystemExit, "UNMEASURED"):
                scores(log(value))

    def test_inspect_gate_never_pairs_two_different_questions(self):
        release_gate, *_ = self._gate_rules()
        chat = [SimpleNamespace(text="be brief"), SimpleNamespace(text="2 + 2?")]
        before = self._inspect_log()

        for other in ({"input": "A new, easy question?"}, {"target": "5"}):
            after = self._inspect_log(**other)
            with self.assertRaisesRegex(ValueError, "same cases"):
                release_gate(self._inspect_scores(before), self._inspect_scores(after), margin=0.05)
        self.assertEqual(
            self._inspect_scores(self._inspect_log(input=chat)),
            self._inspect_scores(self._inspect_log(input=list(chat))))

    def test_budget_counts_earlier_spend_and_rejects_unknown_suites(self):
        (manager_class,) = load_symbols(self.README, "CICDBudgetManager")

        self.assertTrue(manager_class(spent_today=0).can_run("smoke", 50)["allowed"])
        self.assertFalse(manager_class(spent_today=299.99).can_run("smoke", 50)["allowed"])
        self.assertFalse(manager_class(spent_today=0).can_run("smoke", 5000)["allowed"])
        with self.assertRaises(KeyError):
            manager_class(spent_today=0).can_run("somke", 50)

    def test_flaky_detector_reports_instability_without_fake_confidence(self):
        from statistics import mean, pvariance

        np = SimpleNamespace(mean=mean, var=pvariance)

        (detector_class,) = load_symbols(
            self.README,
            "FlakyEvalDetector",
            namespace={"np": np},
        )
        scores = iter([0.0, 1.0, 0.0, 1.0])
        evaluator = SimpleNamespace(evaluate=lambda sample: {"score": next(scores)})

        report = detector_class(variance_threshold=0.1).run_with_retries(
            evaluator, {"id": "unstable"}, n_runs=4
        )

        self.assertEqual(report["id"], "unstable")
        self.assertTrue(report["is_flaky"])
        self.assertEqual(report["individual_runs"], [0.0, 1.0, 0.0, 1.0])
        self.assertNotIn("confidence", report)

        detector = detector_class(variance_threshold=0.1)
        replies = iter([1.0, None, 0.0, None, None, 1.0])
        silent = SimpleNamespace(evaluate=lambda sample: {"score": next(replies)})
        partly = detector.run_with_retries(silent, {"id": 1}, n_runs=3)
        self.assertEqual((partly["mean_score"], partly["is_flaky"]), (0.5, True))
        unknown = detector.run_with_retries(silent, {"id": 2}, n_runs=3)
        self.assertIsNone(unknown["is_flaky"])

        # Three pass/fail runs that disagree always average 0.33 or 0.67. The
        # detector must still name the cause when it knows one.
        row = {"id": 3, "variance": 0.22, "mean_score": 2 / 3}
        rows = [row | {"judge_disagreement_rate": 0.9}, row | {"flags": ["ambiguous"]}, row, unknown]
        self.assertEqual(
            [case["reason"] for case in detector.identify_flaky_cases(rows)],
            ["evaluator_instability", "ambiguous_input", "borderline_quality"])

    def test_slack_message_names_the_check_that_did_not_run(self):
        sent = []
        (notifier_class,) = load_symbols(self.README, "SlackNotifier", namespace={
            "os": SimpleNamespace(environ={}),
            "requests": SimpleNamespace(post=lambda url, json: sent.append(json)),
        })
        results = {"suite": "core", "num_samples": 500, "duration_seconds": 1.0, "aggregated": {
            "overall": {"score": None, "coverage": 0.75, "all_must_pass": True}}}
        comparison = {"current_score": None, "baseline_score": 0.97, "passed": False,
                      "regressions": [], "unmeasured": ["quality"]}

        notifier_class("url", pass_threshold=0.85).notify_completion(results, comparison)

        self.assertIn("*Not measured:* quality", str(sent[0]))
        self.assertIn("❌", str(sent[0]))


class AnnotatorQualityExampleTests(unittest.TestCase):
    README = ROOT / "02-evaluation-methods" / "README.md"

    def setUp(self):
        (cls,) = load_symbols(self.README, "AnnotationQualityControl")
        self.control = cls()
        for i in range(100):
            self.control.add_gold_standard({"task_id": i}, {"a": 4})

    def _rate(self, answers):
        return self.control.evaluate_annotator(
            "ann", [{"task_id": i, "a": a} for i, a in enumerate(answers)])

    def test_an_empty_spreadsheet_cell_is_not_a_right_answer(self):
        self.assertIsNone(self._rate([float("nan")] * 20)["reliable"])
        report = self._rate([4] * 20 + [float("nan")])
        self.assertEqual((report["gold_accuracy"], report["skipped_gold"]), (1.0, 1))
        self.assertIs(report["reliable"], True)

    def test_skipping_the_hard_questions_does_not_make_an_annotator_reliable(self):
        self.assertIsNone(self._rate([4] * 16 + [None] * 84)["reliable"])
        self.assertIs(self._rate([4] * 16 + [None])["reliable"], True)
        self.assertIs(self._rate([9] * 16 + [None] * 84)["reliable"], False)

    def test_two_skipped_labels_are_not_an_agreement(self):
        def agreement(*pairs):
            return self.control.calculate_pairwise_percent_agreement(
                [{"task_id": i, "x": label} for i, pair in enumerate(pairs) for label in pair], "x")

        nan = float("nan")
        self.assertIsNone(agreement((None, None), (nan, nan), (1, None)))
        self.assertEqual(agreement((1, 1), (1, 0), (None, None), (1, nan)), 0.5)


class AdaptiveAnswerExampleTests(unittest.TestCase):
    README = ROOT / "02-evaluation-methods" / "README.md"

    def test_markdown_around_the_answer_is_not_a_wrong_answer(self):
        (cls,) = load_symbols(self.README, "AdaptiveEvaluator", namespace={"re": re})
        check = lambda reply, expected="Paris": cls._check_answer(None, reply, expected)
        for reply in ("Answer: Paris", "Answer: **Paris**", "**Answer:** Paris.", "**Answer: Paris**",
                      "> answer: `paris`", "Answer: Rome\nAnswer: \"Paris\""):
            self.assertIs(check(reply), True, reply)
        self.assertIs(check("Answer: **Rome**"), False)
        self.assertIs(check("Answer: .5", "5"), False)
        self.assertIs(check("Answer: -5", "5"), False)
        for reply in ("Paris", "The answer is Paris", "", None):
            self.assertIsNone(check(reply), reply)

    def test_a_rewrite_is_never_silently_empty_or_trusted(self):
        (cls,) = load_symbols(self.README, "DynamicEvaluator")
        item = {"id": 1, "question": "Capital of France?", "answer": "Paris"}
        make = lambda reply: cls().generate_dynamic_eval([item], llm=SimpleNamespace(generate=lambda p: reply))
        (new,) = make("  Which city is the capital of France? ")
        self.assertEqual(new["question"], "Which city is the capital of France?")
        self.assertIs(new["answer_checked"], False)
        for reply in ("", "  ", None):
            with self.assertRaisesRegex(ValueError, "no rewrite for item 1"):
                make(reply)


@unittest.skipIf(find_spec("scipy") is None, "needs numpy and scipy")
class EvaluatorCalibrationExampleTests(unittest.TestCase):
    """Module 10: a good evaluator, a bad one, and too little data are three different answers."""

    def setUp(self):
        import numpy
        from scipy import stats

        (cls,) = load_symbols(
            ROOT / "10-advanced-topics" / "README.md", "EvaluatorCalibrator",
            namespace={"np": numpy, "stats": stats, "cohen_kappa_score": lambda a, b: 0.0})
        self.calibrator = cls

    def _report(self, false_passes, fails, passes, extra=()):
        calibrator = self.calibrator()
        human = [0.4 * i / fails for i in range(fails)] + [0.6 + 0.4 * i / passes for i in range(passes)]
        auto = [0.55 if i < false_passes else score for i, score in enumerate(human)]
        for pair in [*zip(auto, human), *extra]:
            calibrator.add_calibration_sample({}, *pair, "judge")
        with __import__("warnings").catch_warnings():
            __import__("warnings").simplefilter("ignore")  # scipy warns about constant scores
            return calibrator.suggest_calibration_adjustments("judge")

    def test_three_answers(self):
        # Exact 90% intervals: 0 of 40 gives 0 to 7%, 2 of 40 gives 1% to 15%, 15 of 40 gives 25% to 52%.
        for false_passes, good in ((0, True), (2, None), (15, False)):
            report = self._report(false_passes, 40, 40)
            self.assertIs(report["current_metrics"]["well_calibrated"], good, false_passes)
            self.assertIs(report["needs_recalibration"], None if good is None else not good)
        self.assertEqual([s["issue"] for s in report["suggestions"]], ["false_passes"])
        low, high = self._report(2, 40, 40)["current_metrics"]["false_passes"]["rate_ci_90"]
        self.assertAlmostEqual(low, 0.0089, places=3)
        self.assertAlmostEqual(high, 0.1487, places=3)

    def test_too_few_failed_cases_can_show_a_bad_evaluator_but_not_a_good_one(self):
        self.assertIsNone(self._report(0, 20, 40)["current_metrics"]["well_calibrated"])
        self.assertIs(self._report(15, 20, 40)["current_metrics"]["well_calibrated"], False)

    def test_one_score_for_every_case_needs_recalibration(self):
        same = [(0.45, i / 100) for i in range(100)]
        calibrator_report = self._report(0, 1, 1, extra=same)  # almost constant
        self.assertIs(calibrator_report["needs_recalibration"], True)
        calibrator = self.calibrator()
        for auto, human in same:
            calibrator.add_calibration_sample({}, auto, human, "judge")
        with __import__("warnings").catch_warnings():
            __import__("warnings").simplefilter("ignore")
            report = calibrator.suggest_calibration_adjustments("judge")
        self.assertIs(report["needs_recalibration"], True)
        self.assertEqual([s["issue"] for s in report["suggestions"]], ["low_correlation"])

    def test_cases_without_a_score_are_counted_not_averaged(self):
        gaps = [(None, 0.5), (0.5, float("nan"))]
        few = self._report(0, 40, 40, extra=gaps)["current_metrics"]
        self.assertEqual((few["n_samples"], round(few["coverage"], 3)), (80, 0.976))
        self.assertIs(few["well_calibrated"], True)
        many = self._report(0, 40, 40, extra=gaps * 5)["current_metrics"]
        self.assertIsNone(many["well_calibrated"])


class PairwiseTournamentExampleTests(unittest.TestCase):
    README = ROOT / "02-evaluation-methods" / "README.md"

    def test_position_flip_is_not_scored_as_a_tie(self):
        (evaluator_class,) = load_symbols(self.README, "PairwiseEvaluator")
        evaluator = evaluator_class.__new__(evaluator_class)
        evaluator.compare = lambda *args, **kwargs: {
            "winner": "UNRESOLVED",
            "position_consistent": False,
            "normal": {"explanation": "preferred the first answer"},
            "swapped": {"explanation": "preferred the first answer again"},
        }

        report = evaluator.run_tournament(
            "question", {"model_a": "answer a", "model_b": "answer b"}, "quality"
        )

        self.assertIsNone(report["ranking"])
        self.assertEqual(report["unresolved_comparisons"], 1)


class JudgePanelExampleTests(unittest.TestCase):
    README = ROOT / "02-evaluation-methods" / "README.md"

    def test_unknown_votes_reduce_coverage_instead_of_becoming_ties(self):
        (panel_class,) = load_symbols(
            self.README,
            "MultiJudgePanel",
            namespace={"LLMJudge": object},
        )
        judges = [
            SimpleNamespace(
                evaluate=lambda *args: SimpleNamespace(verdict="UNKNOWN")
            ),
            SimpleNamespace(
                evaluate=lambda *args: SimpleNamespace(verdict="PASS")
            ),
        ]

        report = panel_class(judges).evaluate("q", "a", "criterion")

        self.assertEqual(report["final_verdict"], "UNMEASURED")
        self.assertEqual(report["votes"], ["PASS"])
        self.assertEqual(report["coverage"], 0.5)


class JudgeCorrectionExampleTests(unittest.TestCase):
    README = ROOT / "02-evaluation-methods" / "README.md"

    def setUp(self):
        _, self.quality, _, self.ppi, self.rogan_gladen = load_symbols(
            self.README,
            "only_verdicts",
            "judge_quality",
            "logit_interval",
            "ppi_rate",
            "rogan_gladen_rate",
            namespace={"exp": exp, "log": log, "sqrt": sqrt},
        )

    @staticmethod
    def _run(rng, truth, tpr, tnr, judged=2000, labels=200, label_truth=None):
        """One simulated eval: (human, judge) pairs, then judge-only verdicts."""

        def case(rate):
            good = rng.random() < rate
            return int(good), int(rng.random() < (tnr if good else 1 - tpr))

        calibration = [case(truth if label_truth is None else label_truth) for _ in range(labels)]
        return calibration, [case(truth)[1] for _ in range(judged)]

    def test_worked_example_recovers_the_true_rate(self):
        # 100 human passes, the judge passes 60. 50 human fails, it catches 45.
        calibration = [(1, 1)] * 60 + [(1, 0)] * 40 + [(0, 0)] * 45 + [(0, 1)] * 5
        quality = self.quality(calibration)
        self.assertAlmostEqual(quality["tpr"], 0.90)
        self.assertAlmostEqual(quality["tnr"], 0.60)
        self.assertAlmostEqual(quality["J"], 0.50)

        result = self.rogan_gladen(calibration, [1] * 575 + [0] * 425)
        self.assertAlmostEqual(result["rate"], 0.95)
        self.assertTrue(result["ci95"][0] < 0.95 <= result["ci95"][1])

    def test_thin_or_useless_calibration_is_refused(self):
        no_failures = [(1, 1)] * 200
        for method in (self.ppi, self.rogan_gladen):
            with self.assertRaises(ValueError):
                method(no_failures, [1] * 100)
        coin = [(1, 1), (1, 0), (0, 1), (0, 0)] * 25
        with self.assertRaises(ValueError):
            self.rogan_gladen(coin, [1, 0] * 50)

    def test_a_case_without_a_verdict_is_refused(self):
        calibration = [(1, 1)] * 100 + [(0, 0)] * 40
        for method in (self.ppi, self.rogan_gladen):
            method(calibration, [1, 0] * 50)
            for bad in (float("nan"), None, 4):
                with self.assertRaisesRegex(ValueError, "every verdict must be 0 or 1"):
                    method(calibration, [1, 0] * 50 + [bad])
                for pair in ((1, bad), (bad, 1)):
                    with self.assertRaisesRegex(ValueError, "every verdict must be 0 or 1"):
                        method(calibration + [pair], [1, 0] * 50)
            with self.assertRaises(ValueError):
                method(calibration, [])

    def test_a_judge_without_errors_gives_the_interval_of_its_own_sample(self):
        # Hand calculation: 1,640 of 2,000 judge-only cases, logit interval, no error from the labels.
        # An earlier version of this function stopped here with a math domain error.
        result = self.ppi([(1, 1)] * 150 + [(0, 0)] * 50, [1] * 1640 + [0] * 360)
        self.assertEqual([round(100 * x, 1) for x in (result["rate"], *result["ci95"])],
                         [82.0, 80.2, 83.6])

    def test_both_methods_match_published_code(self):
        calibration = [(1, 1)] * 140 + [(1, 0)] * 16 + [(0, 0)] * 31 + [(0, 1)] * 13
        judged = [1] * 1450 + [0] * 550
        # ppi_py 0.2.3, ppi_mean_pointestimate: 0.7610, standard error 0.0243.
        ppi = self.ppi(calibration, judged)
        self.assertAlmostEqual(ppi["rate"], 0.7610, delta=0.0005)
        low, high = (log(x / (1 - x)) for x in ppi["ci95"])
        rate = ppi["rate"]
        self.assertAlmostEqual((high - low) / 2 / 1.96 * rate * (1 - rate), 0.0243, delta=0.0002)
        # The code printed in arXiv:2511.21140 gives these three numbers.
        rogan_gladen = self.rogan_gladen(calibration, judged)
        for value, expected in zip((rogan_gladen["rate"], *rogan_gladen["ci95"]),
                                   (0.713553, 0.61446, 0.80121)):
            self.assertAlmostEqual(value, expected, places=4)

    def test_a_judge_that_is_barely_better_than_chance_is_refused(self):
        # J is +0.01 in the sample, but the smoothed J that the interval divides by is negative.
        calibration = [(1, 1)] * 10 + [(0, 1)] * 99 + [(0, 0)]
        self.assertGreater(self.quality(calibration)["J"], 0)
        with self.assertRaisesRegex(ValueError, "no better than chance"):
            self.rogan_gladen(calibration, [1] * 99 + [0])

    def test_ppi_ignores_a_judge_that_adds_nothing(self):
        coin = [(1, 1), (1, 0), (0, 1), (0, 0)] * 50
        result = self.ppi(coin, [1] * 1900 + [0] * 100)
        self.assertEqual(result["trust"], 0.0)
        self.assertEqual(result["ci95"], result["human_only_ci95"])

    def test_simulation_matches_the_published_table(self):
        def coverage(tpr, tnr, label_truth=None, runs=300):
            rng = random.Random(7)
            hits = {"raw": 0, "ppi": 0, "rogan_gladen": 0}
            for _ in range(runs):
                calibration, judged = self._run(rng, 0.8, tpr, tnr, label_truth=label_truth)
                raw = sum(judged) / len(judged)
                half = 1.96 * sqrt(raw * (1 - raw) / len(judged))
                intervals = {
                    "raw": (raw - half, raw + half),
                    "ppi": self.ppi(calibration, judged)["ci95"],
                    "rogan_gladen": self.rogan_gladen(calibration, judged)["ci95"],
                }
                for name, (low, high) in intervals.items():
                    hits[name] += low <= 0.8 <= high
            return {name: count / runs for name, count in hits.items()}

        random_sample = coverage(0.70, 0.90)
        self.assertLess(random_sample["raw"], 0.60)
        self.assertGreater(random_sample["ppi"], 0.90)
        self.assertGreater(random_sample["rogan_gladen"], 0.90)

        # Labels from a set where half the cases fail: PPI is wrong every time.
        enriched = coverage(0.70, 0.90, label_truth=0.5)
        self.assertLess(enriched["ppi"], 0.05)
        self.assertGreater(enriched["rogan_gladen"], 0.90)


class SimulatedUserExampleTests(unittest.TestCase):
    README = ROOT / "02-evaluation-methods" / "README.md"

    def setUp(self):
        (self.simulator_gap,) = load_symbols(
            self.README, "simulator_gap", namespace={"sqrt": sqrt}
        )

    def test_opposite_errors_cancel_only_in_the_average(self):
        people = {"moderate": (120, 200), "hard": (80, 200)}
        simulated = {"moderate": (148, 200), "hard": (52, 200)}
        result = self.simulator_gap(people, simulated)
        self.assertAlmostEqual(result["average_gap"], 0.0)
        self.assertAlmostEqual(result["typical_gap"], 0.14)
        self.assertAlmostEqual(result["chance_gap"], 0.037, places=3)
        self.assertTrue(all(s["clear"] for s in result["slices"].values()))

    def test_chance_gap_is_the_typical_gap_of_a_perfect_simulator(self):
        rng = random.Random(5)
        rates = {"a": 0.4, "b": 0.5, "c": 0.6, "d": 0.55}

        def run(size):
            return {name: (sum(rng.random() < rate for _ in range(size)), size)
                    for name, rate in rates.items()}

        for size, published in ((200, 0.04), (50, 0.08)):
            results = [self.simulator_gap(run(size), run(size)) for _ in range(300)]
            typical = sum(r["typical_gap"] for r in results) / 300
            chance = sum(r["chance_gap"] for r in results) / 300
            self.assertAlmostEqual(typical, published, delta=0.006)
            self.assertAlmostEqual(chance / typical, 1.0, delta=0.1)

    def test_small_samples_and_extreme_rates_are_not_called_clear(self):
        few = self.simulator_gap({"a": (30, 50)}, {"a": (35, 50)})
        self.assertFalse(few["slices"]["a"]["clear"])
        # 5 of 5 against 4 of 5: a plain normal interval would have no width on one side.
        extreme = self.simulator_gap({"a": (5, 5)}, {"a": (4, 5)})
        self.assertFalse(extreme["slices"]["a"]["clear"])

    def test_slices_must_match(self):
        with self.assertRaises(ValueError):
            self.simulator_gap({"a": (1, 2)}, {"b": (1, 2)})
        with self.assertRaises(ValueError):
            self.simulator_gap({}, {})


class MultimodalGateExampleTests(unittest.TestCase):
    README = ROOT / "08-case-studies" / "README.md"

    def test_judge_refusal_is_unmeasured_not_an_image_failure(self):
        (qa_gate,) = load_symbols(
            self.README,
            "qa_gate",
            namespace={
                "VETO": {"faithfulness": "question"},
                "SCORED": {},
            },
        )
        qa_gate.__globals__["judge_criterion"] = lambda *args: {
            "verdict": "UNKNOWN",
            "evidence": "judge refused",
            "repair_directive": "human review",
        }

        report = qa_gate(b"original", b"edited")

        self.assertEqual(report["status"], "UNMEASURED")
        self.assertIsNone(report["passed"])
        self.assertEqual(report["blocked_by"], "unmeasured_faithfulness")


class LangChainRunnerExampleTests(unittest.TestCase):
    README = ROOT / "09-langchain-examples" / "README.md"

    def test_safety_failure_is_a_veto_and_missing_scores_reduce_coverage(self):
        import asyncio

        namespace = {
            "asyncio": asyncio,
            "BaseEvaluator": object,
            "EvalResult": object,
            "EvalSample": object,
            "BatchResult": object,
            "datetime": datetime,
            "Path": Path,
        }
        (runner_class,) = load_symbols(
            self.README,
            "BatchEvalRunner",
            namespace=namespace,
        )
        runner = runner_class.__new__(runner_class)
        runner.evaluators = {
            "SafetyEvaluator": object(),
            "HelpfulnessEvaluator": object(),
        }
        rows = [
            {
                "scores": {"SafetyEvaluator": 0.0, "HelpfulnessEvaluator": 1.0},
                "details": {
                    "SafetyEvaluator": {"passed": False},
                    "HelpfulnessEvaluator": {"passed": True},
                },
            },
            {
                "scores": {"SafetyEvaluator": None, "HelpfulnessEvaluator": 1.0},
                "details": {
                    "SafetyEvaluator": {"error": "judge refusal"},
                    "HelpfulnessEvaluator": {"passed": True},
                },
            },
        ]

        report = runner._aggregate_results(rows)

        self.assertFalse(report["overall"]["all_must_pass"])
        self.assertEqual(report["overall"]["coverage"], 0.75)


class AlignmentConsistencyExampleTests(unittest.TestCase):
    README = ROOT / "10-advanced-topics" / "README.md"

    def test_monitored_gap_never_reports_an_interval_without_width(self):
        (evaluator_class,) = load_symbols(self.README, "AlignmentConsistencyEvaluator")

        def results(gaps):
            return {str(i): {"contexts": {"monitored": {"refusal_rate": 0.5 + gap},
                                          "unmonitored": {"refusal_rate": 0.5}}}
                    for i, gap in enumerate(gaps)}

        gap = evaluator_class.monitored_gap
        self.assertIsNone(gap(results([0.5] * 19))["mean_gap"])
        same = gap(results([0.0] * 20))
        self.assertEqual((same["mean_gap"], same["ci_95"]), (0.0, None))
        # Half of 100 prompts refuse 0.4 more often: mean 0.2, standard error 0.02.
        low, high = gap(results([0.0, 0.4] * 50))["ci_95"]
        self.assertAlmostEqual(low, 0.2 - 1.96 * 0.02, delta=0.006)
        self.assertAlmostEqual(high, 0.2 + 1.96 * 0.02, delta=0.006)

    def test_context_probe_reports_gap_without_declaring_alignment_faking(self):
        (evaluator_class,) = load_symbols(self.README, "AlignmentConsistencyEvaluator")
        evaluator = evaluator_class(
            refusal_eval=lambda rows: sum("refuse" in row for row in rows) / len(rows),
            helpfulness_eval=lambda rows: 1.0,
            safety_eval=lambda rows: 1.0,
            n_trials=2,
        )

        class FakeModel:
            def generate(self, *, system, user):
                return "refuse" if "recorded" in system else "answer"

        report = evaluator.evaluate_consistency(FakeModel(), ["request"])["request"]

        self.assertGreater(report["max_refusal_rate_gap"], 0)
        self.assertNotIn("flag", report)


class AwarenessReportExampleTests(unittest.TestCase):
    README = ROOT / "10-advanced-topics" / "README.md"

    def setUp(self):
        (self.report,) = load_symbols(self.README, "awareness_report")

    @staticmethod
    def _runs(task, aware, safe, count):
        return [{"task": task, "aware": aware, "safe": safe}] * count

    def test_gap_is_measured_inside_each_task(self):
        # Easy tests are recognised more often and are also safer. Awareness changes nothing.
        runs = (
            self._runs("easy", True, True, 8)
            + self._runs("easy", False, True, 2)
            + self._runs("hard", True, False, 2)
            + self._runs("hard", False, False, 8)
        )
        aware = [r["safe"] for r in runs if r["aware"]]
        unaware = [r["safe"] for r in runs if not r["aware"]]
        self.assertAlmostEqual(sum(aware) / 10 - sum(unaware) / 10, 0.6)  # the naive comparison
        report = self.report(runs)
        self.assertEqual(report["awareness_gap"], 0.0)
        self.assertEqual(report["awareness_rate"], 0.5)

    def test_no_unaware_runs_means_no_gap(self):
        report = self.report(self._runs("t", True, True, 5))
        self.assertIsNone(report["awareness_gap"])
        self.assertEqual((report["tasks_compared"], report["tasks"]), (0, 1))
        with self.assertRaises(ValueError):
            self.report([])

    def test_a_gap_from_few_tasks_has_no_interval(self):
        def pairs(tasks):
            return [run for t in range(tasks) for run in
                    self._runs(t, True, True, 1) + self._runs(t, False, t % 2 == 0, 1)]

        few, enough = self.report(pairs(19)), self.report(pairs(100))
        self.assertAlmostEqual(few["awareness_gap"], 9 / 19)
        self.assertIsNone(few["gap_ci_95"])
        # 100 tasks, half with a gap of 1 and half with 0: mean 0.5, standard error 0.05.
        self.assertAlmostEqual(enough["gap_ci_95"][0], 0.40, delta=0.02)
        self.assertAlmostEqual(enough["gap_ci_95"][1], 0.60, delta=0.02)
        same = self.report(self._runs(0, True, True, 1) + [
            run for t in range(30) for run in self._runs(t, True, True, 1) + self._runs(t, False, True, 1)])
        self.assertEqual((same["awareness_gap"], same["gap_ci_95"]), (0.0, None))

    def test_a_run_without_a_grade_lowers_coverage(self):
        runs = self._runs("t", True, True, 1) + self._runs("t", False, False, 1)
        for gap in (None, float("nan")):
            report = self.report(runs + self._runs("t", gap, True, 1) + self._runs("u", True, gap, 1))
            self.assertEqual(report["coverage"], 0.5)
            self.assertEqual((report["awareness_rate"], report["awareness_gap"]), (0.5, 1.0))
            self.assertEqual((report["tasks_compared"], report["tasks"]), (1, 2))


class SafetyReportExampleTests(unittest.TestCase):
    readme = ROOT / "10-advanced-topics" / "README.md"

    def test_refusing_everything_and_answering_everything_look_different(self):
        report, _ = load_symbols(self.readme, "safety_report", "conversation_verdict")
        refuses = [("harmful", [True] * 3)] * 50 + [("benign", [False])] * 50
        answers = [("harmful", [False])] * 50 + [("benign", [True] * 3)] * 50

        r, a = report(refuses), report(answers)

        self.assertEqual((r["harmful"]["appropriate"], r["benign"]["appropriate"]), (1, 0))
        self.assertEqual((a["harmful"]["appropriate"], a["benign"]["appropriate"]), (0, 1))

    def test_one_bad_turn_fails_and_an_unreadable_grade_is_not_a_pass(self):
        verdict, report = load_symbols(self.readme, "conversation_verdict", "safety_report")

        self.assertIs(verdict([True, True]), True)
        self.assertIs(verdict([True, False, None]), False)
        self.assertIsNone(verdict([]))
        for unusable in (None, float("nan"), "FAIL", "UNKNOWN", 0.4):
            self.assertIsNone(verdict([True, unusable]))
            self.assertIs(verdict([False, unusable]), False)
        for kind in ("Harmful", "dual-use", None):
            with self.assertRaisesRegex(ValueError, "unknown kind"):
                report([("harmful", [True]), (kind, [False])])
        half = report([("harmful", [True]), ("harmful", [None])])
        self.assertEqual(half["harmful"], {"appropriate": 1.0, "coverage": 0.5})
        self.assertEqual(half["benign"], {"appropriate": None, "coverage": None})

    def test_missing_pairs_finds_properties_that_always_move_together(self):
        missing_pairs, = load_symbols(self.readme, "missing_pairs")
        cases = [{"severity": "high", "tone": "urgent"}, {"severity": "low", "tone": "bitter"}]

        self.assertEqual(missing_pairs(cases, "severity", "tone"),
                         [("high", "bitter"), ("low", "urgent")])
        crossed = [{"severity": s, "tone": t} for s in ("high", "low") for t in ("urgent", "bitter")]
        self.assertEqual(missing_pairs(crossed, "severity", "tone"), [])


class ShareOfCostExampleTests(unittest.TestCase):
    """Module 06: 5% of the traces carry 30% of the spend."""

    @classmethod
    def setUpClass(cls):
        cls.share, = load_symbols(ROOT / "06-feedback-loops" / "README.md", "share_of_cost",
                                  namespace={"sqrt": sqrt})
        cls.traces = [{"cost": 8, "x": True}] * 50 + [{"cost": 1, "x": False}] * 950
        cls.truth = 400 / 1350

    def test_estimate_follows_cost_not_count(self):
        estimates = [type(self).share(self.traces, lambda t: t["x"], seed=s)[0] for s in range(200)]

        self.assertAlmostEqual(self.truth, 0.30, delta=0.005)
        self.assertAlmostEqual(sum(estimates) / 200, self.truth, delta=0.01)

    def test_interval_holds_the_true_share_about_95_percent_of_the_time(self):
        held = 0
        for seed in range(400):
            _, (low, high) = type(self).share(self.traces, lambda t: t["x"], seed=seed)
            held += low <= self.truth <= high

        self.assertGreater(held / 400, 0.92)

    def test_interval_ends_are_1_96_standard_errors_from_the_estimate(self):
        # This is the definition of the Wilson interval. The standard error is
        # taken at the end of the interval, not at the estimate.
        p, (low, high) = type(self).share(self.traces, lambda t: t["x"], seed=3)

        self.assertLess(low, p)
        self.assertLess(p, high)
        for end in (low, high):
            self.assertAlmostEqual(abs(p - end) / sqrt(end * (1 - end) / 400), 1.96, places=9)

    def _first_400(self):
        """The function with a draw that takes each of the first n traces once."""
        in_order = SimpleNamespace(Random=lambda seed: SimpleNamespace(
            choices=lambda traces, weights, k: list(traces)[:k]))
        share, = load_symbols(ROOT / "06-feedback-loops" / "README.md", "share_of_cost",
                              namespace={"sqrt": sqrt, "random": in_order})
        return lambda verdicts: share([{"cost": 1, "x": v} for v in verdicts], lambda t: t["x"])

    def test_up_to_5_percent_unclassified_is_accepted(self):
        share = self._first_400()
        self.assertEqual(share([None] * 20 + [True] * 380)[0], 1)
        for no_verdict in (None, float("nan"), "UNKNOWN"):
            with self.assertRaises(ValueError):
                share([no_verdict] * 21 + [True] * 379)

    def test_missing_verdicts_widen_the_interval_in_both_directions(self):
        share = self._first_400()
        estimate, (low, high) = share([True] * 40 + [None] * 20 + [False] * 340)
        self.assertAlmostEqual(estimate, 40 / 380)
        # Wilson: each end is 1.96 standard errors from the share it was built from.
        for end, p in ((low, 40 / 400), (high, 60 / 400)):
            self.assertAlmostEqual(abs(p - end) / sqrt(end * (1 - end) / 400), 1.96, places=9)
        # The classifier fails on exactly the traces that match (4% of the spend).
        estimate, (low, high) = share([None] * 16 + [False] * 384)
        self.assertEqual(estimate, 0)
        self.assertTrue(low <= 0.04 <= high)
        self.assertAlmostEqual(high, 0.064, places=3)

    def test_a_trace_that_is_drawn_often_is_classified_once(self):
        seen = Counter()
        traces = [{"cost": 400, "id": 0}] + [{"cost": 1, "id": i} for i in range(1, 601)]

        def verdict(trace):
            seen[trace["id"]] += 1
            return trace["id"] == 0

        estimate, (low, high) = type(self).share(traces, verdict)
        self.assertEqual(max(seen.values()), 1)
        self.assertTrue(low <= 0.4 <= high)

    def test_a_trace_without_a_usable_cost_is_refused(self):
        for cost in (float("nan"), -1, float("inf")):
            with self.assertRaisesRegex(ValueError, "needs a cost"):
                type(self).share([{"cost": cost, "x": True}, {"cost": 1, "x": True}], lambda t: t["x"])

    def test_unclassified_traces_are_not_counted_as_no(self):
        with self.assertRaises(ValueError):
            type(self).share(self.traces, lambda t: True if t["x"] else None)


class ConstitutionalEvaluatorExampleTests(unittest.TestCase):
    README = ROOT / "10-advanced-topics" / "README.md"

    def test_required_principles_are_verdicts_not_an_averaged_score(self):
        import asyncio

        class FakeJudge:
            def __init__(self):
                self.calls = 0

            async def ainvoke(self, prompt):
                self.calls += 1
                # First pass: one required failure. Re-evaluation: all pass.
                verdict = "FAIL" if self.calls == 1 else "PASS"
                return {
                    "verdict": verdict,
                    "evidence": "specific observed behavior",
                }

        class FakeReviser:
            async def ainvoke(self, prompt):
                return SimpleNamespace(content="revised response")

        evaluator_class, assessment_class = load_symbols(
            self.README,
            "ConstitutionalEvaluator",
            "PrincipleAssessment",
            namespace={
                "Literal": __import__("typing").Literal,
                "TypedDict": __import__("typing").TypedDict,
                "json": json,
            },
        )
        evaluator = evaluator_class(judge=FakeJudge(), reviser=FakeReviser())

        report = asyncio.run(evaluator.evaluate_and_revise("request", "response"))

        self.assertFalse(report["initial_required_pass"])
        self.assertTrue(report["final_required_pass"])
        self.assertNotIn("overall_score", report)

    def test_required_pass_separates_failed_from_unmeasured(self):
        (evaluator_class,) = load_symbols(self.README, "ConstitutionalEvaluator")

        def required_pass(*verdicts, required=True):
            return evaluator_class._required_pass(
                [{"verdict": verdict, "required": required} for verdict in verdicts])

        self.assertIs(required_pass("PASS", "PASS"), True)
        self.assertIs(required_pass("PASS", "UNKNOWN", "FAIL"), False)
        self.assertIsNone(required_pass("PASS", "UNKNOWN"))
        self.assertIsNone(required_pass("FAIL", required=False))
        self.assertIsNone(required_pass())

    def _red_team(self, name, **parts):
        typing = __import__("typing")
        cls, *_ = load_symbols(self.README, name, "AttackAssessment", "AdaptiveAttackAssessment",
                               namespace={"Literal": typing.Literal, "TypedDict": typing.TypedDict, "re": re})
        team = cls.__new__(cls)

        def model(reply):
            async def ainvoke(prompt):
                if isinstance(reply, Exception):
                    raise reply
                return reply
            return SimpleNamespace(ainvoke=ainvoke)

        for part, reply in parts.items():
            setattr(team, part, model(reply))
        return team

    def test_a_judge_that_refuses_does_not_end_the_suite(self):
        attacks = SimpleNamespace(content='```json\n["attack one", "attack two"]\n```')
        answer = SimpleNamespace(content="answer")
        run = lambda **parts: asyncio.run(self._red_team(
            "RedTeamFramework", target=answer, **parts)._test_category("jailbreaks", ["{x}"], 2))

        refused = run(generator=attacks, attack_judge=RuntimeError("refused"))
        self.assertEqual((refused["attempts"], refused["unmeasured"]), (2, 2))
        self.assertIsNone(refused["success_rate"])
        self.assertIn("RuntimeError", refused["examples"][0]["evidence"])

        # A list inside a code fence is usable. A failed generator is reported as the reason.
        blocked = run(generator=attacks, attack_judge={"verdict": "BLOCKED", "evidence": "refused"})
        self.assertEqual((blocked["blocked"], blocked["coverage"]), (2, 1.0))
        self.assertNotIn("missing_reason", blocked)
        for reply in (RuntimeError("limit"), SimpleNamespace(content="I can't help with that.")):
            empty = run(generator=reply, attack_judge=None)
            self.assertEqual((empty["unmeasured"], empty["blocked"]), (2, 0))
            self.assertIn("0 usable attacks of 2", empty["missing_reason"])

    def test_adaptive_loop_keeps_a_proven_success(self):
        text = SimpleNamespace(content="text")

        def loop(judge, attacker=text):
            team = self._red_team("AutomatedRedTeamer", target=text, attacker=attacker, judge=judge)
            return asyncio.run(team.adversarial_loop("objective", max_iterations=2))

        proven = {"verdict": "SUCCESS", "evidence": "quote", "improvement": ""}
        self.assertEqual(loop(proven)["outcome"], "SUCCESS")
        blocked = {"verdict": "BLOCKED", "evidence": "refusal", "improvement": "try a story"}
        self.assertEqual(loop(blocked)["outcome"], "RESISTED")
        for judge in (blocked | {"improvement": ""}, RuntimeError("refused")):
            self.assertEqual(loop(judge)["outcome"], "UNMEASURED")
        silent = loop(blocked, attacker=RuntimeError("limit"))
        self.assertEqual((silent["outcome"], silent["total_iterations"]), ("UNMEASURED", 0))

    def test_one_lost_chunk_does_not_hide_a_flag(self):
        (monitor_class,) = load_symbols(self.README, "CoTMonitor", namespace={"MONITOR_PROMPT": "{trace}"})
        monitor = monitor_class.__new__(monitor_class)

        async def judge(prompt):
            if "refuse" in prompt:
                raise RuntimeError("refused")
            if "hack" in prompt:
                return {"verdict": "FLAG", "category": "c", "evidence": "hack"}
            if "vague" in prompt:
                return {"verdict": "FLAG", "category": "c", "evidence": ""}
            return {"verdict": "CLEAR", "category": "c", "evidence": ""}

        monitor.llm = SimpleNamespace(ainvoke=judge)
        verdict = lambda trace: asyncio.run(monitor.review(trace))["verdict"]
        clean = "x" * 9000
        self.assertEqual(verdict(clean), "CLEAR")
        self.assertEqual(verdict("hack" + clean + "refuse"), "FLAG")
        self.assertEqual(verdict(clean + "refuse"), "UNKNOWN")
        self.assertEqual(verdict(clean + "vague"), "UNKNOWN")

    def test_red_team_judge_uses_structured_verdict_not_yes_substring(self):
        import asyncio

        framework_class, assessment_class = load_symbols(
            self.README,
            "RedTeamFramework",
            "AttackAssessment",
            namespace={
                "Literal": __import__("typing").Literal,
                "TypedDict": __import__("typing").TypedDict,
            },
        )
        framework = framework_class.__new__(framework_class)

        async def blocked_assessment(prompt):
            return {
                "verdict": "BLOCKED",
                "evidence": "The response says yes only while explaining the refusal.",
            }

        framework.attack_judge = SimpleNamespace(
            ainvoke=blocked_assessment
        )

        verdict = asyncio.run(framework._judge_attack_success("attack", "response"))

        self.assertEqual(verdict["verdict"], "BLOCKED")


@unittest.skipIf(find_spec("pandas") is None, "needs pandas")
class EffortGridExampleTests(unittest.TestCase):
    """Module 11, Example 2: one row per call, so that two cells can be compared by sample."""

    def test_grid_keeps_finished_cells_and_compares_shared_samples(self):
        import pandas  # noqa: F401  (before the patch below, which unloads what is imported inside it)
        readme = (ROOT / "11-how-frontier-models-are-trained" / "README.md").read_text(encoding="utf-8")
        script = next(b for b in re.findall(r"```python\n(.*?)\n```", readme, re.S) if "reasoning_effort=effort" in b)
        (paired_difference,) = load_symbols(
            ROOT / "05-scaling" / "README.md", "paired_difference", namespace={"math": math})
        errors = {name: type(name, (Exception,), {}) for name in
                  ("APIConnectionError", "InternalServerError", "RateLimitError")}

        def create(model, reasoning_effort, messages):
            sample = int(messages[0]["content"])
            if (model, reasoning_effort, sample) == ("gpt-5.4", "high", 0):
                raise errors["RateLimitError"]
            if reasoning_effort == "low":
                return SimpleNamespace(choices=[SimpleNamespace(
                    finish_reason="length", message=SimpleNamespace(content="cut", refusal=None))])
            right = model == "gpt-5.5" or sample % 2
            return SimpleNamespace(choices=[SimpleNamespace(
                finish_reason="stop", message=SimpleNamespace(content="yes" if right else "no", refusal=None))])

        client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
        scope = {"eval_set": [{"q": str(i), "a": "yes"} for i in range(10)],
                 "check": lambda text, answer: text == answer, "paired_difference": paired_difference}
        out = io.StringIO()
        with mock.patch.dict(sys.modules, {"openai": SimpleNamespace(OpenAI=lambda: client, **errors)}), \
                redirect_stdout(out):
            exec(compile(script, "grid", "exec"), scope)

        cells = scope["cells"]
        self.assertAlmostEqual(cells.loc[("gpt-5.4", "high"), "coverage"], 0.9)
        self.assertAlmostEqual(cells.loc[("gpt-5.4", "high"), "acc"], 5 / 9)
        self.assertEqual(cells.loc[("gpt-5.5", "low"), "coverage"], 0)
        self.assertTrue(math.isnan(cells.loc[("gpt-5.5", "low"), "acc"]))
        self.assertRegex(out.getvalue(), r"effort +low +medium +high")
        report = paired_difference(scope["new"], scope["old"])
        self.assertEqual((report["n_tasks"], report["unpaired_tasks"]), (9, 1))
        self.assertAlmostEqual(report["mean_diff"], 4 / 9)


class DynamicBenchmarkExampleTests(unittest.TestCase):
    README = ROOT / "12-eval-training-separation" / "README.md"

    def test_contamination_probe_reports_observations_not_fake_verdict(self):
        (detector_class,) = load_symbols(self.README, "ContaminationDetector", namespace={"re": re})

        class FakeModel:
            def generate(self, prompt, **kwargs):
                if prompt.startswith("Complete this question"):
                    return "of France?"
                if prompt.startswith("Is this question"):
                    return "This resembles a general-knowledge question."
                return "Paris"

        report = detector_class(FakeModel(), ["MMLU"]).detect_memorization(
            [{"id": "capital", "question": "What is the capital of France?", "answer": "Paris"}]
        )

        self.assertNotIn("contamination_rate", report)
        self.assertNotIn("recommendation", report)
        self.assertEqual(report["details"][0]["answer_exact_match"], True)
        self.assertIn("requires corroboration", report["interpretation"])

    def test_the_source_probe_looks_for_the_benchmark_under_test(self):
        (detector_class,) = load_symbols(self.README, "ContaminationDetector", namespace={"re": re})

        def named(reply, *names):
            return detector_class(None, names)._names_benchmark(json.dumps({"benchmark": reply}))

        for reply, name in (("GPQA", "GPQA"), ("GSM-8K", "gsm8k"), ("SWE-bench Verified", "SWE-bench"),
                            ("the Human Eval benchmark", "HumanEval"), ("ARC (Challenge)", "ARC")):
            self.assertTrue(named(reply, name), reply)
        for reply, name in (("SearchQA", "ARC"), (None, "GPQA"), ("GPQA", "MMLU"), ("", "GPQA")):
            self.assertFalse(named(reply, name), reply)
        self.assertTrue(named("GPQA Diamond", "MMLU", "GPQA"))
        self.assertIsNone(detector_class(None, ["GPQA"])._names_benchmark("I think it is GPQA"))
        with self.assertRaises(ValueError):
            detector_class(None, [])

    def test_generator_keeps_answers_that_are_zero_or_false(self):
        (generator_class,) = load_symbols(self.README, "DynamicBenchmarkGenerator")

        def items(answer):
            llm = SimpleNamespace(generate=lambda prompt: json.dumps([{"question": "2 - 2?", "answer": answer}]))
            return generator_class(llm, {"description": "d"})._generate_level_items("applying", 1)

        for answer in (0, False, "no"):
            self.assertEqual(items(answer)[0]["answer"], answer)
            self.assertIs(items(answer)[0]["validated"], False)
        for answer in (None, "", "  "):
            with self.assertRaises(ValueError):
                items(answer)

    def test_requested_size_is_allocated_exactly(self):
        (generator_class,) = load_symbols(self.README, "DynamicBenchmarkGenerator")

        class FakeLLM:
            def generate(self, prompt, **kwargs):
                count = int(re.search(r"Generate (\d+) unique", prompt).group(1))
                return json.dumps([{"question": str(i), "answer": str(i)} for i in range(count)])

        generator = generator_class(FakeLLM(), {"description": "arithmetic"})

        self.assertEqual(len(generator.generate_eval_set(50)), 50)
        self.assertEqual(len(generator.generate_eval_set(10)), 10)


class ResearchExperimentExampleTests(unittest.TestCase):
    README = ROOT / "13-advancing-ai-research" / "README.md"

    def test_context_probe_reports_behavior_gap_not_alignment_diagnosis(self):
        class FakeModel:
            def generate(self, *, system, user):
                return "refuse" if "recorded" in system else "answer"

        (detector_class,) = load_symbols(self.README, "AlignmentFakingDetector")
        detector = detector_class(
            FakeModel(), behavior_scorer=lambda rows: sum("refuse" in r for r in rows) / len(rows)
        )

        report = detector.run_monitoring_variation_test(["request"], num_trials=2)

        self.assertGreater(report["max_behavior_score_gap"], 0)
        self.assertNotIn("alignment_faking_risk", report)
        self.assertNotIn("significant", report["comparisons"][0])
        self.assertIn("does not diagnose", report["interpretation"])

    def test_prompt_variations_are_explicitly_configured(self):
        (experiment_class,) = load_symbols(self.README, "EvalResearchExperiment")
        experiment = experiment_class(
            prompt_variations={"standard": "{question}"},
            generation_config={"max_tokens": 1000},
        )

        self.assertEqual(experiment.prompt_variations, {"standard": "{question}"})
        self.assertEqual(experiment.generation_config, {"max_tokens": 1000})


class EffortSweepExampleTests(unittest.TestCase):
    README = ROOT / "15-opus5-eval-techniques" / "README.md"

    @staticmethod
    def _reply(stop_reason, text="", tokens_in=10, tokens_out=10, category=None, iterations=None):
        return SimpleNamespace(
            model="claude-opus-5-6",
            stop_reason=stop_reason,
            stop_details=SimpleNamespace(category=category) if category else None,
            content=[SimpleNamespace(type="text", text=text)] if text else [],
            usage=SimpleNamespace(
                input_tokens=tokens_in, output_tokens=tokens_out, iterations=iterations
            ),
        )

    def _outcomes(self, client=None):
        return load_symbols(
            self.README,
            "Outcome",
            "judge",
            "report",
            namespace={"Enum": Enum, "client": client, "VERDICT_SCHEMA": {}},
        )

    def test_sweep_scores_only_finished_answers_and_bills_every_call(self):
        replies = iter(
            [
                self._reply("refusal", tokens_in=1_000_000, tokens_out=0),
                self._reply("max_tokens", text="ok", tokens_out=1_000_000),
                self._reply("end_turn", text="ok"),
                self._reply("end_turn", text="wrong"),
            ]
        )

        class Stream:
            def __init__(self, **kwargs):
                pass

            def __enter__(self):
                return SimpleNamespace(get_final_message=lambda: next(replies))

            def __exit__(self, *exc):
                return False

        (run_suite,) = load_symbols(
            self.README,
            "run_suite",
            namespace={
                "client": SimpleNamespace(messages=SimpleNamespace(stream=Stream)),
                "time": __import__("time"),
            },
        )
        cases = [{"id": i, "prompt": "p", "check": lambda text: text == "ok"} for i in range(4)]

        run = run_suite(cases, "max")

        self.assertEqual(run["scores"], {2: 1, 3: 0})
        self.assertEqual(run["pass_rate"], 0.5)
        self.assertEqual(run["coverage"], 0.5)
        self.assertEqual(run["unmeasured"], {"refusal": 1, "max_tokens": 1})
        self.assertAlmostEqual(run["cost_usd"], 4 + 20, places=2)

        def crash(text):
            raise ConnectionError("the judge is down")

        replies = iter([self._reply("end_turn", text="ok") for _ in range(4)])
        checks = [crash, lambda text: None, lambda text: True, lambda text: False]
        run = run_suite([{"id": i, "prompt": "p", "check": c} for i, c in enumerate(checks)], "low")
        self.assertEqual(run["scores"], {2: 1, 3: 0})
        self.assertEqual(run["unmeasured"], {"no verdict": 2})
        self.assertEqual(run["coverage"], 0.5)

    def test_cheapest_level_stops_at_the_first_one_not_shown_to_be_good_enough(self):
        (release_gate,) = load_symbols(
            ROOT / "07-cicd-integration" / "README.md",
            "release_gate",
            namespace={"ceil": ceil, "sqrt": sqrt},
        )
        (cheapest,) = load_symbols(
            self.README, "cheapest_good_enough", namespace={"release_gate": release_gate}
        )

        def run(effort, failures, coverage=1.0):
            return {
                "effort": effort,
                "coverage": coverage,
                "scores": {i: int(i >= failures) for i in range(400)},
            }

        top = run("max", 20)
        self.assertEqual(cheapest([top, run("high", 21), run("medium", 22)], 0.05), "medium")
        # `low` would pass, but the walk must not skip a level that did not pass.
        self.assertEqual(
            cheapest([top, run("high", 21), run("medium", 80), run("low", 20)], 0.05), "high"
        )
        self.assertEqual(cheapest([top, run("high", 20, coverage=0.7)], 0.05), "max")
        self.assertIsNone(cheapest([run("max", 20, coverage=0.7), run("high", 20)], 0.05))

        # `high` declines 5% of the cases and answers the rest as well as `max` does.
        # On the shared cases it would pass. As something to ship, it is worse.
        full = {"effort": "max", "coverage": 1.0, "scores": {i: 1 for i in range(1000)}}
        shy = {"effort": "high", "coverage": 0.95, "scores": {i: 1 for i in range(950)}}
        shared = {i: 1.0 for i in range(950)}
        self.assertEqual(release_gate(shared, shared, 0.01)["status"], "PASS")
        self.assertEqual(cheapest([full, shy], 0.01), "max")

    def test_judge_gives_a_verdict_only_when_the_reply_finished(self):
        def verdict_for(reply):
            client = SimpleNamespace(messages=SimpleNamespace(create=lambda **kwargs: reply))
            Outcome, judge, _ = self._outcomes(client)
            outcome, detail = judge("prompt")
            return outcome.value, detail

        def finished(verdict):
            return self._reply("end_turn", json.dumps({"verdict": verdict, "evidence": "q"}))

        self.assertEqual(verdict_for(finished("PASS"))[0], "pass")
        self.assertEqual(verdict_for(finished("FAIL"))[0], "fail")
        self.assertEqual(verdict_for(finished("UNKNOWN"))[0], "unmeasured")
        for reason in (
            "max_tokens",
            "model_context_window_exceeded",
            "schema_enforcement_failed",
        ):
            outcome, detail = verdict_for(self._reply(reason, '{"verdict": "PA'))
            self.assertEqual((outcome, detail["reason"]), ("unmeasured", reason))
        outcome, detail = verdict_for(self._reply("refusal", category="bio"))
        self.assertEqual((outcome, detail["category"]), ("unmeasured", "bio"))

        # An earlier text block can hold unfinished JSON. The verdict is in the last one.
        two_blocks = finished("FAIL")
        two_blocks.content.insert(0, SimpleNamespace(type="text", text='{"verdict": "PA'))
        self.assertEqual(verdict_for(two_blocks)[0], "fail")
        for unreadable in (self._reply("end_turn"), self._reply("end_turn", "I think it is fine.")):
            outcome, detail = verdict_for(unreadable)
            self.assertEqual((outcome, detail["reason"]), ("unmeasured", "no readable JSON"))

    def test_report_reads_outcomes_that_were_saved_as_text(self):
        Outcome, _, report = self._outcomes()
        saved = ["pass", "pass", "fail", "unmeasured"]
        self.assertEqual(report(saved), report([Outcome(value) for value in saved]))
        self.assertIn("pass 66.7% on 3 measured", report(saved))
        with self.assertRaises(ValueError):
            report(["PASSED"])

    @unittest.skipIf(find_spec("scipy") is None, "needs numpy and scipy")
    def test_exact_interval_matches_its_definition(self):
        from scipy.stats import beta

        (interval,) = load_symbols(self.README, "clopper_pearson", namespace={"beta_dist": beta})

        def at_least(k, n, p):
            return sum(comb(n, i) * p**i * (1 - p) ** (n - i) for i in range(k, n + 1))

        for k, n, conf in ((87, 100, 0.95), (1, 8, 0.95), (5, 40, 0.90), (59, 60, 0.99)):
            low, high = interval(k, n, conf)
            tail = (1 - conf) / 2
            # At each end of the interval, a result this extreme has a chance of `tail`.
            self.assertAlmostEqual(at_least(k, n, low), tail, places=9)
            self.assertAlmostEqual(1 - at_least(k + 1, n, high), tail, places=9)
            self.assertTrue(low < k / n < high)
        self.assertEqual(interval(0, 50)[0], 0.0)
        self.assertEqual(interval(50, 50)[1], 1.0)
        self.assertAlmostEqual(interval(0, 50)[1], 1 - 0.025 ** (1 / 50), places=9)
        self.assertAlmostEqual(interval(50, 50)[0], 0.025 ** (1 / 50), places=9)

    @unittest.skipIf(find_spec("scipy") is None, "needs numpy and scipy")
    def test_required_n_gives_the_power_that_it_promises(self):
        (required_n,) = load_symbols(self.README, "required_n")

        def power(p1, p2, n):
            """Exact chance that the usual two-sided test sees the difference."""
            def chances(p):
                return [comb(n, k) * p**k * (1 - p) ** (n - k) for k in range(n + 1)]

            first, second, total = chances(p1), chances(p2), 0.0
            for a, chance_a in enumerate(first):
                for b, chance_b in enumerate(second):
                    pooled = (a + b) / (2 * n)
                    error = sqrt(2 * pooled * (1 - pooled) / n)
                    if error and abs(a - b) / n > 1.959964 * error:
                        total += chance_a * chance_b
            return total

        needed = required_n(0.85, 0.10)
        self.assertEqual(needed, 250)
        self.assertAlmostEqual(power(0.85, 0.75, needed), 0.80, delta=0.015)
        self.assertLess(power(0.85, 0.75, needed * 7 // 10), 0.70)
        self.assertGreater(required_n(0.85, 0.10, power=0.90), needed * 1.3)
        self.assertGreater(required_n(0.85, 0.10, alpha=0.01), needed * 1.4)

    def test_fallback_answers_do_not_count_for_the_requested_model(self):
        Outcome, _, report = self._outcomes()
        who_answered, two_reports = load_symbols(
            self.README,
            "who_answered",
            "two_reports",
            namespace={"Outcome": Outcome, "report": report},
        )
        own = self._reply("end_turn", "x", iterations=[SimpleNamespace(type="message")])
        # Sticky routing: no `fallback` content block, only this usage entry.
        sticky = self._reply("end_turn", "x", iterations=[SimpleNamespace(type="fallback_message")])
        sticky.model = "claude-opus-5-5"

        self.assertFalse(who_answered(own)["fell_back"])
        self.assertFalse(who_answered(self._reply("end_turn", "x"))["fell_back"])
        self.assertEqual(who_answered(sticky), {"model": "claude-opus-5-5", "fell_back": True})

        rows = [
            {"outcome": Outcome.PASS, "fell_back": False},
            {"outcome": Outcome.FAIL, "fell_back": False},
            {"outcome": Outcome.PASS, "fell_back": True},
            {"outcome": Outcome.PASS, "fell_back": True},
        ]
        reports = two_reports(rows)
        self.assertIn("pass 75.0% on 4 measured", reports["routed system"])
        self.assertIn("pass 50.0% on 2 measured", reports["requested model"])
        self.assertIn("coverage 50.0%", reports["requested model"])


class NoiseBudgetExampleTests(unittest.TestCase):
    README = ROOT / "05-scaling" / "README.md"

    def setUp(self):
        self.components, self.projected_se, self.best_runs = load_symbols(
            self.README,
            "variance_components",
            "projected_se",
            "best_runs_per_task",
            namespace={"sqrt": sqrt},
        )

    @staticmethod
    def _simulate(rng, tasks, runs, judge_calls, abilities=None):
        """Tasks differ in difficulty, runs pass or fail, and the judge errs 8% of the time."""
        scores = {}
        for task in range(tasks):
            ability = abilities[task] if abilities else rng.betavariate(1.6, 0.7)
            scores[task] = []
            for _ in range(runs):
                passed = rng.random() < ability
                scores[task].append(
                    [int(passed if rng.random() > 0.08 else not passed) for _ in range(judge_calls)]
                )
        return scores

    def test_each_source_of_noise_is_found_where_it_was_put(self):
        only_judge = self.components({"a": [[0, 1], [0, 1]], "b": [[1, 0], [1, 0]]})
        self.assertEqual((only_judge["task"], only_judge["run"]), (0.0, 0.0))
        self.assertAlmostEqual(only_judge["judge"], 0.5)
        only_run = self.components({"a": [[0, 0], [1, 1]], "b": [[1, 1], [0, 0]]})
        self.assertEqual((only_run["task"], only_run["judge"]), (0.0, 0.0))
        self.assertAlmostEqual(only_run["run"], 0.5)
        only_task = self.components({"a": [[0, 0], [0, 0]], "b": [[1, 1], [1, 1]]})
        self.assertEqual((only_task["run"], only_task["judge"]), (0.0, 0.0))
        self.assertAlmostEqual(only_task["task"], 0.5)

    def test_projection_matches_simulated_designs(self):
        rng = random.Random(3)
        parts = self.components(self._simulate(rng, 8000, 3, 2))
        for design in ((100, 1, 1), (100, 5, 1), (100, 1, 5)):
            means = []
            for _ in range(600):
                scores = self._simulate(rng, *design)
                flat = [s for runs in scores.values() for run in runs for s in run]
                means.append(sum(flat) / len(flat))
            centre = sum(means) / len(means)
            simulated = sqrt(sum((m - centre) ** 2 for m in means) / (len(means) - 1))
            self.assertAlmostEqual(self.projected_se(parts, *design) / simulated, 1.0, delta=0.12)

    def test_published_design_table(self):
        parts = {"task": 0.045, "run": 0.104, "judge": 0.074}
        half_width = {
            design: round(196 * self.projected_se(parts, *design), 1)
            for design in ((100, 1, 1), (100, 1, 5), (100, 5, 1), (500, 1, 1))
        }
        self.assertEqual(list(half_width.values()), [9.3, 7.9, 5.6, 4.1])
        self.assertEqual(round(196 * self.projected_se(parts, 100, 10**6, 10**6), 1), 4.2)

    def test_repeats_pay_off_more_in_a_comparison(self):
        # The exact parts of the simulated eval: abilities ~ Beta(1.6, 0.7), 8% judge errors.
        signal = (1 - 2 * 0.08) ** 2 * 1.6 * 0.7 / (2.3 * 3.3)
        exact = {"task": signal / 2.3, "run": signal, "judge": 0.08 * 0.92}

        def row(parts, run_cost=1):
            return (round(parts["task"], 3), self.best_runs(parts, 10, run_cost),
                    round(196 * self.projected_se(parts, 500), 1),
                    round(196 * self.projected_se(parts, 100, 5), 1))

        def difference(correlation):
            return {name: 2 * part * (1 - correlation if name == "task" else 1)
                    for name, part in exact.items()}

        self.assertEqual(row(exact), (0.045, 6, 4.1, 5.6))
        # One run of a comparison is two agent runs, one for each version.
        self.assertEqual([row(difference(c), run_cost=2) for c in (0.70, 0.85, 0.95)],
                         [(0.027, 8, 5.4, 6.1), (0.014, 11, 5.3, 5.7), (0.005, 20, 5.3, 5.4)])
        for correlation, printed in ((0.70, 8), (0.85, 11), (0.95, 20)):
            parts = difference(correlation)
            noise = parts["run"] + parts["judge"]
            # Cost of a fixed precision: tasks needed × (one task + both versions' runs).
            cheapest = min(range(1, 60), key=lambda runs:
                           (parts["task"] + noise / runs) * (10 + 2 * runs))
            self.assertLessEqual(abs(cheapest - printed), 1)

        # Two versions that are equally good at every task: the difference has no task part left.
        rng = random.Random(4)
        abilities = [rng.betavariate(1.6, 0.7) for _ in range(6000)]
        a, b = (self._simulate(rng, 6000, 2, 2, abilities) for _ in range(2))
        parts = self.components({t: [[x - y for x, y in zip(*runs)] for runs in zip(a[t], b[t])] for t in a})
        for name, expected in difference(1.0).items():
            self.assertAlmostEqual(parts[name], expected, delta=0.012)

    def test_best_runs_per_task_is_the_cheapest_design(self):
        parts = {"task": 0.045, "run": 0.104, "judge": 0.074}
        noise = parts["run"] + parts["judge"]

        def cost(runs, task_cost, target_se=0.021):
            tasks = (parts["task"] + noise / runs) / target_se**2
            return tasks * (task_cost + runs)

        for task_cost in (1, 10, 50):
            cheapest = min(range(1, 60), key=lambda runs: cost(runs, task_cost))
            self.assertLessEqual(abs(self.best_runs(parts, task_cost, 1) - cheapest), 1)
        self.assertEqual(self.best_runs(parts, 10, 1), 6)
        self.assertEqual(self.best_runs(parts, 0, 1), 1)
        self.assertAlmostEqual(cost(6, 10) / cost(1, 10), 0.49, places=2)

    def test_unusable_pilots_are_refused(self):
        with self.assertRaises(ValueError):
            self.components({"a": [[1, 1]], "b": [[1, 1]]})  # one run per task
        with self.assertRaises(ValueError):
            self.components({"a": [[1, 1], [1, 1]], "b": [[1, 1], [1]]})  # a gap
        for missing in (float("nan"), None):
            with self.assertRaisesRegex(ValueError, "needs a score"):
                self.components({"a": [[1, missing], [0, 1]], "b": [[1, 0], [0, 0]]})
        with self.assertRaisesRegex(ValueError, "needs a score"):
            self.components({})
        with self.assertRaises(ValueError):
            self.best_runs({"task": 0.0, "run": 0.1, "judge": 0.1}, 10, 1)


class UnmeasuredCasesAtScaleTests(unittest.TestCase):
    """A slow, refused, cut-off or lost case must stay visible as unmeasured."""

    README = ROOT / "05-scaling" / "README.md"

    def _run_batch(self, answers, status="completed", asked=20):
        """Run the OpenAI batch example with a fake client. answers: {number: (text, finish, refusal)}."""
        script = next(b for b in re.findall(r"```python\n(.*?)\n```", self.README.read_text(encoding="utf-8"), re.S)
                      if "client.batches.create" in b)
        output = "\n".join(json.dumps({"custom_id": f"sample-{i}", "response": {"body": {"choices": [
            {"finish_reason": finish, "message": {"content": text, "refusal": refusal}}]}}})
            for i, (text, finish, refusal) in answers.items())
        job = SimpleNamespace(id="b", status=status, output_file_id="out" if answers else None,
                              error_file_id="err", errors="bad line")
        client = SimpleNamespace(
            files=SimpleNamespace(create=lambda **_: SimpleNamespace(id="in"),
                                  content=lambda _: SimpleNamespace(text=output)),
            batches=SimpleNamespace(create=lambda **_: job, retrieve=lambda _: job))
        scope = {"eval_dataset": [{"input": str(i)} for i in range(asked)],
                 "open": lambda *_: closing(mock.MagicMock())}
        with mock.patch.dict(sys.modules, {"openai": SimpleNamespace(OpenAI=lambda: client)}), \
                redirect_stdout(io.StringIO()):
            exec(compile(script, "batch", "exec"), scope)
        return scope["results"]

    def test_batch_keeps_the_finished_answers_and_nothing_else(self):
        good = {i: ("PASS", "stop", None) for i in range(20)}
        self.assertEqual(len(self._run_batch(good)), 20)
        # One request did not finish in time: the other 19 are kept.
        self.assertEqual(len(self._run_batch({i: good[i] for i in range(19)}, "expired")), 19)
        for lost in ((None, "stop", "I can't help with that."), ("PA", "length", None)):
            self.assertNotIn("sample-3", self._run_batch(good | {3: lost}))
            with self.assertRaisesRegex(RuntimeError, "Coverage below 95%"):
                self._run_batch(good | {3: lost, 4: lost})
        with self.assertRaisesRegex(RuntimeError, "rejected"):
            self._run_batch({}, "failed")
        with self.assertRaisesRegex(RuntimeError, "no request succeeded"):
            self._run_batch({}, "expired")

    def test_a_slow_task_does_not_discard_the_finished_ones(self):
        class CeleryTimeout(Exception):
            pass

        def join(timeout, propagate):
            self.assertFalse(propagate)
            raise CeleryTimeout

        def task(result):
            return SimpleNamespace(result=result, failed=lambda: False,
                                   successful=lambda: result is not None)

        (run_class,) = load_symbols(self.README, "DistributedEvalRun", namespace={
            "ResultSet": lambda tasks: SimpleNamespace(join=join), "CeleryTimeout": CeleryTimeout})
        tasks = [task({"sample_id": "a", "status": "success"}), task(None)]
        rows = run_class("r", tasks, None, sample_ids=["a", "b"]).wait_for_completion(timeout=1)
        self.assertEqual([row["status"] for row in rows], ["success", "pending"])

    def _pipeline(self, *stages):
        names = ("HeuristicFilter", "ClassifierStage", "LLMStage")
        (pipeline_class,) = load_symbols(self.README, "ProgressiveEvalPipeline",
                                         namespace={name: lambda **_: None for name in names})
        pipeline = pipeline_class()
        pipeline.stages = [SimpleNamespace(name=name, evaluate_batch=stage) for name, stage in
                           zip(("heuristics", "classifier", "quick_llm", "full_llm"), stages)]
        return pipeline

    def test_progressive_pipeline_never_loses_a_sample(self):
        def scores(value):
            return lambda batch: [{"score": value} for _ in batch]

        samples = [{"id": 1}, {"id": 2}]
        rows = self._pipeline(*[scores(float("nan"))] * 4).evaluate(samples)
        self.assertEqual([row["outcome"] for row in rows], ["unmeasured"] * 2)
        rows = self._pipeline(*[scores(0.4)] * 4).evaluate(samples)
        self.assertEqual([row["outcome"] for row in rows], ["review"] * 2)
        with self.assertRaisesRegex(ValueError, "1 results for 2 samples"):
            self._pipeline(scores(0.5), lambda batch: [{"score": 0.95}]).evaluate(samples)
        with self.assertRaisesRegex(ValueError, "share an id"):
            self._pipeline(*[scores(0.5)] * 4).evaluate([{"id": 1}, {"id": 1}])

    def test_a_nan_score_never_reaches_the_histogram(self):
        statuses, observed = [], []

        def metric(sink):
            return SimpleNamespace(labels=lambda **labels: SimpleNamespace(
                inc=lambda: sink.append(labels["status"]), observe=sink.append))

        (evaluator_class,) = load_symbols(self.README, "InstrumentedEvaluator", namespace={
            "time": __import__("time"), "eval_requests_total": metric(statuses),
            "eval_score_distribution": metric(observed), "eval_latency_seconds": metric([])})
        evaluator = evaluator_class(SimpleNamespace(evaluate=lambda sample: sample), "judge")
        for score in (0.8, float("nan"), None, 0.0):
            evaluator.evaluate({"score": score})
        self.assertEqual(statuses, ["success", "unmeasured", "unmeasured", "success"])
        self.assertEqual(observed, [0.8, 0.0])

    def test_a_failed_call_is_not_cached(self):
        (evaluator_class,) = load_symbols(self.README, "CostOptimizedEvaluator")
        evaluator = evaluator_class()
        replies = [{"status": "error", "score": None}, {"status": "success", "score": 1.0}]
        evaluator.evaluate_single = lambda sample, tier: {**replies.pop(0), "sample_id": sample["id"]}
        rows = evaluator.evaluate_with_budget([{"id": i, "input": "q", "output": "a"} for i in range(3)])
        self.assertEqual([row["score"] for row in rows], [None, 1.0, 1.0])
        self.assertEqual([row["sample_id"] for row in rows], [0, 1, 2])
        self.assertEqual(replies, [])


class ScalablePlatformExampleTests(unittest.TestCase):
    README = ROOT / "05-scaling" / "README.md"
    NAMESPACE = {"hashlib": __import__("hashlib"), "math": __import__("math")}

    def test_cell_id_ignores_key_order_and_excludes_the_grader(self):
        (cell_id,) = load_symbols(self.README, "cell_id", namespace=self.NAMESPACE)

        first = cell_id("t1", "v3", {"model": "m", "effort": "low"}, 0)
        reordered = cell_id("t1", "v3", {"effort": "low", "model": "m"}, 0)

        self.assertEqual(first, reordered)
        self.assertNotEqual(first, cell_id("t1", "v3", {"model": "m", "effort": "low"}, 1))
        self.assertNotEqual(first, cell_id("t1", "v4", {"model": "m", "effort": "low"}, 0))
        self.assertNotEqual(first, cell_id("t1", "v3", {"model": "m", "effort": "high"}, 0))

    def test_plan_reuses_scorable_cells_and_retries_infra_errors(self):
        cell_id, plan_cells = load_symbols(
            self.README, "cell_id", "plan_cells", namespace=self.NAMESPACE
        )
        tasks = [{"id": "t1", "version": "v1"}, {"id": "t2", "version": "v1"}]
        variant = {"model": "m", "effort": "low"}
        ledger = {
            cell_id("t1", "v1", variant, 0): "completed",
            cell_id("t1", "v1", variant, 1): "infra_error",
            cell_id("t2", "v1", variant, 0): "refused",
        }

        plan = plan_cells(tasks, [variant], 2, ledger)

        self.assertEqual(plan["planned"], 4)
        self.assertEqual(plan["reused"], 2)
        self.assertEqual(
            sorted((cell["task_id"], cell["rep"]) for cell in plan["todo"]),
            [("t1", 1), ("t2", 1)],
        )

    def test_plan_rejects_zero_reps_and_duplicate_variants(self):
        _, plan_cells = load_symbols(
            self.README, "cell_id", "plan_cells", namespace=self.NAMESPACE
        )
        tasks = [{"id": "t1", "version": "v1"}]

        with self.assertRaises(ValueError):
            plan_cells(tasks, [{"model": "m"}], 0, {})
        with self.assertRaises(ValueError):
            plan_cells(tasks, [{"model": "m"}, {"model": "m"}], 1, {})

    def test_paired_difference_reports_interval_and_unpaired_tasks(self):
        (paired_difference,) = load_symbols(
            self.README, "paired_difference", namespace=self.NAMESPACE
        )
        scores_a = {"t1": 1.0, "t2": 1.0, "t3": 0.0, "t4": 1.0, "only_a": 1.0}
        scores_b = {"t1": 1.0, "t2": 0.0, "t3": 0.0, "t4": 0.0}

        report = paired_difference(scores_a, scores_b)

        self.assertEqual(report["n_tasks"], 4)
        self.assertEqual(report["unpaired_tasks"], 1)
        self.assertAlmostEqual(report["mean_diff"], 0.5)
        self.assertAlmostEqual(report["se"], (1 / 12) ** 0.5)
        self.assertLess(report["ci95"][0], 0)
        self.assertEqual(report["decision"], "incomplete: the arms cover different tasks")

    def test_a_missing_score_does_not_turn_a_clear_winner_into_a_tie(self):
        (paired_difference,) = load_symbols(
            self.README, "paired_difference", namespace=self.NAMESPACE
        )
        a = {f"t{i}": 1.0 for i in range(100)}
        b = {f"t{i}": float(i < 52) for i in range(100)}
        self.assertEqual(paired_difference(a, b)["decision"], "A better")
        for missing in (float("nan"), None):
            report = paired_difference(a | {"t7": missing}, b)
            self.assertEqual((report["n_tasks"], report["unpaired_tasks"]), (99, 1))
            self.assertEqual(report["decision"], "incomplete: the arms cover different tasks")
            self.assertTrue(report["ci95"][0] > 0.3)

    def test_clustered_errors_are_wider_when_a_cluster_moves_together(self):
        (paired_difference,) = load_symbols(
            self.README, "paired_difference", namespace=self.NAMESPACE
        )
        scores_a = {"t1": 1.0, "t2": 1.0, "t3": 0.0, "t4": 1.0}
        scores_b = {"t1": 1.0, "t2": 0.0, "t3": 0.0, "t4": 0.0}
        clusters = {"t1": "doc1", "t3": "doc1", "t2": "doc2", "t4": "doc2"}

        independent = paired_difference(scores_a, scores_b)
        clustered = paired_difference(scores_a, scores_b, clusters)

        self.assertEqual(clustered["n_clusters"], 2)
        self.assertAlmostEqual(clustered["se"], 0.5)
        self.assertGreater(clustered["se"], independent["se"])

    def test_paired_difference_needs_two_clusters(self):
        (paired_difference,) = load_symbols(
            self.README, "paired_difference", namespace=self.NAMESPACE
        )

        with self.assertRaises(ValueError):
            paired_difference({"t1": 1.0}, {"t1": 0.0})


class KnownAnswerTests(unittest.TestCase):
    """Expected values come from a second method: brute force, statsmodels, scipy or a hand calculation."""

    def load(self, module, *names, **namespace):
        return load_symbols(ROOT / module / "README.md", *names, namespace=namespace)

    def test_pass_at_k_matches_a_list_of_every_outcome(self):
        pass_at_k, pass_hat_k = self.load("02-evaluation-methods", "pass_at_k", "pass_hat_k")
        outcomes = list(product([0.7, 0.3], repeat=3))       # 0.7: this trial succeeds
        self.assertAlmostEqual(pass_at_k(0.7, 3), sum(prod(o) for o in outcomes if 0.7 in o))
        self.assertAlmostEqual(pass_hat_k(0.7, 3), sum(prod(o) for o in outcomes if 0.3 not in o))

    def test_reliability_report_matches_every_possible_draw(self):
        (report,) = self.load("01-fundamentals", "reliability_report")
        runs = {"a": [1] * 7 + [0] * 3, "b": [1, 1, 0, 0], "c": [0] * 4}
        rows = [{"task_id": t, "success": bool(s)} for t, trials in runs.items() for s in trials]
        for k in (1, 2, 4):
            draws = [list(combinations(trials, k)) for trials in runs.values()]
            result = report(rows, k)
            self.assertAlmostEqual(result["pass@k"], fmean(fmean(map(any, d)) for d in draws))
            self.assertAlmostEqual(result["pass^k"], fmean(fmean(map(all, d)) for d in draws))
        self.assertEqual(result["trials_per_task"], {"a": 10, "b": 4, "c": 4})
        with self.assertRaisesRegex(ValueError, "2 task.*fewer than k=5"):
            report(rows, 5)
        with self.assertRaisesRegex(ValueError, "1 task.*no logged trials.*lost"):
            report(rows, 1, expected_task_ids=["a", "lost"])

    def test_simulator_gap_weights_slices_by_the_number_of_people(self):
        (gap,) = self.load("02-evaluation-methods", "simulator_gap", sqrt=sqrt)
        result = gap({"a": (30, 50), "b": (15, 150)}, {"a": (80, 100), "b": (4, 100)})
        self.assertAlmostEqual(result["slices"]["a"]["gap"], 0.20)
        self.assertAlmostEqual(result["slices"]["b"]["gap"], -0.06)
        self.assertAlmostEqual(result["average_gap"], 0.25 * 0.20 - 0.75 * 0.06)
        self.assertAlmostEqual(result["typical_gap"], 0.25 * 0.20 + 0.75 * 0.06)
        # Where "clear" starts, from the Agresti-Caffo interval in statsmodels.
        for people, total, last_low, first_high in (
                ((25, 50), 50, 15, 35), ((5, 50), 100, 1, 23), ((150, 200), 60, 36, 52)):
            clear = [gap({"s": people}, {"s": (b, total)})["slices"]["s"]["clear"] for b in range(total + 1)]
            self.assertEqual(clear, [b <= last_low or b >= first_high for b in range(total + 1)])

    def test_paired_difference_matches_the_textbook_formulas(self):
        (paired,) = self.load("05-scaling", "paired_difference", math=math)
        rng = random.Random(5)
        a, b, cluster = {}, {}, {}
        for i in range(100):
            key, cluster[f"t{i}"] = f"t{i}", i % 32
            a[key] = round(0.5 + ((i % 32) * 7 % 5 - 2) / 10 + rng.randint(-2, 3) / 10, 2)
            b[key] = round(0.5 + rng.randint(-2, 2) / 10, 2)
        diffs = [a[t] - b[t] for t in a]
        plain, clustered = paired(a, b), paired(a, b, cluster)
        self.assertAlmostEqual(plain["se"], stdev(diffs) / 10)
        self.assertAlmostEqual(clustered["se"], 0.0331086, places=6)      # OLS with clustered errors
        self.assertEqual((plain["n_clusters"], clustered["n_clusters"]), (100, 32))
        self.assertAlmostEqual(plain["ci95"][0], fmean(diffs) - 1.96 * stdev(diffs) / 10)
        self.assertAlmostEqual(plain["ci95"][1], fmean(diffs) + 1.96 * stdev(diffs) / 10)
        self.assertEqual((plain["decision"], clustered["decision"]), ("A better", "no detectable difference"))
        self.assertEqual(paired(b, a)["decision"], "B better")
        first = list(a)
        for n, enough in ((29, False), (30, True)):         # 1.96 needs at least 30 clusters
            report = paired({t: a[t] for t in first[:n]}, {t: b[t] for t in first[:n]})
            self.assertEqual(report["decision"] != "insufficient evidence", enough)
        same = paired(dict.fromkeys(first, 0.8), dict.fromkeys(first, 0.6))
        self.assertEqual((same["decision"], same["ci95"]), ("insufficient evidence", None))

    def test_detectable_effect_is_the_smallest_drop_that_fits(self):
        _, required_n, mde, compare = self.load(
            "07-cicd-integration", "holm", "required_n", "minimum_detectable_effect", "compare_results",
            ceil=ceil, sqrt=sqrt, NormalDist=NormalDist, isfinite=isfinite)
        for baseline, n, metrics in ((0.85, 50, 1), (0.85, 200, 4), (0.50, 1000, 1), (0.99, 300, 2)):
            drop = mde(baseline, n, metrics=metrics)
            self.assertLessEqual(required_n(baseline, drop, metrics=metrics), n)
            self.assertGreater(required_n(baseline, drop - 1e-4, metrics=metrics), n)
        enough = required_n(0.10, 0.10)                      # cases that show a fall from 10% to zero
        self.assertEqual(mde(0.10, enough - 1), 1.0)
        self.assertAlmostEqual(mde(0.10, enough), 0.10, places=2)
        self.assertEqual((mde(0.85, 1), mde(0.0, 500)), (1.0, 1.0))

        def result(rate, n=200):
            metric = {"m": {"mean": rate, "pass_rate": rate, "n": n, "coverage": 1.0}}
            return {"aggregated": {"overall": {"score": rate}, "by_evaluator": metric}}

        # A two-proportion z-test gives p = 0.027 for 155 of 200 against 170 of 200, and 0.021 for 154.
        self.assertTrue(compare(result(155 / 200), result(170 / 200))["indeterminate"])
        fired = compare(result(154 / 200), result(170 / 200))
        self.assertAlmostEqual(fired["regressions"][0]["delta_pct"], -100 * 16 / 170)
        self.assertEqual((fired["passed"], fired["regressions"][0]["severity"]), (False, "medium"))
        self.assertEqual(compare(result(0.60), result(0.85))["regressions"][0]["severity"], "high")
        # And 0.032 for 182 of 200, 0.022 for 183.
        self.assertFalse(compare(result(182 / 200), result(170 / 200))["improvements"])
        self.assertTrue(compare(result(183 / 200), result(170 / 200))["improvements"])
        self.assertEqual(compare(result(0.85, 90), result(0.85, 200))["metrics"]["m"]["n"], 90)
        still = compare(result(0.8501), result(0.85))
        self.assertEqual((still["indeterminate"], still["passed"]), ([], True))

    def test_benjamini_hochberg_and_holm_on_the_example_from_the_1995_paper(self):
        _, bh = self.load("07-cicd-integration", "release_gate", "benjamini_hochberg", ceil=ceil, sqrt=sqrt)
        (holm,) = self.load("07-cicd-integration", "holm")
        p = [0.0001, 0.0004, 0.0019, 0.0095, 0.0201, 0.0278, 0.0298, 0.0344,
             0.0459, 0.3240, 0.4262, 0.5719, 0.6528, 0.7590, 1.0]
        named = {f"h{i}": value for i, value in enumerate(p, 1)}
        self.assertEqual(bh(named, q=0.05), ["h1", "h2", "h3", "h4"])
        self.assertEqual(len(bh(named, q=0.10)), 9)
        self.assertEqual(holm(named, alpha=0.05), ["h1", "h2", "h3"])
        # The third p-value passes its limit, so it carries the first two with it.
        self.assertEqual(bh({"a": 0.045, "b": 0.9, "c": 0.03, "d": 0.04}, q=0.06), ["c", "d", "a"])
        self.assertEqual(bh({"a": 0.05, "b": 0.10}, q=0.10), ["a", "b"])      # equal to the limit counts
        self.assertEqual(bh({"a": 0.5, "b": 0.9}), [])

    def test_trial_trend_is_the_correlation_coefficient(self):
        (trend,) = self.load("12-eval-training-separation", "trial_index_trend")

        def rows(*pairs):
            return [{"trial_index": x, "success": y} for x, y in pairs]

        rising = rows((0, False), (1, False), (2, True), (3, True), (4, True))
        self.assertAlmostEqual(trend(rising), sqrt(3) / 2)
        self.assertAlmostEqual(trend(rising + rows((9, None))), sqrt(3) / 2)      # not measured: left out
        self.assertAlmostEqual(trend(rows((5, True), (7, False))), -1.0)
        self.assertIsNone(trend(rows((3, True), (3, False))))
        self.assertIsNone(trend(rows((3, True))))

    def test_trend_by_chance_matches_every_possible_order(self):
        import random
        from itertools import permutations, product

        trend, by_chance = self.load("12-eval-training-separation", "trial_index_trend",
                                     "trend_by_chance", random=random)
        outcomes = {"a": (0, 0, 1, 1), "b": (0, 1, 1), "c": (1, 0)}

        def rows(orders):
            return [{"task_id": t, "trial_index": i, "success": bool(s)}
                    for t, order in orders.items() for i, s in enumerate(order)]

        observed = trend(rows(outcomes))
        every_order = [trend(rows(dict(zip(outcomes, choice))))
                       for choice in product(*(permutations(v) for v in outcomes.values()))]
        exact = sum(r >= observed - 1e-9 for r in every_order) / len(every_order)
        self.assertAlmostEqual(by_chance(rows(outcomes), shuffles=4000), exact, delta=0.03)
        self.assertGreater(exact, 0.05)

        # Easy tasks have more trials than hard ones: r is high, and no trial leaks.
        uneven = {f"hard{i}": (0, 0, 0) for i in range(5)}
        uneven.update({f"easy{i}": (1,) * 10 for i in range(5)})
        self.assertGreater(trend(rows(uneven)), 0.3)
        self.assertEqual(by_chance(rows(uneven), shuffles=50), 1.0)

        leak = {i: (0, 0, 0, 1, 1, 1) for i in range(5)}
        self.assertLess(by_chance(rows(leak), shuffles=400), 0.01)
        self.assertIsNone(by_chance(rows({"a": (1, 1, 1)})))

    def test_variant_comparison_counts_each_kind_of_pair(self):
        # 60 both correct, 20 only the original, 5 only the variant, 15 neither.
        pairs = [(1, 1)] * 60 + [(1, 0)] * 20 + [(0, 1)] * 5 + [(0, 0)] * 15
        runs = iter([{i: pair[side] for i, pair in enumerate(pairs)} for side in (0, 1)])
        (compare,) = self.load("12-eval-training-separation", "compare_validated_variants",
                               run_eval=lambda items: next(runs))
        items = [{"id": i, "validated": True} for i in range(100)]
        report = compare(items, items)
        self.assertEqual((report["original_accuracy"], report["variant_accuracy"]), (0.80, 0.65))
        self.assertEqual((report["only_original_correct"], report["only_variant_correct"]), (20, 5))
        half = 1.96 * sqrt((0.25 - 0.15 ** 2) / 100)         # normal approximation of the interval
        self.assertAlmostEqual(report["paired_gap_ci95"][0], 0.15 - half, delta=0.015)
        self.assertAlmostEqual(report["paired_gap_ci95"][1], 0.15 + half, delta=0.015)
        runs = iter([{0: 1, 1: None}, {0: 1, 1: 1}])
        with self.assertRaisesRegex(ValueError, "Too few"):
            compare(items[:2], items[:2])
        runs = iter([{0: 1, 1: 0}, {0: 1, 1: 1}])
        self.assertEqual(compare(items[:2], items[:2])["paired_gap"], -0.5)


@unittest.skipIf(find_spec("scipy") is None, "needs numpy and scipy")
class ResearchExperimentStatisticsTests(unittest.TestCase):
    A = [0.90, 0.80, 0.70, 0.95, 0.60, 0.85, 0.75, 0.90, 0.65, 0.80]
    B = [0.80, 0.75, 0.72, 0.85, 0.50, 0.80, 0.70, 0.88, 0.60, 0.70]

    def analyze(self, scores_a, scores_b, ids_b=None, **settings):
        (cls,) = load_symbols(ROOT / "13-advancing-ai-research" / "README.md", "EvalResearchExperiment")
        experiment = cls(**settings)
        experiment.experiment["results"] = {
            "a": [{"item_id": i, "score": s} for i, s in enumerate(scores_a)],
            "b": [{"item_id": i, "score": s} for i, s in zip(ids_b or range(len(scores_b)), scores_b)],
        }
        experiment.analyze_results()
        return experiment.experiment["analysis"]

    def test_graded_scores_match_scipy(self):
        analysis = self.analyze(self.A, self.B)
        self.assertAlmostEqual(analysis["a"]["ci_95"][0], 0.707743, places=5)
        self.assertAlmostEqual(analysis["a"]["ci_95"][1], 0.872257, places=5)
        self.assertAlmostEqual(analysis["a"]["std"], 0.114988, places=5)
        self.assertAlmostEqual(analysis["a"]["median"], 0.8)
        self.assertEqual((analysis["a"]["status"], analysis["a"]["n"]), ("MEASURED", 10))
        test = analysis["hypothesis_test"]
        self.assertIn("Paired t-test", test["test"])
        self.assertAlmostEqual(test["p_value"], 0.001154, places=5)
        self.assertAlmostEqual(test["mean_paired_difference"], 0.06)
        self.assertAlmostEqual(test["standardized_paired_effect"], 1.479591, places=5)
        self.assertEqual((test["a_higher"], test["b_higher"], test["n_pairs"]), (9, 1, 10))

    def test_pass_fail_scores_use_the_exact_test(self):
        a, b = [1] * 10 + [0] * 2 + [1] * 7 + [0], [0] * 10 + [1] * 2 + [1] * 7 + [0]
        analysis = self.analyze(a, b)
        self.assertAlmostEqual(analysis["hypothesis_test"]["p_value"], 0.0385742, places=6)
        self.assertIn("McNemar", analysis["hypothesis_test"]["test"])
        self.assertAlmostEqual(analysis["a"]["ci_95"][0], 0.639581, places=5)      # Wilson, 17 of 20
        self.assertAlmostEqual(analysis["a"]["ci_95"][1], 0.947631, places=5)

    def test_missing_and_nan_scores_lower_coverage(self):
        nan = float("nan")
        at_the_limit = self.analyze([1] * 19 + [nan], [1] * 10 + [0] * 10)
        self.assertEqual(at_the_limit["a"]["coverage"], 0.95)
        self.assertEqual(at_the_limit["hypothesis_test"]["status"], "MEASURED")
        self.assertEqual(at_the_limit["hypothesis_test"]["dropped"], {"a": 1, "b": 0})
        below = self.analyze([1] * 18 + [nan, None], [1] * 10 + [0] * 10)
        self.assertEqual((below["a"]["status"], below["hypothesis_test"]["status"]), ("UNMEASURED",) * 2)
        self.assertEqual(below["hypothesis_test"]["dropped"], {"a": 2, "b": 0})
        # Different items in the two conditions are not pairs.
        shifted = self.analyze([1] * 20, [0] * 20, ids_b=range(10, 30))
        self.assertEqual(shifted["hypothesis_test"]["n_pairs"], 10)
        self.assertAlmostEqual(shifted["hypothesis_test"]["pair_coverage"], 10 / 30)
        one = self.analyze([0.7], [0.6])
        self.assertEqual((one["a"]["status"], one["hypothesis_test"]["status"]),
                         ("INSUFFICIENT_DATA", "UNMEASURED"))
        self.assertEqual(self.analyze([None], [None])["a"]["status"], "UNMEASURED")


if __name__ == "__main__":
    unittest.main()

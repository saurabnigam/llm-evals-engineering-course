"""Regression checks for copyable examples used across the course.

Each test extracts the named function or class from its Markdown source so the
README remains the source of truth.
"""

from __future__ import annotations

import ast
from collections import Counter, defaultdict
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum
import json
from math import ceil, comb, exp, log, sqrt
from pathlib import Path
import random
import re
import sqlite3
from statistics import NormalDist
import sys
from types import SimpleNamespace
from typing import Dict, List, Optional
import unittest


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


class ReplayExampleTests(unittest.TestCase):
    README = ROOT / "06-feedback-loops" / "README.md"

    def setUp(self):
        (release_gate,) = load_symbols(
            ROOT / "07-cicd-integration" / "README.md",
            "release_gate",
            namespace={"ceil": ceil, "sqrt": sqrt},
        )
        self.RecordedTools, self.decide = load_symbols(
            self.README,
            "RecordedTools",
            "replay_decision",
            namespace={"release_gate": release_gate},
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
        # Too few cases to show that the replay is faithful.
        self.assertEqual(self.decide(self._cases(8, 8, 8, n=50), 0.05), "NOT FAITHFUL")

    def test_real_drops_block_and_gaps_are_unmeasured(self):
        self.assertEqual(self.decide(self._cases(150, 150, 260), 0.05), "BLOCK")
        self.assertEqual(self.decide(self._cases(150, 150, 150, missing=60), 0.05), "UNMEASURED")
        self.assertEqual(self.decide({}, 0.05), "UNMEASURED")


class DataAgentExampleTests(unittest.TestCase):
    README = ROOT / "08-case-studies" / "README.md"

    def _sql(self):
        return load_symbols(
            self.README,
            "same_rows",
            "grade_sql",
            "missed_mistakes",
            namespace={"sqlite3": sqlite3, "Counter": Counter, "closing": closing},
        )

    def _example(self):
        """Run the published example fence, with the published grader in scope."""
        _, grade_sql, missed_mistakes = self._sql()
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

    def test_row_comparison(self):
        same_rows, _, _ = self._sql()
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

    def test_one_wrong_table_spreads_down_the_chain(self):
        pipeline_scores, _ = load_symbols(self.README, "pipeline_scores", "classify_blame")
        right = dict.fromkeys(self.PARENTS, True)
        right["int_paid"] = False
        scores = pipeline_scores(self.PARENTS, right)
        self.assertEqual(round(scores["each table alone"], 2), 0.83)
        self.assertEqual(round(scores["in the chain"], 2), 0.33)
        self.assertEqual(scores["fix first"], ["int_paid"])

    def test_blame_is_split_by_distance_from_the_cause(self):
        _, classify = load_symbols(self.README, "pipeline_scores", "classify_blame")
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
        found, _, _ = audit_graders({"no bad": (bool, ["x"], []), "no good": (bool, [], [""])})
        self.assertEqual(found["not audited"], ["no bad", "no good"])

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

    def test_aggregation_reports_sample_size_and_empty_coverage(self):
        (runner_class,) = load_symbols(self.README, "EvalRunner")
        runner = runner_class.__new__(runner_class)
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

    def test_a_crashed_evaluator_does_not_raise_the_overall_score(self):
        (runner_class,) = load_symbols(self.README, "EvalRunner")
        runner = runner_class.__new__(runner_class)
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
            namespace={"ceil": ceil, "sqrt": sqrt, "NormalDist": NormalDist},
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

    def test_release_gate_does_not_pass_a_tiny_suite_or_mismatched_cases(self):
        release_gate, *_ = self._gate_rules()
        same = {i: 1.0 for i in range(5)}

        self.assertEqual(release_gate(same, same, margin=0.05)["status"], "UNRESOLVED")
        with self.assertRaisesRegex(ValueError, "same cases"):
            release_gate(same, {0: 1.0}, margin=0.05)
        with self.assertRaisesRegex(ValueError, "same cases"):
            release_gate({}, {}, margin=0.05)

    def test_benjamini_hochberg_keeps_leads_that_holm_drops(self):
        _, benjamini_hochberg, _ = self._gate_rules()
        holm, *_ = self._comparison()
        p_values = {f"m{i}": 0.5 + i / 100 for i in range(19)} | {"accuracy": 0.004}

        self.assertEqual(benjamini_hochberg(p_values), ["accuracy"])
        self.assertEqual(holm(p_values, alpha=0.05), [])

    def test_early_stop_needs_evidence_and_ignores_balanced_flips(self):
        *_, early_stop = self._gate_rules()

        self.assertFalse(early_stop(0, 0)[0])
        self.assertFalse(early_stop(30, 30)[0])
        self.assertFalse(early_stop(0, 40)[0])
        self.assertTrue(early_stop(12, 0)[0])
        self.assertTrue(early_stop(5000, 100)[0])

    def test_inspect_gate_stops_when_a_case_was_not_measured(self):
        def log(status="success", **sample):
            sample = {"id": 1, "error": None, "scores": {"match": SimpleNamespace(value="C")}} | sample
            return SimpleNamespace(
                status=status,
                eval=SimpleNamespace(task="qa"),
                samples=[SimpleNamespace(**sample)],
            )

        def scores(*logs, scorer="match"):
            (case_scores,) = load_symbols(
                self.README,
                "case_scores",
                namespace={
                    "sys": sys,
                    "list_eval_logs": lambda folder: [
                        SimpleNamespace(name=f"{folder}/{i}.eval", log=item) for i, item in enumerate(logs)
                    ],
                    "read_eval_log": lambda info: info.log,
                    "value_to_float": lambda: {"C": 1.0, "I": 0.0}.get,
                },
            )
            return case_scores("logs", scorer)

        wrong = {"match": SimpleNamespace(value="I")}
        self.assertEqual(scores(log(), log(scores=wrong)), {("qa", 1): 0.5})
        for logs in ([], [log(status="error")], [log(scores=None)], [log(error="timeout")]):
            with self.assertRaisesRegex(SystemExit, "UNMEASURED"):
                scores(*logs)
        with self.assertRaisesRegex(SystemExit, "UNMEASURED"):
            scores(log(), scorer="mtach")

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
        self.quality, _, self.ppi, self.rogan_gladen = load_symbols(
            self.README,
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
        self.assertTrue(all(s["clear"] for s in result["slices"].values()))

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
        self.assertIsNone(verdict([True, None]))
        self.assertIsNone(verdict([]))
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


class DynamicBenchmarkExampleTests(unittest.TestCase):
    README = ROOT / "12-eval-training-separation" / "README.md"

    def test_contamination_probe_reports_observations_not_fake_verdict(self):
        (detector_class,) = load_symbols(self.README, "ContaminationDetector")

        class FakeModel:
            def generate(self, prompt, **kwargs):
                if prompt.startswith("Complete this question"):
                    return "of France?"
                if prompt.startswith("Is this question"):
                    return "This resembles a general-knowledge question."
                return "Paris"

        report = detector_class(FakeModel()).detect_memorization(
            [{"id": "capital", "question": "What is the capital of France?", "answer": "Paris"}]
        )

        self.assertNotIn("contamination_rate", report)
        self.assertNotIn("recommendation", report)
        self.assertEqual(report["details"][0]["answer_exact_match"], True)
        self.assertIn("requires corroboration", report["interpretation"])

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
    def _simulate(rng, tasks, runs, judge_calls):
        """Tasks differ in difficulty, runs pass or fail, and the judge errs 8% of the time."""
        scores = {}
        for task in range(tasks):
            ability = rng.betavariate(1.6, 0.7)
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
        parts = {"task": 0.046, "run": 0.104, "judge": 0.074}
        half_width = {
            design: round(196 * self.projected_se(parts, *design), 1)
            for design in ((100, 1, 1), (100, 1, 5), (100, 5, 1), (500, 1, 1))
        }
        self.assertEqual(list(half_width.values()), [9.3, 8.0, 5.6, 4.1])
        self.assertEqual(round(196 * self.projected_se(parts, 100, 10**6, 10**6), 1), 4.2)

    def test_best_runs_per_task_is_the_cheapest_design(self):
        parts = {"task": 0.046, "run": 0.104, "judge": 0.074}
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
        with self.assertRaises(ValueError):
            self.best_runs({"task": 0.0, "run": 0.1, "judge": 0.1}, 10, 1)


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


if __name__ == "__main__":
    unittest.main()

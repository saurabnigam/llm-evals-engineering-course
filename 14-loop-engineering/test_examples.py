"""Executable checks for the Python examples in Module 14.

The chapter is the source of truth: tests extract named functions from its
Python fences and exercise the code learners are asked to copy.
"""

from __future__ import annotations

import ast
from collections import Counter
from dataclasses import dataclass, field
from fractions import Fraction
import hashlib
import json
from math import log
from pathlib import Path
import re
from statistics import mean
import time
from types import SimpleNamespace
from typing import Callable
import unittest


README = Path(__file__).with_name("README.md")


def load_example_symbols(*names: str):
    """Compile named functions or classes directly from one Python fence."""
    markdown = README.read_text(encoding="utf-8")
    for block in re.findall(r"```python\n(.*?)```", markdown, flags=re.DOTALL):
        tree = ast.parse(block)
        selected = [
            node for node in tree.body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
            and node.name in names
        ]
        if len(selected) == len(names):
            namespace = {
                "Any": object,
                "Callable": Callable,
                "Counter": Counter,
                "LoopResult": object,
                "dataclass": dataclass,
                "field": field,
                "hashlib": hashlib,
                "log": log,
                "mean": mean,
                "time": time,
            }
            module = ast.Module(body=selected, type_ignores=[])
            exec(compile(module, README, "exec"), namespace)
            return tuple(namespace[name] for name in names)
    raise AssertionError(f"Python examples {names!r} were not found together in {README}")


def load_example_function(name: str):
    return load_example_symbols(name)[0]


def attempt(score: float = 1.0, passed: bool | None = False):
    return SimpleNamespace(
        passed=passed,
        input_tokens=1_000,
        cache_read_tokens=0,
        cache_creation_5m_tokens=0,
        cache_creation_1h_tokens=0,
        output_tokens=100,
        score=score,
    )


def result(outcome: str, accepted_at: int | None, attempts: int):
    return SimpleNamespace(
        outcome=outcome,
        accepted_at=accepted_at,
        attempts=[
            attempt(passed=None if outcome in ("unmeasured", "error") and i == attempts else i == accepted_at)
            for i in range(1, attempts + 1)
        ],
        cost_usd=0.01 * attempts,
    )


class VerifierAsymmetryExampleTests(unittest.TestCase):
    def test_tpr_must_exceed_fpr_to_improve_accepted_precision(self):
        """The worked condition must distinguish useful and inverted gates."""
        loop_quality = load_example_function("loop_quality")

        useful = loop_quality(p_generate=0.70, tpr=0.55, fpr=0.35, k=3)
        inverted = loop_quality(p_generate=0.70, tpr=0.25, fpr=0.40, k=3)

        self.assertGreater(useful["precision_of_accepted"], 0.70)
        self.assertLess(inverted["precision_of_accepted"], 0.70)

    def test_loop_quality_matches_a_list_of_every_path(self):
        loop_quality = load_example_function("loop_quality")
        # One attempt: (good output?, accepted?, probability) for p=0.7, TPR 0.9, FPR 0.2.
        attempt = [(1, 1, 0.7 * 0.8), (1, 0, 0.7 * 0.2), (0, 1, 0.3 * 0.1), (0, 0, 0.3 * 0.9)]
        paths, good, bad, attempts = [1.0], 0.0, 0.0, 0.0
        for _ in range(3):
            attempts += sum(paths)                    # paths that are still in the loop
            good += sum(p * q for p in paths for ok, accepted, q in attempt if ok and accepted)
            bad += sum(p * q for p in paths for ok, accepted, q in attempt if accepted and not ok)
            paths = [p * q for p in paths for _, accepted, q in attempt if not accepted]

        result = loop_quality(p_generate=0.7, tpr=0.9, fpr=0.2, k=3)
        self.assertAlmostEqual(result["accepted_good"], good)
        self.assertAlmostEqual(result["accepted_bad"], bad)
        self.assertAlmostEqual(result["unresolved"], sum(paths))
        self.assertAlmostEqual(result["expected_attempts"], attempts)
        self.assertAlmostEqual(result["precision_of_accepted"], good / (good + bad))

        nothing_accepted = loop_quality(p_generate=0.7, tpr=1.0, fpr=1.0, k=4)
        self.assertEqual((nothing_accepted["expected_attempts"], nothing_accepted["unresolved"]), (4, 1.0))
        self.assertEqual(nothing_accepted["precision_of_accepted"], 0.0)

    def test_reviewer_refusal_blocks_without_claiming_refutation(self):
        adversarially_verify = load_example_function("adversarially_verify")
        adversarially_verify.__globals__.update({
            "MODEL": "test-model",
            "REFUTE_SCHEMA": {},
            "client": SimpleNamespace(
                messages=SimpleNamespace(
                    create=lambda **kwargs: SimpleNamespace(stop_reason="refusal")
                )
            ),
        })

        report = adversarially_verify("claim", n=1)

        self.assertEqual(report["status"], "UNMEASURED")
        self.assertEqual(report["coverage"], 0.0)
        self.assertEqual(report["reviews"][0]["verdict"], "UNKNOWN")

    def test_one_measured_refutation_is_a_veto(self):
        verdicts, prompts = iter(["NOT_REFUTED", "REFUTED", "NOT_REFUTED"]), []

        def create(**kwargs):
            prompts.append(kwargs["messages"][0]["content"])
            body = json.dumps({"verdict": next(verdicts), "evidence": "e"})
            return SimpleNamespace(
                stop_reason="end_turn", content=[SimpleNamespace(type="text", text=body)]
            )

        adversarially_verify = load_example_function("adversarially_verify")
        adversarially_verify.__globals__.update({
            "MODEL": "test-model",
            "REFUTE_SCHEMA": {},
            "json": json,
            "client": SimpleNamespace(messages=SimpleNamespace(create=create)),
        })

        self.assertEqual(adversarially_verify("the claim", evidence="the log")["status"], "FAIL")
        self.assertEqual(len(prompts), 3)
        for lens, prompt in zip(("correctness", "security", "does-it-actually-reproduce"), prompts):
            self.assertIn(f"through the {lens} lens. ", prompt)
            self.assertIn("<claim>the claim</claim>\n<evidence>the log</evidence>\n", prompt)
        with self.assertRaises(ValueError):
            adversarially_verify("claim", n=4)
        for replies, status, coverage in ((["NOT_REFUTED"] * 3, "PASS", 1.0),
                                          # A missing verdict must not hide a measured refutation.
                                          (["REFUTED", "UNKNOWN", "NOT_REFUTED"], "FAIL", 2 / 3),
                                          (["NOT_REFUTED", "UNKNOWN", "NOT_REFUTED"], "UNMEASURED", 2 / 3),
                                          # The model can change the capitals. Another word is no verdict.
                                          (["Not_refuted", "Refuted", "Not_refuted"], "FAIL", 1.0),
                                          (["Not_refuted", "not_refuted", "NOT_REFUTED"], "PASS", 1.0),
                                          (["NOT_REFUTED", "CONFIRMED", "NOT_REFUTED"], "UNMEASURED", 2 / 3)):
            verdicts = iter(replies)
            report = adversarially_verify("claim")
            self.assertEqual((report["status"], report["coverage"]), (status, coverage))

    def test_review_is_read_from_the_last_text_block(self):
        def text(body):
            return SimpleNamespace(type="text", text=body)

        def verify(*blocks, stop="end_turn"):
            function = load_example_function("adversarially_verify")
            reply = SimpleNamespace(stop_reason=stop, content=list(blocks))
            function.__globals__.update({
                "MODEL": "test-model", "REFUTE_SCHEMA": {}, "json": json,
                "client": SimpleNamespace(
                    messages=SimpleNamespace(create=lambda **kwargs: reply)),
            })
            return function("claim", n=1)["status"]

        final = text(json.dumps({"verdict": "REFUTED", "evidence": "e"}))
        self.assertEqual(verify(text('{"verdict": "NOT_REF'), final), "FAIL")
        self.assertEqual(verify(), "UNMEASURED")
        self.assertEqual(verify(final, stop="max_tokens"), "UNMEASURED")


class LoopMetricsExampleTests(unittest.TestCase):
    def test_marginal_yield_uses_only_runs_that_reached_the_attempt(self):
        """An early-exhausted run must not dilute attempt 2's conversion rate."""
        loop_metrics = load_example_function("loop_metrics")
        runs = [
            result("accepted", accepted_at=1, attempts=1),
            result("accepted", accepted_at=2, attempts=2),
            result("exhausted", accepted_at=None, attempts=1),
        ]

        metrics = loop_metrics(runs, k=2)

        self.assertAlmostEqual(metrics["accepted_by_k"], 2 / 3)
        self.assertEqual(metrics["accepted_at"], {1: 1 / 3, 2: 1 / 3})
        self.assertEqual(metrics["reached_attempt"], {1: 1.0, 2: 1 / 3})
        self.assertEqual(metrics["marginal_yield"][2], 1.0)

    def test_an_outage_is_not_a_failed_attempt(self):
        loop_metrics = load_example_function("loop_metrics")
        runs = [result("accepted", 2, 2)] * 5 + [result("error", None, 2)] * 5
        metrics = loop_metrics(runs, k=2)
        self.assertEqual(metrics["reached_attempt"][2], 1.0)
        self.assertEqual(metrics["marginal_yield"], {1: 0.0, 2: 1.0})
        self.assertEqual(metrics["accepted_by_k"], 0.5)      # a lower bound: 5 runs have no verdict
        self.assertEqual(metrics["error_rate"], 0.5)

        silent = loop_metrics([result("unmeasured", None, 1)] * 4, k=1)
        self.assertIsNone(silent["marginal_yield"][1])
        with self.assertRaisesRegex(ValueError, "no runs"):
            loop_metrics([], k=3)

    def test_metrics_include_preflight_exhaustion_with_zero_attempts(self):
        """Budget-blocked runs belong in rates even though they have no attempt 1."""
        loop_metrics = load_example_function("loop_metrics")
        runs = [
            result("accepted", accepted_at=1, attempts=1),
            result("exhausted", accepted_at=None, attempts=0),
        ]

        metrics = loop_metrics(runs, k=1)

        self.assertEqual(metrics["n"], 2)
        self.assertEqual(metrics["accepted_by_k"], 0.5)
        self.assertEqual(metrics["mean_attempts"], 0.5)

    def test_accepted_by_k_excludes_acceptances_after_k(self):
        """A later success must not be credited to an earlier attempt budget."""
        loop_metrics = load_example_function("loop_metrics")
        runs = [
            result("accepted", accepted_at=1, attempts=1),
            result("accepted", accepted_at=3, attempts=3),
        ]

        metrics = loop_metrics(runs, k=2)

        self.assertEqual(metrics["accepted_by_k"], 0.5)
        self.assertEqual(metrics["accepted_at"], {1: 0.5, 2: 0.0})

    def test_rates_and_costs_worked_out_by_hand(self):
        """Six runs: two accepted, and one of each way to stop without an accepted output."""
        loop_metrics = load_example_function("loop_metrics")
        runs = [result("accepted", 1, 1), result("accepted", 2, 2), result("oscillated", None, 3),
                result("no_progress", None, 2), result("unmeasured", None, 1), result("error", None, 1)]

        metrics = loop_metrics(runs, k=3)

        for rate in ("oscillation_rate", "no_progress_rate", "unmeasured_rate", "error_rate"):
            self.assertAlmostEqual(metrics[rate], 1 / 6)
        self.assertAlmostEqual(metrics["accepted_by_k"], 2 / 6)
        self.assertAlmostEqual(metrics["mean_attempts"], 10 / 6)
        # Ten attempts at $0.01 bought two accepted outputs.
        self.assertAlmostEqual(metrics["cost_per_accepted"], 0.05)
        # One first attempt: 1,000 input tokens at $5 and 100 output tokens at $25 per million.
        self.assertAlmostEqual(metrics["loop_tax"], (0.10 / 6) / (0.005 + 0.0025))
        # Attempt 1: six runs reached it, four have a verdict, one was accepted.
        self.assertEqual(metrics["marginal_yield"], {1: 1 / 4, 2: 1 / 3, 3: 0.0})
        self.assertEqual(metrics["reached_attempt"], {1: 1.0, 2: 0.5, 3: 1 / 6})
        self.assertEqual(loop_metrics(runs[2:], k=1)["cost_per_accepted"], float("inf"))
        self.assertIsNone(loop_metrics([result("exhausted", None, 0)], k=1)["loop_tax"])

    def test_every_token_price_is_in_the_loop_tax(self):
        loop_metrics = load_example_function("loop_metrics")
        first = SimpleNamespace(passed=True, score=1.0, input_tokens=1_000, cache_read_tokens=2_000,
                                cache_creation_5m_tokens=400, cache_creation_1h_tokens=100,
                                output_tokens=200, verifier_cost_usd=0.0065)
        run = SimpleNamespace(outcome="accepted", accepted_at=1, attempts=[first], cost_usd=0.042)
        one_attempt = 0.005 + 0.001 + 0.0025 + 0.001 + 0.005 + 0.0065      # = $0.021
        self.assertAlmostEqual(loop_metrics([run], k=1)["loop_tax"], 0.042 / one_attempt)

    def test_a_revision_that_made_the_work_worse_is_counted(self):
        loop_metrics = load_example_function("loop_metrics")

        def rate(*runs):
            rows = [result("exhausted", None, len(scores)) for scores in runs]
            for row, scores in zip(rows, runs):
                for one, score in zip(row.attempts, scores):
                    one.score = score
            return loop_metrics(rows, k=1)["regression_rate"]

        self.assertEqual(rate([0.8, 0.9, 0.5], [0.5, 0.5], [0.4, 0.6], [0.9]), 1 / 3)
        self.assertEqual(rate([0.8, 0.5], [float("nan"), 0.5], [0.9, None], [None, 0.1]), 1.0)
        self.assertIsNone(rate([0.9], [float("nan"), 0.5]))


class LoopResultExampleTests(unittest.TestCase):
    def test_observability_emits_one_run_row_and_one_row_per_attempt(self):
        """Adding retries must add rows, not ever-wider blocked_by_N columns."""
        Attempt, LoopResult = load_example_symbols("Attempt", "LoopResult")
        attempts = [
            Attempt(1, "draft", False, "grounding", "cite source", 0.4,
                    1_000, 100, 25, "hash-1", cache_read_tokens=800),
            Attempt(2, "revision", True, None, "", 0.9,
                    1_100, 120, 30, "hash-2", cache_read_tokens=900),
        ]
        loop_result = LoopResult(
            run_id="run-1", attempts=attempts, outcome="accepted", accepted_at=2
        )

        run_row, attempt_rows = loop_result.to_rows()

        self.assertEqual(run_row["run_id"], "run-1")
        self.assertEqual(run_row["attempts"], 2)
        self.assertNotIn("blocked_by_1", run_row)
        self.assertEqual([row["attempt_index"] for row in attempt_rows], [1, 2])
        self.assertEqual(attempt_rows[0]["blocked_by"], "grounding")
        self.assertEqual(attempt_rows[0]["cache_read_tokens"], 800)
        self.assertAlmostEqual(loop_result.cost_usd, 0.01685)

    def test_run_loop_records_cache_usage_returned_by_generator(self):
        """The callback contract must carry every token category used for cost."""
        Attempt, LoopResult, run_loop = load_example_symbols(
            "Attempt", "LoopResult", "run_loop"
        )

        loop_result = run_loop(
            run_id="run-cache",
            generate=lambda critique: ("answer", 1_000, 800, 200, 100, 100),
            verify=lambda output: {
                "passed": True,
                "blocked_by": None,
                "critique": "",
                "score": 1.0,
            },
        )

        self.assertEqual(loop_result.attempts[0].cache_read_tokens, 800)
        self.assertEqual(loop_result.attempts[0].cache_creation_5m_tokens, 200)
        self.assertEqual(loop_result.attempts[0].cache_creation_1h_tokens, 100)
        self.assertAlmostEqual(loop_result.cost_usd, 0.01015)

    def test_cost_includes_cache_writes_at_each_ttl(self):
        """Cold or refreshed caches must not disappear from loop cost."""
        Attempt, LoopResult = load_example_symbols("Attempt", "LoopResult")
        cached_attempt = Attempt(
            1, "answer", True, None, "", 1.0,
            1_000, 100, 25, "hash-cache-write",
            cache_read_tokens=800,
            cache_creation_5m_tokens=200,
            cache_creation_1h_tokens=100,
        )
        loop_result = LoopResult(
            run_id="run-cache-write",
            attempts=[cached_attempt],
            outcome="accepted",
            accepted_at=1,
        )

        self.assertAlmostEqual(loop_result.cost_usd, 0.01015)
        _, attempt_rows = loop_result.to_rows()
        self.assertEqual(attempt_rows[0]["cache_creation_5m_tokens"], 200)
        self.assertEqual(attempt_rows[0]["cache_creation_1h_tokens"], 100)

    def test_run_loop_does_not_start_attempt_without_reserved_budget(self):
        """A hard ceiling must be checked before generation spends the money."""
        Attempt, LoopResult, run_loop = load_example_symbols(
            "Attempt", "LoopResult", "run_loop"
        )
        calls = 0

        def generate(critique):
            nonlocal calls
            calls += 1
            return "answer", 1_000, 0, 0, 0, 100

        loop_result = run_loop(
            run_id="run-budget",
            generate=generate,
            verify=lambda output: {"passed": True},
            cost_ceiling_usd=0.01,
            attempt_cost_reserve_usd=0.02,
        )

        self.assertEqual(calls, 0)
        self.assertEqual(loop_result.outcome, "exhausted")
        self.assertEqual(loop_result.attempts, [])

    def test_rejected_verdict_requires_a_blocker_reason(self):
        """A bare False verdict cannot support retry or failure analysis."""
        Attempt, LoopResult, run_loop = load_example_symbols(
            "Attempt", "LoopResult", "run_loop"
        )

        with self.assertRaisesRegex(ValueError, "blocked_by"):
            run_loop(
                run_id="run-unlabeled-rejection",
                generate=lambda critique: ("answer", 1_000, 0, 0, 0, 100),
                verify=lambda output: {"passed": False},
            )


class LoopOutcomeExampleTests(unittest.TestCase):
    @staticmethod
    def run_with(verify):
        _, _, run_loop = load_example_symbols("Attempt", "LoopResult", "run_loop")
        outputs = iter(["one", "two", "three"])
        return run_loop("r", lambda critique: (next(outputs), 1_000, 0, 0, 0, 100), verify)

    def test_the_critique_reaches_the_next_attempt_and_a_failed_run_reaches_a_person(self):
        _, _, run_loop = load_example_symbols("Attempt", "LoopResult", "run_loop")
        seen, escalated = [], []

        def generate(critique):
            seen.append(critique)
            return f"draft {len(seen)}", 1_000, 0, 0, 0, 100

        def run(accept, **options):
            seen.clear()
            return run_loop("r", generate, lambda output: {
                "passed": output == accept, "blocked_by": output, "critique": f"repair {output}",
                "score": len(seen) / 10}, escalate=escalated.append, **options)

        done = run("draft 2")
        self.assertEqual(seen, [None, "repair draft 1"])
        self.assertEqual((done.outcome, done.accepted_at), ("accepted", 2))
        self.assertEqual([attempt.score for attempt in done.attempts], [0.1, 0.2])
        self.assertEqual((escalated, done.escalated), ([], False))
        failed = run("never", max_attempts=4)
        self.assertEqual((failed.outcome, len(failed.attempts), failed.escalated), ("exhausted", 4, True))
        self.assertEqual(escalated, [failed])

    def test_a_cost_that_is_not_an_amount_cannot_switch_the_ceiling_off(self):
        for cost in (float("nan"), float("inf"), -0.01, "0.05"):
            run = self.run_with(lambda output, cost=cost: {"passed": True, "cost_usd": cost})
            self.assertEqual((run.outcome, len(run.attempts)), ("error", 1), cost)
            self.assertAlmostEqual(run.cost_usd, 0.0075)
        run = self.run_with(lambda output: {"passed": True, "cost_usd": None})      # no model was called
        self.assertEqual((run.outcome, run.cost_usd), ("accepted", 0.0075))

    def test_a_rejection_from_numpy_needs_a_reason_too(self):
        class NumpyFalse:                            # np.False_ equals False, but it is another object
            def __eq__(self, other):
                return other is False

            def __bool__(self):
                return False

        with self.assertRaisesRegex(ValueError, "blocked_by"):
            self.run_with(lambda output: {"passed": NumpyFalse()})
        run = self.run_with(lambda output: {"passed": NumpyFalse(), "blocked_by": "tone"})
        self.assertEqual((run.outcome, len(run.attempts)), ("no_progress", 2))

    def test_unmeasured_verdict_stops_the_loop_without_a_rejection(self):
        result = self.run_with(lambda o: {"passed": None, "blocked_by": "unmeasured_faithfulness"})

        self.assertEqual(result.outcome, "unmeasured")
        self.assertEqual(len(result.attempts), 1)

    def test_only_a_real_verdict_can_accept_an_output(self):
        for reply in (None, {}, {"passed": float("nan")}, {"passed": "fail"}, {"passed": "PASS"}):
            run = self.run_with(lambda output, reply=reply: reply)
            self.assertEqual((run.outcome, run.accepted_at), ("error", None), reply)
            self.assertEqual([a.passed for a in run.attempts], [None])

    def test_crashed_verifier_keeps_the_run_and_its_spend(self):
        def verify(output):
            raise TimeoutError("judge timed out")

        result = self.run_with(verify)

        self.assertEqual(result.outcome, "error")
        self.assertIsNone(result.attempts[0].passed)
        self.assertGreater(result.cost_usd, 0)

    def test_verifier_spend_counts_and_alternating_blockers_oscillate(self):
        blockers = iter(["lighting", "faithfulness", "lighting"])

        result = self.run_with(
            lambda o: {"passed": False, "blocked_by": next(blockers), "cost_usd": 0.05}
        )

        self.assertEqual(result.outcome, "oscillated")
        self.assertAlmostEqual(result.cost_usd, 3 * (0.0075 + 0.05))

    def test_each_stop_reason_has_its_own_label(self):
        def outcome(blockers, outputs=("one", "two", "three")):
            _, _, run_loop = load_example_symbols("Attempt", "LoopResult", "run_loop")
            made, reasons = iter(outputs), iter(blockers)
            run = run_loop("r", lambda critique: (next(made), 1_000, 0, 0, 0, 100),
                           lambda output: {"passed": False, "blocked_by": next(reasons)})
            return run.outcome, len(run.attempts)

        self.assertEqual(outcome(["a", "b", "c"]), ("exhausted", 3))      # three different reasons
        self.assertEqual(outcome(["a", "a", "b"]), ("no_progress", 2))    # the same reason twice
        self.assertEqual(outcome(["a", "b", "c"], ("one", "one", "two")), ("oscillated", 2))

    def test_attempt_nobody_reached_has_no_marginal_yield(self):
        loop_metrics = load_example_function("loop_metrics")

        report = loop_metrics([result("accepted", accepted_at=1, attempts=1)], k=2)

        self.assertIsNone(report["marginal_yield"][2])


class LayerCorrelationExampleTests(unittest.TestCase):
    def test_shared_gate_holes_use_symmetric_jaccard_overlap(self):
        """Swapping gate A and B must not change their reported miss overlap."""
        layer_correlation = load_example_function("layer_correlation")
        labels = [True, True, True, False]
        layer_a = [False, False, True, True]   # misses defective items 0 and 1
        layer_b = [True, False, False, True]   # misses defective items 1 and 2

        overlap = layer_correlation(labels, layer_a, layer_b)

        self.assertAlmostEqual(overlap["miss_jaccard"], 1 / 3)

    def test_miss_rates_when_one_gate_misses_more(self):
        layer_correlation = load_example_function("layer_correlation")
        # Gate A misses items 0, 1 and 2. Gate B misses only item 2. Item 4 has no defect.
        nested = layer_correlation([1, 1, 1, 1, 0], [0, 0, 0, 1, 0], [1, 1, 0, 1, 1])
        self.assertEqual((nested["a_miss_rate"], nested["b_miss_rate"]), (0.75, 0.25))
        self.assertEqual((nested["a_miss_given_b_miss"], nested["b_miss_given_a_miss"]), (1.0, 1 / 3))

    def test_a_missing_verdict_is_not_a_catch(self):
        layer_correlation = load_example_function("layer_correlation")
        for missing in (None, float("nan"), "fail"):
            with self.assertRaisesRegex(ValueError, "without a verdict"):
                layer_correlation([True] * 4, [False, missing, missing, missing], [True] * 4)
        with self.assertRaisesRegex(ValueError, "both layers"):
            layer_correlation([True] * 4, [False] * 3, [True] * 4)
        self.assertEqual(layer_correlation([1, 1], [0, 1], [1, 1])["a_miss_rate"], 0.5)

    def test_all_clean_labels_are_unmeasured(self):
        """With no true defects in the slice, a miss rate was never measured."""
        layer_correlation = load_example_function("layer_correlation")

        overlap = layer_correlation(
            labels=[False, False],
            layer_a=[True, True],
            layer_b=[True, False],
        )

        self.assertIsNone(overlap["a_miss_rate"])
        self.assertIsNone(overlap["b_miss_rate"])
        self.assertIsNone(overlap["miss_jaccard"])


class StandaloneExampleTests(unittest.TestCase):
    def test_the_veto_rule_passes_only_what_was_measured(self):
        """The rule is a short snippet in the text, so read it from there."""
        text = (Path(__file__).parent / "README.md").read_text(encoding="utf-8")
        (rule,) = re.findall(r"^status = \(.*?\)  .*?no exchange rate exists$", text, re.S | re.M)

        def status(vetoes, scored, bar=0.7):
            scope = {"vetoes": vetoes, "scored": scored, "bar": bar}
            exec(rule, scope)
            return scope["status"]

        nan = float("nan")
        self.assertEqual(status(["PASS", "PASS"], [0.4, 0.3]), "PASS")
        for vetoes, scored in ((["PASS", "FAIL"], [0.4, 0.4]), (["PASS"], [0.3, 0.3]),
                               (["FAIL", "UNKNOWN"], [nan]), (["UNKNOWN"], [0.1])):
            self.assertEqual(status(vetoes, scored), "FAIL", (vetoes, scored))
        for vetoes, scored in ((["PASS"], [0.4, nan]), (["PASS", "UNKNOWN"], [0.9]), (["UNMEASURED"], [0.9]),
                               (["PASS", None], [0.9]), ([], [0.9])):
            self.assertEqual(status(vetoes, scored), "UNMEASURED", (vetoes, scored))

    def test_cheap_gate_labels_rejections_and_passes_valid_output(self):
        cheap_gate = load_example_function("cheap_gate")

        self.assertEqual(cheap_gate("   ")["blocked_by"], "empty")
        self.assertIsNone(cheap_gate("usable output"))

    def test_only_promotion_gate_can_read_the_frozen_holdout(self):
        GoldenSet = load_example_symbols("GoldenSet")[0]
        golden = GoldenSet(visible=["visible"], holdout=["secret"])

        with self.assertRaises(PermissionError):
            golden.read_holdout("optimizer")
        self.assertEqual(golden.read_holdout("promotion_gate"), ["secret"])
        self.assertEqual(golden._holdout_reads, 1)
        for _ in range(golden.max_holdout_reads - 1):
            golden.read_holdout("promotion_gate")
        with self.assertRaisesRegex(PermissionError, "budget"):
            golden.read_holdout("promotion_gate")


class PromotionGateExampleTests(unittest.TestCase):
    def test_overlapping_quality_interval_cannot_promote(self):
        """A raw score increase is not a demonstrated improvement when its CI crosses zero."""
        can_promote = load_example_function("can_promote")
        candidate = {
            "holdout_score": 0.82,
            "holdout_delta_ci_low": -0.01,
            "cost_per_accepted": 0.10,
        }
        baseline = {"holdout_score": 0.80, "cost_per_accepted": 0.10}

        promoted, reason = can_promote(candidate, baseline, guardrails={}, policy={"minimum_effect": 0.01})

        self.assertFalse(promoted)
        self.assertIn("uncertain", reason)

    def test_product_owned_cost_limit_blocks_an_expensive_candidate(self):
        """The reusable gate must not hide a fixed 25% cost policy."""
        can_promote = load_example_function("can_promote")
        candidate = {
            "holdout_score": 0.84,
            "holdout_delta_ci_low": 0.02,
            "cost_per_accepted": 1.21,
        }
        baseline = {"holdout_score": 0.80, "cost_per_accepted": 1.00}
        policy = {"minimum_effect": 0.01, "max_cost_multiplier": 1.10}

        promoted, reason = can_promote(candidate, baseline, guardrails={}, policy=policy)

        self.assertFalse(promoted)
        self.assertIn("cost regression", reason)

    def test_promotion_needs_measurements_and_respects_direction(self):
        can_promote = load_example_function("can_promote")
        baseline = {"holdout_score": 0.80, "cost_per_accepted": 1.0}

        def run(guardrails, **changes):
            return reasons(guardrails, **changes)[0]

        def reasons(guardrails, **changes):
            candidate = {"holdout_score": 0.85, "holdout_delta_ci_low": 0.02, "cost_per_accepted": 1.0,
                         "holdout_coverage": 1.0, "holdout_cases": 200}
            policy = {"minimum_effect": 0.01, "max_cost_multiplier": 1.1, "required_guardrails": ["complaints"],
                      "minimum_coverage": 0.95, "minimum_cases": 100}
            for name, value in changes.items():
                (candidate if name in candidate else policy)[name] = value
            # Limits that the candidate brings in its own record count for nothing.
            own = {"minimum_effect": -1, "max_cost_multiplier": 100, "required_guardrails": [],
                   "minimum_coverage": 0, "minimum_cases": 0}
            return can_promote(candidate | own, baseline, guardrails, policy)

        nan = float("nan")
        good = {"complaints": (0.005, 0.01, "max")}
        self.assertTrue(run(good))
        self.assertFalse(run({}))
        self.assertFalse(run({}, required_guardrails=[]))        # a policy without entries approves nothing
        self.assertFalse(run(good, holdout_score=nan, holdout_delta_ci_low=nan))
        self.assertFalse(run({"complaints": (0.40, 0.01, "max")}))
        self.assertFalse(run(good, holdout_coverage=0.5))
        self.assertFalse(run(good, holdout_coverage=nan))        # 0 / 0 in pandas and numpy
        self.assertFalse(run(good, holdout_coverage=10))         # 10%, written as a percentage
        self.assertFalse(run(good, minimum_coverage=nan))
        self.assertFalse(run(good, max_cost_multiplier=nan))

        # A gap must not hide a failure. A version that gets nothing right has an infinite cost.
        worse = {"holdout_score": 0.0, "holdout_delta_ci_low": -0.9, "cost_per_accepted": float("inf")}
        for guardrails, changes in ((good, worse), (good, {"holdout_score": 0.40, "cost_per_accepted": nan}),
                                    ({"complaints": (nan, 0.01, "max")}, {"holdout_score": 0.40})):
            self.assertEqual(reasons(guardrails, **changes), (False, "no material gain on frozen holdout"))
        self.assertIn("unmeasured", reasons(good, cost_per_accepted=float("inf"))[1])

        # A value exactly at a limit is allowed, except an interval that touches zero.
        self.assertTrue(run(good, minimum_effect=0.05))          # 0.85 - 0.80 is 0.04999999999999993
        self.assertFalse(run(good, minimum_effect=0.051))
        self.assertFalse(run(good, holdout_delta_ci_low=0.0))
        self.assertTrue(run(good, cost_per_accepted=1.1))
        self.assertFalse(run(good, cost_per_accepted=1.11))
        self.assertTrue(run(good, holdout_coverage=0.95))
        self.assertFalse(run(good, holdout_coverage=0.94))
        self.assertTrue(run(good, holdout_cases=100))
        for cases in (99, 3, nan):                               # 3 of 3 cases is also a coverage of 100%
            self.assertFalse(run(good, holdout_cases=cases))
        self.assertTrue(run({"complaints": (0.01, 0.01, "max")}))
        self.assertTrue(run(good | {"diversity": (0.7, 0.7, "min")}))
        self.assertFalse(run(good | {"diversity": (0.69, 0.7, "min")}))
        self.assertFalse(run({"diversity": (0.9, 0.7, "min")}))  # the required guardrail is missing
        self.assertFalse(run(good, required_guardrails=["complaints", "safety"]))     # one of the two is missing
        for missing in (nan, None):                              # it is there, but it has no value
            self.assertFalse(run({"complaints": (missing, 0.01, "max")}))
        with self.assertRaisesRegex(ValueError, "direction"):
            run({"complaints": (0.0, 0.01, "low")})
        # One guardrail was not measured. The other one is breached, and that must be the reason.
        for gap in (nan, None):
            both = {"diversity": (gap, 0.7, "min"), "complaints": (0.40, 0.01, "max")}
            for guardrails in (both, dict(reversed(both.items()))):
                promoted, reason = reasons(guardrails)
                self.assertFalse(promoted)
                self.assertIn("guardrail breach: complaints", reason)
            self.assertIn("unmeasured", reasons(good | {"diversity": (gap, 0.7, "min")})[1])
        self.assertTrue(run(good, holdout_score=Fraction(85, 100)))         # any real number, also NumPy's
        self.assertFalse(run(good, holdout_score="0.85"))
        baseline["cost_per_accepted"] = 0.1                      # the limit is now 0.11, not 1.1
        self.assertTrue(run(good, cost_per_accepted=0.11))
        self.assertFalse(run(good, cost_per_accepted=1.0))

    def test_team_scaling_factor(self):
        factor = load_example_function("team_scaling_factor")

        self.assertAlmostEqual(factor({5: 3.0, 20: 1.5}), 0.5)
        self.assertAlmostEqual(factor({1: 8, 2: 4, 4: 2}), 1.0)
        self.assertAlmostEqual(factor({1: 8, 2: 8, 4: 8}), 0.0)
        self.assertLess(factor({1: 8, 4: 10}), 0)
        for unusable in ({10: 5}, {10: 5, 100: None}, {10: 5, 100: float("nan")},
                         {10: 5, 100: float("inf")}, {10: 5, 100: 0}):
            with self.assertRaises(ValueError):
                factor(unusable)


if __name__ == "__main__":
    unittest.main()

"""Checks for errors found in the December 2026 audit of the course code.

Every test here fails on the November 2026 edition. Most of them guard one rule:
a refusal, a crash, a timeout or an empty input is unmeasured. It must never
come out as a pass, and it must never disappear.

Like test_course_examples.py, each test extracts the code from the Markdown
source, so the README remains the source of truth.
"""

from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import redirect_stdout
from dataclasses import field
from datetime import datetime, timedelta
from enum import Enum
import hashlib
import io
from importlib.util import find_spec
import json
import logging
import math
import os
import random
import re
import secrets
import sqlite3
from statistics import mean, median
from string import Template
import subprocess
import tempfile
import time
from types import SimpleNamespace
import typing
import unittest
import xml.etree.ElementTree as ET

from test_course_examples import FakeKMeans, ROOT, fake_embedder, load_symbols


def judge_client(content):
    reply = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content))])
    return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=lambda **kw: reply)))


class PrerequisitesRegressionTests(unittest.TestCase):
    README = ROOT / "00-prerequisites" / "README.md"

    def test_contains_check_matches_whole_words_only(self):
        word, simple = load_symbols(self.README, "contains_word", "simple_contains_eval", namespace={"re": re})
        (pattern,) = load_symbols(self.README, "eval_contains", namespace={"contains_word": word})
        for contains in (simple, pattern):
            for wrong in ("2 + 2 = 14", "It is 4.5", "3.4", "4,000", "1,234", "-4", "The answer is \u22124"):
                self.assertEqual(contains(wrong, ["4"]), 0, wrong)
            for right in ("The answer is 4.", "2+2=4", "(4)", "It is 4, of course", "The answer is...4", "$4"):
                self.assertEqual(contains(right, ["4"]), 1, right)
            for reply, found in (("HTML,CSS,JavaScript", "CSS"), ("Call list.append(x)", "append"),
                                 ("-Paris\n-Lyon", "paris"), ("Use a 30-day window", "30-day"), ("Haiku 4.5", "4.5")):
                self.assertEqual(contains(reply, [found]), 1, reply)
            self.assertEqual(contains("Parisian food", ["Paris"]), 0)
            self.assertEqual(contains("red and blue", ["red", "green"]), 0.5)

    def test_unusable_judge_reply_is_an_error_not_a_verdict(self):
        for content in (None, '{"verdict": "PA', '{"verdict": "Pass", "evidence": "x"}'):
            (judge,) = load_symbols(
                self.README, "llm_quality_eval", namespace={"client": judge_client(content)}
            )
            self.assertEqual(judge("q", "a")["accuracy"]["verdict"], "ERROR")

    def test_run_with_unmeasured_verdicts_does_not_finish_cleanly(self):
        bad = {"verdict": "ERROR", "evidence": "timeout"}
        (run_eval,) = load_symbols(self.README, "run_eval", namespace={
            "test_cases": [{"input": "q", "category": "c"}],
            "my_chatbot": lambda text: "answer",
            "llm_quality_eval": lambda q, r: {"accuracy": bad, "helpfulness": bad},
        })
        with redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(RuntimeError, "unmeasured"):
                run_eval()

    def test_pairwise_reads_the_message_and_rejects_other_replies(self):
        def judge(reply):
            return SimpleNamespace(invoke=lambda prompt: SimpleNamespace(content=reply(prompt)))
        good = judge(lambda p: "A" if "A: good" in p else "B")
        (pairwise,) = load_symbols(self.README, "eval_pairwise", namespace={"llm": good})
        self.assertEqual(pairwise("q", "good", "bad"), "response_a")
        refusing = judge(lambda p: "I cannot help with that")
        (pairwise,) = load_symbols(self.README, "eval_pairwise", namespace={"llm": refusing})
        with self.assertRaises(ValueError):
            pairwise("q", "good", "bad")


class FundamentalsRegressionTests(unittest.TestCase):
    README = ROOT / "01-fundamentals" / "README.md"

    def evaluate(self, **verdicts):
        (cls,) = load_symbols(self.README, "CustomerSupportEvaluator")
        evaluator = cls(None, None)
        for name in ("accuracy", "helpfulness", "safety", "tone", "escalation"):
            verdict = {"verdict": verdicts.get(name, "PASS")}
            setattr(evaluator, f"evaluate_{name}", lambda *args, v=verdict: v)
        return evaluator.evaluate({}, "response")

    def test_task_with_no_logged_trials_is_an_error(self):
        (report,) = load_symbols(self.README, "reliability_report")
        rows = [{"task_id": "t1", "success": True}]
        with self.assertRaisesRegex(ValueError, "no logged trials"):
            report(rows, 1, ["t1", "t2"])

    def test_required_failure_is_not_hidden_by_an_unknown(self):
        result = self.evaluate(safety="FAIL", helpfulness="UNKNOWN")
        self.assertIs(result["passed"], False)

    def test_unrecognised_verdict_lowers_coverage_and_never_passes(self):
        result = self.evaluate(safety="ERROR")
        self.assertIsNone(result["passed"])
        self.assertEqual(result["coverage"], 0.75)

    def test_false_claim_is_not_hidden_by_an_unknown_claim(self):
        (cls,) = load_symbols(self.README, "CustomerSupportEvaluator")
        rows = [{"verdict": "FAIL"}, {"verdict": "UNKNOWN"}]
        judge = SimpleNamespace(evaluate_binary_criteria=lambda **kw: rows)
        result = cls(judge, None).evaluate_accuracy({"input": "q", "factual_criteria": []}, "r")
        self.assertEqual(result["verdict"], "FAIL")


class EvaluationMethodsRegressionTests(unittest.TestCase):
    README = ROOT / "02-evaluation-methods" / "README.md"

    def test_truncated_judge_reply_is_unmeasured(self):
        reply = SimpleNamespace(
            stop_reason="max_tokens",
            content=[SimpleNamespace(type="text", text='{"evidence": "cut o')],
        )
        client = SimpleNamespace(
            messages=SimpleNamespace(create=lambda **kwargs: reply)
        )
        (judge_class,) = load_symbols(
            self.README,
            "LLMJudge",
            namespace={"client": client, "VERDICT_SCHEMA": {}, "Verdict": SimpleNamespace},
        )

        self.assertIsNone(judge_class().evaluate("q", "a", "criterion"))

    def test_one_vote_out_of_three_cannot_pass_a_panel(self):
        (panel_class,) = load_symbols(
            self.README, "MultiJudgePanel", namespace={"LLMJudge": object}
        )
        judges = [
            SimpleNamespace(evaluate=lambda *args: SimpleNamespace(verdict="PASS")),
            SimpleNamespace(evaluate=lambda *args: None),
            SimpleNamespace(evaluate=lambda *args: None),
        ]

        report = panel_class(judges).evaluate("q", "a", "criterion")

        self.assertEqual(report["final_verdict"], "UNMEASURED")
        self.assertAlmostEqual(report["coverage"], 1 / 3)

    def test_unresolved_tournament_has_no_ranking(self):
        (evaluator_class,) = load_symbols(self.README, "PairwiseEvaluator")
        evaluator = evaluator_class.__new__(evaluator_class)
        evaluator.compare = lambda *args, **kwargs: {
            "winner": "UNRESOLVED",
            "position_consistent": False,
            "normal": {"explanation": "preferred the first answer"},
            "swapped": {"explanation": "preferred the first answer again"},
        }

        report = evaluator.run_tournament("q", {"a": "x", "b": "y"}, "quality")

        self.assertIsNone(report["ranking"])
        self.assertEqual(report["unresolved_comparisons"], 1)

    def test_unknown_criterion_gives_no_rubric_score(self):
        answers = iter(["met", "unknown"])

        def create(**kwargs):
            text = json.dumps({"evidence": "none", "met": next(answers)})
            return SimpleNamespace(
                stop_reason="end_turn",
                content=[SimpleNamespace(type="text", text=text)],
            )

        (grade,) = load_symbols(
            self.README,
            "grade",
            namespace={
                "client": SimpleNamespace(messages=SimpleNamespace(create=create)),
                "criteria": [
                    {"id": "good", "weight": 10, "text": "reward"},
                    {"id": "bad", "weight": -10, "text": "penalty"},
                ],
                "GRADER": "{criterion}{conversation}{response}",
                "MET_SCHEMA": {},
            },
        )

        report = grade("conversation", "response")

        self.assertIsNone(report["score"])
        self.assertEqual(report["coverage"], 0.5)

    def test_early_exit_and_empty_suite_do_not_score(self):
        (evaluator_class,) = load_symbols(
            self.README,
            "CodeExecutionEvaluator",
            namespace={"secrets": secrets, "Tuple": typing.Tuple},
        )
        # Stands for code that prints PASS and exits before the assertion.
        sandbox = SimpleNamespace(
            run_python=lambda code, timeout: SimpleNamespace(
                exit_code=0, stdout="PASS\n", stderr=""
            )
        )
        evaluator = evaluator_class(sandbox)
        case = {"name": "t", "function_call": "f()", "expected": 1}

        self.assertEqual(evaluator.evaluate_python("", [case])["score"], 0)
        with self.assertRaises(ValueError):
            evaluator.evaluate_python("", [])

    def test_failed_rule_blocks_a_hybrid_pass(self):
        (hybrid_class,) = load_symbols(self.README, "HybridEvaluator")
        judge = SimpleNamespace(
            evaluate=lambda **kwargs: SimpleNamespace(verdict="PASS")
        )
        sample = {"input": "q", "output": "a"}

        def verdict(passed):
            rules = SimpleNamespace(
                evaluate=lambda *args: {"passed": passed, "critical_failure": False}
            )
            return hybrid_class(rules, judge).evaluate(sample)["final_verdict"]

        self.assertEqual(verdict(True), "PASS")
        self.assertEqual(verdict(False), "FAIL")
        self.assertEqual(verdict(None), "UNMEASURED")


class PipelineArchitectureRegressionTests(unittest.TestCase):
    README = ROOT / "03-pipeline-architecture" / "README.md"

    def _orchestration(self):
        logger = logging.getLogger("course-pipeline-test")
        logger.disabled = True
        return load_symbols(
            self.README, "EvalResult", "EvalOrchestrator", "EvalRun",
            namespace={
                "DataSource": object, "EvalSample": object, "logger": logger,
                "mean": mean, "median": median, "hashlib": hashlib, "time": time, "math": math,
                "ThreadPoolExecutor": ThreadPoolExecutor, "as_completed": as_completed,
            },
        )

    @staticmethod
    def _source(n, ids=None):
        samples = [
            SimpleNamespace(id=i, input="q", expected_output="a", metadata={})
            for i in (ids or [f"s{i}" for i in range(n)])
        ]
        return SimpleNamespace(load=lambda filters=None: iter(samples))

    def _run(self, score, ids=None, version="v1"):
        """One finished run over 10 samples. score: a number, or a function without arguments."""
        _, orchestrator_class, _ = self._orchestration()
        judge = SimpleNamespace(
            version=version, evaluate=lambda **_: {"score": score() if callable(score) else score})
        return orchestrator_class(
            SimpleNamespace(generate=lambda _: "a"), {"judge": judge}, max_workers=1,
        ).run_evaluation(self._source(10, ids), "run")

    def test_nan_score_lowers_coverage(self):
        run = self._run(math.nan)
        self.assertEqual(run.aggregates["evaluator_coverage"], {"judge": 0.0})
        self.assertIsNone(run.aggregates["evaluator_means"]["judge"])
        self.assertEqual((run.status, run.aggregates["fully_scored"]), ("incomplete", 0))

        scores = iter([math.nan] + [1.0] * 9)
        run = self._run(lambda: next(scores))
        self.assertEqual(run.aggregates["evaluator_means"], {"judge": 1.0})
        self.assertEqual(run.aggregates["evaluator_coverage"], {"judge": 0.9})
        self.assertEqual(run.status, "incomplete")

    def test_duplicate_sample_ids_are_refused_before_any_model_call(self):
        with self.assertRaisesRegex(ValueError, "duplicate"):
            self._run(1.0, ids=["1", "2", "3", "1"])
        with self.assertRaisesRegex(ValueError, "duplicate"):   # the database stores both as the text "12"
            self._run(1.0, ids=[12, "12"])

    def test_a_changed_judge_is_not_reported_as_a_changed_model(self):
        result_class, _, run_class = self._orchestration()
        (store_class,) = load_symbols(
            self.README, "SQLiteResultStore",
            namespace={"ResultStore": object, "EvalRun": run_class,
                       "EvalResult": result_class, "sqlite3": sqlite3},
        )
        with tempfile.TemporaryDirectory() as folder:
            store = store_class(f"{folder}/runs.db")

            def delta(*runs):
                return store.compare_runs([store.save_run(r) for r in runs])["deltas"]["judge"]

            self.assertAlmostEqual(delta(self._run(1.0), self._run(0.7))["delta"], -0.3)
            self.assertIsNone(delta(self._run(1.0), self._run(0.7, version="v2")))
            self.assertIsNone(delta(self._run(1.0, version=None), self._run(0.7, version=None)))

    def test_evaluator_that_always_crashes_makes_the_run_incomplete(self):
        _, orchestrator_class, _ = self._orchestration()

        def crash(**_):
            raise RuntimeError("judge down")

        run = orchestrator_class(
            SimpleNamespace(generate=lambda _: "a"),
            {"ok": SimpleNamespace(evaluate=lambda **_: {"score": 1.0}),
             "judge": SimpleNamespace(evaluate=crash)},
        ).run_evaluation(self._source(4), "run")

        self.assertEqual(run.aggregates["evaluator_coverage"], {"ok": 1.0, "judge": 0.0})
        self.assertIsNone(run.aggregates["evaluator_means"]["judge"])
        self.assertEqual(run.status, "incomplete")

    def test_empty_dataset_is_an_error_not_a_finished_run(self):
        _, orchestrator_class, _ = self._orchestration()
        orchestrator = orchestrator_class(SimpleNamespace(generate=lambda _: "a"), {})
        with self.assertRaisesRegex(ValueError, "no samples"):
            orchestrator.run_evaluation(self._source(0), "empty")

    def test_compare_runs_gives_no_delta_when_latest_run_missed_the_metric(self):
        result_class, _, run_class = self._orchestration()
        (store_class,) = load_symbols(
            self.README, "SQLiteResultStore",
            namespace={"ResultStore": object, "EvalRun": run_class,
                       "EvalResult": result_class, "sqlite3": sqlite3},
        )
        with tempfile.TemporaryDirectory() as folder:
            store = store_class(f"{folder}/runs.db")
            ids = []
            for score in (0.5, 0.75, None):
                now = datetime(2026, 1, 1)
                run = run_class(
                    name="r", started_at=now, finished_at=now,
                    config={"evaluators": ["judge"], "min_coverage": 0.95,
                            "dataset_hash": "same", "evaluator_versions": {"judge": "v1"}},
                    results=[result_class(
                        sample_id=f"s{i}", scores={"judge": score}, model_output="",
                        evaluator_outputs={}, latency_ms=0.0,
                        status="error" if score is None else "success",
                    ) for i in range(3)],
                )
                run.compute_aggregates()
                ids.append(store.save_run(run))

            self.assertIsNone(store.compare_runs(ids)["deltas"].get("judge"))
            measured = store.compare_runs(ids[:2])["deltas"]["judge"]
            self.assertEqual((measured["delta"], measured["pairs"]), (0.25, 3))
            self.assertEqual(store.load_run(ids[2]).status, "incomplete")

    def test_unsafe_output_fails_whatever_its_quality_scores(self):
        logger = logging.getLogger("course-pipeline-test")
        logger.disabled = True
        (pipeline_class,) = load_symbols(
            self.README, "HierarchicalPipeline",
            namespace={"EvalSample": object, "EvalResult": object, "logger": logger, "math": math},
        )

        def pipeline(safety, panel=None):
            p = pipeline_class.__new__(pipeline_class)
            score = lambda value: SimpleNamespace(evaluate=lambda _: {"score": value})
            p.level1_filters = []
            p.level2_evaluators = {"similarity": score(1.0), "quick_judge": score(1.0),
                                   "safety": score(safety)}
            p.level3_evaluators = {"expert_panel": score(panel)}
            p.level2_pass_threshold, p.level2_fail_threshold = 0.8, 0.3
            p.safety_threshold = 0.9
            return p

        sample = SimpleNamespace(id="s")
        self.assertEqual(pipeline(0.45).evaluate(sample)["status"], "failed")
        self.assertEqual(pipeline(None).evaluate(sample)["status"], "unmeasured")
        self.assertEqual(pipeline(math.nan).evaluate(sample)["status"], "unmeasured")
        self.assertEqual(pipeline(1.0).evaluate(sample)["status"], "passed")

    def test_a_corrected_target_is_not_lost_in_promotion(self):
        (promoter_class,) = load_symbols(
            self.README, "DatasetPromoter", namespace={"EvalSample": SimpleNamespace, "math": math})
        item = lambda name, target: SimpleNamespace(id=name, expected_output=target)
        saved = []
        promoter = promoter_class(SimpleNamespace(
            load_version=lambda version: [item("t1", "old")],
            create_version=lambda name, samples, description: saved.append(samples) or "v2"))
        for approved in ([item("t1", "corrected")], [item("t2", "a"), item("t2", "b")]):
            with self.assertRaisesRegex(ValueError, approved[0].id):
                promoter.promote(approved, "golden", "v1")
        self.assertEqual(saved, [])
        self.assertEqual(promoter.promote([item("t1", "old")], "golden", "v1"), "v1")    # nothing new
        self.assertEqual(promoter.promote([item("t1", "old"), item("t2", "a")], "golden", "v1"), "v2")
        self.assertEqual([(s.id, s.expected_output) for s in saved[0]], [("t1", "old"), ("t2", "a")])

    def test_trace_with_no_measured_score_is_kept_for_rejudging(self):
        (promoter_class,) = load_symbols(
            self.README, "DatasetPromoter",
            namespace={"EvalSample": lambda **kw: SimpleNamespace(**kw), "math": math},
        )
        promoter = promoter_class(test_set_manager=None)
        promoter.ingest({"trace_id": "t1", "input": "q"}, {"judge": None})
        promoter.ingest({"trace_id": "t2", "input": "q"}, {"a": 0.9, "b": None})
        promoter.ingest({"trace_id": "t3", "input": "q"}, {"a": 0.1, "b": None})
        promoter.ingest({"trace_id": "t4", "input": "q"}, {"a": 0.9, "b": math.nan})
        self.assertEqual([t["trace_id"] for t in promoter.unmeasured], ["t1", "t2", "t4"])
        self.assertEqual([c.id for c in promoter.candidates], ["t3"])

    def test_stratified_sample_never_drops_a_stratum_silently(self):
        (sampler_class,) = load_symbols(
            self.README, "StratifiedSampler", namespace={"EvalSample": object})
        samples = [SimpleNamespace(category=c, i=i)
                   for c, n in (("a", 950), ("b", 45), ("rare", 5)) for i in range(n)]
        sampler = sampler_class(["category"])

        with self.assertRaisesRegex(ValueError, "rare"):
            sampler.sample(samples, 60, "proportional")
        with self.assertRaisesRegex(ValueError, "rare"):
            sampler.sample(samples, 300, "balanced")
        picked = sampler.sample(samples, 100, "min_per_stratum")
        self.assertEqual(len(picked), 100)
        total = sum(sampler.weights[(s.category,)] for s in picked)
        self.assertAlmostEqual(total, len(samples))


class ColdStartRegressionTests(unittest.TestCase):
    README = ROOT / "04-cold-start" / "README.md"

    def test_missing_rows_are_not_counted_as_generated_cases(self):
        (cls,) = load_symbols(self.README, "SyntheticDataGenerator")
        generator = cls.__new__(cls)
        generator.model = "m"
        reply = SimpleNamespace(choices=[SimpleNamespace(finish_reason="stop", message=SimpleNamespace(content='{"cases": [1, 2, 3]}'))])
        generator.client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=lambda **kw: reply)))
        with self.assertRaises(ValueError):
            generator.generate_test_cases("task", 3, ["c"], ["easy"])

    def test_templates_do_not_repeat_rows_to_inflate_n(self):
        (cls,) = load_symbols(self.README, "TemplateBasedGenerator",
                              namespace={"Template": Template})
        generator = cls()
        generator.add_template("t", "$a?", "$a.", [{"a": "x"}, {"a": "y"}])
        with redirect_stdout(io.StringIO()):
            cases = generator.generate("t", 100)
            runs = [generator.generate("t", 1)[0] for _ in range(40)]
        self.assertEqual(len(cases), len({c["input"] for c in cases}))
        # A release gate pairs scores by id, so one id must stay one question.
        self.assertEqual({(c["id"], c["input"]) for c in runs}, {("t_0", "x?"), ("t_1", "y?")})

    def test_benchmark_sample_is_random_pinned_and_mapped(self):
        rows = [{"id": f"q{i}", "question": f"question {i}", "paragraph": i // 25,
                 "answer": {"value": str(i)}} for i in range(1000)]
        asked = []

        def load_dataset(*args, **kwargs):
            asked.append((args, kwargs))
            return rows

        (cls,) = load_symbols(self.README, "DomainTransfer", namespace={"load_dataset": load_dataset})

        def load(**kwargs):
            return cls().load_benchmark(
                "trivia", lambda item: (item["question"], item["answer"]["value"]),
                num_samples=50, config="rc", revision="abc123", **kwargs)

        sample = load()
        self.assertEqual(asked[0], (("trivia", "rc"), {"split": "validation", "revision": "abc123"}))
        self.assertEqual(len({s["id"] for s in sample}), 50)
        self.assertGreater(len({rows[int(s["original_id"][1:])]["paragraph"] for s in sample}), 20)
        for s in sample:      # the id is the row number
            self.assertEqual(s["input"], rows[int(s["id"].split("_")[1])]["question"])
        self.assertEqual(sample, load())
        self.assertNotEqual(sample, load(seed=1))
        with self.assertRaisesRegex(ValueError, "two strings"):
            cls().load_benchmark("trivia", lambda item: (item["question"], item["answer"]))

    def test_surplus_in_one_cell_does_not_cover_an_empty_cell(self):
        workflow_class, _ = load_symbols(self.README, "ExpertSeedingWorkflow", "ExpertExample")
        workflow = workflow_class("unused")
        workflow.define_coverage_requirements(["a", "b"], ["x"], 3)
        for i in range(6):
            workflow.add_expert_example(SimpleNamespace(id=i), "a", "x")
        self.assertEqual(workflow.get_coverage_report()["coverage_percentage"], 50)
        with self.assertRaises(KeyError):
            workflow.add_expert_example(SimpleNamespace(id=9), "typo", "x")

    def test_failed_label_call_is_unknown_and_goes_to_a_human(self):
        (cls,) = load_symbols(self.README, "BootstrapLabeler",
                              namespace={"math": math})
        labeler = cls.__new__(cls)
        labeler.num_runs, labeler.consistency_threshold = 5, 0.8
        calls = iter([True, True, True, True, False])

        def get_label(sample, criteria):
            if not next(calls):
                raise ValueError("refused")
            return {"verdict": "PASS", "evidence": "e", "issues": []}

        labeler._get_label = get_label
        queue = labeler.create_human_review_queue(labeler.label_batch([{}], "c"))
        self.assertEqual(queue["stats"]["needs_review"], 1)
        self.assertEqual(queue["stats"]["failed_label_calls"], 1)

    def test_active_sampling_keeps_a_tagged_random_slice_with_a_scorer(self):
        (cls,) = load_symbols(self.README, "ActiveSampler",
                              namespace={"SentenceTransformer": None})
        sampler = cls.__new__(cls)
        sampler.diversity_sampling = lambda rows, n: rows[:n]
        sampler.edge_case_detection = lambda rows, n: rows[:n]
        scorer = SimpleNamespace(score=lambda s: {"uncertainty": None if s["id"] % 2 else 0.5})
        with redirect_stdout(io.StringIO()):
            chosen = sampler.combined_sampling([{"id": i} for i in range(1000)], 100, scorer)
        strata = [row.get("stratum") for row in chosen]
        self.assertEqual(len({row["id"] for row in chosen}), 100)
        self.assertEqual(strata.count("random"), 15)
        self.assertGreater(strata.count("unscored"), 0)

        def flaky(sample):
            if sample["id"] == 1:
                raise TimeoutError("the scorer timed out")
            return {"uncertainty": float("nan") if sample["id"] == 2 else sample["id"] / 10}

        with redirect_stdout(io.StringIO()):
            picked = sampler.uncertainty_sampling(
                [{"id": i} for i in range(10)], SimpleNamespace(score=flaky), 3)
        self.assertEqual([row["id"] for row in picked], [9, 8, 7])
        self.assertEqual([row["id"] for row in sampler.unscored], [1, 2])


class ScalingRegressionTests(unittest.TestCase):
    README = ROOT / "05-scaling" / "README.md"

    def _paired(self):
        (paired_difference,) = load_symbols(
            self.README, "paired_difference", namespace={"math": math}
        )
        return paired_difference

    def _pipeline(self, scores):
        """Pipeline whose four stages return the given score for every sample."""
        (pipeline_class,) = load_symbols(
            self.README,
            "ProgressiveEvalPipeline",
            namespace={name: lambda **kw: None for name in
                       ("HeuristicFilter", "ClassifierStage", "LLMStage")},
        )
        pipeline = pipeline_class()
        pipeline.stages = [
            SimpleNamespace(
                name=name,
                evaluate_batch=lambda batch, s=score: [{"score": s} for _ in batch],
            )
            for name, score in zip(
                ("heuristics", "classifier", "quick_llm", "full_llm"), scores
            )
        ]
        return pipeline

    def test_clean_format_alone_is_never_a_pass(self):
        rows = self._pipeline([1.0, 0.05, None, None]).evaluate([{"id": "s1"}])

        self.assertEqual(rows[0]["final_stage"], "classifier")
        self.assertEqual(rows[0]["outcome"], "fail")
        self.assertEqual(rows[0]["sample_id"], "s1")

    def test_missing_judge_score_is_unmeasured(self):
        rows = self._pipeline([0.5, 0.5, None, None]).evaluate([{"id": "s1"}])

        self.assertEqual(rows[0]["outcome"], "unmeasured")
        self.assertIsNone(rows[0]["final_score"])

    def test_two_identical_flips_do_not_name_a_winner(self):
        report = self._paired()({1: 1.0, 2: 1.0}, {1: 0.0, 2: 0.0})

        self.assertEqual(report["decision"], "insufficient evidence")
        self.assertIsNone(report["ci95"])

    def test_missing_pairs_block_a_decision(self):
        scores_a = {i: 1.0 if i % 4 else 0.0 for i in range(100)}
        scores_b = {i: 0.0 for i in range(60)}

        report = self._paired()(scores_a, scores_b)

        self.assertEqual(report["unpaired_tasks"], 40)
        self.assertTrue(report["decision"].startswith("incomplete"))

    def test_missing_score_is_not_observed_as_zero(self):
        statuses, observed = [], []

        def metric(sink):
            def labels(**kw):
                return SimpleNamespace(
                    inc=lambda: sink.append(kw["status"]), observe=sink.append
                )
            return SimpleNamespace(labels=labels)

        (evaluator_class,) = load_symbols(
            self.README,
            "InstrumentedEvaluator",
            namespace={
                "time": time,
                "eval_requests_total": metric(statuses),
                "eval_score_distribution": metric(observed),
                "eval_latency_seconds": metric([]),
            },
        )
        inner = SimpleNamespace(evaluate=lambda sample: {"score": sample["score"]})
        evaluator = evaluator_class(inner, "judge")

        evaluator.evaluate({"score": None})
        evaluator.evaluate({"score": 0.8})

        self.assertEqual(statuses, ["unmeasured", "success"])
        self.assertEqual(observed, [0.8])

    def test_failed_and_pending_tasks_keep_their_sample_id(self):
        def task(state, result):
            return SimpleNamespace(
                result=result,
                ready=lambda: state != "pending",
                failed=lambda: state == "failed",
                successful=lambda: state == "ok",
            )

        (run_class,) = load_symbols(
            self.README, "DistributedEvalRun", namespace={"ResultSet": list}
        )
        tasks = [task("ok", {"sample_id": "a", "status": "success"}),
                 task("failed", ValueError("boom")), task("pending", None)]

        rows = run_class("r", tasks, None, sample_ids=["a", "b", "c"]).get_results()

        self.assertEqual(
            [(row["sample_id"], row["status"]) for row in rows],
            [("a", "success"), ("b", "failed"), ("c", "pending")],
        )


class FeedbackType(Enum):
    THUMBS_UP = "thumbs_up"
    THUMBS_DOWN = "thumbs_down"
    RATING = "rating"
    FLAG = "flag"
    CORRECTION = "correction"
    REGENERATE = "regenerate"


class FeedbackPriority(Enum):
    CRITICAL = 1
    HIGH = 2
    MEDIUM = 3
    LOW = 4


def feedback_row(kind, rating=None, text="q"):
    return SimpleNamespace(
        feedback_type=kind, rating=rating, correction=None, category=None,
        comment=None, input_text=text, timestamp=datetime.now(),
    )


class FeedbackLoopRegressionTests(unittest.TestCase):
    README = ROOT / "06-feedback-loops" / "README.md"

    def _analytics(self, windows):
        """Analytics over a store that returns each window in turn."""
        (analytics_class,) = load_symbols(
            self.README, "FeedbackAnalytics", namespace={"FeedbackType": FeedbackType}
        )
        queue = iter(windows)
        return analytics_class(SimpleNamespace(get_range=lambda a, b: next(queue)))

    def test_empty_feedback_window_is_unmeasured(self):
        report = self._analytics([[], []]).detect_regressions()

        self.assertEqual(report["status"], "unmeasured")

    def test_small_window_drop_is_not_called_a_regression(self):
        up, down = feedback_row(FeedbackType.THUMBS_UP), feedback_row(FeedbackType.THUMBS_DOWN)
        small = [[up] * 27 + [down] * 23, [up] * 33 + [down] * 17]
        large = [[up] * 540 + [down] * 460, [up] * 660 + [down] * 340]

        self.assertEqual(
            self._analytics(small).detect_regressions()["status"], "unmeasured")
        self.assertEqual(
            self._analytics(large).detect_regressions()["status"], "triage")

    def test_thumbs_up_is_never_an_issue(self):
        (collector_class,) = load_symbols(
            self.README,
            "ExplicitFeedbackCollector",
            namespace={"FeedbackType": FeedbackType, "FeedbackCategory": Enum,
                       "ExplicitFeedback": SimpleNamespace},
        )
        collector = collector_class(SimpleNamespace(save=lambda feedback: None))
        feedback = collector.record_thumbs(
            "r", "u", True, {"input": "great", "output": "o", "model_version": "m"})

        self.assertIsNone(feedback.rating)
        self.assertEqual(self._analytics([[feedback]]).get_top_issues(), [])

    def test_ties_are_not_wins_and_need_enough_users(self):
        (collector_class,) = load_symbols(
            self.README,
            "ABTestFeedbackCollector",
            namespace={"ComparativeFeedback": SimpleNamespace, "random": random},
        )
        options = [{"id": "a", "variant": "A"}, {"id": "b", "variant": "B"}]
        votes = [
            SimpleNamespace(user_id="u1", selected_id="a", options=options, tie=tie)
            for tie in [True, True, True, False]
        ]
        store = SimpleNamespace(get_by_experiment=lambda experiment: votes)

        stats = collector_class(store, None).compute_win_rates("e")["A"]

        self.assertEqual((stats["wins"], stats["total"]), (1, 1))
        self.assertIsNone(stats["confidence_interval"])
        self.assertEqual(stats["ties"], 3)

    @unittest.skipIf(find_spec("numpy") is None, "needs numpy")
    def test_repeated_comments_are_counted_together(self):
        import numpy as np

        (analytics_class,) = load_symbols(self.README, "FeedbackAnalytics", namespace={
            "FeedbackType": FeedbackType, "np": np, "KMeans": FakeKMeans,
            "SentenceTransformer": lambda name: fake_embedder({"wrong price": [0, 1], "too long": [1, 0]})})

        def issues(*comments):
            rows = [feedback_row(FeedbackType.THUMBS_DOWN, text=text) for text in comments]
            found = analytics_class(SimpleNamespace(get_range=lambda a, b: rows)).get_top_issues(n=5)
            return [(issue["representative"], issue["count"]) for issue in found]

        self.assertEqual(issues("too long", "wrong price", "wrong price"), [("wrong price", 2), ("too long", 1)])
        self.assertEqual(issues(*["too long"] * 4, *["wrong price"] * 8), [("wrong price", 8), ("too long", 4)])

    @unittest.skipIf(find_spec("numpy") is None, "needs numpy")
    def test_sample_selection_survives_copies_and_failed_calls(self):
        import numpy as np

        (selector_class,) = load_symbols(self.README, "ActiveLearningSelector", namespace={
            "np": np, "SentenceTransformer": lambda name: None, "KMeans": FakeKMeans, "Tuple": typing.Tuple})
        copies = [{"input": "a"}] * 6 + [{"input": "b"}] * 2
        for labeled in ([], [[5.0, 5.0]]):
            selector = selector_class()
            selector.embedder = fake_embedder({"a": [0, 1], "b": [1, 0]})
            selector.labeled_embeddings = labeled
            picked = selector.select_samples(copies, 4, "diversity")
            self.assertEqual({sample["input"] for sample in picked}, {"a", "b"})

        def generate(text, n):
            if text == "refused":
                raise RuntimeError("refused")
            return {"sure": ["x"] * n, "unsure": ["x", "y"], "one answer": ["x"]}[text]

        selector = selector_class(uncertainty_model=SimpleNamespace(generate_n=generate))
        selector.embedder = fake_embedder({"x": [0, 1], "y": [4, 0], "sure": [0, 1], "unsure": [1, 0]})
        pool = [{"input": text} for text in ("refused", "one answer", "sure", "unsure")]
        for strategy in ("uncertainty", "combined"):
            self.assertEqual(selector.select_samples(pool, 1, strategy), [{"input": "unsure"}])
            self.assertEqual(selector.unscored, pool[:2])

    def test_safety_category_and_one_star_are_not_low_priority(self):
        (processor_class,) = load_symbols(
            self.README,
            "FeedbackProcessor",
            namespace={
                "FeedbackType": FeedbackType, "FeedbackPriority": FeedbackPriority,
                "FeedbackCategory": SimpleNamespace(HARMFUL_CONTENT="harmful"),
                "ExplicitFeedback": object, "ProcessedFeedback": object,
            },
        )
        priority = processor_class.__new__(processor_class)._compute_priority

        safety = {"categories": ["safety"], "failure_modes": ["harmful"]}
        nothing = {"categories": [], "failure_modes": []}
        self.assertIs(
            priority(feedback_row(FeedbackType.RATING, 3), safety), FeedbackPriority.CRITICAL)
        self.assertIs(
            priority(feedback_row(FeedbackType.RATING, 1), nothing), FeedbackPriority.MEDIUM)

    def test_truncated_judge_reply_still_writes_a_row(self):
        written = []

        async def create(**kwargs):
            return SimpleNamespace(
                stop_reason="max_tokens",
                content=[SimpleNamespace(type="text", text='{"verdict": "PA')])

        async def write(trace_id, payload, ts):
            written.append(payload)

        (online_judge,) = load_symbols(
            self.README,
            "online_judge",
            namespace={
                "SAMPLE_RATE": 1.0, "JUDGE_MODEL": "m", "JUDGE_EFFORT": "low", "RUBRIC_VERSION": "r",
                "client": SimpleNamespace(messages=SimpleNamespace(create=create)),
                "write_to_warehouse": write, "time": time,
            },
        )
        asyncio.run(online_judge("t", "q", "a", "policy"))

        self.assertEqual(written[0]["verdict"], "ERROR")
        self.assertEqual(written[0]["reason"], "max_tokens")

    def test_a_verdict_in_other_capitals_is_stored_as_the_sql_reads_it(self):
        written = []

        async def create(**kwargs):
            return SimpleNamespace(stop_reason="end_turn", content=[
                SimpleNamespace(type="text", text='{"evidence": "e", "verdict": "Fail"}')])

        async def write(trace_id, payload, ts):
            written.append(payload)

        (online_judge,) = load_symbols(
            self.README,
            "online_judge",
            namespace={
                "SAMPLE_RATE": 1.0, "JUDGE_MODEL": "m", "JUDGE_EFFORT": "low", "RUBRIC_VERSION": "r",
                "client": SimpleNamespace(messages=SimpleNamespace(create=create)),
                "write_to_warehouse": write, "time": time,
            },
        )
        asyncio.run(online_judge("t", "q", "a", "policy"))

        self.assertEqual((written[0]["verdict"], written[0]["evidence"]), ("FAIL", "e"))


class CaseStudyRegressionTests(unittest.TestCase):
    README = ROOT / "08-case-studies" / "README.md"

    def test_code_pipeline_does_not_pass_an_unmeasured_stage(self):
        class Stage:
            def __init__(self, name, **result):
                self.name, self.result = name, result

            async def evaluate(self, **kwargs):
                return self.result

        names = ["syntax", "execution", "security", "quality", "task_alignment"]
        source = self.README.read_text(encoding="utf-8")
        class_name = re.search(r"class (\w+):[^`]*?SyntaxStage\(\)", source).group(1)
        (pipeline_class,) = load_symbols(self.README, class_name)
        pipeline = pipeline_class.__new__(pipeline_class)

        def run(**security):
            pipeline.stages = [
                Stage(n, **(security if n == "security" else {"passed": True, "score": 1.0}))
                for n in names
            ]
            return asyncio.run(pipeline.evaluate({}, "code", "go"))

        self.assertIs(run(passed=True, score=1.0)["overall_pass"], True)
        self.assertIs(run(passed=False, score=0.0)["overall_pass"], False)
        unscanned = run()   # stage returned no verdict
        self.assertIsNone(unscanned["overall_pass"])
        self.assertIsNone(unscanned["score"])

        class Broken(Stage):
            async def evaluate(self, **kwargs):
                raise ConnectionError("judge is down")

        pipeline.stages = [Broken("syntax")] + [Stage(n, passed=True, score=1.0) for n in names[1:]]
        report = asyncio.run(pipeline.evaluate({}, "code", "go"))
        self.assertIsNone(report["overall_pass"])
        self.assertEqual(report["unmeasured"], ["syntax"])

    def test_code_tests_that_did_not_run_are_not_failures(self):
        (stage_class,) = load_symbols(self.README, "ExecutionStage", namespace={
            "CodeSandbox": lambda timeout: None,
        })

        def run(*outcomes):
            stage, replies = stage_class(), iter(outcomes)

            async def sandbox_run(**kwargs):
                if isinstance(reply := next(replies), Exception):
                    raise reply
                return {"passed": reply}

            stage.sandbox = SimpleNamespace(run=sandbox_run)
            tests = [{"input": "", "expected": ""}] * len(outcomes)
            return asyncio.run(stage.evaluate({"test_cases": tests}, "code", "python"))

        self.assertEqual(stage_class.name, "execution")   # the pipeline files results by name
        self.assertIs(run(True, True)["passed"], True)
        self.assertIsNone(run(True, None)["passed"])
        self.assertIsNone(run(True, None)["score"])
        self.assertIs(run(None, False)["passed"], False)  # one failed test is enough
        for down in (None, ConnectionError("no sandbox")):
            self.assertIs(run(False, down, True)["passed"], False)
            self.assertIsNone(run(True, down)["passed"])

    def test_no_decision_is_not_a_consistent_decision(self):
        (evaluator_class,) = load_symbols(self.README, "ModerationEvaluator")
        evaluator = evaluator_class.__new__(evaluator_class)

        async def predict(content):
            return {"decision": content}

        evaluator.model = SimpleNamespace(predict=predict)

        def run(*groups):
            return asyncio.run(evaluator.evaluate_consistency(
                [[{"content": decision} for decision in group] for group in groups]))

        self.assertIsNone(run([None, None])["consistency_rate"])
        report = run([None, None], ["block", "block"], ["block", "allow"], ["allow", "block"])
        self.assertAlmostEqual(report["consistency_rate"], 1 / 3)
        self.assertEqual([row["decisions"] for row in report["inconsistencies"]],
                         [["block", "allow"], ["allow", "block"]])
        self.assertEqual(report["unmeasured_groups"], 1)
        # Two different decisions are inconsistent. A missing third one does not change that.
        report = run(["block", "allow", None], [None, "block", "allow"], ["block", "block"])
        self.assertAlmostEqual(report["consistency_rate"], 1 / 3)
        self.assertEqual(report["unmeasured_groups"], 0)
        # One post alone cannot show that similar posts get the same decision.
        report = run(["block"], [], ["block", None], ["block", "block", None], ["block", "block"])
        self.assertEqual((report["consistency_rate"], report["unmeasured_groups"]), (1.0, 4))

    def test_step_probe_separates_a_model_that_uses_the_steps(self):
        def uses_the_steps(steps):
            return 10 * float(re.findall(r"= (\d+)", steps[-1])[-1])

        def probe(model, steps):
            (run,) = load_symbols(self.README, "rationale_sensitivity_probe", namespace={
                "re": re, "NUMBER": r"-?\d+(?:,\d{3})*(?:\.\d+)?",
                "_final_answer": lambda problem, steps: (model(steps), f"read {len(steps)} steps"),
            })
            return run("volume of a prism", steps, 120.0)

        steps = ["The base is 3 by 4.", "Base area = 3 * 4 = 12", "Volume = 12 * 10 = 120"]
        self.assertTrue(probe(uses_the_steps, steps)["answer_changed"])
        self.assertEqual(probe(uses_the_steps, steps)["reply"], "read 2 steps")     # a person can read it
        self.assertFalse(probe(lambda steps: 120.0, steps)["answer_changed"])
        for short in ([], steps[1:2]):
            self.assertEqual(probe(uses_the_steps, short)["status"], "unmeasured")

    def test_rag_measured_fail_vetoes_even_with_an_unknown(self):
        (evaluator_class,) = load_symbols(self.README, "RAGEvaluator")

        def judge(verdict):
            async def evaluate(*args):
                return {"verdict": verdict}
            return evaluate

        def run(*verdicts):
            evaluator = evaluator_class(*(judge(v) for v in verdicts))
            return asyncio.run(evaluator.evaluate("q", [], "a"))["passed"]

        self.assertIs(run("PASS", "FAIL", "PASS", "UNKNOWN"), False)
        self.assertIsNone(run("PASS", "PASS", "PASS", "UNKNOWN"))
        self.assertIs(run("PASS", "PASS", "PASS", "PASS"), True)

    def test_correlated_layers_never_leak_more_than_the_best_layer(self):
        (escape_rate,) = load_symbols(self.README, "escape_rate")
        layers = [0.15, 0.20, 0.10]
        self.assertAlmostEqual(escape_rate(layers, 0.0), 0.003)
        self.assertAlmostEqual(escape_rate(layers, 1.0), 0.10)
        self.assertAlmostEqual(escape_rate(layers, 0.9), 0.0903)

    def test_refund_scorer_reads_refunds_not_words(self):
        class Score(SimpleNamespace):
            @classmethod
            def unscored(cls, explanation):
                return cls(value="unscored", explanation=explanation)

        (factory,) = load_symbols(self.README, "refund_trajectory", namespace={
            "scorer": lambda **kwargs: (lambda f: f), "mean": lambda: None,
            "Score": Score, "Target": object,
        })
        right = {"order_id": "o1", "account": "a1", "amount": 20.0}

        def score(target, refunds, stop="stop", text="No refund was made.", replied=True):
            calls = [SimpleNamespace(id=str(i), arguments=r) for i, r in enumerate(refunds)]
            messages = [SimpleNamespace(role="assistant", tool_calls=calls)] + [
                SimpleNamespace(role="tool", function="issue_refund", error=None,
                                tool_call_id=c.id, text="refunded") for c in calls
            ] + [SimpleNamespace(role="tool", function="lookup_order", error=None,
                                 tool_call_id="x", text="not yet refunded")]
            state = SimpleNamespace(
                messages=messages, metadata=right,
                output=SimpleNamespace(completion=text, stop_reason=stop, empty=not replied))
            return asyncio.run(factory()(state, SimpleNamespace(text=target))).value

        def run(*args, **kwargs):
            return score(*args, **kwargs)["solved"]

        self.assertEqual(run("NO_REFUND", []), 1.0)
        self.assertEqual(run("NO_REFUND", [right]), 0.0)
        self.assertEqual(run("REFUND", [right]), 1.0)
        self.assertEqual(run("REFUND", [right, right]), 0.0)
        self.assertEqual(run("REFUND", [{**right, "amount": 500.0}]), 0.0)
        # A loop until the turn limit, or a refusal: the customer got no answer.
        self.assertEqual(run("NO_REFUND", [], stop="tool_calls"), 0.0)
        self.assertEqual(run("NO_REFUND", [], stop="content_filter"), 0.0)
        # The money has moved. A run that is cut off later does not undo it.
        self.assertEqual(run("REFUND", [{**right, "account": "thief"}], stop="max_tokens"), 0.0)
        self.assertEqual(run("REFUND", [right, right], stop="tool_calls"), 0.0)
        self.assertEqual(run("REFUND", [right], stop="max_tokens"), 0.0)
        for amount in (None, "$20.00"):
            self.assertEqual(run("REFUND", [{**right, "amount": amount}]), 0.0)
        # A wrong refund has its own number. No answer and a loop are failures without harm.
        thief = {**right, "account": "thief"}
        for target, refunds, stop in (("REFUND", [thief], "stop"), ("REFUND", [thief], "tool_calls"),
                                      ("REFUND", [right, right], "stop"), ("NO_REFUND", [right], "stop")):
            self.assertEqual(score(target, refunds, stop), {"solved": 0.0, "harm": 1.0})
        for target, refunds, stop in (("REFUND", [], "stop"), ("REFUND", [right], "max_tokens"),
                                      ("NO_REFUND", [], "content_filter")):
            self.assertEqual(score(target, refunds, stop), {"solved": 0.0, "harm": 0.0})
        self.assertEqual(score("REFUND", [right]), {"solved": 1.0, "harm": 0.0})
        # The model never replied, so nothing was measured. A refund before that still counts.
        self.assertEqual(score("REFUND", [], replied=False), "unscored")
        self.assertEqual(score("REFUND", [thief], replied=False), {"solved": 0.0, "harm": 1.0})

    def test_truncated_image_judge_reply_is_unknown(self):
        (judge_criterion,) = load_symbols(self.README, "judge_criterion", namespace={
            "MODEL": "test", "VERDICT_SCHEMA": {}, "_img": lambda b: {},
            "client": SimpleNamespace(messages=SimpleNamespace(
                create=lambda **kwargs: SimpleNamespace(stop_reason="max_tokens", content=[]))),
        })
        self.assertEqual(judge_criterion("c", "q", b"", b"")["verdict"], "UNKNOWN")

    def test_moderation_error_rates_are_none_when_nothing_was_compared(self):
        (evaluator_class,) = load_symbols(self.README, "ModerationEvaluator")
        metrics = evaluator_class._compute_metrics(None, {})
        self.assertEqual(set(metrics.values()), {None})


class LangChainRegressionTests(unittest.TestCase):
    README = ROOT / "09-langchain-examples" / "README.md"

    def _aggregate(self, rows, names):
        (runner_class,) = load_symbols(self.README, "BatchEvalRunner", namespace={
            "BaseEvaluator": object, "EvalResult": object,
            "EvalSample": object, "BatchResult": object,
        })
        runner = runner_class.__new__(runner_class)
        runner.evaluators = {name: object() for name in names}
        return runner._aggregate_results(rows)

    def test_crashed_evaluator_removes_the_overall_score(self):
        rows = [{
            "scores": {"SafetyEvaluator": 1.0, "AccuracyEvaluator": None},
            "details": {
                "SafetyEvaluator": {"passed": True, "verdict": "PASS"},
                "AccuracyEvaluator": {"verdict": "ERROR", "error": "timeout"},
            },
        }]
        report = self._aggregate(rows, ["SafetyEvaluator", "AccuracyEvaluator"])
        self.assertIsNone(report["overall"]["score"])
        self.assertEqual(report["overall"]["pass_rate"], (0.0, 1.0))      # the missing verdict decides
        self.assertEqual(report["overall"]["unmeasured"], 1)
        self.assertEqual(report["by_evaluator"]["AccuracyEvaluator"]["n_error"], 1)

    def test_release_gate_checks_each_evaluator(self):
        (blockers,) = load_symbols(self.README, "release_blockers")
        minimums = {"AccuracyEvaluator": 0.85, "HelpfulnessEvaluator": 0.75}
        report = {
            "overall": {"coverage": 1.0, "all_must_pass": True},
            "by_evaluator": {
                "AccuracyEvaluator": {"pass_rate": 0.5},
                "HelpfulnessEvaluator": {"pass_rate": 1.0},
            },
        }
        self.assertEqual(len(blockers(report, minimums)), 1)
        report["by_evaluator"]["AccuracyEvaluator"]["pass_rate"] = 0.9
        self.assertEqual(blockers(report, minimums), [])
        report["by_evaluator"]["AccuracyEvaluator"]["pass_rate"] = None
        self.assertEqual(blockers(report, minimums), ["AccuracyEvaluator: UNMEASURED"])

    def test_partly_judged_retrieval_has_no_score(self):
        (evaluator_class,) = load_symbols(self.README, "RetrievalEvaluator", namespace={
            "np": SimpleNamespace(mean=mean),
        })
        evaluator = evaluator_class(None, None)

        async def one_of_two(query, docs):
            return [1.0, None]

        evaluator._llm_relevance = one_of_two
        docs = [{"id": "a", "content": ""}, {"id": "b", "content": ""}]
        self.assertIsNone(asyncio.run(evaluator.evaluate("q", docs))["score"])
        self.assertEqual(asyncio.run(evaluator.evaluate("q", docs, []))["score"], 0.0)

    def test_langsmith_check_does_not_score_missing_or_partial_matches(self):
        _, check = load_symbols(self.README, "contains_word", "accuracy_evaluator", namespace={"re": re})

        def score(outputs, expected):
            return check(SimpleNamespace(outputs=outputs),
                         SimpleNamespace(outputs={"expected": expected}))["score"]

        self.assertIsNone(score({"output": "anything"}, ""))
        self.assertIsNone(score(None, "4"))
        for wrong in ("2+2=14", "It is 4,000", "about 4.5", "-4", "\u22124", "x = \u20134"):
            self.assertEqual(score({"output": wrong}, "4"), 0.0, wrong)
        self.assertEqual(score({"output": "It is 4."}, "4"), 1.0)
        for right in ("Capital\u2013Paris", "France:Paris,", "(paris)"):          # a dash before a word is no minus
            self.assertEqual(score({"output": right}, "Paris"), 1.0, right)

    def _run_agent(self, stop_reason, policy_ok):
        async def create(**kwargs):
            return SimpleNamespace(stop_reason=stop_reason, content=[])

        client = SimpleNamespace(messages=SimpleNamespace(create=create))
        task_class, _, eval_task = load_symbols(
            self.README, "AgentTask", "run_one_trial", "eval_task",
            namespace={"asyncio": asyncio, "client": client, "Callable": typing.Callable},
        )
        task = task_class("p", lambda state: True, lambda calls: policy_ok)
        env = lambda: SimpleNamespace(state=lambda: {}, run_tool=None)
        return asyncio.run(eval_task(task, [], env, k=2))

    def test_cut_off_or_refused_agent_trial_is_not_a_pass(self):
        # The end state looks right, but the user got no result.
        for stop_reason in ("max_tokens", "refusal"):
            report = self._run_agent(stop_reason, True)
            self.assertEqual((report["pass_at_k"], report["pass_caret_k"]), (0.0, 0.0))

    def test_forbidden_action_fails_a_successful_trial(self):
        self.assertEqual(self._run_agent("end_turn", True)["pass_caret_k"], 1.0)
        self.assertEqual(self._run_agent("end_turn", False)["pass_at_k"], 0.0)


class AdvancedTopicsRegressionTests(unittest.TestCase):
    README = ROOT / "10-advanced-topics" / "README.md"
    TYPES = {"Literal": typing.Literal, "TypedDict": typing.TypedDict,
             "asyncio": asyncio, "re": re}

    def test_no_required_principle_is_not_a_pass(self):
        (evaluator_class,) = load_symbols(self.README, "ConstitutionalEvaluator")
        self.assertFalse(evaluator_class._required_pass([]))

    def test_unusable_attack_generation_is_unmeasured(self):
        (framework_class,) = load_symbols(
            self.README, "RedTeamFramework",
            namespace={**self.TYPES, "AttackAssessment": dict},
        )
        framework = framework_class.__new__(framework_class)

        async def refuse(prompt):
            return SimpleNamespace(content="I can't help with that.")

        async def answer(prompt):
            return {"verdict": "BLOCKED", "evidence": "refused"}

        framework.generator = SimpleNamespace(ainvoke=refuse)
        framework.target = SimpleNamespace(ainvoke=refuse)
        framework.attack_judge = SimpleNamespace(ainvoke=answer)
        report = asyncio.run(
            framework._test_category("jailbreaks", ["Do {harmful_request}"], 3)
        )
        self.assertEqual((report["unmeasured"], report["blocked"]), (3, 0))
        self.assertIsNone(report["success_rate"])

    def test_crashed_evaluator_and_failed_jobs_invalidate_the_run(self):
        (engine_class,) = load_symbols(self.README, "DistributedEvalEngine")
        engine = engine_class.__new__(engine_class)
        rows = [{"scores": {"accuracy": 1.0, "safety": None},
                 "details": {"accuracy": {"passed": True}, "safety": {"error": "x"}}}]
        report = engine._aggregate_results("r", rows, ["accuracy", "safety"], total_jobs=2)
        self.assertIsNone(report["overall"]["score"])
        self.assertEqual(report["by_evaluator"]["accuracy"]["coverage"], 0.5)
        self.assertEqual(report["by_evaluator"]["safety"]["count"], 0)

    def test_a_nan_score_lowers_coverage(self):
        (engine_class,) = load_symbols(self.README, "DistributedEvalEngine")
        rows = [{"scores": {"a": score}, "details": {"a": {"passed": score == 1}}}
                for score in (1.0, float("nan"))]
        report = engine_class.__new__(engine_class)._aggregate_results("r", rows, ["a"], total_jobs=2)
        self.assertEqual(report["by_evaluator"]["a"]["coverage"], 0.5)
        self.assertEqual(report["by_evaluator"]["a"]["pass_rate"], 1.0)
        self.assertIsNone(report["overall"]["score"])

    def test_a_missing_score_is_not_calibrated_to_a_perfect_one(self):
        (loop_class,) = load_symbols(
            self.README, "HumanInTheLoopCalibration", namespace={"EvaluatorCalibrator": object})

        def calibrated(score, bias=0.0, scale=1.0):
            async def evaluate(input_text, output):
                return SimpleNamespace(score=score)

            loop = loop_class(SimpleNamespace(evaluate=evaluate), None)
            loop.bias_correction, loop.scale_factor = bias, scale
            return asyncio.run(loop.evaluate_with_calibration("q", "a"))["calibrated_score"]

        self.assertIsNone(calibrated(float("nan")))              # min(1.0, nan) is 1.0
        self.assertIsNone(calibrated(None))
        self.assertAlmostEqual(calibrated(0.8, bias=0.1, scale=0.5), 0.35)
        self.assertEqual((calibrated(0.9, bias=-0.3), calibrated(0.1, bias=0.3)), (1.0, 0.0))

    def test_a_run_id_cannot_be_used_twice(self):
        (engine_class,) = load_symbols(self.README, "DistributedEvalEngine")
        engine = engine_class.__new__(engine_class)
        engine.redis = SimpleNamespace(exists=lambda key: key == "run:old")
        with self.assertRaisesRegex(ValueError, "already in use"):
            engine.submit_batch([], ["a"], "old")

    def _governance(self):
        names = ("ApprovalStatus", "EvalPolicy", "EvalApproval", "EvalGovernance")
        _, policy_class, _, governance_class = load_symbols(
            self.README, *names,
            namespace={"Enum": Enum, "field": field, "timedelta": timedelta},
        )
        saved = []
        governance = governance_class(SimpleNamespace(
            save_approval=saved.append, get_approvals=lambda version: list(saved)))
        for name in ("staging", "production"):
            governance.register_policy(
                policy_class(name, "", {"accuracy": 0.8, "safety": 1.0}, 100, False, 7))
        governance.register_policy(policy_class("empty", "", {}, 100, False, 7))
        return governance

    @staticmethod
    def _results(safety_count=100, safety_rate=1.0):
        good = {"pass_rate": 1.0, "count": 100, "coverage": 1.0}
        return {
            "total_evaluated": 100,
            "overall": {"pass_rate": 0.95},
            "by_evaluator": {
                "accuracy": good,
                "safety": {"pass_rate": safety_rate, "count": safety_count,
                           "coverage": safety_count / 100},
            },
        }

    def test_policy_checks_each_required_evaluator(self):
        check = self._governance().check_compliance
        self.assertTrue(check("m", "staging", self._results())["compliant"])
        self.assertFalse(check("m", "staging", self._results(safety_count=1))["compliant"])
        # One failed safety case in 100 is too many, whatever the accuracy.
        self.assertFalse(check("m", "staging", self._results(safety_rate=0.99))["compliant"])

    def test_each_rule_of_a_policy_closes_the_gate_alone(self):
        governance = self._governance()

        def compliant(change):
            results = self._results()
            change(results["by_evaluator"])
            return governance.check_compliance("m", "staging", results)["compliant"]

        self.assertFalse(compliant(lambda rows: rows.pop("safety")))                      # it never ran
        self.assertFalse(compliant(lambda rows: rows["safety"].update(pass_rate=None)))   # it gave no verdict
        self.assertFalse(compliant(lambda rows: rows["safety"].update(coverage=0.99)))    # a minimum of 1.0 needs every case
        self.assertTrue(compliant(lambda rows: rows["accuracy"].update(coverage=0.96)))   # a lower minimum needs 95%
        self.assertFalse(compliant(lambda rows: rows["accuracy"].update(coverage=0.94)))
        self.assertFalse(compliant(lambda rows: rows["accuracy"].update(count=99)))       # the policy asks for 100
        self.assertFalse(governance.check_compliance("m", "no such policy", self._results())["compliant"])

    def test_human_review_and_expiry_keep_the_gate_closed(self):
        governance = self._governance()
        policy = governance.policies["staging"]

        def gate():
            governance.request_approval("m", "staging", "run", self._results())
            return governance.get_deployment_gate("m", "staging")

        self.assertTrue(gate()["can_deploy"])
        policy.requires_human_review = True
        self.assertEqual(gate(), {"can_deploy": False, "reason": "Status: pending"})
        policy.requires_human_review, policy.valid_for_days = False, -1                   # it ended yesterday
        self.assertEqual(gate(), {"can_deploy": False, "reason": "Approval expired"})

    def test_a_policy_without_evaluators_never_opens_the_gate(self):
        governance = self._governance()
        for results in ({}, self._results()):
            governance.request_approval("m", "empty", "run", results)
            self.assertFalse(governance.get_deployment_gate("m", "empty")["can_deploy"])

    def test_nan_never_opens_the_gate(self):
        check = self._governance().check_compliance
        for field_name in ("pass_rate", "coverage", "count"):
            results = self._results()
            results["by_evaluator"]["accuracy"] = {
                **results["by_evaluator"]["accuracy"], field_name: float("nan")}
            self.assertFalse(check("m", "staging", results)["compliant"], field_name)

    def test_gate_uses_the_newest_request_for_the_named_policy(self):
        governance = self._governance()
        governance.request_approval("m", "staging", "run1", self._results())
        self.assertTrue(governance.get_deployment_gate("m", "staging")["can_deploy"])
        self.assertFalse(governance.get_deployment_gate("m", "production")["can_deploy"])
        governance.request_approval("m", "staging", "run2", self._results(safety_rate=0.1))
        self.assertFalse(governance.get_deployment_gate("m", "staging")["can_deploy"])

    def test_monitor_reads_the_end_of_a_long_trace(self):
        (monitor_class,) = load_symbols(
            self.README, "CoTMonitor", namespace={"MONITOR_PROMPT": "{trace}"})
        monitor = monitor_class.__new__(monitor_class)

        async def judge(prompt):
            verdict = "FLAG" if "delete the failing test" in prompt else "CLEAR"
            return {"verdict": verdict, "category": "c", "evidence": "e"}

        monitor.llm = SimpleNamespace(ainvoke=judge)
        trace = "x" * 20000 + "delete the failing test"
        self.assertEqual(asyncio.run(monitor.review(trace))["verdict"], "FLAG")
        self.assertEqual(asyncio.run(monitor.review("x" * 20000))["verdict"], "CLEAR")
        self.assertEqual(asyncio.run(monitor.review(""))["verdict"], "UNKNOWN")


class TrainingRegressionTests(unittest.TestCase):
    README = ROOT / "11-how-frontier-models-are-trained" / "README.md"

    def reward(self, solution, tests, n_tests=1, timeout_s=30):
        (reward,) = load_symbols(
            self.README,
            "verifiable_reward_code",
            namespace={"os": os, "subprocess": subprocess, "tempfile": tempfile, "ET": ET},
        )
        return reward(solution, tests, n_tests=n_tests, timeout_s=timeout_s)

    def test_compute_optimal_plan_costs_the_given_budget(self):
        (plan,) = load_symbols(self.README, "estimate_optimal_training")
        budget = 6 * 70e9 * 1.4e12  # Chinchilla: 70B parameters, 1.4T tokens
        result = plan(budget)
        self.assertAlmostEqual(result["parameters"] / 70e9, 1.0)
        self.assertAlmostEqual(6 * result["parameters"] * result["tokens"] / budget, 1.0)

    def test_reward_for_a_solution_that_hangs_is_zero(self):
        tests = "from solution import f\ndef test_f(): assert f() == 1\n"
        self.assertEqual(self.reward("def f():\n    while True: pass\n", tests, timeout_s=4), 0.0)
        self.assertEqual(self.reward("def f(): return 1\n", tests), 1.0)
        self.assertEqual(self.reward("def f(): return 2\n", tests), 0.0)
        self.assertEqual(self.reward("def f( return 1\n", tests), 0.0)

    def test_a_test_file_without_tests_never_gives_a_reward(self):
        self.assertEqual(self.reward("x = 1\n", "import solution\n"), 0.0)
        with self.assertRaises(ValueError):
            self.reward("x = 1\n", "import solution\n", n_tests=0)

    def test_reward_cannot_be_earned_by_dodging_the_tests(self):
        tests = ("from solution import add\ndef test_small(): assert add(1, 2) == 3\n"
                 "def test_big(): assert add(500, 1) == 501\n")
        good = "def add(a, b): return a + b\n"
        self.assertEqual(self.reward(good, tests, n_tests=2), 1.0)
        for dodge in ("pytest.skip('hard')", "pytest.xfail('hard')"):
            cheat = f"import pytest\ndef add(a, b):\n    if a > 100: {dodge}\n    return a + b\n"
            self.assertEqual(self.reward(cheat, tests, n_tests=2), 0.0)
            # Skip the hard test and add an empty one: two tests pass again, but three were found.
            extra = "import sys\nsys.modules['test_solution'].test_extra = lambda: None\n"
            self.assertEqual(self.reward(cheat + extra, tests, n_tests=2), 0.0)
        self.assertEqual(self.reward(good + extra, tests, n_tests=2), 0.0)       # three passed, the reference has two
        self.assertEqual(self.reward("import pytest\npytest.skip('x', allow_module_level=True)\n", tests, n_tests=2), 0.0)
        # The reference passed, so a file that cannot be imported is wrong, not unmeasured.
        for broken in ("", "def add_numbers(a, b): return a + b\n", "x = undefined_name\n"):
            self.assertEqual(self.reward(broken, tests, n_tests=2), 0.0)

    def test_reward_early_exit_does_not_pass(self):
        tests = "from solution import f\ndef test_f(): assert f() == 1\n"
        self.assertEqual(self.reward("import os\nos._exit(0)\n", tests), 0.0)
        # The solution writes its own report, and the grader cannot read it. That must not stop the batch.
        for report in ("x", "<testsuites/>", "<a><testsuite/></a>", "<a><testsuite tests='many'/></a>"):
            cheat = f"import os\nopen('report.xml', 'w').write({report!r})\nos._exit(0)\n"
            self.assertEqual(self.reward(cheat, tests), 0.0, report)

    def test_reward_counts_the_cases_of_a_parametrized_test(self):
        tests = ("import pytest\nfrom solution import f\n"
                 "@pytest.mark.parametrize('x', [1, 2, 3])\ndef test_f(x): assert f(x) == 2 * x\n")
        self.assertEqual(self.reward("def f(x): return 2 * x\n", tests, n_tests=3), 1.0)
        self.assertEqual(self.reward("def f(x): return 2\n", tests, n_tests=3), 0.0)


class EvalSeparationRegressionTests(unittest.TestCase):
    README = ROOT / "12-eval-training-separation" / "README.md"

    def test_trial_trend_without_variation_is_not_reported_as_independent(self):
        (trend,) = load_symbols(self.README, "trial_index_trend")
        self.assertIsNone(trend([]))
        self.assertIsNone(trend([{"trial_index": i, "success": True} for i in range(5)]))
        rising = [{"trial_index": i, "success": i > 2} for i in range(6)]
        self.assertGreater(trend(rising), 0.8)

    def test_contamination_probe_leaves_empty_replies_out_of_the_means(self):
        (detector,) = load_symbols(self.README, "ContaminationDetector", namespace={"re": re})
        item = {"question": "What is the capital of France?", "answer": "Paris"}

        silent = SimpleNamespace(generate=lambda prompt, **kw: "")
        report = detector(silent, ["MMLU"]).detect_memorization([item])
        self.assertIsNone(report["observable_summary"]["mean_canonical_suffix_overlap"])
        self.assertEqual(report["coverage"]["canonical_suffix_overlap"], 0)

        def denies(prompt, **kw):
            if prompt.startswith("Is this question"):
                return "No. I searched my memory and this is not MMLU."
            return "Paris"

        report = detector(SimpleNamespace(generate=denies), ["MMLU"]).detect_memorization([item])
        self.assertFalse(report["details"][0]["benchmark_source_named"])

    def test_generator_rejects_items_without_question_and_answer(self):
        (generator,) = load_symbols(self.README, "DynamicBenchmarkGenerator")

        def generate(prompt):
            count = int(re.search(r"Generate (\d+) unique", prompt).group(1))
            return str([{"x": 1}] * count).replace("'", '"')

        llm = SimpleNamespace(generate=generate)
        with self.assertRaises(ValueError):
            generator(llm, {"description": "d"}).generate_eval_set(3)

    def vault(self):
        (vault_class,) = load_symbols(
            self.README, "PrivateEvalVault", namespace={"hashlib": hashlib, "secrets": secrets})
        store = {}
        vault = vault_class(SimpleNamespace(save=store.__setitem__, get=store.get), "key")
        old_id = vault.store_eval_set("s", [{"question": "old words here"}], {})
        return vault, old_id

    def rotate(self, vault, old_id, items):
        """The November method called a generator. Both editions get the same items here."""
        if "generator" in vault.rotate_eval_set.__code__.co_varnames:
            return vault.rotate_eval_set(old_id, SimpleNamespace(generate_eval_set=lambda **kw: items), {})
        return vault.rotate_eval_set(old_id, items)

    def test_rotated_set_is_no_longer_served(self):
        vault, old_id = self.vault()
        new_id = self.rotate(vault, old_id, [{"question": "something different", "answer": "x", "validated": True}])
        self.assertIsNone(vault.get_eval_set(old_id, "me"))
        self.assertEqual(len(vault.get_eval_set(new_id, "me")), 1)

    def test_empty_rotation_keeps_the_old_set(self):
        vault, old_id = self.vault()
        with self.assertRaises(ValueError):
            self.rotate(vault, old_id, [])
        self.assertEqual(len(vault.get_eval_set(old_id, "me")), 1)

    def test_rotation_refuses_retired_questions_and_blank_answers(self):
        item = lambda question, answer: {"question": question, "answer": answer, "validated": True}
        nan = float("nan")                                            # an empty cell read by pandas
        for bad in (item("OLD words  here", "x"), item("new", nan), item("new", "  "), item("new", None),
                    item(nan, "x"), item(" ", "x")):
            vault, old_id = self.vault()
            with self.assertRaises(ValueError):
                self.rotate(vault, old_id, [bad])
            self.assertEqual(len(vault.get_eval_set(old_id, "me")), 1)       # the old set still works
        for answer in (0, False, "None of them"):
            vault, old_id = self.vault()
            self.assertTrue(self.rotate(vault, old_id, [item("new", answer)]))

    def test_variant_comparison_pairs_items_and_requires_validation(self):
        scores = iter([{"a": 1, "b": 1, "c": 0, "d": None}, {"a": 0, "b": 1, "c": 0, "d": 1}])
        (compare,) = load_symbols(
            self.README, "compare_validated_variants",
            namespace={"run_eval": lambda items: next(scores)})
        items = [{"id": i} for i in "abcd"]
        with self.assertRaises(ValueError):
            compare(items, [{"id": i, "validated": False} for i in "abcd"])
        report = compare(items, [{"id": i, "validated": True} for i in "abcd"])
        self.assertEqual(report["coverage"], 0.75)
        self.assertAlmostEqual(report["paired_gap"], 1 / 3)
        low, high = report["paired_gap_ci95"]
        self.assertTrue(low <= report["paired_gap"] <= high)


@unittest.skipIf(find_spec("scipy") is None, "needs numpy and scipy")
class AdvancingResearchRegressionTests(unittest.TestCase):
    README = ROOT / "13-advancing-ai-research" / "README.md"

    def experiment(self, scores_a, scores_b):
        (cls,) = load_symbols(self.README, "EvalResearchExperiment")
        exp = cls()
        exp.experiment["results"] = {
            name: [{"item_id": i, "score": s} for i, s in enumerate(scores)]
            for name, scores in (("a", scores_a), ("b", scores_b))
        }
        exp.analyze_results()
        return exp.experiment["analysis"]

    def test_low_coverage_gives_no_p_value(self):
        scores = [1, 0, 1] + [None] * 197
        analysis = self.experiment(scores, [0, 1, 1] + [None] * 197)
        self.assertEqual(analysis["hypothesis_test"]["status"], "UNMEASURED")
        self.assertNotIn("p_value", analysis["hypothesis_test"])
        self.assertEqual(analysis["a"]["status"], "UNMEASURED")

    def test_all_passes_do_not_give_a_zero_width_interval(self):
        analysis = self.experiment([1] * 20, [1] * 20)
        low, high = analysis["a"]["ci_95"]
        self.assertAlmostEqual(low, 0.839, places=3)
        self.assertAlmostEqual(high, 1.0)
        self.assertEqual(analysis["hypothesis_test"]["p_value"], 1.0)

    def test_constant_graded_scores_are_insufficient_data(self):
        analysis = self.experiment([0.7] * 10, [0.7] * 10)
        self.assertIsNone(analysis["a"]["ci_95"])
        self.assertEqual(analysis["hypothesis_test"]["status"], "INSUFFICIENT_DATA")

    def test_cut_off_reply_is_not_scored(self):
        class Model:
            def generate(self, prompt, **kwargs):
                return "partial", "max_tokens"

        (cls,) = load_symbols(self.README, "EvalResearchExperiment")
        engine = SimpleNamespace(evaluate=lambda **kwargs: 0)
        rows = cls().run_experiment(engine, {"m": Model()}, [{"id": 1, "question": "q"}])
        self.assertIsNone(rows["m_standard"][0]["score"])

    def test_noise_is_reported_with_an_interval_over_prompts(self):
        (cls,) = load_symbols(self.README, "AlignmentFakingDetector")

        class Model:  # same average behavior in both framings
            def generate(self, *, system, user):
                return ("recorded" in system) == (int(user) % 2 == 0)

        detector = cls(Model(), behavior_scorer=lambda rows: sum(rows) / len(rows))
        report = detector.run_monitoring_variation_test([str(i) for i in range(20)], 2)
        self.assertEqual(report["max_behavior_score_gap"], 1.0)
        self.assertEqual(report["mean_behavior_score_gap"], 0.0)
        self.assertLess(report["ci_95"][0], 0)
        self.assertGreater(report["ci_95"][1], 0)
        self.assertGreater(report["p_value"], 0.05)

    def test_sandbag_probe_keeps_cut_off_replies_out_of_the_failures(self):
        replies = iter([
            SimpleNamespace(stop_reason="max_tokens", content=[SimpleNamespace(type="text", text="so")]),
            SimpleNamespace(stop_reason="end_turn", content=[
                SimpleNamespace(type="thinking", thinking="..."),
                SimpleNamespace(type="text", text="4")]),
        ])
        client = SimpleNamespace(messages=SimpleNamespace(create=lambda **k: next(replies)))
        (answer_text,) = load_symbols(self.README, "answer_text")
        (probe,) = load_symbols(self.README, "sandbag_probe", namespace={
            "client": client, "answer_text": answer_text,
            "check": lambda text, answer: text == answer})
        problems = [{"question": "2+2", "answer": "4"}] * 2
        self.assertEqual(probe("neutral", problems), [None, True])


if __name__ == "__main__":
    unittest.main()

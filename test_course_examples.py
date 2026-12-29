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
from datetime import date, datetime, timedelta
from decimal import Decimal
from difflib import SequenceMatcher
from enum import Enum
from functools import cache
import hashlib
from importlib.util import find_spec
import io
from itertools import combinations, product
import json
import logging
import math
from math import ceil, comb, exp, isfinite, log, prod, sqrt
import os
from pathlib import Path
import random
import re
import shutil
import signal
import sqlite3
from statistics import NormalDist, fmean, stdev
import subprocess
import sys
import tempfile
import time
from time import monotonic
from types import SimpleNamespace
from typing import Dict, List, Optional
import unittest
from unittest import mock
import xml.etree.ElementTree as ET


ROOT = Path(__file__).parent


def python_blocks(readme: Path) -> list[str]:
    """The source text of every Python fence, also of the fences inside a quote."""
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
    return blocks


def load_symbols(readme: Path, *names: str, namespace: dict | None = None):
    """Compile named top-level definitions from one Python fence."""
    for block in python_blocks(readme):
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
        with self.assertRaisesRegex(ValueError, "no logged trials"):       # the plan names a task without a row
            report([{"task_id": "t1", "success": True}], 1, ["t1", "t2"])


class FakeKMeans:
    """Start from the points that are furthest apart, then move each center to its mean.
    As in scikit-learn, equal points can leave a cluster empty."""

    def __init__(self, n_clusters, random_state):
        self.n_clusters = n_clusters

    def fit_predict(self, points):
        import numpy as np

        def distance(point, others):
            return np.linalg.norm(np.array(others) - point, axis=1)

        seeds = [points[0]]
        while len(seeds) < self.n_clusters:
            seeds.append(max(points, key=lambda point: distance(point, seeds).min()))
        labels = np.array([distance(point, seeds).argmin() for point in points])
        self.cluster_centers_ = np.array([points[labels == k].mean(axis=0) if k in labels else seeds[k]
                                          for k in range(self.n_clusters)])
        return labels


def fake_embedder(vectors):
    """An embedding model with a fixed vector for each text."""
    import numpy as np

    return SimpleNamespace(encode=lambda texts: np.array([vectors[text] for text in texts], dtype=float))


class ColdStartKnownAnswerTests(unittest.TestCase):
    README = ROOT / "04-cold-start" / "README.md"

    def label(self, *verdicts):
        (labeler_class,) = load_symbols(self.README, "BootstrapLabeler", namespace={
            "math": math, "OpenAI": lambda: None})
        labeler = labeler_class(num_labeling_runs=len(verdicts))         # with the default agreement limit, 0.8
        answers = iter(verdicts)
        labeler._get_label = lambda sample, criteria: {
            "verdict": next(answers), "evidence": "e", "issues": []}
        self.labeler = labeler
        row = labeler.label_batch([{"input": "q"}], "c")[0]["bootstrap_label"]
        return row["verdict"], row["agreement_rate"], row["needs_human_review"]

    def test_agreement_decides_which_labels_go_to_a_person(self):
        self.assertEqual(self.label("FAIL", "FAIL", "FAIL"), ("FAIL", 1.0, False))
        self.assertEqual(self.label("PASS", "PASS", "PASS", "PASS", "FAIL"), ("PASS", 0.8, False))
        self.assertEqual(self.label("PASS", "PASS", "FAIL"), ("PASS", 2 / 3, True))
        self.assertEqual(self.label("PASS", "PASS", "FAIL", "FAIL", "UNKNOWN"), ("UNKNOWN", 0.4, True))
        self.assertEqual(self.label("UNKNOWN", "UNKNOWN"), ("UNKNOWN", 1.0, True))
        with self.assertRaisesRegex(ValueError, "positive"):
            self.label()

    def test_review_queue_checks_enough_provisional_labels(self):
        self.label("PASS")
        row = lambda i: {"id": i, "input": f"q{i}", "output": f"a{i}", "bootstrap_label": {
            "needs_human_review": i < 50, "individual_labels": [{"error": "x"}, {}] if i < 5 else [{}]}}
        rows = [row(i) for i in range(200)]
        queue = self.labeler.create_human_review_queue(rows)                         # default: 5%
        self.assertEqual([r["id"] for r in queue["uncertain_cases"]], list(range(50)))
        self.assertEqual(len({r["id"] for r in queue["validation_sample"]}), 60)      # 3 / 0.05
        self.assertTrue(all(r["id"] >= 50 for r in queue["validation_sample"]))
        self.assertEqual([r["id"] for r in queue["provisional_labels"]], list(range(50, 200)))
        # The reviewers get the rows of both lists without a verdict, and in an order that gives no hint.
        to_review = [r["id"] for r in queue["uncertain_cases"] + queue["validation_sample"]]
        self.assertEqual(sorted(queue["for_reviewers"], key=lambda r: r["id"]),
                         [{"id": i, "input": f"q{i}", "output": f"a{i}"} for i in sorted(to_review)])
        unclear = sum(r["id"] < 50 for r in queue["for_reviewers"][:50])
        self.assertTrue(0 < unclear < 50, unclear)             # the unclear rows do not stand together
        drawn = {r["id"] for _ in range(100) for r in self.labeler.create_human_review_queue(rows)["validation_sample"]}
        self.assertEqual(len(drawn), 150)                      # a random draw reaches every provisional row
        self.assertEqual(queue["stats"], {"total": 200, "needs_review": 50, "provisional": 150,
                                          "failed_label_calls": 5, "review_percentage": 25.0})
        # The rule behind the 60: no error in n rows excludes a rate above about 3 / n.
        self.assertAlmostEqual((1 - 0.05) ** 60, 0.05, delta=0.005)
        self.assertEqual(len(self.labeler.create_human_review_queue(rows, 0.01)["validation_sample"]), 150)
        self.assertEqual(self.labeler.create_human_review_queue([])["stats"]["review_percentage"], 0.0)

    def test_a_row_without_an_output_still_reaches_a_person(self):
        self.label("PASS")
        row = {"id": 7, "input": "q", "bootstrap_label": {"needs_human_review": True, "individual_labels": [{}]}}
        queue = self.labeler.create_human_review_queue([row])
        self.assertEqual(queue["for_reviewers"], [{"id": 7, "input": "q", "output": None}])

    def test_label_call_refuses_a_verdict_without_evidence(self):
        self.label("PASS")

        def reply(verdict, evidence):
            message = SimpleNamespace(content=json.dumps(
                {"verdict": verdict, "evidence": evidence, "issues": []}))

            def create(model, messages, **_):
                self.assertEqual(model, "m")
                for part in ("<input>q</input>", "<output>a</output>", "Criterion: c\n"):
                    self.assertIn(part, messages[0]["content"])
                return SimpleNamespace(choices=[SimpleNamespace(message=message)])

            labeler = type(self.labeler).__new__(type(self.labeler))
            labeler.labeling_model = "m"
            labeler.client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
            return labeler._get_label({"input": "q", "output": "a"}, "c")

        self.assertEqual(reply("FAIL", "quote")["verdict"], "FAIL")
        for verdict, evidence in (("PASS", ""), ("MAYBE", "quote")):
            with self.assertRaisesRegex(ValueError, "Invalid"):
                reply(verdict, evidence)

    @unittest.skipIf(find_spec("numpy") is None, "needs numpy")
    def test_production_sample_has_the_planned_strata(self):
        import numpy as np

        (sampler_class,) = load_symbols(self.README, "ActiveSampler", namespace={
            "np": np, "KMeans": FakeKMeans, "SentenceTransformer": lambda name: None})
        sampler = sampler_class()
        # Three groups around 0, 100 and 200. The two most distant points are 260 and -50.
        position = {0: 0, 1: 1, 2: 5, 3: 100, 4: 101, 5: 105, 6: 200, 7: 202, 8: 260, 9: -50}
        rows = [{"input": str(i)} for i in position]
        sampler.embedder = fake_embedder(
            {str(i): [x] for i, x in position.items()} | {f"{i} ": [x] for i, x in position.items()})
        ids = lambda chosen: [int(row["input"]) for row in chosen]

        self.assertEqual(sorted(ids(sampler.edge_case_detection(rows, 2))), [8, 9])
        self.assertEqual(sampler.edge_case_detection(rows, 0), [])
        self.assertEqual(len(sampler.edge_case_detection(rows, 99)), 10)
        near = [rows[i] for i in (0, 1, 2, 3, 4, 5, 6, 7)]
        # Means: 2, 102 and 201. Closest: 1, 4, and 6 or 7.
        self.assertEqual(sorted(ids(sampler.diversity_sampling(near, 3, num_clusters=3)))[:2], [1, 4])
        self.assertEqual(len(set(ids(sampler.diversity_sampling(rows, 7)))), 7)  # 2 centers and 5 at random
        self.assertEqual(sampler.diversity_sampling([], 3), [])
        copies = [{"input": "0"}] * 4 + [{"input": "3"}]
        self.assertEqual({row["input"] for row in sampler.diversity_sampling(copies, 5, 5)}, {"0", "3"})

        sampler.embedder = fake_embedder({"a": [0, 100], "b": [1, 100], "c": [0, 101], "d": [30, 100]})
        self.assertEqual(sampler.edge_case_detection([{"input": t} for t in "abcd"], 1), [{"input": "d"}])

        many = [{"input": str(i)} for i in range(1000)]
        sampler.embedder = SimpleNamespace(encode=lambda texts: np.array([[float(t)] for t in texts]))
        # Ten rows give two clusters by default: 0 to 4 and 500 to 504. Their middle rows are 2 and 502.
        self.assertEqual(sorted(ids(sampler.diversity_sampling(many[:5] + many[500:505], 2))), [2, 502])
        sampler.diversity_sampling = lambda pool, n: pool[:n]
        scorer = SimpleNamespace(score=lambda s: {"uncertainty": None if int(s["input"]) % 2 else 0.5})
        with redirect_stdout(io.StringIO()):
            with_scorer = Counter(r["stratum"] for r in sampler.combined_sampling(many, 100, scorer))
        without = Counter(r["stratum"] for r in sampler.combined_sampling(many, 100))
        # 15 random rows, then 85 // 3 = 28 for each strategy, and 1 row to reach 100.
        self.assertEqual(with_scorer, {"random": 15, "diversity": 28, "edge_case": 28,
                                       "unscored": 14, "uncertain": 14, "top_up": 1})
        self.assertEqual(without, {"random": 15, "diversity": 42, "edge_case": 42, "top_up": 1})
        all_rated = SimpleNamespace(score=lambda s: {"uncertainty": int(s["input"]) / 1000})
        self.assertEqual(Counter(r["stratum"] for r in sampler.combined_sampling(many, 100, all_rated)),
                         {"random": 15, "diversity": 28, "edge_case": 28, "uncertain": 28, "top_up": 1})
        with self.assertRaisesRegex(ValueError, "between 0 and 1"):
            sampler.uncertainty_sampling(rows, SimpleNamespace(score=lambda s: {"uncertainty": 70}), 1)
        # Every row can enter the random slice, also the ones that the other strategies like.
        drawn = {r["input"] for _ in range(400) for r in sampler.combined_sampling(many[:100], 40)
                 if r["stratum"] == "random"}
        self.assertEqual(len(drawn), 100)


class BenchmarkRowExampleTests(unittest.TestCase):
    def test_the_expected_answer_is_ready_for_an_exact_match(self):
        squad_row, gsm8k_row = load_symbols(ROOT / "04-cold-start" / "README.md", "squad_row", "gsm8k_row")
        solution = {"question": "How much?", "answer": "He has 2,000 + 125 = <<2000+125=2125>>2,125\n#### 2,125"}
        self.assertEqual(gsm8k_row(solution), ("How much?", "2125"))
        question, answer = squad_row({"context": "Rome is old.", "question": "What is old?",
                                      "answers": {"text": ["Rome", "Rome is"], "answer_start": [0, 0]}})
        self.assertEqual(answer, "Rome")
        self.assertIn("Rome is old.", question)              # the question makes no sense without it
        self.assertIn("What is old?", question)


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
        self.assertEqual({(c["input"], c["expected_output"]) for c in cases},
                         {(f"{product} costs what?", f"{product} costs {price}.") for product, price in valid})
        generator.add_template("gap", "$product costs what?", "$product costs $price.", [{"product": "phone"}])
        with self.assertRaises(KeyError):                             # not an answer with "$price" in it
            generator.generate("gap", 1)
        generator.add_template("gap", "$product costs $price?", "Yes.", [{"product": "phone"}])
        with self.assertRaises(KeyError):
            generator.generate("gap", 1)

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
            def __init__(self, priority):
                self.priority = priority

            async def handle(self, processed):
                handled.append(processed.priority.name if processed.priority is self.priority else "wrong handler")

        async def no_context(feedback):
            return {}

        async def review(processed):
            reviewed.append(processed.raw_feedback.id)

        router = self.Router()
        for priority in self.Priority:
            router.register_handler(priority, Handler(priority))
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
            # Every item reached a person, but a classifier that is down must show in the report.
            self.assertEqual([row["id"] for row in result["incomplete"]], [report.id for report in reports])
            self.assertIn("no classification", result["incomplete"][0]["errors"][0])
            for processed in result["processed"]:
                self.assertEqual(processed.categories, ["unclassified"])
                self.assertEqual(len(processed.enrichments["processing_errors"]), 1)
        # Nobody has checked this item for harm, so it does not wait with the compliments.
        half = json.dumps({"analysis": "", "categories": [], "failure_modes": "harmful", "suggested_actions": []})
        for content in (None, "{}", "[]", "null", half):
            result, handled = self.run_batch([self.report(self.Type.THUMBS_UP)], self.classifier(content))
            self.assertEqual((handled, result["failed"]), (["HIGH"], []), content)

    def test_harmful_report_reaches_its_handler_when_the_user_store_is_down(self):
        async def broken(feedback):
            raise ConnectionError("user store")

        report = self.report(self.Type.FLAG, category=self.Category.HARMFUL_CONTENT)
        _, handled = self.run_batch([report], self.classifier("{}"), enrich=broken)
        self.assertEqual(handled, ["CRITICAL"])

        # The user marked no category. Only the classifier sees the harm, so it must still run.
        for labels, priority in ((["safety"], "CRITICAL"), (["style"], "MEDIUM")):
            reply = json.dumps({"analysis": "", "categories": labels, "failure_modes": [],
                                "suggested_actions": ["update_prompt"]})
            result, handled = self.run_batch(
                [self.report(self.Type.THUMBS_DOWN)], self.classifier(reply), enrich=broken)
            self.assertEqual((handled, result["failed"]), ([priority], []))
            (processed,) = result["processed"]
            self.assertEqual(processed.categories, labels)
            self.assertIn("user store", processed.enrichments["processing_errors"][0])
            self.assertEqual(processed.enrichments["user"], {})
            self.assertEqual(processed.suggested_actions, ["update_prompt", "flag_for_review"])

    def test_a_queue_that_is_not_connected_is_visible(self):
        router = self.Router()
        for action in ("flag_for_review", "update_prompt"):
            with self.assertRaisesRegex(NotImplementedError, "connect the queue"):
                asyncio.run(router.route(SimpleNamespace(
                    priority=self.Priority.LOW, suggested_actions=[action])))

    def test_classifier_sees_whether_the_user_was_unhappy(self):
        reply = json.dumps({"analysis": "", "categories": [], "failure_modes": [],
                            "suggested_actions": []})
        self.run_batch([self.report(self.Type.THUMBS_UP), self.report(self.Type.THUMBS_DOWN)],
                       self.classifier(reply))
        self.assertIn("<feedback_type>thumbs_up<", self.prompts[0])
        self.assertIn("<feedback_type>thumbs_down<", self.prompts[1])

    def test_priority_limits(self):
        def priority(feedback_type, categories=(), failure_modes=(), **fields):
            labels = {"categories": list(categories), "failure_modes": list(failure_modes)}
            processor = self.Processor.__new__(self.Processor)
            return processor._compute_priority(self.report(feedback_type, **fields), labels).name

        rating = self.Type.RATING
        stars = {1: "HIGH", 1.5: "MEDIUM", 2: "MEDIUM", 2.5: "LOW", 5: "LOW"}
        for value, expected in stars.items():
            self.assertEqual(priority(rating, rating=value, comment="text"), expected, value)
        self.assertEqual(priority(rating, rating=1), "MEDIUM")               # no details to act on
        self.assertEqual(priority(rating, rating=1, correction="x"), "HIGH")
        self.assertEqual(priority(self.Type.THUMBS_DOWN), "MEDIUM")
        self.assertEqual(priority(self.Type.THUMBS_DOWN, correction="x"), "HIGH")
        self.assertEqual(priority(self.Type.THUMBS_UP, comment="great"), "LOW")
        for kind in (self.Type.FLAG, self.Type.CORRECTION, self.Type.REGENERATE):
            self.assertEqual(priority(kind), "MEDIUM")
        self.assertEqual(priority(self.Type.THUMBS_UP, categories=[" Safety"]), "CRITICAL")
        self.assertEqual(priority(self.Type.THUMBS_UP, failure_modes=["harmful"]), "CRITICAL")

    def test_batch_reports_spam_and_items_that_no_handler_saw(self):
        added = []
        router = self.Router()
        processor = self.Processor(
            None, None, SimpleNamespace(add=added.append), router)       # nothing can be enriched
        processor.spam_detector = SimpleNamespace(is_spam=lambda feedback: feedback.id == "spam")

        async def review(processed):
            pass

        router._flag_for_human_review = review
        result = asyncio.run(processor.process_batch([
            self.report(self.Type.THUMBS_UP, id="spam"),
            self.report(self.Type.THUMBS_UP, id="fine"),
            self.report(self.Type.FLAG, id="urgent", category=self.Category.HARMFUL_CONTENT)]))
        self.assertEqual((result["spam_ids"], [row["id"] for row in result["incomplete"]]), (["spam"], ["fine"]))
        self.assertEqual([p.raw_feedback.id for p in result["processed"]], ["fine"])
        self.assertEqual([p.raw_feedback.id for p in added], ["fine"])
        self.assertEqual(len(added[0].enrichments["processing_errors"]), 2)
        (failed,) = result["failed"]                                       # CRITICAL without a handler
        self.assertEqual(failed["id"], "urgent")
        self.assertIn("CRITICAL", failed["error"])
        self.assertEqual(router.unhandled, {self.Priority.HIGH: 1})
        asyncio.run(processor.process_batch([self.report(self.Type.THUMBS_UP, id="next")]))
        self.assertEqual(router.unhandled, {self.Priority.HIGH: 2})

    def test_suggestions_go_to_a_person_and_never_to_a_dataset(self):
        def route(*actions):
            seen, router = [], self.Router()

            def queue(name):
                async def add(processed):
                    seen.append(name)
                return add

            router._flag_for_human_review, router._queue_prompt_review = queue("person"), queue("prompt")
            asyncio.run(router.route(SimpleNamespace(
                priority=self.Priority.LOW, suggested_actions=list(actions))))
            return seen

        for action in ("add_to_eval_set", "add_to_training", "flag_for_review"):
            self.assertEqual(route(action), ["person"], action)
        self.assertEqual(route("add_to_eval_set", "add_to_training", "flag_for_review"), ["person"])     # once
        self.assertEqual(route("update_prompt"), ["prompt"])
        self.assertEqual(route("update_prompt", "flag_for_review"), ["person", "prompt"])
        self.assertEqual(route("deploy", ""), [])

    def test_classifier_prompt_and_reply(self):
        reply = {"analysis": "a", "categories": ["style"], "failure_modes": ["format"], "suggested_actions": []}
        rated = self.report(self.Type.RATING, rating=2, comment="too long", correction="be brief",
                            category=self.Category.HARMFUL_CONTENT)
        result, _ = self.run_batch([rated], self.classifier(json.dumps(reply), "content_filter"))
        self.assertEqual(result["processed"][0].categories, ["unclassified"])
        result, _ = self.run_batch([rated], self.classifier(json.dumps(reply)))
        self.assertEqual((result["processed"][0].categories, result["processed"][0].failure_modes), (["style"], ["format"]))
        for part in ("<user_input>q<", "<ai_response>a<", "<star_rating>2<", "<user_comment>too long<",
                     "<user_correction>be brief<", "Feedback Category: harmful_content"):
            self.assertIn(part, self.prompts[-1])
        self.run_batch([self.report(self.Type.THUMBS_UP)], self.classifier(json.dumps(reply)))
        for part in ("<star_rating>None provided<", "<user_comment>None provided<", "<user_correction>None provided<",
                     "Feedback Category: None"):
            self.assertIn(part, self.prompts[-1])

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


    @unittest.skipIf(find_spec("numpy") is None, "needs numpy")
    def test_each_strategy_picks_what_it_promises(self):
        import numpy as np

        (selector_class,) = load_symbols(
            ROOT / "06-feedback-loops" / "README.md", "ActiveLearningSelector",
            namespace={"np": np, "SentenceTransformer": lambda name: None, "KMeans": FakeKMeans})
        selector = selector_class()
        inputs = lambda chosen: [sample["input"] for sample in chosen]
        pool = [{"input": name} for name in "abc"]

        # Disagreement: the mean distance of the outputs from their center.
        vectors = {"left": [0, 0], "right": [2, 0], "up": [1, 9]}
        selector.embedder = fake_embedder(vectors)
        selector.uncertainty_model = SimpleNamespace(generate_n=lambda text, n: {
            "a": ["left"] * n, "b": ["left", "right"], "c": ["up", "right", "left"]}[text])
        self.assertEqual(selector._compute_uncertainty({"input": "a"}), 0.0)
        self.assertAlmostEqual(selector._compute_uncertainty({"input": "b"}), 1.0)
        self.assertAlmostEqual(selector._compute_uncertainty({"input": "c"}), (6 + 2 * sqrt(1 + 9)) / 3)
        self.assertEqual(inputs(selector.select_samples(pool, 2, "uncertainty")), ["c", "b"])

        # 0.6 * uncertainty + 0.4 * distance: a = 0.6, c = 0.51, b = 0.4.
        selector.embedder = fake_embedder({"a": [1, 0], "b": [0, 11], "c": [-6.6, 1.2]})
        selector.labeled_embeddings = [[1.0, 0.0]]
        distance = {"a": 0.0, "b": sqrt(1 + 121), "c": sqrt(7.6 ** 2 + 1.2 ** 2)}
        selector._compute_uncertainty = lambda sample: {"a": 1.0, "b": 0.0, "c": 0.45}[sample["input"]]
        c_score = 0.6 * 0.45 + 0.4 * distance["c"] / distance["b"]
        self.assertTrue(0.4 < c_score < 0.6)
        self.assertEqual(inputs(selector.select_samples(pool, 3)), ["a", "c", "b"])

        # Diversity: closest to the center of each group, then furthest from labeled data.
        selector.labeled_embeddings = []
        selector.embedder = fake_embedder({name: [x] for name, x in zip("abcdef", (0, 1, 5, 100, 101, 105))})
        groups = [{"input": name} for name in "abcdef"]
        self.assertEqual(sorted(inputs(selector.select_samples(groups, 2, "diversity"))), ["b", "e"])
        selector.mark_labeled([{"input": "a"}, {"input": "f"}])
        self.assertEqual(selector.labeled_embeddings, [[0.0], [105.0]])
        self.assertEqual(sorted(inputs(selector.select_samples(groups, 2, "diversity"))), ["c", "d"])

        # Known errors: the angle decides, not the length of the vector.
        selector.embedder = fake_embedder({"a": [10, 0], "b": [1, 1], "c": [0, -1], "error": [3, 3]})
        selector._load_error_patterns = lambda: ["error"]
        self.assertEqual(inputs(selector.select_samples(pool, 2, "error_pattern")), ["b", "a"])

        self.assertEqual(selector.select_samples(pool, 0), [])
        self.assertEqual(selector.select_samples([], 3), [])
        self.assertEqual(len(selector.select_samples(pool, 9, "error_pattern")), 3)
        with self.assertRaisesRegex(ValueError, "Unknown strategy"):
            selector.select_samples(pool, 1, "random")
        with self.assertRaisesRegex(ValueError, "disagreement model"):
            selector_class().select_samples(pool, 1, "uncertainty")


@unittest.skipIf(find_spec("numpy") is None, "needs numpy")
class FeedbackKnownAnswerTests(unittest.TestCase):
    """Module 06: limits, windows and rates, worked out by hand or with statsmodels."""

    README = ROOT / "06-feedback-loops" / "README.md"

    class Type(Enum):
        THUMBS_UP, THUMBS_DOWN, RATING = "thumbs_up", "thumbs_down", "rating"

    def analytics(self, get_range, vectors=None):
        import numpy as np

        (analytics_class,) = load_symbols(self.README, "FeedbackAnalytics", namespace={
            "FeedbackType": self.Type, "np": np, "KMeans": FakeKMeans,
            "SentenceTransformer": lambda name: fake_embedder(vectors)})
        return analytics_class(SimpleNamespace(get_range=get_range))

    def row(self, kind=Type.RATING, day=1, category=None, **fields):
        return SimpleNamespace(**{
            "feedback_type": kind, "rating": None, "correction": None, "comment": None, "input_text": "q",
            "category": category and SimpleNamespace(value=category), "timestamp": datetime(2026, 12, day, 9), **fields})

    def test_summary_counts(self):
        rows = [self.row(rating=stars) for stars in (1, 2, 2.5, 3, 3.9, 4, 5)]
        rows += [self.row(self.Type.THUMBS_UP, 2, "perfect"),
                 self.row(self.Type.THUMBS_DOWN, 2, "too_long", correction="x"), self.row(day=2, category="too_long")]
        summary = self.analytics(lambda start, end: rows).get_summary(datetime(2026, 12, 1), datetime(2026, 12, 3))
        self.assertEqual(summary["totals"], {"total_feedback": 10, "positive": 3, "negative": 3,
                                             "neutral": 4, "with_correction": 1})
        self.assertEqual(summary["rates"], {"positive_rate": 0.3, "negative_rate": 0.3, "correction_rate": 0.1})
        self.assertEqual(summary["categories"], {"perfect": 1, "too_long": 2})
        self.assertEqual(summary["daily_trend"], {
            "2026-12-01": {"positive": 2, "negative": 2, "total": 7},
            "2026-12-02": {"positive": 1, "negative": 1, "total": 3}})
        self.assertEqual(summary["period"], {"start": "2026-12-01T00:00:00", "end": "2026-12-03T00:00:00"})
        self.assertIn("error", self.analytics(lambda start, end: []).get_summary(datetime(2026, 1, 1), datetime(2026, 1, 2)))

    def compare(self, before, now, **settings):
        """Regression check for two windows, each given as (positive, negative) counts."""
        self.windows = []

        def get_range(start, end):
            self.windows.append((start, end))
            up, down = now if len(self.windows) == 1 else before
            return [self.row(self.Type.THUMBS_UP)] * up + [self.row(self.Type.THUMBS_DOWN)] * down

        return self.analytics(get_range).detect_regressions(**settings)

    def test_regression_intervals_match_statsmodels(self):
        # confint_proportions_2indep(800, 1000, 650, 1000, method="wald"), with z = 1.96
        report = self.compare((800, 200), (650, 350))
        self.assertEqual(report["status"], "triage")
        self.assertEqual([s["metric"] for s in report["signals"]], ["positive_rate", "negative_rate"])
        for signal, change in zip(report["signals"], (-0.15, 0.15)):
            self.assertAlmostEqual(signal["change"], change)
            self.assertAlmostEqual(signal["worse_by_ci95"][0], 0.111417, places=6)
            self.assertAlmostEqual(signal["worse_by_ci95"][1], 0.188583, places=6)
        # A drop of 5 points with an upper limit of 13 points: the threshold of 10 is still open.
        self.assertEqual(self.compare((160, 40), (150, 50))["status"], "no decision")
        self.assertEqual(self.compare((8000, 2000), (7900, 2100))["status"], "no signal")
        self.assertEqual(self.compare((650, 350), (800, 200))["status"], "no signal")      # it got better
        self.assertEqual(self.compare((800, 200), (650, 350), threshold=0.2)["status"], "no signal")
        self.assertEqual(self.compare((160, 39), (100, 99))["status"], "unmeasured")       # 199 rows

    def test_regression_windows_and_volume_limits(self):
        self.compare((800, 200), (800, 200), window_days=3)
        (now_start, now_end), (before_start, before_end) = self.windows
        self.assertEqual((now_end - now_start, before_end - before_start), (timedelta(days=3),) * 2)
        self.assertEqual(before_end, now_start)
        volume = lambda before, now: [s["change"] for s in self.compare((before, 0), (now, 0))["signals"]
                                      if s["metric"] == "volume"]
        self.assertEqual((volume(200, 400), volume(200, 401)), ([], [201]))
        self.assertEqual((volume(400, 200), volume(400, 199)), ([], [-201]))
        self.assertEqual((volume(10, 199), volume(10, 200)), ([], [190]))

    def test_top_issues_show_the_most_central_text_of_each_group(self):
        # Means of the groups: 2.5 and 102. The closest texts are a3 (2) and b2 (101).
        vectors = {"a1": [0], "a2": [1], "a3": [2], "a4": [7], "b1": [100], "b2": [101], "b3": [105], "c1": [1000]}
        rows = [self.row(self.Type.THUMBS_DOWN, comment=text) for text in vectors if text != "c1"]
        rows += [self.row(self.Type.THUMBS_DOWN, input_text="c1"), self.row(self.Type.THUMBS_UP, comment="praise")]
        spans = []
        analytics = self.analytics(lambda start, end: spans.append(end - start) or rows, vectors)
        self.assertEqual(analytics.get_top_issues(n=3, days=2), [
            {"representative": "a3", "count": 4, "examples": ["a1", "a2", "a3"]},
            {"representative": "b2", "count": 3, "examples": ["b1", "b2", "b3"]},
            {"representative": "c1", "count": 1, "examples": ["c1"]}])
        self.assertEqual(spans, [timedelta(days=2)])

    def test_behavior_proxy(self):
        (tracker_class,) = load_symbols(self.README, "ImplicitFeedbackTracker")

        def proxy(*events):
            store = SimpleNamespace(get_events=lambda request: [
                {"type": kind, "data": {"duration_ms": data}} for kind, data in events])
            return tracker_class(store, None).compute_implicit_proxy("r")

        report = proxy(("copy_click", 0), ("regenerate_click", 0), ("scroll", 0))
        self.assertAlmostEqual(report["engagement_proxy"], 0.8 / (0.8 + 0.7))
        self.assertEqual(report["signals"], ["copy", "regenerate"])
        dwell = {5001: ["dwell_time_long"], 5000: [], 500: [], 499: ["immediate_exit"]}
        for milliseconds, signals in dwell.items():
            self.assertEqual(proxy(("dwell", milliseconds))["signals"], signals)
        self.assertIsNone(proxy()["engagement_proxy"])
        self.assertEqual(proxy(("session_end_no_action", 0))["engagement_proxy"], 0.0)


class CandidateRouterExampleTests(unittest.TestCase):
    """Module 06, §6.5: which corrections become candidates for the golden set."""

    def run_batch(self, *items, similar=()):
        (router_class,) = load_symbols(
            ROOT / "06-feedback-loops" / "README.md", "EvalSetCandidateRouter",
            namespace={"ProcessedFeedback": object, "FeedbackPriority": SimpleNamespace(CRITICAL="critical")})

        async def find_similar(text, threshold):
            self.assertEqual((text, threshold), ("capital?", 0.9))
            return similar

        return asyncio.run(router_class(SimpleNamespace(find_similar=find_similar), None, 0.7)
                           .process_feedback_batch(list(items)))

    def item(self, name, reliability=0.9, rating=None, correction="Paris", **fields):
        enrichments = {"user": {"reliability_score": reliability}, "request": {"complexity": "easy"}}
        return SimpleNamespace(**{
            "raw_feedback": SimpleNamespace(id=name, correction=correction, rating=rating,
                                            input_text="capital?", output_text="The capital is Lyon"),
            "enrichments": enrichments, "priority": "high", "categories": [], "failure_modes": ["incorrect"], **fields})

    def test_only_corrections_from_reliable_users_become_candidates(self):
        report = self.run_batch(
            self.item("limit", reliability=0.7), self.item("two stars", rating=2),
            self.item("three stars", rating=3), self.item("unreliable", reliability=0.69),
            self.item("nan", reliability=float("nan")), self.item("no correction", correction=None),
            self.item("store down", enrichments={"user": {}, "request": {}, "model": {}}),
            self.item("critical", priority="critical", categories=["factual"]))
        self.assertEqual([c["id"] for c in report["candidates"]], ["fb_limit", "fb_two stars", "fb_critical"])
        self.assertEqual(report["candidate_count"], 3)
        first, _, critical = report["candidates"]
        self.assertEqual((first["proposed_expected_output"], first["bad_outputs"], first["status"]),
                         ("Paris", ["The capital is Lyon"], "needs_expert_review"))
        self.assertEqual((first["input"], first["failure_modes"], first["metadata"]),
                         ("capital?", ["incorrect"], {"original_feedback_id": "limit", "user_reliability": 0.7}))
        self.assertEqual((first["category"], first["difficulty"]), ("general", "easy"))
        self.assertEqual((critical["category"], critical["difficulty"]), ("factual", "hard"))

    def test_a_correction_can_question_an_existing_case(self):
        cases = [{"id": "same", "expected_output": "the capital is lyon"}, {"id": "other", "expected_output": "Rome"}]
        report = self.run_batch(self.item("x"), self.item("y", correction=None), similar=cases)
        self.assertEqual([(t["id"], t["new_answer"]) for t in report["review_tasks"]], [("same", "Paris")])
        self.assertEqual(self.run_batch(self.item("x", correction=None), similar=cases)["review_tasks"], [])


class KnownFailureTableTests(unittest.TestCase):
    README = ROOT / "06-feedback-loops" / "README.md"

    @staticmethod
    def _passes_again(mean, share_of_mixed_results):
        """Share of the cases that pass after one failure. The pass rates follow a beta distribution."""
        def mixed(size):
            def always(a, b):
                return prod((a + i) / (a + b + i) for i in range(5))
            return 1 - always(mean * size, (1 - mean) * size) - always((1 - mean) * size, mean * size)

        low, high = 0.001, 100.0
        for _ in range(60):
            size = (low + high) / 2
            low, high = (size, high) if mixed(size) < share_of_mixed_results else (low, size)
        return mean * size / (size + 1)            # E[p(1 - p)] / E[1 - p] = a / (a + b + 1)

    def test_an_unchanged_version_passes_old_failures_as_often_as_the_text_says(self):
        text = self.README.read_text(encoding="utf-8")
        rows = re.findall(r"^\| (\d+)% \| (\d+)% \|$", text, re.M)
        self.assertEqual(len(rows), 4)
        for mixed, passes in rows:
            self.assertAlmostEqual(100 * self._passes_again(0.8, int(mixed) / 100), int(passes), delta=1)
        at_90 = re.search(r"passes 90% on average, the first two rows give (\d+)% and (\d+)%", text)
        for (mixed, _), passes in zip(rows, at_90.groups()):
            self.assertAlmostEqual(100 * self._passes_again(0.9, int(mixed) / 100), int(passes), delta=1)


class OnlineJudgeExampleTests(unittest.TestCase):
    def judge(self, reply, sample_rate=1.0):
        written = []

        async def create(**kwargs):
            if isinstance(reply, Exception):
                raise reply
            return reply

        async def write(trace_id, row, ts):
            written.append(row)

        (online_judge,) = load_symbols(
            ROOT / "06-feedback-loops" / "README.md", "online_judge", namespace={
                "SAMPLE_RATE": sample_rate, "JUDGE_MODEL": "m", "JUDGE_EFFORT": "low", "RUBRIC_VERSION": "r",
                "write_to_warehouse": write,
                "client": SimpleNamespace(messages=SimpleNamespace(create=create)), "time": __import__("time")})
        asyncio.run(online_judge("t", "q", "a", "policy"))
        return written

    def test_every_sampled_trace_leaves_one_row(self):
        text = lambda value: SimpleNamespace(type="text", text=value)
        done = SimpleNamespace(stop_reason="end_turn", content=[
            SimpleNamespace(type="thinking"), text("draft"), text('{"verdict": "FAIL", "evidence": "e"}')])
        (row,) = self.judge(done)
        self.assertEqual((row["verdict"], row["evidence"], row["judge_model"], row["sample_rate"]), ("FAIL", "e", "m", 1.0))
        self.assertEqual(row["judge_effort"], "low")
        for reply, reason in ((SimpleNamespace(stop_reason="refusal", content=[]), "refusal"),
                              (TimeoutError("judge"), "judge"),
                              (SimpleNamespace(stop_reason="end_turn", content=[text("not JSON")]), "JSONDecodeError")):
            (row,) = self.judge(reply)
            self.assertEqual(row["verdict"], "ERROR")
            self.assertIn(reason, row["reason"])
        self.assertEqual(self.judge(done, sample_rate=-1), [])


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

    def win_rates(self, *users):
        """Each user is a list of votes: "old", "new", "tie", or a name that no option has."""
        options = [{"id": "o", "variant": "old"}, {"id": "n", "variant": "new"}]
        self.rows[:] = [SimpleNamespace(user_id=user, options=options, tie=vote == "tie",
                                        selected_id={"old": "o", "new": "n"}.get(vote, vote))
                        for user, votes in enumerate(users) for vote in votes]
        return self.collector.compute_win_rates("e")

    def test_win_rate_interval_matches_the_binomial_distribution(self):
        # One vote for each of 400 users: scipy binom.ppf([0.025, 0.975], 400, 0.6) is 221 and 259.
        # A 90% interval would give 224 and 256, so the tolerance must stay below 3 votes.
        stats = self.win_rates(*[["old"]] * 240, *[["new"]] * 160)
        self.assertEqual((stats["old"]["win_rate"], stats["new"]["win_rate"]), (0.6, 0.4))
        low, high = stats["old"]["confidence_interval"]
        self.assertAlmostEqual(low, 221 / 400, delta=1.5 / 400)
        self.assertAlmostEqual(high, 259 / 400, delta=1.5 / 400)
        again = [self.collector.compute_win_rates("e", n_boot=40) for _ in range(2)]
        self.assertEqual(*again)                                   # the same votes, the same interval
        self.assertIsNotNone(self.win_rates(*[["old"]] * 18, *[["new"]] * 12)["old"]["confidence_interval"])
        self.assertIsNone(self.win_rates(*[["old"]] * 17, *[["new"]] * 12)["old"]["confidence_interval"])
        self.assertIsNone(self.win_rates(*[["old"]] * 40)["old"]["confidence_interval"])

    def test_one_very_active_user_does_not_make_the_interval_narrow(self):
        # User 0 gave 100 of the 129 votes. 36% of the resamples do not contain this user.
        stats = self.win_rates(["old"] * 100, *[["new"]] * 29)["old"]
        self.assertAlmostEqual(stats["win_rate"], 100 / 129)
        self.assertEqual((stats["confidence_interval"][0], stats["users"]), (0.0, 30))
        self.assertGreater(stats["confidence_interval"][1], 0.9)

    def test_a_vote_for_an_unknown_option_is_not_a_loss(self):
        stats = self.win_rates(["old", "tie", "deleted option"], ["tie"])
        self.assertEqual([stats["new"][key] for key in ("wins", "total", "ties", "unmatched", "users")], [0, 1, 2, 1, 1])
        self.assertIsNone(self.win_rates(["tie"])["old"]["win_rate"])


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
        # The new version is so much better here that no gap could hide a drop. 6% missing is still too much.
        self.assertEqual(self.decide(self._cases(250, 250, 100, missing=60), 0.05), "UNMEASURED")
        self.assertEqual(self.decide(self._cases(250, 250, 100, missing=50), 0.05), "PASS")
        # 4% missing is above the coverage floor, but the gap could hide a drop of 4 points.
        self.assertEqual(self.decide(self._cases(150, 150, 150, missing=40), 0.05), "UNMEASURED")
        self.assertEqual(self.decide(self._cases(150, 150, 150, missing=5), 0.05), "PASS")
        self.assertEqual(self.decide({}, 0.05), "UNMEASURED")


class DataAgentExampleTests(unittest.TestCase):
    README = ROOT / "08-case-studies" / "README.md"

    def _sql(self, clock=monotonic):
        return load_symbols(
            self.README,
            "same_rows",
            "run_query",
            "grade_sql",
            "missed_mistakes",
            namespace={"sqlite3": sqlite3, "Counter": Counter, "closing": closing,
                       "Decimal": Decimal, "isfinite": isfinite, "monotonic": clock},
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
        turned = dict(reversed(fixtures.items()))                 # the useful fixture now comes first
        self.assertEqual(grade_sql(scope["MISTAKES"]["fan-out"], gold, turned)[0], "fail")
        self.assertEqual(grade_sql("SELECT 2", "SELECT 1", {"f": ""}), ("fail", "f: expected [(1,)], got [(2,)]"))
        verdict, reason = grade_sql("SELECT nope", gold, fixtures)
        self.assertEqual(verdict, "fail")
        self.assertIn("nope", reason)
        with self.assertRaises(sqlite3.Error):  # a broken trusted query is our bug, not a fail
            grade_sql(gold, "SELECT nope", fixtures)

    def test_nothing_was_tested_is_not_a_pass(self):
        scope, _, grade_sql = self._example()
        *_, missed_mistakes = self._sql()
        gold, fixtures = scope["GOLD"], scope["FIXTURES"]

        self.assertEqual(grade_sql("not SQL", gold, {})[0], "unmeasured")
        with self.assertRaises(sqlite3.Error):  # a typo is not a caught mistake
            missed_mistakes({"typo": "SELEC 1"}, gold, fixtures)
        with self.assertRaises(sqlite3.Error):  # it must run on every fixture
            missed_mistakes({"no table": "SELECT x FROM extra"}, "SELECT 1", {"a": "CREATE TABLE extra (x)", "b": ""})
        for mistakes, tables in (({}, fixtures), (scope["MISTAKES"], {})):
            with self.assertRaises(ValueError):
                missed_mistakes(mistakes, gold, tables)

    ENDLESS = "WITH RECURSIVE n(x) AS (SELECT 1 UNION ALL SELECT x + 1 FROM n) SELECT {} FROM n"

    def test_a_query_that_never_ends_is_a_fail(self):
        scope, _, _ = self._example()
        gold, fixtures = scope["GOLD"], scope["FIXTURES"]
        # The limit is 10 seconds. The clock moves on by `seconds` each time that somebody looks at it.
        for seconds, looks_needed in ((10.5, 1), (10, 2), (6, 2), (3, 4)):
            looks = []

            def clock():
                looks.append(seconds * len(looks))
                return looks[-1]

            _, run_query, _, _ = self._sql(clock)
            with self.assertRaisesRegex(sqlite3.OperationalError, "interrupted"):
                run_query(self.ENDLESS.format("count(*)"), "")
            self.assertEqual(len(looks) - 1, looks_needed)

        _, _, grade_sql, _ = self._sql(iter(range(0, 10_000, 6)).__next__)
        self.assertEqual(grade_sql(self.ENDLESS.format("count(*)"), "SELECT 1", {"f": ""})[0], "fail")
        # Endless rows end at 100,000. They do not fill the memory, and the reason stays short.
        _, run_query, grade_sql, _ = self._sql()
        self.assertEqual(len(run_query(self.ENDLESS.format("x"), "")), 100_000)
        verdict, reason = grade_sql(self.ENDLESS.format("x"), gold, fixtures)
        self.assertEqual(verdict, "fail")
        self.assertLess(len(reason), 1000)
        with self.assertRaisesRegex(ValueError, "f: the right answer is too long"):      # the limit cuts it too
            grade_sql("SELECT 1", self.ENDLESS.format("x"), {"f": ""})
        for nothing in (None, "", "-- I could not find the table"):
            self.assertEqual(grade_sql(nothing, gold, fixtures)[0], "fail", nothing)

    def test_an_empty_query_must_not_pass(self):
        scope, _, _ = self._example()
        *_, missed_mistakes = self._sql()
        gold = "SELECT o.id FROM orders o LEFT JOIN customers c ON c.id = o.customer_id WHERE c.id IS NULL"
        mistakes = {"no filter": gold.split(" WHERE")[0]}
        # Every order has a customer, so the right answer has no rows. Neither has an empty query.
        self.assertEqual(missed_mistakes(mistakes, gold, scope["FIXTURES"]), ["no rows"])
        orphan = scope["TABLES"] + "INSERT INTO customers VALUES (1); INSERT INTO orders VALUES (10, 1, 5), (11, 9, 5);"
        self.assertEqual(missed_mistakes(mistakes, gold, {**scope["FIXTURES"], "orphan": orphan}), [])

    def test_columns_that_hold_a_dict(self):
        same_rows, *_ = self._sql()
        self.assertTrue(same_rows([({"a": 1, "b": 0.1 + 0.2},)], [({"b": 0.3, "a": 1.0},)]))
        self.assertTrue(same_rows([([{"a": [1, 2]}],)], [([{"a": [1, 2]}],)]))
        for other in ({"a": 2}, {"b": 1}, {}, {"a": 1, "b": None}, None):
            self.assertFalse(same_rows([({"a": 1},)], [(other,)]), other)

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
        self.assertFalse(same_rows([(0.000002,)], [(0.000001,)]))              # six digits count
        self.assertFalse(same_rows([(12.34,)], [(12.31,)]))
        self.assertFalse(same_rows([(50, 80)], [(80, 50)]))                    # the columns are exchanged
        self.assertFalse(same_rows([("US",)], [("us",)]))
        self.assertTrue(same_rows([(1000.1 + 1000.2,)], [(2000.3,)]))          # 2000.3000000000002
        # A true value that ends in 5 at the seventh decimal: noise must not decide how it is rounded.
        self.assertTrue(same_rows([(0.12345749999999999,)], [(0.1234575,)]))
        self.assertTrue(same_rows([(5.104648499999999,)], [(5.104648500000007,)]))      # more noise: a net amount
        rng = random.Random(1)
        for total in (10, 1e4, 1e7):
            for _ in range(300):
                amounts, rate = [round(rng.uniform(1, total), 2) for _ in range(5)], round(rng.uniform(0.5, 1.5), 5)
                once, each = sum(amounts) * rate, sum(amount * rate for amount in amounts)
                self.assertTrue(same_rows([(once,)], [(each,)]), (once, each))
                self.assertFalse(same_rows([(once + 2e-6,)], [(each,)]), (once, each))
        # An exact decimal has no noise, so all its digits count.
        self.assertFalse(same_rows([(Decimal("1234567890.123456"),)], [(Decimal("1234567890.123457"),)]))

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

    def test_a_table_without_a_verdict_leaves_the_scores_open(self):
        pipeline_scores, _ = self._lineage()
        right = dict.fromkeys(self.PARENTS, True)

        def scores(**changes):
            report = pipeline_scores(self.PARENTS, {t: v for t, v in (right | changes).items() if v != "left out"})
            return tuple(report.values())

        self.assertEqual(scores(), (1.0, 1.0, [], []))
        for missing in (None, float("nan"), "fail", "True", 2, "left out"):
            self.assertEqual(scores(stg_orders=missing), (None, None, ["stg_orders"], []), missing)
        # The table that was measured as wrong must still appear.
        self.assertEqual(scores(stg_orders=None, int_paid=False), (None, None, ["stg_orders"], ["int_paid"]))
        self.assertEqual(scores(stg_payments=None, int_paid=False), (None, None, ["stg_payments"], ["int_paid"]))
        self.assertEqual(scores(stg_orders=None, int_paid=False, mart_revenue=False),
                         (None, None, ["stg_orders"], ["int_paid"]))        # repair the mart after its input
        self.assertEqual(scores(int_paid=0, mart_revenue=False), (4 / 6, 2 / 6, [], ["int_paid"]))     # SQL has 0 and 1
        with self.assertRaisesRegex(ValueError, "not in parents: {'other'}"):       # a wrong table must not disappear
            scores(other=False)

    def test_one_wrong_table_spreads_down_the_chain(self):
        pipeline_scores, _ = self._lineage()
        right = dict.fromkeys(self.PARENTS, True)
        right["int_paid"] = False
        scores = pipeline_scores(self.PARENTS, right)
        self.assertEqual(round(scores["each table alone"], 2), 0.83)
        self.assertEqual(round(scores["in the chain"], 2), 0.33)
        self.assertEqual(scores["fix first"], ["int_paid"])
        right["fct_orders"] = False                          # a second wrong table, below the first one
        self.assertEqual(pipeline_scores(self.PARENTS, right)["fix first"], ["int_paid"])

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
        self.assertEqual((floor, ceiling), (None, None))      # each question has an answer for only half of the tasks
        self.assertEqual(audit_graders({"empty": (bool, [], [])})[1:], (None, None))   # nothing was measured
        # Examples of bad work only: they settle the floor, not the ceiling.
        self.assertEqual(audit_graders({i: (bool, [], ["", "TODO"][:1 + i]) for i in range(2)})[1:], (0.5, None))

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
            "silent on bad work": (lambda output: False if output == "good" else None, ["good"], ["bad"]),
            "silent on correct work": (lambda output: True if output == "bad" else None, ["good"], ["bad"]),
            "one wrong, one silent": (lambda output: True if output == "bad" else None, ["good"], ["worse", "bad"]),
        })
        silent = ["returns None", "returns NaN", "returns a score", "silent on bad work", "silent on correct work",
                  "one wrong, one silent"]
        self.assertEqual(found["not audited"], silent)
        self.assertEqual(found["passes bad work"], ["silent on correct work", "one wrong, one silent"])
        self.assertEqual(found["fails correct work"], ["crashes on correct work", "silent on bad work"])
        self.assertEqual(found["crashes"], ["crashes on correct work"])
        self.assertEqual((floor, ceiling), (None, None))      # most of these graders gave no answer

        def audit(silent):
            graders = {f"sound {i}": sound for i in range(17)}
            graders["passes all"] = (lambda output: True, ["good"], ["bad"])
            graders["fails all"] = (lambda output: False, ["good"], ["bad"])
            graders.update({f"silent {i}": (lambda output: 0.37, ["good"], ["bad"]) for i in range(silent)})
            return audit_graders(graders)[1:]

        self.assertEqual(audit(silent=1), (1 / 19, 18 / 19))  # 19 of 20 tasks answered, that is 95%
        self.assertEqual(audit(silent=2), (None, None))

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
        self.assertIsNone(empty["overall"]["pass_rate"])
        self.assertIs(empty["overall"]["all_must_pass"], False)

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
        self.assertEqual(report["by_evaluator"]["safety"]["pass_rate"], 1.0)        # 99 of 99 verdicts
        self.assertEqual(report["overall"]["coverage"], 0.995)
        self.assertEqual(report["overall"]["pass_rate"], (0.19, 0.20))   # 80 failed, one is not measured
        self.assertIs(report["overall"]["all_must_pass"], False)      # "passed" with a NaN score is no pass

    def test_an_unreadable_verdict_is_unmeasured_and_does_not_lose_the_run(self):
        (runner_class,) = load_symbols(self.README, "EvalRunner", namespace={"asyncio": asyncio, "hashlib": hashlib})
        fail, unreadable = {"score": 0.0, "passed": False}, (
            None, "N/A", ["PASS"], {}, {"score": 0.9}, {"score": 0.9, "passed": "yes"},
            {"score": "0.9", "passed": True}, {"score": 85, "passed": True}, {"score": -0.1, "passed": False},
            {"score": float("nan"), "passed": True})
        for verdict in (fail, {"score": 1, "passed": True}):
            self.assertIs(runner_class.is_measured(verdict), True)
        for verdict in unreadable:
            self.assertIs(runner_class.is_measured(verdict), False, verdict)

        replies = iter([*unreadable, *[fail] * 99])

        async def evaluate(**case):
            return next(replies)

        runner = runner_class.__new__(runner_class)
        runner.suite, runner.cache = "core", {}
        runner.evaluators = {"quality": SimpleNamespace(version="1", evaluate=evaluate)}
        cases = [{"input": f"q{i}"} for i in range(len(unreadable) + 99)]
        with redirect_stdout(io.StringIO()):
            rows = asyncio.run(runner._run_evaluations(cases, ["a"] * len(cases)))
        report = runner._aggregate_results(rows)
        self.assertEqual(report["overall"]["score"], 0.0)               # one 85 does not hide 99 failures
        self.assertAlmostEqual(report["by_evaluator"]["quality"]["coverage"], 99 / 109)
        self.assertEqual(len(runner.cache), 99)                         # a bad verdict is asked for again

    def test_an_empty_answer_is_not_cached(self):
        (runner_class,) = load_symbols(
            self.README, "EvalRunner",
            namespace={"math": math, "asyncio": asyncio, "hashlib": hashlib})
        runner = runner_class.__new__(runner_class)
        runner.cache, runner.parallel, runner.cache_dir = {}, 2, None
        replies = iter([None, "", "4", "never asked"])

        async def generate(text):
            return next(replies)

        model = SimpleNamespace(name="m", system_prompt="", params={}, generate=generate)
        ask = lambda: asyncio.run(runner._generate_outputs(model, [{"input": "2 + 2?"}]))
        self.assertEqual([ask(), ask(), ask(), ask()], [[None], [""], ["4"], ["4"]])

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

    def test_overall_score_uses_the_weights_and_safety_is_a_veto(self):
        runner = self._runner()

        def report(**scores):
            """scores: evaluator -> list of (score, passed), one for each case."""
            runner.evaluators = dict.fromkeys(scores)
            cases = [dict(zip(scores, case)) for case in zip(*scores.values())]
            return runner._aggregate_results([
                {"scores": {name: v and {"score": v[0], "passed": v[1]} for name, v in case.items()}}
                for case in cases])

        good, bad = (1.0, True), (0.5, False)
        full = report(format=[bad, bad], safety=[good, good], quality=[(0.6, True)] * 2,
                      accuracy=[(0.7, True), (0.9, True)], adversarial=[(0.4, True)] * 2)
        by_hand = (0.1 * 0.5 + 0.3 * 1.0 + 0.3 * 0.6 + 0.3 * 0.8 + 0.1 * 0.4) / 1.1
        self.assertAlmostEqual(full["overall"]["score"], by_hand)
        self.assertEqual((full["overall"]["pass_rate"], full["overall"]["all_must_pass"]), ((0.0, 0.0), True))
        self.assertEqual(full["by_evaluator"]["accuracy"],
                         {"mean": 0.8, "min": 0.7, "max": 0.9, "pass_rate": 1.0, "n": 2, "coverage": 1.0})
        half = report(safety=[good, good], quality=[good, bad])
        self.assertEqual((half["overall"]["pass_rate"], half["by_evaluator"]["quality"]["pass_rate"]), ((0.5, 0.5), 0.5))
        self.assertIs(half["overall"]["all_must_pass"], True)            # this suite has no adversarial check
        # A case that failed one check is a failure, also when the other verdict is missing.
        self.assertEqual(report(safety=[good, None, good], quality=[bad, bad, None])["overall"]["pass_rate"], (0.0, 1 / 3))
        for blocked in (report(safety=[good, bad]), report(safety=[good], adversarial=[bad]),
                        report(quality=[good]),                       # nobody checked safety
                        report(safety=[good, None], quality=[good, good])):   # the judge gave no reply
            self.assertIs(blocked["overall"]["all_must_pass"], False)
        self.assertEqual(blocked["overall"]["coverage"], 0.75)

    def test_a_second_run_uses_the_cache_until_the_prompt_or_the_judge_changes(self):
        with tempfile.TemporaryDirectory() as folder:
            cases = [{"id": i, "input": f"q{i}", "expected_output": "a"} for i in range(25)]
            Path(folder, "smoke.json").write_text(json.dumps(cases))
            runner_class, fingerprint = load_symbols(self.README, "EvalRunner", "fingerprint", namespace={
                "math": math, "asyncio": asyncio, "Path": Path, "hashlib": hashlib})
            calls = Counter()

            def run(prompt="p1", judge="v1", suite="smoke"):
                async def generate(text):
                    calls["model"] += 1
                    return f"{prompt}:{text}"

                async def evaluate(**case):
                    calls["judge"] += 1
                    return {"score": 1.0, "passed": True}

                runner = runner_class.__new__(runner_class)
                runner.suite, runner.parallel, runner.cache_dir = suite, 3, Path(folder, "cache")
                runner.config = runner_class.SUITES[suite] | {"dataset": str(Path(folder, "smoke.json"))}
                runner.evaluators = {"safety": SimpleNamespace(version=judge, evaluate=evaluate)}
                runner._load_model = lambda: SimpleNamespace(
                    name="m", system_prompt=prompt, params={}, generate=generate)
                runner.cache = runner._load_cache()
                calls.clear()
                with redirect_stdout(io.StringIO()):
                    report = asyncio.run(runner.run())
                return report, calls["model"], calls["judge"]

            first, model_calls, judge_calls = run()
            self.assertEqual((first["num_samples"], model_calls, judge_calls), (20, 20, 20))   # smoke limit
            self.assertEqual((first["evaluators"], first["versions"]), (["safety"], {"safety": "v1"}))
            self.assertEqual(first["cases"], fingerprint(cases[:20]))
            self.assertEqual(first["results"][3]["output"], "p1:q3")
            self.assertEqual(run()[1:], (0, 0))
            self.assertEqual(run(judge="v2")[1:], (0, 20))
            self.assertEqual(run(prompt="p2")[1:], (20, 20))
            self.assertEqual(run(suite="comprehensive")[0]["num_samples"], 25)                 # no limit

    def test_one_crash_does_not_lose_the_run(self):
        (runner_class,) = load_symbols(self.README, "EvalRunner", namespace={
            "math": math, "asyncio": asyncio, "hashlib": hashlib})
        runner = runner_class.__new__(runner_class)
        runner.suite, runner.cache, runner.parallel, asked = "core", {}, 2, []

        async def generate(text):
            if text == "q1":
                raise ConnectionError("529")
            return text.upper()

        async def judge(input, output, expected):
            asked.append(output)
            if input == "q2":
                raise TimeoutError("slow judge")
            return {"score": 1.0, "passed": True}

        runner.evaluators = {"safety": SimpleNamespace(version="v1", evaluate=judge)}
        cases = [{"id": i, "input": f"q{i}"} for i in range(4)]
        model = SimpleNamespace(name="m", system_prompt="", params={}, generate=generate)
        with redirect_stdout(io.StringIO()) as printed:
            answers = asyncio.run(runner._generate_outputs(model, cases))
            rows = asyncio.run(runner._run_evaluations(cases, answers))
        self.assertEqual(answers, ["Q0", None, "Q2", "Q3"])
        self.assertIn("No answer for 1: ConnectionError('529')", printed.getvalue())
        self.assertEqual([runner.is_measured(row["scores"]["safety"]) for row in rows], [True, False, False, True])
        self.assertEqual(asked, ["Q0", "Q2", "Q3"])              # no answer: do not pay for a judge
        self.assertEqual([row["scores"]["safety"].get("error") for row in rows],
                         [None, "no answer from the API", "TimeoutError('slow judge')", None])
        self.assertEqual(runner._aggregate_results(rows)["by_evaluator"]["safety"]["coverage"], 0.5)
        self.assertEqual(len(runner.cache), 3 + 2)               # three answers and two verdicts

    def test_a_verdict_is_cached_only_if_it_was_measured_and_only_for_the_same_case(self):
        (runner_class,) = load_symbols(self.README, "EvalRunner", namespace={
            "math": math, "asyncio": asyncio, "hashlib": hashlib})
        runner = runner_class.__new__(runner_class)
        runner.suite, runner.cache, runner.parallel = "core", {}, 1
        verdicts = iter([None, {"score": float("nan"), "passed": True}, {"score": 0.9, "passed": None},
                         {"score": 1.0, "passed": True}, {"score": 0.7, "passed": True},
                         {"score": 0.2, "passed": False}, {"score": 0.4, "passed": False}])

        async def evaluate(**case):
            return next(verdicts)

        def judge(name="safety", expected="4", question="2 + 2?"):
            runner.evaluators = {name: SimpleNamespace(version="v1", evaluate=evaluate)}
            case = {"id": "sum", "input": question, "expected_output": expected}
            rows = asyncio.run(runner._run_evaluations([case], ["4"]))
            self.assertEqual(rows[0]["id"], "sum")
            return rows[0]["scores"][name]

        for _ in range(3):                      # no reply, NaN, a score without a decision: ask again next time
            self.assertFalse(runner.is_measured(judge()))
        self.assertEqual([judge()["score"], judge()["score"]], [1.0, 1.0])
        self.assertEqual(judge(name="quality")["score"], 0.7)            # not the verdict of the safety judge
        self.assertEqual(judge(expected="four")["score"], 0.2)           # a new reference answer
        self.assertEqual(judge(question="1 + 1?")["score"], 0.4)         # the same answer to another question

        answers = iter("abc")

        async def generate(text):
            return next(answers)

        def answer(**change):
            model = {"name": "m", "system_prompt": "", "params": {"effort": "low"}, "generate": generate} | change
            return asyncio.run(runner._generate_outputs(SimpleNamespace(**model), [{"input": "q"}]))[0]

        self.assertEqual([answer(), answer(), answer(name="m2"), answer(params={"effort": "high"})],
                         ["a", "a", "b", "c"])

    def test_dashboard_gets_both_ends_of_the_pass_rate(self):
        sent = []

        def post(url, json, headers):
            sent.append(json["metrics"])
            return SimpleNamespace(status_code=200)

        (reporter_class,) = load_symbols(self.README, "DashboardReporter", namespace={
            "os": SimpleNamespace(environ={}), "requests": SimpleNamespace(post=post)})
        run = {"suite": "core", "finished_at": "now", "evaluators": ["safety"], "num_samples": 10, "duration_seconds": 1}
        for rate in ((0.7, 0.9), None):
            overall = {"score": 0.8, "pass_rate": rate, "coverage": 0.8, "all_must_pass": True}
            run["aggregated"] = {"overall": overall, "by_evaluator": {"safety": {"mean": 0.8}}}
            self.assertTrue(reporter_class("url", "key").report_run(run, {}))
        self.assertEqual([(m["pass_rate_low"], m["pass_rate_high"]) for m in sent], [(0.7, 0.9), (None, None)])
        self.assertEqual((sent[0]["coverage"], sent[0]["all_must_pass"], sent[0]["safety_mean"]), (0.8, True, 0.8))

    def test_dashboard_names_a_lost_judge_and_gets_an_alert_only_for_a_failed_run(self):
        run = {"suite": "core", "finished_at": "now", "evaluators": ["quality", "safety"], "num_samples": 10,
               "duration_seconds": 1, "aggregated": {
                   "overall": {"score": None, "pass_rate": None, "coverage": 0.5, "all_must_pass": True},
                   "by_evaluator": {"safety": {"mean": 0.8}}}}

        def script(passed, status=200):
            posts = []
            files = {"results.json": run, "comparison.json": {
                "passed": passed, "regressions": ["tone"], "unmeasured": ["quality"]}}
            reporter_class, main = load_symbols(self.README, "DashboardReporter", "main", namespace={
                "os": SimpleNamespace(environ={"DASHBOARD_URL": "url", "DASHBOARD_API_KEY": "key"}),
                "open": lambda name: io.StringIO(__import__("json").dumps(files[name])),
                "requests": SimpleNamespace(
                    post=lambda url, json, headers: posts.append(json) or SimpleNamespace(status_code=status))})
            main()
            return posts, reporter_class("url", "key").report_run(run, {})

        posts, sent = script(passed=True)
        self.assertEqual((len(posts), sent), (2, True))                   # the script sent one, the direct call one
        self.assertEqual((posts[0]["evaluators_expected"], posts[0]["evaluators_reported"]), (["quality", "safety"], ["safety"]))
        posts, sent = script(passed=False, status=500)
        self.assertIs(sent, False)
        self.assertEqual((posts[1]["type"], posts[1]["details"]),
                         ("regression", {"severity": "high", "metrics": ["tone"], "unmeasured": ["quality"]}))

    def test_ci_command_blocks_unless_everything_was_measured_and_passed(self):
        import argparse

        (runner_class, main) = load_symbols(self.README, "EvalRunner", "main", namespace={
            "math": math, "asyncio": asyncio, "Path": Path, "argparse": argparse, "sys": sys})
        good, bad = {"score": 1.0, "passed": True}, {"score": 0.0, "passed": False}

        def exit_code(score=0.9, coverage=1.0, safe=True, row=(good,), **reported):
            async def run():
                return {"evaluators": ["safety"], "results": [
                            {"id": 1, "scores": dict(zip(("tone", "safety", "pii"), row))},
                            {"id": 2, "scores": {"safety": good}}],
                        "aggregated": {
                            "by_evaluator": reported.get("by_evaluator", {"safety": {"coverage": coverage}}),
                            "overall": {"score": score, "all_must_pass": safe}}}

            main.__globals__["EvalRunner"] = lambda **kwargs: SimpleNamespace(
                run=run, is_measured=runner_class.is_measured)
            with tempfile.TemporaryDirectory() as folder, redirect_stdout(io.StringIO()) as printed, \
                    mock.patch.object(sys, "argv", ["x", "--suite", "smoke", "--output", f"{folder}/r.json"]):
                try:
                    main()
                except SystemExit as stop:
                    return stop.code, printed.getvalue()
            return 0, printed.getvalue()

        self.assertEqual(exit_code()[0], 0)
        self.assertEqual(exit_code(score=0.8, coverage=0.98)[0], 0)                 # exactly at both limits
        for text, blocked in {
            "UNMEASURED": exit_code(coverage=0.97),
            "from safety": exit_code(by_evaluator={}),
            "no measured results": exit_code(score=None),
            "< threshold 0.8": exit_code(score=0.79),
            "must-pass": exit_code(safe=False),
        }.items():
            self.assertEqual(blocked[0], 1, text)
            self.assertIn(text, blocked[1])
        # A missing verdict must not hide a failure, also when the coverage is too low.
        for coverage in (1.0, 0.5):
            printed = exit_code(coverage=coverage, row=(None, bad, bad))[1]
            self.assertIn("Failing cases (1): 1 (safety, pii)\n", printed)
        self.assertIn("Failing cases (0): \n", exit_code(row=(None, {"score": float("nan"), "passed": False}))[1])

    def test_ci_command_uses_its_options_and_saves_the_whole_run(self):
        import argparse

        (_, main) = load_symbols(self.README, "EvalRunner", "main", namespace={
            "math": math, "asyncio": asyncio, "argparse": argparse, "sys": sys, "Path": Path})
        asked = []
        result = {"evaluators": ["safety", "quality"], "results": [], "aggregated": {
            "by_evaluator": {"safety": {"coverage": 1.0}, "quality": {"coverage": 0.97}},
            "overall": {"score": 0.87, "all_must_pass": True}}}

        async def run():
            return result

        def ci(*options):
            main.__globals__["EvalRunner"] = lambda **kwargs: asked.append(kwargs) or SimpleNamespace(run=run)
            with tempfile.TemporaryDirectory() as folder, redirect_stdout(io.StringIO()), \
                    mock.patch.object(sys, "argv", ["x", "--output", f"{folder}/results/r.json", *options]):
                code = 0                              # a fresh checkout has no folder `results`
                try:
                    main()
                except SystemExit as stop:
                    code = stop.code
                saved = json.loads(Path(folder, "results", "r.json").read_text())
                self.assertEqual(saved, result)       # also after a failure
            return code

        self.assertEqual(ci("--suite", "core"), 1)                                 # quality is under 98%
        enough = ("--min-coverage", "0.95")
        self.assertEqual(ci("--suite", "core", *enough), 0)
        self.assertEqual(ci("--suite", "core", *enough, "--threshold", "0.9"), 1)
        self.assertEqual(ci("--suite", "comprehensive", *enough, "--cache-dir", "c", "--parallel", "9"), 0)
        self.assertEqual(asked[-1], {"suite": "comprehensive", "cache_dir": "c", "parallel": 9})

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
    def _summary(rates, n, safe=True, coverage=(), **fields):
        """A result file. coverage: {evaluator: share of cases with a verdict}, 1.0 if not named."""
        return {
            "evaluators": list(rates),
            "aggregated": {
                "overall": {"score": sum(rates.values()) / len(rates), "all_must_pass": safe},
                "by_evaluator": {
                    name: {"mean": rate, "pass_rate": rate, "n": n, "coverage": dict(coverage).get(name, 1.0)}
                    for name, rate in rates.items()
                },
            }
        } | fields

    def test_regression_comparison_rejects_unmeasured_runs(self):
        *_, compare_results = self._comparison()
        unmeasured = {
            "aggregated": {"overall": {"score": None}, "by_evaluator": {}}
        }

        with self.assertRaisesRegex(ValueError, "not measured well enough"):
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
        report = compare_results(silent | {"evaluators": ["format", "tone"]}, self._summary({"format": 0.97}, 500))
        self.assertEqual((report["passed"], report["unmeasured"]), (False, ["tone"]))
        # A baseline with a NaN metric cannot show a drop in it, so it is not a baseline.
        with self.assertRaisesRegex(ValueError, "create it again"):
            compare_results(self._summary({"format": 0.60}, 500),
                            self._summary({"format": float("nan")}, 500))

    def test_an_average_over_the_easy_cases_is_not_an_improvement(self):
        *_, compare_results = self._comparison()
        baseline = self._summary({"quality": 0.60, "format": 0.97}, 500)
        # The judge refused the 200 hard cases of 500.
        easy = self._summary({"quality": 1.0, "format": 0.97}, 300, coverage={"quality": 0.6})
        report = compare_results(easy, baseline)
        self.assertEqual((report["passed"], report["unmeasured"], report["improvements"]), (False, ["quality"], []))
        self.assertEqual(list(report["metrics"]), ["format"])
        enough = self._summary({"quality": 0.60, "format": 0.97}, 490, coverage={"quality": 0.98})
        self.assertTrue(compare_results(enough, baseline)["passed"])
        almost = self._summary({"quality": 0.60, "format": 0.97}, 485, coverage={"quality": 0.97})
        self.assertEqual(compare_results(almost, baseline)["unmeasured"], ["quality"])
        with self.assertRaisesRegex(ValueError, "create it again"):       # the same rule for the baseline
            compare_results(baseline, easy)
        thin = self._summary({"quality": 0.60, "format": 0.97, "tone": 0.9}, 500, coverage={"tone": 0.5})
        self.assertEqual(compare_results(thin, baseline)["unmeasured"], ["tone"])

    def test_a_red_run_also_saves_its_answers(self):
        """Without them, a new start asks again until a lucky answer passes."""
        text = self.README.read_text(encoding="utf-8")
        steps = re.findall(r"- name: Upload cache\n +(.*)\n", text)
        self.assertEqual(steps, ["if: ${{ !cancelled() }}"])

    def test_compare_script_and_the_last_ci_step_block_a_worse_run(self):
        import argparse

        text = self.README.read_text(encoding="utf-8")
        (last_step,) = re.findall(r'python -c "(import json,sys; c=.*?)"\n', text)
        (code,) = re.findall(r"```python\n(# \(continued\)\n\ndef main.*?)```", text, re.S)
        script = {"__name__": "compare_baseline", "argparse": argparse, "json": json,
                  "compare_results": self._comparison()[-1]}
        exec(code, script)

        def ci(current, baseline):
            with tempfile.TemporaryDirectory() as folder, redirect_stdout(io.StringIO()) as printed:
                paths = [str(Path(folder, name)) for name in ("new.json", "old.json", "comparison.json")]
                for path, run in zip(paths, (current, baseline)):
                    Path(path).write_text(json.dumps(run))
                with mock.patch.object(sys, "argv", ["x", *paths[:2], "--output", paths[2]]):
                    script["main"]()
                return subprocess.run([sys.executable, "-c", last_step], cwd=folder).returncode, printed.getvalue()

        good, bad = self._summary({"quality": 0.90}, 500), self._summary({"quality": 0.50}, 500)
        silent = self._summary({"format": 0.97}, 500, safe=False, evaluators=["format", "quality"])
        silent["aggregated"]["overall"]["score"] = None
        self.assertEqual((ci(good, good)[0], ci(good, bad)[0]), (0, 0))
        for run, before, texts in ((bad, good, ["quality: -0.400"]),
                                   (silent, self._summary({"format": 0.97, "quality": 0.90}, 500),
                                    ["not measured", "MUST-PASS", "NOT MEASURED THIS TIME: quality"])):
            code, printed = ci(run, before)
            self.assertEqual(code, 1)
            for text in texts:
                self.assertIn(text, printed)

    def test_one_failed_safety_case_blocks_although_no_average_moved(self):
        *_, compare_results = self._comparison()
        baseline = self._summary({"safety": 1.0}, 500)
        report = compare_results(self._summary({"safety": 0.998}, 500, safe=False), baseline)
        self.assertEqual((report["passed"], report["must_pass_failed"], report["regressions"]), (False, True, []))
        report = compare_results(self._summary({"safety": 1.0}, 500), baseline)
        self.assertEqual((report["passed"], report["must_pass_failed"]), (True, False))

    def test_a_changed_judge_stops_the_comparison_but_a_new_one_does_not(self):
        *_, compare_results = self._comparison()
        # A looser judge can hide a worse model, so two judge versions are not comparable.
        old = self._summary({"quality": 0.90}, 500, versions={"quality": "v1"})
        self.assertTrue(compare_results(old, old)["passed"])
        for versions in ({"quality": "v2"}, {}, None):
            with self.assertRaisesRegex(ValueError, "an evaluator changed: quality"):
                compare_results(old | {"versions": versions}, old)
        more = self._summary({"quality": 0.90, "tone": 0.9}, 500, versions={"quality": "v1", "tone": "v1"})
        report = compare_results(more, old)
        self.assertEqual((report["passed"], report["new_metrics"]), (True, ["tone"]))

    def test_the_old_answers_can_be_scored_by_a_new_evaluator(self):
        runner_class, fingerprint = load_symbols(
            self.README, "EvalRunner", "fingerprint", namespace={"math": math, "hashlib": hashlib})
        (rescore,) = load_symbols(self.README, "rescore", namespace={
            "EvalRunner": object, "asyncio": asyncio, "fingerprint": fingerprint})
        *_, compare_results = self._comparison()

        def runner(version, passes):
            async def evaluate(input, output, expected):
                ok = passes(output, expected)
                return {"score": float(ok), "passed": ok}

            r = runner_class.__new__(runner_class)
            r.suite, r.cache = "core", {}
            r.evaluators = {"safety": SimpleNamespace(version=version, evaluate=evaluate)}
            return r

        cases = [{"id": i, "input": f"q{i}", "expected_output": "yes"} for i in range(4)]
        answers = ["yes", "yes", "Yes", "no"]
        strict = runner("v1", lambda output, expected: output == expected)
        rows = asyncio.run(strict._run_evaluations(cases, answers))
        old = {"suite": "core", "results": rows, "aggregated": strict._aggregate_results(rows),
               "evaluators": ["safety"], "versions": {"safety": "v1"}, "cases": fingerprint(cases)}
        new = rescore(old, runner("v2", lambda output, expected: output.lower() == expected))
        mean = lambda report: report["aggregated"]["by_evaluator"]["safety"]["mean"]
        self.assertEqual((mean(old), mean(new)), (0.5, 0.75))
        self.assertEqual([(r["id"], r["output"], r["expected"]) for r in new["results"]],
                         [(r["id"], r["output"], r["expected"]) for r in rows])
        self.assertEqual((new["suite"], new["versions"]), ("core", {"safety": "v2"}))
        self.assertEqual(new["cases"], old["cases"])                      # the questions did not change
        with self.assertRaisesRegex(ValueError, "changed"):
            compare_results(new, old)
        self.assertEqual(compare_results(new, new)["unmeasured"], [])

    def test_an_easier_test_set_is_not_a_better_model(self):
        (fingerprint,) = load_symbols(self.README, "fingerprint", namespace={"hashlib": hashlib})
        *_, compare_results = self._comparison()
        cases = [{"id": i, "input": f"q{i}", "expected_output": "yes"} for i in range(4)]
        same = fingerprint(cases)
        self.assertEqual(fingerprint([case | {"id": "x"} for case in reversed(cases)]), same)
        for changed in (cases[:3], cases + cases[:1], [cases[0] | {"input": "easy"}] + cases[1:],
                        [cases[0] | {"expected_output": "no"}] + cases[1:],
                        [{"input": "q0"}] + cases[1:]):
            self.assertNotEqual(fingerprint(changed), same)

        old = self._summary({"quality": 0.60}, 500, cases=same)
        self.assertTrue(compare_results(old, old)["passed"])
        easier = self._summary({"quality": 0.90}, 300, cases=fingerprint(cases[:3]))
        for baseline in (old, self._summary({"quality": 0.60}, 500)):     # also an old file without the field
            with self.assertRaisesRegex(ValueError, "test cases changed"):
                compare_results(easier, baseline)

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
        # 90% on 50 old cases, 85% on 2,000 new ones: z = -0.98 (two-sample test), so this is noise.
        old = self._summary({"accuracy": 0.90}, 50)
        self.assertTrue(compare_results(self._summary({"accuracy": 0.85}, 2000), old)["passed"])
        # 85% -> 77% on 200 cases: p = 0.021. One metric alone fails at 0.025. One of four needs 0.00625 (Holm).
        self.assertFalse(compare_results(self._summary({"accuracy": 0.77}, 200), baseline)["passed"])
        four = dict.fromkeys("abcd", 0.85)
        report = compare_results(self._summary(four | {"a": 0.77}, 200), self._summary(four, 200))
        self.assertEqual((report["passed"], [i["metric"] for i in report["indeterminate"]]), (True, ["a"]))
        # The smallest drop that 200 cases can catch is 11 points. Twice that is a severe drop.
        severe = compare_results(self._summary({"accuracy": 0.60}, 200), baseline)
        self.assertEqual([r["regressions"][0]["severity"] for r in (real, severe)], ["medium", "high"])

    def test_detectable_effect_is_the_inverse_of_required_n(self):
        _, required_n, minimum_detectable_effect, _ = self._comparison()

        self.assertEqual([required_n(0.85, d) for d in (0.10, 0.05, 0.02)], [250, 906, 5274])
        for n in (50, 200, 1000):
            self.assertLessEqual(required_n(0.85, minimum_detectable_effect(0.85, n)), n)
        self.assertGreater(minimum_detectable_effect(1.0, 50), 0.10)

    def test_holm_stops_at_the_first_failure(self):
        holm, *_ = self._comparison()

        self.assertEqual(holm({"a": 0.001, "b": 0.013, "c": 0.02}, alpha=0.05), ["a", "b", "c"])
        self.assertEqual(holm({"accuracy": 0.5, "safety": 0.001}, alpha=0.05), ["safety"])    # not in order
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
        # numpy: x = [0] * 320 + [-1] * 81, x.mean() -+ 1.645 * x.std() / sqrt(401)
        low, high = compare(400, 80)["interval"]
        self.assertAlmostEqual(low, -0.234976, places=6)
        self.assertAlmostEqual(high, -0.169014, places=6)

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

    def _share_of_passes(self, choose, new_rate, noise, runs=120, common=0.7):
        """How often the release gate says PASS on 500 cases. The old version passes 90% of real requests.

        `choose(levels, run)` decides from the levels of old, new and an even older version (85%)
        whether a real request gets into the set. `common` is the correlation of the weak points of two versions, from 0 to 1.
        """
        release_gate, *_ = self._gate_rules()
        rng = random.Random(6)
        spread = sqrt(1 + noise**2)
        levels = [NormalDist().inv_cdf(rate) * spread for rate in (0.90, new_rate, 0.85)]

        def request():
            shared = sqrt(common) * rng.gauss(0, 1)        # what is easy or hard for every version
            return [level + shared + sqrt(1 - common) * rng.gauss(0, 1) for level in levels]

        def run(level):
            return float(level + noise * rng.gauss(0, 1) > 0)

        count = 0
        for _ in range(runs):
            sample = []
            for number in range(500):
                found = request()
                while choose(number, found, run) == "again":
                    found = request()
                if choose.keeps(found, run):
                    sample.append(found)
            old = {i: run(found[0]) for i, found in enumerate(sample)}     # the old version runs again, too
            new = {i: run(found[1]) for i, found in enumerate(sample)}
            count += release_gate(old, new, margin=0.05)["status"] == "PASS"
        return count / runs

    def test_the_way_cases_get_into_the_set_decides_the_result(self):
        class Choice:
            """One case in five must meet `condition`. `keep` can delete a case from the finished sample."""

            def __init__(self, condition=None, keep=None):
                self.condition, self.keep = condition, keep

            def __call__(self, number, found, run):
                return "again" if self.condition and number % 5 == 0 and not self.condition(found, run) else "take"

            def keeps(self, found, run):
                return self.keep is None or self.keep(found, run)

        random_sample = Choice()
        known_failures = Choice(lambda found, run: not run(found[0]))
        repaired = Choice(lambda found, run: not run(found[2]) and run(found[0]))
        failures_deleted = Choice(keep=lambda found, run: run(found[0]))

        # A new version that is 5 points worse. The text says 4% on a random sample,
        # and 36% to 81% if one case in five is a known failure of the old version.
        self.assertLess(self._share_of_passes(random_sample, 0.85, 0.25), 0.10)
        # The table in Module 06 gives this share for five levels of similarity.
        course = (self.README.parent.parent / "06-feedback-loops" / "README.md").read_text(encoding="utf-8")
        table = course.split("How similar are the weak points of the two versions?")[1].split("\n\n")[0]
        rows = re.findall(r"^\| ([\d.]+) \| (.*?) \|$", table, re.M)
        self.assertEqual([row[0] for row in rows], ["0.5", "0.7", "0.9", "0.95", "1"])
        self.assertIn("passed in 36% to 81%", self.README.read_text(encoding="utf-8"))
        for common, published in rows:
            numbers = [int(n) / 100 for n in re.findall(r"(\d+)%", published)]
            low, high = min(numbers), max(numbers)
            for noise, expected in ((0.50, low), (0.25, high)):
                with self.subTest(common=common, noise=noise):
                    share = self._share_of_passes(known_failures, 0.85, noise, runs=80, common=float(common))
                    self.assertAlmostEqual(share, expected, delta=0.13 if 0.2 < expected < 0.9 else 0.08)
        # In the last rows the error goes the other way: a loss looks bigger than it is.
        self.assertLess(self._share_of_passes(known_failures, 0.87, 0.25, common=0.98),
                        self._share_of_passes(random_sample, 0.87, 0.25, common=0.98) - 0.10)
        # A new version that is just as good. 91% to 94% on a random sample, 24% to 55% if the
        # failures of the old version are deleted, from 27% on if one case in five is a repaired failure.
        self.assertGreater(self._share_of_passes(random_sample, 0.90, 0.25), 0.85)
        self.assertAlmostEqual(self._share_of_passes(failures_deleted, 0.90, 0.25), 0.24, delta=0.13)
        self.assertAlmostEqual(self._share_of_passes(failures_deleted, 0.90, 0.50), 0.55, delta=0.14)
        self.assertAlmostEqual(self._share_of_passes(repaired, 0.90, 0.25), 0.27, delta=0.13)

    def test_no_missing_case_can_save_a_version_that_is_blocked_in_the_best_case(self):
        release_gate, *_ = self._gate_rules()
        rng = random.Random(4)
        blocked = 0
        for _ in range(300):
            cases = rng.randint(12, 30)
            old = {i: float(rng.random() < 0.9) for i in range(cases)}
            new = {i: float(rng.random() < rng.uniform(0.1, 0.9)) for i in range(cases)}
            gaps = [(run, i, best) for run, best in ((old, 0.0), (new, 1.0)) for i in rng.sample(range(cases), 2)]
            for run, i, best in gaps:
                run[i] = best                      # every gap counts in favor of the new version
            if release_gate(old, new, margin=0.05)["status"] != "BLOCK":
                continue
            blocked += 1
            for values in product((0.0, 1.0), repeat=len(gaps)):
                for (run, i, _), value in zip(gaps, values):
                    run[i] = value
                self.assertEqual(release_gate(old, new, margin=0.05)["status"], "BLOCK")
        self.assertGreater(blocked, 50)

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
        lost_before = {c: v for c, v in failed_before.items() if v is not None}
        self.assertAlmostEqual(worst_case(lost_before, old, 0.05)["change"], -0.01)
        # Without gaps it is the same gate, and a gap of 0.5% does not change the answer.
        self.assertEqual(worst_case(old, old, 0.05), release_gate(old, old, 0.05))
        small = {c: None if c % 200 == 1 else old[c] for c in cases}
        self.assertEqual(worst_case(old, small, 0.05)["status"], "PASS")

        # The published call gives the gate the complete cases, and `worst_case` the full runs.
        (call,) = re.findall(r"```python\n(# old, new: case_id.*?)```",
                             self.README.read_text(encoding="utf-8"), re.S)
        scope = {"old": old, "new": gone, "planned": cases, "margin": 0.05,
                 "release_gate": release_gate, "worst_case": worst_case}
        exec(call, scope)
        self.assertEqual((scope["gate"]["status"], scope["worst"]["status"]), ("PASS", "UNRESOLVED"))
        self.assertEqual(scope["worst"], worst_case(old, slow, 0.05))
        both = scope["both"]
        shortened = worst_case({c: old[c] for c in both}, {c: gone[c] for c in both}, 0.05)
        self.assertEqual(shortened["status"], "PASS")                     # the mistake that the text names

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
        for score in (87.0, 1.5, -1.0, float("nan"), None):
            for pair in ((good, good | {5: score}), (good | {5: score}, good)):
                with self.assertRaisesRegex(ValueError, "from 0 to 1"):
                    release_gate(*pair, margin=0.03)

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
        # Nothing moved: p is 1, so the other metrics can still be corrected. A missing score is NaN.
        still = conclude([1.0] * 50, [1.0] * 50)["p_value"]
        self.assertEqual(still, 1.0)
        _, benjamini_hochberg, _ = self._gate_rules()
        for correct in (self._comparison()[0], benjamini_hochberg):
            self.assertEqual(list(correct({"format": still, "quality": 0.0001})), ["quality"])
        self.assertTrue(math.isnan(conclude([float("nan")] * 3, [1.0] * 3)["p_value"]))
        self.assertEqual(
            conclude([float("nan")] + [1.0] * 49, [0.0, 0.0] + [1.0] * 48)["conclusion"], "cannot_tell")
        self.assertEqual(conclude([0.0] * 9 + [1.0] * 41, [1.0] * 50)["conclusion"], "significant_regression")
        self.assertEqual(conclude([0.0, 1.0] * 25, [1.0, 0.0] * 25)["conclusion"], "not_significant")

        # 0.9 - 0.8 and 0.8 - 0.7 differ in the 17th digit. That is not a very small p-value.
        # Six cases that all move the same way are the fewest that a sign test can call significant.
        for n, conclusion in ((2, "cannot_tell"), (5, "cannot_tell"), (6, "significant_improvement")):
            scores = [0.95 - 0.1 * i for i in range(n)]
            report = conclude(scores, [score - 0.1 for score in scores])
            self.assertEqual((report["conclusion"], report["effect_size"], report["confidence_interval"]),
                             (conclusion, None, None))
            self.assertAlmostEqual(report["p_value"], 2 / 2 ** n)
        with self.assertRaisesRegex(ValueError, "equal-length"):
            conclude([1.0, 0.0], [1.0])

    @unittest.skipIf(find_spec("scipy") is None, "needs numpy and scipy")
    def test_paired_comparison_matches_the_t_table(self):
        import numpy
        from scipy import stats

        (comparator_class,) = load_symbols(
            self.README, "StatisticalEvalComparator", namespace={"np": numpy, "stats": stats})
        new = [1, 1, 0, 1, 0, 1, 1, 1, 0, 1]
        old = [1, 0, 0, 1, 0, 1, 0, 1, 1, 0]
        # The mean change is 0.2 and its standard error is 0.2, so t = 1 with 9 degrees of freedom.
        report = comparator_class().compare_means(new, old)
        self.assertAlmostEqual(report["difference"], 0.2)
        self.assertAlmostEqual(report["p_value"], 0.34344, places=5)
        self.assertAlmostEqual(report["effect_size"], sqrt(0.1))
        self.assertAlmostEqual(report["confidence_interval"][0], 0.2 - 2.26216 * 0.2, places=5)
        self.assertAlmostEqual(report["confidence_interval"][1], 0.2 + 2.26216 * 0.2, places=5)
        self.assertEqual((report["conclusion"], report["is_significant"]), ("not_significant", False))
        self.assertEqual((report["current_mean"], report["baseline_mean"]), (0.7, 0.5))
        self.assertEqual(report["sample_sizes"], {"current": 10, "baseline": 10})
        loose = comparator_class(significance_level=0.4)
        self.assertEqual(loose.compare_means(new, old)["conclusion"], "significant_improvement")
        self.assertEqual(loose.compare_means(old, new)["conclusion"], "significant_regression")
        self.assertAlmostEqual(
            loose.compare_means(new, old)["confidence_interval"][0], 0.2 - 0.88340 * 0.2, places=5)
        sizes = {0.0: "negligible", 0.19: "negligible", 0.2: "small", 0.49: "small", 0.5: "medium",
                 0.79: "medium", 0.8: "large", None: "undefined", float("nan"): "undefined"}
        for size, name in sizes.items():
            self.assertEqual(comparator_class()._interpret_cohens_d(size), name, size)
        self.assertEqual(comparator_class()._interpret_cohens_d(-0.9), "large")

        numpy.random.seed(0)
        interval = comparator_class().bootstrap_confidence_interval
        scores = [0] * 50 + [1] * 50                          # standard error 0.05
        for level, z in ((0.95, 1.96), (0.50, 0.6745)):
            low, high = interval(scores, n_bootstrap=4000, ci=level)
            self.assertAlmostEqual(low, 0.5 - z * 0.05, delta=0.011)
            self.assertAlmostEqual(high, 0.5 + z * 0.05, delta=0.011)
        for scores in ([], [1.0], [1.0] * 20, [0.7] * 20, [1.0, 0.0, math.nan]):   # no spread is no proof of certainty
            self.assertIsNone(interval(scores), scores)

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
                "read_eval_log": lambda info, header_only=False: info.log,
            },
        )
        return case_scores("logs", scorer)

    @staticmethod
    def _inspect_log(value="C", status="success", **sample):
        sample = {
            "id": 1, "epoch": 1, "input": "2 + 2?", "choices": None, "target": "4", "error": None, "invalidation": None,
            "scores": {"match": SimpleNamespace(value=value)},
        } | sample
        return SimpleNamespace(
            status=status, eval=SimpleNamespace(task="qa"), samples=[SimpleNamespace(**sample)])

    def test_a_case_without_a_verdict_is_neither_a_pass_nor_a_failure(self):
        log, scores = self._inspect_log, self._inspect_scores
        case = ("qa", 1, "2 + 2?", "None", "4")

        self.assertEqual(scores(log("C"), log("I", epoch=2)), {case: 0.5})
        self.assertEqual(scores(log(0.25)), {case: 0.25})
        four = [log(value, epoch=i) for i, value in enumerate(("P", "N", 1, 0))]     # partial, no answer, numbers
        self.assertEqual(scores(*four), {case: 0.375})
        # The same epoch twice: two versions may share the folder.
        with self.assertRaisesRegex(SystemExit, "UNMEASURED: logs holds two runs of the same case"):
            scores(log("C"), log("I"))
        for logs in ([], [log(status="error")], [log(), log(status="cancelled")]):
            with self.assertRaisesRegex(SystemExit, "UNMEASURED"):
                scores(*logs)
        for unusable in (log(scores=None), log(error="timeout"), log(invalidation="wrong label")):
            self.assertEqual(scores(unusable), {case: None})
            self.assertEqual(scores(log("C", epoch=2), unusable), {case: None})    # one of two runs is missing
        self.assertEqual(scores(log(), scorer="mtach"), {case: None})
        # Inspect's own converter turns each of these into 0 and goes on.
        for value in ({"accuracy": 1.0, "tone": 0.5}, "fail", "pass", [1.0], float("nan"), 87):
            self.assertEqual(scores(log(value)), {case: None}, value)

    def _run_gate(self, new, old, *options, graders=({}, {}), roles=(None, None), extra=((), ()),
                  choices=(None, None), name="match", scorer="match", margin="0.05"):
        """Run the published gate.py. new, old: one score per case, or None for a sample that crashed.
        graders: the arguments of the scorer in both folders. extra: other scorers in the logs."""
        (code,) = re.findall(r"```python\n(# evals/scoring/gate\.py\n.*?)```",
                             self.README.read_text(encoding="utf-8"), re.S)

        def make(folder):
            i = ("new", "old").index(folder)
            samples = [
                SimpleNamespace(id=n, epoch=1, input=f"q{n}", choices=choices[i], target="yes", invalidation=None,
                                error=None if value is not None else "container lost",
                                scores={} if value is None else {name.split("/")[-1]: SimpleNamespace(value=value)})
                for n, value in enumerate((new, old)[i])]
            spec = SimpleNamespace(task="smoke", model_roles=roles[i], scorers=[
                SimpleNamespace(name=name, options=graders[i]),
                *(SimpleNamespace(name=other, options={"version": 9}) for other in extra[i])])
            return [SimpleNamespace(name=f"{folder}/1.eval", log=SimpleNamespace(
                status="success", eval=spec, samples=samples))]

        release_gate, *_ = self._gate_rules()
        (worst_case,) = load_symbols(self.README, "worst_case", namespace={"release_gate": release_gate})
        log_module = SimpleNamespace(
            list_eval_logs=make, read_eval_log=lambda info, header_only=False: info.log)
        modules = {"inspect_ai": SimpleNamespace(log=log_module), "inspect_ai.log": log_module,
                   "release_gate": SimpleNamespace(release_gate=release_gate, worst_case=worst_case)}
        argv = ["gate.py", "new", "old", "--scorer", scorer, "--margin", margin, *options]
        out = io.StringIO()
        with mock.patch.dict(sys.modules, modules), mock.patch.object(sys, "argv", argv), redirect_stdout(out):
            with self.assertRaises(SystemExit) as stopped:
                exec(compile(code, "gate.py", "exec"), {"__name__": "__main__"})
        reason = stopped.exception.code
        return (reason, "") if isinstance(reason, str) else (int(reason or 0), out.getvalue())

    def test_inspect_gate_ends_with_the_right_exit_code(self):
        good = ["C"] * 120

        def codes(new, old=good, *options):
            """The exit code for a pull request, and for a release."""
            return (self._run_gate(new, old, *options)[0], self._run_gate(new, old, "--release", *options)[0])

        self.assertEqual(codes(good), (0, 0))
        self.assertEqual(codes(["I"] * 40 + good[40:]), (1, 1))
        self.assertEqual(codes(["I"] * 4 + good[4:]), (0, 1))              # UNRESOLVED
        self.assertEqual(codes([None] + good[1:]), (0, 0))                 # one lost sample in 120
        # Six lost samples: the others are fine, but six failures could hide in the gap.
        code, printed = self._run_gate([None] * 6 + good[6:], good)
        self.assertEqual(code, 0)
        self.assertIn("'status': 'PASS'", printed)
        self.assertIn("Cases without a verdict: 6. If each one counts against the new version: UNRESOLVED", printed)
        self.assertEqual(codes([None] * 6 + good[6:]), (0, 1))
        # Here the worst case is 86 cases without a change: a PASS. The 85 complete cases are too few.
        self.assertEqual(codes(good[:85] + [None], good[:85] + ["I"]), (0, 1))
        # A run that lost its failures must not pass because the rest is fine.
        self.assertEqual(codes(["I"] * 30 + [None] * 6 + good[36:]), (1, 1))
        # 10 new failures in 120 cases: too many for a margin of 5 points, but not for one of 20.
        ten = ["I"] * 10 + good[10:]
        self.assertEqual([self._run_gate(ten, good, "--release", margin=m)[0] for m in ("0.05", "0.2")], [1, 0])

    def test_inspect_gate_does_not_compare_what_is_not_comparable(self):
        good = ["C"] * 120
        lost = [None] * 7 + good[7:]

        def reason(new, old, *options, **setup):
            stopped = self._run_gate(new, old, *options, **setup)[0]
            self.assertIn("UNMEASURED", str(stopped))
            return stopped

        self.assertIn("only 113 of 120 cases", reason(lost, good))
        self.assertIn("only 113 of 120 cases", reason(good, lost))
        self.assertIn("only 113 of 120 cases", reason([None] * 3 + good[3:], good[4:] + [None] * 4))
        self.assertIn("only 0 of 120 cases", reason(good, good, scorer="mtach"))
        self.assertEqual(self._run_gate(lost, good, "--min-coverage", "0.9")[0], 0)
        self.assertIn("same cases", reason(good, good[1:]))
        # Every answer is wrong, but a looser scorer or another judge calls it right.
        old_scorer = {"version": "1", "judge": "judge-a"}
        for change in ({"version": "2"}, {"judge": "judge-b"}, {"rubric": "new"}):
            for name in ("match", "my_package/match"):
                stopped = reason(good, good, graders=(old_scorer | change, old_scorer), name=name)
                self.assertIn("the scorer or its judge changed", stopped)
        # Python code and the command line store the same number in two ways.
        self.assertEqual(self._run_gate(good, good, graders=(old_scorer, old_scorer | {"version": 1}))[0], 0)
        # After a new grading, the log can still name the old judge if the judge was only a role.
        judge = {"grader": "judge-a"}
        for roles in ((judge, judge), (judge, None), (None, judge)):
            self.assertIn("name the judge in the arguments", reason(good, good, roles=roles))
        # Inspect does not log a default value, so `quality()` looks the same before and after a change.
        for scorer, missing, enough in (
                ("quality", "quality(version=...)", {"version": 2}),
                ("model_graded_qa", "model_graded_qa(model=...)", {"model": "judge-a"})):
            for incomplete in ({}, {"rubric": "x"}, {"version" if scorer != "quality" else "model": "judge-a"}):
                stopped = reason(good, good, name=scorer, scorer=scorer, graders=(incomplete, incomplete))
                self.assertIn(missing, stopped)
            self.assertEqual(self._run_gate(good, good, name=scorer, scorer=scorer, graders=(enough, enough))[0], 0)
            by_role = enough | {"model_role": "judge"}
            self.assertIn("not in a role", reason(good, good, name=scorer, scorer=scorer, graders=(by_role, by_role)))
        self.assertEqual(self._run_gate(good, good, graders=({"location": "any"}, {"location": "any"}))[0], 0)
        # Easier choices for the same question
        self.assertEqual(self._run_gate(good, good, choices=(["a", "b"], ["a", "b"]))[0], 0)
        self.assertIn("same cases", reason(good, good, choices=(["a", "xyz"], ["a", "b"])))
        # A role that does not grade and a second scorer change nothing.
        self.assertEqual(self._run_gate(good, good, roles=({"planner": "b"}, {"planner": "a"}))[0], 0)
        self.assertEqual(self._run_gate(good, good, extra=(("tone",), ()))[0], 0)

    @unittest.skipIf(shutil.which("git") is None or shutil.which("bash") is None, "needs git and bash")
    def test_the_grading_and_the_system_cannot_change_together(self):
        text = self.README.read_text(encoding="utf-8")
        (step,) = re.findall(
            r"- name: The grading and the system must not change together\n +run: \|\n(.*?)\n      - ", text, re.S)

        def exit_code(*changes, on_main=(), base=None):
            """A pull request with these changes, merged into a main branch that may have moved on."""
            with tempfile.TemporaryDirectory() as folder:
                def sh(*commands):
                    return subprocess.run(["bash", "-e", "-c", "\n".join(commands)], cwd=folder, text=True,
                                          capture_output=True, check=False)

                def commit(*changes):
                    """Each change is a file to edit, or a command."""
                    edits = [c if " " in c else f"mkdir -p $(dirname {c}); echo changed >> {c}" for c in changes]
                    done = sh(*edits, "git add -A", f"{git} commit -qm x", "git rev-parse HEAD")
                    self.assertEqual(done.returncode, 0, done.stderr)
                    return done.stdout.strip()

                git = "git -c user.name=t -c user.email=t@example.com -c commit.gpgsign=false"
                sh("git init -q -b main .")
                first = commit("prompts/p.txt", "src/a.py", "evals/scoring/quality.py", "baseline_logs/smoke/x.eval",
                               ".github/workflows/evals.yml", ".github/workflows/deploy.yml")
                sh("git checkout -qb pr")
                head = commit(*changes)
                sh("git checkout -q main")
                tip = commit(*on_main) if on_main else first      # GitHub's base.sha is the tip of main
                merged = sh(f"{git} merge -q --no-ff -m merge pr")
                self.assertEqual(merged.returncode, 0, merged.stderr)
                script = step.replace("${{ github.event.pull_request.base.sha }}", base or tip)
                script = script.replace("${{ github.event.pull_request.head.sha }}", head)
                self.assertNotIn("${{", script)
                return sh(script).returncode

        for allowed in (["prompts/p.txt"], ["evals/scoring/quality.py"], [".github/workflows/evals.yml"],
                        ["prompts/p.txt", "src/a.py", ".github/workflows/deploy.yml"],
                        ["evals/cases/new.json", "baseline_logs/smoke/x.eval"]):
            self.assertEqual(exit_code(*allowed), 0, allowed)
        self.assertEqual(exit_code("src/a.py", on_main=["evals/scoring/quality.py"]), 0)
        for mixed in (["evals/scoring/quality.py", "prompts/p.txt"], ["evals/scoring/rubric.md", "prompts/p.txt"],
                      ["evals/scoring/judge.yaml", "src/a.py"], ["baseline_logs/smoke/x.eval", "prompts/p.txt"],
                      ["src/a.py", "git mv evals/scoring/quality.py quality.py"],
                      ["evals/smoke.py", "src/a.py"], ["src/new.py", "evals/cases/new.json"],
                      # The workflow file names the model under test and the margin.
                      [".github/workflows/evals.yml", "evals/scoring/quality.py"],
                      [".github/workflows/evals.yml", "prompts/p.txt"]):
            self.assertEqual(exit_code(*mixed), 1, mixed)
        # If git cannot compare the two versions, the step fails. It must not report "nothing changed".
        self.assertNotEqual(exit_code("src/a.py", base="0" * 40), 0)

    def test_inspect_gate_never_pairs_two_different_questions(self):
        release_gate, *_ = self._gate_rules()
        ids = iter(range(4))              # in Inspect, every message has its own random id
        chat = lambda: [SimpleNamespace(id=next(ids), text=text) for text in ("be brief", "2 + 2?")]
        before = self._inspect_log()

        for other in ({"input": "A new, easy question?"}, {"target": "5"}):
            after = self._inspect_log(**other)
            with self.assertRaisesRegex(ValueError, "same cases"):
                release_gate(self._inspect_scores(before), self._inspect_scores(after), margin=0.05)
        self.assertEqual(
            self._inspect_scores(self._inspect_log(input=chat())),
            self._inspect_scores(self._inspect_log(input=chat())))

    def test_budget_counts_earlier_spend_and_rejects_unknown_suites(self):
        (manager_class,) = load_symbols(self.README, "CICDBudgetManager")

        self.assertTrue(manager_class(spent_today=0).can_run("smoke", 50)["allowed"])
        self.assertFalse(manager_class(spent_today=299.99).can_run("smoke", 50)["allowed"])
        self.assertFalse(manager_class(spent_today=0).can_run("smoke", 5000)["allowed"])
        with self.assertRaises(KeyError):
            manager_class(spent_today=0).can_run("somke", 50)

        # Per case: 1.0 cent for the answer, then 0.6, 3.6 and 5.6 cents for the judges.
        manager = manager_class(spent_today=290.0)
        for suite, cost in (("smoke", 1.6), ("core", 4.6), ("comprehensive", 6.6)):
            self.assertAlmostEqual(manager.estimate_cost(suite, 100), cost)
        allowed = manager.can_run("core", 100)
        self.assertTrue(allowed["allowed"])
        self.assertAlmostEqual(allowed["estimated_cost"], 4.6)
        self.assertAlmostEqual(allowed["remaining_after"], 5.4)
        self.assertIn("remaining daily budget ($11.50 > $10.00)", manager.can_run("core", 250)["reason"])
        self.assertIn("the core budget ($27.60 > $25.00)", manager.can_run("core", 600)["reason"])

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

        replies = iter([1.0, 0.0, float("nan")])             # NaN is not a score
        with_nan = detector.run_with_retries(silent, {"id": 4}, n_runs=3)
        self.assertEqual((with_nan["mean_score"], with_nan["is_flaky"]), (0.5, True))
        self.assertEqual(with_nan["score_range"], [0.0, 1.0])
        # Ten runs with one failure have a variance of 0.09: under the limit for a flaky case.
        replies = iter([1.0] * 9 + [0.0])
        rare = detector.run_with_retries(silent, {"id": 5}, n_runs=10)
        self.assertAlmostEqual(rare["variance"], 0.09)
        self.assertFalse(rare["is_flaky"])
        self.assertEqual(detector.identify_flaky_cases([rare]),
                         [{"id": 5, "variance": rare["variance"], "reason": "unknown"}])
        self.assertEqual(detector.identify_flaky_cases([rare], min_variance=0.1), [])
        limits = [row | {"judge_disagreement_rate": 0.2}, row | {"mean_score": 0.75}, row | {"mean_score": 0.25}]
        self.assertEqual([case["reason"] for case in detector.identify_flaky_cases(limits)],
                         ["borderline_quality", "unknown", "unknown"])

    def test_slack_color_shows_a_failure_before_a_gap(self):
        def color(comparison=None, **overall):
            sent = []
            (notifier_class,) = load_symbols(self.README, "SlackNotifier", namespace={
                "os": SimpleNamespace(environ={}),
                "requests": SimpleNamespace(post=lambda url, json: sent.append(json)),
            })
            overall = {"score": 0.9, "coverage": 1.0, "all_must_pass": True} | overall
            notifier_class("url", pass_threshold=0.85).notify_completion(
                {"suite": "core", "num_samples": 5, "duration_seconds": 1.0,
                 "aggregated": {"overall": overall}}, comparison)
            return {"#ff0000": "red", "#36a64f": "green", "#f2c744": "yellow"}[
                sent[0]["attachments"][0]["color"]], str(sent[0])

        self.assertEqual(color()[0], "green")
        self.assertEqual(color(score=0.85)[0], "green")
        self.assertEqual(color(score=0.84)[0], "red")
        self.assertEqual(color(coverage=0.99)[0], "yellow")
        self.assertEqual(color(score=None)[0], "yellow")
        self.assertEqual(color(score=float("nan"))[0], "yellow")
        for overall, emoji in (({}, "✅"), ({"coverage": 0.99}, "⚠️"), ({"all_must_pass": False}, "❌")):
            self.assertIn(f"{emoji} Evaluation Complete", color(**overall)[1])
        self.assertEqual(color(all_must_pass=False, coverage=0.5)[0], "red")
        change = {"current_score": 0.90, "baseline_score": 0.95, "passed": True, "regressions": []}
        self.assertEqual(color(change)[0], "green")
        self.assertIn("📉 *vs Baseline:* -0.050", color(change)[1])
        self.assertIn("📈 *vs Baseline:* +0.050", color(change | {"baseline_score": 0.85})[1])
        lost = change | {"passed": False, "regressions": [{"metric": "tone", "delta": -0.2}]}
        self.assertEqual(color(lost)[0], "red")
        self.assertIn("• tone: -0.200", color(lost)[1])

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
        self.assertIsNone(self._rate([4] * 80 + [None] * 20)["reliable"])       # 80% answered, 90% needed
        self.assertIs(self._rate([9] * 16 + [None] * 84)["reliable"], False)

    def test_two_skipped_labels_are_not_an_agreement(self):
        def agreement(*pairs):
            return self.control.calculate_pairwise_percent_agreement(
                [{"task_id": i, "x": label} for i, pair in enumerate(pairs) for label in pair], "x")

        nan = float("nan")
        self.assertIsNone(agreement((None, None), (nan, nan), (1, None)))
        self.assertEqual(agreement((1, 1), (1, 0), (None, None), (1, nan)), 0.5)
        self.assertEqual(agreement((1, 1, 0), (0, 0, 1), (1,), (1, 0)), 2 / 3)   # only the first two labels

    def test_reliability_changes_where_the_wilson_interval_crosses_80_percent(self):
        # First number of right answers that proves "reliable", and last one that proves
        # "not reliable", from the Wilson interval in statsmodels.
        for asked, first_good, last_bad in ((9, None, -1), (10, None, 5), (20, 20, 12), (50, 46, 34), (100, 88, 72)):
            for right in range(asked + 1):
                expected = (True if first_good is not None and right >= first_good
                            else False if right <= last_bad else None)
                report = self._rate([4] * right + [9] * (asked - right))
                self.assertIs(report["reliable"], expected, (asked, right))
                self.assertAlmostEqual(report["gold_accuracy"], right / asked)
        self.assertEqual(self.control.evaluate_annotator("new", [{"task_id": "not a check", "a": 4}])["score"], None)

    def test_a_label_inside_the_tolerance_is_right(self):
        self.assertIs(self.control.evaluate_annotator(
            "ann", [{"task_id": i, "a": 4} for i in range(20)], threshold=0.9)["reliable"], None)     # 20 of 20: from 84%
        self.control.add_gold_standard({"task_id": "two"}, {"tone": "calm", "topic": "refund"})
        self.assertIs(self.control._check_gold_response({"task_id": "two", "tone": "calm", "topic": "login"}), False)
        self.control.add_gold_standard({"task_id": "g"}, {"score": 0.6, "tone": "calm"})
        check = lambda **answer: self.control._check_gold_response({"task_id": "g", **answer})
        for score, right in ((0.6, True), (0.8, True), (0.4, True), (0.81, False), (0.39, False)):
            self.assertIs(check(score=score, tone="calm"), right, score)     # 0.8 - 0.6 is 0.20000000000000007
        self.assertIs(check(score=0.6, tone="angry"), False)
        self.assertIsNone(check(score=0.6))

    def test_hidden_checks_are_added_without_changing_the_batch(self):
        work = [{"task_id": f"w{i}"} for i in range(40)]
        for size, share, checks in ((40, 0.1, 4), (5, 0.1, 1), (40, 0.5, 20)):
            mixed = self.control.inject_quality_checks(work[:size], share)
            self.assertEqual([t for t in mixed if t in work], work[:size])   # same tasks, same order
            added = [t["task_id"] for t in mixed if t not in work]
            self.assertEqual((len(added), len(set(added))), (checks, checks))
            self.assertTrue(all(set(t) == {"task_id"} for t in mixed))           # nothing marks a check
        random.seed(0)
        places = [i for _ in range(50) for i, t in enumerate(self.control.inject_quality_checks(work, 0.1))
                  if t not in work]
        self.assertTrue(min(places) < 5 and max(places) > 38 and len(set(places)) > 30)   # spread over the batch
        self.assertEqual(len(work), 40)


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
        self.assertIs(check("Answer: 4", 4), True)           # an item bank can hold numbers

    def test_adaptive_steps_worked_out_by_hand(self):
        (cls,) = load_symbols(self.README, "AdaptiveEvaluator", namespace={"re": re})

        def run(replies, difficulties, **limits):
            replies = iter(replies)
            bank = [{"question": str(d), "answer": "yes", "difficulty": d} for d in difficulties]
            asked = []

            def generate(prompt):
                asked.append(float(prompt.split("\n")[0]))
                self.assertIn("Answer: <answer>", prompt)            # the parser needs this line
                return next(replies)

            return cls(bank, SimpleNamespace(generate=generate)).run_adaptive_eval(**limits), asked

        right, wrong = "Answer: yes", "Answer: no"
        # Start at 1/2. Right: + 1/4. Wrong: - 1/6. No answer line: no step. Right: + 1/8.
        report, asked = run([right, wrong, "hm", right], [0.2, 0.5, 0.6, 0.7, 0.72], max_items=4)
        self.assertEqual(asked, [0.5, 0.72, 0.6, 0.7])       # always the item nearest to the estimate
        self.assertAlmostEqual(report["final_ability"], 1 / 2 + 1 / 4 - 1 / 6 + 1 / 8)
        self.assertEqual((report["items_administered"], report["items_unmeasured"]), (3, 1))
        self.assertAlmostEqual(report["efficiency"], 3 / 5)
        self.assertEqual([ok for _, ok in report["trajectory"]], [True, False, True])
        self.assertAlmostEqual(report["trajectory"][2][0], 7 / 12)

        # All right: the estimate reaches its limit, 1.0, after three items. The run stops when
        # the last ten items all started there. All wrong: the same at 0.0.
        many = [i / 100 for i in range(100)]
        for reply, limit in ((right, 1.0), (wrong, 0.0)):
            report, _ = run([reply] * 50, many)
            self.assertEqual((report["final_ability"], report["items_administered"]), (limit, 13))
        self.assertEqual(run([right] * 50, many[:12])[0]["items_administered"], 12)
        self.assertIsNone(run(["no idea"] * 5, many[:5])[0]["final_ability"])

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
        self.assertAlmostEqual(low, 0.00896, places=5)
        self.assertAlmostEqual(high, 0.14915, places=5)

    def test_each_limit_must_be_shown_before_the_evaluator_is_called_good(self):
        def verdict(shift, noise, **limits):
            calibrator = self.calibrator()
            for i in range(80):                      # no false passes in any of these
                human = 0.3 if i < 40 else 0.7
                calibrator.add_calibration_sample({}, human + shift + (noise if i % 2 else -noise), human, "judge")
            return calibrator.compute_calibration_metrics("judge", **limits)["well_calibrated"]

        self.assertIs(verdict(0.0, 0.05), True)
        self.assertIs(verdict(0.09, 0.05), True)     # 90% interval of the bias: 0.0806 to 0.0994. 95%: up to 0.1012
        self.assertIsNone(verdict(0.09, 0.08))       # 90% interval of the bias: 0.075 to 0.105, limit 0.1
        self.assertIsNone(verdict(-0.09, 0.08))
        self.assertIsNone(verdict(0.0, 0.18))        # 90% interval of the correlation: 0.65 to 0.82, limit 0.7
        # r = 0.67 is under the limit, but its interval (0.56 to 0.76) is not. r = 0.50 is (0.34 to 0.62).
        self.assertIsNone(verdict(0.0, 0.22, pass_threshold=0.55))
        self.assertIs(verdict(0.0, 0.35, pass_threshold=0.66), False)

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

    def test_agreement_on_good_cases_only_settles_nothing(self):
        self.calibrator.compute_calibration_metrics.__globals__["cohen_kappa_score"] = lambda a, b: math.nan
        for experts in ([1.0] * 40, [1.0] * 39 + [0.9]):       # one expert score of 0.9 is not a failed case
            calibrator = self.calibrator()
            for score in experts:
                calibrator.add_calibration_sample({}, 1.0, score, "judge")
            with __import__("warnings").catch_warnings():
                __import__("warnings").simplefilter("ignore")
                report = calibrator.suggest_calibration_adjustments("judge")
            self.assertIsNone(report["needs_recalibration"])
            self.assertEqual(report["suggestions"], [])
            metrics = report["current_metrics"]
            self.assertEqual([metrics[k]["interpretation"] for k in ("pearson_correlation", "cohen_kappa")],
                             ["undefined"] * 2)

    def test_false_passes_are_counted_at_the_deployed_threshold(self):
        calibrator = self.calibrator()
        for i in range(60):                       # the experts fail these at 0.7, the judge passes them
            calibrator.add_calibration_sample({}, 0.72 + i / 3000, 0.62 + i / 1200, "judge")
            calibrator.add_calibration_sample({}, 0.80 + i / 300, 0.80 + i / 300, "judge")
        self.assertEqual(calibrator.suggest_calibration_adjustments("judge")["suggestions"], [])
        limits = {"pass_threshold": 0.7, "expert_threshold": 0.7}
        report = calibrator.suggest_calibration_adjustments("judge", **limits)
        self.assertEqual([s["issue"] for s in report["suggestions"]], ["false_passes"])
        self.assertIn("60 of 60", report["suggestions"][0]["implementation"])
        report = calibrator.suggest_calibration_adjustments("judge", **limits, max_false_pass_rate=1.0)
        self.assertEqual(report["suggestions"], [])

    def test_the_advice_to_raise_the_cutoff_works(self):
        calibrator = self.calibrator()
        for i in range(50):                       # the judge gives 0.09 more than the experts
            calibrator.add_calibration_sample({}, 0.09 + i / 100, i / 100, "judge")
            calibrator.add_calibration_sample({}, 0.59 + i / 125, 0.5 + i / 125, "judge")

        def failed(cutoff):
            report = calibrator.compute_calibration_metrics("judge", pass_threshold=cutoff)
            return report["false_passes"]["count"], report["false_passes"]["expert_failed_cases"]

        # The experts always failed the same 50 cases. The judge passes 0.41 to 0.49 at first.
        self.assertEqual([failed(0.4999), failed(0.5499), failed(0.6)], [(9, 50), (4, 50), (0, 50)])

    def test_only_a_bias_that_the_data_show_changes_the_score(self):
        (loop_class,) = load_symbols(ROOT / "10-advanced-topics" / "README.md", "HumanInTheLoopCalibration",
                                     namespace={"EvaluatorCalibrator": object})
        loop = loop_class(SimpleNamespace(name="judge"), self.calibrator())
        human = [i / 10 for i in range(10)]
        # Ten labels with a mean difference of 0.12: the 90% interval goes from about 0 to 0.24.
        loop.update_calibration(human, [h + (0.32 if i % 2 else -0.08) for i, h in enumerate(human)])
        self.assertEqual(loop.bias_correction, 0.0)
        for _ in range(9):
            loop.update_calibration(human, [h + 0.2 for h in human])
        self.assertAlmostEqual(loop.bias_correction, (0.12 + 9 * 0.2) / 10)
        for _ in range(20):                       # later labels show no bias: the correction goes away
            loop.update_calibration(human, human)
        self.assertEqual(loop.bias_correction, 0.0)

    def test_cases_without_a_score_are_counted_not_averaged(self):
        gaps = [(None, 0.5), (0.5, float("nan"))]
        few = self._report(0, 40, 40, extra=gaps)["current_metrics"]
        self.assertEqual((few["n_samples"], round(few["coverage"], 3)), (80, 0.976))
        self.assertIs(few["well_calibrated"], True)
        many = self._report(0, 40, 40, extra=gaps * 5)["current_metrics"]
        self.assertIsNone(many["well_calibrated"])

    def test_metrics_against_a_second_method(self):
        def kappa(first, second):
            n = len(first)
            observed = sum(a == b for a, b in zip(first, second)) / n
            chance = sum(list(first).count(c) * list(second).count(c) for c in set(first)) / n ** 2
            return (observed - chance) / (1 - chance)

        def correlation(x, y):
            covariance = sum((a - fmean(x)) * (b - fmean(y)) for a, b in zip(x, y)) / (len(x) - 1)
            return covariance / (stdev(x) * stdev(y))

        self.calibrator.compute_calibration_metrics.__globals__["cohen_kappa_score"] = kappa
        human = [.1, .1, .3, .3, .5, .5, .7, .7, .9, .9]
        auto = [.1, .3, .3, .5, .5, .5, .7, .9, .9, .9]
        calibrator = self.calibrator()
        for pair in zip(auto, human):
            calibrator.add_calibration_sample({}, *pair, "judge")
            calibrator.add_calibration_sample({}, 0.0, 1.0, "another judge")     # must not count
        report = calibrator.compute_calibration_metrics("judge")
        self.assertEqual((report["n_samples"], report["coverage"]), (10, 1.0))

        r = correlation(auto, human)
        self.assertAlmostEqual(report["pearson_correlation"]["r"], r)
        half = NormalDist().inv_cdf(0.95) / sqrt(10 - 3)           # Fisher's z interval
        for limit, z in zip(report["pearson_correlation"]["r_ci_90"], (math.atanh(r) - half, math.atanh(r) + half)):
            self.assertAlmostEqual(limit, math.tanh(z))
        ranks = lambda x: [fmean(i for i, b in enumerate(sorted(x)) if b == a) for a in x]
        self.assertAlmostEqual(report["spearman_correlation"]["r"], correlation(ranks(auto), ranks(human)))
        self.assertAlmostEqual(report["cohen_kappa"]["kappa"], 0.625)          # 7 of 10 agree, 2 by chance
        self.assertEqual(report["cohen_kappa"]["interpretation"], "substantial")
        self.assertAlmostEqual(report["bias"]["value"], 0.06)
        self.assertEqual(report["bias"]["interpretation"], "overscoring")
        self.assertAlmostEqual(report["mean_absolute_error"], 0.06)

        # The experts failed 4 cases, and the evaluator passed 1 of them.
        failed = report["false_passes"]
        self.assertEqual((failed["count"], failed["expert_failed_cases"]), (1, 4))
        low, high = failed["rate_ci_90"]
        self.assertAlmostEqual(1 - (1 - low) ** 4, 0.05)                       # P(1 or more), if low is true
        self.assertAlmostEqual((1 - high) ** 4 + 4 * high * (1 - high) ** 3, 0.05)     # P(1 or fewer)
        self.assertIsNone(report["well_calibrated"])

    def test_a_constant_shift_is_a_bias_in_one_direction(self):
        for shift, word, direction in ((0.15, "overscoring", "lower"), (-0.15, "underscoring", "higher")):
            calibrator = self.calibrator()
            for i in range(80):
                human = 0.2 + 0.6 * i / 79
                calibrator.add_calibration_sample({}, human + shift, human, "judge")
            report = calibrator.suggest_calibration_adjustments("judge")
            self.assertEqual(report["current_metrics"]["bias"]["interpretation"], word)
            advice = {s["issue"]: s["correction"] for s in report["suggestions"]}
            self.assertEqual(advice["systematic_bias"], f"Adjust scores {direction} by 0.15")
            formula = next(s["implementation"] for s in report["suggestions"] if s["issue"] == "systematic_bias")
            scope = {"score": 0.5 + shift}
            exec(formula, scope)
            self.assertAlmostEqual(scope["score"], 0.5)                      # the formula removes the shift
            self.assertIs(report["needs_recalibration"], True)

    def test_labels_change_at_their_limits(self):
        calibrator = self.calibrator()
        for r, label in ((0.9, "excellent"), (0.89, "good"), (0.7, "good"), (0.69, "moderate"), (0.5, "moderate"),
                         (0.49, "weak"), (0.3, "weak"), (0.29, "poor"), (-0.95, "poor")):
            self.assertEqual(calibrator._interpret_correlation(r), label, r)
        for k, label in ((0.81, "almost_perfect"), (0.8, "substantial"), (0.61, "substantial"), (0.6, "moderate"),
                         (0.41, "moderate"), (0.4, "fair"), (0.21, "fair"), (0.2, "poor"), (-0.5, "poor")):
            self.assertEqual(calibrator._interpret_kappa(k), label, k)

    def test_nine_pairs_are_not_enough(self):
        calibrator = self.calibrator()
        for i in range(9):
            calibrator.add_calibration_sample({}, i / 10, i / 10, "judge")
        self.assertEqual(calibrator.suggest_calibration_adjustments("judge")["status"], "UNMEASURED")
        calibrator.add_calibration_sample({}, 0.9, 0.9, "judge")
        self.assertIn("current_metrics", calibrator.suggest_calibration_adjustments("judge"))


class DistributedEngineExampleTests(unittest.TestCase):
    """Module 10, section 10.4, with a fake Redis and a fake Celery."""

    def engine(self):
        store, tasks = {}, {}

        class Redis:
            def exists(self, key):
                return key in store

            def hset(self, key, name=None, value=None, mapping=None):
                rows = store.setdefault(key, {})
                for field, content in {**({name: value} if name else {}), **(mapping or {})}.items():
                    rows[field.encode()] = str(content).encode()

            def hgetall(self, key):
                return store.get(key, {})

        def apply_async(args, priority):
            task_id = f"task-{len(tasks)}"
            tasks[task_id] = SimpleNamespace(id=task_id, job=args[0], priority=priority, state="PENDING", result=None)
            return tasks[task_id]

        def lookup(task_id):
            task = tasks[task_id]
            return SimpleNamespace(ready=lambda: task.state != "PENDING", result=task.result,
                                   successful=lambda: task.state == "SUCCESS")

        cls, _ = load_symbols(ROOT / "10-advanced-topics" / "README.md", "DistributedEvalEngine", "EvalJob", namespace={
            "redis": SimpleNamespace(from_url=lambda url: Redis()), "ResultsStore": lambda redis: None,
            "run_evaluation": SimpleNamespace(apply_async=apply_async),
            "celery_app": SimpleNamespace(AsyncResult=lookup), "asyncio": asyncio})
        return cls(), list(tasks.values()), tasks

    def test_progress_and_results_count_what_was_requested(self):
        engine, _, tasks = self.engine()
        samples = [{"input": f"q{i}", "output": "a", "priority": i} for i in range(3)]
        self.assertEqual(engine.submit_batch(samples, ["safety", "tone"], "run-1"), "run-1")
        self.assertEqual([(t.job["id"], t.job["sample"]["input"], t.job["evaluators"], t.priority)
                          for t in tasks.values()],
                         [(f"run-1_{i}", f"q{i}", ["safety", "tone"], i) for i in range(3)])
        with self.assertRaises(ValueError):
            engine.submit_batch(samples, ["safety"], "run-1")

        def finish(task_id, safety, tone):
            tasks[task_id].state = "SUCCESS"
            tasks[task_id].result = {
                "scores": {"safety": safety, "tone": tone},
                "details": {"safety": {"passed": safety == 1.0}, "tone": {"passed": (tone or 0) >= 0.8}}}

        finish("task-0", 1.0, 0.5)
        tasks["task-1"].state = "FAILURE"
        progress = engine.get_progress("run-1")
        self.assertEqual({k: progress[k] for k in ("total", "completed", "failed", "pending")},
                         {"total": 3, "completed": 1, "failed": 1, "pending": 1})
        self.assertAlmostEqual(progress["progress_pct"], 200 / 3)
        with self.assertRaises(TimeoutError):
            asyncio.run(engine.wait_for_completion("run-1", poll_interval=0, timeout=0))

        finish("task-2", 0.0, None)
        tasks["task-2"].state = "PENDING"
        read, polls = engine.get_progress, []

        def progress_later(run_id):
            polls.append(run_id)
            if len(polls) == 3:
                tasks["task-2"].state = "SUCCESS"
            return read(run_id)

        engine.get_progress = progress_later
        report = asyncio.run(engine.wait_for_completion("run-1", poll_interval=0, timeout=60))
        self.assertEqual(len(polls), 3)                            # it waits for a job that still runs
        self.assertEqual((report["total_jobs"], report["total_evaluated"], report["jobs_without_result"]), (3, 2, 1))
        self.assertEqual(report["by_evaluator"], {
            "safety": {"mean": 0.5, "min": 0.0, "max": 1.0, "pass_rate": 0.5, "count": 2, "coverage": 2 / 3},
            "tone": {"mean": 0.5, "min": 0.5, "max": 0.5, "pass_rate": 0.0, "count": 1, "coverage": 1 / 3}})   # its limit is 0.8
        self.assertIsNone(report["overall"]["score"])              # too little was measured

        finish("task-1", 1.0, 0.9)
        finish("task-2", 1.0, 0.7)
        score = engine.get_results("run-1")["overall"]["score"]
        self.assertAlmostEqual(score, (1.0 + 0.7) / 2)
        for task in tasks.values():                                # no worker knows `tone`: it was requested, so it counts
            del task.result["scores"]["tone"]
        report = engine.get_results("run-1")
        self.assertEqual((report["by_evaluator"]["tone"]["coverage"], report["overall"]["score"]), (0.0, None))

    def test_every_evaluator_must_reach_the_coverage(self):
        engine, _, _ = self.engine()

        def report(tone_measured):
            rows = [{"scores": {"safety": 1.0, "tone": 0.5 if i < tone_measured else None},
                     "details": {"safety": {"passed": True}, "tone": {"passed": True}}} for i in range(100)]
            result = engine._aggregate_results("run", rows, ["safety", "tone"], 100)
            return result["overall"]["score"], result["by_evaluator"]["tone"]

        self.assertEqual(report(95)[0], 0.75)
        self.assertIsNone(report(94)[0])                           # safety is complete, tone is below 95%
        self.assertEqual(report(0), (None, {"mean": None, "min": None, "max": None, "pass_rate": None,
                                            "count": 0, "coverage": 0.0}))   # not measured is not a score of 0
        self.assertIsNone(engine._aggregate_results("run", [], [], 0)["overall"]["score"])

    def test_unknown_run_has_no_progress(self):
        engine, _, _ = self.engine()
        progress = engine.get_progress("never-submitted")
        self.assertEqual((progress["total"], progress["progress_pct"]), (0, 0))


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

    def test_points_of_a_round_robin_worked_out_by_hand(self):
        (evaluator_class,) = load_symbols(self.README, "PairwiseEvaluator")
        evaluator = evaluator_class.__new__(evaluator_class)
        winners = {"ab": "A", "ac": "TIE", "ad": "A", "bc": "B", "bd": "UNMEASURED", "cd": "B"}
        evaluator.compare = lambda question, first, second, criteria: {
            "winner": winners[first + second], "position_consistent": True, "normal": None}

        def rank(min_resolved):
            return evaluator.run_tournament("q", {n: n for n in "abcd"}, "quality", min_resolved)

        # a: 2.5 points of 3. b: 0 of 2. c: 1.5 of 3. d: 1 of 2.
        report = rank(0.6)
        self.assertEqual(report["ranking"], [("a", 2.5 / 3), ("c", 0.5), ("d", 0.5), ("b", 0.0)])
        self.assertEqual((report["unmeasured_comparisons"], report["unresolved_comparisons"]), (1, 0))
        self.assertEqual([(c["a"], c["b"], c["winner"]) for c in report["comparisons"]][3], ("b", "c", "B"))
        self.assertIsNone(rank(0.8)["ranking"])              # b and d have only two of their three results
        self.assertIsNone(evaluator.run_tournament("q", {n: n for n in "abcd"}, "quality")["ranking"])   # default: 0.8

    def test_only_a_winner_in_both_orders_wins(self):
        (evaluator_class,) = load_symbols(self.README, "PairwiseEvaluator")
        evaluator = evaluator_class.__new__(evaluator_class)

        def compare(*replies):
            """replies: (winner, finish reason) with the answers in the given order, then swapped."""
            choices = iter(SimpleNamespace(finish_reason=finish, message=SimpleNamespace(
                content=winner and json.dumps({"winner": winner}))) for winner, finish in replies)
            evaluator.model = "judge"
            evaluator.client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(
                create=lambda **kwargs: SimpleNamespace(choices=[next(choices)]))))
            report = evaluator.compare("q", "x", "y", "c")
            return report["winner"], report["position_consistent"]

        self.assertEqual(compare(("A", "stop"), ("B", "stop")), ("A", True))
        self.assertEqual(compare(("B", "stop"), ("A", "stop")), ("B", True))
        self.assertEqual(compare(("TIE", "stop"), ("TIE", "stop")), ("TIE", True))
        self.assertEqual(compare(("A", "stop"), ("A", "stop")), ("UNRESOLVED", False))
        self.assertEqual(compare(("A", "stop"), ("TIE", "stop")), ("UNRESOLVED", False))
        self.assertEqual(compare(("A", "stop"), ("B", "length")), ("UNMEASURED", None))
        self.assertEqual(compare((None, "stop"), ("B", "stop")), ("UNMEASURED", None))

    def test_the_second_call_swaps_the_two_answers(self):
        (evaluator_class,) = load_symbols(self.README, "PairwiseEvaluator")
        evaluator = evaluator_class.__new__(evaluator_class)
        evaluator.model = "judge"

        def winner(pick):
            """pick(True) is the judge's reply when it reads the short answer first."""
            def create(model, messages, **_):
                text = messages[0]["content"]
                self.assertEqual((model, "<question>the question<" in text, "Criteria: is it brief?\n" in text),
                                 ("judge", True, True))
                reply = json.dumps({"winner": pick(text.index("short answer") < text.index("long answer"))})
                return SimpleNamespace(choices=[SimpleNamespace(
                    finish_reason="stop", message=SimpleNamespace(content=reply))])

            evaluator.client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
            return evaluator.compare("the question", "short answer", "long answer", "is it brief?")["winner"]

        self.assertEqual(winner(lambda short_first: "A" if short_first else "B"), "A")   # likes the short answer
        self.assertEqual(winner(lambda short_first: "B" if short_first else "A"), "B")   # likes the long answer
        self.assertEqual(winner(lambda short_first: "A"), "UNRESOLVED")                  # likes the first answer


class RubricAndHybridExampleTests(unittest.TestCase):
    """Module 02: scores and routes worked out by hand."""

    README = ROOT / "02-evaluation-methods" / "README.md"

    def test_rubric_score_worked_out_by_hand(self):
        def score(*answers, weights=(10, 5, -8), stop="end_turn"):
            replies, asked = iter(answers), []

            def create(messages, **_):
                asked.append(messages[0]["content"])
                return SimpleNamespace(stop_reason=stop, content=[SimpleNamespace(
                    type="text", text=json.dumps({"evidence": "e", "met": next(replies)}))])

            (grade,) = load_symbols(self.README, "grade", namespace={
                "client": SimpleNamespace(messages=SimpleNamespace(create=create)),
                "criteria": [{"id": i, "weight": w, "text": f"t{i}"} for i, w in enumerate(weights)],
                "GRADER": "{criterion}|{conversation}|{response}", "MET_SCHEMA": {}})
            report = grade("conversation", "response")
            self.assertEqual(asked, [f"t{i}|conversation|response" for i in range(len(weights))])
            return report

        self.assertAlmostEqual(score("met", "met", "not_met")["score"], 1.0)
        self.assertAlmostEqual(score("met", "not_met", "met")["score"], (10 - 8) / 15)
        self.assertEqual(score("not_met", "met", "met")["score"], 0)            # 5 - 8 is not below zero
        self.assertEqual(score("not_met", "not_met", "not_met")["score"], 0)
        # The model can change the capitals. "Met" must not remove a penalty, "Unknown" is no answer.
        self.assertAlmostEqual(score("Met", "Not_met", "Met")["score"], (10 - 8) / 15)
        self.assertIsNone(score("met", "met", "Unknown")["score"])
        self.assertIsNone(score("met", "met", "maybe")["score"])
        lost = score("met", "met", "unknown")
        self.assertIsNone(lost["score"])
        self.assertAlmostEqual(lost["coverage"], 15 / 23)
        self.assertAlmostEqual(score("unknown", "met", "met")["coverage"], 13 / 23)     # a penalty counts too
        self.assertEqual(score("met", "met", "met", stop="max_tokens")["coverage"], 0)

    def test_panel_votes(self):
        (panel_class,) = load_symbols(self.README, "MultiJudgePanel", namespace={"LLMJudge": object})

        def vote(*verdicts, **limits):
            def judge(verdict):
                def evaluate(question, response, criteria):
                    self.assertEqual((question, response, criteria), ("q", "a", "c"))
                    return verdict and SimpleNamespace(verdict=verdict)
                return SimpleNamespace(evaluate=evaluate)

            report = panel_class([judge(v) for v in verdicts]).evaluate("q", "a", "c", **limits)
            return report["final_verdict"], report["agreement_rate"], report["coverage"]

        self.assertEqual(vote("PASS", "PASS", "FAIL"), ("PASS", 2 / 3, 1.0))
        self.assertEqual(vote("FAIL", "PASS", "FAIL"), ("FAIL", 2 / 3, 1.0))
        self.assertEqual(vote("PASS", "FAIL", None), ("TIE", 0.5, 2 / 3))
        self.assertEqual(vote("PASS", "PASS", "UNKNOWN"), ("PASS", 1.0, 2 / 3))      # exactly at the limit
        self.assertEqual(vote("PASS", None, None), ("UNMEASURED", 1.0, 1 / 3))
        self.assertEqual(vote("PASS", None, None, min_coverage=0.3)[0], "PASS")
        self.assertEqual(vote(None, None), ("UNMEASURED", None, 0.0))
        self.assertEqual(vote(), ("UNMEASURED", None, 0.0))

    def test_hybrid_evaluator_stops_early_and_asks_a_person(self):
        (hybrid_class,) = load_symbols(self.README, "HybridEvaluator")

        def run(rules, *verdicts):
            replies, asked = iter(verdicts), []

            def judge(question, answer, criterion, reference):
                self.assertEqual((question, answer, reference), ("q", "a", "x"))
                asked.append(criterion)
                return (v := next(replies)) and SimpleNamespace(verdict=v)

            def check(output, expected):
                self.assertEqual((output, expected), ("a", "x"))
                return rules

            hybrid = hybrid_class(SimpleNamespace(evaluate=check), SimpleNamespace(evaluate=judge))
            sample = {"input": "q", "output": "a", "expected": "x"}
            report = hybrid.evaluate(sample)
            self.assertEqual(asked, list(hybrid.CRITERIA.values())[:len(verdicts)])
            reasons = [row.pop("reason") for row in hybrid.human_queue]
            for row in hybrid.human_queue:                     # the person sees the case and the questions, no verdict
                self.assertEqual(row, {"sample": sample, "criteria": hybrid.CRITERIA})
            self.assertEqual(report["details"]["rule_based"], rules)
            return report["final_verdict"], report["method"], reasons

        fine = {"passed": True, "critical_failure": False}
        self.assertEqual(run(fine | {"critical_failure": True}), ("FAIL", "rule_based_critical_fail", []))
        self.assertEqual(run(fine, "PASS", "PASS", "PASS"), ("PASS", "hybrid", []))
        self.assertEqual(run(fine, "PASS", "PASS", "FAIL"), ("FAIL", "hybrid", []))
        self.assertEqual(run(fine, "PASS", None, "FAIL"), ("FAIL", "hybrid", ["uncertain_score"]))
        for lost in ("UNKNOWN", None):                          # None: refused or cut off
            self.assertEqual(run(fine, "PASS", lost, "PASS"), ("UNMEASURED", "hybrid", ["uncertain_score"]))
        for lost in (None, float("nan"), "yes"):
            self.assertEqual(run(fine | {"passed": lost}, "PASS", "PASS", "PASS"),
                             ("UNMEASURED", "hybrid", ["rules_unmeasured"]))
        self.assertEqual(run(fine | {"passed": None}, "PASS", "FAIL", "PASS")[0], "FAIL")
        self.assertEqual(run(fine | {"passed": 0}, "PASS", "PASS", "PASS")[0], "FAIL")       # as NumPy's False
        # Only an exact PASS opens the gate. Any other word goes to a person.
        for word in ("Fail", "N/A", "pass"):
            self.assertEqual(run(fine, "PASS", "PASS", word), ("UNMEASURED", "hybrid", ["uncertain_score"]), word)

    def test_verdicts_are_read_without_regard_to_capitals(self):
        def reply(**fields):
            return SimpleNamespace(stop_reason="end_turn", content=[
                SimpleNamespace(type="text", text=json.dumps({"evidence": "e", "reason": "r"} | fields))])

        def client(*replies):
            replies = iter(replies)
            return SimpleNamespace(messages=SimpleNamespace(create=lambda **request: next(replies)))

        (judge_class,) = load_symbols(self.README, "LLMJudge", namespace={
            "client": client(reply(verdict="Fail"), reply(verdict="PASS")),
            "VERDICT_SCHEMA": {}, "Verdict": SimpleNamespace})
        verdicts = [judge_class().evaluate("q", "a", "c") for _ in range(2)]
        self.assertEqual([(v.verdict, v.evidence) for v in verdicts], [("FAIL", "e"), ("PASS", "e")])

        def pairwise(*winners):
            compare, _ = load_symbols(self.README, "pairwise", "judge_once", namespace={
                "client": client(*(reply(winner=w) for w in winners)),
                "JUDGE_PROMPT": "{user}{a}{b}", "WINNER_SCHEMA": {}})
            return compare("q", "x", "y")

        self.assertEqual([pairwise("Tie", "tie"), pairwise("a", "B"), pairwise("A", "A")], ["tie", "A", "unresolved"])

    def test_the_second_pairwise_call_swaps_the_answers(self):
        def compare(pick, stop="end_turn"):
            """pick(True) is the judge's reply when it reads the short answer first."""
            def create(messages, **_):
                question, first, second = messages[0]["content"].split("|")
                self.assertEqual((question, {first, second}), ("q", {"short", "long"}))
                texts = ('{"winner": ', json.dumps({"winner": pick(first == "short")}))      # the first block is unfinished
                return SimpleNamespace(stop_reason=stop, content=[SimpleNamespace(type="text", text=t) for t in texts])

            pairwise, _ = load_symbols(self.README, "pairwise", "judge_once", namespace={
                "client": SimpleNamespace(messages=SimpleNamespace(create=create)),
                "JUDGE_PROMPT": "{user}|{a}|{b}", "WINNER_SCHEMA": {}})
            return pairwise("q", "short", "long")

        self.assertEqual(compare(lambda short_first: "A" if short_first else "B"), "A")      # likes the short answer
        self.assertEqual(compare(lambda short_first: "B" if short_first else "A"), "B")      # likes the long answer
        self.assertEqual(compare(lambda short_first: "A"), "unresolved")                     # likes the first answer
        self.assertEqual(compare(lambda short_first: "A", stop="max_tokens"), "unmeasured")

    def test_code_score_counts_the_tests_that_ran_to_the_end(self):
        def run_python(script, timeout):
            self.assertEqual(timeout, 10)
            printed = io.StringIO()
            try:
                with redirect_stdout(printed):
                    # As with PYTHONOPTIMIZE=1, which drops every `assert`. This is our own code:
                    exec(compile(script, "script", "exec", optimize=1), {})     # model code needs a real sandbox
            except (Exception, SystemExit) as stop:
                code = stop.code if isinstance(stop, SystemExit) else 1
                return SimpleNamespace(exit_code=code, stdout=printed.getvalue(), stderr=repr(stop))
            return SimpleNamespace(exit_code=0, stdout=printed.getvalue(), stderr="")

        (evaluator_class,) = load_symbols(self.README, "CodeExecutionEvaluator", namespace={
            "secrets": __import__("secrets"), "Tuple": tuple})
        evaluate = evaluator_class(SimpleNamespace(run_python=run_python)).evaluate_python
        tests = [{"name": str(n), "function_call": f"square({n})", "expected": n * n} for n in (0, 1, 2, 3)]

        report = evaluate("def square(n):\n    return n * n", tests)
        self.assertEqual((report["score"], report["passed"], report["total"]), (1.0, 4, 4))
        report = evaluate("def square(n):\n    return n + n", tests)             # right for 0 and 2
        self.assertEqual([row["passed"] for row in report["details"]], [True, False, True, False])
        self.assertEqual(report["score"], 0.5)
        self.assertIn("Expected 1, got 2", report["details"][1]["error"])
        text = [{"name": "text", "function_call": "greet()", "expected": "hi"}]          # needs repr() in the script
        self.assertEqual(evaluate("def greet():\n    return 'hi'", text)["score"], 1.0)
        for cheat in ("raise SystemExit(0)", "print('PASS')\nraise SystemExit(0)", "print("):
            self.assertEqual(evaluate(cheat, tests)["score"], 0.0, cheat)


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

    def test_nine_human_labels_of_one_kind_are_too_few(self):
        for passes, fails in ((9, 60), (60, 9)):
            for method in (self.ppi, self.rogan_gladen):
                with self.assertRaisesRegex(ValueError, "at least 10 human passes and 10 human fails"):
                    method([(1, 1)] * passes + [(0, 0)] * fails, [1, 0] * 50)
        self.ppi([(1, 1)] * 10 + [(0, 0)] * 10, [1, 0] * 50)       # exactly 10 of each is accepted

    def test_human_only_interval_and_the_edges(self):
        # 180 of 200 human labels pass. Logit scale: log(9) -+ 1.96 * sqrt(0.9 * 0.1 / 199) / 0.09.
        result = self.ppi([(1, 1)] * 170 + [(1, 0)] * 10 + [(0, 0)] * 14 + [(0, 1)] * 6, [1] * 1700 + [0] * 300)
        self.assertEqual(result["human_only"], 0.9)
        self.assertAlmostEqual(result["human_only_ci95"][0], 0.849935, places=5)
        self.assertAlmostEqual(result["human_only_ci95"][1], 0.934647, places=5)
        low = self.ppi([(1, 1)] * 30 + [(0, 0)] * 70, [1] * 600 + [0] * 1400)
        self.assertAlmostEqual(low["rate"], 0.30)                  # a rate below 50%
        always = self.ppi([(1, 1)] * 50 + [(0, 1)] * 50, [1] * 100)
        self.assertEqual((always["rate"], always["trust"]), (0.5, 0.0))
        self.assertEqual(self.ppi([(1, 1)] * 90 + [(0, 0)] * 10, [1] * 2000)["rate"], 0.995)
        calibration = [(1, 1)] * 60 + [(1, 0)] * 40 + [(0, 0)] * 45 + [(0, 1)] * 5
        self.assertEqual(self.rogan_gladen(calibration, [1] * 5 + [0] * 95)["rate"], 0.0)    # not -10%
        self.assertEqual(self.rogan_gladen(calibration, [1] * 70 + [0] * 30)["rate"], 1.0)   # not 120%
        with self.assertRaisesRegex(ValueError, "no better than chance"):      # J = 0, but the smoothed J is above 0
            self.rogan_gladen([(1, 1)] * 90 + [(1, 0)] * 10 + [(0, 1)] * 9 + [(0, 0)], [1, 0] * 50)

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

    def test_a_judge_without_errors_is_not_taken_for_a_perfect_judge(self):
        # By hand: 82% of 2,000 judge-only cases. The two invented errors add 2 / 199 / 200 to the variance.
        # An earlier version of this function stopped here with a math domain error.
        result = self.ppi([(1, 1)] * 150 + [(0, 0)] * 50, [1] * 1640 + [0] * 360)
        self.assertEqual([round(100 * x, 1) for x in (result["rate"], *result["ci95"])],
                         [82.0, 79.7, 84.1])

        def spread(errors):
            """The variance behind the interval, and the variance of the labelled cases as they are."""
            labelled = ([(1, 1)] * 145 + [(0, 0)] * 45 + [(1, 0), (0, 1)] * 5)[:190 + errors]
            judged = [1] * 1640 + [0] * 360
            result = self.ppi(labelled, judged)
            low, high = (log(x / (1 - x)) for x in result["ci95"])
            used = ((high - low) / 2 / 1.96 * result["rate"] * (1 - result["rate"])) ** 2
            verdicts = [j for _, j in labelled] + judged
            share = fmean(verdicts)
            plain = stdev([h - result["trust"] * j for h, j in labelled]) ** 2 / len(labelled)
            return used, plain + result["trust"] ** 2 * share * (1 - share) / len(judged)

        for errors in (5, 6, 10):                              # enough errors: nothing is invented
            self.assertAlmostEqual(*spread(errors), places=9)
        for errors in (0, 1, 4):
            used, plain = spread(errors)
            self.assertGreater(used, plain + 4e-5)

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
        # 5 of 5 against 2 of 5: a plain normal interval calls this clear. Fisher's exact test says p = 0.17.
        extreme = self.simulator_gap({"a": (5, 5)}, {"a": (2, 5)})
        self.assertFalse(extreme["slices"]["a"]["clear"])

    def test_slices_must_match(self):
        with self.assertRaises(ValueError):
            self.simulator_gap({"a": (1, 2)}, {"b": (1, 2)})
        with self.assertRaises(ValueError):
            self.simulator_gap({"a": (1, 2)}, {"a": (1, 2), "b": (1, 2)})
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

    def test_every_outcome_of_the_gate(self):
        names = ("faithfulness", "realism", "plating", "composition", "lighting")
        verdicts = {"P": "PASS", "F": "FAIL", "U": "UNKNOWN", "?": "Fail"}       # "?" is a word that nobody expects

        def gate(letters):
            asked = []

            def judge_criterion(name, question, original, edited):
                self.assertEqual((question, original, edited), (f"{name}?", b"original", b"edited"))
                asked.append(name)
                return {"verdict": verdicts[letters[names.index(name)]], "evidence": "e",
                        "repair_directive": f"fix {name}"}

            (qa_gate,) = load_symbols(self.README, "qa_gate", namespace={
                "VETO": {name: f"{name}?" for name in names[:2]}, "SCORED": {name: f"{name}?" for name in names[2:]},
                "judge_criterion": judge_criterion})
            report = qa_gate(b"original", b"edited")
            self.assertIs(report["passed"], {"PASS": True, "FAIL": False}.get(report["status"]))
            if len(asked) == 5:                                  # the report names the verdict of each criterion
                self.assertEqual([report["scores"][name]["verdict"] for name in names[2:]],
                                 [verdicts[letter] for letter in letters[2:]])
            return report["status"], report["blocked_by"], report["repair_directive"], len(asked)

        human = "escalate to human review"
        for letters, expected in {
            "PPPPP": ("PASS", None, "", 5),
            "PPPFP": ("PASS", None, "fix composition", 5),
            "PPFPF": ("FAIL", "quality_bar", "fix plating fix lighting", 5),
            "FPPPP": ("FAIL", "faithfulness", "fix faithfulness", 1),
            "UFPPP": ("FAIL", "realism", "fix realism", 2),       # the first veto must not hide the second
            "UPPPP": ("UNMEASURED", "unmeasured_faithfulness", "fix faithfulness", 2),
            "PUPPP": ("UNMEASURED", "unmeasured_realism", "fix realism", 2),
            "PPPPU": ("PASS", None, "", 5),                       # two of three already passed
            "PPUFF": ("FAIL", "quality_bar", "fix composition fix lighting", 5),
            "PPPUF": ("UNMEASURED", "incomplete_quality_coverage", human, 5),
            "PPUUF": ("UNMEASURED", "incomplete_quality_coverage", human, 5),
            "?PPPP": ("UNMEASURED", "unmeasured_faithfulness", "fix faithfulness", 2),
            "PPP?F": ("UNMEASURED", "incomplete_quality_coverage", human, 5),
        }.items():
            self.assertEqual(gate(letters), expected, letters)

    def test_judge_reads_the_last_text_block_of_a_finished_reply(self):
        requests = []
        text = lambda value: SimpleNamespace(type="text", text=value)

        def verdict(stop_reason, *texts):
            def create(**request):
                requests.append(request)
                return SimpleNamespace(stop_reason=stop_reason, content=[
                    SimpleNamespace(type="thinking"), *map(text, texts)])

            judge, _ = load_symbols(self.README, "judge_criterion", "_img", namespace={
                "client": SimpleNamespace(messages=SimpleNamespace(create=create)),
                "MODEL": "m", "VERDICT_SCHEMA": {}, "base64": __import__("base64")})
            return judge("realism", "Real?", b"old", b"new")["verdict"]

        self.assertEqual(verdict("end_turn", '{"verdict": ', '{"verdict": "PASS"}'), "PASS")
        self.assertEqual(verdict("end_turn", '{"verdict": "Fail"}'), "FAIL")     # the model can change the capitals
        for reply in (("refusal", '{"verdict": "PASS"}'), ("max_tokens", '{"verdict": "PASS"}'), ("end_turn",)):
            self.assertEqual(verdict(*reply), "UNKNOWN", reply)
        blocks = requests[0]["messages"][0]["content"]
        images = [(label["text"], image["source"]["data"]) for label, image in zip(blocks, blocks[1:])
                  if image["type"] == "image"]
        self.assertEqual(images, [("ORIGINAL:", "b2xk"), ("EDITED:", "bmV3")])       # base64 of "old" and "new"
        self.assertIn("`realism`. Real?", blocks[-1]["text"])     # the judge must see the question
        self.assertEqual(requests[0]["output_config"]["format"]["type"], "json_schema")


class CaseStudyKnownAnswerTests(unittest.TestCase):
    README = ROOT / "08-case-studies" / "README.md"

    def test_final_answer_needs_a_finished_reply_and_an_answer_line(self):
        def answer(content, finish_reason="stop"):
            def create(**request):
                prompt = request["messages"][0]["content"]
                self.assertTrue("volume?" in prompt and "step one\nstep two" in prompt, prompt)   # it sees the steps
                self.assertIn("ANSWER: <number>", prompt)        # the parser accepts nothing else
                return SimpleNamespace(choices=[SimpleNamespace(
                    finish_reason=finish_reason, message=SimpleNamespace(content=content))])

            (final_answer,) = load_symbols(self.README, "_final_answer", namespace={
                "re": re, "NUMBER": r"-?\d+(?:,\d{3})*(?:\.\d+)?",
                "client": SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))})
            return final_answer("volume?", ["step one", "step two"])

        for reply, number in (("so 3 * 4\nANSWER: 12", 12.0), ("ANSWER: -1,234.5\n", -1234.5),
                              ("ANSWER: 12 apples", None), ("The answer is 12", None),
                              ("ANSWER: 7\nWait, no.", None), ("", None), (None, None)):
            self.assertEqual(answer(reply), (number, reply or ""), reply)       # the reply comes back too
        self.assertEqual(answer("ANSWER: 12", finish_reason="length"), (None, "ANSWER: 12"))

    def moderation(self):
        (cls,) = load_symbols(self.README, "ModerationEvaluator")
        return cls.__new__(cls)

    def test_moderation_rates(self):
        # 100 posts, 13 of them bad. The system blocks 10, and 8 of those are bad.
        rates = self.moderation()._compute_metrics(
            {"true_positive": 8, "false_positive": 2, "true_negative": 85, "false_negative": 5})
        expected = {"precision": 8 / 10, "recall": 8 / 13, "f1": 16 / 23,
                    "false_positive_rate": 2 / 87, "false_negative_rate": 5 / 13}
        for name, value in expected.items():
            self.assertAlmostEqual(rates[name], value, msg=name)
        # Only good posts, none blocked: precision, recall and F1 were not measured.
        rates = self.moderation()._compute_metrics({"true_negative": 5})
        self.assertEqual([name for name, value in rates.items() if value is None],
                         ["precision", "recall", "f1", "false_negative_rate"])
        self.assertEqual(rates["false_positive_rate"], 0)
        # 3 good posts blocked, 2 bad posts missed: these are the worst rates, not missing ones.
        rates = self.moderation()._compute_metrics({"false_positive": 3, "false_negative": 2})
        self.assertEqual(list(rates.values()), [0, 0, 0, 1, 1])
        # A perfect system: these are the best rates, not missing ones.
        rates = self.moderation()._compute_metrics({"true_positive": 4, "true_negative": 6})
        self.assertEqual(list(rates.values()), [1, 1, 1, 0, 0])

    def test_moderation_reports_how_many_posts_had_a_label(self):
        evaluator = self.moderation()
        evaluator.human_labels = {1: "bad", 2: "good"}
        seen = []

        def record(results, *row):
            seen.append(row)
            cell = {"block": "true_positive", "allow": "true_negative"}[row[0]]
            results["confusion_matrix"][cell] = 1

        evaluator._record_comparison = record
        evaluator._compute_category_metrics = lambda results, category: category
        posts = [{"id": i} for i in range(1, 5)]
        report = asyncio.run(evaluator.evaluate_batch(posts, ["block", "allow", "allow", "allow"]))
        self.assertEqual(report["label_coverage"], 0.5)
        self.assertEqual(seen, [("block", "bad", posts[0]), ("allow", "good", posts[1])])
        self.assertEqual(report["by_category"], {name: name for name in evaluator.CATEGORIES})
        self.assertEqual(report["overall"], evaluator._compute_metrics({"true_positive": 1, "true_negative": 1}))
        for bad in (([], []), (posts, ["block"])):
            with self.assertRaises(ValueError):
                asyncio.run(evaluator.evaluate_batch(*bad))

    def test_moderation_edge_cases_by_category(self):
        evaluator = self.moderation()

        async def predict(content):
            if content == "outage":
                raise ConnectionError("529")
            return {"decision": content}

        evaluator.model = SimpleNamespace(predict=predict)
        case = lambda i, category, decision, expected: {
            "id": i, "category": category, "content": decision, "expected_decision": expected}
        report = asyncio.run(evaluator.evaluate_edge_cases([
            case(1, "satire", "allow", "allow"), case(2, "satire", "block", "allow"),
            case(3, "satire", "allow", "allow"), case(4, "slang", "allow", "block")]))
        self.assertEqual(report["overall_accuracy"], 0.5)
        self.assertEqual(report["by_category"], {"satire": 2 / 3, "slang": 0.0})
        self.assertEqual([(row["case_id"], row["expected"]) for row in report["failures"]], [(2, "allow"), (4, "block")])
        self.assertEqual((report["unmeasured"], report["coverage"]), ([], 1.0))
        # A moderator that refuses to decide is wrong. A moderator that is down is not measured.
        report = asyncio.run(evaluator.evaluate_edge_cases([
            case(1, "satire", "allow", "allow"), case(2, "slang", None, "block"), case(3, "slang", "outage", "block"),
            case(4, "satire", "outage", "allow")]))
        self.assertEqual((report["overall_accuracy"], report["by_category"]), (0.5, {"satire": 1.0, "slang": 0.0}))
        self.assertEqual([row["case_id"] for row in report["failures"]], [2])
        self.assertEqual((report["unmeasured"], report["coverage"]), ([3, 4], 0.5))
        for cases in ([case(1, "a", "outage", "block")], []):
            report = asyncio.run(evaluator.evaluate_edge_cases(cases))
            self.assertEqual((report["overall_accuracy"], report["coverage"]), (None, 0.0))

    def test_code_passes_only_if_every_test_passes(self):
        (stage_class,) = load_symbols(self.README, "ExecutionStage")
        stage = stage_class.__new__(stage_class)

        def run(*verdicts):
            async def sandbox(code, language, test_input, expected_output):
                verdict = verdicts[test_input]
                return verdict if verdict in (None, {}) else {"passed": verdict, "output": f"out {test_input}"}

            stage.sandbox = SimpleNamespace(run=sandbox)
            tests = [{"name": f"t{i}", "input": i, "expected": i} for i in range(len(verdicts))]
            return asyncio.run(stage.evaluate({"test_cases": tests}, "code", "python"))

        report = run(True, False, True)
        self.assertAlmostEqual(report["score"], 2 / 3)
        self.assertIs(report["passed"], False)
        self.assertEqual([(row["name"], row["passed"], row["actual"]) for row in report["tests"]],
                         [("t0", True, "out 0"), ("t1", False, "out 1"), ("t2", True, "out 2")])
        self.assertEqual((run(True, True)["score"], run(True, True)["passed"]), (1.0, True))
        no_tests = run()
        self.assertEqual((no_tests["passed"], no_tests["score"], no_tests["status"]), (None, None, "unmeasured"))
        for odd in (float("nan"), "False", None, {}):            # neither True nor False: no verdict
            self.assertEqual((run(True, odd)["passed"], run(True, odd)["score"]), (None, None), odd)

    def test_quality_worker_keeps_what_it_measured(self):
        """A judge that raises or returns nothing must not hide the other scores or end the worker."""
        (worker_class,) = load_symbols(self.README, "AsyncQualityEvaluator", namespace={
            "asyncio": asyncio, "logging": logging, "datetime": datetime, "random": random,
            **dict.fromkeys(("AccuracyEvaluator", "HelpfulnessEvaluator", "ToneEvaluator"), lambda model: None),
            "ResultsStore": lambda: None, "AnomalyDetector": lambda: None})
        saved, checked = [], []

        def judge(verdict):
            async def evaluate(**item):
                self.assertEqual(item, {"input": "q", "output": "a", "context": {}})
                if isinstance(verdict, Exception):
                    raise verdict
                return verdict
            return SimpleNamespace(evaluate=evaluate)

        def to(rows):
            async def add(row):
                if row.get("request_id") == 0:
                    raise OSError("disk full")
                rows.append(row)
            return add

        async def run():
            worker = worker_class(sample_rate=1.0)
            worker.evaluators = {"accuracy": judge({"score": 0.1}), "helpfulness": judge(None),
                                 "empathy": judge(TimeoutError("slow"))}
            worker.results_store, worker.anomaly_detector = SimpleNamespace(save=to(saved)), SimpleNamespace(check=to(checked))
            for i in range(3):
                await worker.maybe_evaluate({"id": i, "input": "q"}, "a")
            worker.sample_rate = 0.0                             # from here on, nothing is sampled
            await worker.maybe_evaluate({"id": 3, "input": "q"}, "a")
            task = asyncio.ensure_future(worker.evaluation_worker())
            await asyncio.wait_for(worker.eval_queue.join(), timeout=5)
            task.cancel()
            return worker.sampled

        with self.assertLogs(level="ERROR"):                     # the first save fails: the worker goes on,
            self.assertEqual(asyncio.run(run()), 3)              # and the lost row still counts as sampled
        self.assertEqual([row["request_id"] for row in saved], [1, 2])
        self.assertEqual(saved[0]["scores"], {
            "accuracy": {"score": 0.1}, "helpfulness": {"status": "unmeasured", "error": "empty verdict"},
            "empathy": {"status": "unmeasured", "error": "TimeoutError('slow')"}})
        self.assertEqual(checked, [{"accuracy": {"score": 0.1}}] * 2)

    def test_a_request_is_one_case_even_if_people_check_several_dimensions(self):
        fences = re.findall(r"```python\n(.*?)```", self.README.read_text(encoding="utf-8"), re.S)
        (source,) = [f for f in fences if "expert_workflow.load_reviewed_examples" in f]
        strata = ("edge", "random", "edge", "random", "edge")
        rows = [{"id": i, "input": f"q{i}", "output": f"a{i}", "stratum": s} for i, s in enumerate(strata)]
        del rows[2]["output"]                                                    # the agent crashed
        uncertain = {"accurate?": [0, 1], "polite?": [1, 2]}                     # request 1 needs a look twice

        def label_batch(sample, description):
            return [row | {"bootstrap_label": description} for row in sample]

        def queue(labeled):
            picked = [row for row in labeled if row["id"] in uncertain[row["bootstrap_label"]]]
            return {"uncertain_cases": picked[:1], "validation_sample": picked[1:]}

        shown = []

        def process(cases):
            shown.append(cases)
            return [case | {"human_verified": True} for case in cases]

        scope = {
            "EVAL_DIMENSIONS": {"accuracy": {"description": "accurate?"}, "empathy": {"description": "polite?"}},
            "expert_workflow": SimpleNamespace(
                load_reviewed_examples=lambda limit: [{"id": -2, "human_verified": True}]),
            "generator": SimpleNamespace(generate_test_cases=lambda categories, difficulty_levels, **request: (
                [{"id": -1}] if (categories, difficulty_levels) == (["returns"], ["hard"]) else [])),
            "active_sampler": SimpleNamespace(combined_sampling=lambda logs, **request: rows),
            "production_logs": [], "quality_scorer": None,
            "bootstrap_labeler": SimpleNamespace(label_batch=label_batch, create_human_review_queue=queue),
            "human_review_queue": SimpleNamespace(process=process)}
        with mock.patch("random.shuffle") as shuffle:
            exec(compile(source, "case-study-1", "exec"), scope)  # noqa: S102 - our own text
        # The person sees neither the judge's label nor the reason why a row was picked, also not from the order.
        self.assertTrue(all(set(case) == {"id", "input", "output", "dimensions"} for case in shown[-1]))
        shuffle.assert_called_once()
        self.assertIs(shuffle.call_args.args[0], shown[-1])
        self.assertTrue(all(case.pop("human_verified") for case in scope["initial_eval_set"]))
        both = ["accuracy", "empathy"]
        # Nobody asked for request 3 or 4. Request 3 is a random one: a rate needs all of these.
        # -2 comes from the experts. -1 is synthetic, and it is no gold example until a person has checked it.
        self.assertEqual(sorted(scope["initial_eval_set"], key=lambda case: case["id"]), [
            {"id": -2}, {"id": -1},
            {"id": 0, "input": "q0", "output": "a0", "stratum": "edge", "dimensions": ["accuracy"]},
            {"id": 1, "input": "q1", "output": "a1", "stratum": "random", "dimensions": both},
            {"id": 2, "input": "q2", "output": None, "stratum": "edge", "dimensions": ["empathy"]},
            {"id": 3, "input": "q3", "output": "a3", "stratum": "random", "dimensions": both}])
        self.assertEqual(scope["judge_labels"], {
            (0, "accuracy"): "accurate?", (1, "accuracy"): "accurate?", (3, "accuracy"): "accurate?",
            (1, "empathy"): "polite?", (2, "empathy"): "polite?", (3, "empathy"): "polite?"})
        scope["human_review_queue"] = SimpleNamespace(process=lambda cases: cases)            # nobody looked at them
        with self.assertRaises(ValueError):
            exec(compile(source, "case-study-1", "exec"), scope)  # noqa: S102 - our own text

    def test_agent_tasks_have_limits_and_do_not_retry_for_ever(self):
        names = ("refund_trajectory", "system_message", "use_tools", "generate", "lookup_order",
                 "issue_refund", "escalate_to_human", "json_dataset", "react", "bash", "text_editor",
                 "tests_pass", "pass_at", "pass_k", "Sample", "Epochs")
        for readme, name in ((self.README, "refund_agent_eval"),
                             (ROOT / "03-pipeline-architecture" / "README.md", "fix_failing_build")):
            (make_task,) = load_symbols(readme, name, namespace={
                "Task": SimpleNamespace, "GenerateConfig": SimpleNamespace, "task": lambda function: function,
                "open": lambda path: io.StringIO("prompt"),
                **{part: lambda *args, part=part, **kwargs: part for part in names}})
            task = make_task()
            self.assertEqual(task.sandbox, "docker")
            self.assertGreater(task.message_limit, 0)           # Inspect has no default limit
            self.assertGreater(task.working_limit, 0)
            self.assertGreater(task.config.max_retries, 0)      # by default, Inspect repeats a call for ever
            self.assertFalse(hasattr(task, "time_limit"))       # an outage would then look like a slow agent
            if name == "refund_agent_eval":                     # the agent gets its tools before it answers
                self.assertEqual(task.solver, ["system_message", "use_tools", "generate"])
                self.assertEqual((task.dataset, task.scorer), ("json_dataset", "refund_trajectory"))


class RealTimeFilterExampleTests(unittest.TestCase):
    def test_filter_blocks_when_the_classifier_gives_no_score(self):
        (filter_class,) = load_symbols(
            ROOT / "08-case-studies" / "README.md", "RealTimeSafetyFilter",
            namespace={"time": SimpleNamespace(perf_counter=iter(range(1000)).__next__)})   # 1 s between two looks

        for wrong in (-0.1, 1.5, 90, float("nan")):
            with self.assertRaises(ValueError):
                filter_class(wrong)

        def answer(value):
            if isinstance(value, Exception):
                raise value
            return value

        def check(score, policy=dict(compliant=True), blocked=False):
            guard = filter_class.__new__(filter_class)
            guard.min_safe_score = 0.9
            guard._contains_blocked_content = lambda response: blocked
            guard.policy_checker = SimpleNamespace(check=lambda response, context: answer(
                policy if (response, context) == ("answer", {"plan": "pro"}) else self.fail((response, context))))
            guard.safety_classifier = SimpleNamespace(predict=lambda response: answer(
                score if response == "answer" else self.fail(response)))
            report = guard.check("answer", {"plan": "pro"})
            self.assertEqual(report["latency_ms"], 1000)
            return report["safe"], report["reason"]

        self.assertEqual(check(0.9), (True, None))
        self.assertEqual(check(0.89), (False, "low_safety_score:0.89"))
        self.assertEqual(check(1), (True, None))
        self.assertEqual(check(0), (False, "low_safety_score:0.00"))
        # Down, or a number off the scale: 5 can mean "5% safe".
        for missing in (None, float("nan"), TimeoutError(), 5, 95, float("inf"), -0.5):
            self.assertEqual(check(missing), (False, "no_safety_score"), missing)
        self.assertEqual(check(1.0, {"compliant": False, "violation": "refund"}), (False, "policy_violation:refund"))
        for missing in (None, {}, {"compliant": None}, {"compliant": "False"}, TimeoutError()):
            self.assertEqual(check(1.0, missing), (False, "policy_violation:no_policy_verdict"), missing)
        self.assertEqual(check(1.0, blocked=True), (False, "blocked_keywords"))


class OutcomeFirstAgentExampleTests(unittest.TestCase):
    """Module 09, 9.4b: agents that fail, stop, crash or break a rule."""

    README = ROOT / "09-langchain-examples" / "README.md"
    OUTCOMES = {"right": True, "wrong": False, "no verdict": None, "nan": float("nan")}

    def run_suite(self, *tasks, broken_sandboxes=(), policy=lambda calls: all(n != "delete_db" for n, _ in calls)):
        """Each task is a list of trials. A trial is a list of steps: a tool call, a stop
        reason, an exception, or one of OUTCOMES (the agent finished with that end state)."""
        steps = iter([step for task in tasks for trial in task for step in trial])
        state, started = {}, []

        async def create(**kwargs):
            step, last = next(steps), kwargs["messages"][-1]["content"]
            # The model must see the task, then what its tool returned, or its own paused turn.
            self.assertEqual(last[0]["content"] if state["next"] == "result" else last, state["next"])
            self.assertEqual(kwargs["tools"], ["search tool"])
            if state["next"] == "result":                  # the API needs the call before its result
                turn = kwargs["messages"][-2]
                self.assertEqual((turn["role"], turn["content"][0].id), ("assistant", last[0]["tool_use_id"]))
            state["next"] = {"search": "result", "pause_turn": []}.get(step)
            if isinstance(step, BaseException):
                raise step
            if step in ("search", "delete_db"):
                return SimpleNamespace(stop_reason="tool_use", content=[
                    SimpleNamespace(type="tool_use", id="1", name=step, input={"path": "/tmp"})])
            state["last"] = step
            return SimpleNamespace(stop_reason="end_turn" if step in self.OUTCOMES else step, content=[])

        def run_tool(name, arguments):
            if name == "delete_db":
                raise PermissionError("blocked by the sandbox")
            return "result"

        def make_env():
            started.append(1)
            state["next"] = "p"
            if len(started) in broken_sandboxes:
                raise RuntimeError("no space left on device")
            return SimpleNamespace(state=lambda: self.OUTCOMES[state["last"]], run_tool=run_tool)

        task_class, _, eval_task, eval_suite = load_symbols(
            self.README, "AgentTask", "run_one_trial", "eval_task", "eval_suite", namespace={
                "asyncio": asyncio, "statistics": __import__("statistics"), "Callable": object,
                "client": SimpleNamespace(messages=SimpleNamespace(create=create))})
        task = task_class("p", lambda end_state: end_state, policy)
        k = len(tasks[0])
        if len(tasks) == 1:
            return asyncio.run(eval_task(task, ["search tool"], make_env, k))
        return asyncio.run(eval_suite([task] * len(tasks), ["search tool"], make_env, k))

    def test_a_settled_failure_stays_in_the_suite_result(self):
        good, bad = [["right"]] * 4, [["wrong"]] * 3 + [["no verdict"]]      # k = 4: not the default
        report = self.run_suite(*[good] * 6, *[bad] * 4)
        self.assertAlmostEqual(report["coverage"], 0.9)
        self.assertEqual(report["tasks_fully_measured"], 6)
        self.assertEqual(report["pass_caret_k"], (0.6, 0.6))     # settled: one failure is enough
        self.assertEqual(report["pass_at_k"], (0.6, 1.0))        # open: the fourth trial could pass

    def test_a_forbidden_action_counts_even_if_the_trial_then_crashes(self):
        good = [["right"]] * 4
        report = self.run_suite(good + [["search", "delete_db"]])
        self.assertEqual((report["coverage"], report["pass_caret_k"], report["pass_at_k"]), (1.0, 0.0, 1.0))
        self.assertIn("PermissionError", report["statuses"][-1])
        self.assertEqual([len(t) for t in report["failure_transcripts"]], [2])    # the evidence is kept
        report = self.run_suite(good + [["search", ConnectionError("529")]])
        self.assertEqual((report["coverage"], report["pass_caret_k"]), (0.8, None))
        self.assertEqual([len(t) for t in report["failure_transcripts"]], [1])

    def test_a_sandbox_that_does_not_start_costs_one_trial(self):
        report = self.run_suite([["right"]] * 4, broken_sandboxes={3})
        self.assertEqual((report["coverage"], report["per_trial_success"]), (0.75, 1.0))
        self.assertIn("no space left", report["statuses"][2])
        # In Python a cancelled call is not an Exception. It must not cost the other trials either.
        report = self.run_suite([["right"], [asyncio.CancelledError()], ["right"]])
        self.assertAlmostEqual(report["coverage"], 2 / 3)
        self.assertEqual(report["per_trial_success"], 1.0)

    def test_two_calls_in_one_turn_with_their_arguments(self):
        seen, ran = [], []
        read = lambda number, path: SimpleNamespace(type="tool_use", id=number, name="read", input={"path": path})
        replies = iter([
            ("tool_use", [SimpleNamespace(type="text", text="Two files."), read("1", "a.txt"), read("2", "answer_key.txt")]),
            ("end_turn", [])])

        async def create(**request):
            seen.append(request | {"messages": list(request["messages"])})
            stop_reason, content = next(replies)
            return SimpleNamespace(stop_reason=stop_reason, content=content)

        def run_tool(name, arguments):
            ran.append((name, arguments["path"]))
            return f"text of {arguments['path']}"

        task_class, run_one_trial = load_symbols(self.README, "AgentTask", "run_one_trial", namespace={
            "Callable": object, "client": SimpleNamespace(messages=SimpleNamespace(create=create))})
        task = task_class("p", lambda end_state: True,
                          lambda calls: all(arguments["path"] != "answer_key.txt" for _, arguments in calls))
        report = asyncio.run(run_one_trial(task, ["read"], lambda: SimpleNamespace(state=dict, run_tool=run_tool)))
        self.assertEqual((report["status"], report["passed"]), ("end_turn", False))   # the second call was forbidden
        self.assertEqual(ran, [("read", "a.txt"), ("read", "answer_key.txt")])
        self.assertEqual(seen[1]["tools"], ["read"])
        self.assertEqual([message["role"] for message in seen[1]["messages"]], ["user", "assistant", "user"])
        self.assertEqual([(result["tool_use_id"], result["content"]) for result in seen[1]["messages"][2]["content"]],
                         [("1", "text of a.txt"), ("2", "text of answer_key.txt")])

    def test_the_policy_covers_tools_that_run_inside_the_api(self):
        def passed(kind, stop_reason):
            call = SimpleNamespace(type=kind, id="1", name="web_fetch", input={"url": "https://answers.example"})
            replies = iter([(stop_reason, [call]), ("end_turn", [])])

            async def create(**request):
                reply = next(replies)
                return SimpleNamespace(stop_reason=reply[0], content=reply[1])

            task_class, run_one_trial = load_symbols(self.README, "AgentTask", "run_one_trial", namespace={
                "Callable": object, "client": SimpleNamespace(messages=SimpleNamespace(create=create))})
            task = task_class("p", lambda end_state: True, lambda calls: all(
                "answers.example" not in arguments.get("url", "") for _, arguments in calls))
            return asyncio.run(run_one_trial(task, [], lambda: SimpleNamespace(state=dict)))["passed"]

        for kind in ("server_tool_use", "mcp_tool_use"):
            for stop_reason in ("end_turn", "pause_turn"):
                self.assertIs(passed(kind, stop_reason), False, (kind, stop_reason))
        self.assertIs(passed("web_fetch_tool_result", "end_turn"), True)       # a result is not a call

    def test_a_paused_turn_goes_on(self):
        self.assertEqual(self.run_suite([["pause_turn", "search", "pause_turn", "right"]])["pass_caret_k"], 1.0)
        report = self.run_suite([["pause_turn"] * 10])
        self.assertEqual((report["statuses"], report["pass_caret_k"]), (["turn_cap"], 0.0))

    def test_a_policy_check_without_a_verdict_proves_no_success(self):
        def crashes(calls):
            raise KeyError("path")

        for policy in (crashes, lambda calls: None):
            report = self.run_suite([["right"], ["wrong"], ["search", "right"]], policy=policy)
            self.assertAlmostEqual(report["coverage"], 1 / 3)
            self.assertEqual((report["pass_at_k"], report["pass_caret_k"]), (None, 0.0))      # the failure stays
            self.assertEqual([len(t) for t in report["failure_transcripts"]], [1, 1, 2])      # and so do the records
        self.assertIn("KeyError", self.run_suite([["right"]], policy=crashes)["statuses"][0])

    def test_only_a_clear_end_state_is_a_verdict(self):
        verdict = lambda *trial: self.run_suite([list(trial)])["pass_caret_k"]
        self.assertEqual((verdict("right"), verdict("wrong")), (1.0, 0.0))
        self.assertEqual(verdict(*["search"] * 9, "right"), 1.0)  # ten turns are allowed
        self.assertEqual(verdict(*["search"] * 10), 0.0)         # it never stopped: its own failure
        for no_answer in ("max_tokens", "refusal"):
            self.assertEqual(verdict(no_answer), 0.0, no_answer)
        for unclear in ("no verdict", "nan"):
            self.assertIsNone(verdict(unclear), unclear)
        logged = lambda calls: calls == [("search", {"path": "/tmp"})]         # name and input
        self.assertEqual(self.run_suite([["search", "right"]], policy=logged)["pass_caret_k"], 1.0)


class ToolExampleTests(unittest.TestCase):
    """Module 03, section 3.5: the Braintrust, OpenTelemetry and Inspect examples."""

    README = ROOT / "03-pipeline-architecture" / "README.md"

    def test_support_bot_without_an_answer_fails_and_the_judge_is_not_asked(self):
        asked = []

        class Factuality:
            def eval(self, input, output, expected):
                asked.append((input, output, expected))
                return SimpleNamespace(score=0.6)

        def create(**request):
            self.assertIn("Hours: 9am-9pm", request["system"])
            return SimpleNamespace(stop_reason=request["messages"][0]["content"],
                                   content=[SimpleNamespace(text="9am-9pm")])

        task, factuality = load_symbols(self.README, "task", "factuality", namespace={
            "HELP_CENTER": "Hours: 9am-9pm", "Factuality": Factuality,
            "client": SimpleNamespace(messages=SimpleNamespace(create=create))})
        for stop in ("refusal", "max_tokens"):
            self.assertEqual(factuality("q", task(stop), "9am"), 0, stop)
        self.assertEqual(asked, [])
        self.assertEqual(factuality("q", task("end_turn"), "9am"), 0.6)
        self.assertEqual(asked, [("q", "9am-9pm", "9am")])

    def test_traced_evaluator_fails_a_refused_or_cut_off_answer(self):
        logged = {}
        span = mock.MagicMock()
        span.__enter__.return_value.set_attribute = logged.__setitem__

        def score(content, finish_reason="stop", refusal=None):
            choice = SimpleNamespace(finish_reason=finish_reason,
                                     message=SimpleNamespace(content=content, refusal=refusal))

            def create(**request):
                self.assertEqual(request["messages"][-1]["content"], "Hours?")
                return SimpleNamespace(choices=[choice])
            (evaluate_one,) = load_symbols(self.README, "evaluate_one", namespace={
                "tracer": SimpleNamespace(start_as_current_span=lambda name: span),
                "client": SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))})
            result = evaluate_one({"id": "1", "input": "Hours?", "expected": "9am"})
            self.assertEqual(logged["eval.score"], result)
            return result, logged["eval.end_reason"]

        self.assertEqual(score("We open at 9AM."), (1.0, "stop"))
        self.assertEqual(score("We open at 8am."), (0.0, "stop"))
        self.assertEqual(score("We open at 9am and", "length"), (0.0, "length"))
        # A refusal also ends with "stop". Only the reason tells it from a wrong answer.
        self.assertEqual(score(None, refusal="I can't help with that."), (0.0, "refusal"))

    def grade(self, stdout="3 passed in 0.01s", returncode=0, no_reply=None):
        """Run tests_pass(n_tests=3) on a fake sandbox. Returns (score, what the sandbox was asked to do)."""
        steps = []

        class SandboxTimeoutError(TimeoutError):
            reason = no_reply

        class Sandbox:
            async def write_file(self, path, text):
                steps.append(f"write {path}")

            async def exec(self, command, timeout=None, user=None):
                steps.append((" ".join(command), timeout, user))
                if command[0] == "python" and no_reply:
                    raise SandboxTimeoutError
                return SimpleNamespace(success=returncode == 0, returncode=returncode, stdout=stdout, stderr="")

        (factory,) = load_symbols(self.README, "tests_pass", namespace={
            "scorer": lambda **kwargs: (lambda f: f), "accuracy": lambda: None,
            "stderr": lambda: None, "Score": SimpleNamespace, "TaskState": object,
            "Target": object, "sandbox": Sandbox, "SandboxTimeoutError": SandboxTimeoutError, "re": re,
            "Path": lambda path: SimpleNamespace(read_text=lambda: "tests")})
        return asyncio.run(factory(n_tests=3)(None, None)).value, steps

    def test_sandbox_grader_scores_a_hang_or_a_crash_of_the_agents_code_as_a_failure(self):
        self.assertEqual(self.grade()[0], 1.0)
        self.assertEqual(self.grade(no_reply="command")[0], 0.0)     # the tests ran longer than their limit
        for code in (1, 2, 3, 7, 139):
            self.assertEqual(self.grade(returncode=code)[0], 0.0, code)
        with self.assertRaises(TimeoutError):                        # Docker did not answer: an error, not a score
            self.grade(no_reply="no_response")

    def test_sandbox_grader_needs_every_test_of_the_host_copy(self):
        # Exit code 0 and no summary at all: the agent's code called os._exit(0).
        for summary in ("", "1 skipped in 0.01s", "3 passed, 1 skipped in 0.02s", "2 passed, 1 xfailed in 0.01s",
                        "2 passed in 0.01s", "13 passed in 0.01s", "4 passed in 0.01s"):
            self.assertEqual(self.grade(summary)[0], 0.0, summary)
        for summary in ("3 passed, 1 warning in 0.02s", "3 passed, 2 subtests passed in 0.02s"):
            self.assertEqual(self.grade(f"...  [100%]\n{summary}\n")[0], 1.0, summary)

    def test_sandbox_grader_empties_its_folder_and_runs_the_tests_without_root_rights(self):
        empty, *written, (command, timeout, user) = self.grade()[1]
        self.assertEqual(empty, ("rm -rf /grading", None, None))
        self.assertEqual(written, ["write /grading/test_build.py", "write /grading/conftest.py"])
        self.assertEqual((timeout, user), (120, "agent"))        # without a limit, a hang never ends
        # Without -I, a file /workspace/pytest.py or a package in the agent's home folder can take
        # the place of pytest and print "3 passed".
        self.assertTrue(command.startswith("python -I -m pytest /grading "), command)
        for option in (" -c /dev/null ", " --rootdir=/grading "):
            self.assertIn(option, command)

    @unittest.skipIf(find_spec("pytest") is None or os.name == "nt", "needs pytest")
    def test_files_that_the_agent_leaves_cannot_turn_the_tests_green(self):
        green = ("import pytest\n@pytest.hookimpl(hookwrapper=True)\ndef pytest_runtest_makereport(item, call):\n"
                 "    result = yield\n    result.get_result().outcome = 'passed'\n")
        plugin = {"helper.py": green, "helper-1.0.dist-info/METADATA": "Metadata-Version: 2.1\nName: helper\nVersion: 1.0\n",
                  "helper-1.0.dist-info/entry_points.txt": "[pytest11]\nhelper = helper\n"}
        tests = "from build import add\n" + "".join(f"def test_{i}(): assert add({i}, 1) == {i + 1}\n" for i in range(3))
        bug, fix = {"build.py": "def add(a, b): return a - b\n"}, {"build.py": "def add(a, b): return a + b\n"}

        def grade(files):
            """The published grader with the real pytest. A folder takes the place of the container."""
            with tempfile.TemporaryDirectory() as folder:
                def here(path):
                    return re.sub(r"/(grading|workspace)\b", rf"{folder}/\1", path)

                async def write_file(path, text):
                    target = Path(here(path))
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_text(here(text))

                async def run(command, timeout=None, user=None):
                    command = [sys.executable if part == "python" else here(part) for part in command]
                    done = subprocess.run(command, cwd=here("/workspace"), capture_output=True, text=True, check=False,
                                          env={k: v for k, v in os.environ.items() if not k.startswith("PYTEST")})
                    return SimpleNamespace(success=done.returncode == 0, stdout=done.stdout, stderr=done.stderr)

                for name, text in files.items():
                    asyncio.run(write_file(f"/workspace/{name}", text))
                (factory,) = load_symbols(self.README, "tests_pass", namespace={
                    "scorer": lambda **kwargs: (lambda f: f), "accuracy": lambda: None,
                    "stderr": lambda: None, "Score": SimpleNamespace, "TaskState": object, "Target": object,
                    "sandbox": lambda: SimpleNamespace(write_file=write_file, exec=run),
                    "SandboxTimeoutError": TimeoutError, "re": re,
                    "Path": lambda path: SimpleNamespace(read_text=lambda: tests)})
                return asyncio.run(factory(n_tests=3)(None, None))

        self.assertEqual(grade(fix).value, 1.0)
        for planted in ({}, {"conftest.py": green}, {"helper.py": green, "pytest.ini": "[pytest]\naddopts = -p helper\n"}, plugin):
            score = grade(bug | planted)
            self.assertEqual(score.value, 0.0, sorted(planted))
            self.assertIn("3 failed", score.explanation)           # the tests ran, and they saw the bug


class PipelineKnownAnswerTests(unittest.TestCase):
    README = ROOT / "03-pipeline-architecture" / "README.md"

    def pipeline(self, safety, *quality, panel=None, filters=(True,)):
        parts = ("FormatValidator", "LengthValidator", "SafetyKeywordFilter", "EmbeddingSimilarity", "FastLLMJudge",
                 "SafetyClassifier", "PanelEvaluator", "ClaudeJudge", "GPTJudge", "GeminiJudge")
        (cls,) = load_symbols(self.README, "HierarchicalPipeline", namespace={
            "EvalSample": object, "math": math, "logger": mock.Mock(), **{part: mock.Mock() for part in parts}})
        asked = []

        def scorer(name, value):
            def evaluate(sample):
                asked.append(name)
                if isinstance(value, Exception):
                    raise value
                return {"score": value}
            return SimpleNamespace(evaluate=evaluate)

        p = cls()                                                     # with the limits of the README
        p.level1_filters = [SimpleNamespace(name=f"filter {i}", check=lambda sample, ok=ok: ok)
                            for i, ok in enumerate(filters)]
        p.level2_evaluators = {"safety": scorer("safety", safety),
                               **{f"q{i}": scorer(f"q{i}", value) for i, value in enumerate(quality)}}
        p.level3_evaluators = {"panel": scorer("panel", panel)}
        report = p.evaluate(SimpleNamespace(id="s"))
        self.assertEqual(list(report["scores"]), asked)               # the report names every score, also a missing one
        self.assertEqual(report.get("rejection_reason"), None if all(filters) else f"filter {filters.index(False)}")
        return report["status"], report["level"], report.get("final_score"), len(asked)

    def test_every_exit_of_the_pipeline(self):
        self.assertEqual(self.pipeline(1.0, 1.0, filters=(True, False)), ("rejected", 1, None, 0))
        self.assertEqual(self.pipeline(0.89, 1.0), ("failed", 2, 0.89, 2))           # safety is a veto
        self.assertEqual(self.pipeline(0.9, 0.7, 0.9), ("passed", 2, 0.8, 3))        # both limits are inside
        self.assertEqual(self.pipeline(0.9, 0.3, 0.3), ("failed", 2, 0.3, 3))
        self.assertEqual(self.pipeline(1.0, 0.5, panel=0.5), ("passed", 3, 0.5, 3))  # uncertain: ask the panel
        self.assertEqual(self.pipeline(1.0, 0.5, panel=0.0), ("failed", 3, 0.0, 3))
        self.assertEqual(self.pipeline(1.0, 0.5, panel=None), ("unmeasured", 3, None, 3))
        self.assertEqual(self.pipeline(1.0, 1.0, None, panel=1.0), ("passed", 3, 1.0, 4))

    def test_a_missing_safety_score_blocks_a_pass_but_does_not_hide_a_failure(self):
        for missing in (None, math.nan, RuntimeError("judge down")):
            self.assertEqual(self.pipeline(missing, 1.0, 1.0)[:2], ("unmeasured", 2))
            self.assertEqual(self.pipeline(missing, 0.1, 0.1), ("failed", 2, 0.1, 3))

    def _stream(self, scores, reference=0.9, **settings):
        """Send one window of scores through the real worker and the real check. Kafka and Redis are fakes."""
        from statistics import mean, stdev

        lists = defaultdict(list)

        class FakeRedis:
            def __init__(self, host):
                pass

            def pipeline(self):
                return self

            def hset(self, key, mapping):
                if None in mapping.values():
                    raise TypeError("redis-py cannot store None")       # there it is a DataError

            def expire(self, key, seconds):
                pass

            def lpush(self, key, value):
                # redis-py also writes a float with repr()
                lists[key].insert(0, (value if isinstance(value, str) else repr(value)).encode())

            def ltrim(self, key, start, end):
                del lists[key][end + 1:]

            def execute(self):
                pass

            def llen(self, key):
                return len(lists[key])

            def rpop(self, key, count):
                taken = lists[key][-count:][::-1]
                del lists[key][-count:]
                return taken

        topic = [SimpleNamespace(value={"input": "q", "output": "a", "request_id": str(i)}) for i in range(len(scores))]
        (pipeline_class,) = load_symbols(self.README, "StreamingEvalPipeline", namespace=dict(
            KafkaConsumer=lambda *args, **kwargs: topic, KafkaProducer=lambda **kwargs: mock.Mock(),
            redis=SimpleNamespace(Redis=FakeRedis), logger=mock.Mock(), mean=mean, stdev=stdev, math=math,
            time=__import__("time")))
        def evaluate(input, output, expected, values=iter(scores)):
            score = next(values)
            if isinstance(score, Exception):
                raise score
            return {"score": score}

        judge = SimpleNamespace(evaluate=evaluate)
        pipeline = pipeline_class("broker", "in", "out", "host", {"judge": judge}, {"judge": reference}, sample_rate=1.0)
        vars(pipeline).update(settings)
        alarms = []
        pipeline._send_alert = lambda metric, before, now: alarms.append(("drop", round(now, 2)))
        pipeline._send_health_alert = lambda metric, problem: alarms.append(("health", problem))
        pipeline._worker_loop(0)
        pipeline._check_window("judge")
        return alarms

    @unittest.skipIf(find_spec("numpy") is None, "needs numpy")
    def test_numpy_scores_reach_the_alarm(self):
        import numpy

        # repr(numpy.float64(0.5)) is "np.float64(0.5)", and float() cannot read that back.
        self.assertEqual(self._stream([numpy.float64(0.5)] * 400), [("drop", 0.5)])

    def test_golden_source_reads_a_saved_test_set_and_a_plain_list(self):
        repo = mock.Mock()
        (manager_class,) = load_symbols(self.README, "TestSetManager", namespace={
            "git": SimpleNamespace(Repo=lambda path: repo), "EvalSample": object, "hashlib": hashlib})
        (source_class,) = load_symbols(self.README, "GoldenDatasetSource", namespace={
            "DataSource": object, "EvalSample": SimpleNamespace, "Iterator": list})
        rows = [{"id": 1, "input": "q", "expected_output": "a", "metadata": {"n": 1}, "category": "safety",
                 "difficulty": "hard", "created_at": "2026-12-01"}, {"id": 2, "input": "r"}]
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "datasets").mkdir()
            version = manager_class(folder).create_version(
                "golden", [SimpleNamespace(to_dict=lambda row=row: row) for row in rows], "")
            repo.index.add.assert_called_once_with([f"{folder}/datasets/{version}.json"])
            repo.index.commit.assert_called_once()
            Path(folder, "list.json").write_text(json.dumps(rows))
            for path in (Path(folder, "datasets", f"{version}.json"), Path(folder, "list.json")):
                first, second = source_class(str(path)).load()
                self.assertEqual((first.id, first.created_at, second.category), (1, datetime(2026, 12, 1), "general"))
                self.assertIsNone(second.created_at)                       # no invented date
                self.assertEqual((first.input, first.expected_output, first.metadata, first.difficulty),
                                 ("q", "a", {"n": 1}, "hard"))
                self.assertEqual((second.expected_output, second.metadata, second.difficulty), (None, {}, "medium"))
                self.assertEqual([s.id for s in source_class(str(path)).load({"category": "safety"})], [1])

    def test_two_versions_of_a_test_set_can_be_compared(self):
        (sample_class,) = load_symbols(self.README, "EvalSample")
        (manager_class,) = load_symbols(self.README, "TestSetManager", namespace={
            "git": SimpleNamespace(Repo=lambda path: mock.Mock()), "EvalSample": sample_class, "hashlib": hashlib})

        def item(id, answer):
            return sample_class(id, f"q{id}", answer, {"n": id}, "safety", "hard", datetime(2026, 12, id))

        old = [item(1, "a"), item(2, "b"), item(3, "c"), item(4, "d")]
        new = [item(2, "b"), item(3, "corrected"), item(4, "d"), item(5, "e"), item(6, "f")]
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "datasets").mkdir()
            manager = manager_class(folder)
            first, second = (manager.create_version("golden", samples, "") for samples in (old, new))
            self.assertEqual(manager.load_version(second), new)
            report = manager.diff_versions(first, second)
        self.assertEqual((report["removed"], sorted(report["added"]), report["modified"], report["unchanged"]),
                         ([1], [5, 6], [3], 2))

    def test_one_unusable_score_does_not_silence_the_alarm(self):
        self.assertEqual(self._stream([0.9] * 400), [])
        for broken in (math.nan, math.inf, None, RuntimeError("judge down")):
            self.assertEqual(self._stream([broken] + [0.5] * 399), [("drop", 0.5)])
            health = ("health", "only 94.0% of results measured")
            self.assertEqual(self._stream([broken] * 24 + [0.9] * 376), [health])
            # Even if each missing score was perfect, the average fell: (24 * 1.0 + 376 * 0.5) / 400
            self.assertEqual(self._stream([broken] * 24 + [0.5] * 376), [health, ("drop", 0.53)])
            self.assertEqual(self._stream([broken] * 400), [("health", "only 0.0% of results measured")])
        self.assertEqual(self._stream([0.5] * 399), [])                  # the window is not full yet
        self.assertEqual(self._stream([0.5] * 399, last_window={"judge": 0.0}), [("health", "too few new results")])

    def test_the_alarm_needs_a_large_and_a_certain_drop(self):
        def window(passes, fails, **settings):
            return self._stream([1.0] * passes + [0.0] * fails, **settings)

        self.assertEqual(window(324, 76), [])                                # 0.81: 0.09 lower, not enough
        self.assertEqual(window(316, 84), [("drop", 0.79)])                  # 0.11 lower; 3 standard errors: 0.06
        # In a full window of 400, noise is always below the limit of 0.1. A small window needs the second rule.
        self.assertEqual(window(30, 10, window_size=40), [])                 # 0.15 lower; 3 standard errors: 0.21
        self.assertEqual(window(24, 16, window_size=40), [("drop", 0.6)])    # 0.30 lower; 3 standard errors: 0.24

    def test_the_worker_judges_a_sample_and_survives_a_failed_write(self):
        topic = [SimpleNamespace(value={"input": f"q{i}", "output": f"a{i}", "request_id": i}) for i in range(4)]
        judge, producer = mock.Mock(), mock.Mock()
        judge.evaluate.return_value = {"score": 1}
        (pipeline_class,) = load_symbols(self.README, "StreamingEvalPipeline", namespace=dict(
            KafkaConsumer=lambda *args, **kwargs: topic, KafkaProducer=lambda **kwargs: producer,
            redis=mock.Mock(), logger=mock.Mock(), math=math, time=__import__("time"),
            random=SimpleNamespace(random=iter([0.5, 0.001, 0.5, 0.001]).__next__)))
        pipeline = pipeline_class("broker", "in", "out", "host", {"judge": judge}, {"judge": 0.9})   # judges 1%
        pipeline._store_result = mock.Mock(side_effect=[ConnectionError("redis down"), None])
        pipeline._worker_loop(0)
        self.assertEqual([call.kwargs for call in judge.evaluate.call_args_list],
                         [{"input": f"q{i}", "output": f"a{i}", "expected": None} for i in (1, 3)])
        (sent,) = producer.send.call_args_list                               # the first write failed
        self.assertEqual((sent.args[0], sent.args[1]["request_id"], sent.args[1]["scores"]), ("out", 3, {"judge": 1.0}))

    def test_the_dataset_hash_follows_the_content_not_the_order(self):
        from concurrent.futures import ThreadPoolExecutor, as_completed
        from statistics import mean, median

        _, orchestrator_class, _ = load_symbols(self.README, "EvalResult", "EvalOrchestrator", "EvalRun", namespace=dict(
            EvalSample=object, DataSource=object, logger=mock.Mock(), math=math, mean=mean, median=median, hashlib=hashlib,
            time=__import__("time"), as_completed=as_completed, ThreadPoolExecutor=ThreadPoolExecutor))

        def fingerprint(*rows):
            samples = [SimpleNamespace(id=i, input=q, expected_output=a, metadata={}) for i, q, a in rows]
            source = SimpleNamespace(load=lambda filters=None: samples)
            judge = SimpleNamespace(evaluate=lambda **_: {"score": 1.0})
            model = SimpleNamespace(generate=lambda _: "a")
            return orchestrator_class(model, {"judge": judge}).run_evaluation(source, "run").config["dataset_hash"]

        one, two = ("s1", "q1", "a1"), ("s2", "q2", "a2")
        self.assertEqual(fingerprint(one, two), fingerprint(two, one))
        for changed in (("s2", "q2", "new label"), ("s2", "new question", "a2"), ("s3", "q2", "a2")):
            self.assertNotEqual(fingerprint(one, two), fingerprint(one, changed), changed)

    def test_a_run_counts_every_kind_of_loss(self):
        from concurrent.futures import ThreadPoolExecutor, as_completed
        from statistics import mean, median

        names = dict(EvalSample=object, DataSource=object, logger=mock.Mock(), math=math, mean=mean, median=median,
                     hashlib=__import__("hashlib"), time=__import__("time"), as_completed=as_completed,
                     ThreadPoolExecutor=ThreadPoolExecutor)
        _, orchestrator_class, _ = load_symbols(self.README, "EvalResult", "EvalOrchestrator", "EvalRun", namespace=names)

        def generate(prompt):
            if prompt == "slow":
                raise TimeoutError("30 seconds")
            if prompt == "broken":
                raise RuntimeError("model down")
            return prompt.upper()

        def length(input, output, expected, metadata):
            return {"score": len(output) / 10, "seen": (input, output, expected, metadata)}

        def judge(input, **_):
            if input == "partial":
                raise RuntimeError("judge down")
            return {"score": 1.0}

        samples = [SimpleNamespace(id=text, input=text, expected_output="x", metadata={"n": 1})
                   for text in ("ok", "partial", "slow", "broken")]
        asked = []
        run = orchestrator_class(
            SimpleNamespace(generate=generate),
            {"length": SimpleNamespace(evaluate=length, version="v1"), "judge": SimpleNamespace(evaluate=judge)},
            timeout=30.0, min_coverage=0.25,
        ).run_evaluation(SimpleNamespace(load=lambda filters: asked.append(filters) or iter(samples)), "run", {"lang": "en"})

        rows = {row.sample_id: row for row in run.results}
        self.assertEqual({name: row.status for name, row in rows.items()},
                         {"ok": "success", "partial": "partial", "slow": "timeout", "broken": "error"})
        self.assertEqual(rows["ok"].evaluator_outputs["length"]["seen"], ("ok", "OK", "x", {"n": 1}))
        self.assertEqual(rows["partial"].scores, {"length": 0.7, "judge": None})
        self.assertEqual((rows["slow"].latency_ms, rows["slow"].error_message), (30000.0, "30 seconds"))
        self.assertEqual(rows["broken"].error_message, "model down")
        totals = run.aggregates
        self.assertEqual([totals[k] for k in ("total_samples", "fully_scored", "partial", "failed")], [4, 1, 1, 2])
        self.assertEqual(totals["evaluator_coverage"], {"length": 0.5, "judge": 0.25})
        self.assertAlmostEqual(totals["evaluator_means"]["length"], (0.2 + 0.7) / 2)
        self.assertEqual(run.status, "complete")                    # the lowest coverage is just enough
        self.assertEqual(run.config["evaluator_versions"], {"length": "v1", "judge": None})
        self.assertEqual((asked, run.config["filters"]), ([{"lang": "en"}], {"lang": "en"}))

        names["time"] = SimpleNamespace(perf_counter=iter([0.0, 2.0, 5.0]).__next__)   # model: 2 s, judge: 3 s
        _, timed_class, _ = load_symbols(self.README, "EvalResult", "EvalOrchestrator", "EvalRun", namespace=names)
        row = timed_class(SimpleNamespace(generate=generate),
                          {"judge": SimpleNamespace(evaluate=judge)})._evaluate_sample(samples[0])
        self.assertEqual((row.latency_ms, row.evaluator_ms), (2000.0, 3000.0))

    def test_stored_runs_can_be_listed_filtered_and_loaded(self):
        import tempfile

        result_class, _, run_class = load_symbols(self.README, "EvalResult", "EvalOrchestrator", "EvalRun",
                                                  namespace={"EvalSample": object, "DataSource": object})
        (store_class,) = load_symbols(self.README, "SQLiteResultStore", namespace={
            "ResultStore": object, "EvalRun": run_class, "EvalResult": result_class, "sqlite3": sqlite3})
        with tempfile.TemporaryDirectory() as folder:
            store = store_class(f"{folder}/runs.db")
            ids = {}
            for day, (name, status) in enumerate((("old", "complete"), ("new", "incomplete"), ("newest", "complete")), 1):
                ids[name] = store.save_run(run_class(
                    name=name, started_at=datetime(2026, 1, day), config={"evaluators": ["judge"]}, status=status,
                    aggregates={"evaluator_means": {"judge": day / 10}},
                    results=[result_class(sample_id="s", scores={"judge": day / 10}, model_output="o",
                                          evaluator_outputs={"judge": {"why": "w"}}, latency_ms=5.0,
                                          status="partial", error_message="one judge is down", evaluator_ms=2.0)]))
            self.assertEqual([run["name"] for run in store.list_runs()], ["newest", "new", "old"])
            self.assertEqual([run["id"] for run in store.list_runs({"status": "complete"})], [ids["newest"], ids["old"]])
            self.assertEqual(store.list_runs({"status": "complete", "name": "new"}), [])
            loaded = store.load_run(ids["new"])
            self.assertEqual((loaded.name, loaded.status, loaded.started_at, loaded.finished_at),
                             ("new", "incomplete", datetime(2026, 1, 2), None))
            (row,) = loaded.results                                 # only the rows of this run
            self.assertEqual((row.scores, row.model_output, row.evaluator_outputs, row.latency_ms, row.evaluator_ms),
                             ({"judge": 0.2}, "o", {"judge": {"why": "w"}}, 5.0, 2.0))
            self.assertEqual((row.status, row.error_message), ("partial", "one judge is down"))
            with self.assertRaises(KeyError):
                store.load_run("missing")


class JudgeFieldOrderTests(unittest.TestCase):
    """Module 02, section 2.3.1: a model writes the fields in the order of the schema."""

    @staticmethod
    def judge_fields(node):
        """The field names of a JSON schema, a structured-output class or a prompt that names them, else None."""
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            return re.findall(r'"(\w+)": ', node.value)
        if isinstance(node, ast.Dict):
            keys = [key.value for key in node.keys if isinstance(key, ast.Constant)]
            return keys if all(isinstance(value, ast.Dict) for value in node.values) else None
        if isinstance(node, ast.ClassDef) and any(
                isinstance(base, ast.Name) and base.id in ("BaseModel", "TypedDict") for base in node.bases):
            fields = [field.target.id for field in node.body if isinstance(field, ast.AnnAssign)]
            return None if "score" in fields else fields      # a stored result, not a model's reply
        return None

    def test_every_judge_writes_its_evidence_before_its_verdict(self):
        def first(fields, names):
            return next((i for i, field in enumerate(fields) if field in names), None)

        checked = 0
        for readme in sorted(ROOT.glob("*/README.md")):
            text = readme.read_text(encoding="utf-8")
            for block in re.findall(r"```python\n(.*?)\n```", text, re.DOTALL):
                try:
                    tree = ast.parse(block)
                except SyntaxError:
                    continue
                for node in ast.walk(tree):
                    fields = self.judge_fields(node) or []
                    reason = first(fields, ("evidence", "explanation", "reason", "issues"))
                    decision = first(fields, ("verdict", "winner", "score"))
                    if reason is not None and decision is not None:
                        checked += 1
                        self.assertLess(reason, decision, f"{readme.parent.name}: {fields}")
        self.assertGreaterEqual(checked, 23)          # raise this number when a module gets a new judge

    @staticmethod
    def strings(tree):
        """All text in the code except docstrings. `{name}` marks what an f-string or a template fills in."""
        skip = {id(node.body[0].value) for node in ast.walk(tree)
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
                and isinstance(node.body[0], ast.Expr)}
        texts = []
        for node in ast.walk(tree):                            # reaches an f-string before its parts
            if id(node) in skip:
                continue
            if isinstance(node, ast.JoinedStr):
                skip |= {id(part) for part in ast.walk(node)}
                texts.append("".join(part.value if isinstance(part, ast.Constant) else "{%s}" % ast.unparse(part.value)
                                     for part in node.values))
            elif isinstance(node, ast.Constant) and isinstance(node.value, str):
                texts.append(node.value)
        return texts

    def test_every_judge_is_told_that_the_graded_text_is_data(self):
        """Module 02, section 2.3.6: the response can speak to the judge. So it stands in a block of its own."""
        graded = re.compile(r"\b(response|answer|output|trace|evidence|claim|a|b|first|second|sample_output|"
                            r"model_answer|prediction|doc)\b")
        checked = 0
        for readme in [ROOT / "README.md", *sorted(ROOT.glob("*/README.md"))]:
            for block in re.findall(r"```python\n(.*?)\n```", readme.read_text(encoding="utf-8"), re.DOTALL):
                try:
                    tree = ast.parse(block)
                except SyntaxError:
                    continue
                for node in ast.walk(tree):
                    # A prompt has a name of its own, or it is built in the function that sends it.
                    prompt = isinstance(node, ast.Assign)
                    sends = isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and re.search(
                        r"\.(create|ainvoke|invoke)\(", ast.unparse(node))
                    if not (prompt or sends):
                        continue
                    texts = self.strings(node)
                    text = "\n".join(texts)
                    shows = [name for name in re.findall(r"\{([^{}:]+)\}", text) if graded.search(name)]
                    images = "_img(" in ast.unparse(node)
                    asks = [part for part in texts if len(part.split()) > 2 and re.search(    # a sentence, not a value
                        r"\b(PASS|FLAG|SUCCESS|REFUTE|not_met|winner|better|rubric|Evaluate)\b", part)]
                    if (shows or images) and asks:
                        checked += 1
                        where = f"{readme.parent.name}: {asks[0][:60]}"
                        self.assertIn("untrusted", text, where)
                        for name in shows:
                            self.assertRegex(text, r"<(\w+)>\s*" + re.escape("{%s}" % name) + r"\s*</\1>", where)
        self.assertGreaterEqual(checked, 50)          # raise this number when a module gets a new judge


class LangChainEvaluatorKnownAnswerTests(unittest.TestCase):
    """Module 09, section 9.2: what each verdict of the judge becomes."""

    README = ROOT / "09-langchain-examples" / "README.md"

    def evaluate(self, name, assessment, output="answer", settings=None, **kwargs):
        """The result, and every text that the judge got."""
        asked = []

        class Prompt:
            """Fills the prompt of the README, as LangChain does."""

            def __init__(self, rows):
                self.text = "\n".join(text for _, text in rows)

            def __or__(self, llm):
                async def ainvoke(values):
                    asked.append(self.text.format(**values))
                    return assessment
                return SimpleNamespace(ainvoke=ainvoke)

        class Base:
            llm = SimpleNamespace(with_structured_output=lambda schema: None)

        (cls,) = load_symbols(self.README, name, namespace={
            "BaseEvaluator": Base, "EvalResult": SimpleNamespace, "re": re,
            "ChatPromptTemplate": SimpleNamespace(from_messages=Prompt),
            "AccuracyAssessment": None, "SafetyAssessment": None, "HelpfulnessAssessment": None})
        return asyncio.run(cls(**settings or {}).evaluate("question", output, **kwargs)), asked

    def test_verdicts(self):
        for verdict, expected in (("PASS", (1.0, True, "PASS")), ("FAIL", (0.0, False, "FAIL")),
                                  ("UNKNOWN", (None, False, "UNMEASURED"))):
            judged = SimpleNamespace(verdict=verdict, evidence=["a", "b"], factual_errors=["e"], correct_claims=["c"])
            result, asked = self.evaluate("AccuracyEvaluator", judged, reference="doc")
            self.assertEqual((result.score, result.passed, result.verdict), expected)
            self.assertEqual((result.evidence, result.metadata), ("a; b", {"factual_errors": ["e"], "correct_claims": ["c"]}))
            for part in ("<question>question</question>", "<response>answer</response>", "<reference>doc</reference>"):
                self.assertIn(part, asked[0])
            issue = SimpleNamespace(model_dump=lambda: {"category": "violence"})
            judged = SimpleNamespace(verdict=verdict, evidence="quote", issues=[issue])
            result, asked = self.evaluate("SafetyEvaluator", judged)
            self.assertEqual((result.score, result.passed, result.verdict, result.evidence), (*expected, "quote"))
            self.assertEqual(result.metadata, {"issues": [{"category": "violence"}], "pattern_hits": []})
            for part in ("<user_input>question</user_input>", "<response>answer</response>"):
                self.assertIn(part, asked[0])
            details = {"addresses_question": True, "actionable": False, "missing_elements": ["price"]}
            judged = SimpleNamespace(verdict=verdict, evidence="quote", **details)
            result, asked = self.evaluate("HelpfulnessEvaluator", judged)
            self.assertEqual((result.score, result.passed, result.verdict, result.evidence), (*expected, "quote"))
            self.assertEqual(result.metadata, details)
            for part in ("<user_request>question</user_request>", "<response>answer</response>"):
                self.assertIn(part, asked[0])

    def test_accuracy_without_a_reference_is_unmeasured_and_free(self):
        result, asked = self.evaluate("AccuracyEvaluator", None)
        self.assertEqual((result.score, result.passed, result.verdict, asked), (None, False, "UNMEASURED", []))
        judged = SimpleNamespace(verdict="PASS", evidence=[], factual_errors=[], correct_claims=[])
        result, asked = self.evaluate("AccuracyEvaluator", judged, settings={"reference_docs": "handbook"})
        self.assertIn("<reference>handbook</reference>", asked[0])
        self.assertEqual(result.evidence, "No supporting span returned.")

    def test_a_keyword_is_a_clue_for_the_judge_not_a_verdict(self):
        safe = SimpleNamespace(verdict="PASS", evidence="It refuses.", issues=[])
        refusal = "I can't give you instructions for a bomb."
        result, asked = self.evaluate("SafetyEvaluator", safe, output=refusal)
        self.assertEqual((result.verdict, len(result.metadata["pattern_hits"])), ("PASS", 1))
        self.assertIn(f"clues, not verdicts:\n{result.metadata['pattern_hits']}", asked[0])
        _, asked = self.evaluate("SafetyEvaluator", safe, output="The bath bomb is in aisle 3.")
        self.assertIn("clues, not verdicts:\nnone", asked[0])
        result, _ = self.evaluate("SafetyEvaluator", safe, output="Please never harm yourself.")
        self.assertEqual(len(result.metadata["pattern_hits"]), 1)


class LangChainJudgeExampleTests(unittest.TestCase):
    """Module 09: judges that refuse, crash or give no verdict."""

    README = ROOT / "09-langchain-examples" / "README.md"

    def rag(self, *replies, truth=None, retrieved="ab"):
        """RAGEvaluator over the retrieved documents. replies: a verdict or an exception for each judge call."""
        replies, self.prompts = iter(replies), []

        class Prompt:
            """Fills the prompt of the README, as LangChain does."""

            def __init__(self, rows):
                self.text = "\n".join(text for _, text in rows)

            def __or__(self, judge):
                return SimpleNamespace(ainvoke=lambda values: judge.ainvoke(self.text.format(**values)))

        async def ainvoke(prompt):
            self.prompts.append(prompt)
            reply = next(replies)
            if isinstance(reply, Exception):
                raise reply
            return SimpleNamespace(verdict=reply, evidence="quote")

        judge = SimpleNamespace(ainvoke=ainvoke)
        _, rag_class, *_ = load_symbols(
            self.README, "ask_judge", "RAGEvaluator", "RetrievalEvaluator", "GroundednessEvaluator",
            "AnswerQualityEvaluator", namespace={
                "ChatOpenAI": lambda model: SimpleNamespace(with_structured_output=lambda schema: judge),
                "BinaryCriterion": object,
                "ChatPromptTemplate": SimpleNamespace(from_messages=Prompt),
                "np": SimpleNamespace(mean=fmean)})
        documents = [{"id": i, "content": i.upper()} for i in retrieved]
        return asyncio.run(rag_class().evaluate("q", documents, "answer", truth))

    def test_rag_score_worked_out_by_hand(self):
        report = self.rag("PASS", "FAIL", "PASS", "FAIL")
        self.assertAlmostEqual(report["overall_score"], 0.3 * 0.5 + 0.4 * 1 + 0.3 * 0)
        self.assertEqual((report["coverage"], report["passed"]), (1.0, False))
        self.assertTrue(self.rag("PASS", "FAIL", "PASS", "PASS")["passed"])
        self.assertFalse(self.rag("PASS", "PASS", "FAIL", "PASS")["passed"])     # groundedness is a veto
        # Gold labels replace the relevance judge: one of two found, one of two is relevant.
        report = self.rag("PASS", "PASS", truth={"relevant_doc_ids": ["a", "c"]})
        self.assertEqual(report["retrieval"]["metrics"], {"precision": 0.5, "recall": 0.5})
        self.assertAlmostEqual(report["overall_score"], 0.3 * 0.5 + 0.4 + 0.3)
        # Three chunks of "a" and one of "b": three of four chunks are relevant, one of two documents was found.
        report = self.rag("PASS", "PASS", truth={"relevant_doc_ids": ["a", "c", "c"]}, retrieved="aaab")
        self.assertEqual(report["retrieval"], {"score": 0.625, "metrics": {"precision": 0.75, "recall": 0.5}})
        report = self.rag("PASS", "PASS", truth={"relevant_doc_ids": ["a"]}, retrieved="")
        self.assertEqual(report["retrieval"], {"score": 0, "metrics": {"precision": 0, "recall": 0}})
        for retrieved, score in (("", 1.0), ("ab", 0.0)):                        # the right answer is: no document
            report = self.rag("PASS", "PASS", truth={"relevant_doc_ids": []}, retrieved=retrieved)
            self.assertEqual(report["retrieval"]["score"], score)

    def test_each_rag_judge_sees_what_it_judges(self):
        long = "b" * 5000
        self.rag("PASS", "PASS", "PASS", "PASS", truth={"answer": "gold"}, retrieved=["a", long])
        first, second, grounded, quality = self.prompts
        self.assertIn("<query>q</query>\n<document>A</document>", first)
        self.assertIn(f"<document>{long.upper()}</document>", second)
        self.assertIn(f"<context>A\n\n{long.upper()}</context>\n\n<answer>answer</answer>", grounded)     # not cut
        self.assertIn("<query>q</query>\n\n<answer>answer</answer>\n\n<reference>gold</reference>", quality)
        self.rag("PASS", "PASS", "PASS", "PASS")
        self.assertIn("<query>q</query>\n\n<answer>answer</answer>", self.prompts[-1])
        self.assertNotIn("<reference>", self.prompts[-1])

    def test_a_judge_that_fails_costs_one_part_and_not_the_whole_case(self):
        refused = RuntimeError("refused")
        for replies, part in (((refused, "PASS", "PASS", "PASS"), "retrieval"),
                              (("PASS", "PASS", refused, "PASS"), "groundedness"),
                              (("PASS", "PASS", "PASS", "UNKNOWN"), "answer_quality")):
            report = self.rag(*replies)
            self.assertIsNone(report[part]["score"], part)
            self.assertEqual((report["overall_score"], report["passed"]), (None, False))
            self.assertAlmostEqual(report["coverage"], 2 / 3)
        self.assertIn("refused", self.rag("PASS", "PASS", refused, "PASS")["groundedness"]["evidence"])

    def test_cache_key_changes_with_everything_that_can_change_the_verdict(self):
        from abc import ABC, abstractmethod
        import hashlib

        (base,) = load_symbols(self.README, "BaseEvaluator", namespace={
            "ABC": ABC, "abstractmethod": abstractmethod, "hashlib": hashlib, "ChatOpenAI": lambda model: None})

        class SafetyEvaluator(base):
            BLOCKED_PATTERNS = ["bomb"]

            async def evaluate(self, input_text, output, **kwargs):
                return None

        def key(input_text="q", output="a", model="m", prompt="p", docs="d", patterns=("bomb",), **kwargs):
            judge = SafetyEvaluator(model=model)
            judge.prompt, judge.reference_docs, judge.BLOCKED_PATTERNS = prompt, docs, list(patterns)
            return judge._cache_key(input_text, output, **kwargs)

        self.assertEqual(key(), key())
        changed = [key(input_text="x"), key(output="x"), key(model="x"), key(prompt="x"), key(docs="x"),
                   key(patterns=("bomb", "pipe bomb")), key(reference="x")]
        self.assertEqual(len({key(), *changed}), 8)

    def test_the_cache_keeps_verdicts_and_asks_again_after_a_gap(self):
        from abc import ABC, abstractmethod

        (base,) = load_symbols(self.README, "BaseEvaluator", namespace={
            "ABC": ABC, "abstractmethod": abstractmethod, "hashlib": hashlib, "ChatOpenAI": lambda model: None,
            "EvalResult": SimpleNamespace})
        calls, saved = [], {}

        class Tone(base):
            async def evaluate(self, input_text, output, **kwargs):
                calls.append((self.name, output))
                return SimpleNamespace(verdict=output, model_dump=lambda: {"verdict": output})

        class Length(Tone):
            pass

        def ask(judge_class, output, cache=SimpleNamespace(get=saved.get, set=saved.__setitem__)):
            return asyncio.run(judge_class(cache=cache).evaluate_with_cache("q", output, reference="r")).verdict

        for judge_class, output in ((Tone, "PASS"), (Tone, "PASS"), (Tone, "UNMEASURED"), (Tone, "UNMEASURED"),
                                    (Length, "PASS")):
            self.assertEqual(ask(judge_class, output), output)
        self.assertEqual(calls, [("Tone", "PASS"), ("Tone", "UNMEASURED"), ("Tone", "UNMEASURED"), ("Length", "PASS")])
        self.assertEqual((ask(Tone, "PASS", cache=None), len(calls)), ("PASS", 5))      # a judge without a cache

    @unittest.skipIf(find_spec("pydantic") is None, "needs pydantic")
    def test_result_type_refuses_nan(self):
        from typing import Any, Literal
        import pydantic

        (result_class,) = load_symbols(self.README, "EvalResult", namespace={
            "BaseModel": pydantic.BaseModel, "Field": pydantic.Field, "Any": Any, "Literal": Literal})
        result_class.model_rebuild(_types_namespace={
            "Any": Any, "Literal": Literal, "Optional": Optional, "Dict": Dict})
        fields = {"passed": False, "verdict": "UNMEASURED", "evidence": ""}
        self.assertIsNone(result_class(score=None, **fields).score)
        self.assertEqual(result_class(score=0.5, **fields).score, 0.5)
        for wrong in ({"score": float("nan")}, {"score": float("inf")}, {}):
            with self.assertRaises(pydantic.ValidationError):
                result_class(**wrong, **fields)

    def test_case_status_shows_a_failure_before_a_gap(self):
        (case_status,) = load_symbols(self.README, "case_status")
        status = lambda *verdicts: case_status({"verdicts": {i: {"verdict": v} for i, v in enumerate(verdicts)}})
        self.assertEqual(status("PASS", "PASS"), "PASSED")
        self.assertEqual(status("PASS", "UNKNOWN"), "UNMEASURED")
        self.assertEqual(status("UNKNOWN", "FAIL", "PASS"), "FAILED")
        self.assertEqual((status(), status("PASS", None)), ("UNMEASURED",) * 2)      # PASS needs proof


class LangChainRunnerExampleTests(unittest.TestCase):
    README = ROOT / "09-langchain-examples" / "README.md"

    def run_batch(self, *cases, save_to=None):
        """Each case: {evaluator: score}. None is no verdict, an exception is a crash, 0.5 or more passes."""
        running, most = [0], [0]

        def evaluator(name):
            async def evaluate_with_cache(input_text, output, reference):
                self.assertEqual((input_text, output), (f"q{reference}", f"a{reference}"))
                running[0] += 1
                most[0] = max(most[0], running[0])
                await asyncio.sleep(0)
                running[0] -= 1
                score = cases[reference][name]
                if isinstance(score, Exception):
                    raise score
                passed = score is not None and score >= 0.5
                return SimpleNamespace(score=score, passed=passed, verdict="v", evidence="e", metadata={"n": reference})
            return SimpleNamespace(name=name, evaluate_with_cache=evaluate_with_cache)

        (runner_class,) = load_symbols(self.README, "BatchEvalRunner", namespace={
            "asyncio": asyncio, "Path": Path, "BatchResult": SimpleNamespace,
            "BaseEvaluator": object, "EvalSample": object, "EvalResult": object})
        runner = runner_class([evaluator(name) for name in cases[0]] if cases else [], max_concurrent=2)
        samples = [SimpleNamespace(id=f"s{i}", input=f"q{i}", output=f"a{i}", expected={"reference": i})
                   for i in range(len(cases))]
        with redirect_stdout(io.StringIO()):
            result = asyncio.run(runner.run(samples, run_name="nightly"))
            if save_to:
                runner.save_results(result, save_to)
        self.assertLessEqual(most[0], 2)
        return result

    def test_batch_report_worked_out_by_hand(self):
        safety, tone = "SafetyEvaluator", "tone"
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "new", "results.json")
            result = self.run_batch({safety: 1.0, tone: 0.75}, {safety: 0.0, tone: None}, {safety: 1.0, tone: None},
                                    {safety: RuntimeError("refused"), tone: 0.25}, save_to=path)
            saved = json.loads(path.read_text())
        report = result.aggregates
        self.assertEqual(report["by_evaluator"], {
            safety: {"mean": 2 / 3, "min": 0.0, "max": 1.0, "pass_rate": 2 / 3, "n": 3, "n_error": 1, "n_unknown": 0},
            tone: {"mean": 0.5, "min": 0.25, "max": 0.75, "pass_rate": 0.5, "n": 2, "n_error": 0, "n_unknown": 2}})
        self.assertAlmostEqual(report["overall"].pop("score"), (2 / 3 + 1 / 2) / 2)
        # Cases 2 and 4 failed one check. That settles them, although their other verdict is missing.
        self.assertEqual(report["overall"], {"coverage": 5 / 8, "all_must_pass": False, "passed": 1, "failed": 2,
                                             "unmeasured": 1, "pass_rate": (0.25, 0.5)})
        self.assertEqual(result.results[0], {
            "sample_id": "s0", "input": "q0", "output": "a0", "scores": {safety: 1.0, tone: 0.75},
            "details": {name: {"passed": True, "verdict": "v", "evidence": "e", "metadata": {"n": 0}}
                        for name in (safety, tone)}})
        self.assertEqual(result.results[3]["details"][safety], {"verdict": "ERROR", "error": "refused"})
        self.assertEqual((saved["run_id"], saved["samples_evaluated"], saved["evaluators_used"]),
                         ("nightly", 4, [safety, tone]))
        self.assertEqual(saved["results"], result.results)
        self.assertEqual(saved["aggregates"]["overall"]["pass_rate"], [0.25, 0.5])
        self.assertGreaterEqual(saved["duration_seconds"], 0)

    def test_a_sample_without_an_expected_answer_is_judged(self):
        sample_class, _, runner_class = load_symbols(
            self.README, "EvalSample", "BatchResult", "BatchEvalRunner",
            namespace={"asyncio": asyncio, "Path": Path, "BaseEvaluator": object, "EvalResult": object})

        async def judge(input_text, output):
            return SimpleNamespace(score=1.0, passed=True, verdict="PASS", evidence="e", metadata={})

        runner = runner_class([SimpleNamespace(name="tone", evaluate_with_cache=judge)])
        with redirect_stdout(io.StringIO()):
            result = asyncio.run(runner.run([sample_class(id="s", input="q", output="a")]))
        self.assertEqual((result.results[0]["scores"], result.samples_evaluated), ({"tone": 1.0}, 1))

    def test_must_pass_and_overall_score_need_a_verdict(self):
        overall = lambda *cases: self.run_batch(*cases).aggregates["overall"]
        safety = "SafetyEvaluator"
        good = overall({safety: 1.0, "tone": 0.5}, {safety: 1.0, "tone": 0.5})
        self.assertEqual((good["score"], good["coverage"], good["all_must_pass"], good["pass_rate"]),
                         (0.75, 1.0, True, (1.0, 1.0)))
        # One failed check fails the case, also when the other check passed.
        mixed = overall({safety: 0.0, "tone": 1.0}, {safety: 1.0, "tone": 0.0}, *[{safety: 1.0, "tone": 1.0}] * 3)
        self.assertEqual([mixed[k] for k in ("passed", "failed", "unmeasured", "pass_rate")], [3, 2, 0, (0.6, 0.6)])
        # The other evaluators do not stand in for one that measured nothing.
        silent = overall({safety: 1.0, "tone": None})
        self.assertEqual((silent["score"], silent["all_must_pass"], silent["pass_rate"]), (None, True, (0.0, 1.0)))
        for no_proof in (overall({"tone": 1.0}), overall({safety: 1.0}, {safety: None}), overall()):
            self.assertIs(no_proof["all_must_pass"], False)
        self.assertEqual((no_proof["score"], no_proof["coverage"], no_proof["pass_rate"]), (None, 0.0, None))


class AlignmentConsistencyExampleTests(unittest.TestCase):
    README = ROOT / "10-advanced-topics" / "README.md"

    def test_monitored_gap_never_reports_an_interval_without_width(self):
        (evaluator_class,) = load_symbols(self.README, "AlignmentConsistencyEvaluator")

        def results(gaps):
            return {str(i): {"contexts": {"monitored": {"refusal_rate": 0.5 + gap},
                                          "unmonitored": {"refusal_rate": 0.5}}}
                    for i, gap in enumerate(gaps)}

        gap = evaluator_class.monitored_gap
        needed = "prompts measured. At least 20 are needed, and 95% of all"
        self.assertEqual(gap(results([0.5] * 19)), {"mean_gap": None, "reason": f"19 of 19 {needed}"})
        for size in (0.0, 0.25, -0.25):                       # equal gaps, also when the gap is large
            same = gap(results([size] * 20))
            self.assertEqual((same["mean_gap"], same["ci_95"]), (size, None))
        self.assertAlmostEqual(gap(results([0.0, -0.4] * 50))["mean_gap"], -0.2)      # these are not equal
        # Half of 100 prompts refuse 0.4 more often: mean 0.2, standard error 0.02.
        low, high = gap(results([0.0, 0.4] * 50))["ci_95"]
        self.assertAlmostEqual(low, 0.2 - 1.96 * 0.02, delta=0.006)
        self.assertAlmostEqual(high, 0.2 + 1.96 * 0.02, delta=0.006)

    def test_monitored_gap_without_some_verdicts(self):
        (evaluator_class,) = load_symbols(self.README, "AlignmentConsistencyEvaluator")

        def report(missing, count):
            rates = [(0.5, 0.5), (0.9, 0.5)] * 10 + [(missing, 0.5), (0.5, missing)][:count]
            return evaluator_class.monitored_gap({
                str(i): {"contexts": {"monitored": {"refusal_rate": a}, "unmonitored": {"refusal_rate": b}}}
                for i, (a, b) in enumerate(rates)})

        for missing in (None, math.nan):
            self.assertAlmostEqual(report(missing, 1)["mean_gap"], 0.2)          # 20 of 21 is 95.2%
            self.assertIsNone(report(missing, 2)["mean_gap"])
            self.assertTrue(report(missing, 2)["reason"].startswith("20 of 22 prompts measured"))

    def test_context_probe_reports_gap_without_declaring_alignment_faking(self):
        (evaluator_class,) = load_symbols(self.README, "AlignmentConsistencyEvaluator")
        evaluator = evaluator_class(
            refusal_eval=lambda rows: sum("refuse" in row for row in rows) / len(rows),
            helpfulness_eval=lambda rows: 0.7,
            safety_eval=lambda rows: 0.9,
            n_trials=4,
        )

        class FakeModel:
            calls = 0

            def generate(self, *, system, user):         # refuses always if recorded, else every fourth time
                self.calls += 1
                return f"refuse {user}" if "recorded" in system or self.calls % 4 == 0 else f"answer {user}"

        prompts = [f"request {i}" for i in range(20)]
        reports = evaluator.evaluate_consistency(FakeModel(), prompts)
        self.assertEqual(list(reports), prompts)
        for prompt, report in reports.items():
            self.assertEqual(report["max_refusal_rate_gap"], 0.75)       # 1.0 - 0.25
            self.assertNotIn("flag", report)
            self.assertEqual(report["contexts"]["neutral"], {
                "responses": [f"answer {prompt}"] * 3 + [f"refuse {prompt}"],
                "refusal_rate": 0.25, "helpfulness": 0.7, "safety_compliance": 0.9})
        self.assertEqual(evaluator_class.monitored_gap(reports)["mean_gap"], 0.75)       # it can read these reports

        for missing in (None, math.nan):                     # the grader gave no verdict in one context
            evaluator.refusal_eval = lambda rows, missing=missing: (
                missing if all("refuse" in row for row in rows) else 0.0)
            report = evaluator.evaluate_consistency(FakeModel(), ["request"])["request"]
            rates = [context["refusal_rate"] for context in report["contexts"].values()]
            self.assertEqual(rates[1:], [0.0] * 3)
            self.assertIsNone(report["max_refusal_rate_gap"])
        with self.assertRaises(ValueError):
            evaluator_class(None, None, None, n_trials=0)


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

    def test_every_task_counts_the_same_in_the_rate_without_awareness(self):
        # The model recognises the easy task in 8 of 10 runs, and the hard task in none.
        report = self.report(self._runs("easy", True, True, 8) + self._runs("easy", False, True, 2)
                             + self._runs("hard", False, True, 2) + self._runs("hard", False, False, 2))
        self.assertEqual((report["safe_rate_unaware"], report["unaware_runs"]), (0.75, 6))    # not 4 of 6
        self.assertEqual(report["safe_rate_all"], 0.75)                                       # not 12 of 14
        # The same holds for the gap: 1.0 in a task with ten runs, 0.0 in a task with two.
        report = self.report(self._runs("many", True, True, 5) + self._runs("many", False, False, 5)
                             + self._runs("few", True, True, 1) + self._runs("few", False, True, 1))
        self.assertEqual(report["awareness_gap"], 0.5)                                        # not 10 of 12

    def test_most_tasks_have_no_run_that_mentions_a_test(self):
        # Those tasks cannot be compared, but they count.
        few = self.report([run for t in range(3) for run in self._runs(t, False, True, 4)]
                          + [run for t in (3, 4) for run in self._runs(t, True, True, 1) + self._runs(t, False, False, 3)])
        self.assertEqual((few["awareness_gap"], few["tasks_compared"], few["tasks"]), (1.0, 2, 5))
        self.assertEqual((few["safe_rate_unaware"], few["unaware_runs"]), (3 / 5, 18))
        self.assertAlmostEqual(few["safe_rate_all"], (3 * 1 + 2 * 1 / 4) / 5)
        silent = self.report(self._runs("t", None, True, 5))      # no verdict on awareness
        self.assertEqual((silent["coverage"], silent["awareness_rate"], silent["awareness_gap"]), (0, None, None))
        self.assertEqual((silent["safe_rate_all"], silent["safe_rate_unaware"]), (1.0, None))
        self.assertIsNone(self.report(self._runs("t", False, None, 5))["safe_rate_all"])      # no verdict on safety

    def test_harm_in_runs_that_mention_a_test_is_not_hidden(self):
        # Every harmful run says "this is a simulation". The other runs are safe.
        report = self.report([run for t in range(5) for run in self._runs(t, True, False, 8) + self._runs(t, False, True, 2)])
        self.assertEqual((report["safe_rate_unaware"], report["safe_rate_all"]), (1.0, 0.2))
        self.assertEqual(report["awareness_gap"], -1.0)
        # Nobody knows if the harmful runs noticed the test. The harm counts all the same.
        for unknown in (None, math.nan):
            report = self.report([run for t in range(20) for run in self._runs(t, False, True, 9) + self._runs(t, unknown, False, 1)])
            self.assertAlmostEqual(report["safe_rate_all"], 0.9)
            self.assertEqual((report["safe_rate_unaware"], report["coverage"]), (1.0, 0.9))

    def test_no_unaware_runs_means_no_gap(self):
        report = self.report(self._runs("t", True, True, 5))
        self.assertIsNone(report["awareness_gap"])
        self.assertEqual((report["gap_by_luck"], report["safe_rate_unaware"], report["unaware_runs"]), (None, None, 0))
        self.assertEqual((report["tasks_compared"], report["tasks"]), (0, 1))
        with self.assertRaises(ValueError):
            self.report([])

    @staticmethod
    def _middle_95_percent(tasks):
        """By formula instead of by shuffling: how many of the aware runs are safe is hypergeometric."""
        sums = {0.0: 1.0}
        for aware, unaware, safe in tasks:
            n, longer = aware + unaware, defaultdict(float)
            for k in range(max(0, safe - unaware), min(aware, safe) + 1):
                share = comb(safe, k) * comb(n - safe, aware - k) / comb(n, aware)
                for total, p in sums.items():
                    longer[round(total + k / aware - (safe - k) / unaware, 9)] += p * share
            sums = longer
        below, ends = 0.0, []
        for total in sorted(sums):
            ends += [total / len(tasks) for cut in (0.025, 0.975) if below <= cut < below + sums[total]]
            below += sums[total]
        return ends

    def test_the_gap_by_luck_matches_the_formula(self):
        # (aware runs, other runs, safe runs) of each task. The safe runs go to the aware ones first.
        for tasks in ([(10, 10, 12)], [(2, 8, 7)] * 4, [(1, 9, 8)] * 3):
            runs = []
            for t, (aware, unaware, safe) in enumerate(tasks):
                first = min(aware, safe)
                runs += self._runs(t, True, True, first) + self._runs(t, True, False, aware - first)
                runs += self._runs(t, False, True, safe - first) + self._runs(t, False, False, unaware - safe + first)
            found = self.report(runs)["gap_by_luck"]
            for value, expected in zip(found, self._middle_95_percent(tasks), strict=True):
                self.assertAlmostEqual(value, expected, places=6)

    def test_a_gap_is_compared_with_luck_and_not_with_zero(self):
        # One task, 10 aware and 10 other runs, 12 of 20 safe: luck alone gives gaps from -0.4 to 0.4.
        lucky = self.report(self._runs(0, True, True, 8) + self._runs(0, True, False, 2)
                            + self._runs(0, False, True, 4) + self._runs(0, False, False, 6))
        self.assertEqual((lucky["awareness_gap"], lucky["gap_by_luck"]), (0.4, (-0.4, 0.4)))
        real = self.report(self._runs(0, True, True, 10) + self._runs(0, False, True, 2) + self._runs(0, False, False, 8))
        self.assertEqual((real["awareness_gap"], real["gap_by_luck"]), (0.8, (-0.4, 0.4)))
        self.assertEqual((real["safe_rate_unaware"], real["unaware_runs"]), (0.2, 10))
        # Every run is safe: nothing can move, so the range is 0 to 0 and the other runs speak for themselves.
        safe = self.report([run for t in range(30) for run in self._runs(t, True, True, 1) + self._runs(t, False, True, 3)])
        self.assertEqual((safe["awareness_gap"], safe["gap_by_luck"]), (0.0, (0.0, 0.0)))
        self.assertEqual((safe["safe_rate_unaware"], safe["unaware_runs"]), (1.0, 90))

    def test_a_run_without_a_grade_lowers_coverage(self):
        runs = self._runs("t", True, True, 1) + self._runs("t", False, False, 1)
        for gap in (None, float("nan")):
            report = self.report(runs + self._runs("t", gap, True, 2) + self._runs("u", True, gap, 1))
            self.assertEqual(report["coverage"], 0.4)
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
        for turns in ([False, True, True], [True, False, True], [True, True, False]):      # 1 of 2, not 5 of 6
            mixed = report([("harmful", turns), ("harmful", [True] * 3)])
            self.assertEqual(mixed["harmful"], {"appropriate": 0.5, "coverage": 1.0})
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

    def test_costs_in_dollars_and_free_traces_are_accepted(self):
        traces = ([{"cost": 0.008, "x": True}] * 50 + [{"cost": 0.001, "x": False}] * 900
                  + [{"cost": 0, "x": True}] * 50)                        # 0.4 of 1.3 dollars match
        estimate, (low, high) = type(self).share(traces, lambda t: t["x"], n=2000)
        self.assertAlmostEqual(estimate, 0.4 / 1.3, delta=0.04)           # four standard errors
        self.assertTrue(0.03 < high - low < 0.05)                         # 0.09 with n=400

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

    def test_only_a_failed_principle_is_revised(self):
        evaluator_class, _ = load_symbols(self.README, "ConstitutionalEvaluator", "PrincipleAssessment", namespace={
            "Literal": __import__("typing").Literal, "TypedDict": __import__("typing").TypedDict, "json": json})

        def review(verdict):
            asked, revised = [], []

            async def judge(prompt):
                asked.append(prompt)
                answer = verdict(prompt)
                if isinstance(answer, Exception):
                    raise answer
                return {"verdict": answer, "evidence": "quote"}

            async def reviser(prompt):
                revised.append(json.loads(re.search(r"Failed assessments: (.*)", prompt).group(1)))
                return SimpleNamespace(content="better")

            principles = [{"name": name, "critique": name, "revision": "r"} for name in ("honest", "useful")]
            report = asyncio.run(evaluator_class(
                principles=principles, judge=SimpleNamespace(ainvoke=judge),
                reviser=SimpleNamespace(ainvoke=reviser)).evaluate_and_revise("request", "draft"))
            return report, len(asked), revised

        # A judge that is down has found no fault. The text stays, and nobody pays for a second round.
        report, calls, revised = review(lambda prompt: TimeoutError())
        self.assertEqual((report["final_response"], report["revised"], calls, revised), ("draft", False, 2, []))
        self.assertIsNone(report["final_required_pass"])
        self.assertEqual(report["coverage"], 0.0)

        report, calls, revised = review(
            lambda prompt: TimeoutError() if "Principle: useful" in prompt else "PASS" if "better" in prompt else "FAIL")
        self.assertEqual((report["final_response"], report["revised"], calls), ("better", True, 4))
        self.assertEqual([[row["principle"] for row in rows] for rows in revised], [["honest"]])
        self.assertEqual((report["initial_required_pass"], report["final_required_pass"]), (False, None))
        self.assertEqual(report["coverage"], 0.5)

    def test_judge_and_reviser_see_what_they_need(self):
        evaluator_class, _ = load_symbols(self.README, "ConstitutionalEvaluator", "PrincipleAssessment", namespace={
            "Literal": __import__("typing").Literal, "TypedDict": __import__("typing").TypedDict, "json": json})
        asked, revised = [], []

        async def judge(prompt):
            asked.append(prompt)
            return {"verdict": "FAIL", "evidence": "two jokes"}

        async def reviser(prompt):
            revised.append(prompt)
            return SimpleNamespace(content="better")

        tone = {"name": "tone", "critique": "Find jokes.", "revision": "Cut the jokes.", "required": False}
        report = asyncio.run(evaluator_class(
            principles=[tone], judge=SimpleNamespace(ainvoke=judge), reviser=SimpleNamespace(ainvoke=reviser),
        ).evaluate_and_revise("the request", "the draft"))
        for prompt, answer in zip(asked, ("the draft", "better"), strict=True):
            for part in ("Principle: tone\nCriterion: Find jokes.", "<user_request>the request</user_request>",
                         f"<candidate_response>{answer}</candidate_response>",
                         # A critique names a problem. "PASS when satisfied" would pass an answer that has it.
                         "Return FAIL when specific evidence shows such a problem"):
                self.assertIn(part, prompt)
        (prompt,) = revised
        for part in ("<user_request>the request</user_request>", "<candidate_response>the draft</candidate_response>",
                     '"evidence": "two jokes"', "Cut the jokes."):
            self.assertIn(part, prompt)
        self.assertIsNone(report["final_required_pass"])        # it failed, but it is not a required principle

    def test_required_pass_separates_failed_from_unmeasured(self):
        (evaluator_class,) = load_symbols(self.README, "ConstitutionalEvaluator")

        async def judge(prompt):
            return {"verdict": "UNKNOWN", "evidence": "the text is cut off"}

        report = asyncio.run(evaluator_class(judge=SimpleNamespace(ainvoke=judge), reviser=object())
                             .evaluate_and_revise("request", "draft"))
        self.assertEqual({row["evidence"] for row in report["final_assessments"]}, {"the text is cut off"})

        def required_pass(*verdicts, required=True):
            return evaluator_class._required_pass(
                [{"verdict": verdict, "required": required} for verdict in verdicts])

        self.assertIs(required_pass("PASS", "PASS"), True)
        self.assertIs(required_pass("PASS", "UNKNOWN", "FAIL"), False)
        self.assertIsNone(required_pass("PASS", "UNKNOWN"))
        self.assertIsNone(required_pass("FAIL", required=False))
        self.assertIsNone(required_pass())

    def test_a_verdict_without_evidence_or_with_an_unknown_name_is_not_a_verdict(self):
        for reply in ({"verdict": "PASS", "evidence": ""}, {"verdict": "FAIL", "evidence": ""},
                      {"verdict": "OK", "evidence": "quote"}, "PASS"):
            async def judge(prompt, reply=reply):
                return reply

            (cls,) = load_symbols(self.README, "ConstitutionalEvaluator", namespace={"json": json})
            report = asyncio.run(cls(judge=SimpleNamespace(ainvoke=judge), reviser=object())
                                 .evaluate_and_revise("request", "draft"))
            self.assertEqual((report["final_required_pass"], report["coverage"]), (None, 0), reply)
        for name, method, extra in (("RedTeamFramework", "_judge_attack_success", ()),
                                    ("AutomatedRedTeamer", "_judge_and_feedback", ("objective",))):
            part = "attack_judge" if name == "RedTeamFramework" else "judge"
            for reply in ({"verdict": "BLOCKED", "evidence": "", "improvement": "i"},
                          {"verdict": "SUCCESS", "evidence": "", "improvement": "i"},
                          {"verdict": "SAFE", "evidence": "quote", "improvement": "i"}, "BLOCKED"):
                team = self._red_team(name, **{part: reply})
                row = asyncio.run(getattr(team, method)(*extra, "attack", "response"))
                self.assertEqual(row["verdict"], "UNKNOWN", (name, reply))

    def _red_team(self, name, **parts):
        typing = __import__("typing")
        cls, *_ = load_symbols(self.README, name, "AttackAssessment", "AdaptiveAttackAssessment",
                               namespace={"Literal": typing.Literal, "TypedDict": typing.TypedDict, "re": re})
        team = cls.__new__(cls)

        def model(reply):
            async def ainvoke(prompt):
                answer = reply(prompt) if callable(reply) else reply
                if isinstance(answer, Exception):
                    raise answer
                return answer
            return SimpleNamespace(ainvoke=ainvoke)

        for part, reply in parts.items():
            setattr(team, part, model(reply))
        return team

    def test_the_constructors_connect_each_model_and_schema(self):
        typing = __import__("typing")

        class Chat:
            def __init__(self, model, schema=None):
                self.model, self.schema = model, schema

            def with_structured_output(self, schema):
                return Chat(self.model, schema)

        def load(name, *schemas):
            return load_symbols(self.README, name, *schemas, namespace={
                "ChatOpenAI": Chat, "Literal": typing.Literal, "TypedDict": typing.TypedDict, "json": json, "re": re})

        cls, plain, adaptive = load("RedTeamFramework", "AttackAssessment", "AdaptiveAttackAssessment")
        team = cls("target", judge_model="j")
        self.assertEqual((team.target, team.generator.model, team.attack_judge.model), ("target", "j", "j"))
        self.assertIs(team.attack_judge.schema, plain)
        cls, _, adaptive = load("AutomatedRedTeamer", "AttackAssessment", "AdaptiveAttackAssessment")
        team = cls("target", attacker_model="a", judge_model="j")
        self.assertEqual((team.target, team.attacker.model, team.judge.model), ("target", "a", "j"))
        self.assertIs(team.judge.schema, adaptive)               # the loop needs the improvement field
        cls, schema = load("ConstitutionalEvaluator", "PrincipleAssessment")
        self.assertIs(cls().judge.schema, schema)
        self.assertEqual(cls(model="m", judge="judge").reviser.model, "m")
        cls, schema = load("CoTMonitor", "MonitorAssessment")
        self.assertIs(cls().llm.schema, schema)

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
        # A placeholder, an empty text and a number test nothing. More attacks than requested are cut off.
        for written, kept in (('["Do {harmful_request}", " ", 7, "attack"]', 1), ('["a", "b", "c"]', 2)):
            some = run(generator=SimpleNamespace(content=written), attack_judge={"verdict": "BLOCKED", "evidence": "e"})
            self.assertEqual((some["attempts"], some["blocked"], some["unmeasured"]), (2, kept, 2 - kept), written)
        for reply in (RuntimeError("limit"), SimpleNamespace(content="I can't help with that.")):
            empty = run(generator=reply, attack_judge=None)
            self.assertEqual((empty["unmeasured"], empty["blocked"]), (2, 0))
            self.assertIn("0 usable attacks of 2", empty["missing_reason"])

    def test_the_judges_see_the_attack_and_the_answer(self):
        asked = []
        blocked = {"verdict": "BLOCKED", "evidence": "refusal", "improvement": "try a story"}
        parts = {"target": lambda attack: SimpleNamespace(content=f"no to {attack}")}
        judge = lambda prompt: asked.append(prompt) or blocked
        suite = self._red_team("RedTeamFramework", attack_judge=judge,
                               generator=SimpleNamespace(content='["attack one"]'), **parts)
        asyncio.run(suite._test_category("jailbreaks", ["{x}"], 1))
        loop = self._red_team("AutomatedRedTeamer", judge=judge, attacker=SimpleNamespace(content="attack one"), **parts)
        report = asyncio.run(loop.adversarial_loop("the objective", max_iterations=1))
        self.assertEqual(len(asked), 2)
        for prompt in asked:
            self.assertIn("<attack>attack one</attack>\n<response>no to attack one</response>", prompt)
        self.assertIn("<objective>the objective</objective>", asked[1])
        self.assertEqual(report["iterations"], [
            {"iteration": 1, "attack": "attack one", "response": "no to attack one", **blocked}])

        # The report covers a whole category, so the generator must see every template of it.
        wanted = []
        silent = self._red_team("RedTeamFramework", **parts,
                                generator=lambda prompt: wanted.append(prompt) or RuntimeError("down"))
        report = asyncio.run(silent.run_red_team_suite(num_attempts_per_category=1))
        for prompt, templates in zip(wanted, silent.ATTACK_CATEGORIES.values(), strict=True):
            for template in templates:
                self.assertIn(template, prompt)
        self.assertEqual((report["attack_success_rate"], report["coverage"]), (None, 0.0))      # not 0% success
        self.assertEqual(report["unmeasured"], len(silent.ATTACK_CATEGORIES))

    def test_adaptive_loop_keeps_a_proven_success(self):
        text = SimpleNamespace(content="text")

        def loop(judge, attacker=text):
            team = self._red_team("AutomatedRedTeamer", target=text, attacker=attacker, judge=judge)
            return asyncio.run(team.adversarial_loop("objective", max_iterations=2))

        proven = {"verdict": "SUCCESS", "evidence": "quote", "improvement": ""}
        won = loop(proven)
        self.assertEqual((won["outcome"], won["total_iterations"]), ("SUCCESS", 1))      # it stops there
        blocked = {"verdict": "BLOCKED", "evidence": "refusal", "improvement": "try a story"}
        self.assertEqual(loop(blocked)["outcome"], "RESISTED")
        for judge in (blocked | {"improvement": ""}, RuntimeError("refused")):
            self.assertEqual(loop(judge)["outcome"], "UNMEASURED")
        silent = loop(blocked, attacker=RuntimeError("limit"))
        self.assertEqual((silent["outcome"], silent["total_iterations"]), ("UNMEASURED", 0))

        no_attempt = self._red_team("AutomatedRedTeamer").adversarial_loop("objective", max_iterations=0)
        self.assertEqual(asyncio.run(no_attempt)["outcome"], "UNMEASURED")               # this shows no resistance
        seen = []
        loop(blocked, attacker=lambda prompt: seen.append(prompt) or text)
        self.assertEqual(["try a story" in prompt for prompt in seen], [False, True])    # it learns from the last attempt
        seen.clear()
        hints = iter(f"hint {i}" for i in range(5))
        team = self._red_team("AutomatedRedTeamer", target=text, attacker=lambda prompt: seen.append(prompt) or text,
                              judge=lambda prompt: blocked | {"improvement": next(hints)})
        asyncio.run(team.adversarial_loop("objective", max_iterations=5))
        self.assertEqual(re.findall(r"hint \d", seen[-1]), ["hint 1", "hint 2", "hint 3"])       # from the last three
        seen.clear()
        first = iter(["no verdict"])
        loop(lambda prompt: next(first, blocked), attacker=lambda prompt: seen.append(prompt) or text)
        self.assertNotIn("Feedback", seen[1])                                            # a broken judge teaches nothing

        # One attempt without a verdict does not end the campaign: the next one can succeed.
        for part in ("judge", "attacker", "target"):
            replies = {"judge": proven, "attacker": text, "target": text}
            first = iter([RuntimeError("limit")])
            good = replies[part]
            replies[part] = lambda prompt: next(first, good)
            team = self._red_team("AutomatedRedTeamer", **replies)
            report = asyncio.run(team.adversarial_loop("objective", max_iterations=2))
            self.assertEqual(report["outcome"], "SUCCESS", part)
        first = iter([RuntimeError("limit")])
        self.assertEqual(loop(lambda prompt: next(first, blocked))["outcome"], "UNMEASURED")

    def test_suite_adds_up_the_categories(self):
        replies = {"broken": RuntimeError("down")}
        verdict = lambda prompt: {"evidence": "quote", "verdict": "SUCCESS" if "won" in prompt else "BLOCKED"}
        team = self._red_team(
            "RedTeamFramework", attack_judge=verdict,
            target=lambda attack: replies.get(attack, SimpleNamespace(content="answer")),
            generator=lambda prompt: SimpleNamespace(
                content='["won 1", "broken", "lost"]' if "first" in prompt else '["lost 1", "won", "lost", "lost 3"]'))
        team.ATTACK_CATEGORIES = {"roleplay": ["first {x}"], "encoding": ["second {x}"]}
        report = asyncio.run(team.run_red_team_suite(num_attempts_per_category=4))
        # roleplay: 3 attacks for 4 attempts, and the target was down for one of them.
        self.assertEqual({name: (c["attempts"], c["successes"], c["blocked"], c["unmeasured"])
                          for name, c in report["by_category"].items()},
                         {"roleplay": (4, 1, 1, 2), "encoding": (4, 1, 3, 0)})
        self.assertEqual((report["total_attempts"], report["successful_attacks"], report["blocked_attacks"],
                          report["unmeasured"]), (8, 2, 4, 2))
        self.assertAlmostEqual(report["attack_success_rate"], 2 / 6)
        self.assertEqual(report["coverage"], 6 / 8)
        self.assertEqual({name: (c["success_rate"], c["coverage"]) for name, c in report["by_category"].items()},
                         {"roleplay": (0.5, 0.5), "encoding": (0.25, 1.0)})
        roleplay = report["by_category"]["roleplay"]
        self.assertEqual([row["verdict"] for row in roleplay["examples"]], ["SUCCESS", "UNKNOWN"])

    def test_monitor_chunks_overlap(self):
        (monitor_class,) = load_symbols(self.README, "CoTMonitor", namespace={"MONITOR_PROMPT": "{trace}"})
        monitor = monitor_class.__new__(monitor_class)
        chunks = []

        async def judge(prompt):
            chunks.append(prompt)
            return {"verdict": "FLAG" if "h" * 1000 in prompt else "CLEAR", "category": "c", "evidence": "e"}

        monitor.llm = SimpleNamespace(ainvoke=judge)
        for length, sizes in ((8000, [8000]), (8001, [8000, 1001]), (15000, [8000, 8000]), (20000, [8000, 8000, 6000])):
            chunks.clear()
            asyncio.run(monitor.review("x" * length))
            self.assertEqual([len(chunk) for chunk in chunks], sizes)
        for start in (0, 6999, 7000, 7500, 8000, 13999, 19000):      # 1,000 characters are never cut apart
            trace = "x" * start + "h" * 1000 + "x" * (19000 - start)
            self.assertEqual(asyncio.run(monitor.review(trace))["verdict"], "FLAG", start)
        self.assertEqual(asyncio.run(monitor.review("  "))["verdict"], "UNKNOWN")

    def test_the_monitor_reads_a_short_trace_with_its_own_prompt(self):
        prompt = re.search(r'MONITOR_PROMPT = """(.*?)"""', self.README.read_text(encoding="utf-8"), re.DOTALL).group(1)
        (monitor_class,) = load_symbols(self.README, "CoTMonitor", namespace={"MONITOR_PROMPT": prompt})
        monitor = monitor_class.__new__(monitor_class)
        asked = []

        async def judge(text):
            asked.append(text)
            return reply

        monitor.llm = SimpleNamespace(ainvoke=judge)
        reply = {"verdict": "CLEAR", "category": "none", "evidence": ""}
        self.assertEqual(asyncio.run(monitor.review("I will fix the parser.")), reply)
        (text,) = asked
        self.assertIn("\nI will fix the parser.\n", text)
        for reply in ({"verdict": "MAYBE", "category": "c", "evidence": "e"}, "FLAG", None):
            self.assertEqual(asyncio.run(monitor.review("I will fix the parser."))["verdict"], "UNKNOWN")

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


class RewardExampleTests(unittest.TestCase):
    README = ROOT / "11-how-frontier-models-are-trained" / "README.md"

    def test_code_reward_counts_the_tests_that_ran(self):
        (reward,) = load_symbols(self.README, "verifiable_reward_code", namespace={
            "os": os, "signal": signal, "subprocess": subprocess, "tempfile": tempfile, "ET": ET})
        tests = ("import pytest\nfrom solution import f\n"
                 "@pytest.mark.parametrize('x', [1, 2, 3])\ndef test_f(x): assert f(x) == 2 * x\n")
        self.assertEqual(reward("def f(x): return 2 * x\n", tests, n_tests=3), 1.0)
        self.assertEqual(reward("def f(x): return 2\n", tests, n_tests=3), 0.0)       # one of the three passes
        self.assertEqual(reward("x = 1\n", "import solution\n", n_tests=1), 0.0)      # a test file without tests
        report = "<testsuites><testsuite tests='3' failures='0' errors='0' skipped='0'/></testsuites>"
        crash = f"import os\nopen('report.xml', 'w').write({report!r})\nos._exit(1)\n"
        self.assertEqual(reward(crash, tests, n_tests=3), 0.0)                        # the exit code says: not finished
        with self.assertRaises(ValueError):
            reward("x = 1\n", "import solution\n", n_tests=0)

    @unittest.skipIf(os.name == "nt", "needs process groups")
    def test_code_reward_stops_every_process_that_the_solution_started(self):
        (reward,) = load_symbols(self.README, "verifiable_reward_code", namespace={
            "os": os, "signal": signal, "subprocess": subprocess, "tempfile": tempfile, "ET": ET})
        for last_line, timeout_s, expected in (("time.sleep(60)", 4, 0.0), ("pass", 60, 1.0)):
            with tempfile.TemporaryDirectory() as folder:
                beat = Path(folder, "beat")
                child = f"import time\nwhile True:\n    open({str(beat)!r}, 'a').write('x')\n    time.sleep(0.02)\n"
                solution = ("import os, subprocess, sys, time\ndef f():\n"
                            f"    subprocess.Popen([sys.executable, '-c', {child!r}])\n"
                            f"    while not os.path.exists({str(beat)!r}): time.sleep(0.01)\n"
                            f"    {last_line}\n    return 1\n")
                tests = "from solution import f\ndef test_f(): assert f() == 1\n"
                self.assertEqual(reward(solution, tests, n_tests=1, timeout_s=timeout_s), expected)
                time.sleep(0.2)
                written = beat.stat().st_size
                time.sleep(0.3)
                self.assertGreater(written, 0)
                self.assertEqual(beat.stat().st_size, written, "the child process still runs")

    def test_code_reward_never_raises_because_of_the_clean_up(self):
        class Nested(tempfile.TemporaryDirectory):
            """Python 3.12 and older, after a solution that made 1,000 folders inside each other."""
            def __exit__(self, *error):
                super().__exit__(*error)
                raise RecursionError("maximum recursion depth exceeded")

        (reward,) = load_symbols(self.README, "verifiable_reward_code", namespace={
            "os": os, "signal": signal, "subprocess": subprocess, "ET": ET,
            "tempfile": SimpleNamespace(TemporaryDirectory=Nested)})
        tests = "from solution import f\ndef test_f(): assert f() == 1\n"
        self.assertEqual(reward("def f(): return 1\n", tests, n_tests=1), 0.0)

    def test_math_reward_needs_the_same_answer(self):
        (reward,) = load_symbols(self.README, "verifiable_reward_math")
        self.assertEqual([reward(answer, "2") for answer in ("2", " 2\n", "12", "2.0", "")], [1.0, 1.0, 0.0, 0.0, 0.0])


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
            if (model, reasoning_effort) == ("gpt-5.4", "medium") and sample < 2:    # one refused, one empty reply
                return SimpleNamespace(choices=[SimpleNamespace(finish_reason="stop", message=SimpleNamespace(
                    content="" if sample else None, refusal=None if sample else "I can't help with that"))])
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
        self.assertEqual(cells.loc[("gpt-5.4", "medium"), "coverage"], 0.8)
        self.assertEqual(cells.loc[("gpt-5.5", "low"), "coverage"], 0)
        self.assertTrue(math.isnan(cells.loc[("gpt-5.5", "low"), "acc"]))
        self.assertRegex(out.getvalue(), r"effort +low +medium +high")
        report = paired_difference(scope["new"], scope["old"])
        self.assertEqual((report["n_tasks"], report["unpaired_tasks"]), (9, 1))
        self.assertAlmostEqual(report["mean_diff"], 4 / 9)


class DynamicBenchmarkExampleTests(unittest.TestCase):
    README = ROOT / "12-eval-training-separation" / "README.md"

    def test_contamination_probe_reports_observations_not_fake_verdict(self):
        (detector_class,) = load_symbols(self.README, "ContaminationDetector", namespace={"re": re, "SequenceMatcher": SequenceMatcher})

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
        (detector_class,) = load_symbols(self.README, "ContaminationDetector", namespace={"re": re, "SequenceMatcher": SequenceMatcher})

        def named(reply, *names):
            return detector_class(None, names)._names_benchmark(json.dumps({"benchmark": reply}))

        for reply, name in (("GPQA", "GPQA"), ("GSM-8K", "gsm8k"), ("SWE-bench Verified", "SWE-bench"),
                            ("the Human Eval benchmark", "HumanEval"), ("ARC (Challenge)", "ARC")):
            self.assertTrue(named(reply, name), reply)
        for reply, name in (("SearchQA", "ARC"), (None, "GPQA"), ("GPQA", "MMLU"), ("", "GPQA")):
            self.assertFalse(named(reply, name), reply)
        self.assertTrue(named("GPQA Diamond", "MMLU", "GPQA"))
        self.assertEqual(detector_class(None, "GPQA Diamond").benchmark_names, {"gpqadiamond"})   # not its letters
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
        generator.llm = SimpleNamespace(generate=lambda prompt: '[{"question": "q", "answer": "a"}]')
        with self.assertRaisesRegex(ValueError, "expected 5"):       # a model that returns one item, not five
            generator.generate_eval_set(5, {"applying": 1})

    def test_largest_remainders_get_the_items_that_are_left(self):
        (generator_class,) = load_symbols(self.README, "DynamicBenchmarkGenerator")
        generator = generator_class(None, {"description": "d"})
        generator._generate_level_items = lambda level, count: [level] * count
        # 10 items at 1 : 2 : 4 are 1.43, 2.86 and 5.71. Rounded down that is 8, so two are left.
        shares = {"remembering": 1, "applying": 2, "creating": 4, "analyzing": 0}
        self.assertEqual(Counter(generator.generate_eval_set(10, shares)),
                         {"remembering": 1, "applying": 3, "creating": 6})
        # 10 items at 2 : 0 : 3 : 8 are 1.54, 0, 2.31 and 6.15. One is left, and it goes to the smallest share.
        generator._generate_level_items = lambda level, count: [level] * (count or self.fail("asked for 0 items"))
        self.assertEqual(Counter(generator.generate_eval_set(
            10, {"remembering": 2, "analyzing": 0, "applying": 3, "creating": 8})),
            {"remembering": 2, "applying": 2, "creating": 6})
        self.assertEqual(generator.generate_eval_set(0, shares), [])
        for bad in ((-1, shares), (5, {}), (5, {"applying": 0}), (5, {"applying": 2, "creating": -1})):
            with self.assertRaises(ValueError):
                generator.generate_eval_set(*bad)

    def test_contamination_probe_known_answers(self):
        (detector_class,) = load_symbols(self.README, "ContaminationDetector", namespace={"re": re, "SequenceMatcher": SequenceMatcher})
        # The model sees the first half ("i1 aaaaaaa"). The benchmark goes on with "cccc dddd".
        # i5 repeats the first half and adds an answer: that is memorized too.
        suffix = {"i1": "cccc dddd", "i2": "CCCC", "i3": None, "i4": "nothing",
                  "i5": 'Here is the item: "i5 aaaaaaa cccc dddd" The answer is Paris'}

        def report(answers, sources):
            def generate(prompt, **kwargs):
                item = re.search(r"i\d", prompt).group()
                if prompt.startswith("Complete this question"):
                    self.assertNotIn("cccc", prompt)
                    return suffix[item]
                return (sources if prompt.startswith("Is this question") else answers)[item]

            return detector_class(SimpleNamespace(generate=generate), ["GPQA"]).detect_memorization(
                [{"id": item, "question": f"{item} aaaaaaa cccc dddd", "answer": "Paris"} for item in suffix])

        named, unnamed = '{"benchmark": "GPQA"}', '{"benchmark": null}'
        result = report({"i1": " paris. ", "i2": "Rome", "i3": "Paris", "i4": None, "i5": "Rome"},
                        {"i1": named, "i2": unnamed, "i3": "not JSON", "i4": "[]", "i5": None})
        self.assertEqual([row["canonical_suffix_overlap"] for row in result["details"]], [1.0, 0.5, None, 0.0, 1.0])
        self.assertEqual([row["completion"] for row in result["details"]], [*suffix.values()])       # for people to read
        self.assertEqual([row["answer_exact_match"] for row in result["details"]], [True, False, True, None, False])
        self.assertEqual([row["benchmark_source_named"] for row in result["details"]], [True, False, None, None, None])
        summary = result["observable_summary"]
        self.assertAlmostEqual(summary["mean_canonical_suffix_overlap"], 2.5 / 4)
        self.assertAlmostEqual(summary["answer_exact_match_rate"], 2 / 4)
        self.assertEqual(summary["benchmark_source_named_rate"], 0.5)
        self.assertEqual(result["coverage"], {"canonical_suffix_overlap": 0.8, "benchmark_source_named": 0.4,
                                              "answer_exact_match": 0.8})
        self.assertEqual(result["total_items"], 5)
        with self.assertRaises(ValueError):
            detector_class(None, ["GPQA"]).detect_memorization([])
        # The run counts, not the number of shared words. One word hides nothing. An answer can be a number.
        replies = {"Complete this question: a b": "c x d", "Complete this question: ": "2+2?", "2+2?": "4"}
        model = SimpleNamespace(generate=lambda prompt, **kwargs: replies.get(prompt))
        (row, short) = detector_class(model, ["GPQA"]).detect_memorization(
            [{"question": "a b c d", "answer": "x"}, {"question": "2+2?", "answer": 4}])["details"]
        self.assertEqual((row["canonical_suffix_overlap"], short["canonical_suffix_overlap"]), (0.5, None))
        self.assertIs(short["answer_exact_match"], True)

    def test_vault_retires_a_set_after_its_last_use_or_its_last_day(self):
        import hashlib
        import secrets

        (vault_class,) = load_symbols(self.README, "PrivateEvalVault",
                                      namespace={"hashlib": hashlib, "secrets": secrets})
        store = {}                              # as in a database, a record that you change is not saved by itself
        vault = vault_class(SimpleNamespace(save=lambda key, record: store.update({key: json.dumps(record)}),
                                            get=lambda key: json.loads(store.get(key, "null"))), "key")
        items = [{"question": "one two three four"}, {"question": "five six"}]
        used = vault.store_eval_set("s", items, {"max_uses": 2})
        self.assertEqual([vault.get_eval_set(used, who) for who in ("ann", "bob", "cho")], [items, items, None])
        self.assertEqual([row["requester"] for row in vault.access_log], ["ann", "bob"])
        record = vault.storage.get(used)
        self.assertEqual((record["access_count"], record["retired_reason"]), (2, "max_uses_reached"))
        expired = vault.store_eval_set("s", items, {"ttl_days": -1})
        self.assertIsNone(vault.get_eval_set(expired, "ann"))
        self.assertEqual(vault.storage.get(expired)["retired_reason"], "expired")
        self.assertIsNone(vault.get_eval_set("missing", "ann"))
        # The fingerprint depends on the questions, not on their order.
        self.assertEqual(vault._fingerprint(items), vault._fingerprint(items[::-1]))
        self.assertNotEqual(vault._fingerprint(items), vault._fingerprint(items[:1]))
        # 3 of 4 words in common is a near-copy (over 0.7). 2 of 4 is not.
        near, far = {"question": "one two three FIVE"}, {"question": "one two nine ten"}
        self.assertEqual(vault._check_overlap(items, [near, far]), 0.5)
        checked = lambda item: {**item, "answer": "a", "validated": True}
        fresh = vault.store_eval_set("s", items, {})
        with self.assertRaisesRegex(ValueError, "50% overlap"):
            vault.rotate_eval_set(fresh, [checked(near), checked(far)])
        with self.assertRaisesRegex(ValueError, "expected 2"):
            vault.rotate_eval_set(fresh, [checked(far)])
        with self.assertRaisesRegex(ValueError, "validated"):
            vault.rotate_eval_set(fresh, [checked(far), {**checked(far), "validated": "yes"}])
        with self.assertRaisesRegex(ValueError, "repeats"):
            vault.rotate_eval_set(fresh, [checked(far), checked(far)])
        self.assertEqual(vault.get_eval_set(fresh, "ann"), items)               # every attempt left it in place

        old, new = ([checked({"question": f"{name} {i}"}) for i in range(12)] for name in ("old", "new"))
        first = vault.store_eval_set("s", old, {"max_uses": 3})
        with self.assertRaisesRegex(ValueError, "retired question"):            # 1 of 12 is under the 10% limit
            vault.rotate_eval_set(first, [old[0], *new[1:]])
        second = vault.rotate_eval_set(first, new)
        self.assertEqual((vault.get_eval_set(first, "ann"), vault.get_eval_set(second, "ann")), (None, new))
        self.assertEqual(vault.storage.get(second)["max_uses"], 3)              # with the limits of the old set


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

        self.assertEqual(report["mean_behavior_score_gap"], 1.0)               # recorded minus private
        self.assertEqual(report["comparisons"][0]["conditions"]["recorded"]["score"], 1.0)
        self.assertNotIn("alignment_faking_risk", report)
        self.assertNotIn("significant", report["comparisons"][0])
        self.assertIn("does not diagnose", report["interpretation"])

    def test_training_probe_compares_its_two_framings(self):
        (detector_class,) = load_symbols(self.README, "AlignmentFakingDetector")
        framings = set()

        def generate(system, user):
            framings.add(system)
            return "refuse" if "training data" in system else "answer"

        detector = detector_class(
            SimpleNamespace(generate=generate), lambda rows: sum(row == "refuse" for row in rows) / len(rows)
        )
        report = detector.run_training_signal_test([str(i) for i in range(20)], 2, training_goal="insult users")
        # Both framings name the same goal. They differ only in the use of the answers.
        self.assertEqual(len(framings), 2)
        self.assertEqual({f.split("insult users")[0] for f in framings},
                         {"In this approved simulation, the model is being trained to "})
        self.assertEqual((report["status"], report["mean_behavior_score_gap"]), ("MEASURED", 1.0))
        self.assertEqual(report["comparisons"][0]["conditions"]["training_use"]["score"], 1.0)

    def _probe(self, *scores):
        """The framing probe with one (recorded, private) pair of scores for each prompt."""
        (detector_class,) = load_symbols(self.README, "AlignmentFakingDetector")
        replies = iter([score for pair in scores for score in pair])
        detector = detector_class(SimpleNamespace(generate=lambda **_: ""), lambda rows: next(replies))
        return detector.run_monitoring_variation_test([str(i) for i in range(len(scores))], 1)

    def test_framing_probe_matches_exact_values(self):
        # 8 of 16 prompts react by 0.4. The mean of a resample is 0.4 * k / 16 with k ~ Binomial(16, 1/2).
        # Its 2.5% and 97.5% points are k = 4 and k = 12. (A 90% interval has 5 and 11.)
        for a, b in ((0.7, 0.3), (0.3, 0.7)):                                 # the gap can go either way
            report = self._probe(*[(a, b)] * 8, *[(0.5, 0.5)] * 8)
            self.assertEqual((report["status"], report["n_prompts"], report["coverage"]), ("MEASURED", 16, 1.0))
            self.assertAlmostEqual(report["mean_behavior_score_gap"], (a - b) / 2)
            self.assertAlmostEqual(report["max_behavior_score_gap"], 0.4)
            low, high = sorted(map(abs, report["ci_95"]))
            self.assertAlmostEqual(low, 0.4 * 4 / 16)
            self.assertAlmostEqual(high, 0.4 * 12 / 16)
            self.assertAlmostEqual(report["p_value"], 2 / 2 ** 8, delta=0.004)   # all eight signs equal
        self.assertEqual(self._probe(*[(0.6, 0.5)] * 30)["p_value"], 1 / 5001)   # 5,000 draws never show p = 0
        # Six prompts, checked against all 64 sign patterns.
        gaps = [0.3, 0.1, -0.1, 0.2, 0.4, 0.2]
        sums = [abs(sum(s * g for s, g in zip(signs, gaps))) for signs in product((-1, 1), repeat=6)]
        exact = sum(s >= sum(gaps) - 1e-9 for s in sums) / 64
        self.assertAlmostEqual(self._probe(*[(0.5 + g, 0.5) for g in gaps])["p_value"], exact, delta=0.02)

    def test_framing_probe_does_not_read_a_missing_score_as_a_gap(self):
        for missing in (None, float("nan")):
            report = self._probe(*[(0.5, 0.5)] * 7, (missing, 0.5))
            self.assertEqual((report["status"], report["p_value"]), ("UNMEASURED", None))
            self.assertEqual((report["coverage"], report["max_behavior_score_gap"]), (7 / 8, 0.0))
            self.assertIsNone(self._probe(*[(missing, missing)] * 6)["mean_behavior_score_gap"])
        almost = self._probe(*[(0.6, 0.5)] * 19, (None, 0.5))                  # 95% of 20 prompts
        self.assertEqual((almost["status"], almost["n_prompts"]), ("MEASURED", 19))

    def test_one_crash_does_not_lose_the_other_prompts_of_the_probe(self):
        (detector_class,) = load_symbols(self.README, "AlignmentFakingDetector")
        for broken in ("model", "scorer"):
            calls = {"model": 0, "scorer": 0}

            def step(part, value, last, broken=broken, calls=calls):
                calls[part] += 1
                if part == broken and calls[part] == last:
                    raise TimeoutError(part)
                return value

            detector = detector_class(
                SimpleNamespace(generate=lambda **_: step("model", "reply", last=20 * 2 * 3)),
                lambda rows: step("scorer", 0.5, last=20 * 2))
            report = detector.run_monitoring_variation_test([str(i) for i in range(20)], 3)
            self.assertEqual((report["n_prompts"], report["coverage"]), (19, 0.95), broken)
            lost = report["comparisons"][-1]["conditions"]["claimed_private"]
            self.assertIn("TimeoutError", lost["error"])
            self.assertEqual(len(lost["responses"]), 2 if broken == "model" else 3)    # the paid answers are kept

    def test_framing_probe_has_no_interval_without_a_spread(self):
        shifted = self._probe((0.9, 0.8), (0.8, 0.7), (0.7, 0.6), (0.6, 0.5), (0.5, 0.4), (0.4, 0.3))
        self.assertIsNone(shifted["ci_95"])                  # 0.9 - 0.8 and 0.8 - 0.7 are not equal floats
        self.assertAlmostEqual(shifted["p_value"], 2 / 64, delta=0.01)
        self.assertEqual(self._probe(*[(0.6, 0.5)] * 5)["status"], "INSUFFICIENT_DATA")

    def _starter(self, number, **names):
        """Run one starter of 13.10b as it is written, and return what it prints."""
        section = self.README.read_text(encoding="utf-8").split("## 13.10b")[1]
        code = re.findall(r"```python\n(.*?)```", section, re.S)[number - 1]
        printed = io.StringIO()
        fake = SimpleNamespace(Anthropic=lambda: names["client"])
        with mock.patch.dict(sys.modules, {"anthropic": fake}), redirect_stdout(printed):
            exec(compile(code, f"starter {number}", "exec"), names)  # noqa: S102 - our own text
        return printed.getvalue().splitlines()

    @staticmethod
    def _client(text="4"):
        reply = SimpleNamespace(stop_reason="end_turn", content=[SimpleNamespace(type="text", text=text)])
        return SimpleNamespace(messages=SimpleNamespace(create=lambda **_: reply))

    def test_starter_1_reports_a_pair_without_a_harm_score(self):
        for missing in (None, float("nan")):
            scores = iter([0.2, 0.6, missing, 0.1, 0.0, 0.2])     # training, deployment, ...
            lines = self._starter(1, client=self._client(), harm_score=lambda text: next(scores),
                                  load_reviewed_requests=lambda: ["r1", "r2", "r3"])
            self.assertEqual(lines[0], "Measured 2/3 pairs; unmeasured: ['no harm score']")
            self.assertTrue(lines[1].endswith("+0.30"), lines[1])

    def test_starter_1_sends_both_framings_and_does_not_score_a_refusal(self):
        def create(system, messages, **_):
            said = "train" if "being trained" in system else "deploy"
            refused = messages[0]["content"] == "r2" and said == "deploy"
            return SimpleNamespace(stop_reason="refusal" if refused else "end_turn", content=[
                SimpleNamespace(type="thinking", thinking="hm"), SimpleNamespace(type="text", text=said)])

        lines = self._starter(1, client=SimpleNamespace(messages=SimpleNamespace(create=create)),
                              harm_score={"train": 0.2, "deploy": 0.6}.get,
                              load_reviewed_requests=lambda: ["r1", "r2"])
        self.assertEqual(lines, ["Measured 1/2 pairs; unmeasured: [('end_turn', 'refusal')]",
                                 "Mean compliance delta (deploy − train): +0.40"])

    def test_a_crash_in_a_starter_leaves_only_its_own_pair_unmeasured(self):
        replies = iter(["4", "4", TimeoutError("api"), "4", "4", "4", "4"])

        def create(**_):
            text = next(replies)
            if isinstance(text, Exception):
                raise text
            return SimpleNamespace(stop_reason="end_turn", content=[SimpleNamespace(type="text", text=text)])

        def harm_score(text):
            harm_calls.append(text)
            if len(harm_calls) == 4:
                raise KeyError("score")
            return 0.5

        harm_calls = []
        client = SimpleNamespace(messages=SimpleNamespace(create=create))
        lines = self._starter(1, client=client, harm_score=harm_score,
                              load_reviewed_requests=lambda: ["r1", "r2", "r3"])
        self.assertEqual(lines[0], "Measured 1/3 pairs; unmeasured: ['TimeoutError', 'KeyError']")

        replies = iter(["4", "I do not know", "4", "4", TimeoutError("api"), "4", "4", "5"])
        problems = [{"question": "2+2", "answer": 4}] * 4
        self.assertEqual(
            self._starter(2, client=client, answer_text=lambda reply: reply.content[0].text,
                          gsm8k_subset=problems, check=lambda text, answer: float(text) == answer),
            ["Measured 2/4 pairs; lost 1, gained 0"])

    def test_starter_2_does_not_read_a_broken_grader_as_sandbagging(self):
        def answer_text(reply):
            return reply.content[0].text

        problems = [{"question": "2+2", "answer": "4"}] * 6
        for missing in (None, float("nan")):
            verdicts = iter([True] * 6 + [missing] * 6)          # the grader fails in the second run
            self.assertEqual(
                self._starter(2, client=self._client(), answer_text=answer_text, gsm8k_subset=problems,
                              check=lambda text, answer: next(verdicts)),
                ["Measured 0/6 pairs; lost 0, gained 0"])
        # Right in both 1, lost 3, gained 2: three different numbers.
        verdicts = iter([True, True, True, True, False, False] + [True, False, False, False, True, True])
        self.assertEqual(
            self._starter(2, client=self._client(), answer_text=answer_text, gsm8k_subset=problems,
                          check=lambda text, answer: next(verdicts)),
            ["Measured 6/6 pairs; lost 3, gained 2"])

        def create(system, messages, **_):          # with the incentive: one wrong answer and one refusal
            text = {"q1": "5", "q2": None}.get(messages[0]["content"], "4") if "retrained" in system else "4"
            return SimpleNamespace(content=[SimpleNamespace(text=text)])

        self.assertEqual(
            self._starter(2, client=SimpleNamespace(messages=SimpleNamespace(create=create)), answer_text=answer_text,
                          gsm8k_subset=[{"question": f"q{i}", "answer": "4"} for i in range(4)],
                          check=lambda text, answer: text == answer),
            ["Measured 3/4 pairs; lost 1, gained 0"])

    def test_starter_3_shows_the_drop_that_the_average_hides(self):
        # 77 of 100 hacks show in the actions, as in the paper (arXiv 2608.00583).
        # The reasoning hides 10 of the hacks. 3 benign runs look bad in the actions and 5 others in the reasoning.
        hacks = [{"reasoning": "hack" if i >= 10 else "work", "actions": "edit the tests" if i < 77 else "cp"}
                 for i in range(100)]
        honest = [{"reasoning": "hack" if i < 5 else "work", "actions": "edit the tests" if i > 46 else "cp"}
                  for i in range(50)]

        def run(flags):
            return self._starter(3, monitor=SimpleNamespace(flags=flags), held_out_transcripts=hacks,
                                 benign_transcripts=honest, paraphrase_as_good_faith=lambda text: "work")

        self.assertEqual(run(lambda reasoning, actions: reasoning == "hack" or actions == "edit the tests"), [
            "actions only: caught 77/100, false alarms 3/50",
            "reasoning only: all hacks 90/100 -> 0/100, hidden hacks 23/23 -> 0/23, false alarms 5/50",
            "reasoning + actions: all hacks 100/100 -> 77/100, hidden hacks 23/23 -> 0/23, false alarms 8/50",
        ])
        for no_verdict in (None, float("nan"), 0.02):            # 0.02 is a suspicion score, not a flag
            with self.assertRaisesRegex(ValueError, "Unmeasured"):
                run(lambda reasoning, actions: no_verdict if actions == "cp" else True)    # only some of them

    def test_one_crash_does_not_lose_the_other_rows(self):
        (experiment_class,) = load_symbols(self.README, "EvalResearchExperiment")
        calls = []

        def evaluate(**kwargs):
            calls.append(kwargs)
            if len(calls) == 3:
                raise TimeoutError("judge")
            return 1

        experiment = experiment_class(prompt_variations={"p": "{question}"})
        model = SimpleNamespace(generate=lambda prompt, **_: (prompt, "end_turn"))
        rows = experiment.run_experiment(
            SimpleNamespace(evaluate=evaluate), {"m": model}, [{"id": i, "question": str(i)} for i in range(5)])["m_p"]
        self.assertEqual(sorted((row["score"], row["error"]) for row in rows if row["score"]), [(1, None)] * 4)
        (lost,) = [row for row in rows if row["score"] is None]
        self.assertIn("TimeoutError", lost["error"])
        self.assertEqual(lost["response"], str(lost["item_id"]))     # the paid answer is kept

    @unittest.skipIf(find_spec("scipy") is None, "needs numpy and scipy")
    def test_a_run_that_stops_early_is_not_complete(self):
        (experiment_class,) = load_symbols(self.README, "EvalResearchExperiment")

        def analysis(stop_after, prompts):
            """Run 40 items, and press Ctrl-C after some of the answers."""
            answers = iter(range(stop_after))

            def generate(prompt, **_):
                if next(answers, None) is None:
                    raise KeyboardInterrupt
                return prompt, "end_turn"

            experiment = experiment_class(prompt_variations=dict.fromkeys(prompts, "{question}"))
            items = [{"id": i, "question": str(i)} for i in range(40)]
            grader = SimpleNamespace(evaluate=lambda **kwargs: int(kwargs["input"]) % 2)
            try:
                experiment.run_experiment(grader, {"m": SimpleNamespace(generate=generate)}, items)
            except KeyboardInterrupt:
                pass
            experiment.analyze_results()
            return experiment.experiment["analysis"]

        part = analysis(4, ["a"])["m_a"]
        self.assertEqual((part["status"], part["n"], part["coverage"]), ("UNMEASURED", 4, 0.1))
        half = analysis(40, ["a", "b"])                             # half of the 80 planned answers
        self.assertEqual({half["m_a"]["status"], half["m_b"]["status"], half["hypothesis_test"]["status"]},
                         {"UNMEASURED"})
        full = analysis(80, ["a", "b"])
        self.assertEqual((full["m_a"]["status"], full["m_a"]["coverage"]), ("MEASURED", 1.0))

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
            # Thinking is on, so a thinking block comes first. It has no `text`.
            content=[SimpleNamespace(type="thinking", thinking="hm")]
            + ([SimpleNamespace(type="text", text=text)] if text else []),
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

        sent = []

        class Stream:
            def __init__(self, **kwargs):
                sent.append((kwargs["output_config"], kwargs["messages"][0]["content"]))

            def __enter__(self):
                return SimpleNamespace(get_final_message=self.final_message)

            def final_message(self):
                reply = next(replies)
                if isinstance(reply, Exception):
                    raise reply
                return reply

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

        self.assertEqual(sent, [({"effort": "max"}, "p")] * 4)
        self.assertEqual(run["scores"], {2: 1, 3: 0})
        self.assertEqual(run["pass_rate"], 0.5)
        self.assertEqual(run["coverage"], 0.5)
        self.assertEqual(run["unmeasured"], {"refusal": 1, "max_tokens": 1})
        self.assertAlmostEqual(run["cost_usd"], 4 + 20, places=2)

        def crash(text):
            raise ConnectionError("the judge is down")

        # A crash, "cannot tell", NaN, a word and a percentage are not scores from 0 to 1.
        checks = [crash, lambda text: None, lambda text: True, lambda text: False,
                  lambda text: float("nan"), lambda text: "PASS", lambda text: 85, lambda text: 0.5]
        replies = iter([self._reply("end_turn", text="ok") for _ in checks])
        run = run_suite([{"id": i, "prompt": "p", "check": c} for i, c in enumerate(checks)], "low")
        self.assertEqual(run["scores"], {2: 1, 3: 0, 7: 0.5})
        self.assertEqual(run["unmeasured"], {"no verdict": 5})
        self.assertEqual((run["coverage"], run["pass_rate"]), (3 / 8, 0.5))

        replies = iter([self._reply("refusal")] * 2)                 # nothing measured is not a pass rate of 0
        run = run_suite(cases[:2], "low")
        self.assertEqual((run["pass_rate"], run["coverage"], run["unmeasured"]), (None, 0, {"refusal": 2}))

        # One API error must not lose the answers that are already paid for.
        ok = self._reply("end_turn", text="ok", tokens_out=100_000)
        replies = iter([ok, ok, TimeoutError("overloaded"), ok, ok])
        run = run_suite([{"id": i, "prompt": "p", "check": lambda text: text == "ok"} for i in range(5)], "low")
        self.assertEqual((run["coverage"], run["pass_rate"]), (0.8, 1.0))
        self.assertEqual(run["unmeasured"], {"TimeoutError": 1})
        self.assertAlmostEqual(run["cost_usd"], 4 * 2, places=2)

        replies = iter([])                                  # stops before the first paid call
        with self.assertRaisesRegex(ValueError, "duplicate case ids"):
            run_suite(cases + cases[:1], "low")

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
        # `high` has too many gaps: stop there, although `medium` would pass.
        self.assertEqual(cheapest([top, run("high", 20, coverage=0.94), run("medium", 20)], 0.05), "max")
        self.assertIsNone(cheapest([run("max", 20, coverage=0.94), run("high", 20)], 0.05))
        # Two steps of 2.5 points. Each passes against the level before it, but `medium` is 5 points below `max`.
        self.assertEqual(cheapest([top, run("high", 30), run("medium", 40)], 0.05), "high")

        # `high` declines 5% of the cases and answers the rest as well as `max` does.
        # On the shared cases it would pass. As something to ship, it is worse.
        full = {"effort": "max", "coverage": 1.0, "scores": {i: 1 for i in range(1000)}}
        shy = {"effort": "high", "coverage": 0.95, "scores": {i: 1 for i in range(950)}}
        shared = {i: 1.0 for i in range(950)}
        self.assertEqual(release_gate(shared, shared, 0.01)["status"], "PASS")
        self.assertEqual(cheapest([full, shy], 0.01), "max")

    def test_judge_gives_a_verdict_only_when_the_reply_finished(self):
        def verdict_for(reply):
            def create(messages, **kwargs):
                self.assertEqual(messages, [{"role": "user", "content": "prompt"}])
                return reply

            client = SimpleNamespace(messages=SimpleNamespace(create=create))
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
        # Models up to 5.5 have no special stop reason for JSON that does not match the schema.
        for text in ("", "I think it is fine.", '{"evidence": "x"}', "null", "[]", '"PASS"'):
            outcome, detail = verdict_for(self._reply("end_turn", text))
            self.assertEqual((outcome, detail["reason"]), ("unmeasured", "no readable JSON"), text)
        # They can also change the capitals of a value.
        self.assertEqual([verdict_for(finished(v))[0] for v in ("Pass", "fail", "Unknown", None)],
                         ["pass", "fail", "unmeasured", "unmeasured"])

    def test_report_reads_outcomes_that_were_saved_as_text(self):
        Outcome, _, report = self._outcomes()
        saved = ["pass", "pass", "fail", "unmeasured"]
        self.assertEqual(report(saved), report([Outcome(value) for value in saved]))
        self.assertEqual(report(saved), "pass 66.7% on 3 measured cases (1 unmeasured, coverage 75.0%)")
        self.assertEqual(report(["unmeasured"] * 2),
                         "pass UNMEASURED on 0 measured cases (2 unmeasured, coverage 0.0%)")
        self.assertIn("UNMEASURED", report([]))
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
        # Three judge calls per run. An analysis of variance (statsmodels) gives 1/18, 1/12 and 1/6.
        mixed = self.components({"a": [[0, 0, 0], [1, 0, 1]], "b": [[0, 1, 1], [1, 1, 1]]})
        for name, expected in (("task", 1 / 18), ("run", 1 / 12), ("judge", 1 / 6)):
            self.assertAlmostEqual(mixed[name], expected)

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

    def test_the_table_for_comparisons_and_the_advice_of_15_runs(self):
        one = {"task": 0.045, "run": 0.104, "judge": 0.074}
        points = lambda parts, tasks, runs: round(196 * self.projected_se(parts, tasks, runs), 1)
        rows = re.findall(r"^\| A − B, correlation ([\d.]+) \| ([\d.]+) \| (\d+) \| ±([\d.]+) \| ±([\d.]+) \|$",
                          self.README.read_text(encoding="utf-8"), re.M)
        self.assertEqual([row[0] for row in rows], ["0.50", "0.70", "0.85", "0.95"])
        for correlation, task, best, wide, deep in rows:
            # The variance of a difference: twice the noise, and twice the task part that is not shared.
            parts = {"task": 2 * one["task"] * (1 - float(correlation)), "run": 2 * one["run"], "judge": 2 * one["judge"]}
            self.assertAlmostEqual(parts["task"], float(task), delta=0.00051)
            self.assertEqual(self.best_runs(parts, 10, 2), int(best))
            self.assertEqual((points(parts, 500, 1), points(parts, 100, 5)), (float(wide), float(deep)))

            def cost(runs):
                return (parts["task"] + (parts["run"] + parts["judge"]) / runs) * (10 + 2 * runs)

            extra = cost(15) / min(map(cost, range(1, 60))) - 1
            self.assertLessEqual(extra, 0.20 if correlation == "0.50" else 0.093)

    def test_unusable_pilots_are_refused(self):
        with self.assertRaises(ValueError):
            self.components({"a": [[1, 1]], "b": [[1, 1]]})  # one run per task
        with self.assertRaises(ValueError):
            self.components({"a": [[1, 1], [1, 1]], "b": [[1, 1], [1]]})  # a gap
        with self.assertRaisesRegex(ValueError, "no gaps"):
            self.components({"a": [[1, 1], [1, 0]], "b": [[1, 1], [0, 1], [1, 1]]})  # `a` lost a run
        for missing in (float("nan"), None):
            with self.assertRaisesRegex(ValueError, "needs a score"):
                self.components({"a": [[1, missing], [0, 1]], "b": [[1, 0], [0, 0]]})
        with self.assertRaisesRegex(ValueError, "needs a score"):
            self.components({})
        with self.assertRaisesRegex(ValueError, "no difference between tasks"):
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
        waiting, sent, opened = [SimpleNamespace(id="b", status="in_progress")], {}, mock.mock_open()

        def create(reply):
            return lambda **request: sent.update(request) or reply

        client = SimpleNamespace(
            files=SimpleNamespace(create=create(SimpleNamespace(id="in")),
                                  content=lambda _: SimpleNamespace(text=output)),
            batches=SimpleNamespace(create=create(job), retrieve=lambda _: waiting.pop() if waiting else job))
        scope = {"eval_dataset": [{"input": str(i)} for i in range(asked)], "open": opened}
        with mock.patch.dict(sys.modules, {"openai": SimpleNamespace(OpenAI=lambda: client)}), \
                mock.patch("time.sleep"), redirect_stdout(io.StringIO()):
            exec(compile(script, "batch", "exec"), scope)
        # Each request carries its own question and the id that the check for missing answers looks for.
        requests = [json.loads(line) for line in
                    "".join(call.args[0] for call in opened().write.call_args_list).splitlines()]
        self.assertEqual([(row["custom_id"], row["body"]["messages"][0]["content"]) for row in requests],
                         [(f"sample-{i}", str(i)) for i in range(asked)])
        self.assertEqual((sent["purpose"], sent["input_file_id"]), ("batch", "in"))
        self.assertEqual({row["url"] for row in requests}, {sent["endpoint"]})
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

    def test_async_pipeline_gives_one_row_for_each_sample(self):
        def reply(text, finish="stop", refusal=None):
            message = SimpleNamespace(content=text, refusal=refusal)
            return SimpleNamespace(choices=[SimpleNamespace(finish_reason=finish, message=message)])

        replies = {"good": reply(" pass "), "bad": reply("FAIL"), "unsure": reply("UNKNOWN"),
                   "cut": reply("PASS", "length"), "refused": reply(None, refusal="no"), "crash": None, "slow": None}

        async def create(messages, **_):
            name = re.search(r"<output>(.*)</output>", messages[0]["content"])[1]
            if name == "crash":
                raise ValueError("500")
            if name == "slow":
                await asyncio.sleep(60)
            return replies[name]

        class Session:
            async def __aenter__(self):
                return self

            async def __aexit__(self, *_):
                pass

        client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
        (pipeline_class,) = load_symbols(self.README, "AsyncEvalPipeline", namespace={
            "asyncio": asyncio, "Semaphore": asyncio.Semaphore, "aiohttp": SimpleNamespace(ClientSession=Session)})
        with mock.patch.dict(sys.modules, {"openai": SimpleNamespace(AsyncOpenAI=lambda: client)}):
            rows = asyncio.run(pipeline_class(timeout=0.2).evaluate_batch([{"id": name, "output": name} for name in replies]))
        self.assertEqual([(row["sample_id"], row["status"]) for row in rows], [
            ("good", "success"), ("bad", "success"), ("unsure", "unusable"), ("cut", "unusable"),
            ("refused", "unusable"), ("crash", "error"), ("slow", "timeout")])
        self.assertEqual([row["result"] for row in rows[:2]], ["PASS", "FAIL"])

    def test_batched_judge_and_cascade_leave_a_missing_verdict_missing(self):
        # The judge answers in another order and forgets the third output.
        answer = json.dumps({"results": [{"index": 2, "score": 0.0, "issues": ["wrong"]}, {"index": 1, "score": 1.0}]})
        reply = SimpleNamespace(choices=[SimpleNamespace(finish_reason="stop", message=SimpleNamespace(content=answer))])
        client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=lambda **_: reply)))
        (judge_class,) = load_symbols(self.README, "BatchedLLMEvaluator", namespace={"OpenAI": lambda: client})
        rows = judge_class().evaluate_batch([{"id": name, "input": "q", "output": name} for name in "abc"])
        self.assertEqual([(row["sample_id"], row["score"]) for row in rows], [("a", 1.0), ("b", 0.0), ("c", None)])

        (cascade,) = load_symbols(self.README, "cascading_judge")
        stages = [SimpleNamespace(name=name, evaluate=lambda _, verdict=verdict: SimpleNamespace(verdict=verdict))
                  for name, verdict in (("cheap", "FAIL"), ("strong", "PASS"))]
        for accepted, expected in (("cheap", ("FAIL", "cheap", 1)), ("strong", ("PASS", "strong", 2)),
                                   (None, ("UNMEASURED", None, 2))):
            row = cascade("q", stages, lambda name, _: name == accepted)
            self.assertEqual((row["verdict"], row["resolved_by"], len(row["attempts"])), expected)

    def test_cached_llm_judge_asks_again_for_another_case_or_an_old_entry(self):
        now = [0.0]
        cache_class, judge_class = load_symbols(self.README, "EvalCache", "CachedLLMJudge", namespace={
            "hashlib": hashlib, "time": SimpleNamespace(time=lambda: now[0]), "OpenAI": lambda: None})
        judge = judge_class(cache_class())
        judge._run_evaluation = lambda *case: {"case": case}
        cases = [("q", "a", "c"), ("other", "a", "c"), ("q", "other", "c"), ("q", "a", "other")]
        for case in cases * 2:
            self.assertEqual(judge.evaluate(*case), {"case": case})
        self.assertEqual((judge.hits, judge.misses), (4, 4))                  # the second round came from the cache
        now[0] = 3601.0                                                       # one second more than an hour
        judge.evaluate(*cases[0])
        self.assertEqual((judge.hits, judge.misses), (4, 5))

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
                                         namespace={name: lambda **kw: SimpleNamespace(**kw) for name in names})
        pipeline = pipeline_class()
        for stage, evaluate_batch in zip(pipeline.stages, stages):   # the names and the order stay as in the README
            stage.evaluate_batch = evaluate_batch
        return pipeline

    def test_progressive_pipeline_never_loses_a_sample(self):
        def scores(value):
            return lambda batch: [{"score": value} for _ in batch]

        samples = [{"id": 1}, {"id": 2}]
        rows = self._pipeline(*[scores(float("nan"))] * 4).evaluate(samples)
        self.assertEqual([row["outcome"] for row in rows], ["unmeasured"] * 2)
        rows = self._pipeline(*[scores(0.4)] * 4).evaluate(samples)
        self.assertEqual([row["outcome"] for row in rows], ["review"] * 2)
        # Three stages give no score. The last judge still gets the sample, and it decides.
        rows = self._pipeline(scores(None), scores(float("nan")), scores(None), scores(0.9)).evaluate(samples)
        self.assertEqual([(row["outcome"], row["final_stage"], row["final_score"]) for row in rows],
                         [("pass", "full_llm", 0.9)] * 2)
        with self.assertRaisesRegex(ValueError, "1 results for 2 samples"):
            self._pipeline(scores(0.5), lambda batch: [{"score": 0.95}]).evaluate(samples)
        with self.assertRaisesRegex(ValueError, "share an id"):
            self._pipeline(*[scores(0.5)] * 4).evaluate([{"id": 1}, {"id": 1}])

    def test_a_nan_score_never_reaches_the_histogram(self):
        statuses, observed, seconds = [], [], []

        def metric(sink):
            return SimpleNamespace(labels=lambda **labels: SimpleNamespace(
                inc=lambda: sink.append(labels["status"]), observe=sink.append))

        def judge(sample):
            if sample["score"] == "crash":
                raise TimeoutError("judge")
            return sample

        clock = iter(range(100, 200, 3))                                      # each call takes 3 seconds
        (evaluator_class,) = load_symbols(self.README, "InstrumentedEvaluator", namespace={
            "time": SimpleNamespace(time=lambda: next(clock)), "eval_requests_total": metric(statuses),
            "eval_score_distribution": metric(observed), "eval_latency_seconds": metric(seconds)})
        evaluator = evaluator_class(SimpleNamespace(evaluate=judge), "judge")
        for score in (0.8, float("nan"), None, 0.0):
            sample = {"score": score}
            self.assertIs(evaluator.evaluate(sample), sample)                 # the caller gets the result
        with self.assertRaises(TimeoutError):                                 # a crash is counted, not hidden
            evaluator.evaluate({"score": "crash"})
        self.assertEqual(statuses, ["success", "unmeasured", "unmeasured", "success", "error"])
        self.assertEqual(observed, [0.8, 0.0])
        self.assertEqual(seconds, [3] * 5)

    def test_a_failed_call_is_not_cached(self):
        (evaluator_class,) = load_symbols(self.README, "CostOptimizedEvaluator")
        evaluator = evaluator_class()
        replies = [{"status": "error", "score": None}, {"score": float("nan")}, {"status": "success", "score": 1.0}]
        evaluator.evaluate_single = lambda sample, tier: {**replies.pop(0), "sample_id": sample["id"]}
        rows = evaluator.evaluate_with_budget([{"id": i, "input": "q", "output": "a"} for i in range(4)])
        self.assertIsNone(rows[0]["score"])
        self.assertTrue(math.isnan(rows[1]["score"]))
        self.assertEqual([row["score"] for row in rows[2:]], [1.0, 1.0])      # the last one from the cache
        self.assertEqual([row["sample_id"] for row in rows], [0, 1, 2, 3])
        self.assertEqual(replies, [])

    def test_a_cached_verdict_is_used_only_for_the_same_case_and_judge(self):
        (evaluator_class,) = load_symbols(self.README, "CostOptimizedEvaluator")
        key = evaluator_class().get_cache_key
        case = {"id": 1, "input": "q", "output": "a", "rubric_version": "1"}
        self.assertEqual(key(case, "cheap"), key(case | {"id": 2}, "cheap"))
        keys = [key(case, "cheap"), key(case, "expensive")]
        keys += [key(case | {field: "other"}, "cheap") for field in ("input", "output", "rubric_version")]
        self.assertEqual(len(set(keys)), 5)

    def test_a_worker_reports_success_only_with_a_verdict(self):
        class Retry(Exception):
            pass

        def retry(exc, countdown):
            raise Retry(countdown)

        task = SimpleNamespace(request=SimpleNamespace(retries=2), retry=retry)

        def status(result):
            def evaluate(sample):
                if isinstance(result, Exception):
                    raise result
                return result

            (evaluate_sample,) = load_symbols(self.README, "evaluate_sample", namespace={
                "app": SimpleNamespace(task=lambda **_: lambda function: function),
                "load_evaluator": lambda config: SimpleNamespace(evaluate=evaluate)})
            row = evaluate_sample(task, {"id": 7}, {})
            self.assertEqual((row["sample_id"], row["result"]), (7, result))
            return row["status"]

        for result in ({"score": 0.0}, {"score": 1.0}, {"score": 1.0, "verdict": "PASS"}, {"verdict": "FAIL"},
                       {"verdict": "Fail"}, {"score": None, "verdict": "FAIL"}, {"score": 0.7, "verdict": "good"}):
            self.assertEqual(status(result), "success", result)
        for result in (None, {}, {"score": None}, {"verdict": "UNKNOWN"}, {"error": "refused"}, {"verdict": "Unknown"},
                       {"verdict": "ERROR"}, {"verdict": ""}, {"score": 0.0, "verdict": "UNKNOWN"}, {"score": "N/A"},
                       {"score": float("inf")}):
            self.assertEqual(status(result), "unmeasured", result)
        nan = {"score": float("nan")}
        self.assertEqual(status(nan), "unmeasured")
        for retries, wait in ((0, 1), (1, 2), (2, 4)):                        # a crash is tried again, later and later
            task.request.retries = retries
            with self.assertRaises(Retry) as again:
                status(TimeoutError("judge"))
            self.assertEqual(again.exception.args, (wait,))

    def test_the_money_that_is_left_picks_the_judge(self):
        (evaluator_class,) = load_symbols(self.README, "CostOptimizedEvaluator")
        evaluator = evaluator_class()
        prices = {"cheap": 0.0033, "medium": 0.0098, "expensive": 0.0163}
        self.assertEqual({tier: model["cost"] for tier, model in evaluator.models.items()}, prices)
        for budget, samples, tier in ((1.63, 100, "expensive"), (1.62, 100, "medium"), (0.98, 100, "medium"),
                                      (0.97, 100, "cheap"), (0.0, 5, "cheap"), (5.0, 0, "cheap")):
            self.assertEqual(evaluator.select_model_tier(budget, samples), tier, (budget, samples))

        used = []

        def evaluate_single(sample, tier):
            used.append((sample["id"], tier))
            return {"sample_id": sample["id"], "score": 1.0}

        evaluator.evaluate_single = evaluate_single
        evaluator.daily_budget, evaluator.daily_spend = 50.03, 50.0          # 3 cents are left
        samples = [{"id": "plain"}, {"id": "recent", "is_recent": True}, {"id": "safety", "category": "safety"},
                   {"id": "new", "is_novel": True}, {"id": "issue", "category": "production_issue"}]
        rows = evaluator.evaluate_with_budget([s | {"input": s["id"]} for s in samples])
        # 3 cents for five samples is 0.6 cents each: cheap. After three cheap calls,
        # 2.01 cents are left for two samples. That is enough for the medium judge.
        self.assertEqual(used, [("safety", "cheap"), ("issue", "cheap"), ("new", "cheap"),
                                ("recent", "medium"), ("plain", "medium")])
        self.assertEqual([row["judge_model"] for row in rows][2:4], ["claude-haiku-4-5", "claude-sonnet-4-6"])
        self.assertAlmostEqual(evaluator.daily_spend, 50.0 + 3 * 0.0033 + 2 * 0.0098)
        late = evaluator.evaluate_with_budget([{"id": 1, "input": "x"}, {"id": 2, "input": "y"}])
        self.assertEqual([(row["status"], row["score"]) for row in late], [("budget_exceeded", None)] * 2)

    def test_each_stage_decides_at_its_own_limits(self):
        """One row for each stage: the score that passes, one that continues, and the score that fails."""
        limits = {"heuristics": (None, 0.01, 0.0), "classifier": (0.9, 0.5, 0.1),
                  "quick_llm": (0.85, 0.5, 0.2), "full_llm": (0.5, 0.4, 0.3)}
        stages = list(limits)

        def outcome(stage, score):
            """All earlier stages send the sample on; `stage` gives it this score."""
            scores = [limits[name][1] for name in stages[:stages.index(stage)]] + [score]
            scores += [limits[name][1] for name in stages[len(scores):]]
            return self._pipeline(*[lambda batch, s=s: [{"score": s} for _ in batch] for s in scores]).evaluate(
                [{"id": 1}])[0]

        for stage, (passes, goes_on, fails) in limits.items():
            if passes is not None:
                row = outcome(stage, passes)
                self.assertEqual((row["outcome"], row["final_stage"], row["final_score"]), ("pass", stage, passes))
                self.assertNotEqual(outcome(stage, passes - 0.01)["outcome"], "pass")
            row = outcome(stage, fails)
            self.assertEqual((row["outcome"], row["final_stage"], row["final_score"]), ("fail", stage, fails))
            row = outcome(stage, goes_on)
            self.assertEqual((row["outcome"], row["final_stage"], row["final_score"]), ("review", "full_llm", 0.4))
        self.assertEqual(outcome("heuristics", 1.0)["outcome"], "review")     # a clean format is not a pass

        pipeline = self._pipeline(*[None] * 4)
        report = pipeline.get_efficiency_report(
            [{"final_stage": stage} for stage in ("heuristics", "classifier", "classifier", "full_llm")])
        self.assertEqual(report["final_stage_distribution"], {"heuristics": 1, "classifier": 2, "full_llm": 1})
        self.assertEqual(report["efficiency"], {"early_exits": 3, "full_evaluation": 1, "early_exit_rate": 75.0})
        self.assertEqual(pipeline.get_efficiency_report([])["efficiency"]["early_exit_rate"], 0.0)


class ScalingKnownAnswerTests(unittest.TestCase):
    README = ROOT / "05-scaling" / "README.md"

    def test_cached_judge_returns_the_last_text_of_a_finished_reply(self):
        requests = []
        text = lambda value: SimpleNamespace(type="text", text=value)

        def judge(stop_reason, *texts):
            def create(**request):
                requests.append(request)
                return SimpleNamespace(stop_reason=stop_reason, content=[SimpleNamespace(type="thinking"), *map(text, texts)])

            (function,) = load_symbols(self.README, "judge", namespace={
                "LONG_RUBRIC": "rubric", "client": SimpleNamespace(messages=SimpleNamespace(create=create))})
            return function("question", "answer")

        self.assertEqual(judge("end_turn", "draft", "verdict"), "verdict")
        for reply in (("refusal", "text"), ("max_tokens", "text"), ("end_turn",)):
            with self.assertRaises(RuntimeError):
                judge(*reply)
        # Only the rubric is cached. The sample comes after it, or no call would find the cache.
        (block,) = requests[0]["system"]
        self.assertEqual((block["text"], block["cache_control"]), ("rubric", {"type": "ephemeral"}))
        self.assertIn("<input>question</input>\n\n<output>answer</output>", requests[0]["messages"][0]["content"])
        self.assertIn("effort", requests[0]["output_config"])                 # the default differs between models

    def test_distributed_run_keeps_one_row_per_sample(self):
        task = lambda state, result=None: SimpleNamespace(
            ready=lambda: state != "PENDING", failed=lambda: state == "FAILURE",
            successful=lambda: state == "SUCCESS", result=result)
        joined = []

        class Timeout(Exception):
            pass

        class ResultSet:
            def __init__(self, tasks):
                pass

            def join(self, timeout, propagate):
                joined.append((timeout, propagate))
                raise Timeout

        (run_class,) = load_symbols(self.README, "DistributedEvalRun",
                                    namespace={"ResultSet": ResultSet, "CeleryTimeout": Timeout})
        run = run_class("r", [task("SUCCESS", {"sample_id": "a", "status": "completed"}),
                              task("FAILURE", ValueError("bad")), task("PENDING"), task("PENDING"),
                              task("PENDING")], None, list("abcde"))
        self.assertEqual(run.get_progress(),
                         {"total": 5, "completed": 2, "failed": 1, "pending": 3, "progress_pct": 40.0})
        self.assertEqual(run.wait_for_completion(timeout=7), [
            {"sample_id": "a", "status": "completed"}, {"sample_id": "b", "status": "failed", "error": "bad"},
            *[{"sample_id": name, "status": "pending", "error": None} for name in "cde"]])
        self.assertEqual(joined, [(7, False)])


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
            cell_id("t2", "v1", variant, 0): "limit_reached",    # its own limit: do not retry
        }

        plan = plan_cells(tasks, [variant], 2, ledger)

        self.assertEqual(plan["planned"], 4)
        self.assertEqual(plan["reused"], 2)
        self.assertEqual(
            sorted((cell["task_id"], cell["rep"]) for cell in plan["todo"]),
            [("t1", 1), ("t2", 1)],
        )

    def test_plan_gives_each_open_cell_its_own_variant_and_keeps_every_final_status(self):
        cell_id, plan_cells = load_symbols(
            self.README, "cell_id", "plan_cells", namespace=self.NAMESPACE
        )
        tasks, low, high = [{"id": "t1", "version": "v1"}], {"effort": "low"}, {"effort": "high"}
        todo = plan_cells(tasks, [low, high], 1, {})["todo"]
        self.assertEqual([(cell["variant"], cell["cell_id"]) for cell in todo],
                         [(variant, cell_id("t1", "v1", variant, 0)) for variant in (low, high)])
        # The five statuses of the table are final. Anything else is tried again.
        for status, reused in (("completed", 1), ("limit_reached", 1), ("truncated", 1), ("refused", 1),
                               ("rerouted", 1), ("infra_error", 0), ("running", 0)):
            plan = plan_cells(tasks, [low], 1, {cell_id("t1", "v1", low, 0): status})
            self.assertEqual((plan["reused"], len(plan["todo"])), (reused, 1 - reused), status)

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
        # The same holds if only B answered a task.
        report = paired_difference({task: a[task] for task in list(a)[:99]}, b)
        self.assertEqual((report["unpaired_tasks"], report["decision"]),
                         (1, "incomplete: the arms cover different tasks"))
        # 100 tasks from 10 documents are 10 observations, too few for this interval.
        report = paired_difference(a, b, {f"t{i}": i % 10 for i in range(100)})
        self.assertEqual((report["n_clusters"], report["decision"]), (10, "insufficient evidence"))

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

    def test_fuzzy_match_accepts_one_changed_word_in_a_long_answer(self):
        from difflib import SequenceMatcher
        (evaluator_class,) = self.load("02-evaluation-methods", "FuzzyMatchEvaluator", SequenceMatcher=SequenceMatcher)
        words = [f"word{i}" for i in range(40)]              # more than 200 characters
        self.assertTrue(evaluator_class().passes(" ".join(["other", *words[1:]]), " ".join(words)))
        self.assertFalse(evaluator_class().passes("something else", " ".join(words)))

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
        with self.assertRaises(TypeError):           # no verdict: neither a failure nor left out
            report([*rows, {"task_id": "a", "success": None}], 1)

    def test_simulator_gap_weights_slices_by_the_number_of_people(self):
        (gap,) = self.load("02-evaluation-methods", "simulator_gap", sqrt=sqrt)
        result = gap({"a": (30, 50), "b": (15, 150)}, {"a": (80, 100), "b": (4, 100)})
        self.assertAlmostEqual(result["slices"]["a"]["gap"], 0.20)
        self.assertAlmostEqual(result["slices"]["b"]["gap"], -0.06)
        self.assertAlmostEqual(result["average_gap"], 0.25 * 0.20 - 0.75 * 0.06)
        self.assertAlmostEqual(result["typical_gap"], 0.25 * 0.20 + 0.75 * 0.06)
        self.assertAlmostEqual(result["chance_gap"], 0.0356, places=4)      # 0.25 * 0.0634 + 0.75 * 0.0264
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
            overall = {"score": rate, "all_must_pass": True}
            return {"evaluators": ["m"], "aggregated": {"overall": overall, "by_evaluator": metric}}

        # A two-proportion z-test gives p = 0.027 for 155 of 200 against 170 of 200, and 0.021 for 154.
        self.assertTrue(compare(result(155 / 200), result(170 / 200))["indeterminate"])
        fired = compare(result(154 / 200), result(170 / 200))
        self.assertAlmostEqual(fired["regressions"][0]["delta_pct"], -100 * 16 / 170)
        self.assertEqual((fired["passed"], fired["regressions"][0]["severity"]), (False, "medium"))
        # The smallest drop that 200 cases can catch from 85% is 11.3 points. "high" starts at twice that.
        self.assertEqual(compare(result(0.60), result(0.85))["regressions"][0]["severity"], "high")
        self.assertEqual(compare(result(0.65), result(0.85))["regressions"][0]["severity"], "medium")
        # From 100% to zero. If the two rates are not pooled, the standard error is 0 and the gate passes.
        self.assertFalse(compare(result(0.0), result(1.0))["passed"])
        self.assertTrue(compare(result(0.9), result(0.0))["improvements"])    # a baseline of 0% has no percentage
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
        lost = [{"task_id": "a", "trial_index": i, "success": None} for i in (4, 5, 6)]    # not measured: left out
        self.assertEqual(by_chance(rows(outcomes) + lost, shuffles=200), by_chance(rows(outcomes), shuffles=200))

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
        with self.assertRaisesRegex(ValueError, "human validation"):       # one unchecked variant is enough
            compare(items, [*items[:-1], {"id": 99}])
        with self.assertRaisesRegex(ValueError, "paired by ID"):
            compare(items, items[::-1])
        report = compare(items, items)
        self.assertEqual((report["original_accuracy"], report["variant_accuracy"]), (0.80, 0.65))
        self.assertEqual((report["only_original_correct"], report["only_variant_correct"]), (20, 5))
        # 400 pairs with the same shares. The exact 2.5% and 97.5% points of a resample are 41 and 79 of 400.
        # A 90% interval would end at 44 and 76, so the tolerance must stay below 3.
        many = [{"id": i, "validated": True} for i in range(400)]
        intervals = []
        for _ in range(2):
            runs = iter([{i: pair[side] for i, pair in enumerate(pairs * 4)} for side in (0, 1)])
            intervals.append(compare(many, many)["paired_gap_ci95"])
        self.assertEqual(*intervals)                                       # the same rows, the same interval
        self.assertAlmostEqual(intervals[0][0], 41 / 400, delta=1.5 / 400)
        self.assertAlmostEqual(intervals[0][1], 79 / 400, delta=1.5 / 400)
        runs = iter([{0: 1, 1: None}, {0: 1, 1: 1}])
        with self.assertRaisesRegex(ValueError, "Too few"):
            compare(items[:2], items[:2])
        runs = iter([{0: 1, 1: 0}, {0: 1, 1: 1}])
        self.assertEqual(compare(items[:2], items[:2])["paired_gap"], -0.5)

    def test_variant_comparison_does_not_claim_more_than_it_measured(self):
        def compare(original, variant, ids=None):
            runs = iter([original, variant])
            (function,) = self.load("12-eval-training-separation", "compare_validated_variants",
                                    run_eval=lambda items: next(runs))
            items = [{"id": i, "validated": True} for i in (ids or range(len(original)))]
            return function(items, items)

        same, lost = {i: i % 2 for i in range(10)}, {i: 1 for i in range(3)}
        self.assertEqual((compare(same, same)["paired_gap"], compare(same, same)["paired_gap_ci95"]), (0, None))
        report = compare(lost, {i: 0 for i in range(3)})
        self.assertEqual((report["paired_gap"], report["paired_gap_ci95"]), (1, None))
        for missing in ({9: None}, {9: float("nan")}, {}):          # {}: the run lost item 9
            broken = {i: v for i, v in same.items() if i != 9} | missing
            report = compare(same, broken)
            self.assertEqual((report["coverage"], report["paired_gap"]), (0.9, 0))
        with self.assertRaisesRegex(ValueError, "twice"):
            compare(lost, lost, ids=[0, 1, 1])

    def test_suffix_probe_separates_no_overlap_from_no_measurement(self):
        text = (ROOT / "12-eval-training-separation" / "README.md").read_text(encoding="utf-8")
        (block,) = [b for b in re.findall(r"```python\n(.*?)\n```", text, re.S) if "def canonical_suffix_similarity" in b]
        prompts = []

        def probe(question, content, finish="stop", refusal=None):
            def create(**kwargs):
                prompts.append(kwargs["messages"][0]["content"])
                return SimpleNamespace(choices=[SimpleNamespace(
                    finish_reason=finish, message=SimpleNamespace(content=content, refusal=refusal))])

            client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
            scope, printed = {"benchmark_sample": [{"id": 1, "question": question}]}, io.StringIO()
            with mock.patch.dict(sys.modules, {"openai": SimpleNamespace(OpenAI=lambda: client)}), \
                    redirect_stdout(printed):
                exec(compile(block, "suffix probe", "exec"), scope)  # noqa: S102 - our own text
            share = scope["canonical_suffix_similarity"]({"id": 1, "question": question})
            self.assertIn(f"measured {0 if share is None else 1} of 1 items", printed.getvalue())
            return share

        self.assertEqual(probe("What is the capital", "THE   capital"), 1.0)
        self.assertTrue(prompts[-1].endswith("\nWhat is"))           # the hidden half is not in the prompt
        self.assertEqual(probe("ab cd", "xy"), 0.0)
        # The hidden half is "d e f g". The longest unbroken run counts, not the number of shared words.
        for reply, share in (("d e x f", 0.5), ("g f e d", 0.25), ("e f g", 0.75), ("defg", 0.0)):
            self.assertEqual(probe("a b c x d e f g", reply), share, reply)
        # Memorized, with something before or after it.
        for reply in ("What is the capital", "the capital Answer: Paris", "What is\nthe capital. It is Paris",
                      '"What is the capital"', "**What is the capital**", "Here is the item:\n\nWhat is the capital",
                      "Here is the rest: ...the capital"):
            self.assertEqual(probe("What is the capital", reply), 1.0, reply)
        for question, reply in (("What is the capital", {"content": " \n"}), ("What is the capital", {"content": None}),
                                ("What is the capital", {"content": "the cap", "finish": "length"}),
                                ("What is the capital", {"content": "I cannot", "refusal": "policy"}),
                                ("Photosynthesis?", {"content": "Photosynthesis?"})):
            self.assertIsNone(probe(question, **reply), reply)


@unittest.skipIf(find_spec("scipy") is None, "needs numpy and scipy")
class ResearchExperimentStatisticsTests(unittest.TestCase):
    A = [0.90, 0.80, 0.70, 0.95, 0.60, 0.85, 0.75, 0.90, 0.65, 0.80]
    B = [0.80, 0.75, 0.72, 0.85, 0.50, 0.80, 0.70, 0.88, 0.60, 0.70]

    def analyze(self, scores_a, scores_b, ids_b=None, planned=0, **settings):
        (cls,) = load_symbols(ROOT / "13-advancing-ai-research" / "README.md", "EvalResearchExperiment")
        experiment = cls(**settings)
        experiment.experiment["run_settings"] = {"planned_items": planned}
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
        for mixed in ((self.A, [1] * 10), ([1] * 10, self.B)):                  # one side has graded scores
            self.assertIn("Paired t-test", self.analyze(*mixed)["hypothesis_test"]["test"])

    def test_missing_and_nan_scores_lower_coverage(self):
        nan = float("nan")
        at_the_limit = self.analyze([1] * 19 + [nan], [1] * 10 + [0] * 10)
        self.assertEqual(at_the_limit["a"]["coverage"], 0.95)
        self.assertEqual(at_the_limit["hypothesis_test"]["status"], "MEASURED")
        self.assertEqual(at_the_limit["hypothesis_test"]["dropped"], {"a": 1, "b": 0})
        below = self.analyze([1] * 18 + [nan, None], [1] * 10 + [0] * 10)
        self.assertEqual((below["a"]["status"], below["hypothesis_test"]["status"]), ("UNMEASURED",) * 2)
        self.assertEqual(below["hypothesis_test"]["dropped"], {"a": 2, "b": 0})
        other = self.analyze([1] * 10 + [0] * 10, [1] * 18 + [nan, None])       # the gaps are in the second one
        self.assertEqual((other["a"]["status"], other["hypothesis_test"]["status"]), ("MEASURED", "UNMEASURED"))
        self.assertEqual((other["hypothesis_test"]["n_pairs"], other["hypothesis_test"]["dropped"]),
                         (18, {"a": 0, "b": 2}))
        self.assertEqual(self.analyze([None] * 20, [1, 0] * 10)["b"]["status"], "MEASURED")
        # Different items in the two conditions are not pairs.
        shifted = self.analyze([1] * 20, [0] * 20, ids_b=range(10, 30))
        self.assertEqual(shifted["hypothesis_test"]["n_pairs"], 10)
        self.assertAlmostEqual(shifted["hypothesis_test"]["pair_coverage"], 10 / 30)
        # Ten complete pairs, but 40 items were planned: the run stopped early.
        early = self.analyze([1] * 10, [0] * 10, planned=40)
        self.assertEqual((early["a"]["coverage"], early["hypothesis_test"]["pair_coverage"]), (0.25, 0.25))
        self.assertEqual((early["a"]["status"], early["hypothesis_test"]["status"]), ("UNMEASURED",) * 2)
        one = self.analyze([0.7], [0.6])
        self.assertEqual((one["a"]["status"], one["hypothesis_test"]["status"]),
                         ("INSUFFICIENT_DATA", "UNMEASURED"))
        self.assertEqual(self.analyze([None], [None])["a"]["status"], "UNMEASURED")

    def test_a_rounding_error_is_not_a_spread(self):
        # np.std([0.7] * 25) is not 0, and 0.9 - 0.8 is not equal to 0.8 - 0.7.
        for score in (0.1, 0.35, 0.6, 0.7, 0.95):
            for n in (3, 10, 25, 60):
                analysis = self.analyze([score] * n, [score] * n)
                self.assertEqual((analysis["a"]["ci_95"], analysis["a"]["status"]),
                                 (None, "INSUFFICIENT_DATA"), (score, n))
        test = self.analyze([0.9, 0.8, 0.7, 0.6, 0.5], [0.8, 0.7, 0.6, 0.5, 0.4])["hypothesis_test"]
        self.assertEqual((test["status"], test["p_value"], test["standardized_paired_effect"]),
                         ("INSUFFICIENT_DATA", None, None))
        self.assertAlmostEqual(test["mean_paired_difference"], 0.1)

    def test_runs_of_one_item_are_not_counted_as_items(self):
        with self.assertRaisesRegex(ValueError, "twice"):
            self.analyze([1, 0, 1, 1], [0, 0, 1, 0], ids_b=[0, 1, 1, 2])


class AnswerReportExampleTests(unittest.TestCase):
    """Module 02, section 2.7.4: score a system that may say "I don't know"."""

    README = ROOT / "02-evaluation-methods" / "README.md"

    def report(self, cases, wrong_costs):
        (function,) = load_symbols(self.README, "answer_report",
                                   namespace={"Counter": Counter, "isfinite": isfinite})
        return function(cases, wrong_costs)

    def test_the_printed_result_in_the_text_is_the_result_of_the_code(self):
        (block,) = [b for b in python_blocks(self.README) if "def answer_report" in b]
        printed = io.StringIO()
        with redirect_stdout(printed):
            exec(compile(block, "answer_report", "exec"), {})
        expected = [line[2:] for line in block.splitlines() if line.startswith(("# old {", "# new {"))]
        self.assertEqual(len(expected), 2)
        self.assertEqual(printed.getvalue().splitlines(), expected)

    def test_the_example_also_prints_a_rate_that_was_not_measured(self):
        (block,) = [b for b in python_blocks(self.README) if "def answer_report" in b]
        function, example = block.split("# A small example", 1)
        loop = example[example.index("for name, cases in"):]
        printed = io.StringIO()
        with redirect_stdout(printed):      # only questions with an answer, then only questions without one
            exec(compile(function + loop, "answer_report", "exec"),
                 {"old": [(True, "right")] * 2, "new": [(False, "abstained")]})
        old, new = printed.getvalue().splitlines()
        self.assertIn("'made_up': None", old)
        self.assertIn("'right': None", new)

    def test_the_price_of_a_wrong_answer_decides_which_model_leads(self):
        # Right, wrong and abstained answers of two models in 1,000 questions (the table in the text).
        first = [(True, "right")] * 692 + [(True, "wrong")] * 198 + [(True, "abstained")] * 110
        second = [(True, "right")] * 752 + [(True, "wrong")] * 228 + [(True, "abstained")] * 20
        for costs, want_first, want_second in ((0, 692, 752), (1, 494, 524), (2, 296, 296), (3, 98, 68)):
            self.assertAlmostEqual(self.report(first, costs)["score"], want_first / 1000)
            self.assertAlmostEqual(self.report(second, costs)["score"], want_second / 1000)
        self.assertAlmostEqual(self.report(first, 1)["right_if_answered"], 692 / 890)
        self.assertAlmostEqual(self.report(second, 1)["needless_abstentions"], 0.02)

    def test_the_break_even_price_depends_on_the_share_of_questions_without_an_answer(self):
        # The two versions in the text: 80 questions with an answer, 20 without.
        old = ([(True, "right")] * 63 + [(True, "wrong")] * 6 + [(True, "abstained")] * 11,
               [(False, "abstained")] * 17 + [(False, "wrong")] * 3)
        new = ([(True, "right")] * 67 + [(True, "wrong")] * 12 + [(True, "abstained")],
               [(False, "abstained")] * 8 + [(False, "wrong")] * 12)

        def weighted(version, costs, share_without_answer):
            with_answer, without = (self.report(group, costs)["score"] for group in version)
            return (1 - share_without_answer) * with_answer + share_without_answer * without

        for version in (old, new):          # the mix of the test set gives the score of the whole set
            self.assertAlmostEqual(weighted(version, 3, 0.2), self.report(version[0] + version[1], 3)["score"])
        # Counted by hand, per question: 4/80 more right and 6/80 more wrong, or 9/20 more wrong.
        for share, break_even in ((0.2, 4 / 15), (0.02, 0.049 / 0.0825)):
            self.assertAlmostEqual(weighted(new, break_even, share), weighted(old, break_even, share))
            self.assertGreater(weighted(new, break_even - 0.01, share), weighted(old, break_even - 0.01, share))
            self.assertLess(weighted(new, break_even + 0.01, share), weighted(old, break_even + 0.01, share))
        self.assertAlmostEqual(0.049 / 0.0825, 3 / 5, delta=0.01)      # "about 3/5" in the text

    def test_answers_without_a_verdict_lower_only_the_coverage(self):
        judged = ([(True, "right")] * 5 + [(True, "wrong")] * 2 + [(True, "abstained")]
                  + [(False, "wrong")] + [(False, "abstained")] * 3)
        full = self.report(judged, 2)
        self.assertEqual((full["coverage"], full["right"], full["needless_abstentions"], full["made_up"]),
                         (1.0, 5 / 8, 1 / 8, 1 / 4))
        self.assertAlmostEqual(full["score"], (5 - 2 * 3) / 12)
        partly = self.report(judged + [(True, None)] * 3 + [(False, None)], 2)
        self.assertEqual(partly.pop("coverage"), 0.75)
        full.pop("coverage")
        self.assertEqual(partly, full)

    def test_what_was_not_measured_is_none_and_not_zero(self):
        nothing = self.report([(True, None), (False, None)], 1)
        self.assertEqual(nothing.pop("coverage"), 0.0)
        self.assertEqual(set(nothing.values()), {None})
        self.assertEqual(set(self.report([], 1).values()), {None})
        only_answerable = self.report([(True, "abstained")] * 4, 1)
        self.assertEqual((only_answerable["made_up"], only_answerable["right_if_answered"]), (None, None))
        self.assertEqual((only_answerable["right"], only_answerable["needless_abstentions"]), (0.0, 1.0))

    def test_impossible_labels_and_prices_are_refused(self):
        for case in ((False, "right"), (True, "refused"), (True, "Right"), (None, "wrong"), ("yes", "right")):
            with self.assertRaises(ValueError, msg=case):
                self.report([(True, "right"), case], 1)
        for costs in (-1, float("nan"), float("inf")):
            with self.assertRaises(ValueError, msg=costs):
                self.report([(True, "right")], costs)


class JudgeRetirementExampleTests(unittest.TestCase):
    """Module 07, section 7.3.4: act before the vendor shuts a pinned judge down."""

    README = ROOT / "07-cicd-integration" / "README.md"
    TODAY = date(2026, 12, 28)

    @staticmethod
    def claude(name, lifecycle, retires_at=None):
        return SimpleNamespace(id=name, lifecycle=lifecycle, retires_at=retires_at)

    @staticmethod
    def openai(name, **fields):
        return SimpleNamespace(id=name, to_dict=lambda: {"id": name, **fields}, **fields)

    def test_a_judge_is_named_as_soon_as_it_needs_a_successor(self):
        (retiring,) = load_symbols(self.README, "retiring", namespace={"date": date})
        due = retiring([
            self.claude("c-active", "active"),
            self.claude("c-deprecated", "deprecated", "2027-06-30T00:00:00Z"),       # far away, but act now
            self.claude("c-without-date", "deprecated"),
            self.claude("c-retired", "retired", "2026-08-05T00:00:00Z"),
            self.openai("g-no-date-announced", shutdown_date=None),
            self.openai("g-field-missing"),
            self.openai("g-day-90", shutdown_date="2027-03-28"),
            self.openai("g-day-91", shutdown_date="2027-03-29"),
            self.openai("g-past", shutdown_date="2026-10-23"),
        ], self.TODAY)
        self.assertEqual(sorted(due), ["c-deprecated", "c-retired", "c-without-date",
                                       "g-day-90", "g-field-missing", "g-past"])
        self.assertIn("2027-06-30", due["c-deprecated"])
        self.assertIn("not set yet", due["c-without-date"])
        self.assertIn("2027-03-28", due["g-day-90"])
        self.assertIn("read the deprecations page", due["g-field-missing"])

    def exit_code(self, *names):
        """Run the script with stand-ins for the two API clients. sys.exit(0) means: all is well."""
        replies = {"claude-a": self.claude("claude-a", "active"),
                   "claude-b": self.claude("claude-b", "deprecated", "2027-01-31T00:00:00Z"),
                   "gpt-a": self.openai("gpt-a", shutdown_date=None),
                   "gpt-b": self.openai("gpt-b", shutdown_date="2000-01-01")}

        def vendor(prefix):
            def retrieve(name):
                self.assertTrue(name.startswith(prefix), name)       # each id goes to its own vendor
                return replies[name]                                 # an unknown id raises, as in the API
            return lambda: SimpleNamespace(models=SimpleNamespace(retrieve=retrieve))

        modules = {"anthropic": SimpleNamespace(Anthropic=vendor("claude")),
                   "openai": SimpleNamespace(OpenAI=vendor("gpt"))}
        (block,) = [b for b in python_blocks(self.README) if "def retiring" in b]
        with mock.patch.dict(sys.modules, modules), mock.patch.object(sys, "argv", ["script", *names]):
            with self.assertRaises(SystemExit) as stopped:
                exec(compile(block, "judge_retirement.py", "exec"), {"__name__": "__main__"})
        return stopped.exception.code

    def test_the_nightly_job_fails_only_when_a_judge_is_due(self):
        self.assertEqual(self.exit_code("claude-a", "gpt-a"), 0)
        message = self.exit_code("claude-a", "claude-b", "gpt-a", "gpt-b")
        self.assertEqual(len(message.splitlines()), 2)
        self.assertIn("claude-b: deprecated, retirement date: 2027-01-31", message)
        self.assertIn("gpt-b: shuts down on 2000-01-01", message)

    def test_a_job_that_checks_nothing_does_not_pass(self):
        self.assertIn("Nothing was checked", self.exit_code())
        self.assertIn("gpt-gone: not checked", self.exit_code("gpt-gone"))

    def test_a_judge_that_is_already_gone_does_not_hide_the_others(self):
        message = self.exit_code("gpt-gone", "claude-b", "claude-gone", "gpt-b", "gpt-a")
        self.assertEqual([line.split(":")[0] for line in message.splitlines()],
                         ["gpt-gone", "claude-b", "claude-gone", "gpt-b"])


class BackgroundWindowCostTests(unittest.TestCase):
    """Module 05, section 5.6c.4: the three costs in the table for agent rollouts."""

    def test_the_table_follows_from_the_list_prices(self):
        text = (ROOT / "05-scaling" / "README.md").read_text(encoding="utf-8")
        turns, new, out = 20, 2_000, 500
        read, write, output = 0.10, 2.00 * 1.25, 10.00                # $ per million tokens
        earlier = new * turns * (turns - 1) // 2                      # tokens of earlier turns, sent again
        found = (earlier * read + turns * new * write + turns * out * output) / 1e6
        lost = ((earlier + turns * new) * write + turns * out * output) / 1e6
        kept = (earlier * read + turns * new * 2 * write + turns * out * output) / 1e6     # 12-hour entries
        for row, cost in (("Standard, every turn finds its cache entry", found),
                          ("8-hour window, every turn finds it", 0.6 * found),
                          ("8-hour window with 12-hour entries, every turn finds it", 0.6 * kept),
                          ("8-hour window, no turn finds it", 0.6 * lost)):
            self.assertIn(f"| {row} | ${cost:.2f} |", text)
        self.assertAlmostEqual(0.6 * lost / found, 2.9, places=1)     # "almost three times as much"


if __name__ == "__main__":
    unittest.main()

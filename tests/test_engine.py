"""Unit tests for the pure logic. Run with: pytest tests"""

from datetime import date, timedelta
import importlib.util
from pathlib import Path
import random
import sys

PACKAGE = Path(__file__).resolve().parents[1] / "custom_components" / "twofold"


def _load(name):
    spec = importlib.util.spec_from_file_location(f"twofold_{name}", PACKAGE / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


engine = _load("engine")
questions = _load("questions")

A, B = "person.alex", "person.sam"
PARTNERS = [A, B]
TODAY = date(2026, 3, 10)
POOL = [("fun-001", "fun", "F1"), ("fun-002", "fun", "F2"), ("deeper-001", "deeper", "D1")]


def _answer(text="x"):
    return {"text": text, "at": "2026-03-10T12:00:00+00:00"}


def test_library_is_well_formed():
    ids = [q[0] for q in questions.QUESTIONS]
    assert len(ids) == len(set(ids)) and len(ids) >= 150
    texts = [q[2] for q in questions.QUESTIONS]
    assert len(texts) == len(set(texts))
    assert all(t.endswith("?") and len(t) <= engine.MAX_QUESTION for t in texts)
    assert {q[1] for q in questions.QUESTIONS} == set(questions.CATEGORIES)
    assert "parenting" not in questions.DEFAULT_CATEGORIES


def test_pick_prefers_unused_and_varies_category():
    rng = random.Random(1)
    for _ in range(20):
        choice = engine.pick_question(POOL, {"fun-001"}, [], TODAY, rng, last_category="fun")
        assert choice["qid"] == "deeper-001" and not choice["reset"] and not choice["added"]
    choice = engine.pick_question(POOL, {"deeper-001"}, [], TODAY, rng, last_category="deeper")
    assert choice["cat"] == "fun"


def test_pick_starts_over_when_everything_was_asked():
    choice = engine.pick_question(POOL, {q[0] for q in POOL}, [], TODAY, random.Random(2))
    assert choice["reset"] and choice["qid"] in {q[0] for q in POOL}


def test_pick_nothing_to_ask():
    assert engine.pick_question([], set(), [], TODAY, random.Random(3)) is None


def test_added_question_waits_for_its_day_then_goes_first():
    waiting = [
        {"id": "q2", "text": "Later", "release": "2026-03-11"},
        {"id": "q1", "text": "Ready", "release": "2026-03-09"},
    ]
    rng = random.Random(4)
    choice = engine.pick_question(POOL, set(), waiting, TODAY, rng)
    assert choice == {"qid": "q1", "cat": "", "text": "Ready", "added": True, "reset": False}
    # the other one is not ready, so a built-in question is asked
    choice = engine.pick_question(POOL, set(), waiting[:1], TODAY, rng)
    assert not choice["added"]
    choice = engine.pick_question(POOL, set(), waiting[:1], TODAY + timedelta(days=1), rng)
    assert choice["qid"] == "q2"


def test_pick_avoids_the_question_being_swapped():
    rng = random.Random(5)
    for _ in range(20):
        assert engine.pick_question(POOL[:2], set(), [], TODAY, rng, avoid="fun-001")["qid"] == "fun-002"
    waiting = [{"id": "q1", "text": "Ready", "release": "2026-03-09"}]
    assert not engine.pick_question(POOL, set(), waiting, TODAY, rng, avoid="q1")["added"]


def test_release_date_is_random_within_bounds_and_never_today():
    rng = random.Random(6)
    seen = {engine.release_date(TODAY, 3, 21, rng) for _ in range(500)}
    assert min(seen) == TODAY + timedelta(days=3) and max(seen) == TODAY + timedelta(days=21)
    assert engine.release_date(TODAY, 0, 0, rng) == TODAY + timedelta(days=1)
    assert engine.release_date(TODAY, 9, 2, rng) <= TODAY + timedelta(days=9)


def test_answers_stay_hidden_until_both_are_in():
    record = {"text": "Q?", "answers": {B: _answer("their secret")}}
    view = engine.day_view("2026-03-10", record, A, B)
    assert view["partner_answered"] and not view["revealed"]
    assert view["theirs"] is None and view["mine"] is None
    assert "their secret" not in repr(view)
    record["answers"][A] = _answer("mine")
    view = engine.day_view("2026-03-10", record, A, B)
    assert view["revealed"] and view["theirs"] == "their secret" and view["mine"] == "mine"
    assert engine.is_revealed(record, PARTNERS)
    assert not engine.is_revealed(record, [A, "person.someone_else"])
    assert not engine.is_revealed(record, [A])


def test_streak_and_total():
    both = {"text": "Q?", "answers": {A: _answer(), B: _answer()}}
    half = {"text": "Q?", "answers": {A: _answer()}}
    days = {
        "2026-03-06": both,
        "2026-03-07": half,
        "2026-03-08": both,
        "2026-03-09": both,
        "2026-03-10": half,
    }
    assert engine.streak(days, PARTNERS, TODAY) == 2  # today still open does not break it
    days["2026-03-10"] = both
    assert engine.streak(days, PARTNERS, TODAY) == 3
    assert engine.streak(days, PARTNERS, TODAY + timedelta(days=2)) == 0
    assert engine.together(days, PARTNERS) == 4
    assert engine.streak({}, PARTNERS, TODAY) == 0


def test_cleaning():
    assert engine.clean_question("  What   is\nthis?  ") == "What is this?"
    assert engine.clean_answer("  line one\nline two  ") == "line one\nline two"
    assert len(engine.clean_answer("x" * 5000)) == engine.MAX_ANSWER
    assert len(engine.clean_question("x" * 5000)) == engine.MAX_QUESTION

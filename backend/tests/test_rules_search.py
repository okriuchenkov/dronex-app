"""The rules index (python -m app.rules) and rules.search. No test reaches Google: the embedder is a fake model
whose vectors are bags of words, so texts that share words are near each other."""
import os
import re
import subprocess
import sys
import zlib
from pathlib import Path

import pytest
from pydantic_ai import Embedder
from pydantic_ai.embeddings import EmbeddingModel, EmbeddingResult
from sqlalchemy import select

from app import rules
from app.db import session_factory
from app.models import RuleChunk
from app.settings import settings

BACKEND = Path(__file__).resolve().parent.parent
SECTIONS = len(re.findall(r"^## ", rules.PATH.read_text(), re.M))  # the file grows: count it, do not hardcode
NO_MATCH = "weather forecast tomorrow"  # none of these words is in the rules


class WordsModel(EmbeddingModel):
    """One dimension per word (hashed), so cosine similarity is the share of common words."""

    def __init__(self, fail=False):
        super().__init__()
        self.requests, self.fail = [], fail

    model_name, system = "words", "fake"

    async def embed(self, inputs, *, input_type, settings=None):
        inputs, _ = self.prepare_embed(inputs, settings)
        self.requests.append(inputs)
        if self.fail:
            raise RuntimeError("secret-looking response body")
        vectors = []
        for text in inputs:
            v = [0.0] * 768
            for word in re.findall(r"[a-z]{4,}", text.lower()):
                v[zlib.crc32(word.encode()) % 768] = 1.0
            vectors.append(v)
        return EmbeddingResult(embeddings=vectors, inputs=inputs, input_type=input_type, model_name="words",
                               provider_name="fake")


@pytest.fixture
def model(monkeypatch):
    m = WordsModel()
    monkeypatch.setattr(rules, "_embedder", lambda: Embedder(m))
    monkeypatch.setattr(settings, "rules_min_similarity", 0.2)
    return m


@pytest.fixture
async def db():
    async with session_factory() as s:
        yield s


async def headings(db, question):
    return [c.heading for c in await rules.search(db, question)]


def test_tests_have_no_embedder():
    assert rules._embedder() is None  # conftest: no key and ASSISTANT_MODEL=test


async def test_second_run_makes_no_requests(db, model):
    await rules.index(db)
    assert len(model.requests) == 1 and len(model.requests[0]) == SECTIONS  # one request for the whole file
    await rules.index(db)
    assert len(model.requests) == 1
    rows = (await db.scalars(select(RuleChunk))).all()
    assert len(rows) == SECTIONS and all(r.embedding is not None and r.model == settings.rules_embedding_model for r in rows)


async def test_one_changed_section_makes_one_request(db, model, monkeypatch, tmp_path):
    await rules.index(db)
    text = rules.PATH.read_text()
    changed = tmp_path / "rules.md"
    changed.write_text(text.replace("Dronex has two ways to pay", "Dronex has exactly two ways to pay")
                       .split("## Demo accounts")[0])  # and the last two sections are gone
    monkeypatch.setattr(rules, "PATH", changed)
    await rules.index(db)
    assert len(model.requests) == 2 and len(model.requests[1]) == 1 and "exactly two ways" in model.requests[1][0]
    rows = {r.heading: r for r in (await db.scalars(select(RuleChunk).execution_options(populate_existing=True)))}
    assert len(rows) == SECTIONS - 2 and "Demo accounts" not in rows
    assert "exactly two ways" in rows["Payment methods"].text


async def test_another_models_vectors_are_not_compared(db, model, monkeypatch):
    await rules.index(db)
    question = "refund cancelled money please"  # "please" is not in the rules: full text finds nothing
    assert (await headings(db, question))[0] == "Cancelling and refunds"
    monkeypatch.setattr(settings, "rules_embedding_model", "google:another")
    assert await headings(db, question) == []
    await rules.index(db)
    assert len(model.requests[-1]) == SECTIONS  # everything is embedded again
    assert (await headings(db, question))[0] == "Cancelling and refunds"


async def test_google_down_at_start(db, monkeypatch, caplog):
    """Review focus 6: the indexer ends normally (exit code 0), and search works by full text."""
    m = WordsModel(fail=True)
    monkeypatch.setattr(rules, "_embedder", lambda: Embedder(m))
    with caplog.at_level("WARNING"):
        await rules.main()
    assert len(m.requests) == 1
    assert "RuntimeError" in caplog.text and "secret-looking" not in caplog.text
    assert await db.scalar(select(RuleChunk).where(RuleChunk.embedding.is_not(None))) is None
    assert await headings(db, "delete account password") == ["Deleting the account"]  # the query request fails too
    await rules.main()
    assert len(m.requests) == 3  # the next start tries again


async def test_failed_query_embedding_falls_back_to_full_text(db, model):
    await rules.index(db)
    model.fail = True
    assert await headings(db, "sales tax") == ["Price and taxes"]


async def test_no_match_is_empty(db, model):
    await rules.index(db)
    assert await headings(db, NO_MATCH) == []
    assert await headings(db, "") == []
    assert await headings(db, "'); DROP TABLE rule_chunks; -- & | !") == []


async def test_at_most_three_sections(db, model):
    await rules.index(db)
    found = await rules.search(db, "Dronex drone order")
    assert len(found) == 3 and all(c.text for c in found)


async def test_without_a_key_text_only(db):
    await rules.index(db)  # conftest: no embedder
    rows = (await db.scalars(select(RuleChunk))).all()
    assert len(rows) == SECTIONS and all(r.embedding is None and r.model is None for r in rows)
    assert await headings(db, "headwind") == ["Delays"]
    assert await headings(db, NO_MATCH) == []


def test_command_exits_zero_offline():
    env = {**os.environ, "ASSISTANT_MODEL": "test", "GEMINI_API_KEY": ""}  # DATABASE_URL: the test DB (conftest)
    done = subprocess.run([sys.executable, "-m", "app.rules"], cwd=BACKEND, env=env, capture_output=True, text=True)
    assert done.returncode == 0, done.stderr[-500:]


async def test_unchanged_index_never_imports_pydantic_ai(db, model):
    """#253: on a Render wake-up the index is unchanged, and importing pydantic-ai is most of the step's time."""
    await rules.index(db)  # every section gets a vector of the configured model
    # pydantic_ai blocked: if the run needed it (a regression), it fails here instead of reaching Google.
    code = ("import asyncio, sys; sys.modules['pydantic_ai'] = None; from app.rules import main; asyncio.run(main()); "
            "assert not [m for m in sys.modules if m.startswith('pydantic_ai.')]")
    env = {**os.environ, "ASSISTANT_MODEL": "google:gemini-test", "GEMINI_API_KEY": "not-a-key"}
    done = subprocess.run([sys.executable, "-c", code], cwd=BACKEND, env=env, capture_output=True, text=True)
    assert done.returncode == 0, done.stderr[-500:]


@pytest.mark.parametrize("question, heading", [
    ("damaged", "Damaged, missing or wrong goods"),
    ("leaking", "Damaged, missing or wrong goods"),
    ("missing items", "Damaged, missing or wrong goods"),
    ("delivered nothing", "A parcel that did not arrive"),
    ("changed mind", "Returns and late deliveries"),
    ("claim", "Reporting a claim and wrong charges"),
    ("signs", "Handing over a parcel"),
    ("911", "Incidents with a drone"),
])
async def test_after_delivery_questions(db, question, heading):
    await rules.index(db)  # text only: conftest has no embedder
    assert heading in (await headings(db, question))[:2], question

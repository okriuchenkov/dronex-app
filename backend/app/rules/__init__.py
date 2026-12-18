"""The delivery rules (delivery-rules.md) as a search index. `python -m app.rules` stores one row per "##" section
and embeds the sections that changed; `search` merges the nearest sections with the full text matches."""
from __future__ import annotations

import asyncio
import functools
import hashlib
import logging
import re
from collections import defaultdict
from pathlib import Path
from typing import TYPE_CHECKING

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import session_factory
from app.models import RuleChunk
from app.settings import settings

if TYPE_CHECKING:
    from pydantic_ai import Embedder

log = logging.getLogger(__name__)
PATH = Path(__file__).with_name("delivery-rules.md")
LIMIT = 3  # sections returned
POOL = 5  # sections taken from each of the two searches
RRF_K = 60  # reciprocal rank fusion: the usual constant


@functools.cache
def _google(name: str, key: str) -> Embedder:
    # Imported here: pydantic-ai is large, and a start with an unchanged index never needs it (#253).
    from pydantic_ai import Embedder
    from pydantic_ai.embeddings.google import GoogleEmbeddingModel
    from pydantic_ai.providers.google import GoogleProvider
    return Embedder(GoogleEmbeddingModel(name.removeprefix("google:"), provider=GoogleProvider(api_key=key)),
                    settings={"dimensions": 768})  # rule_chunks.embedding is vector(768)


def _embedder() -> Embedder | None:
    """None = no vectors (no key, or the offline model of tests and e2e): the index and the search use text only."""
    if settings.assistant_model == "test" or not settings.gemini_api_key:
        return None
    return _google(settings.rules_embedding_model, settings.gemini_api_key)


def _failed(e: BaseException) -> None:
    # The type only: the text of a provider error may carry the request, the key or the response body.
    log.warning("rules: embedding failed (%s), full text only", type(e).__name__)


async def index(db: AsyncSession) -> None:
    sections = {h: body.strip() for h, body in re.findall(r"^## (.+)\n((?:(?!^## ).*\n?)*)", PATH.read_text(), re.M)}
    rows = {r.heading: r for r in await db.scalars(select(RuleChunk))}
    for heading in rows.keys() - sections.keys():
        await db.delete(rows[heading])
    name, stale = settings.rules_embedding_model, []
    for heading, text in sections.items():
        digest = hashlib.sha256(text.encode()).hexdigest()
        row = rows.get(heading)
        if not row:
            db.add(row := RuleChunk(heading=heading))
        if row.text_hash != digest:
            row.text, row.text_hash, row.embedding, row.model = text, digest, None, None
        if row.embedding is None or row.model != name:
            stale.append(row)
    await db.commit()  # the text is searchable whatever happens to the embedding request
    # Only now the embedder: with every vector in place, pydantic-ai is never imported.
    if not stale or not (embedder := _embedder()):
        return
    try:
        async with asyncio.timeout(30):  # Google that does not answer must not hold the API start
            result = await embedder.embed_documents([f"{r.heading}\n{r.text}" for r in stale])
        for row, vector in zip(stale, result.embeddings, strict=True):
            row.embedding, row.model = list(vector), name
        await db.commit()
    except Exception as e:
        await db.rollback()
        _failed(e)


async def search(db: AsyncSession, question: str) -> list[RuleChunk]:
    """At most LIMIT sections that answer the question, the best first; [] when the rules do not cover it."""
    if not question.strip():
        return []
    # The request to Google goes first: no query of this function keeps a transaction open while it waits.
    vector = None
    if embedder := _embedder():
        try:
            async with asyncio.timeout(10):
                vector = list((await embedder.embed_query(question)).embeddings[0])
        except Exception as e:  # the chat goes on with full text
            _failed(e)
    # ponytail: websearch_to_tsquery wants every word of the question in one section, so full text alone (no
    # vectors) misses loosely worded questions. If that matters: OR the words and add a rank floor.
    query = func.websearch_to_tsquery("english", question)
    by_text = (await db.scalars(select(RuleChunk).where(RuleChunk.tsv.op("@@")(query))
                                .order_by(func.ts_rank(RuleChunk.tsv, query).desc(), RuleChunk.heading)
                                .limit(POOL))).all()
    by_vector = []
    if vector:
        distance = RuleChunk.embedding.cosine_distance(vector)
        # Vectors of another model live in another space: only the current model's rows are compared.
        by_vector = (await db.execute(
            select(RuleChunk, distance)
            .where(RuleChunk.model == settings.rules_embedding_model, RuleChunk.embedding.is_not(None))
            .order_by(distance, RuleChunk.heading).limit(POOL))).all()
    score, found = defaultdict(float), {}
    for rank, (chunk, distance) in enumerate(by_vector):
        score[chunk.heading] += 1 / (RRF_K + rank)
        if 1 - distance > settings.rules_min_similarity:
            found[chunk.heading] = chunk
    for rank, chunk in enumerate(by_text):
        score[chunk.heading] += 1 / (RRF_K + rank)
        found[chunk.heading] = chunk
    return sorted(found.values(), key=lambda c: -score[c.heading])[:LIMIT]


async def main() -> None:
    async with session_factory() as db:
        await index(db)

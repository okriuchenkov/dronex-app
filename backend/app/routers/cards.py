"""Cards hold brand, last 4 digits, holder and expiry only: the full number and CVV never reach the server."""
import re
import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Response
from pydantic import AfterValidator, ConfigDict, Field
from sqlalchemy import select, update

from app import clock
from app.auth import CurrentUser
from app.db import SessionDep
from app.errors import ApiError
from app.models import Card, User
from app.schemas import Api, Text

router = APIRouter(prefix="/api/cards", tags=["cards"])


def _holder(v: str) -> str:
    v = v.strip()
    if not v:
        raise ValueError("Enter the cardholder name")
    if any(c.isdigit() for c in v):  # a card number pasted into the name must not land in the DB
        raise ValueError("The name can't contain digits")
    return v


def _exp(v: str) -> str:
    m = re.fullmatch(r"(0[1-9]|1[0-2])/([0-9]{2})", v)
    now = clock.now()
    if not m or (2000 + int(m[2]), int(m[1])) < (now.year, now.month):  # valid through the end of its month
        raise ValueError("Check the expiry date")
    return v


class CardIn(Api):
    model_config = ConfigDict(extra="forbid")  # `number`, `cvv` or anything else → 422
    holder: Annotated[Text, Field(max_length=100), AfterValidator(_holder)]
    brand: Literal["visa", "mastercard"]
    last4: Annotated[str, Field(pattern=r"^[0-9]{4}$")]
    exp: Annotated[str, AfterValidator(_exp)]


class CardOut(Api):
    id: uuid.UUID
    brand: str
    last4: str
    holder: str
    exp: str
    is_default: bool


async def _lock(db: SessionDep, user: User) -> None:
    """Serialize one user's card changes, so there is always exactly one default."""
    await db.execute(select(User.id).where(User.id == user.id).with_for_update())


async def _own(db: SessionDep, user: User, card_id: uuid.UUID) -> Card:
    card = await db.scalar(select(Card).where(Card.id == card_id, Card.user_id == user.id))
    if not card:
        raise ApiError(404, "Card not found")  # someone else's card looks exactly like a missing one
    return card


@router.get("")
async def list_cards(user: CurrentUser, db: SessionDep) -> list[CardOut]:
    cards = await db.scalars(
        select(Card).where(Card.user_id == user.id).order_by(Card.is_default.desc(), Card.created_at, Card.id))
    return [CardOut.model_validate(c, from_attributes=True) for c in cards]


@router.post("", status_code=201)
async def add_card(body: CardIn, user: CurrentUser, db: SessionDep) -> CardOut:
    await _lock(db, user)
    first = not await db.scalar(select(Card.id).where(Card.user_id == user.id).limit(1))
    card = Card(user_id=user.id, **body.model_dump(), is_default=first)
    db.add(card)
    await db.commit()
    return CardOut.model_validate(card, from_attributes=True)


@router.delete("/{card_id}", status_code=204)
async def delete_card(card_id: uuid.UUID, user: CurrentUser, db: SessionDep) -> Response:
    await _lock(db, user)
    card = await _own(db, user, card_id)
    await db.delete(card)
    if card.is_default:
        newest = await db.scalar(select(Card).where(Card.user_id == user.id, Card.id != card.id)
                                 .order_by(Card.created_at.desc(), Card.id.desc()).limit(1))
        if newest:
            newest.is_default = True
    await db.commit()
    return Response(status_code=204)


@router.put("/{card_id}/default", status_code=204)
async def set_default(card_id: uuid.UUID, user: CurrentUser, db: SessionDep) -> Response:
    await _lock(db, user)
    await _own(db, user, card_id)
    await db.execute(update(Card).where(Card.user_id == user.id).values(is_default=Card.id == card_id))
    await db.commit()
    return Response(status_code=204)

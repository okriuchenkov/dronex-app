"""Shared Pydantic schemas: camelCase JSON, snake_case in Python."""
import unicodedata
from typing import Annotated

from email_validator import EmailNotValidError, validate_email
from pydantic import AfterValidator, BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel


class Api(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


def _unusable(v: str) -> bool:
    """NUL or lone surrogates: Postgres and argon2 reject them, so they must never get that far (500 + leaky log)."""
    try:
        v.encode()
    except UnicodeEncodeError:
        return True
    return "\x00" in v


def _text(v: str) -> str:
    if _unusable(v):
        raise ValueError("Contains invalid characters")
    return v


def _line(v: str) -> str:
    # Names are one line of text: no \n, \t or other control characters (Unicode category Cc).
    if any(unicodedata.category(c) == "Cc" for c in v):
        raise ValueError("Contains invalid characters")
    return v


def _norm_email(v: str) -> str:
    # NFC + trim + lower: " Julia@Gmail.com " and its NFD twin are one account.
    return unicodedata.normalize("NFC", v).strip().lower()


def _email(v: str) -> str:
    try:
        validate_email(v, check_deliverability=False)  # also rejects > 254 characters
    except EmailNotValidError:
        raise ValueError("Enter a valid e-mail") from None
    return v


def _name(v: str) -> str:
    if not v.strip():
        raise ValueError("Enter your name")
    return v.strip()


def _min_password(v: str) -> str:
    if len(v) < 8:
        raise ValueError("Password must be at least 8 characters")
    return v


def _login(v: str) -> str:
    # Unusable or overlong input matches no account and no hash: the usual 401, not a 422 that stands out.
    return "" if _unusable(v) or len(v) > 1024 else v


Text = Annotated[str, AfterValidator(_text)]
Email = Annotated[Text, AfterValidator(_norm_email), AfterValidator(_email)]
Line = Annotated[str, Field(max_length=100), AfterValidator(_text), AfterValidator(_line)]
Name = Annotated[Line, AfterValidator(_name)]
# Ids from the client (uuid strings): the length check comes first, so a long value gets the length message.
Id = Annotated[str, Field(max_length=100), AfterValidator(_text)]
# Cap length: Argon2 is deliberately slow, a megabyte "password" is a cheap DoS.
Password = Annotated[str, Field(max_length=1024)]


NewPassword = Annotated[Password, AfterValidator(_text), AfterValidator(_min_password)]


class RegisterIn(Api):
    name: Name
    email: Email
    password: NewPassword


class LoginIn(Api):
    email: Annotated[str, AfterValidator(_login), AfterValidator(_norm_email)]
    password: Annotated[str, AfterValidator(_login)]


class ResetIn(Api):
    email: Email


class ResetConfirmIn(Api):
    token: Annotated[str, Field(max_length=200), AfterValidator(_text)]
    password: NewPassword


class Session(Api):
    email: str
    name: str

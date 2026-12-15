"""Shared Pydantic schemas: camelCase JSON, snake_case in Python."""
from typing import Annotated

from email_validator import EmailNotValidError, validate_email
from pydantic import AfterValidator, BaseModel, BeforeValidator, ConfigDict, Field
from pydantic.alias_generators import to_camel


class Api(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


def _email(v: str) -> str:
    try:
        validate_email(v, check_deliverability=False)
    except EmailNotValidError:
        raise ValueError("Enter a valid e-mail") from None
    return v


def _need(message: str):
    def check(v: str) -> str:
        if not v:
            raise ValueError(message)
        return v
    return check


def _min_password(v: str) -> str:
    if len(v) < 8:
        raise ValueError("Password must be at least 8 characters")
    return v


_strip = BeforeValidator(lambda v: v.strip() if isinstance(v, str) else v)
# Trimmed and lower-cased: " Julia@Gmail.com " and "julia@gmail.com" are one account.
LoginEmail = Annotated[str, _strip, AfterValidator(str.lower), Field(max_length=320)]
Email = Annotated[LoginEmail, AfterValidator(_email)]
# Cap length: Argon2 is deliberately slow, a megabyte "password" is a cheap DoS.
Password = Annotated[str, Field(max_length=1024)]


class RegisterIn(Api):
    name: Annotated[str, _strip, AfterValidator(_need("Enter your name")), Field(max_length=100)]
    email: Email
    password: Annotated[Password, AfterValidator(_min_password)]


class LoginIn(Api):
    email: LoginEmail
    password: Password


class ResetIn(Api):
    email: Email


class Session(Api):
    email: str
    name: str

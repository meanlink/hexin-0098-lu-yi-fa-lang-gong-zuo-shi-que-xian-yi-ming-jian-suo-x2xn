"""Typed fields shared by the specimen desk."""
from datetime import date
import re
import unicodedata

from runtime.errors import BusinessError

LANGUAGES = ("en","fr","zh")
MATERIALS = ("copper","silver","steel")
PHASES = ("application","firing","cooling")


def fail(message, code="invalid_input", status=400):
    raise BusinessError(message,status,code=code)


def text(body,key,minimum=1,maximum=180):
    value = body.get(key)
    if not isinstance(value,str):
        fail(f"{key} must be text")
    value = value.strip()
    if not minimum <= len(value) <= maximum:
        fail(f"{key} requires {minimum}–{maximum} characters")
    if any(unicodedata.category(ch).startswith("C") for ch in value):
        fail(f"{key} includes control characters")
    return value


def code(body,key):
    value = text(body,key,maximum=32)
    if not re.fullmatch(r"[A-Z][A-Z0-9-]*",value):
        fail(f"{key} must be an uppercase accession identifier")
    return value


def integer(body,key,low,high):
    value = body.get(key)
    if type(value) is not int or not low<=value<=high:
        fail(f"{key} must be an integer in {low}–{high}")
    return value


def enum(body,key,allowed):
    value = text(body,key)
    if value not in allowed:
        fail(f"{key} must be one of {', '.join(allowed)}")
    return value


def observed_day(body,key):
    value = text(body,key,minimum=10,maximum=10)
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        fail(f"{key} must be YYYY-MM-DD")
    if parsed.isoformat()!=value:
        fail(f"{key} must be YYYY-MM-DD")
    return value


def lex_tokens(value):
    # Consecutive Han characters stay in one run so a full microscopy sentence
    # (e.g. "\u94dc\u80ce\u4e0a\u7684\u9488\u5b54") can be matched by a shorter term through substring scan.
    folded = unicodedata.normalize("NFKC",value).casefold()
    return tuple(re.findall(r"[\u3400-\u9fff]+|[^\W_\u3400-\u9fff]+",folded,re.UNICODE))

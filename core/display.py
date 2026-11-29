"""
Reads a model's own list of fields, for forms, the API, the services and the pages.

What lives here: helpers that list a model's fields and turn a row into labels and values, in
the order the model lists its fields. A field added to a model therefore reaches the places that
use these helpers with no other code.
Who calls it: the event forms, serializers, services and views.
What it must never do: decide who may see a field. Each model lists its own private fields, and
the callers leave those out.
"""

from collections.abc import Iterable
from datetime import date, datetime

from django.db import models
from django.utils import timezone
from django.utils.dateformat import format as format_date
from django.utils.text import capfirst

# Every model has an id, and none of them needs to show it.
HIDDEN_FIELD_NAMES = frozenset({"id"})
DISPLAY_DATE_FORMAT = "j M Y"
DISPLAY_DATETIME_FORMAT = "j M Y, H:i"


def editable_field_names(model: type[models.Model], set_by_code: Iterable[str]) -> tuple[str, ...]:
    """
    Return the fields a person may fill in, in the model's order.

    These are the editable fields, minus the ones that ``set_by_code`` names because the
    services set them. Timestamps are not editable, so they never appear.
    """
    skipped = set(set_by_code)
    return tuple(
        field.name
        for field in model._meta.concrete_fields
        if field.editable and not field.primary_key and field.name not in skipped
    )


def get_field_label(field: models.Field) -> str:
    """Return a field's label, such as "Max seats per booking" for max_seats_per_booking."""
    return capfirst(field.verbose_name)


def get_field_texts(instance: models.Model, hidden: Iterable[str] = ()) -> list[tuple[str, str]]:
    """
    Return (label, text) for each field worth showing on a page. Empty values are left out.

    Choices show their label, foreign keys show str() of the row, and times are shown in the
    project's time zone (UTC).

    Example:
        An event gives [("Title", "Jazz Night"), ("Venue", "Blue Hall"),
        ("Starts at", "5 Dec 2026, 19:30"), ...]
    """
    skipped = HIDDEN_FIELD_NAMES | set(hidden)
    texts = []
    for field in instance._meta.concrete_fields:
        if field.name in skipped:
            continue
        text = _field_text(instance, field)
        if text:
            texts.append((get_field_label(field), text))
    return texts


def _field_text(instance: models.Model, field: models.Field) -> str:
    if field.choices:
        return str(getattr(instance, f"get_{field.name}_display")())
    if field.is_relation:
        related = getattr(instance, field.name)
        return "" if related is None else str(related)
    value = getattr(instance, field.attname)
    if value is None:
        return ""
    if isinstance(value, datetime):
        return format_date(timezone.localtime(value), DISPLAY_DATETIME_FORMAT)
    if isinstance(value, date):
        return format_date(value, DISPLAY_DATE_FORMAT)
    return str(value)

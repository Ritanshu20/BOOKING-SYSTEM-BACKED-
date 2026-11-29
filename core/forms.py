"""Shared form helpers for the template pages."""

from django import forms

# The formats a browser's date and date-time inputs send and show.
HTML_DATE_FORMAT = "%Y-%m-%d"
HTML_DATETIME_FORMAT = "%Y-%m-%dT%H:%M"


class BootstrapFormMixin:
    """
    Add Bootstrap 5 classes to every widget so templates stay free of styling logic.

    A date or date-time field without a picker of its own gets the browser's picker, so a
    field added to a model needs no widget code.
    """

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            _add_date_picker(field)
            widget = field.widget
            if isinstance(widget, forms.RadioSelect | forms.CheckboxInput):
                css_class = "form-check-input"
            elif isinstance(widget, forms.Select):
                css_class = "form-select"
            else:
                css_class = "form-control"
            existing = widget.attrs.get("class", "")
            widget.attrs["class"] = f"{existing} {css_class}".strip()


def _add_date_picker(field: forms.Field) -> None:
    """Give a date or date-time field the browser's picker, unless it already has a widget type."""
    if "type" in field.widget.attrs or field.widget.is_hidden:
        return
    if isinstance(field, forms.DateTimeField):
        field.widget = forms.DateTimeInput(
            attrs={"type": "datetime-local"}, format=HTML_DATETIME_FORMAT
        )
    elif isinstance(field, forms.DateField):
        field.widget = forms.DateInput(attrs={"type": "date"}, format=HTML_DATE_FORMAT)

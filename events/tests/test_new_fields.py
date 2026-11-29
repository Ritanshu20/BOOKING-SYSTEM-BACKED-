"""
Tests that keep "a new Event field needs only the model" true.

A field added to Event must reach the organizer form, the API, the services and the event pages
with no other code. These tests fail if someone goes back to a hand-written list of fields, if a
private field reaches the public API, or if a new foreign key would let an organizer pick other
people's rows.
"""

from django import forms
from django.test import SimpleTestCase, TestCase
from django.urls import reverse
from rest_framework import serializers

from accounts.models import Role
from accounts.tests.factories import create_user
from core.display import editable_field_names, get_field_texts
from events.forms import EventForm
from events.models import Event, EventStatus
from events.serializers import (
    ManagedEventSerializer,
    PublicEventDetailSerializer,
    PublicEventSerializer,
)
from events.services import EDITABLE_EVENT_FIELDS
from events.tests.factories import create_event, create_seats
from events.views import PUBLIC_PAGE_SHOWN_FIELDS

# Foreign keys an organizer may pick, whose choices are limited to the organizer's own rows.
# SAFETY: a new foreign key must have its choices limited before its name is added here.
LIMITED_FOREIGN_KEYS: set[str] = set()


def organizer_fields() -> set[str]:
    """The Event fields an organizer may fill in."""
    return set(editable_field_names(Event, Event.SET_BY_SERVICES))


def public_fields() -> set[str]:
    """The Event fields anyone may see."""
    return {field.name for field in Event._meta.concrete_fields} - set(Event.ORGANIZER_ONLY_FIELDS)


class FieldsComeFromTheModelTests(SimpleTestCase):
    def test_every_editable_event_field_is_on_the_organizer_form(self):
        """A field added to Event appears on the form with no change to the form."""
        self.assertEqual(organizer_fields() - set(EventForm.base_fields), set())

    def test_fields_set_by_the_services_are_never_on_the_form(self):
        """SAFETY: the organizer cannot type in who owns an event or its status."""
        self.assertEqual(set(Event.SET_BY_SERVICES) & set(EventForm.base_fields), set())

    def test_the_services_accept_every_editable_field(self):
        """A field added to Event can be saved by update_event with no change to the services."""
        self.assertEqual(set(EDITABLE_EVENT_FIELDS), organizer_fields())

    def test_every_editable_event_field_can_be_sent_to_the_organizer_api(self):
        """A field added to Event can be sent to the API with no change to the serializer."""
        writable = {
            name for name, field in ManagedEventSerializer().fields.items() if not field.read_only
        }

        self.assertEqual(organizer_fields() - writable, set())

    def test_the_organizer_and_the_status_cannot_be_sent_to_the_api(self):
        """SAFETY: the owner comes from the login, and the status from publish and cancel."""
        fields = ManagedEventSerializer().fields

        self.assertNotIn("organizer", fields)
        self.assertTrue(fields["status"].read_only)

    def test_public_serializers_show_every_public_field_and_no_private_one(self):
        """A new field is public unless the model lists it in ORGANIZER_ONLY_FIELDS."""
        for serializer_class in (PublicEventSerializer, PublicEventDetailSerializer):
            with self.subTest(serializer=serializer_class.__name__):
                names = set(serializer_class().fields)
                self.assertEqual(public_fields() - names, set())
                self.assertEqual(set(Event.ORGANIZER_ONLY_FIELDS) & names, set())

    def test_public_serializers_are_read_only(self):
        """The public API cannot be used to change an event."""
        for serializer_class in (PublicEventSerializer, PublicEventDetailSerializer):
            for name, field in serializer_class().fields.items():
                with self.subTest(serializer=serializer_class.__name__, field=name):
                    self.assertTrue(field.read_only)


class ForeignKeySafetyTests(SimpleTestCase):
    def test_every_foreign_key_on_the_form_has_limited_choices(self):
        """SAFETY: an unlimited foreign key would list every row of its table, from everyone."""
        for name, field in EventForm.base_fields.items():
            if isinstance(field, forms.ModelChoiceField):
                with self.subTest(field=name):
                    self.assertIn(
                        name,
                        LIMITED_FOREIGN_KEYS,
                        "Limit this field's choices to the organizer's own rows in EventForm, "
                        "then add it to LIMITED_FOREIGN_KEYS.",
                    )

    def test_every_foreign_key_in_the_organizer_api_has_limited_choices(self):
        """SAFETY: the same rule for API input, where an unlimited id would reach any row."""
        for name, field in ManagedEventSerializer().fields.items():
            if isinstance(field, serializers.RelatedField) and not field.read_only:
                with self.subTest(field=name):
                    self.assertIn(
                        name,
                        LIMITED_FOREIGN_KEYS,
                        "Limit this field's queryset in ManagedEventSerializer, then add it to "
                        "LIMITED_FOREIGN_KEYS.",
                    )


class EventPagesShowTheModelFieldsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.organizer = create_user(role=Role.ORGANIZER)
        cls.event = create_event(
            organizer=cls.organizer, status=EventStatus.DRAFT, description="Live band"
        )

    def test_manage_page_shows_every_field_below_the_header(self):
        """The organizer's Details list is read from the model."""
        self.client.force_login(self.organizer)

        response = self.client.get(reverse("organizer-event-manage", args=[self.event.pk]))

        self.assertContains(response, "Max seats per booking")
        self.assertContains(response, "Live band")

    def test_public_page_lists_only_public_fields_it_does_not_show_already(self):
        """Private fields never appear in the extra details of the public page."""
        hidden = (*PUBLIC_PAGE_SHOWN_FIELDS, *Event.ORGANIZER_ONLY_FIELDS)
        labels = [label for label, _text in get_field_texts(self.event, hidden=hidden)]

        self.assertEqual(labels, [])

    def test_public_page_still_renders_with_the_details_list(self):
        """The event page works with the generated details list."""
        self.event.status = EventStatus.PUBLISHED
        self.event.save()
        create_seats(self.event)

        response = self.client.get(reverse("event-detail", args=[self.event.pk]))

        self.assertContains(response, "Jazz Night")
        self.assertNotContains(response, self.organizer.email)


class DisplayTests(TestCase):
    def test_field_texts_use_labels_choices_names_and_times(self):
        """Choices show their label, a foreign key its name, and times a short UTC form."""
        organizer = create_user(role=Role.ORGANIZER)
        event = create_event(organizer=organizer, status=EventStatus.DRAFT)

        texts = dict(get_field_texts(event))

        self.assertEqual(texts["Title"], "Jazz Night")
        self.assertEqual(texts["Status"], "Draft")
        self.assertEqual(texts["Organizer"], str(organizer))
        self.assertEqual(texts["Max seats per booking"], "6")
        self.assertRegex(texts["Starts at"], r"^\d{1,2} \w{3} \d{4}, \d{2}:\d{2}$")

    def test_empty_values_and_the_id_are_left_out(self):
        """An empty description and the id are not shown."""
        event = create_event(status=EventStatus.DRAFT, description="")

        labels = [label for label, _text in get_field_texts(event)]

        self.assertNotIn("Description", labels)
        self.assertNotIn("ID", labels)

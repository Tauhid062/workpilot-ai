"""The demo seed runs through the real services and can run twice."""
import io

import pytest
from django.core.management import call_command

from apps.billing.models import BillingRecord
from apps.finance.models import Invoice, Payment
from apps.qa.models import BugReport

pytestmark = pytest.mark.django_db


def test_seed_demo_creates_phase5_data_once():
    call_command("seed_demo", force=True, stdout=io.StringIO())
    call_command("seed_demo", force=True, stdout=io.StringIO())  # second run adds nothing
    assert BugReport.objects.count() == 6
    assert set(Invoice.objects.values_list("status", flat=True)) == {"draft", "partially_paid", "paid", "overdue"}
    assert Payment.objects.filter(is_simulated=True).count() == 1  # the test-mode one is marked as such
    assert all("No money moved" in r.description for r in BillingRecord.objects.filter(is_simulated=True))

import pytest
from django.core.management import call_command

from catalog.services import import_feed, load_bundled_feed


@pytest.fixture
def seeded(db):
    call_command("seed_demo")


def import_bundled(source: str):
    label, rows = load_bundled_feed(source)
    return import_feed(source=label, rows=rows)


@pytest.fixture
def run_v1(seeded):
    return import_bundled("bundled_v1")

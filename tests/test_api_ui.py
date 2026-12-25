"""API and UI behaviour, AC9-AC11 from SPEC.md."""

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client
from rest_framework.test import APIClient

from catalog.models import Product

pytestmark = pytest.mark.django_db


@pytest.fixture
def api(seeded):
    return APIClient()


def test_ac9_api_import_products_reconciliation_export(api):
    """AC9: API drives the same story and exposes reconciliation."""
    response = api.post("/api/imports/", {"source": "bundled_v1"}, format="json")
    assert response.status_code == 201
    body = response.json()
    assert body["created_count"] == 6
    assert body["unchanged_count"] == 1
    assert body["rejected_count"] == 5
    assert body["conflict_count"] == 2
    assert body["accepted_count"] == 6
    assert "not a HedgeApple policy" in body["freshness_threshold"]

    products = api.get("/api/products/?q=NB-100&vendor_code=NORTHWIND").json()
    assert len(products["results"]) == 1
    assert products["results"][0]["quantity"] == 12
    assert products["results"][0]["freshness"] == "current"

    stale = api.get("/api/products/?freshness=stale").json()["results"]
    assert [p["vendor_sku"] for p in stale] == ["LW-400"]
    missing = api.get("/api/products/?freshness=missing").json()["results"]
    assert [p["vendor_sku"] for p in missing] == ["LW-LEGACY-01"]

    run_id = body["id"]
    conflicts = api.get(f"/api/imports/{run_id}/?outcome=conflict").json()
    assert len(conflicts["outcomes"]) == 2

    export = api.get(f"/api/imports/{run_id}/export.csv")
    text = export.content.decode()
    assert "prior_quantity" in text
    assert "NB-600" in text
    assert "conflicting_duplicate" in text


def test_ac10_ui_pages_labels_search_and_detail(seeded):
    """AC10: pages render with sample labelling and catalog search narrows down."""
    client = Client()
    home = client.get("/")
    assert home.status_code == 200
    assert b"sample data only" in home.content
    assert b"not a HedgeApple policy" in home.content

    imported = client.post("/", {"source": "bundled_v1"})
    assert imported.status_code == 302
    result_url = imported.url
    result = client.get(result_url)
    assert result.status_code == 200
    assert b"Conflict" in result.content
    assert b"Download reconciliation CSV" in result.content

    catalog = client.get("/catalog/?q=Ash+Desk")
    assert catalog.status_code == 200
    assert b"Ash Desk" in catalog.content
    assert b"Walnut Sideboard" not in catalog.content

    product = Product.objects.get(vendor_sku="NB-100", vendor__code="NORTHWIND")
    detail = client.get(f"/products/{product.pk}/")
    assert detail.status_code == 200
    assert b"Reconciliation" in detail.content


def test_ac11_upload_paths_and_run_level_rejection(api, seeded):
    """AC11: valid uploads import and bad headers reject the whole run."""
    valid = SimpleUploadedFile(
        "feed.csv",
        b"vendor_code,vendor_sku,name,quantity,updated_at\n"
        b"NORTHWIND,NB-800,Uploaded Chair,3,2025-03-10T09:00:00+01:00\n",
        content_type="text/csv",
    )
    response = api.post("/api/imports/", {"file": valid}, format="multipart")
    assert response.status_code == 201
    assert Product.objects.filter(vendor_sku="NB-800").exists()

    before = Product.objects.count()
    bad = SimpleUploadedFile(
        "bad.csv", b"vendor_code,vendor_sku\nNORTHWIND,NB-801\n", content_type="text/csv"
    )
    response = api.post("/api/imports/", {"file": bad}, format="multipart")
    assert response.status_code == 400
    assert "missing required column" in response.json()["detail"]
    assert Product.objects.count() == before

    client = Client()
    bad_upload = SimpleUploadedFile(
        "bad.csv", b"a,b\n1,2\n", content_type="text/csv"
    )
    page = client.post("/", {"feed_file": bad_upload})
    assert page.status_code == 200
    assert b"missing required column" in page.content
    assert Product.objects.count() == before

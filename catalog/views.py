from __future__ import annotations

import csv
import io

from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render

from catalog.freshness import STALE_THRESHOLD_LABEL, freshness_for, sample_clock
from catalog.models import ImportRun, Product, RecordOutcome, Vendor
from catalog.services import (
    BUNDLED_FEEDS,
    FeedError,
    import_feed,
    import_feed_text,
    load_bundled_feed,
)


def _decode_upload(upload) -> str:
    try:
        return upload.read().decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise FeedError("Uploaded file is not UTF-8 CSV text.") from exc


def _run_import(request) -> ImportRun:
    upload = request.FILES.get("feed_file")
    if upload is not None:
        return import_feed_text(
            source=f"Upload: {upload.name}", text=_decode_upload(upload)
        )
    source = request.POST.get("source", "")
    if source not in BUNDLED_FEEDS:
        raise FeedError("Choose a bundled sample feed or upload a CSV file.")
    label, rows = load_bundled_feed(source)
    return import_feed(source=label, rows=rows)


def import_page(request):
    error = ""
    if request.method == "POST":
        try:
            run = _run_import(request)
        except FeedError as exc:
            error = str(exc)
        else:
            return redirect("import-result", run_id=run.pk)
    return render(
        request,
        "catalog/import.html",
        {
            "error": error,
            "feeds": BUNDLED_FEEDS.items(),
            "clock": sample_clock(),
            "threshold_label": STALE_THRESHOLD_LABEL,
        },
    )


def import_result(request, run_id: int):
    run = get_object_or_404(ImportRun, pk=run_id)
    outcomes = run.outcomes.select_related("product").all()
    outcome_filter = request.GET.get("outcome", "")
    if outcome_filter:
        outcomes = outcomes.filter(outcome=outcome_filter)
    counts = run.outcome_counts()
    return render(
        request,
        "catalog/result.html",
        {
            "run": run,
            "counts": counts,
            "outcomes": outcomes,
            "outcome_filter": outcome_filter,
            "outcome_choices": RecordOutcome.Outcome.choices,
            "clock": sample_clock(),
        },
    )


def _filtered_products(request) -> tuple[list[Product], object]:
    clock = sample_clock()
    products = Product.objects.select_related("vendor").all()
    query = request.GET.get("q", "").strip()
    if query:
        products = products.filter(
            Q(name__icontains=query) | Q(vendor_sku__icontains=query)
        )
    vendor_code = request.GET.get("vendor", "").strip()
    if vendor_code:
        products = products.filter(vendor__code=vendor_code)
    result = []
    for product in products:
        product.freshness = freshness_for(product, clock)
        result.append(product)
    freshness = request.GET.get("freshness", "").strip()
    if freshness:
        result = [p for p in result if p.freshness == freshness]
    return result, clock


def catalog_page(request):
    products, clock = _filtered_products(request)
    return render(
        request,
        "catalog/catalog.html",
        {
            "products": products,
            "vendors": Vendor.objects.all(),
            "clock": clock,
            "threshold_label": STALE_THRESHOLD_LABEL,
            "query": request.GET.get("q", ""),
            "vendor_filter": request.GET.get("vendor", ""),
            "freshness_filter": request.GET.get("freshness", ""),
        },
    )


def product_detail(request, product_id: int):
    product = get_object_or_404(
        Product.objects.select_related("vendor"), pk=product_id
    )
    clock = sample_clock()
    product.freshness = freshness_for(product, clock)
    timeline = product.outcomes.select_related("run").all()
    return render(
        request,
        "catalog/product.html",
        {
            "product": product,
            "timeline": timeline,
            "clock": clock,
            "threshold_label": STALE_THRESHOLD_LABEL,
        },
    )


def export_reconciliation(run_id: int) -> HttpResponse:
    run = get_object_or_404(ImportRun, pk=run_id)
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(
        [
            "row_number",
            "vendor_code",
            "vendor_sku",
            "outcome",
            "reason_code",
            "reason_detail",
            "prior_name",
            "prior_quantity",
            "prior_updated_at",
            "imported_name",
            "imported_quantity",
            "imported_updated_at",
        ]
    )
    for outcome in run.outcomes.all():
        writer.writerow(
            [
                outcome.row_number,
                outcome.vendor_code,
                outcome.vendor_sku,
                outcome.outcome,
                outcome.reason_code,
                outcome.reason_detail,
                outcome.prior_name or "",
                "" if outcome.prior_quantity is None else outcome.prior_quantity,
                outcome.prior_updated_at.isoformat() if outcome.prior_updated_at else "",
                outcome.imported_name or "",
                "" if outcome.imported_quantity is None else outcome.imported_quantity,
                outcome.imported_updated_at.isoformat() if outcome.imported_updated_at else "",
            ]
        )
    response = HttpResponse(buffer.getvalue(), content_type="text/csv")
    response["Content-Disposition"] = f'attachment; filename="import-{run.pk}-reconciliation.csv"'
    return response

"""DRF API over the same import service the UI uses."""

from __future__ import annotations

from django.db.models import Q
from rest_framework import serializers, status
from rest_framework.decorators import api_view, parser_classes
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response

from catalog.freshness import STALE_THRESHOLD_LABEL, freshness_for, sample_clock
from catalog.models import ImportRun, Product, RecordOutcome, Vendor
from catalog.services import BUNDLED_FEEDS, FeedError, import_feed, import_feed_text, load_bundled_feed
from catalog.views import export_reconciliation


class ProductSerializer(serializers.ModelSerializer):
    vendor_code = serializers.CharField(source="vendor.code")
    vendor_name = serializers.CharField(source="vendor.name")
    freshness = serializers.SerializerMethodField()

    class Meta:
        model = Product
        fields = [
            "id",
            "vendor_code",
            "vendor_name",
            "vendor_sku",
            "name",
            "quantity",
            "updated_at",
            "recorded_at",
            "freshness",
        ]

    def get_freshness(self, obj) -> str:
        clock = self.context.get("clock", sample_clock())
        return freshness_for(obj, clock)


class OutcomeSerializer(serializers.ModelSerializer):
    product_id = serializers.IntegerField(source="product.id", allow_null=True, read_only=True)

    class Meta:
        model = RecordOutcome
        fields = [
            "row_number",
            "vendor_code",
            "vendor_sku",
            "product_id",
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


class RunSerializer(serializers.ModelSerializer):
    accepted_count = serializers.SerializerMethodField()
    created_count = serializers.SerializerMethodField()
    updated_count = serializers.SerializerMethodField()
    unchanged_count = serializers.SerializerMethodField()
    rejected_count = serializers.SerializerMethodField()
    conflict_count = serializers.SerializerMethodField()
    sample_clock = serializers.SerializerMethodField()
    freshness_threshold = serializers.SerializerMethodField()

    class Meta:
        model = ImportRun
        fields = [
            "id",
            "source",
            "total_rows",
            "created_at",
            "accepted_count",
            "created_count",
            "updated_count",
            "unchanged_count",
            "rejected_count",
            "conflict_count",
            "sample_clock",
            "freshness_threshold",
        ]

    def _counts(self, obj):
        return obj.outcome_counts()

    def get_accepted_count(self, obj):
        return self._counts(obj)["accepted"]

    def get_created_count(self, obj):
        return self._counts(obj)[RecordOutcome.Outcome.CREATED]

    def get_updated_count(self, obj):
        return self._counts(obj)[RecordOutcome.Outcome.UPDATED]

    def get_unchanged_count(self, obj):
        return self._counts(obj)[RecordOutcome.Outcome.UNCHANGED]

    def get_rejected_count(self, obj):
        return self._counts(obj)[RecordOutcome.Outcome.REJECTED]

    def get_conflict_count(self, obj):
        return self._counts(obj)[RecordOutcome.Outcome.CONFLICT]

    def get_sample_clock(self, obj):
        return sample_clock()

    def get_freshness_threshold(self, obj):
        return STALE_THRESHOLD_LABEL


@api_view(["POST"])
@parser_classes([MultiPartParser, FormParser, JSONParser])
def imports_create(request):
    upload = request.FILES.get("file")
    source = request.data.get("source", "")
    try:
        if upload is not None:
            try:
                text = upload.read().decode("utf-8-sig")
            except UnicodeDecodeError as exc:
                raise FeedError("Uploaded file is not UTF-8 CSV text.") from exc
            run = import_feed_text(source=f"Upload: {upload.name}", text=text)
        elif source in BUNDLED_FEEDS:
            label, rows = load_bundled_feed(source)
            run = import_feed(source=label, rows=rows)
        else:
            return Response(
                {"detail": "Provide source=bundled_v1|bundled_v2 or a file upload."},
                status=status.HTTP_400_BAD_REQUEST,
            )
    except FeedError as exc:
        return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
    return Response(RunSerializer(run).data, status=status.HTTP_201_CREATED)


@api_view(["GET"])
def import_detail(request, run_id: int):
    try:
        run = ImportRun.objects.get(pk=run_id)
    except ImportRun.DoesNotExist:
        return Response({"detail": "Import run not found."}, status=status.HTTP_404_NOT_FOUND)
    outcomes = run.outcomes.all()
    outcome_filter = request.query_params.get("outcome", "")
    if outcome_filter:
        outcomes = outcomes.filter(outcome=outcome_filter)
    data = RunSerializer(run).data
    data["outcomes"] = OutcomeSerializer(outcomes, many=True).data
    return Response(data)


@api_view(["GET"])
def product_list(request):
    clock = sample_clock()
    products = Product.objects.select_related("vendor").all()
    query = request.query_params.get("q", "").strip()
    if query:
        products = products.filter(
            Q(name__icontains=query) | Q(vendor_sku__icontains=query)
        )
    vendor_code = request.query_params.get("vendor_code", "").strip()
    if vendor_code:
        products = products.filter(vendor__code=vendor_code)
    freshness = request.query_params.get("freshness", "").strip()
    items = list(products)
    if freshness:
        items = [p for p in items if freshness_for(p, clock) == freshness]
    return Response(
        {
            "sample_clock": clock,
            "freshness_threshold": STALE_THRESHOLD_LABEL,
            "results": ProductSerializer(items, many=True, context={"clock": clock}).data,
        }
    )


@api_view(["GET"])
def product_detail_api(request, product_id: int):
    try:
        product = Product.objects.select_related("vendor").get(pk=product_id)
    except Product.DoesNotExist:
        return Response({"detail": "Product not found."}, status=status.HTTP_404_NOT_FOUND)
    clock = sample_clock()
    return Response(
        {
            "product": ProductSerializer(product, context={"clock": clock}).data,
            "reconciliation": OutcomeSerializer(product.outcomes.all(), many=True).data,
        }
    )


@api_view(["GET"])
def import_export(request, run_id: int):
    return export_reconciliation(run_id)

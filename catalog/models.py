"""Sample catalog models: vendors, products, import runs, record outcomes."""

from django.core.validators import MinValueValidator
from django.db import models


class Vendor(models.Model):
    code = models.CharField(max_length=32, unique=True)
    name = models.CharField(max_length=128)

    def __str__(self) -> str:
        return f"{self.code} — {self.name}"


class Product(models.Model):
    vendor = models.ForeignKey(Vendor, on_delete=models.CASCADE, related_name="products")
    vendor_sku = models.CharField(max_length=64)
    name = models.CharField(max_length=200)
    quantity = models.IntegerField(validators=[MinValueValidator(0)])
    # The vendor-supplied update time
    updated_at = models.DateTimeField(null=True, blank=True)
    recorded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["vendor", "vendor_sku"], name="unique_vendor_sku_per_vendor"
            ),
            models.CheckConstraint(condition=models.Q(quantity__gte=0), name="quantity_gte_zero"),
        ]
        ordering = ["vendor__code", "vendor_sku"]

    def __str__(self) -> str:
        return f"{self.vendor.code}/{self.vendor_sku}"


class ImportRun(models.Model):
    source = models.CharField(max_length=200)
    total_rows = models.IntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self) -> str:
        return f"ImportRun#{self.pk} {self.source}"

    def outcome_counts(self) -> dict[str, int]:
        counts = {outcome: 0 for outcome in RecordOutcome.Outcome.values}
        for outcome, total in (
            self.outcomes.values_list("outcome").annotate(total=models.Count("id"))
        ):
            counts[outcome] = total
        counts["accepted"] = counts[RecordOutcome.Outcome.CREATED] + counts[
            RecordOutcome.Outcome.UPDATED
        ]
        return counts


class RecordOutcome(models.Model):
    class Outcome(models.TextChoices):
        CREATED = "created", "Created"
        UPDATED = "updated", "Updated"
        UNCHANGED = "unchanged", "Unchanged"
        REJECTED = "rejected", "Rejected"
        CONFLICT = "conflict", "Conflict"

    run = models.ForeignKey(ImportRun, on_delete=models.CASCADE, related_name="outcomes")
    row_number = models.IntegerField()
    vendor_code = models.CharField(max_length=32, blank=True)
    vendor_sku = models.CharField(max_length=64, blank=True)
    product = models.ForeignKey(
        Product, on_delete=models.SET_NULL, null=True, blank=True, related_name="outcomes"
    )
    outcome = models.CharField(max_length=16, choices=Outcome.choices)
    reason_code = models.CharField(max_length=64, blank=True)
    reason_detail = models.TextField(blank=True)
    prior_name = models.CharField(max_length=200, null=True, blank=True)
    prior_quantity = models.IntegerField(null=True, blank=True)
    prior_updated_at = models.DateTimeField(null=True, blank=True)
    imported_name = models.CharField(max_length=200, null=True, blank=True)
    imported_quantity = models.IntegerField(null=True, blank=True)
    imported_updated_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["row_number"]

    def __str__(self) -> str:
        return f"row {self.row_number}: {self.outcome}"

from django.contrib import admin

from catalog.models import ImportRun, Product, RecordOutcome, Vendor


@admin.register(Vendor)
class VendorAdmin(admin.ModelAdmin):
    list_display = ("code", "name")
    search_fields = ("code", "name")


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ("vendor_sku", "name", "vendor", "quantity", "updated_at")
    list_filter = ("vendor",)
    search_fields = ("vendor_sku", "name")
    autocomplete_fields = ("vendor",)
    readonly_fields = ("recorded_at",)


class RecordOutcomeInline(admin.TabularInline):
    model = RecordOutcome
    extra = 0
    readonly_fields = (
        "row_number",
        "vendor_code",
        "vendor_sku",
        "product",
        "outcome",
        "reason_code",
        "reason_detail",
        "prior_name",
        "prior_quantity",
        "prior_updated_at",
        "imported_name",
        "imported_quantity",
        "imported_updated_at",
    )
    fields = readonly_fields
    show_change_link = True

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(ImportRun)
class ImportRunAdmin(admin.ModelAdmin):
    list_display = ("id", "source", "total_rows", "created_at")
    list_filter = ("created_at",)
    search_fields = ("source",)
    readonly_fields = ("source", "total_rows", "created_at")
    inlines = (RecordOutcomeInline,)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(RecordOutcome)
class RecordOutcomeAdmin(admin.ModelAdmin):
    list_display = ("row_number", "vendor_code", "vendor_sku", "outcome", "reason_code", "run")
    list_filter = ("outcome", "reason_code")
    search_fields = ("vendor_code", "vendor_sku", "reason_detail")
    readonly_fields = (
        "run",
        "row_number",
        "vendor_code",
        "vendor_sku",
        "product",
        "outcome",
        "reason_code",
        "reason_detail",
        "prior_name",
        "prior_quantity",
        "prior_updated_at",
        "imported_name",
        "imported_quantity",
        "imported_updated_at",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

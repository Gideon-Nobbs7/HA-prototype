"""Seed the two fictional vendors and the legacy product"""

from django.core.management.base import BaseCommand

from catalog.models import Product, Vendor

VENDORS = [
    ("NORTHWIND", "Northwind Furnishings (sample vendor)"),
    ("LAKEWOOD", "Lakewood Home Goods (sample vendor)"),
]


class Command(BaseCommand):
    help = "Create fictional sample vendors and the seeded legacy product."

    def handle(self, *args, **options):
        vendors = {}
        for code, name in VENDORS:
            vendors[code], created = Vendor.objects.get_or_create(
                code=code, defaults={"name": name}
            )
            self.stdout.write(f"{'created' if created else 'exists'} vendor {code}")
        product, created = Product.objects.get_or_create(
            vendor=vendors["LAKEWOOD"],
            vendor_sku="LW-LEGACY-01",
            defaults={
                "name": "Sample legacy oak side table (seeded)",
                "quantity": 3,
                "updated_at": None,
            },
        )
        self.stdout.write(
            f"{'created' if created else 'exists'} seeded product {product.vendor_sku}"
        )

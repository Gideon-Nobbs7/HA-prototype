from django.urls import path

from catalog import api, views

urlpatterns = [
    path("", views.import_page, name="import-page"),
    path("imports/<int:run_id>/", views.import_result, name="import-result"),
    path("imports/<int:run_id>/export.csv", views.export_reconciliation, name="import-export"),
    path("catalog/", views.catalog_page, name="catalog"),
    path("products/<int:product_id>/", views.product_detail, name="product-detail"),
    path("api/imports/", api.imports_create, name="api-imports-create"),
    path("api/imports/<int:run_id>/", api.import_detail, name="api-import-detail"),
    path("api/imports/<int:run_id>/export.csv", api.import_export, name="api-import-export"),
    path("api/products/", api.product_list, name="api-products"),
    path("api/products/<int:product_id>/", api.product_detail_api, name="api-product-detail"),
]

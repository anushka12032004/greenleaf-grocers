# Test Report

**Result: 26 passed in 5.06s**

| Item | Value |
|---|---|
| Framework | pytest 9.2.0 |
| Python | 3.12.3 |
| Flask / pandas | 3.1.3 / 3.0.6 |
| Test database | a new temporary SQLite file per test (`tmp_path`), never the real `greenleaf.db` |
| How to run | `python -m pytest -v` |

## What is covered

| Requirement | Tests |
|---|---|
| Login and roles | `test_admin_login_succeeds`, `test_wrong_password_is_rejected`, `test_passwords_are_stored_hashed`, `test_cashier_cannot_open_admin_pages`, `test_pages_require_login` |
| Billing logic and totals | `test_sale_deducts_stock_and_computes_total`, `test_same_product_twice_is_merged_and_checked_together`, `test_billing_endpoint_creates_bill_and_updates_stock` |
| Automatic stock deduction | `test_sale_deducts_stock_and_computes_total`, `test_billing_endpoint_creates_bill_and_updates_stock` |
| Validation (negative quantity, selling more than stock, bad discount, invalid dates) | `test_cannot_sell_more_than_stock_and_nothing_changes`, `test_bad_quantities_are_rejected`, `test_bad_discounts_are_rejected`, `test_empty_bill_is_rejected`, `test_product_validation`, `test_parse_date`, `test_reports_page_handles_bad_dates` |
| Friendly errors, no crashes | `test_billing_page_shows_friendly_error_not_a_crash`, `test_reports_page_handles_bad_dates` |
| CSV import | `test_csv_import_adds_good_rows_and_reports_bad_rows` |
| Data integrity | `test_product_with_sales_history_cannot_be_deleted`, `test_cannot_sell_more_than_stock_and_nothing_changes` (transaction rollback) |
| Reports and alerts | `test_alert_reports`, `test_kpis_top_products_and_forecast` |

## Results per test

| Test | Outcome |
|---|---|
| test_admin_login_succeeds | PASSED |
| test_wrong_password_is_rejected | PASSED |
| test_passwords_are_stored_hashed | PASSED |
| test_cashier_cannot_open_admin_pages | PASSED |
| test_pages_require_login | PASSED |
| test_sale_deducts_stock_and_computes_total | PASSED |
| test_cannot_sell_more_than_stock_and_nothing_changes | PASSED |
| test_bad_quantities_are_rejected[0] | PASSED |
| test_bad_quantities_are_rejected[-3] | PASSED |
| test_bad_quantities_are_rejected[abc] | PASSED |
| test_bad_quantities_are_rejected[] | PASSED |
| test_bad_quantities_are_rejected[2.5] | PASSED |
| test_bad_discounts_are_rejected[-5] | PASSED |
| test_bad_discounts_are_rejected[101] | PASSED |
| test_bad_discounts_are_rejected[lots] | PASSED |
| test_empty_bill_is_rejected | PASSED |
| test_same_product_twice_is_merged_and_checked_together | PASSED |
| test_billing_page_shows_friendly_error_not_a_crash | PASSED |
| test_billing_endpoint_creates_bill_and_updates_stock | PASSED |
| test_product_validation | PASSED |
| test_csv_import_adds_good_rows_and_reports_bad_rows | PASSED |
| test_product_with_sales_history_cannot_be_deleted | PASSED |
| test_parse_date | PASSED |
| test_alert_reports | PASSED |
| test_kpis_top_products_and_forecast | PASSED |
| test_reports_page_handles_bad_dates | PASSED |

All 26 test cases passed (18 test functions; several are parametrised). Requirement: at least 10 tests, met.

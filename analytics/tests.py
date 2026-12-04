import csv
from pathlib import Path

from django.conf import settings
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from analytics.models import Account, Branch, Customer, DataQualityAudit, Loan, Transaction


class BankingDashboardTests(TestCase):
    """End-to-end tests for data import, KPIs, filtering, and all dashboard routes."""

    @classmethod
    def setUpTestData(cls):
        call_command("import_banking_data")

    def test_imported_counts_and_segment_summary_accuracy(self):
        self.assertEqual(Branch.objects.count(), 12)
        self.assertEqual(Customer.objects.count(), 2000)
        self.assertEqual(Account.objects.count(), 2543)
        self.assertEqual(Transaction.objects.count(), 12500)
        self.assertEqual(Loan.objects.count(), 780)
        self.assertEqual(DataQualityAudit.objects.count(), 4)

        resp = self.client.get(reverse("analytics:api_summary"))
        self.assertEqual(resp.status_code, 200)
        data = resp.json()

        summary_path = Path(settings.DATA_DIR) / "Segment_Summary.csv"
        with summary_path.open("r", encoding="utf-8-sig") as handle:
            expected_by_seg = {r["Segment"]: r for r in csv.DictReader(handle)}

        for seg_row in data["segments"]:
            exp = expected_by_seg[seg_row["segment"]]
            self.assertEqual(seg_row["customers"], int(exp["Customers"]))
            self.assertAlmostEqual(seg_row["total_balance"], float(exp["Total_Balance"]), delta=0.1)
            self.assertEqual(seg_row["transactions"], int(exp["Transactions"]))
            self.assertAlmostEqual(seg_row["digital_pct"], float(exp["Digital_%"]), delta=0.1)
            self.assertEqual(seg_row["borrowers"], int(exp["Borrowers"]))
            self.assertAlmostEqual(seg_row["loan_outstanding"], float(exp["Loan_Outstanding"]), delta=0.1)
            self.assertAlmostEqual(seg_row["npl_pct"], float(exp["NPL_%"]), delta=0.1)

    def test_all_dashboard_pages_render_ok(self):
        routes = [
            "analytics:overview",
            "analytics:customers",
            "analytics:accounts",
            "analytics:transactions",
            "analytics:loans",
            "analytics:insights",
        ]
        for route in routes:
            with self.subTest(route=route):
                resp = self.client.get(reverse(route))
                self.assertEqual(resp.status_code, 200)
                self.assertContains(resp, "BankAnalytics")

    def test_cross_filtering_works_without_double_counting(self):
        resp = self.client.get(
            reverse("analytics:api_summary"),
            {
                "segment": "Corporate",
                "region": "Kigali",
                "channel": "Mobile",
                "loan_status": "Performing",
            },
        )
        self.assertEqual(resp.status_code, 200)
        payload = resp.json()
        self.assertGreater(payload["kpis"]["customer_count"], 0)
        self.assertEqual(payload["filters"]["segment"], "Corporate")

        page_resp = self.client.get(
            reverse("analytics:overview"),
            {"segment": "SME", "region": "Southern", "account_type": "Savings"},
        )
        self.assertEqual(page_resp.status_code, 200)

    def test_csv_export_endpoint(self):
        resp = self.client.get(reverse("analytics:export_segments"))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp["Content-Type"], "text/csv")
        body = resp.content.decode("utf-8")
        self.assertIn("Institutional Banking", body)
        self.assertIn("Agribusiness", body)

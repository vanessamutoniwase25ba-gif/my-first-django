import csv
from datetime import date
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import transaction

from analytics.models import (
    Account,
    Branch,
    Customer,
    DataQualityAudit,
    Loan,
    Transaction,
)


def _read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


class Command(BaseCommand):
    """Import banking assessment CSV datasets into SQLite and audit raw data quality."""

    help = "Imports Branches, Customers, Accounts, Transactions, and Loans CSV files."

    def handle(self, *args, **options):
        data_dir = Path(settings.DATA_DIR)

        raw_customers = _read_csv(data_dir / "Customers.csv")
        raw_accounts = _read_csv(data_dir / "Accounts.csv")
        raw_transactions = _read_csv(data_dir / "Transactions.csv")
        raw_loans = _read_csv(data_dir / "Loans.csv")

        missing_age_ids = {r["Customer_ID"] for r in raw_customers if not r["Age"].strip()}
        missing_balance_ids = {r["Account_ID"] for r in raw_accounts if not r["Balance"].strip()}
        missing_channel_ids = {r["Transaction_ID"] for r in raw_transactions if not r["Channel"].strip()}

        branches_rows = _read_csv(data_dir / "Branches.csv")
        customers_rows = _read_csv(data_dir / "Clean_Customers.csv")
        accounts_rows = _read_csv(data_dir / "Clean_Accounts.csv")
        transactions_rows = _read_csv(data_dir / "Clean_Transactions.csv")
        loans_rows = _read_csv(data_dir / "Clean_Loans.csv")

        with transaction.atomic():
            DataQualityAudit.objects.all().delete()
            Loan.objects.all().delete()
            Transaction.objects.all().delete()
            Account.objects.all().delete()
            Customer.objects.all().delete()
            Branch.objects.all().delete()

            Branch.objects.bulk_create(
                [
                    Branch(
                        branch_id=r["Branch_ID"],
                        branch_name=r["Branch_Name"],
                        region=r["Region"],
                        branch_type=r["Branch_Type"],
                    )
                    for r in branches_rows
                ]
            )

            Customer.objects.bulk_create(
                [
                    Customer(
                        customer_id=r["Customer_ID"],
                        branch_id=r["Branch_ID"],
                        segment=r["Segment"],
                        age=float(r["Age"]),
                        age_imputed=r["Customer_ID"] in missing_age_ids,
                        gender=r["Gender"],
                        customer_since=date.fromisoformat(r["Customer_Since"]),
                        region=r["Region"],
                        age_group=r["Age_Group"],
                        tenure_years=float(r["Tenure_Years"]),
                    )
                    for r in customers_rows
                ],
                batch_size=500,
            )

            Account.objects.bulk_create(
                [
                    Account(
                        account_id=r["Account_ID"],
                        customer_id=r["Customer_ID"],
                        account_type=r["Account_Type"],
                        balance=float(r["Balance"]),
                        balance_imputed=r["Account_ID"] in missing_balance_ids,
                        account_status=r["Account_Status"],
                        segment=r["Segment"],
                        region=r["Region"],
                        gender=r["Gender"],
                    )
                    for r in accounts_rows
                ],
                batch_size=500,
            )

            Transaction.objects.bulk_create(
                [
                    Transaction(
                        transaction_id=r["Transaction_ID"],
                        customer_id=r["Customer_ID"],
                        transaction_date=date.fromisoformat(r["Transaction_Date"]),
                        transaction_type=r["Transaction_Type"],
                        channel=r["Channel"],
                        channel_missing_raw=r["Transaction_ID"] in missing_channel_ids,
                        amount=float(r["Amount"]),
                        segment=r["Segment"],
                        region=r["Region"],
                        gender=r["Gender"],
                        month=r["Month"],
                        is_digital=r["Digital"].strip().lower() == "true",
                    )
                    for r in transactions_rows
                ],
                batch_size=1000,
            )

            over_principal_count = 0
            loan_objs = []
            for r in loans_rows:
                amount = float(r["Loan_Amount"])
                outstanding = float(r["Outstanding_Balance"])
                over_principal = outstanding > amount
                if over_principal:
                    over_principal_count += 1
                loan_objs.append(
                    Loan(
                        loan_id=r["Loan_ID"],
                        customer_id=r["Customer_ID"],
                        loan_type=r["Loan_Type"],
                        loan_amount=amount,
                        outstanding_balance=outstanding,
                        loan_status=r["Loan_Status"],
                        disbursement_date=date.fromisoformat(r["Disbursement_Date"]),
                        segment=r["Segment"],
                        region=r["Region"],
                        gender=r["Gender"],
                        is_over_principal=over_principal,
                    )
                )
            Loan.objects.bulk_create(loan_objs, batch_size=500)

            audits = [
                DataQualityAudit(
                    table_name="Customers.csv",
                    issue_title="Missing Customer Age Values",
                    severity="Medium",
                    affected_rows=len(missing_age_ids),
                    total_rows=len(raw_customers),
                    description=(
                        f"{len(missing_age_ids)} of {len(raw_customers)} customer records had blank Age values "
                        "in the raw extract, impacting age-group profiling."
                    ),
                    resolution=(
                        "Imputed missing ages using the dataset median (38.0 years) in Clean_Customers.csv "
                        "and retained an 'age_imputed' audit flag in the database."
                    ),
                ),
                DataQualityAudit(
                    table_name="Accounts.csv",
                    issue_title="Missing Account Balance Values",
                    severity="High",
                    affected_rows=len(missing_balance_ids),
                    total_rows=len(raw_accounts),
                    description=(
                        f"{len(missing_balance_ids)} of {len(raw_accounts)} accounts had blank Balance fields "
                        "in the raw extract, risking understatement of deposit totals."
                    ),
                    resolution=(
                        "Imputed missing balances with the median account balance (489,909.06 RWF) in "
                        "Clean_Accounts.csv and flagged those accounts with 'balance_imputed'."
                    ),
                ),
                DataQualityAudit(
                    table_name="Transactions.csv",
                    issue_title="Missing Transaction Channel Values",
                    severity="Medium",
                    affected_rows=len(missing_channel_ids),
                    total_rows=len(raw_transactions),
                    description=(
                        f"{len(missing_channel_ids)} of {len(raw_transactions)} transactions had empty Channel "
                        "labels in the raw extract, affecting digital vs traditional channel shares."
                    ),
                    resolution=(
                        "Standardized blank channels as 'Unknown' (classified non-digital conservatively) "
                        "in Clean_Transactions.csv and flagged them with 'channel_missing_raw'."
                    ),
                ),
                DataQualityAudit(
                    table_name="Loans.csv",
                    issue_title="Outstanding Balance Exceeds Original Loan Amount",
                    severity="High",
                    affected_rows=over_principal_count,
                    total_rows=len(raw_loans),
                    description=(
                        f"{over_principal_count} of {len(raw_loans)} loan records have Outstanding_Balance > Loan_Amount. "
                        "This may reflect capitalized interest/penalties or core-banking posting discrepancies."
                    ),
                    resolution=(
                        "Preserved exact figures for portfolio transparency while flagging all 206 facilities "
                        "with 'is_over_principal' for credit-operations reconciliation."
                    ),
                ),
            ]
            DataQualityAudit.objects.bulk_create(audits)

        self.stdout.write(
            self.style.SUCCESS(
                f"Imported {Branch.objects.count()} branches, {Customer.objects.count()} customers, "
                f"{Account.objects.count()} accounts, {Transaction.objects.count()} transactions, "
                f"{Loan.objects.count()} loans, and {DataQualityAudit.objects.count()} quality audit items."
            )
        )

from django.contrib import admin

from .models import Account, Branch, Customer, DataQualityAudit, Loan, Transaction


@admin.register(Branch)
class BranchAdmin(admin.ModelAdmin):
    list_display = ("branch_id", "branch_name", "region", "branch_type")
    list_filter = ("region", "branch_type")


@admin.register(Customer)
class CustomerAdmin(admin.ModelAdmin):
    list_display = ("customer_id", "segment", "region", "gender", "age", "age_group", "tenure_years")
    list_filter = ("segment", "region", "gender", "age_group", "age_imputed")
    search_fields = ("customer_id",)


@admin.register(Account)
class AccountAdmin(admin.ModelAdmin):
    list_display = ("account_id", "customer", "account_type", "balance", "account_status", "segment", "region")
    list_filter = ("account_type", "account_status", "segment", "region", "balance_imputed")
    search_fields = ("account_id", "customer__customer_id")


@admin.register(Transaction)
class TransactionAdmin(admin.ModelAdmin):
    list_display = ("transaction_id", "customer", "transaction_date", "transaction_type", "channel", "amount", "is_digital")
    list_filter = ("transaction_type", "channel", "is_digital", "segment", "region", "month")
    search_fields = ("transaction_id", "customer__customer_id")


@admin.register(Loan)
class LoanAdmin(admin.ModelAdmin):
    list_display = ("loan_id", "customer", "loan_type", "loan_amount", "outstanding_balance", "loan_status", "segment")
    list_filter = ("loan_type", "loan_status", "segment", "region", "is_over_principal")
    search_fields = ("loan_id", "customer__customer_id")


@admin.register(DataQualityAudit)
class DataQualityAuditAdmin(admin.ModelAdmin):
    list_display = ("table_name", "issue_title", "severity", "affected_rows", "total_rows")

from django.db import models


class Branch(models.Model):
    """Bank branch location and tier classification."""

    branch_id = models.CharField(max_length=16, primary_key=True)
    branch_name = models.CharField(max_length=100)
    region = models.CharField(max_length=50, db_index=True)
    branch_type = models.CharField(max_length=30)

    class Meta:
        verbose_name_plural = "Branches"
        ordering = ["branch_id"]

    def __str__(self) -> str:
        return f"{self.branch_name} ({self.region})"


class Customer(models.Model):
    """Banking customer profile with segment, demographics, and tenure."""

    customer_id = models.CharField(max_length=20, primary_key=True)
    branch = models.ForeignKey(Branch, on_delete=models.CASCADE, related_name="customers")
    segment = models.CharField(max_length=40, db_index=True)
    age = models.FloatField()
    age_imputed = models.BooleanField(default=False)
    gender = models.CharField(max_length=16, db_index=True)
    customer_since = models.DateField()
    region = models.CharField(max_length=50, db_index=True)
    age_group = models.CharField(max_length=20, db_index=True)
    tenure_years = models.FloatField()

    class Meta:
        ordering = ["customer_id"]

    def __str__(self) -> str:
        return f"{self.customer_id} - {self.segment}"


class Account(models.Model):
    """Customer deposit account (Savings, Current, Fixed Deposit)."""

    account_id = models.CharField(max_length=20, primary_key=True)
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name="accounts")
    account_type = models.CharField(max_length=30, db_index=True)
    balance = models.FloatField()
    balance_imputed = models.BooleanField(default=False)
    account_status = models.CharField(max_length=20, db_index=True)
    segment = models.CharField(max_length=40, db_index=True)
    region = models.CharField(max_length=50, db_index=True)
    gender = models.CharField(max_length=16, db_index=True)

    class Meta:
        ordering = ["-balance"]

    def __str__(self) -> str:
        return f"{self.account_id} ({self.account_type})"


class Transaction(models.Model):
    """Customer transaction across physical and digital banking channels."""

    transaction_id = models.CharField(max_length=24, primary_key=True)
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name="transactions")
    transaction_date = models.DateField(db_index=True)
    transaction_type = models.CharField(max_length=30, db_index=True)
    channel = models.CharField(max_length=30, db_index=True)
    channel_missing_raw = models.BooleanField(default=False)
    amount = models.FloatField()
    segment = models.CharField(max_length=40, db_index=True)
    region = models.CharField(max_length=50, db_index=True)
    gender = models.CharField(max_length=16, db_index=True)
    month = models.CharField(max_length=10, db_index=True)
    is_digital = models.BooleanField(default=False, db_index=True)

    class Meta:
        ordering = ["-transaction_date", "transaction_id"]

    def __str__(self) -> str:
        return f"{self.transaction_id} - {self.channel} ({self.amount:,.0f} RWF)"


class Loan(models.Model):
    """Credit facility / loan portfolio record with status and exposure."""

    loan_id = models.CharField(max_length=20, primary_key=True)
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name="loans")
    loan_type = models.CharField(max_length=30, db_index=True)
    loan_amount = models.FloatField()
    outstanding_balance = models.FloatField()
    loan_status = models.CharField(max_length=25, db_index=True)
    disbursement_date = models.DateField()
    segment = models.CharField(max_length=40, db_index=True)
    region = models.CharField(max_length=50, db_index=True)
    gender = models.CharField(max_length=16, db_index=True)
    is_over_principal = models.BooleanField(default=False)

    class Meta:
        ordering = ["-outstanding_balance"]

    def __str__(self) -> str:
        return f"{self.loan_id} ({self.loan_type} - {self.loan_status})"


class DataQualityAudit(models.Model):
    """Audited data quality finding comparing raw and cleaned datasets."""

    table_name = models.CharField(max_length=50)
    issue_title = models.CharField(max_length=120)
    severity = models.CharField(max_length=20)
    affected_rows = models.IntegerField()
    total_rows = models.IntegerField()
    description = models.TextField()
    resolution = models.TextField()

    class Meta:
        ordering = ["id"]

    def __str__(self) -> str:
        return f"{self.table_name}: {self.issue_title}"

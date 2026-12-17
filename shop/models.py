import uuid
from decimal import Decimal
from django.db import models
from django.contrib.auth.models import User
from django.utils import timezone


class CustomerProfile(models.Model):
    """Stores customer contact details, address, loyalty points, and role metadata."""
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='profile')
    phone_number = models.CharField(max_length=20)
    address = models.TextField(blank=True)
    city = models.CharField(max_length=100, default='Mumbai')
    loyalty_points = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.user.get_full_name() or self.user.username} ({self.phone_number})"


class Discount(models.Model):
    """
    Promotional or seasonal discount that Admin can create, update, toggle, or remove.
    Can apply globally to a scope (NEW, REFURBISHED, REPAIR, ALL) or to specific devices.
    """
    TYPE_CHOICES = [
        ('PERCENTAGE', 'Percentage (%)'),
        ('FIXED', 'Fixed Amount (₹)'),
    ]
    SCOPE_CHOICES = [
        ('ALL', 'All Purchases & Repairs'),
        ('NEW', 'New Phones Only'),
        ('REFURBISHED', 'Refurbished Phones Only'),
        ('REPAIR', 'Repair Services Only'),
    ]

    name = models.CharField(max_length=120)
    code = models.CharField(max_length=30, unique=True, help_text="Uppercase promo code (e.g. FESTIVE10)")
    discount_type = models.CharField(max_length=15, choices=TYPE_CHOICES, default='PERCENTAGE')
    value = models.DecimalField(max_digits=10, decimal_places=2, help_text="Percentage (0-90) or Flat Amount")
    scope = models.CharField(max_length=15, choices=SCOPE_CHOICES, default='ALL')
    min_order_amount = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    is_active = models.BooleanField(default=True)
    valid_from = models.DateField(default=timezone.localdate)
    valid_until = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-is_active', '-created_at']

    def __str__(self):
        unit = f"{self.value}%" if self.discount_type == 'PERCENTAGE' else f"₹{self.value}"
        return f"{self.name} [{self.code}] - {unit} ({self.get_scope_display()})"

    def is_currently_valid(self):
        if not self.is_active:
            return False
        today = timezone.now().date()
        if self.valid_from and today < self.valid_from:
            return False
        if self.valid_until and today > self.valid_until:
            return False
        return True

    def calculate_discount(self, base_amount: Decimal) -> Decimal:
        base_amount = Decimal(str(base_amount))
        if not self.is_currently_valid() or base_amount < self.min_order_amount:
            return Decimal('0.00')
        if self.discount_type == 'PERCENTAGE':
            disc = (base_amount * self.value) / Decimal('100.00')
        else:
            disc = self.value
        return min(disc.quantize(Decimal('0.01')), base_amount)


class OldPhoneTradeIn(models.Model):
    """
    Customer submission to sell an old mobile phone to the store.
    Admin inspects the device, approves/rejects it, sets final buyback payout,
    and can convert an approved old phone directly into a Refurbished MobileDevice in inventory!
    """
    CONDITION_CHOICES = [
        ('FLAWLESS', 'Flawless / Like New'),
        ('GOOD', 'Good (Minor Scratches, 100% Functional)'),
        ('FAIR', 'Fair (Visible Wear / Battery Aged)'),
        ('DAMAGED', 'Screen Cracked / Needs Repair'),
    ]
    STATUS_CHOICES = [
        ('PENDING', 'Pending Admin Inspection'),
        ('APPROVED', 'Approved & Bought by Store'),
        ('REJECTED', 'Rejected'),
        ('REFURBISHED_LISTED', 'Converted to Refurbished Stock'),
    ]

    seller = models.ForeignKey(User, on_delete=models.CASCADE, related_name='trade_ins')
    brand = models.CharField(max_length=80)
    model_name = models.CharField(max_length=120)
    storage_gb = models.PositiveIntegerField(default=128)
    ram_gb = models.PositiveIntegerField(default=8)
    color = models.CharField(max_length=50, default='Black')
    imei_number = models.CharField(max_length=20, unique=True, help_text="15-digit IMEI number")
    purchase_year = models.PositiveIntegerField(default=2023)
    condition = models.CharField(max_length=20, choices=CONDITION_CHOICES, default='GOOD')
    has_original_box = models.BooleanField(default=True)
    has_original_charger = models.BooleanField(default=True)
    customer_expected_price = models.DecimalField(max_digits=10, decimal_places=2)
    issue_description = models.TextField(blank=True, help_text="Any known defects or notes")

    # Admin inspection & evaluation fields
    status = models.CharField(max_length=25, choices=STATUS_CHOICES, default='PENDING')
    admin_evaluated_price = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    refurbishment_cost = models.DecimalField(
        max_digits=10, decimal_places=2, default=Decimal('0.00'),
        help_text="Cost incurred by shop to clean/repair before reselling as refurbished"
    )
    admin_inspection_notes = models.TextField(blank=True)
    inspected_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name='inspected_tradeins'
    )
    inspected_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"Trade-In #{self.id}: {self.brand} {self.model_name} (IMEI: {self.imei_number}) - {self.get_status_display()}"


class MobileDevice(models.Model):
    """
    Store inventory of mobile phones:
    - 'NEW': Brand new phones added by Admin.
    - 'REFURBISHED': Certified refurbished phones (either converted from an approved OldPhoneTradeIn or added directly).
    """
    CATEGORY_CHOICES = [
        ('NEW', 'Brand New Phone'),
        ('REFURBISHED', 'Certified Refurbished Phone'),
    ]

    brand = models.CharField(max_length=80)
    model_name = models.CharField(max_length=120)
    category = models.CharField(max_length=15, choices=CATEGORY_CHOICES, default='NEW')
    sku = models.CharField(max_length=40, unique=True)
    imei_or_serial = models.CharField(max_length=40, blank=True, help_text="IMEI for specific refurbished unit or batch code")
    ram_gb = models.PositiveIntegerField(default=8)
    storage_gb = models.PositiveIntegerField(default=128)
    color = models.CharField(max_length=50, default='Midnight Black')
    screen_size = models.CharField(max_length=40, default='6.7 inch AMOLED')
    battery_mah = models.PositiveIntegerField(default=5000)
    camera_specs = models.CharField(max_length=120, default='50MP + 12MP Dual Camera')
    processor = models.CharField(max_length=100, default='Octa-Core 5G Processor')
    warranty_months = models.PositiveIntegerField(default=12)

    base_price = models.DecimalField(max_digits=10, decimal_places=2)
    active_discount = models.ForeignKey(
        Discount, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='devices', help_text="Optional device-specific discount assigned by Admin"
    )
    stock_quantity = models.PositiveIntegerField(default=1)
    is_available = models.BooleanField(default=True)
    description = models.TextField(blank=True)

    # Link back to the old phone trade-in if this unit was sourced from a customer buyback
    source_trade_in = models.OneToOneField(
        OldPhoneTradeIn, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='refurbished_device'
    )
    refurbished_grade = models.CharField(
        max_length=30, blank=True,
        help_text="e.g., Grade A+ (Pristine), Grade A (Excellent), Grade B (Good)"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['category', '-created_at']

    def __str__(self):
        return f"[{self.get_category_display()}] {self.brand} {self.model_name} ({self.ram_gb}GB/{self.storage_gb}GB)"

    def get_automatic_discount_amount(self) -> Decimal:
        """Calculates built-in discount assigned directly to this device by Admin."""
        if self.active_discount and self.active_discount.is_currently_valid():
            return self.active_discount.calculate_discount(self.base_price)
        return Decimal('0.00')

    def get_selling_price(self) -> Decimal:
        """Price after device-level discount."""
        return (self.base_price - self.get_automatic_discount_amount()).quantize(Decimal('0.01'))


class PurchaseOrder(models.Model):
    """Records a customer buying a New or Refurbished mobile phone from the shop."""
    PAYMENT_CHOICES = [
        ('UPI', 'UPI / QR Instant Pay'),
        ('CARD', 'Credit / Debit Card'),
        ('NETBANKING', 'Net Banking'),
        ('CASH', 'Cash at Store Counter'),
        ('EMI', 'No-Cost Monthly EMI'),
    ]
    STATUS_CHOICES = [
        ('PAID', 'Completed & Paid'),
        ('DELIVERED', 'Handed Over / Delivered'),
        ('CANCELLED', 'Cancelled & Refunded'),
    ]

    buyer = models.ForeignKey(User, on_delete=models.CASCADE, related_name='purchase_orders')
    device = models.ForeignKey(MobileDevice, on_delete=models.PROTECT, related_name='orders')
    quantity = models.PositiveIntegerField(default=1)
    assigned_imei = models.CharField(max_length=30, help_text="Assigned device IMEI on invoice")

    unit_base_price = models.DecimalField(max_digits=10, decimal_places=2)
    device_discount_amount = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    promo_code_used = models.CharField(max_length=30, blank=True)
    promo_discount_amount = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    tax_amount = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'), help_text="18% GST included/calculated")
    total_payable = models.DecimalField(max_digits=10, decimal_places=2)

    payment_method = models.CharField(max_length=20, choices=PAYMENT_CHOICES, default='UPI')
    shipping_address = models.TextField()
    status = models.CharField(max_length=15, choices=STATUS_CHOICES, default='PAID')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"Order #{self.id} - {self.device.brand} {self.device.model_name} by {self.buyer.username}"

    @property
    def total_discount(self) -> Decimal:
        return self.device_discount_amount + self.promo_discount_amount


class RepairSlot(models.Model):
    """
    Time slots managed by Admin for mobile repair bookings.
    Admin can add new slots, adjust technician capacity, change timings, or pause/activate slots.
    """
    date = models.DateField()
    start_time = models.TimeField()
    end_time = models.TimeField()
    technician_name = models.CharField(max_length=100, default='Sr. Technician Rajesh Sharma')
    max_capacity = models.PositiveIntegerField(default=3, help_text="Max devices that can be repaired in this slot")
    booked_count = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    notes = models.CharField(max_length=200, blank=True, help_text="e.g., Express Screen & Battery Bench")

    class Meta:
        ordering = ['date', 'start_time']
        unique_together = ('date', 'start_time', 'technician_name')

    def __str__(self):
        return f"{self.date} ({self.start_time.strftime('%I:%M %p')} - {self.end_time.strftime('%I:%M %p')}) | Tech: {self.technician_name} [{self.available_capacity} left]"

    @property
    def available_capacity(self) -> int:
        return max(0, self.max_capacity - self.booked_count)

    @property
    def is_available_for_booking(self) -> bool:
        return self.is_active and self.available_capacity > 0


class RepairBooking(models.Model):
    """
    Customer booking a repair slot for their old/existing phone.
    Tracks diagnosis, parts replaced, repair discount, final cost, completion, and receipt generation.
    """
    ISSUE_CHOICES = [
        ('SCREEN', 'Cracked / Broken Display Replacement'),
        ('BATTERY', 'Battery Drain / New Battery Replacement'),
        ('CHARGING', 'Charging Port / IC Repair'),
        ('CAMERA', 'Camera Lens / Sensor Issue'),
        ('WATER', 'Water / Liquid Damage Treatment'),
        ('SOFTWARE', 'OS Flashing / Bootloop / Unlocking'),
        ('MOTHERBOARD', 'Motherboard / Chip-Level Micro-Soldering'),
        ('OTHER', 'General Diagnostics & Other Repair'),
    ]
    STATUS_CHOICES = [
        ('BOOKED', 'Slot Booked - Awaiting Drop-off'),
        ('DIAGNOSING', 'Device Received - Under Diagnosis'),
        ('IN_PROGRESS', 'Repair In Progress'),
        ('COMPLETED', 'Repair Completed & Paid'),
        ('CANCELLED', 'Cancelled'),
    ]

    STANDARD_ESTIMATES = {
        'SCREEN': Decimal('3500.00'),
        'BATTERY': Decimal('1800.00'),
        'CHARGING': Decimal('1200.00'),
        'CAMERA': Decimal('2400.00'),
        'WATER': Decimal('2800.00'),
        'SOFTWARE': Decimal('800.00'),
        'MOTHERBOARD': Decimal('4500.00'),
        'OTHER': Decimal('1000.00'),
    }

    customer = models.ForeignKey(User, on_delete=models.CASCADE, related_name='repair_bookings')
    slot = models.ForeignKey(RepairSlot, on_delete=models.PROTECT, related_name='bookings')
    device_brand = models.CharField(max_length=80)
    device_model = models.CharField(max_length=120)
    imei_number = models.CharField(max_length=20, blank=True)
    issue_type = models.CharField(max_length=20, choices=ISSUE_CHOICES, default='SCREEN')
    issue_description = models.TextField(help_text="Describe symptoms or damage in detail")

    estimated_cost = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('1500.00'))
    parts_replaced = models.CharField(max_length=255, blank=True, help_text="Filled by Admin/Technician during repair")
    service_charge = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('500.00'))
    parts_cost = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('1000.00'))
    discount_applied = models.ForeignKey(Discount, on_delete=models.SET_NULL, null=True, blank=True)
    discount_amount = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    tax_amount = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    final_cost = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('1500.00'))

    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='BOOKED')
    technician_remarks = models.TextField(blank=True)
    warranty_days = models.PositiveIntegerField(default=90, help_text="Post-repair warranty in days")
    is_paid = models.BooleanField(default=False)
    payment_method = models.CharField(max_length=20, default='UPI')
    created_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"Repair #{self.id}: {self.device_brand} {self.device_model} ({self.get_issue_type_display()}) - {self.get_status_display()}"


class Receipt(models.Model):
    """
    Unified, printable GST Invoice / Receipt generated automatically or on-demand for:
    1. Purchased Item (New Phone or Refurbished Phone)
    2. Repaired Item (Mobile Repair Service Invoice)
    3. Trade-In Buyback Voucher (When store buys an old phone from a user)
    """
    RECEIPT_TYPES = [
        ('PURCHASE', 'Mobile Purchase Tax Invoice'),
        ('REPAIR', 'Mobile Repair Service Receipt'),
        ('TRADEIN_BUYBACK', 'Old Phone Buyback Payment Voucher'),
    ]

    receipt_number = models.CharField(max_length=40, unique=True, editable=False)
    receipt_type = models.CharField(max_length=20, choices=RECEIPT_TYPES)
    customer = models.ForeignKey(User, on_delete=models.CASCADE, related_name='receipts')

    # Nullable links to the originating transaction
    purchase_order = models.OneToOneField(
        PurchaseOrder, on_delete=models.CASCADE, null=True, blank=True, related_name='receipt'
    )
    repair_booking = models.OneToOneField(
        RepairBooking, on_delete=models.CASCADE, null=True, blank=True, related_name='receipt'
    )
    trade_in = models.OneToOneField(
        OldPhoneTradeIn, on_delete=models.CASCADE, null=True, blank=True, related_name='receipt'
    )

    item_summary = models.CharField(max_length=255)
    subtotal = models.DecimalField(max_digits=10, decimal_places=2)
    discount_amount = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    tax_amount = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    grand_total = models.DecimalField(max_digits=10, decimal_places=2)
    payment_method = models.CharField(max_length=30, default='UPI')
    notes = models.TextField(blank=True)
    issued_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-issued_at']

    def save(self, *args, **kwargs):
        if not self.receipt_number:
            prefix = {
                'PURCHASE': 'INV-BUY',
                'REPAIR': 'INV-REP',
                'TRADEIN_BUYBACK': 'VCH-OLD',
            }.get(self.receipt_type, 'INV')
            date_part = timezone.now().strftime('%Y%m%d')
            short_uid = uuid.uuid4().hex[:6].upper()
            self.receipt_number = f"{prefix}-{date_part}-{short_uid}"
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.receipt_number} ({self.get_receipt_type_display()}) - ₹{self.grand_total}"

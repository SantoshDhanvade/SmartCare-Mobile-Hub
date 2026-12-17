from django.contrib import admin
from .models import (
    CustomerProfile,
    Discount,
    OldPhoneTradeIn,
    MobileDevice,
    PurchaseOrder,
    RepairSlot,
    RepairBooking,
    Receipt,
)


@admin.register(CustomerProfile)
class CustomerProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'phone_number', 'city', 'loyalty_points', 'created_at')
    search_fields = ('user__username', 'user__email', 'phone_number', 'city')


@admin.register(Discount)
class DiscountAdmin(admin.ModelAdmin):
    list_display = ('name', 'code', 'discount_type', 'value', 'scope', 'min_order_amount', 'is_active', 'valid_until')
    list_filter = ('discount_type', 'scope', 'is_active')
    search_fields = ('name', 'code')


@admin.register(MobileDevice)
class MobileDeviceAdmin(admin.ModelAdmin):
    list_display = ('brand', 'model_name', 'category', 'sku', 'base_price', 'stock_quantity', 'is_available')
    list_filter = ('category', 'brand', 'is_available')
    search_fields = ('brand', 'model_name', 'sku', 'imei_or_serial')


@admin.register(OldPhoneTradeIn)
class OldPhoneTradeInAdmin(admin.ModelAdmin):
    list_display = ('id', 'seller', 'brand', 'model_name', 'imei_number', 'condition', 'customer_expected_price', 'admin_evaluated_price', 'status')
    list_filter = ('status', 'condition', 'brand')
    search_fields = ('brand', 'model_name', 'imei_number', 'seller__username')


@admin.register(PurchaseOrder)
class PurchaseOrderAdmin(admin.ModelAdmin):
    list_display = ('id', 'buyer', 'device', 'quantity', 'total_payable', 'payment_method', 'status', 'created_at')
    list_filter = ('status', 'payment_method')
    search_fields = ('buyer__username', 'device__model_name', 'assigned_imei')


@admin.register(RepairSlot)
class RepairSlotAdmin(admin.ModelAdmin):
    list_display = ('date', 'start_time', 'end_time', 'technician_name', 'max_capacity', 'booked_count', 'is_active')
    list_filter = ('date', 'is_active', 'technician_name')


@admin.register(RepairBooking)
class RepairBookingAdmin(admin.ModelAdmin):
    list_display = ('id', 'customer', 'device_brand', 'device_model', 'issue_type', 'slot', 'final_cost', 'status', 'is_paid')
    list_filter = ('status', 'issue_type', 'is_paid')
    search_fields = ('customer__username', 'device_brand', 'device_model', 'imei_number')


@admin.register(Receipt)
class ReceiptAdmin(admin.ModelAdmin):
    list_display = ('receipt_number', 'receipt_type', 'customer', 'item_summary', 'grand_total', 'issued_at')
    list_filter = ('receipt_type',)
    search_fields = ('receipt_number', 'customer__username', 'item_summary')

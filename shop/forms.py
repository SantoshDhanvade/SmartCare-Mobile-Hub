from decimal import Decimal
from django import forms
from django.contrib.auth.models import User
from .models import (
    CustomerProfile,
    MobileDevice,
    OldPhoneTradeIn,
    RepairSlot,
    RepairBooking,
    Discount,
    PurchaseOrder,
)


class BootstrapFormMixin:
    """Automatically styles form fields with Bootstrap 5 classes."""
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field_name, field in self.fields.items():
            widget = field.widget
            if isinstance(widget, forms.CheckboxInput):
                widget.attrs['class'] = widget.attrs.get('class', '') + ' form-check-input'
            elif isinstance(widget, forms.Select):
                widget.attrs['class'] = widget.attrs.get('class', '') + ' form-select'
            else:
                widget.attrs['class'] = widget.attrs.get('class', '') + ' form-control'


class MultipleImageInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class MultipleImageField(forms.ImageField):
    widget = MultipleImageInput

    def clean(self, data, initial=None):
        if not data:
            return []
        if not isinstance(data, (list, tuple)):
            data = [data]
        return [super().clean(image, initial) for image in data]


class CustomerRegistrationForm(BootstrapFormMixin, forms.ModelForm):
    first_name = forms.CharField(max_length=50, required=True)
    last_name = forms.CharField(max_length=50, required=True)
    email = forms.EmailField(required=True)
    phone_number = forms.CharField(max_length=20, required=True)
    city = forms.CharField(max_length=100, required=True, initial='Mumbai')
    address = forms.CharField(widget=forms.Textarea(attrs={'rows': 2}), required=True)
    password = forms.CharField(widget=forms.PasswordInput)
    confirm_password = forms.CharField(widget=forms.PasswordInput)

    class Meta:
        model = User
        fields = ['username', 'first_name', 'last_name', 'email']

    def clean(self):
        cleaned_data = super().clean()
        p1 = cleaned_data.get('password')
        p2 = cleaned_data.get('confirm_password')
        if p1 and p2 and p1 != p2:
            raise forms.ValidationError("Passwords do not match.")
        return cleaned_data


class CheckoutForm(BootstrapFormMixin, forms.Form):
    quantity = forms.IntegerField(min_value=1, max_value=5, initial=1)
    promo_code = forms.CharField(
        max_length=30, required=False,
        help_text="Have a discount code? Enter it here (e.g., FESTIVE10, REFURB500)"
    )
    payment_method = forms.ChoiceField(choices=PurchaseOrder.PAYMENT_CHOICES, initial='UPI')
    shipping_address = forms.CharField(
        widget=forms.Textarea(attrs={'rows': 3}),
        help_text="Full delivery address or writes 'In-Store Pickup'"
    )


class OldPhoneTradeInForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = OldPhoneTradeIn
        fields = [
            'brand', 'model_name', 'storage_gb', 'ram_gb', 'color',
            'imei_number', 'purchase_year', 'condition',
            'has_original_box', 'has_original_charger',
            'customer_expected_price', 'issue_description',
        ]
        widgets = {
            'issue_description': forms.Textarea(attrs={'rows': 3, 'placeholder': 'Mention any scratches, battery health %, or replacements...'}),
        }

    def clean_imei_number(self):
        imei = self.cleaned_data['imei_number'].strip()
        if len(imei) < 10:
            raise forms.ValidationError("Please enter a valid IMEI/Serial number (at least 10 characters).")
        return imei


class AdminTradeInReviewForm(BootstrapFormMixin, forms.ModelForm):
    """Used by Admin to inspect an old phone, approve or reject it, and set buyback price."""
    class Meta:
        model = OldPhoneTradeIn
        fields = ['status', 'admin_evaluated_price', 'refurbishment_cost', 'admin_inspection_notes']
        widgets = {
            'admin_inspection_notes': forms.Textarea(attrs={'rows': 3}),
        }

    def clean(self):
        cleaned = super().clean()
        status = cleaned.get('status')
        eval_price = cleaned.get('admin_evaluated_price')
        if status in ['APPROVED', 'REFURBISHED_LISTED'] and (eval_price is None or eval_price <= Decimal('0')):
            raise forms.ValidationError("An approved buyback must have a positive Admin Evaluated Price.")
        return cleaned


class ConvertToRefurbishedForm(BootstrapFormMixin, forms.Form):
    """
    Allows Admin to convert an APPROVED old phone trade-in directly into a
    Refurbished MobileDevice in the shop inventory.
    """
    sku = forms.CharField(max_length=40, help_text="Unique SKU for refurbished stock")
    refurbished_grade = forms.ChoiceField(choices=[
        ('Grade A+ (Pristine Like-New)', 'Grade A+ (Pristine Like-New)'),
        ('Grade A (Excellent Certified)', 'Grade A (Excellent Certified)'),
        ('Grade B (Value Certified)', 'Grade B (Value Certified)'),
    ])
    selling_price = forms.DecimalField(max_digits=10, decimal_places=2, min_value=Decimal('500.00'))
    warranty_months = forms.IntegerField(min_value=1, max_value=24, initial=6)
    screen_size = forms.CharField(max_length=40, initial='6.5 inch OLED')
    battery_mah = forms.IntegerField(initial=4500)
    camera_specs = forms.CharField(max_length=120, initial='50MP Main Camera (Tested 100%)')
    processor = forms.CharField(max_length=100, initial='Octa-Core 5G')
    active_discount = forms.ModelChoiceField(
        queryset=Discount.objects.filter(is_active=True),
        required=False,
        empty_label="-- No Direct Device Discount --"
    )
    description = forms.CharField(
        widget=forms.Textarea(attrs={'rows': 3}),
        required=False,
        help_text="Refurbishment checklist summary & warranty notes"
    )


class RepairBookingForm(BootstrapFormMixin, forms.ModelForm):
    promo_code = forms.CharField(
        max_length=30, required=False,
        help_text="Optional repair discount code (e.g. REPAIR15)"
    )

    class Meta:
        model = RepairBooking
        fields = ['slot', 'device_brand', 'device_model', 'imei_number', 'issue_type', 'issue_description']
        widgets = {
            'issue_description': forms.Textarea(attrs={'rows': 3, 'placeholder': 'Explain what happened to the phone...'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Only display active slots that still have capacity
        active_slots = RepairSlot.objects.filter(is_active=True)
        valid_ids = [s.id for s in active_slots if s.available_capacity > 0]
        self.fields['slot'].queryset = RepairSlot.objects.filter(id__in=valid_ids)


class AdminMobileDeviceForm(BootstrapFormMixin, forms.ModelForm):
    """Admin form to add or update New or Refurbished mobile devices."""
    gallery_images = MultipleImageField(
        label='Device photos (multiple angles)',
        required=False,
        help_text='Select several phone photos, such as front, back, and side views.',
    )

    class Meta:
        model = MobileDevice
        fields = [
            'brand', 'model_name', 'category', 'sku', 'imei_or_serial',
            'ram_gb', 'storage_gb', 'color', 'screen_size', 'battery_mah',
            'camera_specs', 'processor', 'warranty_months', 'base_price',
            'active_discount', 'stock_quantity', 'is_available',
            'refurbished_grade', 'description',
        ]
        widgets = {
            'description': forms.Textarea(attrs={'rows': 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.order_fields([name for name in self.fields if name != 'gallery_images'] + ['gallery_images'])

    def clean_gallery_images(self):
        images = self.cleaned_data.get('gallery_images')
        if not images:
            return []
        if not isinstance(images, (list, tuple)):
            images = [images]
        if len(images) > 8:
            raise forms.ValidationError('Upload no more than 8 photos at a time.')
        return images


class AdminRepairSlotForm(BootstrapFormMixin, forms.ModelForm):
    """Admin form to create or adjust repair slots and capacities."""
    class Meta:
        model = RepairSlot
        fields = ['date', 'start_time', 'end_time', 'technician_name', 'max_capacity', 'is_active', 'notes']
        widgets = {
            'date': forms.DateInput(attrs={'type': 'date'}),
            'start_time': forms.TimeInput(attrs={'type': 'time'}),
            'end_time': forms.TimeInput(attrs={'type': 'time'}),
        }


class AdminRepairUpdateForm(BootstrapFormMixin, forms.ModelForm):
    """Admin form to update repair status, itemized costs, parts replaced, and trigger repair receipt."""
    class Meta:
        model = RepairBooking
        fields = [
            'status', 'parts_replaced', 'service_charge', 'parts_cost',
            'discount_applied', 'technician_remarks', 'warranty_days',
            'is_paid', 'payment_method',
        ]
        widgets = {
            'technician_remarks': forms.Textarea(attrs={'rows': 2}),
        }


class AdminDiscountForm(BootstrapFormMixin, forms.ModelForm):
    """Admin form to create or edit promotional discounts."""
    class Meta:
        model = Discount
        fields = [
            'name', 'code', 'discount_type', 'value', 'scope',
            'min_order_amount', 'is_active', 'valid_from', 'valid_until',
        ]
        widgets = {
            'valid_from': forms.DateInput(attrs={'type': 'date'}),
            'valid_until': forms.DateInput(attrs={'type': 'date'}),
        }

    def clean_code(self):
        return self.cleaned_data['code'].strip().upper()

import csv
from io import StringIO
import uuid
from decimal import Decimal
from pathlib import Path
from django.core.files.storage import default_storage
from django.http import HttpResponse, HttpResponseNotAllowed
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import login, logout, authenticate
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib.auth.models import User
from django.contrib import messages
from django.db.models import Sum, Count, Q
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme

from .models import (
    CustomerProfile,
    MobileDevice,
    OldPhoneTradeIn,
    PurchaseOrder,
    RepairSlot,
    RepairBooking,
    Discount,
    Receipt,
)
from .forms import (
    CustomerRegistrationForm,
    CheckoutForm,
    OldPhoneTradeInForm,
    AdminTradeInReviewForm,
    ConvertToRefurbishedForm,
    RepairBookingForm,
    AdminMobileDeviceForm,
    AdminRepairSlotForm,
    AdminRepairUpdateForm,
    AdminDiscountForm,
)


def is_staff_or_admin(user):
    return user.is_authenticated and (user.is_staff or user.is_superuser)


def staff_required(view_func):
    return user_passes_test(is_staff_or_admin, login_url='shop:admin_login')(view_func)


def save_device_images(device, images):
    for image in images:
        default_storage.save(f'mobile_devices/{device.pk}/{Path(image.name).name}', image)


def get_device_images(device):
    directory = f'mobile_devices/{device.pk}'
    try:
        _, filenames = default_storage.listdir(directory)
    except FileNotFoundError:
        return []
    return [
        {
            'name': f'{directory}/{filename}',
            'filename': filename,
            'url': default_storage.url(f'{directory}/{filename}'),
            'caption': Path(filename).stem.replace('_', ' ').replace('-', ' '),
        }
        for filename in sorted(
            filenames,
            key=lambda name: (0 if 'front' in name.lower() else 1, name.lower()),
        )
    ]


def delete_device_images(device):
    for image in get_device_images(device):
        default_storage.delete(image['name'])


def csv_download(filename, rows):
    output = StringIO(newline='')
    writer = csv.writer(output)
    for row in rows:
        writer.writerow([
            f"'{value}" if isinstance(value, str) and value.startswith(('=', '+', '-', '@', '\t', '\r')) else value
            for value in row
        ])
    response = HttpResponse('\ufeff' + output.getvalue(), content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    return response


# ==============================================================================
# PUBLIC & CUSTOMER VIEWS
# ==============================================================================

def home_view(request):
    """Storefront landing page showcasing New phones, Certified Refurbished phones, Repair booking, and Trade-In."""
    category_filter = request.GET.get('category', '')
    brand_filter = request.GET.get('brand', '')
    search_query = request.GET.get('q', '').strip()

    devices = MobileDevice.objects.filter(is_available=True, stock_quantity__gt=0)
    if category_filter in ['NEW', 'REFURBISHED']:
        devices = devices.filter(category=category_filter)
    if brand_filter:
        devices = devices.filter(brand__iexact=brand_filter)
    if search_query:
        devices = devices.filter(
            Q(brand__icontains=search_query) |
            Q(model_name__icontains=search_query) |
            Q(description__icontains=search_query)
        )
    devices = list(devices)
    for device in devices:
        device.gallery_images = get_device_images(device)

    new_phones = MobileDevice.objects.filter(category='NEW', is_available=True, stock_quantity__gt=0)[:6]
    refurbished_phones = MobileDevice.objects.filter(category='REFURBISHED', is_available=True, stock_quantity__gt=0)[:6]
    available_slots = [s for s in RepairSlot.objects.filter(is_active=True)[:6] if s.available_capacity > 0]
    brands = MobileDevice.objects.values_list('brand', flat=True).distinct()

    context = {
        'devices': devices,
        'new_phones': new_phones,
        'refurbished_phones': refurbished_phones,
        'available_slots': available_slots,
        'brands': brands,
        'selected_category': category_filter,
        'selected_brand': brand_filter,
        'search_query': search_query,
    }
    return render(request, 'shop/home.html', context)


def device_detail_view(request, pk):
    """Detailed specs, warranty, trade-in provenance (if refurbished), and checkout button."""
    device = get_object_or_404(MobileDevice, pk=pk)
    related_devices = MobileDevice.objects.filter(category=device.category, is_available=True).exclude(pk=pk)[:3]
    return render(request, 'shop/device_detail.html', {
        'device': device,
        'related_devices': related_devices,
        'device_images': get_device_images(device),
    })


@login_required
def buy_device_view(request, pk):
    """
    Allows a customer to buy a New or Certified Refurbished phone.
    Applies device-level discount + optional promo code, computes GST breakdown,
    decrements stock, awards loyalty points, and generates an official Purchase Receipt!
    """
    device = get_object_or_404(MobileDevice, pk=pk)
    if not device.is_available or device.stock_quantity < 1:
        messages.error(request, "Sorry, this device is currently out of stock.")
        return redirect('shop:device_detail', pk=pk)

    initial_address = ''
    if hasattr(request.user, 'profile') and request.user.profile.address:
        initial_address = f"{request.user.profile.address}, {request.user.profile.city}"

    if request.method == 'POST':
        form = CheckoutForm(request.POST)
        if form.is_valid():
            qty = form.cleaned_data['quantity']
            if qty > device.stock_quantity:
                messages.error(request, f"Only {device.stock_quantity} unit(s) available in stock.")
                return redirect('shop:buy_device', pk=pk)

            promo_code = form.cleaned_data['promo_code'].strip().upper()
            payment_method = form.cleaned_data['payment_method']
            shipping_address = form.cleaned_data['shipping_address']

            unit_base = device.base_price
            gross_subtotal = unit_base * Decimal(qty)
            unit_auto_disc = device.get_automatic_discount_amount()
            total_device_disc = unit_auto_disc * Decimal(qty)
            after_device_disc = gross_subtotal - total_device_disc

            promo_disc_amount = Decimal('0.00')
            applied_code = ''
            if promo_code:
                discount_obj = Discount.objects.filter(code=promo_code, is_active=True).first()
                if discount_obj and discount_obj.is_currently_valid():
                    if discount_obj.scope in ['ALL', device.category]:
                        promo_disc_amount = discount_obj.calculate_discount(after_device_disc)
                        if promo_disc_amount > 0:
                            applied_code = discount_obj.code
                            messages.success(request, f"Promo code '{applied_code}' applied! You saved ₹{promo_disc_amount}.")
                        else:
                            messages.warning(request, f"Order does not meet minimum spend (₹{discount_obj.min_order_amount}) for code {promo_code}.")
                    else:
                        messages.warning(request, f"Promo code '{promo_code}' is only valid for {discount_obj.get_scope_display()}.")
                else:
                    messages.warning(request, f"Promo code '{promo_code}' is invalid or expired. Proceeding without promo code.")

            net_amount = max(Decimal('0.00'), after_device_disc - promo_disc_amount)
            # Inclusive 18% GST representation (Tax portion = net_amount * 18 / 118)
            tax_amount = ((net_amount * Decimal('18.00')) / Decimal('118.00')).quantize(Decimal('0.01'))

            assigned_imei = device.imei_or_serial or f"358901{uuid.uuid4().int % 1000000000:09d}"

            order = PurchaseOrder.objects.create(
                buyer=request.user,
                device=device,
                quantity=qty,
                assigned_imei=assigned_imei,
                unit_base_price=unit_base,
                device_discount_amount=total_device_disc,
                promo_code_used=applied_code,
                promo_discount_amount=promo_disc_amount,
                tax_amount=tax_amount,
                total_payable=net_amount,
                payment_method=payment_method,
                shipping_address=shipping_address,
                status='PAID',
            )

            # Decrement stock
            device.stock_quantity -= qty
            if device.stock_quantity == 0:
                device.is_available = False
            device.save()

            # Award loyalty points (1 point per ₹100 spent)
            profile, _ = CustomerProfile.objects.get_or_create(
                user=request.user,
                defaults={'phone_number': ''}
            )
            earned_points = int(net_amount // Decimal('100'))
            profile.loyalty_points += earned_points
            profile.save()

            # Generate official Purchase Receipt
            receipt = Receipt.objects.create(
                receipt_type='PURCHASE',
                customer=request.user,
                purchase_order=order,
                item_summary=f"{device.get_category_display()}: {device.brand} {device.model_name} ({device.ram_gb}GB/{device.storage_gb}GB) x {qty} [IMEI: {assigned_imei}]",
                subtotal=gross_subtotal,
                discount_amount=total_device_disc + promo_disc_amount,
                tax_amount=tax_amount,
                grand_total=net_amount,
                payment_method=order.get_payment_method_display(),
                notes=f"Warranty: {device.warranty_months} Months Official Store Warranty. Loyalty Points Earned: +{earned_points} pts.",
            )

            messages.success(request, f"Purchase successful! Receipt #{receipt.receipt_number} has been generated.")
            return redirect('shop:receipt_detail', receipt_number=receipt.receipt_number)
    else:
        form = CheckoutForm(initial={'shipping_address': initial_address, 'quantity': 1})

    return render(request, 'shop/buy_device.html', {
        'device': device,
        'form': form,
    })


@login_required
def sell_old_phone_view(request):
    """
    Customer form to sell an old mobile phone to the shop.
    Submits request for Admin physical/diagnostic check and approval.
    """
    if request.method == 'POST':
        form = OldPhoneTradeInForm(request.POST)
        if form.is_valid():
            trade_in = form.save(commit=False)
            trade_in.seller = request.user
            trade_in.status = 'PENDING'
            trade_in.save()
            messages.success(
                request,
                f"Your old phone ({trade_in.brand} {trade_in.model_name}) has been submitted for Admin inspection! "
                "Once approved, a buyback payment voucher will be generated in your dashboard."
            )
            return redirect('shop:my_dashboard')
    else:
        form = OldPhoneTradeInForm()

    my_tradeins = OldPhoneTradeIn.objects.filter(seller=request.user)
    return render(request, 'shop/sell_old_phone.html', {
        'form': form,
        'my_tradeins': my_tradeins,
    })


@login_required
def book_repair_slot_view(request):
    """
    Allows customer to book an active repair slot for their old/damaged phone.
    Automatically calculates baseline estimate and applies any valid REPAIR discount code.
    """
    if request.method == 'POST':
        form = RepairBookingForm(request.POST)
        if form.is_valid():
            booking = form.save(commit=False)
            slot = booking.slot
            if not slot.is_available_for_booking:
                messages.error(request, "Sorry, the selected repair slot just filled up. Please choose another slot.")
                return redirect('shop:book_repair')

            booking.customer = request.user
            base_est = RepairBooking.STANDARD_ESTIMATES.get(booking.issue_type, Decimal('1500.00'))
            booking.estimated_cost = base_est
            booking.service_charge = Decimal('500.00')
            booking.parts_cost = max(Decimal('0.00'), base_est - Decimal('500.00'))

            promo_code = form.cleaned_data.get('promo_code', '').strip().upper()
            disc_amount = Decimal('0.00')
            if promo_code:
                disc_obj = Discount.objects.filter(code=promo_code, is_active=True).first()
                if disc_obj and disc_obj.is_currently_valid() and disc_obj.scope in ['ALL', 'REPAIR']:
                    disc_amount = disc_obj.calculate_discount(base_est)
                    booking.discount_applied = disc_obj
                    messages.success(request, f"Repair promo '{promo_code}' applied! Estimated savings: ₹{disc_amount}")
                else:
                    messages.warning(request, f"Promo code '{promo_code}' is not valid for repair services.")

            booking.discount_amount = disc_amount
            net_final = max(Decimal('0.00'), base_est - disc_amount)
            booking.tax_amount = ((net_final * Decimal('18.00')) / Decimal('118.00')).quantize(Decimal('0.01'))
            booking.final_cost = net_final
            booking.status = 'BOOKED'
            booking.save()

            # Increment booked count on the RepairSlot
            slot.booked_count += 1
            slot.save()

            messages.success(
                request,
                f"Repair Slot booked for {booking.device_brand} {booking.device_model} on "
                f"{slot.date} ({slot.start_time.strftime('%I:%M %p')})!"
            )
            return redirect('shop:my_dashboard')
    else:
        form = RepairBookingForm()

    available_slots = [s for s in RepairSlot.objects.filter(is_active=True) if s.available_capacity > 0]
    return render(request, 'shop/book_repair.html', {
        'form': form,
        'available_slots': available_slots,
        'estimates': RepairBooking.STANDARD_ESTIMATES,
    })


@login_required
def my_dashboard_view(request):
    """Customer portal showing all bought phones, sold old phones, repair bookings, and downloadable receipts."""
    orders = PurchaseOrder.objects.filter(buyer=request.user).select_related('device', 'receipt')
    trade_ins = OldPhoneTradeIn.objects.filter(seller=request.user).select_related('receipt')
    repairs = RepairBooking.objects.filter(customer=request.user).select_related('slot', 'receipt')
    receipts = Receipt.objects.filter(customer=request.user)
    profile, _ = CustomerProfile.objects.get_or_create(
        user=request.user,
        defaults={'phone_number': ''}
    )
    return render(request, 'shop/my_dashboard.html', {
        'orders': orders,
        'trade_ins': trade_ins,
        'repairs': repairs,
        'receipts': receipts,
        'profile': profile,
    })


@login_required
def receipt_detail_view(request, receipt_number):
    """
    Printable GST Tax Invoice / Service Receipt / Buyback Voucher view.
    Accessible by the receipt owner or any store Admin.
    """
    receipt = get_object_or_404(Receipt, receipt_number=receipt_number)
    if receipt.customer != request.user and not request.user.is_staff:
        messages.error(request, "You do not have permission to view this receipt.")
        return redirect('shop:my_dashboard')

    return render(request, 'shop/receipt_detail.html', {
        'receipt': receipt,
    })


# ==============================================================================
# AUTHENTICATION & USER MANAGEMENT
# ==============================================================================

def register_view(request):
    if request.user.is_authenticated:
        return redirect('shop:home')
    if request.method == 'POST':
        form = CustomerRegistrationForm(request.POST)
        if form.is_valid():
            user = form.save(commit=False)
            user.set_password(form.cleaned_data['password'])
            user.save()
            CustomerProfile.objects.create(
                user=user,
                phone_number=form.cleaned_data['phone_number'],
                city=form.cleaned_data['city'],
                address=form.cleaned_data['address'],
                loyalty_points=50,  # Welcome bonus points
            )
            login(request, user)
            messages.success(request, "Welcome! Your store account has been created with 50 bonus loyalty points.")
            return redirect('shop:home')
    else:
        form = CustomerRegistrationForm()
    return render(request, 'shop/register.html', {'form': form})


def login_view(request):
    if request.user.is_authenticated:
        return redirect('shop:admin_dashboard' if is_staff_or_admin(request.user) else 'shop:home')
    if request.method == 'POST':
        u = request.POST.get('username', '').strip()
        p = request.POST.get('password', '')
        user = authenticate(request, username=u, password=p)
        if user is not None:
            login(request, user)
            messages.success(request, f"Welcome back, {user.get_full_name() or user.username}!")
            next_url = request.GET.get('next')
            if next_url and url_has_allowed_host_and_scheme(
                next_url,
                allowed_hosts={request.get_host()},
                require_https=request.is_secure(),
            ):
                return redirect(next_url)
            if is_staff_or_admin(user):
                return redirect('shop:admin_dashboard')
            return redirect('shop:home')
        else:
            messages.error(request, "Invalid username or password.")
    return render(request, 'shop/login.html')


def admin_login_view(request):
    if request.user.is_authenticated and is_staff_or_admin(request.user):
        return redirect('shop:admin_dashboard')
    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '')
        user = authenticate(request, username=username, password=password)
        if user is not None and is_staff_or_admin(user):
            login(request, user)
            messages.success(request, f"Welcome, {user.get_full_name() or user.username}.")
            return redirect('shop:admin_dashboard')
        messages.error(request, "These credentials do not have store administrator access.")
    return render(request, 'shop/login.html', {'admin_login': True})


def logout_view(request):
    logout(request)
    messages.info(request, "You have been logged out.")
    return redirect('shop:home')


# ==============================================================================
# CUSTOM STORE ADMIN PORTAL VIEWS
# ==============================================================================

@staff_required
def admin_dashboard_view(request):
    """Comprehensive Store Admin control center with KPI metrics, queues, and quick actions."""
    total_sales_rev = PurchaseOrder.objects.filter(status__in=['PAID', 'DELIVERED']).aggregate(
        s=Sum('total_payable')
    )['s'] or Decimal('0.00')
    total_repair_rev = RepairBooking.objects.filter(status='COMPLETED').aggregate(
        s=Sum('final_cost')
    )['s'] or Decimal('0.00')
    total_buyback_spent = OldPhoneTradeIn.objects.filter(
        status__in=['APPROVED', 'REFURBISHED_LISTED']
    ).aggregate(s=Sum('admin_evaluated_price'))['s'] or Decimal('0.00')

    context = {
        'total_sales_rev': total_sales_rev,
        'total_repair_rev': total_repair_rev,
        'total_buyback_spent': total_buyback_spent,
        'new_devices_count': MobileDevice.objects.filter(category='NEW').count(),
        'refurb_devices_count': MobileDevice.objects.filter(category='REFURBISHED').count(),
        'pending_tradeins': OldPhoneTradeIn.objects.filter(status='PENDING'),
        'approved_unlisted_tradeins': OldPhoneTradeIn.objects.filter(status='APPROVED'),
        'active_repairs': RepairBooking.objects.exclude(status__in=['COMPLETED', 'CANCELLED']).select_related('slot', 'customer'),
        'recent_receipts': Receipt.objects.all()[:8],
        'total_users_count': User.objects.count(),
        'active_discounts_count': Discount.objects.filter(is_active=True).count(),
        'purchase_orders_count': PurchaseOrder.objects.count(),
    }
    return render(request, 'shop/admin_dashboard.html', context)


# --- 1. Admin Inventory Management (Add/Edit/Delete New & Refurbished Devices) ---

@staff_required
def admin_inventory_view(request, category=None):
    category = category or request.GET.get('category', '')
    if category not in {'NEW', 'REFURBISHED'}:
        category = ''
    device_query = MobileDevice.objects.select_related('active_discount', 'source_trade_in')
    if category:
        device_query = device_query.filter(category=category)
    devices = list(device_query.all())
    for device in devices:
        device.gallery_images = get_device_images(device)
    if request.method == 'POST':
        form_data = request.POST.copy()
        if category:
            form_data['category'] = category
        form = AdminMobileDeviceForm(form_data, request.FILES)
        if form.is_valid():
            device = form.save()
            save_device_images(device, form.cleaned_data['gallery_images'])
            messages.success(request, f"Added {device.get_category_display()} '{device.brand} {device.model_name}' to inventory.")
            if category == 'NEW':
                return redirect('shop:admin_new_inventory')
            if category == 'REFURBISHED':
                return redirect('shop:admin_refurb_inventory')
            return redirect('shop:admin_inventory')
    else:
        form = AdminMobileDeviceForm(initial={'category': category} if category else None)
    return render(request, 'shop/admin_inventory.html', {
        'devices': devices,
        'form': form,
        'category_filter': category,
        'category_title': {
            'NEW': 'New Phones',
            'REFURBISHED': 'Refurbished Phones',
        }.get(category, 'All Phones'),
        'add_title': {
            'NEW': 'Add New Phone',
            'REFURBISHED': 'Add Refurbished Phone',
        }.get(category, 'Add New or Refurbished Phone'),
    })


@staff_required
def admin_orders_view(request):
    status_filter = request.GET.get('status', '')
    orders_query = PurchaseOrder.objects.select_related('buyer', 'device', 'receipt')
    valid_statuses = {choice[0] for choice in PurchaseOrder.STATUS_CHOICES}
    if status_filter in valid_statuses:
        orders_query = orders_query.filter(status=status_filter)
    else:
        status_filter = ''
    orders = list(orders_query)
    if request.GET.get('format') == 'csv':
        rows = [[
            'Order ID', 'Date', 'Customer', 'Brand', 'Device', 'Category',
            'Quantity', 'Assigned IMEI', 'Status', 'Payment Method', 'Total',
        ]]
        rows.extend([
            [
                order.pk, order.created_at.strftime('%Y-%m-%d %H:%M'),
                order.buyer.username, order.device.brand, order.device.model_name,
                order.device.get_category_display(), order.quantity, order.assigned_imei,
                order.get_status_display(), order.get_payment_method_display(),
                order.total_payable,
            ]
            for order in orders
        ])
        return csv_download('mobile-shop-orders.csv', rows)
    return render(request, 'shop/admin_orders.html', {
        'orders': orders,
        'status_filter': status_filter,
        'status_choices': PurchaseOrder.STATUS_CHOICES,
    })


@staff_required
def admin_order_mark_delivered_view(request, pk):
    if request.method != 'POST':
        return HttpResponseNotAllowed(['POST'])
    order = get_object_or_404(PurchaseOrder, pk=pk)
    if order.status != 'PAID':
        messages.error(request, "Only paid orders can be marked as delivered.")
    else:
        order.status = 'DELIVERED'
        order.save(update_fields=['status'])
        messages.success(request, f"Order #{order.pk} marked as delivered.")
    return redirect('shop:admin_orders')


@staff_required
def admin_reports_view(request):
    report_type = request.GET.get('type', 'all')
    if report_type not in {'all', 'new', 'refurbished', 'sold'}:
        report_type = 'all'
    report_titles = {
        'all': 'All Inventory Stock',
        'new': 'New Phone Stock',
        'refurbished': 'Refurbished Phone Stock',
        'sold': 'Sold Devices',
    }

    if report_type == 'sold':
        orders = list(
            PurchaseOrder.objects.filter(status__in=['PAID', 'DELIVERED'])
            .select_related('buyer', 'device')
        )
        units_total = sum(order.quantity for order in orders)
        amount_total = sum((order.total_payable for order in orders), Decimal('0.00'))
        if request.GET.get('format') == 'csv':
            rows = [[
                'Order ID', 'Date', 'Customer', 'Brand', 'Device', 'Category',
                'Quantity', 'Assigned IMEI', 'Status', 'Total',
            ]]
            rows.extend([
                [
                    order.pk, order.created_at.strftime('%Y-%m-%d %H:%M'),
                    order.buyer.username, order.device.brand, order.device.model_name,
                    order.device.get_category_display(), order.quantity,
                    order.assigned_imei, order.get_status_display(), order.total_payable,
                ]
                for order in orders
            ])
            return csv_download('mobile-shop-sold-devices.csv', rows)
        return render(request, 'shop/admin_reports.html', {
            'report_type': report_type,
            'report_title': report_titles[report_type],
            'orders': orders,
            'units_total': units_total,
            'amount_total': amount_total,
            'generated_at': timezone.now(),
        })

    devices_query = MobileDevice.objects.all()
    if report_type == 'new':
        devices_query = devices_query.filter(category='NEW')
    elif report_type == 'refurbished':
        devices_query = devices_query.filter(category='REFURBISHED')
    devices = list(devices_query)
    for device in devices:
        device.stock_value = device.base_price * device.stock_quantity
    units_total = sum(device.stock_quantity for device in devices)
    amount_total = sum(
        (device.base_price * device.stock_quantity for device in devices),
        Decimal('0.00'),
    )
    if request.GET.get('format') == 'csv':
        rows = [[
            'Brand', 'Model', 'Category', 'SKU', 'Stock Quantity',
            'Base Price', 'Current Price', 'Availability',
        ]]
        rows.extend([
            [
                device.brand, device.model_name, device.get_category_display(),
                device.sku, device.stock_quantity, device.base_price,
                device.get_selling_price(),
                'Available' if device.is_available else 'Unavailable',
            ]
            for device in devices
        ])
        return csv_download(f'mobile-shop-{report_type}-stock.csv', rows)
    return render(request, 'shop/admin_reports.html', {
        'report_type': report_type,
        'report_title': report_titles[report_type],
        'devices': devices,
        'units_total': units_total,
        'amount_total': amount_total,
        'generated_at': timezone.now(),
    })


@staff_required
def admin_device_edit_view(request, pk):
    device = get_object_or_404(MobileDevice, pk=pk)
    if request.method == 'POST':
        form = AdminMobileDeviceForm(request.POST, request.FILES, instance=device)
        if form.is_valid():
            form.save()
            save_device_images(device, form.cleaned_data['gallery_images'])
            messages.success(request, f"Updated '{device.brand} {device.model_name}' successfully.")
            return redirect('shop:admin_inventory')
    else:
        form = AdminMobileDeviceForm(instance=device)
    return render(request, 'shop/admin_device_edit.html', {
        'form': form,
        'device': device,
        'device_images': get_device_images(device),
    })


@staff_required
def admin_device_delete_view(request, pk):
    device = get_object_or_404(MobileDevice, pk=pk)
    if request.method == 'POST':
        name = f"{device.brand} {device.model_name}"
        if device.orders.exists():
            device.is_available = False
            device.stock_quantity = 0
            device.save()
            messages.info(request, f"'{name}' has historical orders, so it was archived (marked unavailable) instead of hard-deleted.")
        else:
            delete_device_images(device)
            device.delete()
            messages.success(request, f"Removed '{name}' from inventory.")
    return redirect('shop:admin_inventory')


@staff_required
def admin_device_image_delete_view(request, pk):
    device = get_object_or_404(MobileDevice, pk=pk)
    if request.method == 'POST':
        filename = request.POST.get('filename', '')
        if not filename or '/' in filename or '\\' in filename:
            messages.error(request, "Invalid device photo.")
        else:
            image_name = f'mobile_devices/{device.pk}/{filename}'
            if default_storage.exists(image_name):
                default_storage.delete(image_name)
                messages.success(request, "Device photo removed.")
            else:
                messages.error(request, "Device photo was not found.")
    return redirect('shop:admin_device_edit', pk=device.pk)


# --- 2. Admin Old Phone Inspection, Approval & Conversion to Refurbished ---

@staff_required
def admin_tradeins_view(request):
    trade_ins = OldPhoneTradeIn.objects.select_related('seller', 'receipt', 'refurbished_device').all()
    return render(request, 'shop/admin_tradeins.html', {'trade_ins': trade_ins})


@staff_required
def admin_tradein_inspect_view(request, pk):
    """
    Admin checks a customer's submitted old mobile phone, records diagnostic remarks,
    approves/rejects it, and automatically issues a Buyback Payment Voucher receipt upon approval.
    """
    trade_in = get_object_or_404(OldPhoneTradeIn, pk=pk)
    if request.method == 'POST':
        form = AdminTradeInReviewForm(request.POST, instance=trade_in)
        if form.is_valid():
            obj = form.save(commit=False)
            obj.inspected_by = request.user
            obj.inspected_at = timezone.now()
            obj.save()

            if obj.status in ['APPROVED', 'REFURBISHED_LISTED'] and obj.admin_evaluated_price:
                # Generate or update Buyback Voucher Receipt for the seller
                Receipt.objects.update_or_create(
                    trade_in=obj,
                    defaults={
                        'receipt_type': 'TRADEIN_BUYBACK',
                        'customer': obj.seller,
                        'item_summary': f"Old Mobile Buyback: {obj.brand} {obj.model_name} ({obj.storage_gb}GB, {obj.get_condition_display()}) [IMEI: {obj.imei_number}]",
                        'subtotal': obj.admin_evaluated_price,
                        'discount_amount': Decimal('0.00'),
                        'tax_amount': Decimal('0.00'),
                        'grand_total': obj.admin_evaluated_price,
                        'payment_method': 'Store Instant Bank/UPI Payout',
                        'notes': f"Evaluated by {request.user.username}. Inspection Notes: {obj.admin_inspection_notes or 'Passed all 32-point hardware checks.'}",
                    }
                )
                messages.success(
                    request,
                    f"Trade-In #{obj.id} APPROVED at ₹{obj.admin_evaluated_price}! Buyback Voucher generated. "
                    "You can now list this bought old phone as a Certified Refurbished Phone."
                )
            else:
                messages.info(request, f"Trade-In #{obj.id} status updated to {obj.get_status_display()}.")
            return redirect('shop:admin_tradeins')
    else:
        initial_eval = trade_in.admin_evaluated_price or trade_in.customer_expected_price
        form = AdminTradeInReviewForm(instance=trade_in, initial={'admin_evaluated_price': initial_eval})

    return render(request, 'shop/admin_tradein_inspect.html', {
        'trade_in': trade_in,
        'form': form,
    })


@staff_required
def admin_convert_to_refurbished_view(request, pk):
    """
    Takes an APPROVED old mobile phone that the store bought from a customer
    and publishes it into the store catalog as a Certified Refurbished MobileDevice!
    """
    trade_in = get_object_or_404(OldPhoneTradeIn, pk=pk)
    if hasattr(trade_in, 'refurbished_device') and trade_in.refurbished_device is not None:
        messages.info(request, "This trade-in unit has already been listed in Refurbished inventory.")
        return redirect('shop:admin_inventory')

    buy_cost = trade_in.admin_evaluated_price or trade_in.customer_expected_price
    refurb_cost = trade_in.refurbishment_cost or Decimal('1500.00')
    suggested_resale = (buy_cost + refurb_cost + Decimal('2500.00')).quantize(Decimal('0.01'))
    suggested_sku = f"REF-{trade_in.brand[:3].upper()}-{trade_in.id:03d}-{trade_in.imei_number[-4:]}"

    if request.method == 'POST':
        form = ConvertToRefurbishedForm(request.POST)
        if form.is_valid():
            d = form.cleaned_data
            refurb_device = MobileDevice.objects.create(
                brand=trade_in.brand,
                model_name=trade_in.model_name,
                category='REFURBISHED',
                sku=d['sku'],
                imei_or_serial=trade_in.imei_number,
                ram_gb=trade_in.ram_gb,
                storage_gb=trade_in.storage_gb,
                color=trade_in.color,
                screen_size=d['screen_size'],
                battery_mah=d['battery_mah'],
                camera_specs=d['camera_specs'],
                processor=d['processor'],
                warranty_months=d['warranty_months'],
                base_price=d['selling_price'],
                active_discount=d['active_discount'],
                stock_quantity=1,
                is_available=True,
                source_trade_in=trade_in,
                refurbished_grade=d['refurbished_grade'],
                description=d['description'] or (
                    f"Certified Refurbished {trade_in.brand} {trade_in.model_name}. "
                    f"Sourced from verified store trade-in #{trade_in.id}, thoroughly restored and tested."
                ),
            )
            trade_in.status = 'REFURBISHED_LISTED'
            trade_in.save()
            messages.success(
                request,
                f"Converted Trade-In #{trade_in.id} into Certified Refurbished Phone '{refurb_device.brand} {refurb_device.model_name}' (SKU: {refurb_device.sku})!"
            )
            return redirect('shop:admin_inventory')
    else:
        form = ConvertToRefurbishedForm(initial={
            'sku': suggested_sku,
            'selling_price': suggested_resale,
            'warranty_months': 6,
            'description': f"Certified Refurbished unit (IMEI: {trade_in.imei_number}). Includes {trade_in.warranty_months if hasattr(trade_in, 'warranty_months') else 6}-month store warranty.",
        })

    return render(request, 'shop/admin_convert_refurbished.html', {
        'trade_in': trade_in,
        'form': form,
        'buy_cost': buy_cost,
        'refurb_cost': refurb_cost,
        'suggested_resale': suggested_resale,
    })


# --- 3. Admin Repair Slots & Repair Booking Management ---

@staff_required
def admin_repairs_view(request):
    """Manage repair time slots (add/adjust capacity/toggle) and process customer repair bookings."""
    slots = RepairSlot.objects.all()
    bookings = RepairBooking.objects.select_related('customer', 'slot', 'discount_applied', 'receipt').all()

    if request.method == 'POST':
        slot_form = AdminRepairSlotForm(request.POST)
        if slot_form.is_valid():
            slot = slot_form.save()
            messages.success(request, f"Created repair slot on {slot.date} ({slot.start_time} - {slot.end_time}).")
            return redirect('shop:admin_repairs')
    else:
        slot_form = AdminRepairSlotForm(initial={'date': timezone.now().date()})

    return render(request, 'shop/admin_repairs.html', {
        'slots': slots,
        'bookings': bookings,
        'slot_form': slot_form,
    })


@staff_required
def admin_slot_edit_view(request, pk):
    """Admin adjusts repair slot timings, technician, max capacity, or active status."""
    slot = get_object_or_404(RepairSlot, pk=pk)
    if request.method == 'POST':
        form = AdminRepairSlotForm(request.POST, instance=slot)
        if form.is_valid():
            form.save()
            messages.success(request, f"Updated Repair Slot #{slot.id} ({slot.date}).")
            return redirect('shop:admin_repairs')
    else:
        form = AdminRepairSlotForm(instance=slot)
    return render(request, 'shop/admin_slot_edit.html', {'form': form, 'slot': slot})


@staff_required
def admin_slot_delete_view(request, pk):
    slot = get_object_or_404(RepairSlot, pk=pk)
    if request.method == 'POST':
        if slot.bookings.exists():
            slot.is_active = False
            slot.save()
            messages.info(request, "Slot has existing bookings, so it was deactivated rather than deleted.")
        else:
            slot.delete()
            messages.success(request, "Repair slot removed.")
    return redirect('shop:admin_repairs')


@staff_required
def admin_repair_update_view(request, pk):
    """
    Admin updates a customer's repair job (parts replaced, service fee, parts cost, discount, status)
    and automatically generates/updates the official Repair Service Receipt when completed or paid.
    """
    booking = get_object_or_404(RepairBooking, pk=pk)
    if request.method == 'POST':
        form = AdminRepairUpdateForm(request.POST, instance=booking)
        if form.is_valid():
            job = form.save(commit=False)
            gross = (job.service_charge or Decimal('0.00')) + (job.parts_cost or Decimal('0.00'))
            disc_amt = Decimal('0.00')
            if job.discount_applied and job.discount_applied.is_currently_valid():
                disc_amt = job.discount_applied.calculate_discount(gross)
            job.discount_amount = disc_amt
            net_final = max(Decimal('0.00'), gross - disc_amt)
            job.tax_amount = ((net_final * Decimal('18.00')) / Decimal('118.00')).quantize(Decimal('0.01'))
            job.final_cost = net_final

            if job.status == 'COMPLETED':
                job.is_paid = True
                if not job.completed_at:
                    job.completed_at = timezone.now()
            job.save()

            # Generate or update Repair Receipt if completed or paid
            if job.status == 'COMPLETED' or job.is_paid:
                receipt, _ = Receipt.objects.update_or_create(
                    repair_booking=job,
                    defaults={
                        'receipt_type': 'REPAIR',
                        'customer': job.customer,
                        'item_summary': (
                            f"Mobile Repair Service: {job.device_brand} {job.device_model} - {job.get_issue_type_display()} "
                            f"(Parts: {job.parts_replaced or 'Standard Service'})"
                        ),
                        'subtotal': gross,
                        'discount_amount': disc_amt,
                        'tax_amount': job.tax_amount,
                        'grand_total': net_final,
                        'payment_method': job.payment_method,
                        'notes': (
                            f"Technician: {job.slot.technician_name}. Remarks: {job.technician_remarks or 'Tested OK'}. "
                            f"Post-Repair Warranty: {job.warranty_days} Days."
                        ),
                    }
                )
                messages.success(request, f"Repair #{job.id} updated & Repair Receipt #{receipt.receipt_number} generated!")
            else:
                messages.success(request, f"Repair #{job.id} status updated to {job.get_status_display()}.")
            return redirect('shop:admin_repairs')
    else:
        form = AdminRepairUpdateForm(instance=booking)

    return render(request, 'shop/admin_repair_update.html', {
        'booking': booking,
        'form': form,
    })


# --- 4. Admin Discounts Management (Add, Update, Toggle, Remove) ---

@staff_required
def admin_discounts_view(request):
    discounts = Discount.objects.all()
    if request.method == 'POST':
        form = AdminDiscountForm(request.POST)
        if form.is_valid():
            disc = form.save()
            messages.success(request, f"Created discount '{disc.name}' (Code: {disc.code}).")
            return redirect('shop:admin_discounts')
    else:
        form = AdminDiscountForm()
    return render(request, 'shop/admin_discounts.html', {'discounts': discounts, 'form': form})


@staff_required
def admin_discount_edit_view(request, pk):
    disc = get_object_or_404(Discount, pk=pk)
    if request.method == 'POST':
        form = AdminDiscountForm(request.POST, instance=disc)
        if form.is_valid():
            form.save()
            messages.success(request, f"Updated discount '{disc.code}'.")
            return redirect('shop:admin_discounts')
    else:
        form = AdminDiscountForm(instance=disc)
    return render(request, 'shop/admin_discount_edit.html', {'form': form, 'discount': disc})


@staff_required
def admin_discount_delete_view(request, pk):
    disc = get_object_or_404(Discount, pk=pk)
    if request.method == 'POST':
        code = disc.code
        disc.delete()
        messages.success(request, f"Deleted discount code '{code}'.")
    return redirect('shop:admin_discounts')


# --- 5. Admin Store Users & Receipts Directory ---

@staff_required
def admin_users_view(request):
    """View and manage registered store users, their loyalty points, roles, and transaction counts."""
    users = User.objects.select_related('profile').annotate(
        orders_count=Count('purchase_orders', distinct=True),
        tradeins_count=Count('trade_ins', distinct=True),
        repairs_count=Count('repair_bookings', distinct=True),
    ).order_by('-date_joined')

    if request.method == 'POST':
        action = request.POST.get('action')
        target_id = request.POST.get('user_id')
        target_user = get_object_or_404(User, pk=target_id)
        if action == 'toggle_staff' and target_user != request.user:
            target_user.is_staff = not target_user.is_staff
            target_user.save()
            role_label = "Store Admin/Staff" if target_user.is_staff else "Customer"
            messages.success(request, f"Updated {target_user.username} role to {role_label}.")
        elif action == 'add_points':
            pts = int(request.POST.get('points', 0))
            prof, _ = CustomerProfile.objects.get_or_create(user=target_user, defaults={'phone_number': ''})
            prof.loyalty_points = max(0, prof.loyalty_points + pts)
            prof.save()
            messages.success(request, f"Adjusted loyalty points for {target_user.username} (Now: {prof.loyalty_points} pts).")
        return redirect('shop:admin_users')

    return render(request, 'shop/admin_users.html', {'users': users})

from io import BytesIO
from decimal import Decimal
from tempfile import TemporaryDirectory
from django.core.files.storage import default_storage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.contrib.auth.models import User
from django.urls import reverse
from django.utils import timezone
from PIL import Image
from .models import (
    Discount,
    MobileDevice,
    OldPhoneTradeIn,
    PurchaseOrder,
    RepairSlot,
    RepairBooking,
    Receipt,
)


class MobileShopWorkflowTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser('admin_test', 'admin@test.com', 'pass123')
        self.customer = User.objects.create_user('cust_test', 'cust@test.com', 'pass123')
        self.discount = Discount.objects.create(
            name='10% Off All',
            code='SAVE10',
            discount_type='PERCENTAGE',
            value=Decimal('10.00'),
            scope='ALL',
            is_active=True,
        )
        self.device = MobileDevice.objects.create(
            brand='Samsung',
            model_name='Galaxy S24',
            category='NEW',
            sku='SAM-S24-01',
            base_price=Decimal('70000.00'),
            active_discount=self.discount,
            stock_quantity=5,
        )

    def test_discount_calculation_and_selling_price(self):
        self.assertEqual(self.device.get_automatic_discount_amount(), Decimal('7000.00'))
        self.assertEqual(self.device.get_selling_price(), Decimal('63000.00'))

    def test_homepage_renders_discounted_devices(self):
        response = self.client.get('/')

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Admin Login')
        self.assertContains(response, 'Samsung Galaxy S24')
        self.assertContains(response, '₹63000.00')

    def test_admin_login_restricts_customers(self):
        response = self.client.get(reverse('shop:admin_login'))
        self.assertContains(response, 'Administrator Login')

        response = self.client.post(reverse('shop:admin_login'), {
            'username': self.customer.username,
            'password': 'pass123',
        })

        self.assertEqual(response.status_code, 200)
        self.assertNotIn('_auth_user_id', self.client.session)

        response = self.client.post(reverse('shop:admin_login'), {
            'username': self.admin.username,
            'password': 'pass123',
        })
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response['Location'], reverse('shop:admin_dashboard'))

    def test_admin_can_upload_and_remove_device_photos(self):
        self.client.force_login(self.admin)
        device_data = {
            'brand': 'Test',
            'model_name': 'Gallery Phone',
            'category': 'NEW',
            'sku': 'TEST-GALLERY-01',
            'ram_gb': '8',
            'storage_gb': '128',
            'color': 'Black',
            'screen_size': '6.5 inch display',
            'battery_mah': '4500',
            'camera_specs': '50MP camera',
            'processor': 'Octa-Core',
            'warranty_months': '12',
            'base_price': '10000.00',
            'stock_quantity': '3',
            'is_available': 'on',
            'gallery_images': [
                self.make_image('phone-front.png'),
                self.make_image('phone-back.png'),
                self.make_image('phone-side.png'),
            ],
        }

        with TemporaryDirectory() as media_root, self.settings(MEDIA_ROOT=media_root):
            response = self.client.post(reverse('shop:admin_inventory'), device_data)
            self.assertEqual(
                response.status_code,
                302,
                response.context['form'].errors if response.context else response.content[:1000],
            )
            self.assertEqual(response['Location'], reverse('shop:admin_inventory'))

            device = MobileDevice.objects.get(sku='TEST-GALLERY-01')
            image_directory = f'mobile_devices/{device.pk}'
            _, filenames = default_storage.listdir(image_directory)
            self.assertEqual(len(filenames), 3)

            response = self.client.get(reverse('shop:device_detail', args=[device.pk]))
            self.assertContains(response, 'phone front')
            self.assertContains(response, 'phone back')
            self.assertContains(response, 'phone side')

            response = self.client.post(
                reverse('shop:admin_device_image_delete', args=[device.pk]),
                {'filename': filenames[0]},
            )
            self.assertRedirects(response, reverse('shop:admin_device_edit', args=[device.pk]))
            _, remaining_filenames = default_storage.listdir(image_directory)
            self.assertEqual(len(remaining_filenames), 2)

    def test_admin_inventory_pages_select_new_and_refurbished_categories(self):
        self.client.force_login(self.admin)

        new_response = self.client.get(reverse('shop:admin_new_inventory'))
        refurbished_response = self.client.get(reverse('shop:admin_refurb_inventory'))

        self.assertEqual(new_response.status_code, 200)
        self.assertEqual(new_response.context['form']['category'].value(), 'NEW')
        self.assertEqual(refurbished_response.status_code, 200)
        self.assertEqual(refurbished_response.context['form']['category'].value(), 'REFURBISHED')

    def test_admin_navigation_is_available_on_receipt_pages(self):
        receipt = Receipt.objects.create(
            receipt_type='PURCHASE',
            customer=self.customer,
            item_summary='Test device',
            subtotal=Decimal('100.00'),
            grand_total=Decimal('100.00'),
        )
        self.client.force_login(self.admin)

        response = self.client.get(reverse('shop:receipt_detail', args=[receipt.receipt_number]))

        self.assertEqual(response.status_code, 200)
        navigation = response.content.decode().split(
            '<ul class="navbar-nav me-auto mb-2 mb-lg-0">', 1
        )[1].split('</ul>', 1)[0]
        self.assertIn('Admin Dashboard', navigation)
        self.assertIn('Inventory', navigation)
        self.assertIn('Orders', navigation)
        self.assertNotIn('Buy New Phone', navigation)
        self.assertNotIn('Sell Old Phone', navigation)

    def test_admin_can_view_and_export_orders_and_stock_reports(self):
        order = PurchaseOrder.objects.create(
            buyer=self.customer,
            device=self.device,
            quantity=2,
            assigned_imei='TEST-IMEI-001',
            unit_base_price=self.device.base_price,
            total_payable=Decimal('126000.00'),
            shipping_address='In-store pickup',
            status='PAID',
        )
        self.client.force_login(self.admin)

        orders_response = self.client.get(reverse('shop:admin_orders'))
        orders_csv = self.client.get(reverse('shop:admin_orders'), {'format': 'csv'})
        sold_report = self.client.get(reverse('shop:admin_reports'), {'type': 'sold'})
        stock_csv = self.client.get(reverse('shop:admin_reports'), {'type': 'new', 'format': 'csv'})

        self.assertContains(orders_response, f'#{order.pk}')
        self.assertContains(orders_response, 'Print / Save PDF')
        self.assertEqual(orders_csv['Content-Type'], 'text/csv; charset=utf-8')
        self.assertIn('TEST-IMEI-001', orders_csv.content.decode('utf-8-sig'))
        self.assertContains(sold_report, 'TEST-IMEI-001')
        self.assertIn('Samsung', stock_csv.content.decode('utf-8-sig'))

        response = self.client.post(reverse('shop:admin_order_delivered', args=[order.pk]))
        order.refresh_from_db()
        self.assertEqual(response.status_code, 302)
        self.assertEqual(order.status, 'DELIVERED')

    def test_old_phone_tradein_to_refurbished_and_receipt(self):
        trade = OldPhoneTradeIn.objects.create(
            seller=self.customer,
            brand='Apple',
            model_name='iPhone 13',
            imei_number='359988776655443',
            customer_expected_price=Decimal('32000.00'),
            status='APPROVED',
            admin_evaluated_price=Decimal('30000.00'),
        )
        refurb = MobileDevice.objects.create(
            brand=trade.brand,
            model_name=trade.model_name,
            category='REFURBISHED',
            sku='REF-IP13-01',
            base_price=Decimal('36000.00'),
            source_trade_in=trade,
        )
        self.assertEqual(refurb.category, 'REFURBISHED')
        self.assertEqual(trade.refurbished_device, refurb)

    def test_repair_slot_capacity_and_receipt_generation(self):
        slot = RepairSlot.objects.create(
            date=timezone.now().date(),
            start_time='10:00:00',
            end_time='12:00:00',
            max_capacity=2,
            booked_count=1,
        )
        self.assertEqual(slot.available_capacity, 1)
        self.assertTrue(slot.is_available_for_booking)
        booking = RepairBooking.objects.create(
            customer=self.customer,
            slot=slot,
            device_brand='OnePlus',
            device_model='11R',
            issue_type='SCREEN',
            issue_description='Broken glass',
            final_cost=Decimal('3500.00'),
            status='COMPLETED',
            is_paid=True,
        )
        receipt = Receipt.objects.create(
            receipt_type='REPAIR',
            customer=self.customer,
            repair_booking=booking,
            item_summary='OnePlus 11R Screen Repair',
            subtotal=Decimal('3500.00'),
            grand_total=Decimal('3500.00'),
        )
        self.assertTrue(receipt.receipt_number.startswith('INV-REP-'))

    @staticmethod
    def make_image(name):
        image = Image.new('RGB', (8, 8), color='blue')
        image_file = BytesIO()
        image.save(image_file, format='PNG')
        return SimpleUploadedFile(name, image_file.getvalue(), content_type='image/png')


class EmptyShopStartupTests(TestCase):
    def test_homepage_renders_without_catalog_or_seed_data(self):
        response = self.client.get('/')

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Available Smartphones (0)')
        self.assertContains(response, 'No mobile phones matched your filter criteria.')

    def test_customer_can_register_without_preexisting_accounts(self):
        response = self.client.post(reverse('shop:register'), {
            'username': 'first_customer',
            'first_name': 'First',
            'last_name': 'Customer',
            'email': 'first@example.com',
            'phone_number': '5551234567',
            'city': 'Mumbai',
            'address': 'Test address',
            'password': 'StrongPassword123!',
            'confirm_password': 'StrongPassword123!',
        })

        self.assertEqual(response.status_code, 302)
        self.assertTrue(User.objects.filter(username='first_customer').exists())


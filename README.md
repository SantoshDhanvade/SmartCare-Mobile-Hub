# SmartCare Mobile Hub — Django Mobile Shop Management System

A complete **Python Django** mobile shop management system supporting:
1. **Buy New & Certified Refurbished Mobile Phones**: Full catalog with search/filter, automated device discounts, stackable checkout promo codes, GST tax calculation, stock management, and loyalty points.
2. **Sell Old Phone (Customer Trade-In Workflow)**: Customers submit their old phone with IMEI, specs, condition, and expected price.
3. **Admin Old Phone Inspection, Approval & Conversion to Refurbished Stock**:
   - Store Admin inspects pending old phones, records 32-point hardware notes, approves/rejects the buyback, and automatically issues an official **Old Phone Buyback Payment Voucher Receipt**.
   - With one click (`+ Add as Refurbished`), Admin converts an approved bought old phone directly into a **Certified Refurbished Phone** in the store catalog linked to its original trade-in provenance.
4. **Book Repair Slot for Old/Damaged Phones & Admin Repair Slot Adjustment**:
   - Customers choose an active technician time slot, select issue type (Screen, Battery, Charging Port, Water Damage, Motherboard, etc.), view transparent estimates, and apply repair promo codes.
   - Store Admin creates new repair slots, adjusts slot capacity/timings/technicians, updates repair progress & replaced parts, and generates an official **Mobile Repair Service Receipt**.
5. **Admin Discount Management**: Add, update, toggle, or remove percentage (`%`) and flat (`₹`) discount campaigns scoped to `ALL`, `NEW`, `REFURBISHED`, or `REPAIR`.
6. **Printable Official Receipts & GST Invoices**: Unified receipt engine (`INV-BUY-...`, `INV-REP-...`, `VCH-OLD-...`) with browser print/PDF layout.
7. **Store User & Loyalty Management**: Customer profiles, loyalty point rewards, and Admin role controls.
8. **Admin Stock & Order Reports**: Separate new/refurbished inventory pages, customer device orders, printable stock/sales reports, browser PDF printing, and CSV downloads.

## Quick Start

```bash
# Create and activate a virtual environment (optional but recommended)
python -m venv venv
source venv/bin/activate   # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Create the database tables
python manage.py migrate

# Create your administrator account; choose your own username and password
python manage.py createsuperuser

# Start the development server
python manage.py runserver
```

Open **http://127.0.0.1:8000/** in your browser.

The database starts with an empty product catalog and no customer accounts. The homepage still loads; register customer accounts through the site and add phones from the Admin Inventory pages. There is no sample-data seed command; inventory is managed in the database through the application.

Use **Admin Login** in the top navigation or open **http://127.0.0.1:8000/manage/login/**. The credentials are the ones you chose with `createsuperuser`.

Administrators can manage inventory, upload multiple product photos in the inventory form, and remove photos from the device edit page. Uploaded images are stored under `media/mobile_devices/`; the storefront includes original illustrations until product photos are uploaded.

The admin dashboard links to separate new-phone and refurbished-phone inventory pages, customer device orders, and reports for all stock, new stock, refurbished stock, and sold devices. Reports can be printed or saved as PDF through the browser print dialog, or downloaded as CSV.

If you are reusing an existing database, back it up before migrating.

## Database Tables

The tables below are present after applying migrations. Each table is documented by column name, SQLite/Django type, constraints, and purpose.

### `auth_group`

Stores named Django permission groups.

| Column | Type | Key constraints | Description |
|---|---|---|---|
| `id` | Integer | **Primary key**, auto-increment | Unique group identifier. |
| `name` | varchar(150) | **NOT NULL**, **UNIQUE** | Unique permission-group name. |

### `auth_group_permissions`

Links permissions to Django permission groups.

| Column | Type | Key constraints | Description |
|---|---|---|---|
| `id` | Integer | **Primary key**, auto-increment | Unique join-row identifier. |
| `group_id` | Integer | **NOT NULL**, **FOREIGN KEY** -> `auth_group.id` | Group receiving the permission. |
| `permission_id` | Integer | **NOT NULL**, **FOREIGN KEY** -> `auth_permission.id` | Assigned permission. |

**Unique constraint:** (`group_id`, `permission_id`) prevents duplicate assignments.

### `auth_permission`

Stores generated Django model permissions.

| Column | Type | Key constraints | Description |
|---|---|---|---|
| `id` | Integer | **Primary key**, auto-increment | Unique permission identifier. |
| `content_type_id` | Integer | **NOT NULL**, **FOREIGN KEY** -> `django_content_type.id` | Application model governed by the permission. |
| `codename` | varchar(100) | **NOT NULL** | Machine-readable permission name, such as `add_mobiledevice`. |
| `name` | varchar(255) | **NOT NULL** | Human-readable permission name. |

**Unique constraint:** (`content_type_id`, `codename`).

### `auth_user`

Stores Django login accounts for administrators and customers.

| Column | Type | Key constraints | Description |
|---|---|---|---|
| `id` | Integer | **Primary key**, auto-increment | Unique user identifier. |
| `password` | varchar(128) | **NOT NULL** | Encoded Django password; plain text is never stored. |
| `last_login` | datetime | Nullable | Most recent successful login, or null if never logged in. |
| `is_superuser` | Boolean | **NOT NULL**, default false | Grants unrestricted administrator access. |
| `username` | varchar(150) | **NOT NULL**, **UNIQUE** | Unique login name. |
| `last_name` | varchar(150) | **NOT NULL** | User surname. |
| `email` | varchar(254) | **NOT NULL** | Email address. |
| `is_staff` | Boolean | **NOT NULL**, default false | Allows access to Django-admin or application admin features. |
| `is_active` | Boolean | **NOT NULL**, default true | Determines whether authentication is allowed. |
| `date_joined` | datetime | **NOT NULL** | Account creation timestamp. |
| `first_name` | varchar(150) | **NOT NULL** | User first name. |

### `auth_user_groups`

Links Django users to permission groups.

| Column | Type | Key constraints | Description |
|---|---|---|---|
| `id` | Integer | **Primary key**, auto-increment | Unique join-row identifier. |
| `user_id` | Integer | **NOT NULL**, **FOREIGN KEY** -> `auth_user.id` | Member user account. |
| `group_id` | Integer | **NOT NULL**, **FOREIGN KEY** -> `auth_group.id` | Assigned permission group. |

**Unique constraint:** (`user_id`, `group_id`).

### `auth_user_user_permissions`

Links individual permissions directly to Django users.

| Column | Type | Key constraints | Description |
|---|---|---|---|
| `id` | Integer | **Primary key**, auto-increment | Unique join-row identifier. |
| `user_id` | Integer | **NOT NULL**, **FOREIGN KEY** -> `auth_user.id` | User receiving the permission. |
| `permission_id` | Integer | **NOT NULL**, **FOREIGN KEY** -> `auth_permission.id` | Directly assigned permission. |

**Unique constraint:** (`user_id`, `permission_id`).

### `django_admin_log`

Stores actions recorded by Django's built-in administration interface.

| Column | Type | Key constraints | Description |
|---|---|---|---|
| `id` | Integer | **Primary key**, auto-increment | Unique log-row identifier. |
| `object_id` | Text | Nullable | Primary key of the modified object, stored as text. |
| `object_repr` | varchar(200) | **NOT NULL** | String representation of the modified object. |
| `action_flag` | Small unsigned integer | **NOT NULL** | Django action code: addition, change, or deletion. |
| `change_message` | Text | **NOT NULL** | Details of changes made to the object. |
| `content_type_id` | Integer | Nullable; **FOREIGN KEY** -> `django_content_type.id` | Model type of the logged object. |
| `user_id` | Integer | **NOT NULL**, **FOREIGN KEY** -> `auth_user.id` | Administrator who performed the action. |
| `action_time` | datetime | **NOT NULL** | Timestamp of the action. |

### `django_content_type`

Maps installed Django applications and model names.

| Column | Type | Key constraints | Description |
|---|---|---|---|
| `id` | Integer | **Primary key**, auto-increment | Unique content-type identifier. |
| `app_label` | varchar(100) | **NOT NULL** | Django application label, such as `shop`. |
| `model` | varchar(100) | **NOT NULL** | Lowercase model name. |

**Unique constraint:** (`app_label`, `model`).

### `django_migrations`

Records applied Django migration operations.

| Column | Type | Key constraints | Description |
|---|---|---|---|
| `id` | Integer | **Primary key**, auto-increment | Unique migration-record identifier. |
| `app` | varchar(255) | **NOT NULL** | Application that owns the migration. |
| `name` | varchar(255) | **NOT NULL** | Migration filename/name. |
| `applied` | datetime | **NOT NULL** | Timestamp when the migration was applied. |

### `django_session`

Stores server-side Django session data.

| Column | Type | Key constraints | Description |
|---|---|---|---|
| `session_key` | varchar(40) | **Primary key**, **NOT NULL**, **UNIQUE** | Random session identifier. |
| `session_data` | Text | **NOT NULL** | Encoded session payload. |
| `expire_date` | datetime | **NOT NULL** | Date and time after which the session expires. |

### `shop_customerprofile`

Stores application-specific customer contact and loyalty information.

| Column | Type | Key constraints | Description |
|---|---|---|---|
| `id` | Integer | **Primary key**, auto-increment | Unique profile identifier. |
| `phone_number` | varchar(20) | **NOT NULL** | Customer phone number. |
| `address` | Text | **NOT NULL** | Customer street address. |
| `city` | varchar(100) | **NOT NULL**, default `Mumbai` | Customer city. |
| `loyalty_points` | Unsigned integer | **NOT NULL**, default `0` | Available loyalty points. |
| `created_at` | datetime | **NOT NULL**, auto-created | Profile creation timestamp. |
| `user_id` | Integer | **NOT NULL**, **UNIQUE**, **FOREIGN KEY** -> `auth_user.id` (`CASCADE`) | One-to-one link to the login account. |

### `shop_discount`

Stores percentage or fixed promotional discounts.

| Column | Type | Key constraints | Description |
|---|---|---|---|
| `id` | Integer | **Primary key**, auto-increment | Unique discount identifier. |
| `name` | varchar(120) | **NOT NULL** | Display name for the discount. |
| `code` | varchar(30) | **NOT NULL**, **UNIQUE** | Promo code used during checkout. |
| `discount_type` | varchar(15) | **NOT NULL**, default `PERCENTAGE` | `PERCENTAGE` or `FIXED`. |
| `value` | Decimal(10,2) | **NOT NULL** | Percentage or fixed amount. |
| `scope` | varchar(15) | **NOT NULL**, default `ALL` | `ALL`, `NEW`, `REFURBISHED`, or `REPAIR`. |
| `min_order_amount` | Decimal(10,2) | **NOT NULL**, default `0.00` | Minimum eligible transaction amount. |
| `is_active` | Boolean | **NOT NULL**, default true | Enables or disables the discount. |
| `valid_from` | date | **NOT NULL** | First date on which the discount is valid. |
| `valid_until` | date | Nullable | Optional final validity date. |
| `created_at` | datetime | **NOT NULL**, auto-created | Discount creation timestamp. |

### `shop_mobiledevice`

Stores new and refurbished mobile inventory.

| Column | Type | Key constraints | Description |
|---|---|---|---|
| `id` | Integer | **Primary key**, auto-increment | Unique inventory-device identifier. |
| `brand` | varchar(80) | **NOT NULL** | Device manufacturer. |
| `model_name` | varchar(120) | **NOT NULL** | Phone model name. |
| `category` | varchar(15) | **NOT NULL**, default `NEW` | `NEW` or `REFURBISHED`. |
| `sku` | varchar(40) | **NOT NULL**, **UNIQUE** | Unique stock-keeping unit code. |
| `imei_or_serial` | varchar(40) | **NOT NULL**, blank allowed | IMEI for a refurbished unit or batch identifier. |
| `ram_gb` | Unsigned integer | **NOT NULL**, default `8` | RAM capacity in GB. |
| `storage_gb` | Unsigned integer | **NOT NULL**, default `128` | Storage capacity in GB. |
| `color` | varchar(50) | **NOT NULL**, default `Midnight Black` | Device color. |
| `screen_size` | varchar(40) | **NOT NULL**, default `6.7 inch AMOLED` | Display size and/or technology. |
| `battery_mah` | Unsigned integer | **NOT NULL**, default `5000` | Battery capacity in mAh. |
| `camera_specs` | varchar(120) | **NOT NULL**, default camera text | Camera configuration. |
| `processor` | varchar(100) | **NOT NULL**, default processor text | Processor or chipset name. |
| `warranty_months` | Unsigned integer | **NOT NULL**, default `12` | Warranty duration. |
| `base_price` | Decimal(10,2) | **NOT NULL** | Pre-discount catalog price. |
| `stock_quantity` | Unsigned integer | **NOT NULL**, default `1` | Number of units available. |
| `is_available` | Boolean | **NOT NULL**, default true | Controls whether the phone is offered in the shop. |
| `description` | Text | **NOT NULL**, blank allowed | Detailed device description. |
| `refurbished_grade` | varchar(30) | **NOT NULL**, blank allowed | Refurbished condition grade, if applicable. |
| `created_at` | datetime | **NOT NULL**, auto-created | Inventory record creation timestamp. |
| `updated_at` | datetime | **NOT NULL**, auto-updated | Last inventory update timestamp. |
| `active_discount_id` | Integer | Nullable; **FOREIGN KEY** -> `shop_discount.id` (`SET NULL`) | Optional device-specific discount. |
| `source_trade_in_id` | Integer | Nullable; **UNIQUE**; **FOREIGN KEY** -> `shop_oldphonetradein.id` (`SET NULL`) | Links refurbished stock to its source trade-in. |

### `shop_oldphonetradein`

Stores customer old-phone sale submissions and inspection decisions.

| Column | Type | Key constraints | Description |
|---|---|---|---|
| `id` | Integer | **Primary key**, auto-increment | Unique trade-in identifier. |
| `brand` | varchar(80) | **NOT NULL** | Submitted phone brand. |
| `model_name` | varchar(120) | **NOT NULL** | Submitted phone model. |
| `storage_gb` | Unsigned integer | **NOT NULL**, default `128` | Submitted storage capacity. |
| `ram_gb` | Unsigned integer | **NOT NULL**, default `8` | Submitted RAM capacity. |
| `color` | varchar(50) | **NOT NULL**, default `Black` | Submitted phone color. |
| `imei_number` | varchar(20) | **NOT NULL**, **UNIQUE** | Submitted 15-digit IMEI identifier. |
| `purchase_year` | Unsigned integer | **NOT NULL**, default `2023` | Original purchase year. |
| `condition` | varchar(20) | **NOT NULL**, default `GOOD` | Condition category. |
| `has_original_box` | Boolean | **NOT NULL**, default true | Whether the original box was supplied. |
| `has_original_charger` | Boolean | **NOT NULL**, default true | Whether the original charger was supplied. |
| `customer_expected_price` | Decimal(10,2) | **NOT NULL** | Price requested by the customer. |
| `issue_description` | Text | **NOT NULL**, blank allowed | Known defects or other details. |
| `status` | varchar(25) | **NOT NULL**, default `PENDING` | Pending, approved, rejected, or refurbished-listed status. |
| `admin_evaluated_price` | Decimal(10,2) | Nullable | Final store buyback price. |
| `refurbishment_cost` | Decimal(10,2) | **NOT NULL**, default `0.00` | Repair or refurbishment expenditure. |
| `admin_inspection_notes` | Text | **NOT NULL**, blank allowed | Administrator inspection notes. |
| `inspected_by_id` | Integer | Nullable; **FOREIGN KEY** -> `auth_user.id` (`SET NULL`) | Administrator who inspected the device. |
| `inspected_at` | datetime | Nullable | Inspection timestamp. |
| `created_at` | datetime | **NOT NULL**, auto-created | Submission timestamp. |
| `seller_id` | Integer | **NOT NULL**, **FOREIGN KEY** -> `auth_user.id` (`CASCADE`) | Customer who submitted the trade-in. |

### `shop_purchaseorder`

Stores customer purchases of new or refurbished mobile devices.

| Column | Type | Key constraints | Description |
|---|---|---|---|
| `id` | Integer | **Primary key**, auto-increment | Unique purchase-order identifier. |
| `quantity` | Unsigned integer | **NOT NULL**, default `1` | Number of units purchased. |
| `assigned_imei` | varchar(30) | **NOT NULL** | IMEI or serial assigned to the invoice. |
| `unit_base_price` | Decimal(10,2) | **NOT NULL** | Base unit price captured at purchase time. |
| `device_discount_amount` | Decimal(10,2) | **NOT NULL**, default `0.00` | Device discount captured at purchase time. |
| `promo_code_used` | varchar(30) | **NOT NULL**, blank allowed | Applied promo code, if any. |
| `promo_discount_amount` | Decimal(10,2) | **NOT NULL**, default `0.00` | Promo-code discount captured at purchase time. |
| `tax_amount` | Decimal(10,2) | **NOT NULL**, default `0.00` | GST/tax amount. |
| `total_payable` | Decimal(10,2) | **NOT NULL** | Final amount payable. |
| `payment_method` | varchar(20) | **NOT NULL**, default `UPI` | UPI, card, net banking, cash, or EMI. |
| `shipping_address` | Text | **NOT NULL** | Delivery or pickup address. |
| `status` | varchar(15) | **NOT NULL**, default `PAID` | `PAID`, `DELIVERED`, or `CANCELLED`. |
| `created_at` | datetime | **NOT NULL**, auto-created | Order creation timestamp. |
| `buyer_id` | Integer | **NOT NULL**, **FOREIGN KEY** -> `auth_user.id` (`CASCADE`) | Customer who placed the order. |
| `device_id` | Integer | **NOT NULL**, **FOREIGN KEY** -> `shop_mobiledevice.id` (`PROTECT`) | Purchased phone inventory record. |

### `shop_receipt`

Stores printable purchase, repair, and trade-in receipts.

| Column | Type | Key constraints | Description |
|---|---|---|---|
| `id` | Integer | **Primary key**, auto-increment | Unique receipt identifier. |
| `receipt_number` | varchar(40) | **NOT NULL**, **UNIQUE**, editable=false | System-generated invoice or voucher number. |
| `receipt_type` | varchar(20) | **NOT NULL** | `PURCHASE`, `REPAIR`, or `TRADEIN_BUYBACK`. |
| `item_summary` | varchar(255) | **NOT NULL** | Short description of the purchased, repaired, or traded item. |
| `subtotal` | Decimal(10,2) | **NOT NULL** | Amount before discounts and tax. |
| `discount_amount` | Decimal(10,2) | **NOT NULL**, default `0.00` | Total discount amount. |
| `tax_amount` | Decimal(10,2) | **NOT NULL**, default `0.00` | Tax amount. |
| `grand_total` | Decimal(10,2) | **NOT NULL** | Final receipt amount. |
| `payment_method` | varchar(30) | **NOT NULL**, default `UPI` | Payment or payout method. |
| `notes` | Text | **NOT NULL**, blank allowed | Additional receipt notes or terms. |
| `issued_at` | datetime | **NOT NULL**, auto-created | Receipt issuance timestamp. |
| `customer_id` | Integer | **NOT NULL**, **FOREIGN KEY** -> `auth_user.id` (`CASCADE`) | Customer or trade-in seller named on the receipt. |
| `purchase_order_id` | Integer | Nullable; **UNIQUE**; **FOREIGN KEY** -> `shop_purchaseorder.id` (`CASCADE`) | Originating purchase, if this is a purchase receipt. |
| `repair_booking_id` | Integer | Nullable; **UNIQUE**; **FOREIGN KEY** -> `shop_repairbooking.id` (`CASCADE`) | Originating repair, if this is a repair receipt. |
| `trade_in_id` | Integer | Nullable; **UNIQUE**; **FOREIGN KEY** -> `shop_oldphonetradein.id` (`CASCADE`) | Originating trade-in, if this is a buyback voucher. |

### `shop_repairbooking`

Stores customer repair bookings and repair-work status.

| Column | Type | Key constraints | Description |
|---|---|---|---|
| `id` | Integer | **Primary key**, auto-increment | Unique repair-booking identifier. |
| `device_brand` | varchar(80) | **NOT NULL** | Brand of the customer device. |
| `device_model` | varchar(120) | **NOT NULL** | Model of the customer device. |
| `imei_number` | varchar(20) | **NOT NULL**, blank allowed | Optional IMEI or serial number. |
| `issue_type` | varchar(20) | **NOT NULL**, default `SCREEN` | Selected repair category. |
| `issue_description` | Text | **NOT NULL** | Symptoms and damage details supplied by the customer. |
| `estimated_cost` | Decimal(10,2) | **NOT NULL**, default `1500.00` | Initial repair estimate. |
| `parts_replaced` | varchar(255) | **NOT NULL**, blank allowed | Parts replaced, entered by administration. |
| `service_charge` | Decimal(10,2) | **NOT NULL**, default `500.00` | Service charge. |
| `parts_cost` | Decimal(10,2) | **NOT NULL**, default `1000.00` | Replacement-parts cost. |
| `discount_applied_id` | Integer | Nullable; **FOREIGN KEY** -> `shop_discount.id` (`SET NULL`) | Repair discount, if applied. |
| `discount_amount` | Decimal(10,2) | **NOT NULL**, default `0.00` | Discount amount captured for the booking. |
| `tax_amount` | Decimal(10,2) | **NOT NULL**, default `0.00` | Tax amount. |
| `final_cost` | Decimal(10,2) | **NOT NULL**, default `1500.00` | Final repair charge. |
| `status` | varchar(20) | **NOT NULL**, default `BOOKED` | Booked, diagnosing, in-progress, completed, or cancelled. |
| `technician_remarks` | Text | **NOT NULL**, blank allowed | Technician diagnosis and work notes. |
| `warranty_days` | Unsigned integer | **NOT NULL**, default `90` | Post-repair warranty period. |
| `is_paid` | Boolean | **NOT NULL**, default false | Whether the final repair cost was paid. |
| `payment_method` | varchar(20) | **NOT NULL**, default `UPI` | Payment method used. |
| `created_at` | datetime | **NOT NULL**, auto-created | Booking timestamp. |
| `completed_at` | datetime | Nullable | Completion timestamp. |
| `customer_id` | Integer | **NOT NULL**, **FOREIGN KEY** -> `auth_user.id` (`CASCADE`) | Customer who booked the repair. |
| `slot_id` | Integer | **NOT NULL**, **FOREIGN KEY** -> `shop_repairslot.id` (`PROTECT`) | Assigned repair slot. |

### `shop_repairslot`

Stores technician repair time slots and booking capacity.

| Column | Type | Key constraints | Description |
|---|---|---|---|
| `id` | Integer | **Primary key**, auto-increment | Unique slot identifier. |
| `date` | date | **NOT NULL** | Repair date. |
| `start_time` | time | **NOT NULL** | Slot starting time. |
| `end_time` | time | **NOT NULL** | Slot ending time. |
| `technician_name` | varchar(100) | **NOT NULL**, default technician name | Technician assigned to the slot. |
| `max_capacity` | Unsigned integer | **NOT NULL**, default `3` | Maximum devices accepted. |
| `booked_count` | Unsigned integer | **NOT NULL**, default `0` | Number of devices already booked. |
| `is_active` | Boolean | **NOT NULL**, default true | Enables or disables public booking. |
| `notes` | varchar(200) | **NOT NULL**, blank allowed | Bench, service, or scheduling notes. |

**Unique constraint:** (`date`, `start_time`, `technician_name`) prevents duplicate scheduling for the same technician.

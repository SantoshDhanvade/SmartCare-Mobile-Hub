from django.urls import path
from . import views

app_name = 'shop'

urlpatterns = [
    # Storefront & Customer Workflows
    path('', views.home_view, name='home'),
    path('device/<int:pk>/', views.device_detail_view, name='device_detail'),
    path('device/<int:pk>/buy/', views.buy_device_view, name='buy_device'),
    path('sell-old-phone/', views.sell_old_phone_view, name='sell_old_phone'),
    path('book-repair/', views.book_repair_slot_view, name='book_repair'),
    path('my-dashboard/', views.my_dashboard_view, name='my_dashboard'),
    path('receipt/<str:receipt_number>/', views.receipt_detail_view, name='receipt_detail'),

    # Authentication
    path('register/', views.register_view, name='register'),
    path('login/', views.login_view, name='login'),
    path('logout/', views.logout_view, name='logout'),
    path('manage/login/', views.admin_login_view, name='admin_login'),

    # Custom Store Admin Management Portal
    path('manage/', views.admin_dashboard_view, name='admin_dashboard'),
    path('manage/inventory/new/', views.admin_inventory_view, {'category': 'NEW'}, name='admin_new_inventory'),
    path('manage/inventory/refurbished/', views.admin_inventory_view, {'category': 'REFURBISHED'}, name='admin_refurb_inventory'),
    path('manage/inventory/', views.admin_inventory_view, name='admin_inventory'),
    path('manage/inventory/<int:pk>/edit/', views.admin_device_edit_view, name='admin_device_edit'),
    path('manage/inventory/<int:pk>/delete/', views.admin_device_delete_view, name='admin_device_delete'),
    path('manage/inventory/<int:pk>/images/delete/', views.admin_device_image_delete_view, name='admin_device_image_delete'),
    path('manage/orders/', views.admin_orders_view, name='admin_orders'),
    path('manage/orders/<int:pk>/delivered/', views.admin_order_mark_delivered_view, name='admin_order_delivered'),
    path('manage/reports/', views.admin_reports_view, name='admin_reports'),

    path('manage/trade-ins/', views.admin_tradeins_view, name='admin_tradeins'),
    path('manage/trade-ins/<int:pk>/inspect/', views.admin_tradein_inspect_view, name='admin_tradein_inspect'),
    path('manage/trade-ins/<int:pk>/convert-refurbished/', views.admin_convert_to_refurbished_view, name='admin_convert_refurbished'),

    path('manage/repairs/', views.admin_repairs_view, name='admin_repairs'),
    path('manage/repairs/slot/<int:pk>/edit/', views.admin_slot_edit_view, name='admin_slot_edit'),
    path('manage/repairs/slot/<int:pk>/delete/', views.admin_slot_delete_view, name='admin_slot_delete'),
    path('manage/repairs/booking/<int:pk>/update/', views.admin_repair_update_view, name='admin_repair_update'),

    path('manage/discounts/', views.admin_discounts_view, name='admin_discounts'),
    path('manage/discounts/<int:pk>/edit/', views.admin_discount_edit_view, name='admin_discount_edit'),
    path('manage/discounts/<int:pk>/delete/', views.admin_discount_delete_view, name='admin_discount_delete'),

    path('manage/users/', views.admin_users_view, name='admin_users'),
]

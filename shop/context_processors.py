from .models import Discount, OldPhoneTradeIn, RepairBooking


def shop_Summary_context(request):
    """Provides active promo codes and pending admin notification badges across all templates."""
    active_discounts = Discount.objects.filter(is_active=True)[:3]
    pending_tradeins_count = 0
    pending_repairs_count = 0
    if request.user.is_authenticated and request.user.is_staff:
        pending_tradeins_count = OldPhoneTradeIn.objects.filter(status='PENDING').count()
        pending_repairs_count = RepairBooking.objects.filter(status__in=['BOOKED', 'DIAGNOSING']).count()
    return {
        'global_active_discounts': active_discounts,
        'pending_tradeins_count': pending_tradeins_count,
        'pending_repairs_count': pending_repairs_count,
    }

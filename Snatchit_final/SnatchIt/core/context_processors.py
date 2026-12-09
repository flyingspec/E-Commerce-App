from cart.models import Cart


def cart_and_brand_context(request):
    cart_count = 0
    is_manager = False
    if request.user.is_authenticated:
        is_manager = request.user.is_superuser or request.user.groups.filter(
            name__in=['Admin', 'Approved Brand']
        ).exists()
        pending_cart = Cart.objects.filter(user=request.user, status='Pending').first()
        if pending_cart:
            cart_count = pending_cart.items.count()
            request.session['cart_items'] = cart_count
    return {
        'nav_cart_count': cart_count,
        'is_manager': is_manager,
    }

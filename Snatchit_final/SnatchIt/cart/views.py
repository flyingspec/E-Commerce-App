
from django.contrib import messages
from django.contrib.auth.decorators import login_required, user_passes_test
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from products.models import Product
from .models import Cart, CartItem, Order, OrderItem


def user_in_group(user, group_name):
    return user.is_authenticated and user.groups.filter(name=group_name).exists()


def is_admin_or_approved(user):
    return user.is_authenticated and (
        user.is_superuser
        or user_in_group(user, 'Admin')
        or user_in_group(user, 'Approved Brand')
    )


def update_cart_session_count(request):
    if request.user.is_authenticated:
        cart, _ = Cart.objects.get_or_create(user=request.user, status='Pending')
        request.session['cart_items'] = cart.items.count()


@login_required
def add_to_cart(request, product_id):
    product = get_object_or_404(Product, id=product_id)
    cart, _ = Cart.objects.get_or_create(user=request.user, status='Pending')

    try:
        quantity = max(int(request.POST.get('quantity', 1)), 1)
    except (TypeError, ValueError):
        quantity = 1

    if product.stock <= 0:
        messages.error(request, f'"{product.title}" is currently out of stock.')
        return redirect('products:product_detail', product_id=product.id)

    if quantity > product.stock:
        messages.error(request, f'Only {product.stock} item(s) available in stock.')
        return redirect('products:product_detail', product_id=product.id)

    cart_item, _ = CartItem.objects.get_or_create(
        cart=cart, product=product, defaults={'quantity': 0}
    )

    if cart_item.quantity + quantity > product.stock:
        messages.error(
            request,
            f'Adding {quantity} would exceed available stock. You already have {cart_item.quantity} in your cart.',
        )
        return redirect('products:product_detail', product_id=product.id)

    cart_item.quantity += quantity
    cart_item.save()
    update_cart_session_count(request)
    messages.success(request, f'Added {quantity} x {product.title} to your cart.')
    return redirect('cart:view_cart')


@login_required
def view_cart(request):
    cart, _ = Cart.objects.get_or_create(user=request.user, status='Pending')
    update_cart_session_count(request)
    return render(request, 'cart/view_cart.html', {'cart': cart})


@login_required
def checkout(request):
    cart, _ = Cart.objects.get_or_create(user=request.user, status='Pending')
    items = list(cart.items.select_related('product'))

    if not items:
        messages.info(request, 'Your cart is empty. Add items before checking out.')
        return redirect('cart:view_cart')

    if request.method == 'POST':
        address = (request.POST.get('address') or '').strip()
        payment_method = (request.POST.get('payment_method') or '').strip()

        if not address:
            messages.error(request, 'Please enter a shipping address.')
            return render(request, 'cart/checkout.html', {'cart': cart})

        if payment_method not in ('COD', 'Card', 'UPI'):
            messages.error(request, 'Please select a valid payment method.')
            return render(request, 'cart/checkout.html', {'cart': cart})

        try:
            with transaction.atomic():
                ordered_items = []
                total_cost = 0
                for item in cart.items.select_related('product'):
                    product = Product.objects.select_for_update().get(pk=item.product_id)
                    if item.quantity > product.stock:
                        raise ValueError(
                            f'Not enough stock for {product.title}. Available: {product.stock}'
                        )
                    item_total = float(item.quantity * product.price)
                    ordered_items.append({
                        'title': product.title,
                        'image': product.display_image_url,
                        'quantity': item.quantity,
                        'price': float(product.price),
                        'total_price': item_total,
                    })
                    total_cost += item_total
                    product.stock -= item.quantity
                    product.save()

                order = Order.objects.create(
                    user=request.user,
                    address=address,
                    payment_method=payment_method,
                    total=total_cost,
                    status='Pending',
                )

                for item in cart.items.select_related('product'):
                    OrderItem.objects.create(
                        order=order,
                        product=item.product,
                        quantity=item.quantity,
                        price=item.product.price,
                    )

                cart.items.all().delete()
        except ValueError as exc:
            messages.error(request, str(exc))
            return redirect('cart:view_cart')

        update_cart_session_count(request)
        request.session['order_summary'] = {
            'order_id': order.id,
            'items': ordered_items,
            'address': address,
            'payment_method': payment_method,
            'total': total_cost,
        }
        return redirect('cart:order_success')

    return render(request, 'cart/checkout.html', {'cart': cart})


@login_required
def order_success(request):
    order_summary = request.session.get('order_summary')
    if not order_summary:
        return redirect('home')
    return render(request, 'cart/order_success.html', {'order': order_summary})


@require_POST
@login_required
def update_quantity(request, item_id):
    item = get_object_or_404(
        CartItem, id=item_id, cart__user=request.user, cart__status='Pending'
    )
    try:
        quantity = max(int(request.POST.get('quantity', 1)), 1)
    except (TypeError, ValueError):
        messages.error(request, 'Invalid quantity.')
        return redirect('cart:view_cart')

    if quantity > item.product.stock:
        messages.error(
            request,
            f'Cannot update. Only {item.product.stock} item(s) available in stock.',
        )
        return redirect('cart:view_cart')

    item.quantity = quantity
    item.save()
    update_cart_session_count(request)
    messages.success(request, f'Updated quantity for {item.product.title}.')
    return redirect('cart:view_cart')


@require_POST
@login_required
def remove_item(request, item_id):
    item = get_object_or_404(
        CartItem, id=item_id, cart__user=request.user, cart__status='Pending'
    )
    title = item.product.title
    item.delete()
    update_cart_session_count(request)
    messages.info(request, f'Removed {title} from your cart.')
    return redirect('cart:view_cart')


@login_required
def order_history(request):
    if is_admin_or_approved(request.user):
        orders = Order.objects.prefetch_related('items__product').select_related('user').order_by('-created_at')
    else:
        orders = (
            Order.objects.filter(user=request.user)
            .prefetch_related('items__product')
            .order_by('-created_at')
        )

    return render(request, 'cart/order_history.html', {
        'orders': orders,
        'status_choices': Order.STATUS_CHOICES,
        'is_manager': is_admin_or_approved(request.user),
    })


@login_required
@user_passes_test(is_admin_or_approved)
def update_order_status(request, order_id):
    if request.method == 'POST':
        order = get_object_or_404(Order, id=order_id)
        new_status = request.POST.get('status')

        if new_status in dict(Order.STATUS_CHOICES):
            order.status = new_status
            order.save()
            messages.success(request, f'Order #{order.id} status updated to {new_status}.')
        else:
            messages.error(request, 'Invalid status selected.')

    return redirect('cart:order_history')

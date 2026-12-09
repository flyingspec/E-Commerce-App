

from django.contrib import messages
from django.contrib.auth.decorators import login_required, user_passes_test
from django.db.models import Avg, Count, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from cart.models import Cart, CartItem
from reviews.models import Review
from .forms import ProductForm
from .models import CATEGORY_CHOICES, Product


def is_admin_or_brand(user):
    return user.is_authenticated and (
        user.is_superuser or user.groups.filter(name__in=['Admin', 'Approved Brand']).exists()
    )


def _is_full_admin(user):
    return user.is_superuser or user.groups.filter(name='Admin').exists()


def product_list(request):
    products = Product.objects.all()
    category = request.GET.get('category', '').strip()
    query = request.GET.get('q', '').strip()
    sort = request.GET.get('sort', 'newest').strip()

    valid_categories = dict(CATEGORY_CHOICES)
    if category and category in valid_categories:
        products = products.filter(category=category)

    if query:
        products = products.filter(
            Q(title__icontains=query)
            | Q(description__icontains=query)
            | Q(category__icontains=query)
        )

    if sort == 'price_asc':
        products = products.order_by('price', '-created_at')
    elif sort == 'price_desc':
        products = products.order_by('-price', '-created_at')
    else:
        products = products.order_by('-created_at')

    return render(request, 'products/product_list.html', {
        'products': products,
        'categories': CATEGORY_CHOICES,
        'selected_category': category,
        'selected_category_label': valid_categories.get(category, 'All Products'),
        'query': query,
        'sort': sort,
    })


def category_view(request, category):
    valid_categories = dict(CATEGORY_CHOICES)
    if category not in valid_categories:
        raise Http404('Category not found')

    products = Product.objects.filter(category=category).order_by('-created_at')
    query = request.GET.get('q', '').strip()
    if query:
        products = products.filter(Q(title__icontains=query) | Q(description__icontains=query))

    template_map = {
        'men': 'products/men.html',
        'women': 'products/women.html',
        'kids': 'products/kids.html',
        'shoes': 'products/shoes.html',
        'home': 'products/home.html',
    }
    template_name = template_map.get(category, 'products/category.html')
    return render(request, template_name, {
        'products': products,
        'category': category,
        'category_label': valid_categories[category],
        'query': query,
    })


def product_detail(request, product_id):
    product = get_object_or_404(Product, pk=product_id)
    reviews = Review.objects.filter(product=product).select_related('user').order_by('-created_at')
    stats = reviews.aggregate(avg=Avg('rating'), total=Count('id'))

    if request.method == 'POST':
        if not request.user.is_authenticated:
            messages.info(request, 'Please log in to add items to your cart.')
            return redirect('login')
        try:
            quantity = max(int(request.POST.get('quantity', 1)), 1)
        except (TypeError, ValueError):
            quantity = 1

        if product.stock <= 0:
            messages.error(request, f'{product.title} is currently out of stock.')
            return redirect('products:product_detail', product_id=product.id)

        cart, _ = Cart.objects.get_or_create(user=request.user, status='Pending')
        cart_item, _ = CartItem.objects.get_or_create(
            cart=cart, product=product, defaults={'quantity': 0}
        )
        if cart_item.quantity + quantity > product.stock:
            messages.error(
                request,
                f'Only {product.stock} unit(s) available. You already have {cart_item.quantity} in your cart.',
            )
            return redirect('products:product_detail', product_id=product.id)

        cart_item.quantity += quantity
        cart_item.save()
        request.session['cart_items'] = cart.items.count()
        messages.success(request, f'Added {quantity} x {product.title} to your cart.')
        return redirect('cart:view_cart')

    related_products = (
        Product.objects.filter(category=product.category)
        .exclude(pk=product.pk)
        .order_by('-created_at')[:4]
    )

    return render(request, 'products/product_detail.html', {
        'product': product,
        'reviews': reviews,
        'avg_rating': round(stats['avg'] or 0, 1),
        'review_count': stats['total'] or 0,
        'related_products': related_products,
    })


@login_required
@user_passes_test(is_admin_or_brand)
def add_product(request, category='men'):
    valid_categories = dict(CATEGORY_CHOICES)
    if category not in valid_categories:
        category = 'men'

    if request.method == 'POST':
        form = ProductForm(request.POST, request.FILES)
        if form.is_valid():
            product = form.save(commit=False)
            if not product.category:
                product.category = category
            product.created_by = request.user
            product.save()
            messages.success(request, f'"{product.title}" was added to {product.get_category_display()}.')
            return redirect('admin_dashboard')
    else:
        form = ProductForm(initial={'category': category})

    return render(request, 'products/add_product.html', {
        'form': form,
        'category': category,
        'category_label': valid_categories.get(category, category.title()),
    })


@login_required
@user_passes_test(is_admin_or_brand)
def edit_product(request, pk):
    product = get_object_or_404(Product, pk=pk)
    if request.user != product.created_by and not _is_full_admin(request.user):
        messages.error(request, 'You can only edit products you created.')
        return redirect('admin_dashboard')

    form = ProductForm(request.POST or None, request.FILES or None, instance=product)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, f'"{product.title}" updated successfully.')
        return redirect('admin_dashboard')

    return render(request, 'products/edit_product.html', {'form': form, 'product': product})


@login_required
@user_passes_test(is_admin_or_brand)
def delete_product(request, pk):
    product = get_object_or_404(Product, pk=pk)
    if request.user != product.created_by and not _is_full_admin(request.user):
        messages.error(request, 'You can only delete products you created.')
        return redirect('admin_dashboard')

    if request.method == 'POST':
        title = product.title
        product.delete()
        messages.success(request, f'"{title}" deleted successfully.')
        return redirect('admin_dashboard')

    return render(request, 'products/confirm_delete.html', {'product': product})


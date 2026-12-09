
from django.contrib import messages
from django.contrib.auth.decorators import login_required, user_passes_test
from django.db.models import Count, Q
from django.http import JsonResponse
from django.shortcuts import redirect, render

from cart.models import Order
from feedback.models import Feedback
from products.models import CATEGORY_CHOICES, Product
from .models import ContactMessage


def is_admin_or_brand(user):
    return user.is_authenticated and (
        user.is_superuser or user.groups.filter(name__in=['Admin', 'Approved Brand']).exists()
    )


def _is_full_admin(user):
    return user.is_superuser or user.groups.filter(name='Admin').exists()


def dashboard(request):
    all_recent = list(Product.objects.all().order_by('-created_at', '-id'))
    featured_products = []
    seen_cats = set()
    for prod in all_recent:
        if prod.category in ('men', 'women', 'kids', 'shoes') and prod.category not in seen_cats:
            featured_products.append(prod)
            seen_cats.add(prod.category)
        if len(featured_products) == 4:
            break
    if len(featured_products) < 4:
        for prod in all_recent:
            if prod not in featured_products:
                featured_products.append(prod)
            if len(featured_products) == 4:
                break
    category_counts = dict(
        Product.objects.values_list('category').annotate(total=Count('id'))
    )
    return render(request, 'core/dashboard.html', {
        'featured_products': featured_products,
        'categories': CATEGORY_CHOICES,
        'category_counts': category_counts,
    })


def index(request):
    query = request.GET.get('q', '').strip()
    products = Product.objects.all().order_by('-created_at')
    if query:
        products = products.filter(
            Q(title__icontains=query)
            | Q(description__icontains=query)
            | Q(category__icontains=query)
        )
    return render(request, 'core/index.html', {
        'products': products[:12],
        'new_arrivals': Product.objects.all().order_by('-created_at')[:4],
        'categories': CATEGORY_CHOICES,
        'query': query,
    })


@login_required
@user_passes_test(is_admin_or_brand)
def admin_dashboard(request):
    if _is_full_admin(request.user):
        products = Product.objects.all().order_by('-created_at')
    else:
        products = Product.objects.filter(created_by=request.user).order_by('-created_at')

    category = request.GET.get('category', '').strip()
    if category:
        products = products.filter(category=category)

    total_orders = Order.objects.count()
    pending_orders = Order.objects.filter(status='Pending').count()
    low_stock_count = products.filter(stock__lte=5).count()
    feedback_count = Feedback.objects.count()

    return render(request, 'core/admin_dashboard.html', {
        'products': products,
        'categories': CATEGORY_CHOICES,
        'selected_category': category,
        'total_orders': total_orders,
        'pending_orders': pending_orders,
        'low_stock_count': low_stock_count,
        'feedback_count': feedback_count,
    })


def about(request):
    return render(request, 'core/about.html')


def contact(request):
    if request.method == 'POST':
        name = (request.POST.get('name') or '').strip()
        email = (request.POST.get('email') or '').strip()
        subject = (request.POST.get('subject') or '').strip()
        message_body = (request.POST.get('message') or '').strip()

        if not name or not email or not subject or not message_body:
            messages.error(request, 'Please fill in all fields before sending.')
            return redirect('contact')

        ContactMessage.objects.create(
            name=name,
            email=email,
            subject=subject,
            message=message_body,
        )
        messages.success(request, 'Your message has been sent. We reply within one business day.')
        return redirect('contact')

    return render(request, 'core/contact.html')


def about_us_view(request):
    return render(request, 'core/about.html')


def health_check(request):
    return JsonResponse({'status': 'ok', 'service': 'snatchit-django'})



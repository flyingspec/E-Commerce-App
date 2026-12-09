from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect

from products.models import Product
from .models import Review


@login_required
def submit_review(request, product_id):
    product = get_object_or_404(Product, id=product_id)

    if request.method == 'POST':
        raw_rating = request.POST.get('rating', '').strip()
        review_text = (request.POST.get('review_text') or '').strip()

        try:
            rating = int(raw_rating)
        except (TypeError, ValueError):
            rating = 0

        if rating < 1 or rating > 5:
            messages.error(request, 'Please select a star rating between 1 and 5.')
            return redirect('products:product_detail', product_id=product.id)

        if not review_text:
            messages.error(request, 'Please write a short review before submitting.')
            return redirect('products:product_detail', product_id=product.id)

        Review.objects.create(
            product=product,
            user=request.user,
            rating=rating,
            review_text=review_text,
        )
        messages.success(request, 'Thank you! Your review has been published.')

    return redirect('products:product_detail', product_id=product.id)


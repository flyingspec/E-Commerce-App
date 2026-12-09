

import logging
import os

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import HttpResponseForbidden, JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.csrf import csrf_protect
import requests

from .models import Feedback

logger = logging.getLogger(__name__)


def _can_view_feedback(user):
    return user.is_authenticated and (
        user.is_superuser
        or user.is_staff
        or user.groups.filter(name__in=['Admin', 'Approved Brand', 'Approved Brands']).exists()
    )


@csrf_protect
def submit_feedback(request):
    if request.method != 'POST':
        return redirect('feedback_form')

    name = (request.POST.get('name') or '').strip()
    email = (request.POST.get('email') or '').strip()
    order_id = (request.POST.get('order_id') or '').strip()
    shopping_experience = (request.POST.get('shopping_experience') or '').strip()
    product_quality = (request.POST.get('product_quality') or '').strip()
    liked_aspects = request.POST.getlist('liked_aspects')
    improvement_areas = request.POST.getlist('improvement_areas')
    suggestion = (request.POST.get('suggestion') or '').strip()
    purchase_frequency = (request.POST.get('purchase_frequency') or '').strip()
    recommendation = (request.POST.get('recommendation') or '').strip()

    if not name or not email or not shopping_experience or not product_quality or not suggestion:
        messages.error(request, 'Please complete all required feedback fields.')
        return redirect('feedback_form')

    Feedback.objects.create(
        name=name,
        email=email,
        order_id=order_id,
        shopping_experience=shopping_experience,
        product_quality=product_quality,
        liked_aspects=', '.join(liked_aspects),
        improvement_areas=', '.join(improvement_areas),
        purchase_frequency=purchase_frequency,
        recommendation=recommendation,
        suggestion=suggestion,
    )

    flask_api_url = os.environ.get('FLASK_API_URL', '').strip().rstrip('/')
    if flask_api_url:
        try:
            requests.post(
                f'{flask_api_url}/api/feedback',
                data={
                    'name': name,
                    'email': email,
                    'order_id': order_id,
                    'shopping_experience': shopping_experience,
                    'product_quality': product_quality,
                    'liked_aspects': liked_aspects,
                    'improvement_areas': improvement_areas,
                    'purchase_frequency': purchase_frequency,
                    'recommendation': recommendation,
                    'suggestion': suggestion,
                },
                timeout=3,
            )
        except requests.RequestException:
            logger.warning('Optional Flask feedback sync failed; saved locally in Django DB.')

    messages.success(request, 'Thank you! Your feedback has been submitted.')
    return redirect('feedback_success')


def feedback_form(request):
    return render(request, 'feedback/feedback_form.html')


def feedback_success(request):
    return render(request, 'feedback/success.html')


@login_required
def view_feedbacks(request):
    if not _can_view_feedback(request.user):
        return HttpResponseForbidden('You do not have permission to view feedbacks.')

    feedbacks = Feedback.objects.all().order_by('-created_at')
    return render(request, 'feedback/feedback_view.html', {'feedbacks': feedbacks})


@login_required
def feedback_api_list(request):
    if not _can_view_feedback(request.user):
        return JsonResponse({'error': 'Forbidden'}, status=403)
    data = [
        {
            'id': fb.id,
            'name': fb.name,
            'email': fb.email,
            'order_id': fb.order_id,
            'shopping_experience': fb.shopping_experience,
            'product_quality': fb.product_quality,
            'liked_aspects': fb.liked_aspects,
            'improvement_areas': fb.improvement_areas,
            'purchase_frequency': fb.purchase_frequency,
            'recommendation': fb.recommendation,
            'suggestion': fb.suggestion,
            'created_at': fb.created_at.isoformat(),
        }
        for fb in Feedback.objects.all().order_by('-created_at')
    ]
    return JsonResponse(data, safe=False)

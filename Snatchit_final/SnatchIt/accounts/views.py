from datetime import date, datetime
import logging

from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import Group, User
from django.db import transaction
from django.shortcuts import redirect, render

from cart.models import Cart
from .models import Profile

logger = logging.getLogger(__name__)


def _is_privileged(user):
    return user.is_superuser or user.groups.filter(name__in=['Admin', 'Approved Brand']).exists()


def _parse_dob(raw_dob):
    if not raw_dob:
        return None
    try:
        parsed = datetime.strptime(raw_dob.strip(), '%Y-%m-%d').date()
    except ValueError:
        raise ValueError('Please enter a valid date of birth (YYYY-MM-DD).')
    today = date.today()
    age = today.year - parsed.year - ((today.month, today.day) < (parsed.month, parsed.day))
    if parsed > today:
        raise ValueError('Date of birth cannot be in the future.')
    if age < 13:
        raise ValueError('You must be at least 13 years old to register.')
    return parsed


def login_view(request):
    if request.user.is_authenticated:
        return redirect('admin_dashboard' if _is_privileged(request.user) else 'home')

    if request.method == 'POST':
        identifier = (request.POST.get('username') or request.POST.get('email') or '').strip()
        password = request.POST.get('password') or ''
        remember = request.POST.get('remember')

        user = authenticate(request, username=identifier, password=password)
        if user is None and '@' in identifier:
            matched = User.objects.filter(email__iexact=identifier).first()
            if matched:
                user = authenticate(request, username=matched.username, password=password)

        if user:
            login(request, user)
            if not remember:
                request.session.set_expiry(0)

            cart, _ = Cart.objects.get_or_create(user=user, status='Pending')
            request.session['cart_items'] = cart.items.count()

            next_url = request.GET.get('next') or request.POST.get('next')
            if next_url and next_url.startswith('/'):
                return redirect(next_url)
            if _is_privileged(user):
                return redirect('admin_dashboard')
            return redirect('home')

        messages.error(request, 'Invalid username/email or password.')
        return redirect('login')

    return render(request, 'accounts/login.html')


def register_view(request):
    if request.user.is_authenticated:
        return redirect('home')

    if request.method == 'POST':
        username = (request.POST.get('username') or '').strip()
        full_name = (request.POST.get('full_name') or '').strip()
        email = (request.POST.get('email') or '').strip().lower()
        phone = (request.POST.get('phone') or '').strip()
        raw_dob = (request.POST.get('dob') or '').strip()
        gender = (request.POST.get('gender') or '').strip()
        address = (request.POST.get('address') or '').strip()
        profile_image = request.FILES.get('profile_image')
        password = request.POST.get('password') or ''
        confirm_password = request.POST.get('confirm_password') or ''

        if not username or not email or not full_name or not password:
            messages.error(request, 'Full name, username, email, and password are required.')
            return redirect('register')

        if password != confirm_password:
            messages.error(request, 'Passwords do not match.')
            return redirect('register')

        if len(password) < 8:
            messages.error(request, 'Password must be at least 8 characters long.')
            return redirect('register')

        if User.objects.filter(username__iexact=username).exists():
            messages.error(request, 'Username already exists.')
            return redirect('register')

        if User.objects.filter(email__iexact=email).exists():
            messages.error(request, 'Email already exists.')
            return redirect('register')

        try:
            dob = _parse_dob(raw_dob)
        except ValueError as exc:
            messages.error(request, str(exc))
            return redirect('register')

        try:
            with transaction.atomic():
                user = User.objects.create_user(
                    username=username,
                    password=password,
                    email=email,
                    first_name=full_name,
                )
                Profile.objects.create(
                    user=user,
                    phone=phone,
                    dob=dob,
                    gender=gender,
                    address=address,
                    profile_image=profile_image,
                )
                default_group, _ = Group.objects.get_or_create(name='Normal User')
                user.groups.add(default_group)

            messages.success(request, 'Registration successful. Please log in.')
            return redirect('login')
        except Exception:
            logger.exception('Registration failed for username=%s', username)
            messages.error(request, 'Something went wrong during registration. Please try again.')
            return redirect('register')

    return render(request, 'accounts/register.html')


def logout_view(request):
    logout(request)
    messages.info(request, 'You have been signed out.')
    return redirect('dashboard')


@login_required
def profile_view(request):
    profile, _ = Profile.objects.get_or_create(user=request.user)
    return render(request, 'accounts/profile.html', {
        'profile': profile,
        'user': request.user,
    })


@login_required
def edit_profile_view(request):
    user = request.user
    profile, _ = Profile.objects.get_or_create(user=user)

    if request.method == 'POST':
        first_name = (request.POST.get('first_name') or '').strip()
        email = (request.POST.get('email') or '').strip().lower()
        phone = (request.POST.get('phone') or '').strip()
        raw_dob = (request.POST.get('dob') or '').strip()
        gender = (request.POST.get('gender') or '').strip()
        address = (request.POST.get('address') or '').strip()

        if not first_name or not email:
            messages.error(request, 'Full name and email are required.')
            return redirect('edit_profile')

        if User.objects.filter(email__iexact=email).exclude(pk=user.pk).exists():
            messages.error(request, 'Another account is already using that email.')
            return redirect('edit_profile')

        try:
            dob = _parse_dob(raw_dob)
        except ValueError as exc:
            messages.error(request, str(exc))
            return redirect('edit_profile')

        user.first_name = first_name
        user.email = email
        profile.phone = phone
        profile.dob = dob
        profile.gender = gender
        profile.address = address

        if 'profile_image' in request.FILES:
            profile.profile_image = request.FILES['profile_image']

        user.save()
        profile.save()

        messages.success(request, 'Profile updated successfully!')
        return redirect('profile')

    return render(request, 'accounts/edit_profile.html', {'profile': profile})


from django.contrib.auth.models import Group, User
from django.test import Client, TestCase
from django.urls import reverse

from accounts.models import Profile
from cart.models import Cart, CartItem, Order
from core.models import ContactMessage
from feedback.models import Feedback
from products.models import Product
from reviews.models import Review


class SnatchItDjangoEndToEndTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.admin_group, _ = Group.objects.get_or_create(name='Admin')
        self.brand_group, _ = Group.objects.get_or_create(name='Approved Brand')
        self.user_group, _ = Group.objects.get_or_create(name='Normal User')

        self.admin = User.objects.create_user('admin_test', 'admin_test@snatchit.example', 'StrongPass123')
        self.admin.groups.add(self.admin_group)

        self.brand = User.objects.create_user('brand_test', 'brand_test@snatchit.example', 'StrongPass123')
        self.brand.groups.add(self.brand_group)

        self.user = User.objects.create_user('shopper_test', 'shopper_test@snatchit.example', 'StrongPass123', first_name='Test Shopper')
        self.user.groups.add(self.user_group)
        Profile.objects.create(user=self.user, phone='9876543210', gender='Female', address='MG Road, Pune')

        self.product = Product.objects.create(
            title='Studio Canvas Sneakers',
            description='Heavyweight canvas sneakers',
            price=2999.00,
            category='shoes',
            stock=5,
            image_url='/static/assets/img/photo-f184936789-960.webp',
            created_by=self.brand,
        )
        self.home_product = Product.objects.create(
            title='Stoneware Vessel',
            description='Wheel-thrown vase',
            price=1899.00,
            category='home',
            stock=3,
            image_url='/static/assets/img/photo-f86470730-960.webp',
            created_by=self.admin,
        )

    def test_public_pages_and_all_categories(self):
        for url_name in ('dashboard', 'home', 'about', 'about-us', 'contact', 'health_check', 'feedback_form'):
            res = self.client.get(reverse(url_name))
            self.assertEqual(res.status_code, 200, f'Failed on {url_name}')

        res = self.client.get(reverse('products:product_list'))
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, 'Studio Canvas Sneakers')

        for cat in ('men', 'women', 'kids', 'shoes', 'home'):
            res = self.client.get(reverse('products:category_view', args=[cat]))
            self.assertEqual(res.status_code, 200, f'Category {cat} failed')

        res = self.client.get(reverse('products:product_list') + '?q=Canvas')
        self.assertContains(res, 'Studio Canvas Sneakers')
        self.assertNotContains(res, 'Stoneware Vessel')

    def test_contact_and_feedback_submission(self):
        res = self.client.post(reverse('contact'), {
            'name': 'Riya',
            'email': 'riya@example.com',
            'subject': 'Sizing help',
            'message': 'Do sneakers run true to size?',
        }, follow=True)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(ContactMessage.objects.count(), 1)

        res = self.client.post(reverse('submit_feedback'), {
            'name': 'Riya',
            'email': 'riya@example.com',
            'order_id': '42',
            'shopping_experience': '5',
            'product_quality': '5',
            'liked_aspects': ['Design', 'Checkout Process'],
            'improvement_areas': ['Delivery Speed'],
            'purchase_frequency': 'Sometimes',
            'recommendation': 'Definitely',
            'suggestion': 'Great packaging',
        }, follow=True)
        self.assertEqual(res.status_code, 200)
        fb = Feedback.objects.get()
        self.assertEqual(fb.improvement_areas, 'Delivery Speed')

    def test_auth_profile_and_registration(self):
        res = self.client.post(reverse('register'), {
            'username': 'newbuyer',
            'full_name': 'New Buyer',
            'email': 'newbuyer@example.com',
            'phone': '9123456789',
            'dob': '1999-05-10',
            'gender': 'Non-binary',
            'address': 'Koramangala, Bengaluru',
            'password': 'Password123',
            'confirm_password': 'Password123',
        }, follow=True)
        self.assertEqual(res.status_code, 200)
        self.assertTrue(User.objects.filter(username='newbuyer').exists())

        # Login via email
        res = self.client.post(reverse('login'), {
            'username': 'newbuyer@example.com',
            'password': 'Password123',
        }, follow=True)
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.wsgi_request.user.is_authenticated)

        # Profile & Edit Profile
        res = self.client.get(reverse('profile'))
        self.assertEqual(res.status_code, 200)
        res = self.client.post(reverse('edit_profile'), {
            'first_name': 'Updated Buyer',
            'email': 'newbuyer@example.com',
            'phone': '9123456780',
            'dob': '1999-05-10',
            'gender': 'Other',
            'address': 'Indiranagar, Bengaluru',
        }, follow=True)
        self.assertContains(res, 'Updated Buyer')

    def test_cart_stock_checkout_orders_and_reviews(self):
        self.client.force_login(self.user)

        # Add 1 item -> quantity must be 1 (not 2!)
        res = self.client.post(reverse('cart:add_to_cart', args=[self.product.id]), {'quantity': '1'}, follow=True)
        self.assertEqual(res.status_code, 200)
        cart = Cart.objects.get(user=self.user, status='Pending')
        item = CartItem.objects.get(cart=cart, product=self.product)
        self.assertEqual(item.quantity, 1)

        # Exceed stock -> clean redirect with error
        res = self.client.post(reverse('cart:add_to_cart', args=[self.product.id]), {'quantity': '99'}, follow=True)
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, 'available in stock')
        res = self.client.post(reverse('cart:add_to_cart', args=[self.product.id]), {'quantity': '5'}, follow=True)
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, 'exceed available stock')

        # Update quantity to 2
        res = self.client.post(reverse('cart:update_quantity', args=[item.id]), {'quantity': '2'}, follow=True)
        self.assertEqual(res.status_code, 200)
        item.refresh_from_db()
        self.assertEqual(item.quantity, 2)

        # Checkout
        res = self.client.post(reverse('cart:checkout'), {
            'address': 'MG Road, Pune',
            'payment_method': 'UPI',
        }, follow=True)
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, 'received')
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, 3)
        self.assertEqual(Order.objects.filter(user=self.user).count(), 1)

        # Submit review
        res = self.client.post(reverse('submit_review', args=[self.product.id]), {
            'rating': '5',
            'review_text': 'Solid stitching and fit.',
        }, follow=True)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(Review.objects.filter(product=self.product).count(), 1)

        # Regular user cannot access admin_dashboard or view_feedbacks
        res = self.client.get(reverse('admin_dashboard'))
        self.assertEqual(res.status_code, 302)
        res = self.client.get(reverse('view_feedbacks'))
        self.assertEqual(res.status_code, 403)

    def test_brand_and_admin_crud_and_order_status(self):
        self.client.force_login(self.user)
        self.client.post(reverse('cart:add_to_cart', args=[self.product.id]), {'quantity': '1'})
        self.client.post(reverse('cart:checkout'), {'address': 'Pune', 'payment_method': 'COD'})
        order = Order.objects.get(user=self.user)

        self.client.force_login(self.brand)
        res = self.client.get(reverse('admin_dashboard'))
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, 'Studio Canvas Sneakers')

        res = self.client.post(reverse('products:add_product', args=['men']), {
            'title': 'Oxford Cotton Shirt',
            'description': 'Crisp cotton shirt',
            'price': '2199.00',
            'stock': '12',
            'category': 'men',
            'image_url': '/static/assets/img/photo-f175170422-500.webp',
        }, follow=True)
        self.assertEqual(res.status_code, 200)
        self.assertTrue(Product.objects.filter(title='Oxford Cotton Shirt').exists())

        res = self.client.post(reverse('cart:update_order_status', args=[order.id]), {'status': 'Shipped'}, follow=True)
        self.assertEqual(res.status_code, 200)
        order.refresh_from_db()
        self.assertEqual(order.status, 'Shipped')

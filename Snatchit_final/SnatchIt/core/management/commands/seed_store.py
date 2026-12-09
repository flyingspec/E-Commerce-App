from django.core.management.base import BaseCommand
from django.contrib.auth.models import Group, User
from django.db import transaction

from accounts.models import Profile
from products.models import Product
from reviews.models import Review
from feedback.models import Feedback


SEED_PRODUCTS = [
    {
        'title': 'Canvas Court Low Sneakers',
        'description': 'Heavyweight 12 oz organic cotton canvas upper on a vulcanized natural rubber sole. Built for daily city wear with breathable twill lining.',
        'price': 3499.00,
        'category': 'shoes',
        'stock': 24,
        'image_url': '/static/assets/img/photo-f184936789-960.webp',
    },
    {
        'title': 'Trail Ridge Running Shoes',
        'description': 'Responsive dual-density midsole with engineered mesh ventilation and high-traction lugged outsole for road and light trail runs.',
        'price': 5299.00,
        'category': 'shoes',
        'stock': 16,
        'image_url': '/static/assets/img/photo-f54842206-960.webp',
    },
    {
        'title': 'Retro Trainer 84',
        'description': 'Heritage suede and nylon panels paired with a cushioned EVA footbed. Lightweight everyday runner with timeless proportions.',
        'price': 4199.00,
        'category': 'shoes',
        'stock': 19,
        'image_url': '/static/assets/img/photo-f156796419-960.webp',
    },
    {
        'title': 'Selvedge Indigo Denim Jacket',
        'description': '13.5 oz rinsed selvedge denim cut in a relaxed boxy silhouette with reinforced bar-tack seams and matte shank buttons.',
        'price': 4599.00,
        'category': 'men',
        'stock': 14,
        'image_url': '/static/assets/img/photo-f194512665-960.webp',
    },
    {
        'title': 'Tailored Pure Cotton Shirt & Chinos',
        'description': 'Combed long-staple cotton poplin shirt paired with structured twill trousers. Breathable weave for office-to-weekend dressing.',
        'price': 2899.00,
        'category': 'men',
        'stock': 28,
        'image_url': '/static/assets/img/photo-f175170422-500.webp',
    },
    {
        'title': 'Raw Tapered Indigo Jeans',
        'description': 'Mid-rise tapered fit woven from ring-spun cotton denim. Five-pocket construction with copper rivets and chain-stitched hem.',
        'price': 3199.00,
        'category': 'men',
        'stock': 22,
        'image_url': '/static/assets/img/photo-f22024871-960.webp',
    },
    {
        'title': 'Ribbed Merino Knit Sweater',
        'description': 'Soft mid-gauge wool knit with raglan sleeves and ribbed cuffs. Warm layering piece that holds its shape season after season.',
        'price': 3699.00,
        'category': 'women',
        'stock': 15,
        'image_url': '/static/assets/img/photo-f128695951-960.webp',
    },
    {
        'title': 'Draped Linen Summer Dress',
        'description': 'Airy midi silhouette in garment-washed linen-cotton blend with clean bias cut and concealed side-seam pockets.',
        'price': 3299.00,
        'category': 'women',
        'stock': 18,
        'image_url': '/static/assets/img/photo-f173893325-960.webp',
    },
    {
        'title': 'Junior Striped Cotton Pullover',
        'description': 'Combed organic cotton knit built for active play, with soft shoulder seams and easy machine-wash durability.',
        'price': 1499.00,
        'category': 'kids',
        'stock': 30,
        'image_url': '/static/assets/img/photo-f43468280-960.webp',
    },
    {
        'title': 'Cozy Kids Fleece Set',
        'description': 'Brushed cotton-blend fleece pullover with soft ribbed trim, keeping kids comfortable through cool mornings.',
        'price': 1799.00,
        'category': 'kids',
        'stock': 20,
        'image_url': '/static/assets/img/photo-f139561247-960.webp',
    },
    {
        'title': 'Kanazawa Stoneware Vase',
        'description': 'Wheel-thrown glazed stoneware vessel with subtle matte ash finish. Sized for dried botanicals or fresh seasonal stems.',
        'price': 2199.00,
        'category': 'home',
        'stock': 12,
        'image_url': '/static/assets/img/photo-f86470730-960.webp',
    },
    {
        'title': 'Sculpted Ceramic Table Vessel',
        'description': 'Hand-finished ceramic centerpiece fired at high temperature for watertight durability on dining tables and shelving.',
        'price': 1899.00,
        'category': 'home',
        'stock': 14,
        'image_url': '/static/assets/img/photo-f147143061-960.webp',
    },
]


class Command(BaseCommand):
    help = 'Seed default groups, demo accounts, initial catalog products, and sample reviews.'

    def handle(self, *args, **options):
        with transaction.atomic():
            admin_group, _ = Group.objects.get_or_create(name='Admin')
            brand_group, _ = Group.objects.get_or_create(name='Approved Brand')
            user_group, _ = Group.objects.get_or_create(name='Normal User')

            admin_user, created = User.objects.get_or_create(
                username='admin',
                defaults={
                    'email': 'admin@snatchit.example',
                    'first_name': 'SnatchIt Admin',
                    'is_staff': True,
                    'is_superuser': True,
                },
            )
            if created:
                admin_user.set_password('admin123')
                admin_user.save()
            admin_user.groups.add(admin_group)
            Profile.objects.get_or_create(
                user=admin_user,
                defaults={'phone': '9000000001', 'gender': 'Prefer not to say', 'address': 'Connaught Place, New Delhi'},
            )

            brand_user, created = User.objects.get_or_create(
                username='atelier_brand',
                defaults={
                    'email': 'brand@snatchit.example',
                    'first_name': 'Atelier Studio',
                    'is_staff': False,
                },
            )
            if created:
                brand_user.set_password('brand123')
                brand_user.save()
            brand_user.groups.add(brand_group)
            Profile.objects.get_or_create(
                user=brand_user,
                defaults={'phone': '9000000002', 'gender': 'Prefer not to say', 'address': 'Bandra West, Mumbai'},
            )

            shopper, created = User.objects.get_or_create(
                username='shopper',
                defaults={
                    'email': 'shopper@snatchit.example',
                    'first_name': 'Riya Sharma',
                },
            )
            if created:
                shopper.set_password('shopper123')
                shopper.save()
            shopper.groups.add(user_group)
            Profile.objects.get_or_create(
                user=shopper,
                defaults={'phone': '9000000003', 'gender': 'Female', 'address': 'Indiranagar, Bengaluru'},
            )

            if not Product.objects.exists():
                created_products = []
                for idx, item in enumerate(SEED_PRODUCTS):
                    owner = admin_user if idx % 2 == 0 else brand_user
                    product = Product.objects.create(
                        title=item['title'],
                        description=item['description'],
                        price=item['price'],
                        category=item['category'],
                        stock=item['stock'],
                        image_url=item['image_url'],
                        created_by=owner,
                    )
                    created_products.append(product)

                if created_products:
                    Review.objects.get_or_create(
                        product=created_products[0],
                        user=shopper,
                        defaults={
                            'rating': 5,
                            'review_text': 'Clean stitching and comfortable sole right out of the box.',
                        },
                    )
                    Review.objects.get_or_create(
                        product=created_products[3],
                        user=shopper,
                        defaults={
                            'rating': 5,
                            'review_text': 'Heavy denim weight feels substantial without being stiff.',
                        },
                    )

            if not Feedback.objects.exists():
                Feedback.objects.create(
                    name='Riya Sharma',
                    email='shopper@snatchit.example',
                    order_id='1001',
                    shopping_experience='5',
                    product_quality='5',
                    liked_aspects='Design, Checkout Process',
                    improvement_areas='Delivery Speed',
                    purchase_frequency='Sometimes',
                    recommendation='Definitely',
                    suggestion='Keep adding seasonal knitwear and stoneware pieces.',
                )

        self.stdout.write(self.style.SUCCESS('Seeded SnatchIt groups, users, products, and sample feedback.'))

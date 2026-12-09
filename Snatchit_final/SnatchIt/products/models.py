from django.db import models
from django.contrib.auth.models import User

CATEGORY_CHOICES = [
    ('men', 'Men'),
    ('women', 'Women'),
    ('kids', 'Kids'),
    ('home', 'Home & Living'),
    ('shoes', 'Shoes'),
]


class Product(models.Model):
    title = models.CharField(max_length=255)
    description = models.TextField()
    price = models.DecimalField(max_digits=10, decimal_places=2)
    category = models.CharField(choices=CATEGORY_CHOICES, max_length=20)
    image = models.ImageField(upload_to='products/', blank=True, null=True)
    image_url = models.CharField(max_length=500, blank=True, null=True)
    stock = models.PositiveIntegerField(default=0)
    created_by = models.ForeignKey(User, on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def display_image_url(self):
        if self.image and self.image.name and self.image.name != 'path/to/default_image.jpg':
            try:
                return self.image.url
            except ValueError:
                pass
        if self.image_url:
            return self.image_url
        return '/static/assets/img/photo-f184936789-960.webp'

    @property
    def thumb_image_url(self):
        url = self.display_image_url
        if url.endswith('-960.webp'):
            return url[:-9] + '-500.webp'
        return url

    @property
    def short_summary(self):
        text = (self.description or '').strip()
        first = text.split('. ')[0].rstrip('.')
        if len(first) <= 64:
            return first
        trimmed = first[:62].rsplit(' ', 1)[0].rstrip(',;:-')
        words = trimmed.split()
        while words and words[-1].lower() in {'with', 'and', 'for', 'in', 'of', 'on', 'to', 'a', 'an', 'the', 'by', 'from'}:
            words.pop()
        return ' '.join(words)

    @property
    def average_rating(self):
        reviews = self.reviews.all()
        if not reviews:
            return 0
        return round(sum(r.rating for r in reviews) / len(reviews), 1)

    def __str__(self):
        return self.title


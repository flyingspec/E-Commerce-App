from django.db import models


class Feedback(models.Model):
    name = models.CharField(max_length=120)
    email = models.EmailField()
    order_id = models.CharField(max_length=60, blank=True)
    shopping_experience = models.CharField(max_length=20)
    product_quality = models.CharField(max_length=20)
    liked_aspects = models.CharField(max_length=300, blank=True)
    improvement_areas = models.CharField(max_length=300, blank=True)
    purchase_frequency = models.CharField(max_length=60, blank=True)
    recommendation = models.CharField(max_length=60, blank=True)
    suggestion = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f'Feedback from {self.name} ({self.email})'

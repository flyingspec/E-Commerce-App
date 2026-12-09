from django.contrib import admin
from .models import Feedback


@admin.register(Feedback)
class FeedbackAdmin(admin.ModelAdmin):
    list_display = ('name', 'email', 'order_id', 'shopping_experience', 'product_quality', 'recommendation', 'created_at')
    search_fields = ('name', 'email', 'order_id', 'suggestion')
    list_filter = ('shopping_experience', 'product_quality', 'recommendation')

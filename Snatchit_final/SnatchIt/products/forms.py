from django import forms
from .models import Product


class ProductForm(forms.ModelForm):
    class Meta:
        model = Product
        fields = ['title', 'description', 'price', 'stock', 'category', 'image', 'image_url']
        widgets = {
            'description': forms.Textarea(attrs={'rows': 4}),
            'image_url': forms.TextInput(attrs={'placeholder': 'https://... or /static/...'}),
        }

    def clean_price(self):
        price = self.cleaned_data.get('price')
        if price is None or price <= 0:
            raise forms.ValidationError('Price must be greater than zero.')
        return price

    def clean_stock(self):
        stock = self.cleaned_data.get('stock')
        if stock is None or stock < 0:
            raise forms.ValidationError('Stock cannot be negative.')
        return stock

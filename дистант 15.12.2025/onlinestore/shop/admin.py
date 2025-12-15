from django.contrib import admin
from django.utils import timezone
from .models import Category, Product, Order, OrderItem, PromoCode

@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ['name', 'slug']
    prepopulated_fields = {'slug': ('name',)}
    search_fields = ['name']

@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ['name', 'category', 'price', 'stock', 'is_active', 'created_at']
    list_filter = ['is_active', 'category', 'created_at']
    list_editable = ['price', 'stock', 'is_active']
    prepopulated_fields = {'slug': ('name',)}
    search_fields = ['name', 'description']
    raw_id_fields = ['category']

class OrderItemInline(admin.TabularInline):
    model = OrderItem
    raw_id_fields = ['product']

@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ['id', 'full_name', 'phone', 'address', 'status', 'created_at']
    list_filter = ['status', 'created_at']
    search_fields = ['full_name', 'phone', 'address']
    inlines = [OrderItemInline]

@admin.register(PromoCode)
class PromoCodeAdmin(admin.ModelAdmin):
    list_display = ['code', 'discount', 'discount_type', 'is_active', 'valid_from', 'valid_to', 'times_used', 'usage_limit']
    list_filter = ['is_active', 'discount_type', 'valid_from', 'valid_to']
    list_editable = ['is_active', 'usage_limit']
    search_fields = ['code']
    actions = ['deactivate_codes', 'activate_codes']
    
    fieldsets = (
        ('Основная информация', {
            'fields': ('code', 'discount', 'discount_type', 'is_active')
        }),
        ('Ограничения', {
            'fields': ('min_order_amount', 'max_discount', 'usage_limit', 'valid_from', 'valid_to')
        }),
        ('Статистика', {
            'fields': ('times_used',),
            'classes': ('collapse',)
        }),
    )
    
    def deactivate_codes(self, request, queryset):
        updated = queryset.update(is_active=False)
        self.message_user(request, f'{updated} промокодов деактивировано.')
    deactivate_codes.short_description = "Деактивировать выбранные промокоды"
    
    def activate_codes(self, request, queryset):
        updated = queryset.update(is_active=True)
        self.message_user(request, f'{updated} промокодов активировано.')
    activate_codes.short_description = "Активировать выбранные промокоды"
    
    def get_readonly_fields(self, request, obj=None):
        if obj:
            return self.readonly_fields + ('times_used',)
        return self.readonly_fields
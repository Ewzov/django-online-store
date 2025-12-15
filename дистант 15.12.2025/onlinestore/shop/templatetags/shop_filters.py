from django import template

register = template.Library()

@register.filter
def filter_by_status(orders, status):
    return [order for order in orders if order.status == status]
from django.shortcuts import render, get_object_or_404, redirect
from django.views.generic import ListView, DetailView, TemplateView
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db import transaction
from django.core.paginator import Paginator, EmptyPage, PageNotAnInteger
from django.db.models import Q
from django.utils import timezone
from decimal import Decimal
from .models import Category, Product, Order, OrderItem, PromoCode
from .cart import Cart
from .forms import OrderCreateForm, SearchForm
from django.http import JsonResponse
from django.views.decorators.http import require_POST
from django.views.decorators.csrf import csrf_exempt
import json
from django.contrib.auth import logout as auth_logout
from django.contrib.auth import login, logout, authenticate
from django.contrib import messages
from .forms import UserRegisterForm, UserLoginForm


def register_view(request):
    if request.user.is_authenticated:
        return redirect('shop:home')
    
    if request.method == 'POST':
        form = UserRegisterForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(request, f'Добро пожаловать, {user.username}! Регистрация прошла успешно.')
            return redirect('shop:home')
    else:
        form = UserRegisterForm()
    
    categories = Category.objects.all()[:8]
    return render(request, 'shop/register.html', {
        'form': form,
        'categories': categories
    })


def login_view(request):
    if request.user.is_authenticated:
        return redirect('shop:home')
    
    if request.method == 'POST':
        form = UserLoginForm(request, data=request.POST)
        if form.is_valid():
            username = form.cleaned_data.get('username')
            password = form.cleaned_data.get('password')
            user = authenticate(request, username=username, password=password)
            if user is not None:
                login(request, user)
                messages.success(request, f'Добро пожаловать, {username}!')
                next_url = request.GET.get('next', 'shop:home')
                return redirect(next_url)
            else:
                messages.error(request, 'Неверное имя пользователя или пароль.')
    else:
        form = UserLoginForm()
    
    categories = Category.objects.all()[:8]
    return render(request, 'shop/login.html', {
        'form': form,
        'categories': categories
    })


@login_required
def logout_view(request):
    logout(request)
    messages.success(request, 'Вы успешно вышли из системы.')
    return redirect('shop:home')

class ProductListView(ListView):
    model = Product
    template_name = 'shop/product_list.html'
    context_object_name = 'products'
    paginate_by = 12
    
    def get_queryset(self):
        queryset = Product.objects.filter(is_active=True)
        category_slug = self.kwargs.get('category_slug')
        
        if category_slug:
            category = get_object_or_404(Category, slug=category_slug)
            queryset = queryset.filter(category=category)
        
        search_query = self.request.GET.get('query')
        if search_query:
            queryset = queryset.filter(
                Q(name__icontains=search_query) | Q(description__icontains=search_query)
            )
        
        sort_by = self.request.GET.get('sort_by')
        if sort_by == 'price_asc':
            queryset = queryset.order_by('price')
        elif sort_by == 'price_desc':
            queryset = queryset.order_by('-price')
        elif sort_by == 'newest':
            queryset = queryset.order_by('-created_at')
        
        return queryset
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['category'] = None
        category_slug = self.kwargs.get('category_slug')
        if category_slug:
            context['category'] = get_object_or_404(Category, slug=category_slug)
        context['categories'] = Category.objects.all()
        context['form'] = SearchForm(self.request.GET or None)
        return context

class ProductDetailView(DetailView):
    model = Product
    template_name = 'shop/product_detail.html'
    context_object_name = 'product'
    
    def get_queryset(self):
        return Product.objects.filter(is_active=True)
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['categories'] = Category.objects.all()
        return context

def cart_detail(request):
    cart = Cart(request)
    categories = Category.objects.all()[:8]
    
    if request.method == 'POST':
        product_id = request.POST.get('product_id')
        quantity = request.POST.get('quantity', 1)
        action = request.POST.get('action')
        
        try:
            if quantity:
                quantity = int(quantity)
            
            if action and product_id:
                product = Product.objects.get(id=product_id)
                
                if action == 'update':
                    cart.add(product, quantity, override_quantity=True)
                elif action == 'remove':
                    cart.remove(product)
                elif action == 'clear':
                    cart.clear()
        
        except (Product.DoesNotExist, ValueError, TypeError):
            pass
        
        return redirect('shop:cart_detail')
    
    recommended_products = Product.objects.filter(is_active=True).order_by('-created_at')[:4]
    
    return render(request, 'shop/cart_detail.html', {
        'cart': cart,
        'categories': categories,
        'recommended_products': recommended_products
    })

def cart_add(request, product_id):
    cart = Cart(request)
    product = get_object_or_404(Product, id=product_id)
    cart.add(product)
    
    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return JsonResponse({
            'success': True,
            'cart_count': len(cart),
            'message': 'Товар добавлен в корзину'
        })
    
    return redirect('shop:cart_detail')

def cart_remove(request, product_id):
    cart = Cart(request)
    product = get_object_or_404(Product, id=product_id)
    cart.remove(product)
    return redirect('shop:cart_detail')

@transaction.atomic
def order_create(request):
    cart = Cart(request)
    categories = Category.objects.all()[:8]
    
    if not cart:
        return redirect('shop:product_list') 
    
    if request.method == 'POST':
        form = OrderCreateForm(request.POST)
        if form.is_valid():
            try:
                order = form.save(commit=False)
                
                if request.user.is_authenticated:
                    order.user = request.user
                
                order.save()
                
                for item in cart:
                    product = item['product']
                    quantity = item['quantity']
                    
                    if product.stock < quantity:
                        raise ValueError(f'Недостаточно товара: {product.name}')
                    
                    OrderItem.objects.create(
                        order=order,
                        product=product,
                        quantity=quantity,
                        price_at_purchase=item['price']
                    )
                    
                    product.stock -= quantity
                    product.save()
                
                cart.clear()
                return render(request, 'shop/order_created.html', {
                    'order': order,
                    'categories': categories
                })
            
            except ValueError as e:
                form.add_error(None, str(e))
    else:
        form = OrderCreateForm()
    
    return render(request, 'shop/order_create.html', {
        'form': form,
        'cart': cart,
        'categories': categories
    })

class OrderListView(LoginRequiredMixin, ListView):
    model = Order
    template_name = 'shop/order_list.html'
    context_object_name = 'orders'
    
    def get_queryset(self):
        return Order.objects.filter(user=self.request.user)
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['categories'] = Category.objects.all()
        return context

class HomeView(TemplateView):
    template_name = 'shop/home.html'
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['categories'] = Category.objects.all()
        context['new_products'] = Product.objects.filter(is_active=True).order_by('-created_at')[:8]
        context['top_products'] = Product.objects.filter(is_active=True).order_by('-created_at')[:8]
        return context

def apply_promo_code(code, cart_total):
    try:
        promo = PromoCode.objects.get(code=code)
        
        if not promo.is_valid():
            return cart_total, 0, "Промокод недействителен"
        
        if cart_total < promo.min_order_amount:
            return cart_total, 0, f"Минимальная сумма заказа для промокода: {promo.min_order_amount} ₽"
        
        if promo.discount_type == 'percent':
            discount_amount = cart_total * (promo.discount / 100)
            if promo.max_discount:
                discount_amount = min(discount_amount, promo.max_discount)
        else:
            discount_amount = promo.discount
        
        final_total = max(cart_total - discount_amount, Decimal('0'))
        return final_total, discount_amount, promo, None
    
    except PromoCode.DoesNotExist:
        return cart_total, 0, None, "Промокод не найден"

@transaction.atomic
def order_create(request):
    cart = Cart(request)
    categories = Category.objects.all()[:8]
    
    if not cart:
        return redirect('shop:product_list')
    
    cart_total = cart.get_total_price()
    discount_amount = Decimal('0')
    promo_code_obj = None
    promo_error = None
    
    if request.method == 'POST':
        form = OrderCreateForm(request.POST)
        
        if form.is_valid():
            promo_code_input = form.cleaned_data.get('promo_code', '').strip()
            
            if promo_code_input:
                final_total, discount_amount, promo_code_obj, promo_error = apply_promo_code(
                    promo_code_input, 
                    cart_total
                )
                
                if promo_error:
                    form.add_error('promo_code', promo_error)
            
            if not promo_error:
                try:
                    order = form.save(commit=False)
                    
                    if request.user.is_authenticated:
                        order.user = request.user
                    
                    if promo_code_obj:
                        order.promo_code = promo_code_obj
                        order.discount = discount_amount
                    
                    order.save()
                    
                    for item in cart:
                        product = item['product']
                        quantity = item['quantity']
                        
                        if product.stock < quantity:
                            raise ValueError(f'Недостаточно товара: {product.name}')
                        
                        OrderItem.objects.create(
                            order=order,
                            product=product,
                            quantity=quantity,
                            price_at_purchase=item['price']
                        )
                        
                        product.stock -= quantity
                        product.save()
                    
                    if promo_code_obj:
                        promo_code_obj.use()
                    
                    cart.clear()
                    return render(request, 'shop/order_created.html', {
                        'order': order,
                        'categories': categories
                    })
                
                except ValueError as e:
                    form.add_error(None, str(e))
    else:
        form = OrderCreateForm()
    
    return render(request, 'shop/order_create.html', {
        'form': form,
        'cart': cart,
        'categories': categories,
        'cart_total': cart_total,
        'discount_amount': discount_amount,
        'final_total': cart_total - discount_amount,
        'promo_error': promo_error
    })
@csrf_exempt
@require_POST
def check_promo_code(request):
    try:
        data = json.loads(request.body)
        promo_code = data.get('promo_code')
        cart_total = Decimal(data.get('cart_total', 0))
        
        if not promo_code:
            return JsonResponse({'valid': False, 'error': 'Введите промокод'})
        
        try:
            promo = PromoCode.objects.get(code=promo_code)
            
            if not promo.is_valid():
                return JsonResponse({'valid': False, 'error': 'Промокод недействителен'})
            
            if cart_total < promo.min_order_amount:
                return JsonResponse({
                    'valid': False, 
                    'error': f'Минимальная сумма заказа: {promo.min_order_amount} ₽'
                })
            
            if promo.discount_type == 'percent':
                discount_amount = cart_total * (promo.discount / 100)
                if promo.max_discount:
                    discount_amount = min(discount_amount, promo.max_discount)
            else:
                discount_amount = promo.discount
            
            final_total = max(cart_total - discount_amount, Decimal('0'))
            
            return JsonResponse({
                'valid': True,
                'discount': float(discount_amount),
                'final_total': float(final_total),
                'promo_type': promo.discount_type,
                'promo_value': float(promo.discount)
            })
        
        except PromoCode.DoesNotExist:
            return JsonResponse({'valid': False, 'error': 'Промокод не найден'})
    
    except Exception as e:
        return JsonResponse({'valid': False, 'error': str(e)})
    


@login_required
def logout_view(request):
    auth_logout(request)
    return redirect('shop:home')
import logging

from django import forms
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme

from helsin import ratelimit

logger = logging.getLogger('helsin.accounts')

LOGIN_LIMIT = (10, 300)         # attempts per window (seconds), per client address
REGISTER_LIMIT = (5, 3600)


class RegisterForm(UserCreationForm):
    email = forms.EmailField(label='ایمیل', required=False)

    class Meta:
        model = User
        fields = ('username', 'email', 'password1', 'password2')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        labels = {'username': 'نام کاربری', 'password1': 'رمز عبور', 'password2': 'تکرار رمز عبور'}
        for key, label in labels.items():
            self.fields[key].label = label
        for field in self.fields.values():
            field.help_text = ''
        self.fields['password1'].help_text = 'حداقل ۸ نویسه؛ رمز رایج یا فقط عددی پذیرفته نمی‌شود.'


def _safe_next(request, default='home'):
    target = request.POST.get('next') or request.GET.get('next') or ''
    if target and url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        return target
    return default


def register_view(request):
    if request.method == 'POST':
        limit = ratelimit.hit('register', ratelimit.client_ip(request), *REGISTER_LIMIT)
        form = RegisterForm(request.POST)
        if not limit.allowed:
            messages.error(request, 'تعداد تلاش‌ها زیاد بوده است. بعداً دوباره امتحان کنید.')
        elif form.is_valid():
            user = form.save(commit=False)
            user.email = form.cleaned_data.get('email', '')
            user.save()
            login(request, user)
            messages.success(request, 'حساب کاربری شما ساخته شد. خوش آمدید!')
            return redirect('home')
    else:
        form = RegisterForm()
    return render(request, 'accounts/register.html', {'form': form})


def login_view(request):
    error = ''
    if request.method == 'POST':
        ip = ratelimit.client_ip(request)
        limit = ratelimit.hit('login', ip, *LOGIN_LIMIT)
        if not limit.allowed:
            logger.warning('login rate limit reached ip=%s', ip)
            error = 'تعداد تلاش‌های ناموفق زیاد بوده است. چند دقیقه بعد دوباره امتحان کنید.'
        else:
            username = request.POST.get('username', '').strip()
            password = request.POST.get('password', '')
            user = authenticate(request, username=username, password=password)
            if user is not None:
                login(request, user)
                ratelimit.reset('login', ip)
                return redirect(_safe_next(request))
            error = 'نام کاربری یا رمز عبور درست نیست.'
    return render(request, 'accounts/login.html', {'error': error, 'next': request.GET.get('next', '')})


def logout_view(request):
    if request.method == 'POST':
        logout(request)                     # also flushes the session, including any assistant conversation
    return redirect('home')

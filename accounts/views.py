from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.shortcuts import get_object_or_404, redirect, render
from .decorators import role_required
from .forms import AdminUserForm, ProfileForm, RegisterForm
from .models import User

LOCKOUT_LIMIT = 5
LOCKOUT_SECONDS = 15 * 60


def login_view(request):
    if request.user.is_authenticated:
        return redirect("dashboard:index")

    if request.method == "POST":
        username = request.POST.get("username", "").strip()
        password = request.POST.get("password", "")
        cache_key = f"login_fail:{username.lower()}"
        attempts = cache.get(cache_key, 0)

        if attempts >= LOCKOUT_LIMIT:
            messages.error(request, "Too many failed login attempts. Please try again in 15 minutes.")
            return render(request, "accounts/login.html")

        user = authenticate(request, username=username, password=password)
        if user is None and "@" in username:
            # Allow login with email as well
            try:
                u = User.objects.get(email__iexact=username)
                user = authenticate(request, username=u.username, password=password)
            except User.DoesNotExist:
                user = None

        if user is not None:
            cache.delete(cache_key)
            login(request, user)
            next_url = request.GET.get("next") or "dashboard:index"
            return redirect(next_url)

        cache.set(cache_key, attempts + 1, LOCKOUT_SECONDS)
        messages.error(request, "Invalid username or password.")

    return render(request, "accounts/login.html")


def logout_view(request):
    logout(request)
    return redirect("accounts:login")


def register_view(request):
    if request.user.is_authenticated:
        return redirect("dashboard:index")
    if request.method == "POST":
        form = RegisterForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, "Account created successfully. You can now log in.")
            return redirect("accounts:login")
    else:
        form = RegisterForm()
    return render(request, "accounts/register.html", {"form": form})


@login_required
def profile_view(request):
    if request.method == "POST":
        form = ProfileForm(request.POST, instance=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, "Profile updated.")
            return redirect("accounts:profile")
    else:
        form = ProfileForm(instance=request.user)
    return render(request, "accounts/profile.html", {"form": form})


@role_required(User.Role.ADMIN)
def user_list_view(request):
    users = User.objects.all().order_by("username")
    return render(request, "accounts/user_list.html", {"users": users})


@role_required(User.Role.ADMIN)
def user_edit_view(request, pk):
    target_user = get_object_or_404(User, pk=pk)
    if request.method == "POST":
        form = AdminUserForm(request.POST, instance=target_user)
        if form.is_valid():
            form.save()
            messages.success(request, f"Updated user {target_user.username}.")
            return redirect("accounts:user_list")
    else:
        form = AdminUserForm(instance=target_user)
    return render(request, "accounts/user_form.html", {"form": form, "target_user": target_user})

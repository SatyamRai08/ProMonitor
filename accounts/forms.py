from django import forms
from django.contrib.auth.forms import UserCreationForm
from .models import User


class RegisterForm(UserCreationForm):
    """Public registration form; new users always receive the Team Member role."""

    first_name = forms.CharField(max_length=150, required=True)
    last_name = forms.CharField(max_length=150, required=True)
    email = forms.EmailField(required=True)

    class Meta:
        model = User
        fields = ("username", "first_name", "last_name", "email", "phone", "organization", "password1", "password2")

    def save(self, commit=True):
        user = super().save(commit=False)
        user.role = User.Role.MEMBER
        if commit:
            user.save()
        return user


class ProfileForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ("first_name", "last_name", "email", "phone", "organization", "email_opt_out")


class AdminUserForm(forms.ModelForm):
    """Administrator form to edit user details, role, and active status."""

    class Meta:
        model = User
        fields = ("username", "first_name", "last_name", "email", "role", "phone", "organization", "is_active", "email_opt_out")

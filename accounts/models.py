from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    """Custom user model with role-based access control and notification preferences."""

    class Role(models.TextChoices):
        ADMIN = "ADMIN", "Administrator"
        MANAGER = "MANAGER", "Project Manager"
        MEMBER = "MEMBER", "Team Member"
        CLIENT = "CLIENT", "Client"

    email = models.EmailField(unique=True)
    role = models.CharField(max_length=10, choices=Role.choices, default=Role.MEMBER)
    phone = models.CharField(max_length=15, blank=True)
    organization = models.CharField(max_length=120, blank=True)
    email_opt_out = models.BooleanField(default=False)

    def __str__(self):
        full_name = self.get_full_name().strip()
        return f"{full_name} ({self.username})" if full_name else self.username

    @property
    def is_admin_role(self):
        return self.role == self.Role.ADMIN or self.is_superuser

    @property
    def is_manager_role(self):
        return self.role == self.Role.MANAGER

    @property
    def is_member_role(self):
        return self.role == self.Role.MEMBER

    @property
    def is_client_role(self):
        return self.role == self.Role.CLIENT

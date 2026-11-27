import os
import uuid
from datetime import date
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator, MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import F, Q


def validate_file_size(value):
    """Reject uploaded files larger than 10 MB."""
    max_size = 10 * 1024 * 1024
    if value.size > max_size:
        raise ValidationError("File size must not exceed 10 MB.")


def attachment_upload_path(instance, filename):
    """Store uploaded files under a randomized name to prevent path traversal/collisions."""
    ext = os.path.splitext(filename)[1].lower()
    return f"attachments/{date.today().strftime('%Y/%m')}/{uuid.uuid4().hex}{ext}"


class Project(models.Model):
    """A time-bound project with a manager, optional client, team members, and computed health."""

    class Status(models.TextChoices):
        PLANNED = "PLANNED", "Planned"
        ACTIVE = "ACTIVE", "Active"
        ON_HOLD = "ON_HOLD", "On Hold"
        COMPLETED = "COMPLETED", "Completed"
        CANCELLED = "CANCELLED", "Cancelled"

    class Priority(models.TextChoices):
        LOW = "LOW", "Low"
        MEDIUM = "MEDIUM", "Medium"
        HIGH = "HIGH", "High"

    class Health(models.TextChoices):
        ON_TRACK = "ON_TRACK", "On Track"
        AT_RISK = "AT_RISK", "At Risk"
        DELAYED = "DELAYED", "Delayed"

    code = models.CharField(max_length=20, unique=True)
    name = models.CharField(max_length=150)
    description = models.TextField(blank=True)
    manager = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="managed_projects",
    )
    client = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="client_projects",
        limit_choices_to={"role": "CLIENT"},
    )
    members = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        through="ProjectMember",
        related_name="projects",
    )
    start_date = models.DateField()
    end_date = models.DateField()
    status = models.CharField(
        max_length=12, choices=Status.choices, default=Status.PLANNED, db_index=True
    )
    priority = models.CharField(
        max_length=6, choices=Priority.choices, default=Priority.MEDIUM
    )
    budget = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    progress = models.PositiveSmallIntegerField(
        default=0, validators=[MaxValueValidator(100)]
    )
    health = models.CharField(
        max_length=10, choices=Health.choices, default=Health.ON_TRACK, db_index=True
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(end_date__gte=F("start_date")),
                name="project_end_after_start",
            )
        ]

    def __str__(self):
        return f"{self.code} - {self.name}"


class ProjectMember(models.Model):
    """Through model linking users to projects with an optional role label."""

    project = models.ForeignKey(Project, on_delete=models.CASCADE)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    role_in_project = models.CharField(max_length=60, blank=True)
    joined_on = models.DateField(default=date.today)

    class Meta:
        unique_together = ("project", "user")

    def __str__(self):
        return f"{self.user} in {self.project.code}"


class Milestone(models.Model):
    """A dated, weighted checkpoint inside a project."""

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        IN_PROGRESS = "IN_PROGRESS", "In Progress"
        COMPLETED = "COMPLETED", "Completed"
        DELAYED = "DELAYED", "Delayed"

    project = models.ForeignKey(
        Project, on_delete=models.CASCADE, related_name="milestones"
    )
    title = models.CharField(max_length=150)
    description = models.TextField(blank=True)
    order = models.PositiveSmallIntegerField(default=0)
    due_date = models.DateField(db_index=True)
    weight = models.PositiveSmallIntegerField(
        default=1, validators=[MinValueValidator(1)]
    )
    status = models.CharField(
        max_length=12, choices=Status.choices, default=Status.PENDING, db_index=True
    )
    progress = models.PositiveSmallIntegerField(default=0)
    completed_on = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ["order", "due_date"]

    def __str__(self):
        return f"{self.project.code}: {self.title}"


class Attachment(models.Model):
    """File attachment linked to a project and optionally a task."""

    project = models.ForeignKey(
        Project, on_delete=models.CASCADE, related_name="attachments"
    )
    task = models.ForeignKey(
        "tasks.Task", null=True, blank=True, on_delete=models.CASCADE, related_name="attachments"
    )
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    file = models.FileField(
        upload_to=attachment_upload_path,
        validators=[
            FileExtensionValidator(["pdf", "docx", "xlsx", "png", "jpg", "jpeg", "zip"]),
            validate_file_size,
        ],
    )
    original_name = models.CharField(max_length=255, blank=True)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    def save(self, *args, **kwargs):
        if self.file and not self.original_name:
            self.original_name = os.path.basename(self.file.name)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.original_name or os.path.basename(self.file.name)


class ActivityLog(models.Model):
    """Per-project audit trail of significant actions."""

    project = models.ForeignKey(
        Project, on_delete=models.CASCADE, related_name="activity"
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL
    )
    action = models.CharField(max_length=60)
    details = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"[{self.project.code}] {self.action}"

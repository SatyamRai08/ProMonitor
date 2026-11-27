from django.conf import settings
from django.db import models


class Notification(models.Model):
    """In-app notification for assignments, reminders, overdue alerts, and comments."""

    class Kind(models.TextChoices):
        ASSIGNED = "ASSIGNED", "Assigned"
        REMINDER = "REMINDER", "Reminder"
        OVERDUE = "OVERDUE", "Overdue"
        MILESTONE = "MILESTONE", "Milestone"
        COMMENT = "COMMENT", "Comment"

    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notifications",
    )
    kind = models.CharField(max_length=12, choices=Kind.choices)
    message = models.CharField(max_length=255)
    link = models.CharField(max_length=255, blank=True)
    is_read = models.BooleanField(default=False, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"[{self.kind}] {self.recipient}: {self.message}"

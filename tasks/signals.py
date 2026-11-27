from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver
from projects.services import update_project
from tasks.models import Task


@receiver([post_save, post_delete], sender=Task)
def task_changed(sender, instance, **kwargs):
    """Automatically recalculate milestone and project progress when a task changes."""
    if instance.milestone_id:
        update_project(instance.milestone.project)

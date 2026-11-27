import logging
from datetime import date, timedelta
from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from notifications.models import Notification
from projects.models import ActivityLog, Milestone, Project
from tasks.models import Task

logger = logging.getLogger(__name__)


def log_activity(project: Project, user, action: str, details: str = ""):
    """Record a significant action in the project's activity log."""
    ActivityLog.objects.create(project=project, user=user, action=action, details=details)


def notify_user(recipient, kind: str, message: str, link: str = "", send_email: bool = True):
    """Create an in-app notification and optionally send an e-mail."""
    if not recipient:
        return None
    notif = Notification.objects.create(
        recipient=recipient,
        kind=kind,
        message=message[:255],
        link=link[:255],
    )
    if send_email and not getattr(recipient, "email_opt_out", False) and recipient.email:
        try:
            send_mail(
                subject=f"[ProMonitor] {kind.title()}: {message[:60]}",
                message=message,
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[recipient.email],
                fail_silently=False,
            )
        except Exception as exc:
            logger.warning("Failed to send notification email to %s: %s", recipient.email, exc)
    return notif


@transaction.atomic
def update_milestone(ms: Milestone, today=None):
    """Recalculate milestone progress and status from its tasks."""
    today = today or date.today()
    total = ms.tasks.count()
    done = ms.tasks.filter(status=Task.Status.DONE).count()
    ms.progress = round(done * 100 / total) if total else 0
    if total and done == total:
        ms.status = Milestone.Status.COMPLETED
        ms.completed_on = ms.completed_on or today
    elif ms.due_date < today:
        ms.status = Milestone.Status.DELAYED
        ms.completed_on = None
    elif ms.tasks.exclude(status=Task.Status.TODO).exists():
        ms.status = Milestone.Status.IN_PROGRESS
        ms.completed_on = None
    else:
        ms.status = Milestone.Status.PENDING
        ms.completed_on = None
    ms.save(update_fields=["progress", "status", "completed_on"])


@transaction.atomic
def update_project(project: Project, today=None):
    """Recalculate project progress (weighted average) and schedule-variance health."""
    today = today or date.today()
    mss = list(project.milestones.all())
    for ms in mss:
        update_milestone(ms, today)
    wsum = sum(m.weight for m in mss)
    project.progress = round(sum(m.progress * m.weight for m in mss) / wsum) if wsum else 0

    span = (project.end_date - project.start_date).days
    elapsed = (today - project.start_date).days
    if today >= project.end_date:
        expected = 100
    elif span > 0:
        expected = max(0, min(100, elapsed * 100 / span))
    else:
        expected = 100

    variance = project.progress - expected
    if (today > project.end_date and project.progress < 100) or variance < -25:
        project.health = Project.Health.DELAYED
    elif variance < -10:
        project.health = Project.Health.AT_RISK
    else:
        project.health = Project.Health.ON_TRACK

    project.save(update_fields=["progress", "health"])


def _already_notified_today(recipient, kind: str, message: str, today: date) -> bool:
    return Notification.objects.filter(
        recipient=recipient,
        kind=kind,
        message=message[:255],
        created_at__date=today,
    ).exists()


def create_reminders(project: Project, today=None):
    """Create 3-day, 1-day, overdue task alerts and 7-day milestone alerts."""
    today = today or date.today()
    open_tasks = Task.objects.filter(milestone__project=project).exclude(status=Task.Status.DONE).select_related("assignee", "milestone")

    for task in open_tasks:
        days_left = (task.due_date - today).days
        link = f"/tasks/{task.pk}/"
        if days_left in (3, 1) and task.assignee:
            msg = f"Reminder: Task '{task.title}' is due in {days_left} day(s) ({task.due_date})."
            if not _already_notified_today(task.assignee, Notification.Kind.REMINDER, msg, today):
                notify_user(task.assignee, Notification.Kind.REMINDER, msg, link)
        elif days_left < 0:
            msg = f"Overdue: Task '{task.title}' was due on {task.due_date}."
            if task.assignee and not _already_notified_today(task.assignee, Notification.Kind.OVERDUE, msg, today):
                notify_user(task.assignee, Notification.Kind.OVERDUE, msg, link)
            if project.manager != task.assignee and not _already_notified_today(project.manager, Notification.Kind.OVERDUE, msg, today):
                notify_user(project.manager, Notification.Kind.OVERDUE, msg, link)

    for ms in project.milestones.exclude(status=Milestone.Status.COMPLETED):
        days_left = (ms.due_date - today).days
        if 0 <= days_left <= 7 and ms.progress < 70:
            msg = f"Milestone '{ms.title}' in {project.code} is due on {ms.due_date} with only {ms.progress}% progress."
            if not _already_notified_today(project.manager, Notification.Kind.MILESTONE, msg, today):
                notify_user(project.manager, Notification.Kind.MILESTONE, msg, f"/projects/{project.pk}/")

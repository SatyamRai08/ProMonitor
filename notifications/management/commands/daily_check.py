from datetime import date
from django.core.management.base import BaseCommand
from projects.models import Project
from projects.services import create_reminders, update_project


class Command(BaseCommand):
    help = "Re-evaluate active projects' progress/health and send due-date/overdue reminders."

    def handle(self, *args, **options):
        today = date.today()
        active_projects = Project.objects.filter(status=Project.Status.ACTIVE)
        count = 0
        for project in active_projects:
            update_project(project, today=today)
            create_reminders(project, today=today)
            count += 1
        self.stdout.write(self.style.SUCCESS(f"Processed {count} active project(s)."))

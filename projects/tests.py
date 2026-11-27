from datetime import date, timedelta
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from accounts.models import User
from notifications.models import Notification
from projects.models import Milestone, Project, ProjectMember
from projects.services import create_reminders, update_project
from tasks.models import Comment, Task


class ProMonitorTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            username="admin1", email="admin@example.com", password="StrongPass123!", role=User.Role.ADMIN
        )
        self.manager = User.objects.create_user(
            username="mgr1", email="mgr@example.com", password="StrongPass123!", role=User.Role.MANAGER
        )
        self.member = User.objects.create_user(
            username="mem1", email="mem@example.com", password="StrongPass123!", role=User.Role.MEMBER
        )
        self.client_user = User.objects.create_user(
            username="cli1", email="cli@example.com", password="StrongPass123!", role=User.Role.CLIENT
        )
        self.today = date.today()
        self.project = Project.objects.create(
            code="PRJ-001",
            name="Smart Automation",
            manager=self.manager,
            client=self.client_user,
            start_date=self.today - timedelta(days=50),
            end_date=self.today + timedelta(days=50),
            status=Project.Status.ACTIVE,
        )
        ProjectMember.objects.create(project=self.project, user=self.member)
        self.ms1 = Milestone.objects.create(
            project=self.project, title="Phase 1", due_date=self.today + timedelta(days=10), weight=1
        )
        self.ms2 = Milestone.objects.create(
            project=self.project, title="Phase 2", due_date=self.today + timedelta(days=30), weight=3
        )

    def test_login_valid_and_invalid(self):
        resp = self.client.post(reverse("accounts:login"), {"username": "mgr1", "password": "StrongPass123!"})
        self.assertRedirects(resp, reverse("dashboard:index"))
        self.client.logout()
        resp = self.client.post(reverse("accounts:login"), {"username": "mgr1", "password": "wrong"})
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(resp.wsgi_request.user.is_authenticated)

    def test_rbac_member_cannot_create_project(self):
        self.client.force_login(self.member)
        resp = self.client.get(reverse("projects:create"))
        self.assertEqual(resp.status_code, 403)

    def test_milestone_progress_and_weighted_project_progress(self):
        t1 = Task.objects.create(milestone=self.ms1, assignee=self.member, title="T1", due_date=self.today + timedelta(days=5))
        t2 = Task.objects.create(milestone=self.ms1, assignee=self.member, title="T2", due_date=self.today + timedelta(days=5))
        Task.objects.create(milestone=self.ms2, assignee=self.member, title="T3", due_date=self.today + timedelta(days=15))

        t1.status = Task.Status.DONE
        t1.save()
        self.ms1.refresh_from_db()
        self.assertEqual(self.ms1.progress, 50)

        t2.status = Task.Status.DONE
        t2.save()
        self.ms1.refresh_from_db()
        self.project.refresh_from_db()
        self.assertEqual(self.ms1.progress, 100)
        self.assertEqual(self.ms1.status, Milestone.Status.COMPLETED)
        # Weight 1 at 100% + Weight 3 at 0% => 25%
        self.assertEqual(self.project.progress, 25)

    def test_schedule_variance_health_and_reminders(self):
        # Project is 50 days into 100 (expected 50%), progress 0% -> variance -50 -> DELAYED
        t = Task.objects.create(
            milestone=self.ms1, assignee=self.member, title="Overdue Task", due_date=self.today - timedelta(days=1)
        )
        update_project(self.project, today=self.today)
        self.project.refresh_from_db()
        self.assertEqual(self.project.health, Project.Health.DELAYED)

        create_reminders(self.project, today=self.today)
        self.assertTrue(Notification.objects.filter(recipient=self.member, kind=Notification.Kind.OVERDUE).exists())

    def test_client_readonly_and_exports(self):
        self.client.force_login(self.client_user)
        resp = self.client.get(reverse("projects:detail", args=[self.project.pk]))
        self.assertEqual(resp.status_code, 200)
        resp_csv = self.client.get(reverse("projects:export_csv", args=[self.project.pk]))
        self.assertEqual(resp_csv.status_code, 200)
        resp_pdf = self.client.get(reverse("projects:export_pdf", args=[self.project.pk]))
        self.assertEqual(resp_pdf.status_code, 200)

    def test_comment_xss_escaping_and_attachment_validation(self):
        t = Task.objects.create(milestone=self.ms1, assignee=self.member, title="T-Collab", due_date=self.today)
        self.client.force_login(self.member)
        self.client.post(reverse("tasks:detail", args=[t.pk]), {"body": "<script>alert(1)</script>"})
        resp = self.client.get(reverse("tasks:detail", args=[t.pk]))
        self.assertNotContains(resp, "<script>alert(1)</script>")
        self.assertContains(resp, "&lt;script&gt;alert(1)&lt;/script&gt;")

        bad_file = SimpleUploadedFile("malware.exe", b"MZ...", content_type="application/octet-stream")
        resp_up = self.client.post(
            reverse("projects:detail", args=[self.project.pk]),
            {"upload_attachment": "1", "file": bad_file},
        )
        self.assertEqual(self.project.attachments.count(), 0)

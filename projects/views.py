import csv
import io
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.http import FileResponse, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from accounts.decorators import get_accessible_projects, role_required, user_can_access_project
from accounts.models import User
from tasks.models import Task
from .forms import AttachmentForm, MilestoneForm, ProjectForm
from .models import Attachment, Milestone, Project, ProjectMember
from .services import log_activity, update_project


@login_required
def project_list(request):
    projects = get_accessible_projects(request.user).select_related("manager", "client")
    q = request.GET.get("q", "").strip()
    status = request.GET.get("status", "")
    priority = request.GET.get("priority", "")
    health = request.GET.get("health", "")

    if q:
        projects = projects.filter(Q(name__icontains=q) | Q(code__icontains=q))
    if status:
        projects = projects.filter(status=status)
    if priority:
        projects = projects.filter(priority=priority)
    if health:
        projects = projects.filter(health=health)

    return render(
        request,
        "projects/project_list.html",
        {
            "projects": projects,
            "q": q,
            "status_filter": status,
            "priority_filter": priority,
            "health_filter": health,
            "status_choices": Project.Status.choices,
            "priority_choices": Project.Priority.choices,
            "health_choices": Project.Health.choices,
        },
    )


@role_required(User.Role.ADMIN, User.Role.MANAGER)
def project_create(request):
    if request.method == "POST":
        form = ProjectForm(request.POST)
        if form.is_valid():
            project = form.save(commit=False)
            project.manager = request.user
            project.save()
            for member in form.cleaned_data["members_select"]:
                ProjectMember.objects.get_or_create(project=project, user=member)
            log_activity(project, request.user, "Project created", f"Created {project.code}")
            messages.success(request, f"Project '{project.name}' created.")
            return redirect("projects:detail", pk=project.pk)
    else:
        form = ProjectForm()
    return render(request, "projects/project_form.html", {"form": form, "title": "Create Project"})


@login_required
def project_detail(request, pk):
    project = get_object_or_404(Project.objects.select_related("manager", "client"), pk=pk)
    if not user_can_access_project(request.user, project):
        raise PermissionDenied()

    milestones = project.milestones.prefetch_related("tasks__assignee").all()
    members = project.projectmember_set.select_related("user").all()
    attachments = project.attachments.select_related("uploaded_by").all()
    activities = project.activity.select_related("user")[:20]
    attachment_form = AttachmentForm()

    if request.method == "POST" and "upload_attachment" in request.POST:
        if request.user.is_client_role:
            raise PermissionDenied()
        attachment_form = AttachmentForm(request.POST, request.FILES)
        if attachment_form.is_valid():
            att = attachment_form.save(commit=False)
            att.project = project
            att.uploaded_by = request.user
            att.save()
            log_activity(project, request.user, "File uploaded", att.original_name)
            messages.success(request, "File uploaded.")
            return redirect("projects:detail", pk=project.pk)
        messages.error(request, "File type/size not allowed.")

    return render(
        request,
        "projects/project_detail.html",
        {
            "project": project,
            "milestones": milestones,
            "members": members,
            "attachments": attachments,
            "activities": activities,
            "attachment_form": attachment_form,
        },
    )


@role_required(User.Role.ADMIN, User.Role.MANAGER)
def project_edit(request, pk):
    project = get_object_or_404(Project, pk=pk)
    if not (request.user.is_admin_role or project.manager_id == request.user.id):
        raise PermissionDenied()

    if request.method == "POST":
        form = ProjectForm(request.POST, instance=project)
        if form.is_valid():
            project = form.save()
            selected = set(form.cleaned_data["members_select"].values_list("id", flat=True))
            ProjectMember.objects.filter(project=project).exclude(user_id__in=selected).delete()
            for uid in selected:
                ProjectMember.objects.get_or_create(project=project, user_id=uid)
            update_project(project)
            log_activity(project, request.user, "Project updated", f"Updated {project.code}")
            messages.success(request, "Project updated.")
            return redirect("projects:detail", pk=project.pk)
    else:
        form = ProjectForm(instance=project)
    return render(request, "projects/project_form.html", {"form": form, "title": f"Edit {project.code}", "project": project})


@role_required(User.Role.ADMIN)
def project_delete(request, pk):
    project = get_object_or_404(Project, pk=pk)
    if request.method == "POST":
        code = project.code
        project.delete()
        messages.success(request, f"Project {code} deleted.")
        return redirect("projects:list")
    return render(request, "projects/project_confirm_delete.html", {"project": project})


@role_required(User.Role.ADMIN, User.Role.MANAGER)
def milestone_create(request, project_pk):
    project = get_object_or_404(Project, pk=project_pk)
    if not (request.user.is_admin_role or project.manager_id == request.user.id):
        raise PermissionDenied()
    if request.method == "POST":
        form = MilestoneForm(request.POST, project=project)
        if form.is_valid():
            ms = form.save(commit=False)
            ms.project = project
            ms.save()
            update_project(project)
            log_activity(project, request.user, "Milestone added", ms.title)
            messages.success(request, f"Milestone '{ms.title}' added.")
            return redirect("projects:detail", pk=project.pk)
    else:
        form = MilestoneForm(project=project)
    return render(request, "projects/milestone_form.html", {"form": form, "project": project, "title": "Add Milestone"})


@role_required(User.Role.ADMIN, User.Role.MANAGER)
def milestone_edit(request, pk):
    ms = get_object_or_404(Milestone.objects.select_related("project"), pk=pk)
    if not (request.user.is_admin_role or ms.project.manager_id == request.user.id):
        raise PermissionDenied()
    if request.method == "POST":
        form = MilestoneForm(request.POST, instance=ms, project=ms.project)
        if form.is_valid():
            form.save()
            update_project(ms.project)
            log_activity(ms.project, request.user, "Milestone updated", ms.title)
            messages.success(request, "Milestone updated.")
            return redirect("projects:detail", pk=ms.project.pk)
    else:
        form = MilestoneForm(instance=ms, project=ms.project)
    return render(request, "projects/milestone_form.html", {"form": form, "project": ms.project, "title": f"Edit {ms.title}"})


@role_required(User.Role.ADMIN, User.Role.MANAGER)
def milestone_delete(request, pk):
    ms = get_object_or_404(Milestone.objects.select_related("project"), pk=pk)
    if not (request.user.is_admin_role or ms.project.manager_id == request.user.id):
        raise PermissionDenied()
    if request.method == "POST":
        project = ms.project
        title = ms.title
        ms.delete()
        update_project(project)
        log_activity(project, request.user, "Milestone deleted", title)
        messages.success(request, f"Milestone '{title}' deleted.")
        return redirect("projects:detail", pk=project.pk)
    return render(request, "projects/milestone_confirm_delete.html", {"milestone": ms})


@login_required
def attachment_download(request, pk):
    att = get_object_or_404(Attachment.objects.select_related("project"), pk=pk)
    if not user_can_access_project(request.user, att.project):
        raise PermissionDenied()
    return FileResponse(att.file.open("rb"), as_attachment=True, filename=att.original_name)


@login_required
def export_csv(request, pk):
    project = get_object_or_404(Project, pk=pk)
    if not user_can_access_project(request.user, project):
        raise PermissionDenied()
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = f'attachment; filename="{project.code}_tasks.csv"'
    writer = csv.writer(response)
    writer.writerow(["Milestone", "Task", "Assignee", "Priority", "Status", "Due Date", "Estimated Hours"])
    for task in Task.objects.filter(milestone__project=project).select_related("milestone", "assignee"):
        writer.writerow([
            task.milestone.title,
            task.title,
            task.assignee.username if task.assignee else "Unassigned",
            task.get_priority_display(),
            task.get_status_display(),
            task.due_date,
            task.estimated_hours or "",
        ])
    return response


@login_required
def export_pdf(request, pk):
    project = get_object_or_404(Project.objects.select_related("manager", "client"), pk=pk)
    if not user_can_access_project(request.user, project):
        raise PermissionDenied()

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4)
    styles = getSampleStyleSheet()
    elements = [
        Paragraph(f"ProMonitor Project Status Report: {project.code} - {project.name}", styles["Title"]),
        Spacer(1, 12),
        Paragraph(
            f"<b>Manager:</b> {project.manager} &nbsp;&nbsp; <b>Status:</b> {project.get_status_display()} &nbsp;&nbsp; "
            f"<b>Health:</b> {project.get_health_display()} &nbsp;&nbsp; <b>Progress:</b> {project.progress}%",
            styles["Normal"],
        ),
        Paragraph(f"<b>Timeline:</b> {project.start_date} to {project.end_date}", styles["Normal"]),
        Spacer(1, 14),
        Paragraph("Milestones", styles["Heading2"]),
    ]

    ms_data = [["Title", "Due Date", "Weight", "Status", "Progress"]]
    for ms in project.milestones.all():
        ms_data.append([ms.title, str(ms.due_date), str(ms.weight), ms.get_status_display(), f"{ms.progress}%"])

    table = Table(ms_data, colWidths=[180, 80, 50, 90, 60])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0d6efd")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
    ]))
    elements.append(table)
    doc.build(elements)
    buffer.seek(0)
    return FileResponse(buffer, as_attachment=True, filename=f"{project.code}_report.pdf")

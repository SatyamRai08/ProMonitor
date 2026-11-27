from datetime import date, timedelta
from django.contrib.auth.decorators import login_required
from django.db.models import Avg, Count, Q
from django.http import JsonResponse
from django.shortcuts import render
from accounts.decorators import get_accessible_projects
from projects.models import Milestone, Project
from tasks.models import Task


@login_required
def index(request):
    today = date.today()
    projects = get_accessible_projects(request.user)
    project_id = request.GET.get("project")
    if project_id:
        projects = projects.filter(pk=project_id)

    tasks_qs = Task.objects.filter(milestone__project__in=projects)
    if request.user.is_member_role:
        tasks_qs = tasks_qs.filter(assignee=request.user)

    proj_agg = projects.aggregate(
        total=Count("id"),
        active=Count("id", filter=Q(status=Project.Status.ACTIVE)),
        avg_progress=Avg("progress"),
    )
    open_tasks_count = tasks_qs.exclude(status=Task.Status.DONE).count()
    overdue_tasks = tasks_qs.filter(due_date__lt=today).exclude(status=Task.Status.DONE).select_related("milestone__project", "assignee")[:10]
    upcoming_milestones = Milestone.objects.filter(
        project__in=projects,
        due_date__gte=today,
        due_date__lte=today + timedelta(days=14),
    ).exclude(status=Milestone.Status.COMPLETED).select_related("project")[:10]

    return render(
        request,
        "dashboard/index.html",
        {
            "projects": projects[:10],
            "all_projects": get_accessible_projects(request.user),
            "selected_project": project_id,
            "active_projects_count": proj_agg["active"] or 0,
            "avg_progress": round(proj_agg["avg_progress"] or 0),
            "open_tasks_count": open_tasks_count,
            "overdue_tasks": overdue_tasks,
            "overdue_count": overdue_tasks.count(),
            "upcoming_milestones": upcoming_milestones,
        },
    )


@login_required
def chart_data(request):
    projects = get_accessible_projects(request.user)
    project_id = request.GET.get("project")
    if project_id:
        projects = projects.filter(pk=project_id)

    tasks_qs = Task.objects.filter(milestone__project__in=projects)
    if request.user.is_member_role:
        tasks_qs = tasks_qs.filter(assignee=request.user)

    proj_status = list(projects.values("status").annotate(count=Count("id")))
    task_status = list(tasks_qs.values("status").annotate(count=Count("id")))
    workload = list(
        tasks_qs.exclude(status=Task.Status.DONE)
        .filter(assignee__isnull=False)
        .values("assignee__username")
        .annotate(count=Count("id"))
        .order_by("-count")[:10]
    )

    return JsonResponse({
        "project_status": proj_status,
        "task_status": task_status,
        "workload": workload,
    })

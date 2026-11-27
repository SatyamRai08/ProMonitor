from functools import wraps
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.contrib.auth.decorators import login_required


def role_required(*roles):
    """Allow access only to authenticated users whose role is in `roles` (or superusers)."""
    def decorator(view_func):
        @login_required
        @wraps(view_func)
        def _wrapped(request, *args, **kwargs):
            if request.user.is_superuser or request.user.role in roles:
                return view_func(request, *args, **kwargs)
            raise PermissionDenied("You do not have permission to access this page.")
        return _wrapped
    return decorator


def get_accessible_projects(user):
    """Return queryset of projects visible to `user` according to their role."""
    from projects.models import Project

    if user.is_admin_role:
        return Project.objects.all()
    return Project.objects.filter(
        Q(manager=user) | Q(members=user) | Q(client=user)
    ).distinct()


def user_can_access_project(user, project) -> bool:
    """Check if `user` has read access to `project`."""
    if user.is_admin_role:
        return True
    if project.manager_id == user.id or project.client_id == user.id:
        return True
    return project.members.filter(pk=user.pk).exists()

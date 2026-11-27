from django.contrib import admin
from .models import ActivityLog, Attachment, Milestone, Project, ProjectMember


@admin.register(Project)
class ProjectAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "manager", "status", "health", "progress", "start_date", "end_date")
    list_filter = ("status", "health", "priority")
    search_fields = ("code", "name")


admin.site.register(ProjectMember)
admin.site.register(Milestone)
admin.site.register(Attachment)
admin.site.register(ActivityLog)

from django.urls import path
from . import views

app_name = "projects"

urlpatterns = [
    path("", views.project_list, name="list"),
    path("create/", views.project_create, name="create"),
    path("<int:pk>/", views.project_detail, name="detail"),
    path("<int:pk>/edit/", views.project_edit, name="edit"),
    path("<int:pk>/delete/", views.project_delete, name="delete"),
    path("<int:project_pk>/milestones/add/", views.milestone_create, name="milestone_create"),
    path("milestones/<int:pk>/edit/", views.milestone_edit, name="milestone_edit"),
    path("milestones/<int:pk>/delete/", views.milestone_delete, name="milestone_delete"),
    path("attachments/<int:pk>/download/", views.attachment_download, name="attachment_download"),
    path("<int:pk>/export/csv/", views.export_csv, name="export_csv"),
    path("<int:pk>/export/pdf/", views.export_pdf, name="export_pdf"),
]

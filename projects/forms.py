from django import forms
from accounts.models import User
from .models import Attachment, Milestone, Project, ProjectMember


class ProjectForm(forms.ModelForm):
    members_select = forms.ModelMultipleChoiceField(
        queryset=User.objects.filter(is_active=True).exclude(role=User.Role.CLIENT),
        required=False,
        widget=forms.CheckboxSelectMultiple,
        label="Team Members",
    )

    class Meta:
        model = Project
        fields = (
            "code",
            "name",
            "description",
            "client",
            "start_date",
            "end_date",
            "status",
            "priority",
            "budget",
        )
        widgets = {
            "start_date": forms.DateInput(attrs={"type": "date"}),
            "end_date": forms.DateInput(attrs={"type": "date"}),
            "description": forms.Textarea(attrs={"rows": 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk:
            self.fields["members_select"].initial = self.instance.members.all()

    def clean(self):
        cleaned = super().clean()
        start = cleaned.get("start_date")
        end = cleaned.get("end_date")
        if start and end and end < start:
            raise forms.ValidationError("End date cannot be earlier than start date.")
        return cleaned


class MilestoneForm(forms.ModelForm):
    class Meta:
        model = Milestone
        fields = ("title", "description", "order", "due_date", "weight")
        widgets = {
            "due_date": forms.DateInput(attrs={"type": "date"}),
            "description": forms.Textarea(attrs={"rows": 2}),
        }

    def __init__(self, *args, project=None, **kwargs):
        self.project = project
        super().__init__(*args, **kwargs)

    def clean_due_date(self):
        due = self.cleaned_data["due_date"]
        if self.project and (due < self.project.start_date or due > self.project.end_date):
            raise forms.ValidationError("Milestone date must fall within the project dates.")
        return due


class AttachmentForm(forms.ModelForm):
    class Meta:
        model = Attachment
        fields = ("file",)

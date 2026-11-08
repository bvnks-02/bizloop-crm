from decimal import Decimal

from django.conf import settings
from django.core.validators import MaxValueValidator
from django.db import models
from django.utils import timezone

from core.models import Branch

User = settings.AUTH_USER_MODEL


class Project(models.Model):
    class Status(models.TextChoices):
        PLANNED = 'PLANNED', 'Planned'
        ACTIVE = 'ACTIVE', 'Active'
        ON_HOLD = 'ON_HOLD', 'On hold'
        DELIVERED = 'DELIVERED', 'Delivered'
        CANCELLED = 'CANCELLED', 'Cancelled'

    name = models.CharField(max_length=200, db_index=True)
    account = models.ForeignKey('crmapp.Account', null=True, blank=True, on_delete=models.SET_NULL,
                                related_name='projects')
    deal = models.OneToOneField('sales.Deal', null=True, blank=True, on_delete=models.SET_NULL,
                                related_name='project')
    branch = models.CharField(max_length=20, choices=Branch.choices, default=Branch.ENGINEERING, db_index=True)
    owner = models.ForeignKey(User, on_delete=models.PROTECT, related_name='owned_projects')
    members = models.ManyToManyField(User, blank=True, related_name='projects')
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PLANNED, db_index=True)
    start_date = models.DateField(null=True, blank=True)
    due_date = models.DateField(null=True, blank=True)
    budget = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal('0.00'))
    description = models.TextField(blank=True)
    postmortem = models.TextField(blank=True, help_text='Internal: what happened, root cause, what changes')
    delivered_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if self.status == self.Status.DELIVERED and not self.delivered_at:
            self.delivered_at = timezone.now()
        super().save(*args, **kwargs)


class ChecklistItem(models.Model):
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name='checklist')
    title = models.CharField(max_length=200)
    done = models.BooleanField(default=False)
    position = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['position', 'id']

    def __str__(self):
        return self.title


class Task(models.Model):
    class Status(models.TextChoices):
        BACKLOG = 'BACKLOG', 'Backlog'
        TODO = 'TODO', 'To Do'
        IN_PROGRESS = 'IN_PROGRESS', 'In Progress'
        REVIEW = 'REVIEW', 'Review'
        BLOCKED = 'BLOCKED', 'Blocked'
        DONE = 'DONE', 'Done'

    class Priority(models.TextChoices):
        URGENT = 'URGENT', 'Urgent'
        HIGH = 'HIGH', 'High'
        NORMAL = 'NORMAL', 'Normal'

    OPEN_STATUSES = ['BACKLOG', 'TODO', 'IN_PROGRESS', 'REVIEW', 'BLOCKED']

    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    project = models.ForeignKey(Project, null=True, blank=True, on_delete=models.CASCADE, related_name='tasks')
    branch = models.CharField(max_length=20, choices=Branch.choices, default=Branch.GENERAL, db_index=True)
    assignee = models.ForeignKey(User, on_delete=models.PROTECT, related_name='tasks',
                                 help_text='The one accountable owner of this task')
    reviewer = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name='review_tasks')
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.TODO, db_index=True)
    priority = models.CharField(max_length=8, choices=Priority.choices, default=Priority.NORMAL, db_index=True)
    progress = models.PositiveSmallIntegerField(default=0, validators=[MaxValueValidator(100)])
    due_at = models.DateTimeField(null=True, blank=True, db_index=True)
    blocker = models.TextField(blank=True)
    links = models.TextField(blank=True, help_text='Relevant files or links, one per line')
    position = models.PositiveIntegerField(default=0)
    completed_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['position', '-created_at']
        indexes = [models.Index(fields=['assignee', 'status'])]

    def __str__(self):
        return self.title

    @property
    def is_overdue(self):
        return bool(self.due_at and self.status != self.Status.DONE and self.due_at < timezone.now())

    def save(self, *args, **kwargs):
        if self.project_id and self.branch == Branch.GENERAL:
            self.branch = Project.objects.filter(pk=self.project_id).values_list('branch', flat=True).first() or self.branch
        if self.status == self.Status.DONE:
            self.completed_at = self.completed_at or timezone.now()
            self.progress = 100
        else:
            self.completed_at = None
        super().save(*args, **kwargs)


class TaskComment(models.Model):
    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name='comments')
    author = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name='+')
    body = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at']

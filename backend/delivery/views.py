from django.db.models import Count, Q
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response
from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_view

from core.audit import AuditMixin
from core.csvio import CSVExportMixin
from core.models import Role
from core.permissions import can_see_finance
from core.roles import DELIVERY_MANAGE_ROLES, SALES_READ_ROLES, has_role, head_branch_of, is_ceo
from core.scoping import scope_projects, scope_tasks
from notifications.models import Notification
from notifications.service import notify

from .models import ChecklistItem, Project, Task
from .serializers import ChecklistItemSerializer, ProjectSerializer, TaskCommentSerializer, TaskSerializer

ASSIGNEE_FIELDS = {'status', 'progress', 'blocker', 'links', 'description', 'position'}


def can_manage_project(user, project=None, branch=None):
    if has_role(user, DELIVERY_MANAGE_ROLES):
        return True
    hb = head_branch_of(user)
    target_branch = project.branch if project else branch
    if hb and target_branch == hb:
        return True
    return bool(project and project.owner_id == user.pk)


class ProjectViewSet(AuditMixin, CSVExportMixin, viewsets.ModelViewSet):
    serializer_class = ProjectSerializer
    search_fields = ['name', 'account__name', 'description']
    filterset_fields = {'status': ['exact', 'in'], 'branch': ['exact'], 'owner': ['exact'], 'account': ['exact'],
                        'members': ['exact'], 'due_date': ['lte', 'gte']}
    ordering_fields = ['created_at', 'due_date', 'name']
    ordering = ['-created_at']
    csv_fields = ['id', 'name', 'account', 'branch', 'owner', 'status', 'start_date', 'due_date', 'budget',
                  'delivered_at']

    def get_queryset(self):
        qs = Project.objects.select_related('owner', 'account').prefetch_related('members', 'checklist').annotate(
            tasks_total=Count('tasks', distinct=True),
            tasks_done=Count('tasks', filter=Q(tasks__status='DONE'), distinct=True),
            tasks_blocked=Count('tasks', filter=Q(tasks__status='BLOCKED'), distinct=True))
        return scope_projects(qs, self.request.user)

    def get_csv_fields(self):
        if has_role(self.request.user, SALES_READ_ROLES):
            return self.csv_fields
        return [f for f in self.csv_fields if f not in ProjectSerializer.MONEY_FIELDS]

    def get_create_kwargs(self):
        kw = {'created_by': self.request.user}
        if 'owner' not in self.request.data:
            kw['owner'] = self.request.user
        return kw

    def perform_create(self, serializer):
        if not can_manage_project(self.request.user, branch=serializer.validated_data.get('branch')):
            raise PermissionDenied('You cannot create projects in this branch.')
        super().perform_create(serializer)

    def perform_update(self, serializer):
        if not can_manage_project(self.request.user, project=serializer.instance):
            raise PermissionDenied('Only the project owner or management can edit this project.')
        super().perform_update(serializer)

    def perform_destroy(self, instance):
        if not is_ceo(self.request.user):
            raise PermissionDenied('Only the CEO can delete projects. Cancel it instead.')
        super().perform_destroy(instance)

    def after_save(self, instance, created, before):
        if created or (before and before.get('owner') != instance.owner_id):
            if instance.owner_id != self.request.user.pk:
                notify(instance.owner, f'You own project: {instance.name}', '', Notification.Kind.ASSIGNED,
                       f'/projects/{instance.pk}')

    @extend_schema(description='Revenue, costs and margin of the project. Finance roles only.')
    @action(detail=True, methods=['get'])
    def economics(self, request, pk=None):
        if not can_see_finance(request.user):
            raise PermissionDenied()
        from finance.services import project_economics
        return Response(project_economics(self.get_object()))


class ChecklistItemViewSet(AuditMixin, viewsets.ModelViewSet):
    serializer_class = ChecklistItemSerializer
    filterset_fields = ['project']
    pagination_class = None

    def get_queryset(self):
        projects = scope_projects(Project.objects.all(), self.request.user)
        return ChecklistItem.objects.filter(project__in=projects)

    def _check(self, project):
        user = self.request.user
        if not (can_manage_project(user, project=project) or project.members.filter(pk=user.pk).exists()):
            raise PermissionDenied()

    def perform_create(self, serializer):
        self._check(serializer.validated_data['project'])
        super().perform_create(serializer)

    def perform_update(self, serializer):
        self._check(serializer.instance.project)
        super().perform_update(serializer)

    def perform_destroy(self, instance):
        self._check(instance.project)
        super().perform_destroy(instance)


@extend_schema_view(list=extend_schema(parameters=[OpenApiParameter('mine', int, description='1 = only tasks assigned to me'),
                                       OpenApiParameter('overdue', int, description='1 = only overdue tasks')]))
class TaskViewSet(AuditMixin, CSVExportMixin, viewsets.ModelViewSet):
    serializer_class = TaskSerializer
    search_fields = ['title', 'description', 'project__name']
    filterset_fields = {'status': ['exact', 'in'], 'priority': ['exact', 'in'], 'assignee': ['exact'],
                        'project': ['exact'], 'branch': ['exact'], 'due_at': ['lte', 'gte', 'isnull'],
                        'reviewer': ['exact']}
    ordering_fields = ['due_at', 'priority', 'created_at', 'position', 'updated_at']
    ordering = ['position', '-created_at']
    csv_fields = ['id', 'title', 'project', 'branch', 'assignee', 'status', 'priority', 'progress', 'due_at',
                  'blocker', 'completed_at']

    def get_queryset(self):
        qs = Task.objects.select_related('assignee', 'reviewer', 'project').annotate(
            comments_count=Count('comments'))
        mine = self.request.query_params.get('mine')
        if mine in ('1', 'true'):
            qs = qs.filter(assignee=self.request.user)
        overdue = self.request.query_params.get('overdue')
        if overdue in ('1', 'true'):
            from django.utils import timezone
            qs = qs.filter(due_at__lt=timezone.now()).exclude(status='DONE')
        return scope_tasks(qs, self.request.user)

    def _can_manage(self, project, branch):
        user = self.request.user
        if project is not None:
            return can_manage_project(user, project=project)
        return can_manage_project(user, branch=branch)

    def get_create_kwargs(self):
        kw = {'created_by': self.request.user}
        if 'assignee' not in self.request.data:
            kw['assignee'] = self.request.user
        return kw

    def perform_create(self, serializer):
        user = self.request.user
        data = serializer.validated_data
        assignee = data.get('assignee', user)
        project = data.get('project')
        if not self._can_manage(project, data.get('branch')):
            # Anyone may create a personal task for themselves, or a task in a project they belong to.
            member = project is not None and project.members.filter(pk=user.pk).exists()
            if assignee != user or (project is not None and not member):
                raise PermissionDenied('You can only create tasks for yourself.')
        super().perform_create(serializer)

    def perform_update(self, serializer):
        user = self.request.user
        task = serializer.instance
        if not self._can_manage(task.project, task.branch) and task.created_by_id != user.pk:
            if task.assignee_id != user.pk and task.reviewer_id != user.pk:
                raise PermissionDenied()
            extra = set(serializer.validated_data) - ASSIGNEE_FIELDS
            if extra:
                raise PermissionDenied(f'Assignees can only update: {", ".join(sorted(ASSIGNEE_FIELDS))}.')
        super().perform_update(serializer)

    def perform_destroy(self, instance):
        if not self._can_manage(instance.project, instance.branch) and instance.created_by_id != self.request.user.pk:
            raise PermissionDenied()
        super().perform_destroy(instance)

    def after_save(self, instance, created, before):
        user = self.request.user
        if (created or (before and before.get('assignee') != instance.assignee_id)) and instance.assignee_id != user.pk:
            notify(instance.assignee, f'New task: {instance.title}',
                   f'Priority {instance.get_priority_display()}'
                   + (f' · due {instance.due_at:%d/%m %H:%M}' if instance.due_at else ''),
                   Notification.Kind.ASSIGNED, f'/tasks/{instance.pk}')
        became_blocked = instance.status == Task.Status.BLOCKED and (created or before.get('status') != 'BLOCKED')
        if became_blocked:
            from core.models import Profile
            targets = set()
            if instance.project_id:
                targets.add(instance.project.owner)
            for p in Profile.objects.filter(role=Role.COO, user__is_active=True).select_related('user'):
                targets.add(p.user)
            for t in targets:
                if t and t.pk != user.pk:
                    notify(t, f'Blocked: {instance.title}', instance.blocker, Notification.Kind.BLOCKED,
                           f'/tasks/{instance.pk}')
        if instance.status == Task.Status.REVIEW and instance.reviewer_id and before and before.get('status') != 'REVIEW':
            notify(instance.reviewer, f'Ready for review: {instance.title}', '', Notification.Kind.ASSIGNED,
                   f'/tasks/{instance.pk}')

    @extend_schema(description='Tasks grouped by status (max 200 per column). Accepts the same filters as the tasks list.')
    @action(detail=False, methods=['get'])
    def board(self, request):
        """Tasks grouped by status for the kanban board (max 200 per column)."""
        qs = self.filter_queryset(self.get_queryset())
        out = {}
        for status, label in Task.Status.choices:
            items = qs.filter(status=status).order_by('position', '-updated_at')[:200]
            out[status] = TaskSerializer(items, many=True, context={'request': request}).data
        return Response(out)

    @extend_schema(description='GET lists the comments; POST body: {body}. Notifies the assignee and reviewer.')
    @action(detail=True, methods=['get', 'post'])
    def comments(self, request, pk=None):
        task = self.get_object()
        if request.method == 'POST':
            s = TaskCommentSerializer(data={'task': task.pk, 'body': request.data.get('body', '')})
            s.is_valid(raise_exception=True)
            s.save(author=request.user)
            for u in {task.assignee, task.reviewer} - {None, request.user}:
                notify(u, f'Comment on: {task.title}', s.validated_data['body'][:300], Notification.Kind.SYSTEM,
                       f'/tasks/{task.pk}')
            return Response(s.data, status=201)
        return Response(TaskCommentSerializer(task.comments.select_related('author'), many=True).data)

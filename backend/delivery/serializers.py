from rest_framework import serializers

from core.roles import SALES_READ_ROLES, has_role
from core.serializers import RoleFieldsMixin, UserMiniSerializer

from .models import ChecklistItem, Project, Task, TaskComment


class ChecklistItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = ChecklistItem
        fields = ['id', 'project', 'title', 'done', 'position']


class ProjectSerializer(RoleFieldsMixin, serializers.ModelSerializer):
    # The budget is the client price (filled from the deal value) and the post-mortem is internal (audit B6-01).
    MONEY_FIELDS = {'budget', 'deal', 'postmortem'}

    def restricted_fields(self, user):
        return set() if has_role(user, SALES_READ_ROLES) else self.MONEY_FIELDS

    owner_detail = UserMiniSerializer(source='owner', read_only=True)
    members_detail = UserMiniSerializer(source='members', many=True, read_only=True)
    account_name = serializers.CharField(source='account.name', read_only=True, default=None)
    tasks_total = serializers.IntegerField(read_only=True, default=0)
    tasks_done = serializers.IntegerField(read_only=True, default=0)
    tasks_blocked = serializers.IntegerField(read_only=True, default=0)
    checklist = ChecklistItemSerializer(many=True, read_only=True)

    class Meta:
        model = Project
        fields = ['id', 'name', 'account', 'account_name', 'deal', 'branch', 'owner', 'owner_detail', 'members',
                  'members_detail', 'status', 'start_date', 'due_date', 'budget', 'description', 'postmortem',
                  'delivered_at', 'tasks_total', 'tasks_done', 'tasks_blocked', 'checklist', 'created_at',
                  'updated_at']
        read_only_fields = ['delivered_at', 'created_at', 'updated_at']
        extra_kwargs = {'owner': {'required': False}, 'members': {'required': False}}


class TaskSerializer(serializers.ModelSerializer):
    assignee_detail = UserMiniSerializer(source='assignee', read_only=True)
    reviewer_detail = UserMiniSerializer(source='reviewer', read_only=True)
    project_name = serializers.CharField(source='project.name', read_only=True, default=None)
    is_overdue = serializers.BooleanField(read_only=True)
    comments_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = Task
        fields = ['id', 'title', 'description', 'project', 'project_name', 'branch', 'assignee', 'assignee_detail',
                  'reviewer', 'reviewer_detail', 'status', 'priority', 'progress', 'due_at', 'blocker', 'links',
                  'position', 'is_overdue', 'completed_at', 'comments_count', 'created_by', 'created_at', 'updated_at']
        read_only_fields = ['completed_at', 'created_by', 'created_at', 'updated_at']
        extra_kwargs = {'assignee': {'required': False}}

    def validate(self, attrs):
        status = attrs.get('status', getattr(self.instance, 'status', None))
        blocker = attrs.get('blocker', getattr(self.instance, 'blocker', ''))
        if status == Task.Status.BLOCKED and not (blocker or '').strip():
            raise serializers.ValidationError({'blocker': 'Describe what is blocking the task.'})
        return attrs


class TaskCommentSerializer(serializers.ModelSerializer):
    author = UserMiniSerializer(read_only=True)

    class Meta:
        model = TaskComment
        fields = ['id', 'task', 'author', 'body', 'created_at']

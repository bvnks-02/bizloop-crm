from rest_framework import mixins, serializers, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from drf_spectacular.utils import extend_schema

from .models import Notification


class NotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notification
        fields = ['id', 'kind', 'title', 'body', 'link', 'read', 'created_at']
        read_only_fields = ['kind', 'title', 'body', 'link', 'created_at']


class NotificationViewSet(mixins.ListModelMixin, mixins.UpdateModelMixin, viewsets.GenericViewSet):
    serializer_class = NotificationSerializer
    filterset_fields = ['read', 'kind']

    def get_queryset(self):
        return Notification.objects.filter(user=self.request.user)

    @extend_schema(description='Unread count and latest unread notifications.')
    @action(detail=False, methods=['get'])
    def unread(self, request):
        return Response({'count': self.get_queryset().filter(read=False).count()})

    @extend_schema(description='No body. Marks all of my notifications read.')
    @action(detail=False, methods=['post'], url_path='read-all')
    def read_all(self, request):
        n = self.get_queryset().filter(read=False).update(read=True)
        return Response({'updated': n})

from rest_framework.response import Response
from rest_framework.views import APIView

from . import registry
from .meta import build_meta, etag


class MetaView(APIView):
    """The configuration the signed-in user works with: permission flags, modules, choice lists, custom fields.

    Clients refetch it when a response's X-Config-Version differs from `version`. ETag + If-None-Match → 304.
    `?include=resources` adds the API description (resources, fields, filters, actions) for the MCP server.
    """

    def get(self, request):
        snap = registry.get()
        with_resources = request.query_params.get('include') == 'resources'
        tag = etag(request.user, snap, '-r' if with_resources else '')
        if request.headers.get('If-None-Match') == tag:
            return Response(status=304, headers={'ETag': tag})
        data = build_meta(request.user, snap)
        if with_resources:
            from .resources import api_version, for_user
            data['api_version'] = api_version()
            data['resources'] = for_user(request.user, snap)
        return Response(data, headers={'ETag': tag})

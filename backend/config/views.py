from rest_framework.response import Response
from rest_framework.views import APIView

from . import registry
from .meta import build_meta, etag


class MetaView(APIView):
    """The configuration the signed-in user works with: permission flags, modules, choice lists, custom fields.

    Clients refetch it when a response's X-Config-Version differs from `version`. ETag + If-None-Match → 304.
    """

    def get(self, request):
        snap = registry.get()
        tag = etag(request.user, snap)
        if request.headers.get('If-None-Match') == tag:
            return Response(status=304, headers={'ETag': tag})
        return Response(build_meta(request.user, snap), headers={'ETag': tag})

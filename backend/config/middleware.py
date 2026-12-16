from . import registry


class ConfigVersionMiddleware:
    """Adds `X-Config-Version` to every API response so clients know when to refetch /api/meta/ (spec 003 §7.1).

    Inside CONFIG_VERSION_CHECK_INTERVAL this costs no query.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if request.path.startswith('/api/'):
            response['X-Config-Version'] = str(registry.current_version())
        return response

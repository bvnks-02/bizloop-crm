import time

from django.conf import settings
from rest_framework import serializers, status
from rest_framework.parsers import JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from .engine import VoiceError, extract, transcribe
from .models import VoiceLog
from .resolve import build_draft

MAX_AUDIO_BYTES = 10 * 1024 * 1024


def _reachable(url):
    if not url:
        return False
    import requests
    try:
        requests.get(url.rstrip('/') + '/', timeout=1.5)
        return True
    except requests.RequestException:
        return False


class VoiceStatusView(APIView):
    def get(self, request):
        from django.core.cache import cache
        status = cache.get('voice-status')
        if status is None:
            status = {'speech': _reachable(settings.VOICE_STT_URL), 'language_model': _reachable(settings.VOICE_LLM_URL)}
            cache.set('voice-status', status, 60)
        return Response(status)


class VoiceView(APIView):
    """POST audio (multipart `audio`) or text (`text`) → draft. Never saves the record itself."""
    parser_classes = [MultiPartParser, JSONParser]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'voice'

    def post(self, request):
        started = time.monotonic()
        text = (request.data.get('text') or '').strip()
        audio = request.FILES.get('audio')
        try:
            if audio:
                if audio.size > MAX_AUDIO_BYTES:
                    return Response({'detail': 'Recording is too long (max 10 MB).'}, status=400)
                text = transcribe(audio)
            if not text:
                return Response({'detail': 'Send a recording or some text.'}, status=400)
            if len(text) > 2000:
                text = text[:2000]
            data, engine = extract(text)
        except VoiceError as e:
            return Response({'detail': str(e)}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        draft = build_draft(data, request.user)
        log = VoiceLog.objects.create(user=request.user, transcript=text, intent=draft['intent'], draft=draft,
                                      engine=engine, duration_ms=int((time.monotonic() - started) * 1000))
        return Response({'id': log.id, 'transcript': text, 'engine': engine, **draft})


class ConfirmSerializer(serializers.Serializer):
    model = serializers.CharField(max_length=60)
    object_id = serializers.CharField(max_length=40)


class VoiceConfirmView(APIView):
    """Called after the user saved the reviewed draft, to link the transcript to the record."""

    def post(self, request, pk):
        s = ConfirmSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        n = VoiceLog.objects.filter(pk=pk, user=request.user).update(
            confirmed_model=s.validated_data['model'], confirmed_object_id=s.validated_data['object_id'])
        if s.validated_data['model'] == 'finance.transaction':
            from finance.models import Transaction
            log = VoiceLog.objects.filter(pk=pk, user=request.user).first()
            if log:
                Transaction.objects.filter(pk=s.validated_data['object_id'], created_by=request.user, voice_transcript='').update(
                    voice_transcript=log.transcript)
        return Response({'linked': bool(n)})

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction
from django.http import JsonResponse, StreamingHttpResponse
from django.shortcuts import get_object_or_404
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.csrf import csrf_exempt
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import generics, permissions, status
from rest_framework.exceptions import AuthenticationFailed, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.authentication import JWTAuthentication

from apps.tasks.models import Project

from . import services, tickets
from .breakdown import apply_breakdown, generate_breakdown
from .exceptions import AIUnavailableError
from .models import TriageRun, TriageSuggestion
from .serializers import (
    BreakdownApplySerializer,
    BreakdownRequestSerializer,
    SuggestionSerializer,
    TriageRunSerializer,
)
from .services import get_service
from .summary import stream_summary
from .tasks import run_triage_task
from .triage import AlreadyDecidedError, decide_suggestion

User = get_user_model()


def visible_projects(user):
    return (Project.objects.filter(owner=user) | Project.objects.filter(members=user)).distinct()


def project_for(request, pk: int) -> Project:
    """The project from the URL, if the requester owns or belongs to it; otherwise 404."""
    return get_object_or_404(visible_projects(request.user), pk=pk)


class AIStatusView(APIView):
    """Tells the SPA whether to show AI controls. Never reveals the key itself."""

    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request):
        return Response({"enabled": services.is_configured(), "model": settings.ANTHROPIC_MODEL})


class BreakdownView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(request=BreakdownRequestSerializer, responses={200: OpenApiTypes.OBJECT})
    def post(self, request, pk):
        project = project_for(self.request, self.kwargs["pk"])
        service = get_service()  # 503 when ANTHROPIC_API_KEY is unset
        serializer = BreakdownRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        goal = serializer.validated_data["goal"]
        drafts = generate_breakdown(service, project, goal, request.user)
        return Response({"goal": goal, "tasks": drafts})


class BreakdownApplyView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(request=BreakdownApplySerializer, responses={201: OpenApiTypes.OBJECT})
    def post(self, request, pk):
        project = project_for(self.request, self.kwargs["pk"])
        serializer = BreakdownApplySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        created = apply_breakdown(project, request.user, serializer.validated_data["tasks"])
        return Response(
            {"created": [{"id": t.pk, "title": t.title, "priority": t.priority} for t in created]},
            status=status.HTTP_201_CREATED,
        )


class SummaryTicketView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(request=None, responses={200: OpenApiTypes.OBJECT})
    def post(self, request, pk):
        project = project_for(self.request, self.kwargs["pk"])
        get_service()  # fail fast with 503 before the browser opens EventSource
        return Response(
            {
                "ticket": tickets.issue(request.user.pk, project.pk),
                "expires_in": settings.AI_STREAM_TICKET_MAX_AGE,
            }
        )


def _authenticate_stream(request, project_pk: int):
    ticket = request.GET.get("ticket")
    if ticket:
        user_pk = tickets.load(ticket, project_pk, settings.AI_STREAM_TICKET_MAX_AGE)
        return User.objects.filter(pk=user_pk, is_active=True).first() if user_pk else None
    try:
        result = JWTAuthentication().authenticate(request)
    except AuthenticationFailed:
        return None
    return result[0] if result else None


@method_decorator(csrf_exempt, name="dispatch")  # GET only; auth is the ticket or the JWT header
class SummaryStreamView(View):
    def get(self, request, pk):
        user = _authenticate_stream(request, pk)
        if user is None:
            return JsonResponse({"detail": "Authentication credentials were not provided or are invalid."}, status=401)
        project = visible_projects(user).filter(pk=pk).first()
        if project is None:
            return JsonResponse({"detail": "Not found."}, status=404)
        try:
            service = get_service()
        except AIUnavailableError as exc:
            return JsonResponse({"detail": str(exc.detail), "code": "ai_unavailable"}, status=503)
        response = StreamingHttpResponse(stream_summary(service, project, user), content_type="text/event-stream")
        response["Cache-Control"] = "no-cache"
        response["X-Accel-Buffering"] = "no"  # disable proxy buffering (nginx)
        return response


class TriageRunListCreateView(generics.ListCreateAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = TriageRunSerializer

    def get_queryset(self):
        if "pk" not in self.kwargs:  # schema generation
            return TriageRun.objects.none()
        return TriageRun.objects.filter(project=project_for(self.request, self.kwargs["pk"])).prefetch_related(
            "suggestions"
        )

    @extend_schema(request=None, responses={202: TriageRunSerializer})
    def create(self, request, *args, **kwargs):
        project = project_for(self.request, self.kwargs["pk"])
        get_service()
        run = TriageRun.objects.create(project=project, requested_by=request.user)
        transaction.on_commit(lambda: run_triage_task.delay(run.pk))
        return Response(TriageRunSerializer(run).data, status=status.HTTP_202_ACCEPTED)


class TriageRunDetailView(generics.RetrieveAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = TriageRunSerializer
    lookup_url_kwarg = "run_pk"

    def get_queryset(self):
        if "pk" not in self.kwargs:  # schema generation
            return TriageRun.objects.none()
        return TriageRun.objects.filter(project=project_for(self.request, self.kwargs["pk"])).prefetch_related(
            "suggestions__task"
        )


class SuggestionListView(generics.ListAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = SuggestionSerializer

    def get_queryset(self):
        if "pk" not in self.kwargs:  # schema generation
            return TriageSuggestion.objects.none()
        qs = TriageSuggestion.objects.filter(run__project=project_for(self.request, self.kwargs["pk"])).select_related(
            "task"
        )
        decision = self.request.query_params.get("decision", TriageSuggestion.Decision.PENDING)
        if decision != "all":
            qs = qs.filter(decision=decision)
        return qs


class SuggestionDecisionView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    approve = True

    @extend_schema(request=None, responses={200: SuggestionSerializer})
    def post(self, request, pk, suggestion_pk):
        project = project_for(self.request, self.kwargs["pk"])
        suggestion = get_object_or_404(TriageSuggestion, pk=suggestion_pk, run__project=project)
        try:
            decided = decide_suggestion(suggestion, request.user, approve=self.approve)
        except AlreadyDecidedError as exc:
            raise ValidationError({"detail": "This suggestion was already decided."}) from exc
        return Response(SuggestionSerializer(decided).data)


class SuggestionApproveView(SuggestionDecisionView):
    approve = True


class SuggestionRejectView(SuggestionDecisionView):
    approve = False

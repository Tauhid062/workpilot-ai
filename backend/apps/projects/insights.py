"""Dashboards and team workload, computed from real project data."""
from datetime import timedelta

from django.db.models import Count, Q, Sum
from django.db.models.functions import TruncWeek
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied
from rest_framework.generics import get_object_or_404
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from django.utils import timezone

from apps.core import rbac
from apps.core.permissions import HasOrgPermission
from apps.organizations.models import OrganizationMembership

from . import access
from . import serializers as s
from .models import ActivityLog, Milestone, Project, Task
from .views import _task_counts, task_queryset

OPEN = ~Q(status=Task.Status.DONE)


def _week_start(day):
    return day - timedelta(days=day.weekday())


def completion_trend(tasks, weeks=8):
    today = timezone.localdate()
    first = _week_start(today) - timedelta(weeks=weeks - 1)
    rows = (
        tasks.filter(completed_at__date__gte=first)
        .annotate(week=TruncWeek("completed_at"))
        .values("week")
        .annotate(done=Count("id"))
    )
    by_week = {r["week"].date(): r["done"] for r in rows}
    created = (
        tasks.filter(created_at__date__gte=first)
        .annotate(week=TruncWeek("created_at"))
        .values("week")
        .annotate(n=Count("id"))
    )
    created_by_week = {r["week"].date(): r["n"] for r in created}
    out = []
    for i in range(weeks):
        week = first + timedelta(weeks=i)
        out.append({"week": week.isoformat(), "done": by_week.get(week, 0), "created": created_by_week.get(week, 0)})
    return out


def workload_rows(org_id, tasks=None):
    tasks = tasks if tasks is not None else Task.objects.filter(organization_id=org_id)
    since = timezone.now() - timedelta(days=14)
    today = timezone.localdate()
    members = (
        OrganizationMembership.objects.filter(organization_id=org_id, status=OrganizationMembership.Status.ACTIVE)
        .exclude(role__key=rbac.CLIENT)
        .select_related("user", "role")
        .order_by("user__full_name")
    )
    stats = {
        r["assignee"]: r
        for r in tasks.filter(assignee__isnull=False)
        .values("assignee")
        .annotate(
            open_tasks=Count("id", filter=OPEN),
            in_progress=Count("id", filter=Q(status=Task.Status.IN_PROGRESS)),
            overdue=Count("id", filter=OPEN & Q(due_date__lt=today)),
            done_14d=Count("id", filter=Q(status=Task.Status.DONE, completed_at__gte=since)),
            open_hours=Sum("estimate_hours", filter=OPEN),
        )
    }
    rows = []
    for m in members:
        st = stats.get(m.user_id, {})
        hours = float(st.get("open_hours") or 0)
        cap = m.weekly_capacity_hours or 0
        rows.append(
            {
                "membership_id": str(m.id),
                "user": s.UserMiniSerializer(m.user).data,
                "role": m.role.key,
                "role_name": m.role.name,
                "title": m.title or m.user.job_title,
                "skills": m.skills,
                "weekly_capacity_hours": cap,
                "open_tasks": st.get("open_tasks", 0),
                "in_progress": st.get("in_progress", 0),
                "overdue": st.get("overdue", 0),
                "done_14d": st.get("done_14d", 0),
                "open_hours": hours,
                "load_percent": round(100 * hours / cap) if cap else None,
            }
        )
    return rows


class DashboardView(APIView):
    """One call for the dashboard. What it contains depends on the caller's
    role, and every number comes from records the caller is allowed to see."""

    permission_classes = [IsAuthenticated, HasOrgPermission]

    @extend_schema(responses=inline_serializer("Dashboard", {"role": serializers.CharField()}))
    def get(self, request, org_pk=None):
        m = request.membership
        today = timezone.localdate()
        week_ago = timezone.now() - timedelta(days=7)
        projects = access.visible_projects(m)
        tasks = access.visible_tasks(m)
        ctx = {"membership": m}
        client_view = access.is_client(m)

        my_open = tasks.filter(assignee=request.user).filter(OPEN)
        stats = {
            "active_projects": projects.filter(status=Project.Status.ACTIVE).count(),
            "total_projects": projects.count(),
            "open_tasks": tasks.filter(OPEN).count(),
            "overdue_tasks": tasks.filter(OPEN, due_date__lt=today).count(),
            "completed_this_week": tasks.filter(status=Task.Status.DONE, completed_at__gte=week_ago).count(),
            "due_this_week": tasks.filter(OPEN, due_date__gte=today, due_date__lte=today + timedelta(days=7)).count(),
            "my_open_tasks": my_open.count(),
            "my_overdue_tasks": my_open.filter(due_date__lt=today).count(),
        }
        if m.has_perm("clients.view") and not client_view:
            from apps.clients.models import Client

            stats["active_clients"] = Client.objects.filter(
                organization_id=m.organization_id, status=Client.Status.ACTIVE
            ).count()

        my_tasks = task_queryset(m).filter(assignee=request.user).filter(OPEN).order_by("due_date", "position")[:8]
        top_projects = (
            _task_counts(projects.exclude(status__in=[Project.Status.COMPLETED, Project.Status.CANCELLED]))
            .select_related("client", "lead")
            .order_by("due_date")[:6]
        )
        breakdown = {r["status"]: r["n"] for r in tasks.values("status").annotate(n=Count("id"))}
        upcoming_milestones = (
            Milestone.objects.filter(project__in=projects, status=Milestone.Status.OPEN, due_date__gte=today)
            .select_related("project")
            .order_by("due_date")[:6]
        )
        activity = ActivityLog.objects.filter(project__in=projects).select_related("actor", "task", "project")
        if client_view:
            activity = activity.filter(is_internal=False)

        data = {
            "role": m.role.key,
            "stats": stats,
            "my_tasks": s.TaskSerializer(my_tasks, many=True, context=ctx).data,
            "projects": s.ProjectSerializer(top_projects, many=True, context=ctx).data,
            "status_breakdown": [
                {"status": key, "label": label, "count": breakdown.get(key, 0)} for key, label in Task.Status.choices
            ],
            "upcoming_milestones": [
                {
                    "id": str(ms.id),
                    "title": ms.title,
                    "due_date": ms.due_date,
                    "project": {"id": str(ms.project_id), "name": ms.project.name, "color": ms.project.color},
                }
                for ms in upcoming_milestones
            ],
            "activity": s.ActivitySerializer(activity[:10], many=True).data,
            "completion_trend": completion_trend(tasks),
        }
        if not client_view and (m.has_perm("tasks.manage") or m.has_perm("projects.view_all")):
            rows = workload_rows(m.organization_id)
            data["workload"] = sorted(rows, key=lambda r: -r["open_tasks"])[:6]
        return Response(data)


class WorkloadView(APIView):
    """Skills, capacity and open work for each team member (not clients).
    Shows counts only, never task titles from projects the caller can't see."""

    permission_classes = [IsAuthenticated, HasOrgPermission]
    required_permission = "members.view"

    @extend_schema(responses=inline_serializer("WorkloadRow", {"membership_id": serializers.UUIDField()}, many=True))
    def get(self, request, org_pk=None):
        if access.is_client(request.membership):
            raise PermissionDenied("This page is for the team.")
        return Response(workload_rows(request.membership.organization_id))


class MemberProfileSerializer(serializers.Serializer):
    skills = serializers.ListField(child=serializers.CharField(max_length=40), max_length=25, required=False)
    weekly_capacity_hours = serializers.IntegerField(min_value=0, max_value=80, required=False)

    def validate_skills(self, value):
        seen, out = set(), []
        for raw in value:
            skill = raw.strip()
            if skill and skill.lower() not in seen:
                seen.add(skill.lower())
                out.append(skill)
        return out


class MemberProfileView(APIView):
    """Update a member's skills and weekly capacity. Managers can edit anyone;
    everyone can edit their own."""

    permission_classes = [IsAuthenticated, HasOrgPermission]

    @extend_schema(request=MemberProfileSerializer, responses=MemberProfileSerializer)
    def patch(self, request, org_pk=None, pk=None):
        target = get_object_or_404(OrganizationMembership, pk=pk, organization_id=request.membership.organization_id)
        if target.user_id != request.user.id and not request.membership.has_perm("members.manage"):
            raise PermissionDenied("You can only change your own skills.")
        ser = MemberProfileSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        for field, value in ser.validated_data.items():
            setattr(target, field, value)
        target.save()
        return Response({"skills": target.skills, "weekly_capacity_hours": target.weekly_capacity_hours})

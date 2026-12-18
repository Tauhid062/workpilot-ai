from rest_framework.permissions import BasePermission

from .tenancy import resolve_membership


class IsEmailVerified(BasePermission):
    message = "Confirm your email address first."

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.is_email_verified)


class IsSuperAdmin(BasePermission):
    message = "Platform administrators only."

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.is_superuser)


class HasOrgPermission(BasePermission):
    """Checks an RBAC permission codename in the active workspace.

    Views declare either `required_permission = "projects.view"` or a per-action
    map `permission_map = {"list": "members.view", "create": "members.invite"}`.
    The resolved membership is stored on `request.membership`.
    """

    message = "You don't have permission to do this in this workspace."

    def has_permission(self, request, view):
        if not (request.user and request.user.is_authenticated):
            return False
        kwarg = getattr(view, "org_url_kwarg", "org_pk")
        org_id = view.kwargs.get(kwarg) if hasattr(view, "kwargs") else None
        membership = resolve_membership(request, org_id)
        if membership is None:
            self.message = "Choose a workspace first (X-Organization-ID header)."
            return False
        request.membership = membership

        action = getattr(view, "action", None) or request.method.lower()
        codename = getattr(view, "permission_map", {}).get(action) or getattr(
            view, "required_permission", None
        )
        if codename is None:
            return True  # membership alone is enough
        return membership.has_perm(codename)

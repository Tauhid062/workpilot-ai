from django.contrib import admin

from .models import Invitation, Organization, OrganizationMembership, Permission, Role


@admin.register(Organization)
class OrganizationAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "kind", "plan", "created_at", "deleted_at")
    search_fields = ("name", "slug")
    list_filter = ("kind", "plan")

    def get_queryset(self, request):
        return Organization.all_objects.all()


@admin.register(OrganizationMembership)
class MembershipAdmin(admin.ModelAdmin):
    list_display = ("user", "organization", "role", "status", "created_at")
    list_filter = ("role", "status")
    search_fields = ("user__email", "organization__name")


@admin.register(Invitation)
class InvitationAdmin(admin.ModelAdmin):
    list_display = ("email", "organization", "role", "status", "expires_at")
    list_filter = ("status",)
    exclude = ("token_hash",)


@admin.register(Role)
class RoleAdmin(admin.ModelAdmin):
    list_display = ("name", "key", "is_system", "organization")
    filter_horizontal = ("permissions",)


admin.site.register(Permission)

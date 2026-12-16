from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .admin_views import AdminDataroomRoleViewSet, AdminPermissionAuditLogViewSet
from .report_views import AdminUserAccessReportView

router = DefaultRouter()
router.register(r'rbac/roles', AdminDataroomRoleViewSet, basename='admin-rbac-role')
router.register(r'rbac/audit-log', AdminPermissionAuditLogViewSet, basename='admin-rbac-audit')

urlpatterns = [
    path('', include(router.urls)),
    path('rbac/user-access-report/', AdminUserAccessReportView.as_view(), name='admin-rbac-user-access-report'),
]

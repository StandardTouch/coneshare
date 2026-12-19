from rest_framework.routers import DefaultRouter

from . import permission_views, views

router = DefaultRouter()
router.register(r'datarooms', views.DataroomViewSet)
router.register(r'dataroom-folders', views.DataroomFolderViewSet)
router.register(r'dataroom-documents', views.DataroomDocumentViewSet)
router.register(
    r'dataroom-permission-groups',
    permission_views.DataroomPermissionGroupViewSet,
    basename='dataroom-permission-group',
)

urlpatterns = router.urls

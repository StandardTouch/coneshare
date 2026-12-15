"""Scoped role assignments and Super Admin behavior."""
import pytest
from rest_framework import status
from rest_framework.test import APIClient

from core.models import User
from datarooms.models import Dataroom, DataroomCollaborator, DataroomDocument
from documents.models import Document, DocumentVersion
from permissions_rbac.catalogue import (
    LOCKED_SYSTEM_ROLE_SLUGS,
    PERM_FILE_RENAME,
    PERM_FILE_VIEW,
    PERM_UPLOAD_FILES,
    ROLE_SLUG_ADMIN,
    ROLE_SLUG_MEMBER,
    ROLE_SLUG_SUPER_ADMIN,
    SYSTEM_ROLE_SLUGS,
)
from permissions_rbac.models import DataroomRole, DataroomRolePermission, UserRoleAssignment
from permissions_rbac.seed import ensure_default_roles_for_organization
from permissions_rbac.services import (
    get_effective_grants_for_dataroom,
    has_perm,
    merge_role_grants_dicts,
    set_dataroom_role_assignments,
    set_org_wide_role_assignments,
    user_is_super_admin,
)
from tests.datarooms.rbac_test_helpers import assign_dataroom_roles, assign_org_wide_roles


def _document(name, user, organization):
    doc = Document.objects.create(
        name=name,
        created_by=user,
        organization=organization,
        status='ready',
        file_size=64,
    )
    DocumentVersion.objects.create(
        document=doc,
        version_number=1,
        is_primary=True,
        original_storage_key=f'test/{name}',
        file_size=64,
    )
    return doc


@pytest.fixture
def rbac_roles(organization):
    return ensure_default_roles_for_organization(organization)


@pytest.fixture
def viewer_role(organization):
    role = DataroomRole.objects.create(
        organization=organization,
        slug='viewer-custom',
        name='Viewer',
        is_system=False,
    )
    DataroomRolePermission.objects.bulk_create(
        [
            DataroomRolePermission(role=role, permission=PERM_FILE_VIEW, scope=''),
        ]
    )
    return role


@pytest.fixture
def uploader_role(organization):
    role = DataroomRole.objects.create(
        organization=organization,
        slug='uploader-custom',
        name='Uploader',
        is_system=False,
    )
    DataroomRolePermission.objects.bulk_create(
        [
            DataroomRolePermission(role=role, permission=PERM_UPLOAD_FILES, scope=''),
        ]
    )
    return role


@pytest.mark.django_db
class TestSystemRoles:
    def test_system_role_slugs(self, organization, rbac_roles):
        slugs = set(
            DataroomRole.objects.filter(organization=organization, is_system=True).values_list('slug', flat=True)
        )
        assert slugs == set(SYSTEM_ROLE_SLUGS)
        assert LOCKED_SYSTEM_ROLE_SLUGS == frozenset({ROLE_SLUG_SUPER_ADMIN})

    def test_super_admin_locked_permissions(self, organization, rbac_roles, admin_user):
        super_role = rbac_roles[ROLE_SLUG_SUPER_ADMIN]
        client = APIClient()
        client.force_authenticate(user=admin_user)
        resp = client.put(
            f'/api/v1/admin/rbac/roles/{super_role.id}/permissions/',
            {'grants': [{'permission': PERM_FILE_VIEW, 'scope': ''}]},
            format='json',
        )
        assert resp.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.django_db
class TestUnionLogic:
    def test_org_wide_plus_room_roles_union(
        self, user, organization, rbac_roles, viewer_role, uploader_role
    ):
        member = User.objects.create_user(
            username='m@test.com',
            email='m@test.com',
            password='password',
            organization=organization,
        )
        room = Dataroom.objects.create(name='Union Room', organization=organization, created_by=user)
        assign_org_wide_roles(member, viewer_role)
        assign_dataroom_roles(member, room, uploader_role)
        DataroomCollaborator.objects.create(dataroom=room, user=member, invited_by=user)

        grants = get_effective_grants_for_dataroom(member, room)
        assert PERM_FILE_VIEW in grants
        assert PERM_UPLOAD_FILES in grants
        assert PERM_FILE_RENAME not in grants

    def test_merge_any_beats_own(self, organization):
        r1 = DataroomRole.objects.create(organization=organization, slug='r1', name='R1', is_system=False)
        r2 = DataroomRole.objects.create(organization=organization, slug='r2', name='R2', is_system=False)
        DataroomRolePermission.objects.create(role=r1, permission=PERM_FILE_VIEW, scope='own')
        DataroomRolePermission.objects.create(role=r2, permission=PERM_FILE_VIEW, scope='')
        merged = merge_role_grants_dicts(
            (
                {PERM_FILE_VIEW: 'own'},
                {PERM_FILE_VIEW: 'any'},
            )
        )
        assert merged[PERM_FILE_VIEW] == 'any'


@pytest.mark.django_db
class TestSuperAdminAccess:
    def test_super_admin_sees_all_datarooms(self, admin_user, organization, user):
        Dataroom.objects.create(name='A', organization=organization, created_by=user)
        Dataroom.objects.create(name='B', organization=organization, created_by=user)
        from datarooms.views import get_dataroom_queryset_for_user

        qs = get_dataroom_queryset_for_user(admin_user)
        assert qs.count() == 2

    def test_admin_user_is_super_admin(self, admin_user):
        assert user_is_super_admin(admin_user)


@pytest.mark.django_db
class TestMigrationShape:
    def test_org_wide_assignment_from_organization_role(self, user, organization, rbac_roles):
        member_role = rbac_roles[ROLE_SLUG_MEMBER]
        member = User.objects.create_user(
            username='legacy@test.com',
            email='legacy@test.com',
            password='password',
            organization=organization,
            organization_role=member_role,
        )
        set_org_wide_role_assignments(member, [str(member_role.id)])
        assert UserRoleAssignment.objects.filter(user=member, dataroom__isnull=True).count() == 1


@pytest.mark.django_db
class TestAccessReport:
    def test_report_lists_user(self, admin_user, organization, user, rbac_roles):
        client = APIClient()
        client.force_authenticate(user=admin_user)
        resp = client.get('/api/v1/admin/rbac/user-access-report/')
        assert resp.status_code == status.HTTP_200_OK
        assert resp.data['count'] >= 1
        emails = {row['email'] for row in resp.data['results']}
        assert admin_user.email in emails

    def test_report_csv(self, admin_user):
        client = APIClient()
        client.force_authenticate(user=admin_user)
        resp = client.get('/api/v1/admin/rbac/user-access-report/?format=csv')
        assert resp.status_code == status.HTTP_200_OK
        assert 'text/csv' in resp['Content-Type']
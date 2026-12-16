import os
from unittest.mock import MagicMock, patch

import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from compile_po import BASE_LOCALE, make_mo
from core.models import Organization

User = get_user_model()

DEFAULT_TEST_PASSWORD = "StrongPassword123!"


@pytest.fixture(autouse=True, scope="session")
def ensure_mo_catalogs_compiled():
    """Ensure binary .mo catalogs exist and are compiled before running BDD tests."""
    if os.path.exists(BASE_LOCALE):
        for entry in os.listdir(BASE_LOCALE):
            po_path = os.path.join(BASE_LOCALE, entry, 'LC_MESSAGES', 'django.po')
            mo_path = os.path.join(BASE_LOCALE, entry, 'LC_MESSAGES', 'django.mo')
            if os.path.exists(po_path):
                make_mo(po_path, mo_path)



@pytest.fixture(autouse=True)
def mock_fileserver_client():
    """BDD upload/preview flows do not require a live Go core service."""
    mocks = {
        'generate_upload_url': MagicMock(return_value='http://mock.test/upload'),
        'generate_download_url': MagicMock(return_value='http://mock.test/download'),
        'generate_preview_url': MagicMock(return_value='http://mock.test/preview'),
        'get_file_info': MagicMock(return_value={'size': 1024, 'content_type': 'application/pdf'}),
        'delete_file': MagicMock(return_value=None),
    }
    with patch.multiple('documents.fileserver.fileserver_client', **mocks):
        with patch(
            'documents.services.fileserver_client.generate_download_url',
            return_value='http://mock.test/download',
        ):
            yield


@pytest.fixture(autouse=True)
def relax_password_validators(settings):
    """Use relaxed password validators during pytest runs to allow simple passwords in test assertions."""
    settings.AUTH_PASSWORD_VALIDATORS = [
        {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator', 'OPTIONS': {'min_length': 3}}
    ]


@pytest.fixture(scope="session")
def django_db_setup(django_db_setup, django_db_blocker):
    """
    This fixture is used to set up a "live" database with the post_migrate signal
    that creates the default organization. BDD tests run against this.
    """
    with django_db_blocker.unblock():
        # The default organization is created by a post_migrate signal.
        # This setup ensures it exists for the BDD tests.
        pass


@pytest.fixture
def organization(django_db_setup):
    """Provides the default organization."""
    return Organization.objects.first()


@pytest.fixture
def user(organization):
    """Primary BDD user with org-wide permissions for documents and system features."""
    from permissions_rbac.catalogue import ALL_SYSTEM_PERMISSIONS
    from permissions_rbac.models import DataroomRole, DataroomRolePermission
    from permissions_rbac.seed import ensure_default_roles_for_organization
    from permissions_rbac.services import set_org_wide_role_assignments

    user, created = User.objects.get_or_create(
        username='bdduser@example.com',
        defaults={
            'email': 'bdduser@example.com',
            'organization': organization,
            'role': 'member',
        },
    )
    if created:
        user.set_password('password123')
        user.save(update_fields=['password'])
    else:
        user.role = 'member'
        user.save(update_fields=['role'])
    ensure_default_roles_for_organization(organization)
    role, _ = DataroomRole.objects.get_or_create(
        organization=organization,
        slug='bdd-integration-member',
        defaults={'name': 'BDD Integration Member', 'is_system': False},
    )
    DataroomRolePermission.objects.filter(role=role).delete()
    DataroomRolePermission.objects.bulk_create(
        [
            DataroomRolePermission(role=role, permission=perm, scope='')
            for perm in ALL_SYSTEM_PERMISSIONS
        ]
    )
    set_org_wide_role_assignments(user, [str(role.id)])
    return user


@pytest.fixture
def api_client(user):
    """Provides an authenticated API client for the primary user."""
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def public_client():
    """Provides an unauthenticated API client for BDD tests."""
    return APIClient()

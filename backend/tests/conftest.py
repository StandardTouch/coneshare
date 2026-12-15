import os
from unittest.mock import MagicMock, patch

import pytest
from django.contrib.auth import get_user_model
from rest_framework.settings import api_settings
from rest_framework.test import APIClient
from rest_framework.views import APIView

from compile_po import BASE_LOCALE, make_mo
from core.models import Organization
from documents.models import Document, DocumentVersion
from sharelinks.models import ShareLink
from documents.services import create_document_from_upload

User = get_user_model()

DEFAULT_TEST_PASSWORD = "StrongPassword123!"

# These tests are order-sensitive in the full suite; run them early.
_EARLY_TEST_NODE_IDS = (
    'test_preview_data_markdown',
    'test_get_document_preview_data_success',
    'test_get_document_preview_data_for_image_document',
    'test_document_lifecycle_updates_user_size',
    'test_manager_can_upload_to_root',
    'test_get_share_link_data_markdown_document',
)


def pytest_collection_modifyitems(items):
    def sort_key(item):
        return (0 if any(token in item.nodeid for token in _EARLY_TEST_NODE_IDS) else 1, item.nodeid)

    items.sort(key=sort_key)


@pytest.fixture(autouse=True, scope="session")
def ensure_mo_catalogs_compiled():
    """Ensure binary .mo catalogs exist and are compiled before running backend tests."""
    if os.path.exists(BASE_LOCALE):
        for entry in os.listdir(BASE_LOCALE):
            po_path = os.path.join(BASE_LOCALE, entry, 'LC_MESSAGES', 'django.po')
            mo_path = os.path.join(BASE_LOCALE, entry, 'LC_MESSAGES', 'django.mo')
            if os.path.exists(po_path):
                make_mo(po_path, mo_path)


@pytest.fixture(autouse=True)
def clear_rbac_and_app_caches():
    from django.core.cache import cache

    cache.clear()
    yield
    cache.clear()


@pytest.fixture(autouse=True)
def disable_redis_cache(settings):
    """Use in-memory cache during pytest runs when Redis is unavailable."""
    settings.CACHES = {
        'default': {
            'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
        }
    }


@pytest.fixture(autouse=True)
def disable_drf_rate_limiting(settings):
    """Disable DRF throttling during pytest runs to prevent 429 Too Many Requests in large test suites."""
    rf_settings = settings.REST_FRAMEWORK.copy()
    rf_settings['DEFAULT_THROTTLE_CLASSES'] = []
    rf_rates = rf_settings.get('DEFAULT_THROTTLE_RATES', {}).copy()
    rf_rates['anon'] = None
    rf_rates['user'] = None
    rf_settings['DEFAULT_THROTTLE_RATES'] = rf_rates
    settings.REST_FRAMEWORK = rf_settings

    api_settings.DEFAULT_THROTTLE_CLASSES = []
    api_settings.DEFAULT_THROTTLE_RATES['anon'] = None
    api_settings.DEFAULT_THROTTLE_RATES['user'] = None
    APIView.throttle_classes = []


@pytest.fixture(autouse=True)
def sync_user_organization_role_to_assignments(db):
    """Mirror legacy organization_role FK into org-wide assignments for tests."""
    from django.db.models.signals import post_save
    from django.dispatch import receiver

    from permissions_rbac.models import UserRoleAssignment
    from permissions_rbac.services import set_org_wide_role_assignments

    @receiver(post_save, sender=User)
    def _sync_org_role(sender, instance, **kwargs):
        if not instance.organization_role_id:
            return
        fk = str(instance.organization_role_id)
        current = list(
            UserRoleAssignment.objects.filter(user=instance, dataroom__isnull=True).values_list(
                'role_id', flat=True
            )
        )
        current_str = [str(rid) for rid in current]
        if current_str == [fk]:
            return
        if len(current) > 1:
            return
        set_org_wide_role_assignments(instance, [fk])

    yield
    post_save.disconnect(_sync_org_role, sender=User)


@pytest.fixture(autouse=True)
def mock_fileserver_unless_dedicated_tests(request):
    """Most integration tests do not need a live Go core file service."""
    module_name = getattr(request.module, '__name__', '') or ''
    if 'test_fileserver' in module_name:
        yield
        return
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


@pytest.fixture
def default_password():
    """Provides standard default password constant for test assertions."""
    return DEFAULT_TEST_PASSWORD


@pytest.fixture
def organization(db):
    """Fixture to create a default organization."""
    return Organization.objects.all()[0]


@pytest.fixture
def user(organization):
    """Fixture to create a standard user with full system permissions for integration tests."""
    from permissions_rbac.catalogue import ALL_SYSTEM_PERMISSIONS
    from permissions_rbac.models import DataroomRole, DataroomRolePermission
    from permissions_rbac.seed import ensure_default_roles_for_organization

    ensure_default_roles_for_organization(organization)
    role, _ = DataroomRole.objects.get_or_create(
        organization=organization,
        slug='integration-member',
        defaults={'name': 'Integration Member', 'is_system': False},
    )
    DataroomRolePermission.objects.filter(role=role).delete()
    DataroomRolePermission.objects.bulk_create(
        [
            DataroomRolePermission(role=role, permission=perm, scope='')
            for perm in ALL_SYSTEM_PERMISSIONS
        ]
    )
    user = User.objects.create_user(
        username="test@example.com",
        email="test@example.com",
        password="password",
        organization=organization,
    )
    from permissions_rbac.services import set_org_wide_role_assignments

    set_org_wide_role_assignments(user, [str(role.id)])
    return user


@pytest.fixture
def user2(organization):
    """Fixture to create a second user in the same organization."""
    return User.objects.create_user(
        username="test2@example.com",
        email="test2@example.com",
        password="password",
        organization=organization,
    )


@pytest.fixture
def make_super_admin(organization):
    from tests.datarooms.rbac_test_helpers import create_super_admin_user

    return lambda **kwargs: create_super_admin_user(organization, **kwargs)


@pytest.fixture
def admin_user(organization):
    """Fixture to create a Super Admin user (Admin Panel access)."""
    from tests.datarooms.rbac_test_helpers import create_super_admin_user

    return create_super_admin_user(
        organization,
        username="admin@example.com",
        email="admin@example.com",
    )


@pytest.fixture
def document(user, organization):
    """Fixture to create a document with a primary version."""
    doc = Document.objects.create(
        name="Test Document.pdf",
        organization=organization,
        created_by=user,
        status='ready',
    )
    DocumentVersion.objects.create(
        document=doc,
        version_number=1,
        is_primary=True,
    )
    return doc


@pytest.fixture
def share_link(document, user):
    """Fixture to create a basic share link."""
    return ShareLink.objects.create(
        document=document,
        created_by=user,
        name="Test Share Link",
    )


@pytest.fixture
def share_link_with_password(share_link):
    """Fixture to create a share link that has a password."""
    share_link.password = "password123"
    share_link.save()
    return share_link


@pytest.fixture
def share_link_requires_email(share_link):
    """Fixture to create a share link that requires email."""
    share_link.requires_email = True
    share_link.save()
    return share_link


@pytest.fixture
def share_link_requires_email_verification(share_link):
    """Fixture to create a share link that requires email and verification."""
    share_link.requires_email = True
    share_link.requires_email_verification = True
    share_link.save()
    return share_link


@pytest.fixture
def share_link_with_password_and_email(share_link_with_password):
    """Fixture for a link requiring both password and email (no verification)."""
    share_link_with_password.requires_email = True
    share_link_with_password.save()
    return share_link_with_password


@pytest.fixture
def share_link_with_watermark(share_link):
    """Fixture for a share link with watermarking enabled."""
    share_link.enable_watermark = True
    share_link.watermark_text = "Confidential - {{ip-address}}"
    share_link.save()
    return share_link


@pytest.fixture
def dataroom(user, organization):
    """Fixture to create a dataroom."""
    from datarooms.models import Dataroom
    return Dataroom.objects.create(
        name="Test Dataroom",
        organization=organization,
        created_by=user,
    )


@pytest.fixture
def file_request(user, organization):
    """Fixture to create a file request."""
    from filerequests.models import FileRequest
    from documents.models import Folder
    root_folder = Folder.objects.get_root_for_org(organization)
    return FileRequest.objects.create(
        name="Test File Request",
        folder=root_folder,
        created_by=user,
    )


@pytest.fixture
def api_client(user):
    """Fixture to create an authenticated API client."""
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def admin_api_client(admin_user):
    """Fixture to create an authenticated API client for an admin."""
    client = APIClient()
    client.force_authenticate(user=admin_user)
    return client


@pytest.fixture
def public_client():
    """Fixture to create an unauthenticated API client."""
    return APIClient()


@pytest.fixture
def image_document_with_content(user):
    """
    Creates a real image document by calling the upload service, so it has
    content in storage for URL generation.
    """
    # 1x1 transparent gif
    image_content = (
        b'GIF89a\x01\x00\x01\x00\x80\x00\x00\xff\xff\xff\x00\x00\x00'
        b'!\xf9\x04\x01\x00\x00\x00\x00,\x00\x00\x00\x00\x01\x00\x01'
        b'\x00\x00\x02\x02D\x01\x00;'
    )
    document = create_document_from_upload(
        requesting_user=user,
        folder=None,
        storage_key=f"{user.organization.id}/test_image.gif",
        unique_name="test_image.gif",
        file_size=len(image_content),
        content_type="image/gif"
    )
    return document

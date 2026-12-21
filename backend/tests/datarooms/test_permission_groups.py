from unittest.mock import patch

import pytest
from django.test import override_settings
from rest_framework import status
from rest_framework.test import APIClient

from core.models import User
from datarooms.access import get_user_dataroom_permissions
from datarooms.models import (
    Dataroom,
    DataroomCollaborator,
    DataroomDocument,
    DataroomPermissionGroup,
    DataroomPermissionGroupItem,
)
from datarooms.permission_groups import ensure_default_permission_groups
from documents.models import Document, DocumentVersion
from sharelinks.models import ShareLink


pytestmark = pytest.mark.django_db


def _make_document(name, creator, organization, doc_type='pdf'):
    doc = Document.objects.create(
        name=name,
        created_by=creator,
        organization=organization,
        status='ready',
        file_size=512,
        type=doc_type,
        content_type='application/pdf' if doc_type == 'pdf' else 'text/plain',
    )
    DocumentVersion.objects.create(
        document=doc,
        version_number=1,
        is_primary=True,
        original_storage_key=f'org/{name}',
        file_size=512,
    )
    return doc


def _assign_group(dataroom, user, slug):
    groups = ensure_default_permission_groups(dataroom.organization)
    membership = DataroomCollaborator.objects.get(dataroom=dataroom, user=user)
    membership.permission_group = groups[slug]
    membership.save(update_fields=['permission_group', 'updated_at'])
    return groups[slug]


@pytest.fixture
def collab_user(organization):
    return User.objects.create_user(
        username='perm_collab@test.com',
        email='perm_collab@test.com',
        password='password123',
        organization=organization,
    )


@pytest.fixture
def shared_dataroom(user, collab_user, organization):
    room = Dataroom.objects.create(
        name='Permission Room',
        organization=organization,
        created_by=user,
        storage_version=2,
    )
    DataroomCollaborator.objects.create(dataroom=room, user=collab_user, invited_by=user)
    return room


class TestPermissionGroupApi:
    def test_admin_can_list_and_update_groups(self, admin_api_client, organization):
        response = admin_api_client.get('/api/v1/dataroom-permission-groups/')
        assert response.status_code == status.HTTP_200_OK
        names = {item['name'] for item in response.data}
        assert {'Viewer', 'Editor', 'Manager'} <= names

        viewer = next(item for item in response.data if item['slug'] == 'viewer')
        patch = admin_api_client.patch(
            f"/api/v1/dataroom-permission-groups/{viewer['id']}/",
            {'description': 'Updated viewer'},
            format='json',
        )
        assert patch.status_code == status.HTTP_200_OK
        assert patch.data['description'] == 'Updated viewer'

    def test_member_cannot_create_group(self, api_client):
        response = api_client.post(
            '/api/v1/dataroom-permission-groups/',
            {'name': 'Custom', 'permissions': {'documents_tab': True}},
            format='json',
        )
        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_system_group_cannot_be_deleted(self, admin_api_client):
        listing = admin_api_client.get('/api/v1/dataroom-permission-groups/')
        viewer = next(item for item in listing.data if item['slug'] == 'viewer')
        response = admin_api_client.delete(f"/api/v1/dataroom-permission-groups/{viewer['id']}/")
        assert response.status_code == status.HTTP_403_FORBIDDEN


class TestCollaboratorGroupEnforcement:
    def test_detail_includes_viewer_permissions(self, shared_dataroom, collab_user):
        client = APIClient()
        client.force_authenticate(user=collab_user)
        response = client.get(f'/api/v1/datarooms/{shared_dataroom.id}/')
        assert response.status_code == status.HTTP_200_OK
        permissions = response.data['current_user_permissions']
        assert permissions['documents_tab'] is True
        assert permissions['upload'] is False
        assert permissions['print'] is False
        assert permissions['download'] is False
        assert permissions['rename'] == 'off'

    def test_editor_and_manager_can_print(self, shared_dataroom, collab_user):
        client = APIClient()
        client.force_authenticate(user=collab_user)

        _assign_group(shared_dataroom, collab_user, 'editor')
        editor_response = client.get(f'/api/v1/datarooms/{shared_dataroom.id}/')
        assert editor_response.status_code == status.HTTP_200_OK
        assert editor_response.data['current_user_permissions']['print'] is True
        assert editor_response.data['current_user_permissions']['download'] is True

        _assign_group(shared_dataroom, collab_user, 'manager')
        manager_response = client.get(f'/api/v1/datarooms/{shared_dataroom.id}/')
        assert manager_response.status_code == status.HTTP_200_OK
        assert manager_response.data['current_user_permissions']['print'] is True
        assert manager_response.data['current_user_permissions']['download'] is True

    def test_missing_print_key_is_backfilled_without_changing_existing_values(self, organization):
        groups = ensure_default_permission_groups(organization)
        viewer = groups['viewer']
        editor = groups['editor']
        viewer.items.filter(permission_key='print').delete()
        editor.items.filter(permission_key='print').delete()
        upload_item = editor.items.get(permission_key='upload')
        upload_item.enabled = False
        upload_item.save(update_fields=['enabled', 'updated_at'])

        ensure_default_permission_groups(organization)

        assert viewer.items.get(permission_key='print').enabled is False
        assert editor.items.get(permission_key='print').enabled is True
        assert editor.items.get(permission_key='upload').enabled is False

    def test_missing_download_key_is_backfilled_without_changing_existing_values(self, organization):
        groups = ensure_default_permission_groups(organization)
        viewer = groups['viewer']
        editor = groups['editor']
        viewer.items.filter(permission_key='download').delete()
        editor.items.filter(permission_key='download').delete()
        upload_item = editor.items.get(permission_key='upload')
        upload_item.enabled = False
        upload_item.save(update_fields=['enabled', 'updated_at'])

        ensure_default_permission_groups(organization)

        assert viewer.items.get(permission_key='download').enabled is False
        assert editor.items.get(permission_key='download').enabled is True
        assert editor.items.get(permission_key='upload').enabled is False

    def test_custom_group_missing_print_defaults_off(self, shared_dataroom, collab_user, organization):
        custom = DataroomPermissionGroup.objects.create(
            organization=organization,
            name='Custom Print Off',
            slug='custom-print-off',
            is_system=False,
        )
        DataroomPermissionGroupItem.objects.create(
            group=custom,
            permission_key='documents_tab',
            enabled=True,
        )
        membership = DataroomCollaborator.objects.get(dataroom=shared_dataroom, user=collab_user)
        membership.permission_group = custom
        membership.save(update_fields=['permission_group', 'updated_at'])

        permissions = get_user_dataroom_permissions(collab_user, shared_dataroom)
        assert permissions['print'] is False
        assert custom.items.get(permission_key='print').enabled is False

    def test_custom_group_missing_download_defaults_off(self, shared_dataroom, collab_user, organization):
        custom = DataroomPermissionGroup.objects.create(
            organization=organization,
            name='Custom Download Off',
            slug='custom-download-off',
            is_system=False,
        )
        DataroomPermissionGroupItem.objects.create(
            group=custom,
            permission_key='documents_tab',
            enabled=True,
        )
        membership = DataroomCollaborator.objects.get(dataroom=shared_dataroom, user=collab_user)
        membership.permission_group = custom
        membership.save(update_fields=['permission_group', 'updated_at'])

        permissions = get_user_dataroom_permissions(collab_user, shared_dataroom)
        assert permissions['download'] is False
        assert custom.items.get(permission_key='download').enabled is False

    def test_add_collaborator_assigns_selected_group(self, api_client, dataroom, organization):
        groups = ensure_default_permission_groups(organization)
        target = User.objects.create_user(
            username='editor_user@test.com',
            email='editor_user@test.com',
            password='password123',
            organization=organization,
        )
        response = api_client.post(
            f'/api/v1/datarooms/{dataroom.id}/collaborators/',
            {'user_ids': [str(target.id)], 'permission_group_id': str(groups['editor'].id)},
            format='json',
        )
        assert response.status_code == status.HTTP_201_CREATED
        membership = DataroomCollaborator.objects.get(dataroom=dataroom, user=target)
        assert membership.permission_group_id == groups['editor'].id

    def test_editor_can_rename_own_document_but_not_owner_document(
        self, shared_dataroom, user, collab_user, organization
    ):
        _assign_group(shared_dataroom, collab_user, 'editor')
        own_doc = _make_document('own.pdf', collab_user, organization)
        own_dd = DataroomDocument.objects.create(
            dataroom=shared_dataroom, document=own_doc, name=own_doc.name, is_direct_upload=True
        )
        owner_doc = _make_document('owner.pdf', user, organization)
        owner_dd = DataroomDocument.objects.create(
            dataroom=shared_dataroom, document=owner_doc, name=owner_doc.name
        )
        client = APIClient()
        client.force_authenticate(user=collab_user)

        own_response = client.patch(
            f'/api/v1/dataroom-documents/{own_dd.id}/',
            {'name': 'Own Renamed.pdf'},
            format='json',
        )
        assert own_response.status_code == status.HTTP_200_OK

        owner_response = client.patch(
            f'/api/v1/dataroom-documents/{owner_dd.id}/',
            {'name': 'Owner Renamed.pdf'},
            format='json',
        )
        assert owner_response.status_code == status.HTTP_403_FORBIDDEN

    def test_manager_can_rename_owner_document(self, shared_dataroom, user, collab_user, organization):
        _assign_group(shared_dataroom, collab_user, 'manager')
        owner_doc = _make_document('manager_owner.pdf', user, organization)
        owner_dd = DataroomDocument.objects.create(
            dataroom=shared_dataroom, document=owner_doc, name=owner_doc.name
        )
        client = APIClient()
        client.force_authenticate(user=collab_user)
        response = client.patch(
            f'/api/v1/dataroom-documents/{owner_dd.id}/',
            {'name': 'Manager Renamed.pdf'},
            format='json',
        )
        assert response.status_code == status.HTTP_200_OK

    def test_viewer_cannot_create_share_link(self, shared_dataroom, collab_user):
        client = APIClient()
        client.force_authenticate(user=collab_user)
        response = client.post(
            '/api/v1/share-links/',
            {'dataroom': str(shared_dataroom.id), 'name': 'Viewer Link'},
            format='json',
        )
        assert response.status_code in (status.HTTP_400_BAD_REQUEST, status.HTTP_403_FORBIDDEN)

    def test_manager_can_create_share_link(self, shared_dataroom, collab_user):
        _assign_group(shared_dataroom, collab_user, 'manager')
        client = APIClient()
        client.force_authenticate(user=collab_user)
        response = client.post(
            '/api/v1/share-links/',
            {'dataroom': str(shared_dataroom.id), 'name': 'Manager Link'},
            format='json',
        )
        assert response.status_code == status.HTTP_201_CREATED
        assert ShareLink.objects.filter(dataroom=shared_dataroom, name='Manager Link').exists()

    def test_viewer_cannot_leave_when_permission_off(self, shared_dataroom, collab_user, organization):
        groups = ensure_default_permission_groups(organization)
        viewer = groups['viewer']
        item = viewer.items.get(permission_key='leave_dataroom')
        item.enabled = False
        item.save(update_fields=['enabled', 'updated_at'])
        membership = DataroomCollaborator.objects.get(dataroom=shared_dataroom, user=collab_user)
        membership.permission_group = viewer
        membership.save(update_fields=['permission_group', 'updated_at'])

        client = APIClient()
        client.force_authenticate(user=collab_user)
        response = client.delete(f'/api/v1/datarooms/{shared_dataroom.id}/collaborators/{collab_user.id}/')
        assert response.status_code == status.HTTP_403_FORBIDDEN

        listing = client.get('/api/v1/datarooms/')
        assert listing.status_code == status.HTTP_200_OK
        room = next(item for item in listing.data if item['id'] == str(shared_dataroom.id))
        assert room['current_user_permissions']['leave_dataroom'] is False

    def test_admin_cannot_transfer_from_user_workspace(self, shared_dataroom, admin_user, collab_user):
        client = APIClient()
        client.force_authenticate(user=admin_user)
        response = client.post(
            f'/api/v1/datarooms/{shared_dataroom.id}/transfer-ownership/',
            {'new_owner_id': str(collab_user.id)},
            format='json',
        )
        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_editor_can_request_signature_on_own_uploaded_pdf(
        self, shared_dataroom, collab_user, organization, monkeypatch
    ):
        monkeypatch.setattr('esign.views.get_dynamic_setting', lambda key: True if key == 'ESIGN_ENABLED' else None)
        _assign_group(shared_dataroom, collab_user, 'editor')
        own_doc = _make_document('sign_own.pdf', collab_user, organization)
        DataroomDocument.objects.create(
            dataroom=shared_dataroom, document=own_doc, name=own_doc.name, is_direct_upload=True
        )
        signer = User.objects.create_user(
            username='signer_perm@test.com',
            email='signer_perm@test.com',
            password='password123',
            organization=organization,
        )
        client = APIClient()
        client.force_authenticate(user=collab_user)
        response = client.post(
            '/api/v1/esign/requests/',
            {
                'document_id': str(own_doc.id),
                'title': 'Please sign',
                'signers': [{'user_id': str(signer.id), 'signing_order': 1}],
            },
            format='json',
        )
        assert response.status_code == status.HTTP_201_CREATED

    def test_editor_cannot_request_signature_on_library_file(
        self, shared_dataroom, collab_user, organization, monkeypatch
    ):
        monkeypatch.setattr('esign.views.get_dynamic_setting', lambda key: True if key == 'ESIGN_ENABLED' else None)
        _assign_group(shared_dataroom, collab_user, 'editor')
        library_doc = _make_document('library.pdf', collab_user, organization)
        DataroomDocument.objects.create(
            dataroom=shared_dataroom, document=library_doc, name=library_doc.name, is_direct_upload=False
        )
        signer = User.objects.create_user(
            username='signer_lib@test.com',
            email='signer_lib@test.com',
            password='password123',
            organization=organization,
        )
        client = APIClient()
        client.force_authenticate(user=collab_user)
        response = client.post(
            '/api/v1/esign/requests/',
            {
                'document_id': str(library_doc.id),
                'title': 'Please sign',
                'signers': [{'user_id': str(signer.id), 'signing_order': 1}],
            },
            format='json',
        )
        assert response.status_code == status.HTTP_403_FORBIDDEN


class TestDataroomPreviewPrint:
    def _preview_pdf(self, owner, organization, name='print-check.pdf'):
        doc = _make_document(name, owner, organization)
        version = doc.versions.get(is_primary=True)
        version.type = 'pdf'
        version.render_status = 'ready'
        version.save(update_fields=['type', 'render_status', 'updated_at'])
        return doc

    @override_settings(PDF_PREVIEW_ENGINE='pdfjs')
    @patch('documents.fileserver.fileserver_client.generate_download_url', return_value='https://mock.fileserver/download.pdf')
    @patch('documents.views.fileserver_client.generate_preview_url', return_value='https://mock.fileserver/client_pdf.pdf')
    def test_viewer_preview_withholds_raw_pdf(
        self, mock_preview_url, _mock_download_url, shared_dataroom, user, collab_user, organization
    ):
        doc = self._preview_pdf(user, organization)
        DataroomDocument.objects.create(dataroom=shared_dataroom, document=doc, name=doc.name)
        client = APIClient()
        client.force_authenticate(user=collab_user)

        response = client.get(
            f'/api/v1/documents/{doc.id}/preview-data/',
            {'dataroom_id': str(shared_dataroom.id)},
        )

        assert response.status_code == status.HTTP_200_OK
        assert response.data['allow_print'] is False
        assert response.data['allow_download'] is False
        assert response.data['preview_mode'] == 'server_pages'
        assert response.data['pdf_preview_url'] is None
        assert response.data['download_url'] is None
        mock_preview_url.assert_not_called()

    @override_settings(PDF_PREVIEW_ENGINE='pdfjs')
    @patch('documents.fileserver.fileserver_client.generate_download_url', return_value='https://mock.fileserver/download.pdf')
    @patch('documents.views.fileserver_client.generate_preview_url', return_value='https://mock.fileserver/client_pdf.pdf')
    def test_editor_preview_allows_print(
        self, mock_preview_url, _mock_download_url, shared_dataroom, user, collab_user, organization
    ):
        _assign_group(shared_dataroom, collab_user, 'editor')
        doc = self._preview_pdf(user, organization, name='editor-print.pdf')
        DataroomDocument.objects.create(dataroom=shared_dataroom, document=doc, name=doc.name)
        client = APIClient()
        client.force_authenticate(user=collab_user)

        response = client.get(
            f'/api/v1/documents/{doc.id}/preview-data/',
            {'dataroom_id': str(shared_dataroom.id)},
        )

        assert response.status_code == status.HTTP_200_OK
        assert response.data['allow_print'] is True
        assert response.data['allow_download'] is True
        assert response.data['preview_mode'] == 'client_pdf'
        assert response.data['pdf_preview_url'] == 'https://mock.fileserver/client_pdf.pdf'
        assert response.data['download_url']
        mock_preview_url.assert_called()

    @patch('documents.views.fileserver_client.generate_download_url', return_value='https://mock.fileserver/download.pdf')
    def test_viewer_cannot_download_dataroom_document(
        self, mock_download_url, shared_dataroom, user, collab_user, organization
    ):
        doc = self._preview_pdf(user, organization, name='viewer-download.pdf')
        DataroomDocument.objects.create(dataroom=shared_dataroom, document=doc, name=doc.name)
        client = APIClient()
        client.force_authenticate(user=collab_user)

        response = client.get(
            f'/api/v1/documents/{doc.id}/download/',
            {'dataroom_id': str(shared_dataroom.id)},
        )

        assert response.status_code == status.HTTP_403_FORBIDDEN
        mock_download_url.assert_not_called()

    @patch('documents.views.fileserver_client.generate_download_url', return_value='https://mock.fileserver/download.pdf')
    def test_editor_can_download_dataroom_document(
        self, mock_download_url, shared_dataroom, user, collab_user, organization
    ):
        _assign_group(shared_dataroom, collab_user, 'editor')
        doc = self._preview_pdf(user, organization, name='editor-download.pdf')
        DataroomDocument.objects.create(dataroom=shared_dataroom, document=doc, name=doc.name)
        client = APIClient()
        client.force_authenticate(user=collab_user)

        response = client.get(
            f'/api/v1/documents/{doc.id}/download/',
            {'dataroom_id': str(shared_dataroom.id)},
        )

        assert response.status_code == status.HTTP_200_OK
        assert response.data['download_url'] == 'https://mock.fileserver/download.pdf'
        mock_download_url.assert_called()

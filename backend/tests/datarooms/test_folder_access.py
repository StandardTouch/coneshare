import pytest
from rest_framework import status
from rest_framework.test import APIClient

from core.models import User
from datarooms.models import Dataroom, DataroomCollaborator, DataroomDocument, DataroomFolder
from datarooms.permission_groups import ensure_default_permission_groups
from documents.models import Document, DocumentVersion


pytestmark = pytest.mark.django_db


def _client(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def _make_document(name, creator, organization):
    doc = Document.objects.create(
        name=name,
        created_by=creator,
        organization=organization,
        status='ready',
        file_size=512,
        type='pdf',
        content_type='application/pdf',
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


@pytest.fixture
def collab_a(organization):
    return User.objects.create_user(
        username='folder_a@test.com',
        email='folder_a@test.com',
        password='password123',
        organization=organization,
    )


@pytest.fixture
def collab_b(organization):
    return User.objects.create_user(
        username='folder_b@test.com',
        email='folder_b@test.com',
        password='password123',
        organization=organization,
    )


@pytest.fixture
def shared_room(user, collab_a, collab_b, organization):
    room = Dataroom.objects.create(
        name='Folder Access Room',
        organization=organization,
        created_by=user,
        storage_version=2,
    )
    DataroomCollaborator.objects.create(dataroom=room, user=collab_a, invited_by=user)
    DataroomCollaborator.objects.create(dataroom=room, user=collab_b, invited_by=user)
    _assign_group(room, collab_a, 'editor')
    _assign_group(room, collab_b, 'editor')
    return room


@pytest.fixture
def finance_tree(shared_room, user):
    finance = DataroomFolder.objects.create(
        dataroom=shared_room, name='Finance', created_by=user
    )
    payroll = DataroomFolder.objects.create(
        dataroom=shared_room, name='Payroll', parent=finance, created_by=user
    )
    root_doc = DataroomDocument.objects.create(
        dataroom=shared_room,
        document=_make_document('root.pdf', user, shared_room.organization),
        name='root.pdf',
        is_direct_upload=True,
    )
    finance_doc = DataroomDocument.objects.create(
        dataroom=shared_room,
        document=_make_document('budget.pdf', user, shared_room.organization),
        folder=finance,
        name='budget.pdf',
        is_direct_upload=True,
    )
    payroll_doc = DataroomDocument.objects.create(
        dataroom=shared_room,
        document=_make_document('salary.pdf', user, shared_room.organization),
        folder=payroll,
        name='salary.pdf',
        is_direct_upload=True,
    )
    return {
        'finance': finance,
        'payroll': payroll,
        'root_doc': root_doc,
        'finance_doc': finance_doc,
        'payroll_doc': payroll_doc,
    }


def _item_names(items):
    return {item['name'] for item in items}


class TestFolderAccessApi:
    def test_owner_can_limit_folder_to_selected_collaborators(
        self, api_client, shared_room, finance_tree, collab_a
    ):
        folder = finance_tree['finance']
        response = api_client.put(
            f'/api/v1/dataroom-folders/{folder.id}/access/',
            {'mode': 'selected', 'user_ids': [str(collab_a.id)]},
            format='json',
        )
        assert response.status_code == status.HTTP_200_OK
        assert response.data['mode'] == 'selected'
        assert {str(item['id']) for item in response.data['collaborators']} == {str(collab_a.id)}

        get_response = api_client.get(f'/api/v1/dataroom-folders/{folder.id}/access/')
        assert get_response.status_code == status.HTTP_200_OK
        assert get_response.data['mode'] == 'selected'

    def test_collaborator_cannot_change_folder_access(
        self, shared_room, finance_tree, collab_a
    ):
        response = _client(collab_a).put(
            f'/api/v1/dataroom-folders/{finance_tree["finance"].id}/access/',
            {'mode': 'selected', 'user_ids': [str(collab_a.id)]},
            format='json',
        )
        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_unlimited_folder_visible_to_every_collaborator(
        self, shared_room, finance_tree, collab_a
    ):
        response = _client(collab_a).get(f'/api/v1/datarooms/{shared_room.id}/')
        assert response.status_code == status.HTTP_200_OK
        names = _item_names(response.data['items'])
        assert 'Finance' in names
        assert 'root.pdf' in names

    def test_limited_folder_hidden_from_unlisted_collaborator(
        self, api_client, shared_room, finance_tree, collab_a, collab_b
    ):
        api_client.put(
            f'/api/v1/dataroom-folders/{finance_tree["finance"].id}/access/',
            {'mode': 'selected', 'user_ids': [str(collab_a.id)]},
            format='json',
        )

        allowed = _client(collab_a).get(f'/api/v1/datarooms/{shared_room.id}/')
        blocked = _client(collab_b).get(f'/api/v1/datarooms/{shared_room.id}/')
        assert 'Finance' in _item_names(allowed.data['items'])
        assert 'Finance' not in _item_names(blocked.data['items'])
        assert 'root.pdf' in _item_names(blocked.data['items'])

    def test_child_folder_and_files_follow_limited_parent(
        self, api_client, shared_room, finance_tree, collab_b
    ):
        api_client.put(
            f'/api/v1/dataroom-folders/{finance_tree["finance"].id}/access/',
            {'mode': 'selected', 'user_ids': []},
            format='json',
        )
        client = _client(collab_b)
        folder_response = client.get(f'/api/v1/dataroom-folders/{finance_tree["finance"].id}/')
        child_response = client.get(f'/api/v1/dataroom-folders/{finance_tree["payroll"].id}/')
        search = client.get(f'/api/v1/datarooms/{shared_room.id}/search/', {'q': 'salary'})
        assert folder_response.status_code == status.HTTP_404_NOT_FOUND
        assert child_response.status_code == status.HTTP_404_NOT_FOUND
        assert search.status_code == status.HTTP_200_OK
        assert search.data['items'] == []

    def test_owner_and_admin_still_see_limited_folder(
        self, api_client, admin_api_client, shared_room, finance_tree
    ):
        api_client.put(
            f'/api/v1/dataroom-folders/{finance_tree["finance"].id}/access/',
            {'mode': 'selected', 'user_ids': []},
            format='json',
        )
        owner = api_client.get(f'/api/v1/datarooms/{shared_room.id}/')
        admin = admin_api_client.get(f'/api/v1/datarooms/{shared_room.id}/')
        assert 'Finance' in _item_names(owner.data['items'])
        assert 'Finance' in _item_names(admin.data['items'])

    def test_direct_document_open_hides_file_in_limited_folder(
        self, api_client, shared_room, finance_tree, collab_b
    ):
        api_client.put(
            f'/api/v1/dataroom-folders/{finance_tree["finance"].id}/access/',
            {'mode': 'selected', 'user_ids': []},
            format='json',
        )
        document_id = finance_tree['finance_doc'].document_id
        response = _client(collab_b).get(f'/api/v1/documents/{document_id}/')
        assert response.status_code in (status.HTTP_403_FORBIDDEN, status.HTTP_404_NOT_FOUND)

    def test_viewer_who_can_see_folder_still_cannot_add_content(
        self, api_client, shared_room, finance_tree, collab_a, user
    ):
        _assign_group(shared_room, collab_a, 'viewer')
        api_client.put(
            f'/api/v1/dataroom-folders/{finance_tree["finance"].id}/access/',
            {'mode': 'selected', 'user_ids': [str(collab_a.id)]},
            format='json',
        )
        library_doc = _make_document('viewer-add.pdf', collab_a, shared_room.organization)
        response = _client(collab_a).post(
            f'/api/v1/datarooms/{shared_room.id}/add-content/',
            {
                'document_ids': [str(library_doc.id)],
                'folder_ids': [],
                'destination_folder_id': str(finance_tree['finance'].id),
            },
            format='json',
        )
        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_editor_cannot_add_content_to_hidden_folder(
        self, api_client, shared_room, finance_tree, collab_b
    ):
        api_client.put(
            f'/api/v1/dataroom-folders/{finance_tree["finance"].id}/access/',
            {'mode': 'selected', 'user_ids': []},
            format='json',
        )
        library_doc = _make_document('editor-add.pdf', collab_b, shared_room.organization)
        response = _client(collab_b).post(
            f'/api/v1/datarooms/{shared_room.id}/add-content/',
            {
                'document_ids': [str(library_doc.id)],
                'folder_ids': [],
                'destination_folder_id': str(finance_tree['finance'].id),
            },
            format='json',
        )
        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_folder_list_hides_limited_folder(
        self, api_client, shared_room, finance_tree, collab_b
    ):
        api_client.put(
            f'/api/v1/dataroom-folders/{finance_tree["finance"].id}/access/',
            {'mode': 'selected', 'user_ids': []},
            format='json',
        )
        response = _client(collab_b).get(
            f'/api/v1/dataroom-folders/?dataroom_id={shared_room.id}'
        )
        assert response.status_code == status.HTTP_200_OK
        names = {item['name'] for item in response.data}
        assert 'Finance' not in names
        assert 'Payroll' not in names

    def test_preview_and_download_hide_file_in_limited_folder(
        self, api_client, shared_room, finance_tree, collab_b
    ):
        api_client.put(
            f'/api/v1/dataroom-folders/{finance_tree["finance"].id}/access/',
            {'mode': 'selected', 'user_ids': []},
            format='json',
        )
        document_id = finance_tree['finance_doc'].document_id
        client = _client(collab_b)
        preview = client.get(f'/api/v1/documents/{document_id}/preview-data/')
        download = client.get(f'/api/v1/documents/{document_id}/download/')
        assert preview.status_code == status.HTTP_404_NOT_FOUND
        assert download.status_code == status.HTTP_404_NOT_FOUND

    def test_child_folder_cannot_include_user_blocked_from_parent(
        self, api_client, shared_room, finance_tree, collab_a, collab_b
    ):
        api_client.put(
            f'/api/v1/dataroom-folders/{finance_tree["finance"].id}/access/',
            {'mode': 'selected', 'user_ids': [str(collab_a.id)]},
            format='json',
        )
        response = api_client.put(
            f'/api/v1/dataroom-folders/{finance_tree["payroll"].id}/access/',
            {'mode': 'selected', 'user_ids': [str(collab_b.id)]},
            format='json',
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST

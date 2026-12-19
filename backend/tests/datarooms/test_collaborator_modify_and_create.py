from unittest.mock import patch

import pytest
from rest_framework import status
from rest_framework.test import APIClient

from core.models import User
from datarooms.dataroom_create_policy import DATAROOM_CREATE_DENIED_DETAIL
from datarooms.models import Dataroom, DataroomCollaborator, DataroomDocument, DataroomFolder
from documents.models import Document, DocumentVersion
from sharelinks.models import ShareLink, ShareLinkDataroomSetting


@pytest.fixture
def collab_user(db, organization):
    return User.objects.create_user(
        username="collab_mod@test.com",
        email="collab_mod@test.com",
        password="password123",
        organization=organization,
    )


@pytest.fixture
def member_user(db, organization):
    return User.objects.create_user(
        username="member_mod@test.com",
        email="member_mod@test.com",
        password="password123",
        organization=organization,
    )


@pytest.fixture
def shared_dataroom(user, collab_user, organization):
    room = Dataroom.objects.create(
        name="Modify Policy Room",
        organization=organization,
        created_by=user,
    )
    DataroomCollaborator.objects.create(dataroom=room, user=collab_user, invited_by=user)
    return room


def _make_document(name, creator, organization):
    doc = Document.objects.create(
        name=name,
        created_by=creator,
        organization=organization,
        status="ready",
        file_size=512,
    )
    DocumentVersion.objects.create(
        document=doc,
        version_number=1,
        is_primary=True,
        original_storage_key=f"org/{name}.pdf",
        file_size=512,
    )
    return doc


@pytest.mark.django_db
class TestCollaboratorModifyPermissions:
    def test_viewer_collaborator_cannot_rename_owner_document(
        self, shared_dataroom, user, collab_user, organization
    ):
        owner_doc = _make_document("owner_rename.pdf", user, organization)
        dd = DataroomDocument.objects.create(
            dataroom=shared_dataroom, document=owner_doc, name=owner_doc.name
        )
        client = APIClient()
        client.force_authenticate(user=collab_user)
        response = client.patch(
            f'/api/v1/dataroom-documents/{dd.id}/',
            {'name': 'Renamed.pdf'},
            format='json',
        )
        assert response.status_code == status.HTTP_403_FORBIDDEN
        dd.refresh_from_db()
        assert dd.name == owner_doc.name

    def test_viewer_collaborator_cannot_move_owner_document(
        self, shared_dataroom, user, collab_user, organization
    ):
        owner_doc = _make_document("move_me.pdf", user, organization)
        dd = DataroomDocument.objects.create(
            dataroom=shared_dataroom, document=owner_doc, name=owner_doc.name
        )
        dest = DataroomFolder.objects.create(
            dataroom=shared_dataroom, name="Dest", created_by=collab_user
        )
        client = APIClient()
        client.force_authenticate(user=collab_user)
        url = f'/api/v1/datarooms/{shared_dataroom.id}/move-content/'
        response = client.post(
            url,
            {
                'dataroom_document_ids': [str(dd.id)],
                'destination_folder_id': str(dest.id),
            },
            format='json',
        )
        assert response.status_code == status.HTTP_403_FORBIDDEN
        dd.refresh_from_db()
        assert dd.folder_id is None

    def test_viewer_collaborator_cannot_star_owner_document(
        self, shared_dataroom, user, collab_user, organization
    ):
        owner_doc = _make_document("star_owner.pdf", user, organization)
        dd = DataroomDocument.objects.create(
            dataroom=shared_dataroom, document=owner_doc, name=owner_doc.name, is_starred=False
        )
        client = APIClient()
        client.force_authenticate(user=collab_user)
        response = client.patch(
            f'/api/v1/dataroom-documents/{dd.id}/',
            {'is_starred': True},
            format='json',
        )
        assert response.status_code == status.HTTP_403_FORBIDDEN
        dd.refresh_from_db()
        assert dd.is_starred is False

    def test_collaborator_cannot_update_share_link_item_settings(
        self, shared_dataroom, user, collab_user, organization
    ):
        owner_doc = _make_document("settings_owner.pdf", user, organization)
        dd = DataroomDocument.objects.create(
            dataroom=shared_dataroom, document=owner_doc, name=owner_doc.name
        )
        link = ShareLink.objects.create(
            dataroom=shared_dataroom,
            created_by=user,
            name="Owner Link",
        )
        setting = ShareLinkDataroomSetting.objects.get(
            share_link=link, dataroom_document=dd
        )
        client = APIClient()
        client.force_authenticate(user=collab_user)
        response = client.patch(
            f'/api/v1/share-links/{link.id}/dataroom-settings/',
            [{'id': str(setting.id), 'is_visible': False}],
            format='json',
        )
        assert response.status_code == status.HTTP_403_FORBIDDEN
        setting.refresh_from_db()
        assert setting.is_visible is True


@pytest.mark.django_db
class TestDataroomCreateAccess:
    def test_member_cannot_create_dataroom_by_default(self, member_user):
        client = APIClient()
        client.force_authenticate(user=member_user)
        response = client.post('/api/v1/datarooms/', {'name': 'Member Room'}, format='json')
        assert response.status_code == status.HTTP_403_FORBIDDEN
        assert DATAROOM_CREATE_DENIED_DETAIL in response.data['detail']

    def test_admin_can_create_dataroom_by_default(self, admin_user):
        client = APIClient()
        client.force_authenticate(user=admin_user)
        response = client.post('/api/v1/datarooms/', {'name': 'Admin Room'}, format='json')
        assert response.status_code == status.HTTP_201_CREATED

    @patch('datarooms.dataroom_create_policy.get_dynamic_setting', return_value=False)
    def test_member_can_create_dataroom_when_admin_only_is_off(self, _mock, member_user):
        client = APIClient()
        client.force_authenticate(user=member_user)
        response = client.post('/api/v1/datarooms/', {'name': 'Member Room'}, format='json')
        assert response.status_code == status.HTTP_201_CREATED

import pytest
from rest_framework import status
from rest_framework.test import APIClient

from core.models import User
from datarooms.models import Dataroom, DataroomCollaborator, DataroomDocument, DataroomFolder
from documents.models import Document, DocumentVersion


@pytest.fixture
def collab_user(db, organization):
    return User.objects.create_user(
        username="collab_del@test.com",
        email="collab_del@test.com",
        password="password123",
        organization=organization,
    )


@pytest.fixture
def other_collab(db, organization):
    return User.objects.create_user(
        username="collab2_del@test.com",
        email="collab2_del@test.com",
        password="password123",
        organization=organization,
    )


@pytest.fixture
def shared_dataroom(user, collab_user, organization):
    room = Dataroom.objects.create(
        name="Delete Policy Room",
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
class TestCollaboratorDeletePermissions:
    def test_owner_can_remove_any_content(self, api_client, user, shared_dataroom, collab_user, organization):
        owner_doc = _make_document("owner.pdf", user, organization)
        dd = DataroomDocument.objects.create(
            dataroom=shared_dataroom, document=owner_doc, name=owner_doc.name
        )
        url = f'/api/v1/datarooms/{shared_dataroom.id}/remove-content/'
        response = api_client.post(url, {'dataroom_document_ids': [str(dd.id)]})
        assert response.status_code == status.HTTP_204_NO_CONTENT
        assert not DataroomDocument.objects.filter(id=dd.id).exists()

    def test_viewer_collaborator_cannot_remove_own_document(
        self, shared_dataroom, collab_user, organization
    ):
        own_doc = _make_document("collab.pdf", collab_user, organization)
        dd = DataroomDocument.objects.create(
            dataroom=shared_dataroom, document=own_doc, name=own_doc.name, is_direct_upload=True
        )
        client = APIClient()
        client.force_authenticate(user=collab_user)
        url = f'/api/v1/datarooms/{shared_dataroom.id}/remove-content/'
        response = client.post(url, {'dataroom_document_ids': [str(dd.id)]})
        assert response.status_code == status.HTTP_403_FORBIDDEN
        assert DataroomDocument.objects.filter(id=dd.id).exists()

    def test_collaborator_can_remove_owner_document(
        self, shared_dataroom, user, collab_user, organization
    ):
        owner_doc = _make_document("owner_only.pdf", user, organization)
        dd = DataroomDocument.objects.create(
            dataroom=shared_dataroom, document=owner_doc, name=owner_doc.name
        )
        client = APIClient()
        client.force_authenticate(user=collab_user)
        url = f'/api/v1/datarooms/{shared_dataroom.id}/remove-content/'
        response = client.post(url, {'dataroom_document_ids': [str(dd.id)]})
        assert response.status_code == status.HTTP_403_FORBIDDEN
        assert DataroomDocument.objects.filter(id=dd.id).exists()

    def test_collaborator_can_remove_peer_document(
        self, shared_dataroom, collab_user, other_collab, organization
    ):
        DataroomCollaborator.objects.create(
            dataroom=shared_dataroom, user=other_collab, invited_by=shared_dataroom.created_by
        )
        peer_doc = _make_document("peer.pdf", other_collab, organization)
        dd = DataroomDocument.objects.create(
            dataroom=shared_dataroom, document=peer_doc, name=peer_doc.name
        )
        client = APIClient()
        client.force_authenticate(user=collab_user)
        url = f'/api/v1/datarooms/{shared_dataroom.id}/remove-content/'
        response = client.post(url, {'dataroom_document_ids': [str(dd.id)]})
        assert response.status_code == status.HTTP_403_FORBIDDEN
        assert DataroomDocument.objects.filter(id=dd.id).exists()

    def test_collaborator_can_remove_folder_created_by_owner(
        self, shared_dataroom, user, collab_user
    ):
        folder = DataroomFolder.objects.create(
            dataroom=shared_dataroom,
            name="Owner Folder",
            created_by=user,
        )
        client = APIClient()
        client.force_authenticate(user=collab_user)
        response = client.delete(f'/api/v1/dataroom-folders/{folder.id}/')
        assert response.status_code == status.HTTP_403_FORBIDDEN
        assert DataroomFolder.objects.filter(id=folder.id).exists()

    def test_org_admin_can_remove_any_content(
        self, shared_dataroom, user, organization
    ):
        admin = User.objects.create_user(
            username="admin_del@test.com",
            email="admin_del@test.com",
            password="password123",
            organization=organization,
            role='admin',
        )
        owner_doc = _make_document("admin_target.pdf", user, organization)
        dd = DataroomDocument.objects.create(
            dataroom=shared_dataroom, document=owner_doc, name=owner_doc.name
        )
        client = APIClient()
        client.force_authenticate(user=admin)
        url = f'/api/v1/datarooms/{shared_dataroom.id}/remove-content/'
        response = client.post(url, {'dataroom_document_ids': [str(dd.id)]})
        assert response.status_code == status.HTTP_204_NO_CONTENT

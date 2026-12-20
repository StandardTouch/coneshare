import pytest
from rest_framework import status
from rest_framework.test import APIClient

from core.models import User
from datarooms.models import Dataroom, DataroomCollaborator
from sharelinks.models import ShareLink


@pytest.fixture
def collab_user(db, organization):
    return User.objects.create_user(
        username="collab_owner_actions@test.com",
        email="collab_owner_actions@test.com",
        password="password123",
        organization=organization,
    )


@pytest.fixture
def owned_dataroom(user, collab_user, organization):
    room = Dataroom.objects.create(
        name="Owner Actions Room",
        organization=organization,
        created_by=user,
    )
    DataroomCollaborator.objects.create(dataroom=room, user=collab_user, invited_by=user)
    return room


@pytest.mark.django_db
class TestDataroomOwnerOnlyActions:
    def test_owner_can_rename_share_and_delete_dataroom(self, user, owned_dataroom):
        client = APIClient()
        client.force_authenticate(user=user)

        rename_resp = client.patch(
            f'/api/v1/datarooms/{owned_dataroom.id}/',
            {'name': 'Owner Renamed Room'},
            format='json',
        )
        assert rename_resp.status_code == status.HTTP_200_OK

        share_resp = client.post(
            '/api/v1/share-links/',
            {'dataroom': str(owned_dataroom.id), 'name': 'Owner Link'},
            format='json',
        )
        assert share_resp.status_code == status.HTTP_201_CREATED

        delete_resp = client.delete(f'/api/v1/datarooms/{owned_dataroom.id}/')
        assert delete_resp.status_code == status.HTTP_204_NO_CONTENT

    def test_collaborator_cannot_rename_share_or_delete_dataroom(
        self, collab_user, owned_dataroom
    ):
        client = APIClient()
        client.force_authenticate(user=collab_user)

        rename_resp = client.patch(
            f'/api/v1/datarooms/{owned_dataroom.id}/',
            {'name': 'Collab Renamed Room'},
            format='json',
        )
        assert rename_resp.status_code == status.HTTP_403_FORBIDDEN

        share_resp = client.post(
            '/api/v1/share-links/',
            {'dataroom': str(owned_dataroom.id), 'name': 'Collab Link'},
            format='json',
        )
        assert share_resp.status_code == status.HTTP_400_BAD_REQUEST

        delete_resp = client.delete(f'/api/v1/datarooms/{owned_dataroom.id}/')
        assert delete_resp.status_code == status.HTTP_403_FORBIDDEN
        assert Dataroom.objects.filter(id=owned_dataroom.id).exists()

    def test_admin_who_is_not_owner_cannot_rename_or_delete_dataroom(
        self, admin_user, owned_dataroom
    ):
        client = APIClient()
        client.force_authenticate(user=admin_user)

        rename_resp = client.patch(
            f'/api/v1/datarooms/{owned_dataroom.id}/',
            {'name': 'Admin Renamed Room'},
            format='json',
        )
        assert rename_resp.status_code == status.HTTP_403_FORBIDDEN

        share_resp = client.post(
            '/api/v1/share-links/',
            {'dataroom': str(owned_dataroom.id), 'name': 'Admin Link'},
            format='json',
        )
        assert share_resp.status_code == status.HTTP_201_CREATED

        delete_resp = client.delete(f'/api/v1/datarooms/{owned_dataroom.id}/')
        assert delete_resp.status_code == status.HTTP_403_FORBIDDEN
        assert Dataroom.objects.filter(id=owned_dataroom.id).exists()

    def test_collaborator_cannot_update_or_delete_owner_share_link(
        self, user, collab_user, owned_dataroom
    ):
        link = ShareLink.objects.create(
            dataroom=owned_dataroom,
            created_by=user,
            name="Owner Managed Link",
        )
        client = APIClient()
        client.force_authenticate(user=collab_user)

        edit_resp = client.patch(
            f'/api/v1/share-links/{link.id}/',
            {'name': 'Collab Edited Link'},
            format='json',
        )
        assert edit_resp.status_code == status.HTTP_403_FORBIDDEN

        delete_resp = client.delete(f'/api/v1/share-links/{link.id}/')
        assert delete_resp.status_code == status.HTTP_403_FORBIDDEN
        assert ShareLink.objects.filter(id=link.id).exists()

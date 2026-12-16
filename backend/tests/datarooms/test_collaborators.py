import pytest
from rest_framework import status

from core.models import User, Organization
from datarooms.models import Dataroom, DataroomCollaborator, DataroomFolder, DataroomDocument
from datarooms.utils import get_dataroom_storage_folder_name
from documents.models import Folder
from sharelinks.models import ShareLink

pytestmark = pytest.mark.django_db


class TestDataroomCollaborators:
    def test_list_collaborators(self, api_client, dataroom, user, organization):
        collab_user = User.objects.create_user(
            email="collab@test.com", username="collab@test.com", password="password", organization=organization, name="Collab User"
        )
        DataroomCollaborator.objects.create(
            dataroom=dataroom, user=collab_user, invited_by=user, role=DataroomCollaborator.ROLE_COLLABORATOR
        )

        response = api_client.get(f'/api/v1/datarooms/{dataroom.id}/collaborators/')
        assert response.status_code == status.HTTP_200_OK
        assert response.data['owner']['id'] == str(user.id)
        assert response.data['total_count'] == 1
        assert len(response.data['collaborators']) == 1
        assert response.data['collaborators'][0]['user']['email'] == "collab@test.com"

    def test_add_collaborators_by_user_ids(self, api_client, dataroom, organization):
        collab1 = User.objects.create_user(email="c1@test.com", username="c1@test.com", password="password", organization=organization)
        collab2 = User.objects.create_user(email="c2@test.com", username="c2@test.com", password="password", organization=organization)

        payload = {"user_ids": [str(collab1.id), str(collab2.id)]}
        response = api_client.post(f'/api/v1/datarooms/{dataroom.id}/collaborators/', payload, format='json')

        assert response.status_code == status.HTTP_201_CREATED
        assert DataroomCollaborator.objects.filter(dataroom=dataroom).count() == 2
        assert len(response.data['collaborators']) == 2

    def test_add_collaborator_by_email(self, api_client, dataroom, organization):
        collab = User.objects.create_user(email="by_email@test.com", username="by_email@test.com", password="password", organization=organization)

        payload = {"email": "by_email@test.com"}
        response = api_client.post(f'/api/v1/datarooms/{dataroom.id}/collaborators/', payload, format='json')

        assert response.status_code == status.HTTP_201_CREATED
        assert DataroomCollaborator.objects.filter(dataroom=dataroom, user=collab).exists()

    def test_add_collaborator_from_other_org_fails(self, api_client, dataroom):
        other_org = Organization.objects.create(name="Other Org")
        foreign_user = User.objects.create_user(email="foreign@other.com", username="foreign@other.com", password="password", organization=other_org)

        payload = {"user_ids": [str(foreign_user.id)]}
        response = api_client.post(f'/api/v1/datarooms/{dataroom.id}/collaborators/', payload, format='json')

        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_add_owner_as_collaborator_fails(self, api_client, dataroom, user):
        payload = {"user_ids": [str(user.id)]}
        response = api_client.post(f'/api/v1/datarooms/{dataroom.id}/collaborators/', payload, format='json')

        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_add_owner_in_batch_creates_no_collaborators(self, api_client, dataroom, user, organization):
        other_user = User.objects.create_user(email="batch_other@test.com", username="batch_other@test.com", password="password", organization=organization)
        payload = {"user_ids": [str(other_user.id), str(user.id)]}
        response = api_client.post(f'/api/v1/datarooms/{dataroom.id}/collaborators/', payload, format='json')

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert "already the owner" in response.data["detail"]
        assert not DataroomCollaborator.objects.filter(dataroom=dataroom, user=other_user).exists()

    def test_collaborator_cannot_add_other_collaborators(self, api_client, dataroom, user, organization):
        collab_user = User.objects.create_user(email="collab1@test.com", username="collab1@test.com", password="password", organization=organization)
        target_user = User.objects.create_user(email="target@test.com", username="target@test.com", password="password", organization=organization)
        DataroomCollaborator.objects.create(dataroom=dataroom, user=collab_user, invited_by=user)

        api_client.force_authenticate(user=collab_user)
        response = api_client.post(f'/api/v1/datarooms/{dataroom.id}/collaborators/', {"user_ids": [str(target_user.id)]}, format='json')
        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_org_admin_can_add_collaborator_to_any_dataroom(self, api_client, dataroom, organization):
        from tests.datarooms.rbac_test_helpers import create_super_admin_user

        admin_user = create_super_admin_user(
            organization=organization,
            email="admin@test.com",
            username="admin@test.com",
        )
        target_user = User.objects.create_user(email="target@test.com", username="target@test.com", password="password", organization=organization)

        api_client.force_authenticate(user=admin_user)
        response = api_client.post(f'/api/v1/datarooms/{dataroom.id}/collaborators/', {"user_ids": [str(target_user.id)]}, format='json')
        assert response.status_code == status.HTTP_201_CREATED
        assert DataroomCollaborator.objects.filter(dataroom=dataroom, user=target_user).exists()

    def test_remove_collaborator_as_owner(self, api_client, dataroom, user, organization):
        collab_user = User.objects.create_user(email="collab@test.com", username="collab@test.com", password="password", organization=organization)
        DataroomCollaborator.objects.create(dataroom=dataroom, user=collab_user, invited_by=user)

        api_client.force_authenticate(user=user)
        response = api_client.delete(f'/api/v1/datarooms/{dataroom.id}/collaborators/{collab_user.id}/')
        assert response.status_code == status.HTTP_200_OK
        assert not DataroomCollaborator.objects.filter(dataroom=dataroom, user=collab_user).exists()

    def test_collaborator_can_leave_dataroom(self, api_client, dataroom, user, organization):
        collab_user = User.objects.create_user(email="collab@test.com", username="collab@test.com", password="password", organization=organization)
        DataroomCollaborator.objects.create(dataroom=dataroom, user=collab_user, invited_by=user)

        api_client.force_authenticate(user=collab_user)
        response = api_client.delete(f'/api/v1/datarooms/{dataroom.id}/collaborators/{collab_user.id}/')
        assert response.status_code == status.HTTP_200_OK
        assert not DataroomCollaborator.objects.filter(dataroom=dataroom, user=collab_user).exists()

    def test_collaborator_cannot_remove_peer_collaborator(self, api_client, dataroom, user, organization):
        collab1 = User.objects.create_user(email="c1@test.com", username="c1@test.com", password="password", organization=organization)
        collab2 = User.objects.create_user(email="c2@test.com", username="c2@test.com", password="password", organization=organization)
        DataroomCollaborator.objects.create(dataroom=dataroom, user=collab1, invited_by=user)
        DataroomCollaborator.objects.create(dataroom=dataroom, user=collab2, invited_by=user)

        api_client.force_authenticate(user=collab1)
        response = api_client.delete(f'/api/v1/datarooms/{dataroom.id}/collaborators/{collab2.id}/')
        assert response.status_code == status.HTTP_403_FORBIDDEN
        assert DataroomCollaborator.objects.filter(dataroom=dataroom, user=collab2).exists()

    def test_transfer_ownership_success(self, api_client, dataroom, user, organization):
        from datarooms.services import get_or_create_dataroom_storage_folder
        vault_folder = get_or_create_dataroom_storage_folder(dataroom, requesting_user=user)
        assert vault_folder.name == str(dataroom.id)
        assert vault_folder.parent.name == "__datarooms__"

        collab_user = User.objects.create_user(email="new_owner@test.com", username="new_owner@test.com", password="password", organization=organization)
        DataroomCollaborator.objects.create(dataroom=dataroom, user=collab_user, invited_by=user)

        api_client.force_authenticate(user=user)
        response = api_client.post(f'/api/v1/datarooms/{dataroom.id}/transfer-ownership/', {"new_owner_id": str(collab_user.id)}, format='json')
        assert response.status_code == status.HTTP_200_OK

        dataroom.refresh_from_db()
        assert dataroom.created_by == collab_user
        # The previous owner is now a collaborator
        assert DataroomCollaborator.objects.filter(dataroom=dataroom, user=user).exists()
        # The new owner is no longer in collaborators table
        assert not DataroomCollaborator.objects.filter(dataroom=dataroom, user=collab_user).exists()

        # New owner renames dataroom
        api_client.force_authenticate(user=collab_user)
        res_patch = api_client.patch(f'/api/v1/datarooms/{dataroom.id}/', {'name': 'Renamed Dataroom'}, format='json')
        assert res_patch.status_code == status.HTTP_200_OK

        # Deleting dataroom cleans up system vault folder
        res_del = api_client.delete(f'/api/v1/datarooms/{dataroom.id}/')
        assert res_del.status_code == status.HTTP_204_NO_CONTENT
        assert not Folder.objects.filter(id=vault_folder.id).exists()

    def test_transfer_ownership_permission_denied_for_collaborator(self, api_client, dataroom, user, organization):
        collab1 = User.objects.create_user(email="c1@test.com", username="c1@test.com", password="password", organization=organization)
        collab2 = User.objects.create_user(email="c2@test.com", username="c2@test.com", password="password", organization=organization)
        DataroomCollaborator.objects.create(dataroom=dataroom, user=collab1, invited_by=user)

        api_client.force_authenticate(user=collab1)
        response = api_client.post(f'/api/v1/datarooms/{dataroom.id}/transfer-ownership/', {"new_owner_id": str(collab2.id)}, format='json')
        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_eligible_collaborators_list_and_search(self, api_client, dataroom, user, organization):
        u1 = User.objects.create_user(email="alice@test.com", username="alice@test.com", password="password", organization=organization, name="Alice Walker")
        u2 = User.objects.create_user(email="bob@test.com", username="bob@test.com", password="password", organization=organization, name="Bob Smith")
        collab = User.objects.create_user(email="charlie@test.com", username="charlie@test.com", password="password", organization=organization, name="Charlie Brown")
        DataroomCollaborator.objects.create(dataroom=dataroom, user=collab, invited_by=user)

        api_client.force_authenticate(user=user)
        # List all eligible (should contain Alice and Bob, exclude owner and Charlie)
        response = api_client.get(f'/api/v1/datarooms/{dataroom.id}/eligible-collaborators/')
        assert response.status_code == status.HTTP_200_OK
        emails = [u['email'] for u in response.data]
        assert "alice@test.com" in emails
        assert "bob@test.com" in emails
        assert "charlie@test.com" not in emails
        assert user.email not in emails

        # Search query
        response = api_client.get(f'/api/v1/datarooms/{dataroom.id}/eligible-collaborators/?q=Alice')
        assert response.status_code == status.HTTP_200_OK
        assert len(response.data) == 1
        assert response.data[0]['email'] == "alice@test.com"

    def test_collaborator_can_view_and_manage_dataroom(self, api_client, dataroom, user, organization):
        from permissions_rbac.models import DataroomRole
        from permissions_rbac.seed import ensure_default_roles_for_organization

        from permissions_rbac.catalogue import ALL_DATAROOM_PERMISSIONS, PERM_DATAROOM_DELETE
        from permissions_rbac.models import DataroomRolePermission

        ensure_default_roles_for_organization(organization)
        manager_role = DataroomRole.objects.get(organization=organization, slug='member')
        limited_role = DataroomRole.objects.create(
            organization=organization,
            slug='collab-no-delete',
            name='Collaborator (no delete)',
            is_system=False,
        )
        for perm in ALL_DATAROOM_PERMISSIONS:
            if perm == PERM_DATAROOM_DELETE:
                continue
            DataroomRolePermission.objects.create(role=limited_role, permission=perm, scope='any')
        collab_user = User.objects.create_user(
            email="collab@test.com",
            username="collab@test.com",
            password="password",
            organization=organization,
            organization_role=limited_role,
        )
        DataroomCollaborator.objects.create(dataroom=dataroom, user=collab_user, invited_by=user)

        api_client.force_authenticate(user=collab_user)

        # List datarooms (should see shared dataroom)
        response = api_client.get('/api/v1/datarooms/')
        assert response.status_code == status.HTTP_200_OK
        assert len(response.data) == 1
        assert response.data[0]['id'] == str(dataroom.id)
        assert response.data[0]['current_user_role'] == 'collab-no-delete'

        # Retrieve detail
        response = api_client.get(f'/api/v1/datarooms/{dataroom.id}/')
        assert response.status_code == status.HTTP_200_OK
        assert response.data['current_user_role'] == 'collab-no-delete'

        # Create folder as collaborator
        response = api_client.post('/api/v1/dataroom-folders/', {
            'name': 'Collaborator Folder',
            'dataroom': str(dataroom.id)
        }, format='json')
        assert response.status_code == status.HTTP_201_CREATED

        # Collaborator cannot delete dataroom
        del_response = api_client.delete(f'/api/v1/datarooms/{dataroom.id}/')
        assert del_response.status_code == status.HTTP_403_FORBIDDEN
        assert Dataroom.objects.filter(id=dataroom.id).exists()

    def test_scope_filters_on_dataroom_list(self, api_client, user, organization):
        other_user = User.objects.create_user(email="other@test.com", username="other@test.com", password="password", organization=organization)
        owned_room = Dataroom.objects.create(name="Owned Room", organization=organization, created_by=user)
        shared_room = Dataroom.objects.create(name="Shared Room", organization=organization, created_by=other_user)
        DataroomCollaborator.objects.create(dataroom=shared_room, user=user, invited_by=other_user)

        api_client.force_authenticate(user=user)

        # Scope: created_by_me
        r1 = api_client.get('/api/v1/datarooms/?scope=created_by_me')
        assert len(r1.data) == 1
        assert r1.data[0]['name'] == "Owned Room"

        # Scope: shared_with_me
        r2 = api_client.get('/api/v1/datarooms/?scope=shared_with_me')
        assert len(r2.data) == 1
        assert r2.data[0]['name'] == "Shared Room"

        # All accessible
        r3 = api_client.get('/api/v1/datarooms/')
        assert len(r3.data) == 2

    def test_collaborator_share_link_co_management(self, api_client, dataroom, user, organization):
        from permissions_rbac.catalogue import PERM_DATAROOM_SHARE
        from permissions_rbac.models import DataroomRole, DataroomRolePermission
        from permissions_rbac.services import invalidate_organization_rbac_cache

        share_role = DataroomRole.objects.create(
            organization=organization, slug='room-sharer', name='Room Sharer', is_system=False,
        )
        DataroomRolePermission.objects.create(role=share_role, permission=PERM_DATAROOM_SHARE, scope='')
        collab1 = User.objects.create_user(
            email="c1@test.com", username="c1@test.com", password="password",
            organization=organization, organization_role=share_role,
        )
        collab2 = User.objects.create_user(
            email="c2@test.com", username="c2@test.com", password="password",
            organization=organization, organization_role=share_role,
        )
        invalidate_organization_rbac_cache(str(organization.id))
        DataroomCollaborator.objects.create(dataroom=dataroom, user=collab1, invited_by=user)
        DataroomCollaborator.objects.create(dataroom=dataroom, user=collab2, invited_by=user)

        # Collab 1 creates a share link for the dataroom
        api_client.force_authenticate(user=collab1)
        res = api_client.post('/api/v1/share-links/', {
            'dataroom': str(dataroom.id),
            'name': 'Collab1 Link',
        }, format='json')
        assert res.status_code == status.HTTP_201_CREATED
        link1_id = res.data['id']

        # Collab 2 can view all share links for this dataroom
        api_client.force_authenticate(user=collab2)
        res_list = api_client.get(f'/api/v1/share-links/?dataroom_id={dataroom.id}')
        assert res_list.status_code == status.HTTP_200_OK
        assert len(res_list.data) == 1
        assert res_list.data[0]['id'] == link1_id

        # Collab 2 cannot edit or delete Collab 1's share link
        res_edit = api_client.patch(f'/api/v1/share-links/{link1_id}/', {'name': 'Hacked Name'}, format='json')
        assert res_edit.status_code == status.HTTP_403_FORBIDDEN

        res_del = api_client.delete(f'/api/v1/share-links/{link1_id}/')
        assert res_del.status_code == status.HTTP_403_FORBIDDEN

        # Dataroom Owner can edit and delete any link in their dataroom
        api_client.force_authenticate(user=user)
        res_owner_edit = api_client.patch(f'/api/v1/share-links/{link1_id}/', {'name': 'Owner Renamed Link'}, format='json')
        assert res_owner_edit.status_code == status.HTTP_200_OK
        assert ShareLink.objects.get(id=link1_id).name == 'Owner Renamed Link'

        res_owner_del = api_client.delete(f'/api/v1/share-links/{link1_id}/')
        assert res_owner_del.status_code == status.HTTP_204_NO_CONTENT
        assert not ShareLink.objects.filter(id=link1_id).exists()

    def test_collaborator_without_share_grant_cannot_manage_dataroom_links(self, api_client, dataroom, user, organization):
        collab = User.objects.create_user(
            email="noshare@test.com", username="noshare@test.com", password="password", organization=organization,
        )
        DataroomCollaborator.objects.create(dataroom=dataroom, user=collab, invited_by=user)
        api_client.force_authenticate(user=collab)

        created = api_client.post('/api/v1/share-links/', {
            'dataroom': str(dataroom.id),
            'name': 'Blocked Link',
        }, format='json')
        assert created.status_code == status.HTTP_403_FORBIDDEN

        listed = api_client.get(f'/api/v1/share-links/?dataroom_id={dataroom.id}')
        assert listed.status_code == status.HTTP_403_FORBIDDEN

    def _role_with_edit(self, organization, scope):
        from permissions_rbac.catalogue import PERM_DATAROOM_EDIT
        from permissions_rbac.models import DataroomRole, DataroomRolePermission
        from permissions_rbac.services import invalidate_organization_rbac_cache

        role = DataroomRole.objects.create(
            organization=organization,
            slug=f'edit-{scope or "none"}',
            name=f'Edit {scope or "none"}',
            is_system=False,
        )
        if scope is not None:
            DataroomRolePermission.objects.create(role=role, permission=PERM_DATAROOM_EDIT, scope=scope)
        invalidate_organization_rbac_cache(str(organization.id))
        return role

    def test_collaborator_cannot_rename_without_edit_any(self, api_client, dataroom, user, organization):
        collab = User.objects.create_user(
            email="norename@test.com", username="norename@test.com", password="password", organization=organization,
        )
        DataroomCollaborator.objects.create(dataroom=dataroom, user=collab, invited_by=user)
        api_client.force_authenticate(user=collab)

        listed = api_client.get('/api/v1/datarooms/')
        assert listed.status_code == status.HTTP_200_OK
        row = next(item for item in listed.data if item['id'] == str(dataroom.id))
        assert row['can_rename'] is False

        renamed = api_client.patch(
            f'/api/v1/datarooms/{dataroom.id}/', {'name': 'Should Not Rename'}, format='json',
        )
        assert renamed.status_code == status.HTTP_403_FORBIDDEN

    def test_collaborator_with_edit_own_cannot_rename_another_users_dataroom(self, api_client, dataroom, user, organization):
        role = self._role_with_edit(organization, 'own')
        collab = User.objects.create_user(
            email="editown@test.com", username="editown@test.com", password="password",
            organization=organization, organization_role=role,
        )
        DataroomCollaborator.objects.create(dataroom=dataroom, user=collab, invited_by=user)
        api_client.force_authenticate(user=collab)

        listed = api_client.get('/api/v1/datarooms/')
        row = next(item for item in listed.data if item['id'] == str(dataroom.id))
        assert row['can_rename'] is False
        renamed = api_client.patch(
            f'/api/v1/datarooms/{dataroom.id}/', {'name': 'Own Scope Rename'}, format='json',
        )
        assert renamed.status_code == status.HTTP_403_FORBIDDEN

    def test_collaborator_with_edit_any_can_rename(self, api_client, dataroom, user, organization):
        role = self._role_with_edit(organization, 'any')
        collab = User.objects.create_user(
            email="editany@test.com", username="editany@test.com", password="password",
            organization=organization, organization_role=role,
        )
        DataroomCollaborator.objects.create(dataroom=dataroom, user=collab, invited_by=user)
        api_client.force_authenticate(user=collab)

        listed = api_client.get('/api/v1/datarooms/')
        row = next(item for item in listed.data if item['id'] == str(dataroom.id))
        assert row['can_rename'] is True
        renamed = api_client.patch(
            f'/api/v1/datarooms/{dataroom.id}/', {'name': 'Renamed By Editor'}, format='json',
        )
        assert renamed.status_code == status.HTTP_200_OK
        dataroom.refresh_from_db()
        assert dataroom.name == 'Renamed By Editor'

    def test_owner_can_rename_without_edit_grant(self, api_client, dataroom):
        listed = api_client.get('/api/v1/datarooms/')
        row = next(item for item in listed.data if item['id'] == str(dataroom.id))
        assert row['can_rename'] is True
        renamed = api_client.patch(
            f'/api/v1/datarooms/{dataroom.id}/', {'name': 'Owner Renamed Room'}, format='json',
        )
        assert renamed.status_code == status.HTTP_200_OK

    def _role_with_delete(self, organization, scope):
        from permissions_rbac.catalogue import PERM_DATAROOM_DELETE
        from permissions_rbac.models import DataroomRole, DataroomRolePermission
        from permissions_rbac.services import invalidate_organization_rbac_cache

        role = DataroomRole.objects.create(
            organization=organization,
            slug=f'delete-{scope or "blank"}',
            name=f'Delete {scope or "blank"}',
            is_system=False,
        )
        DataroomRolePermission.objects.create(role=role, permission=PERM_DATAROOM_DELETE, scope=scope)
        invalidate_organization_rbac_cache(str(organization.id))
        return role

    def test_collaborator_cannot_delete_without_delete_grant(self, api_client, dataroom, user, organization):
        collab = User.objects.create_user(
            email="nodelete@test.com", username="nodelete@test.com", password="password", organization=organization,
        )
        DataroomCollaborator.objects.create(dataroom=dataroom, user=collab, invited_by=user)
        api_client.force_authenticate(user=collab)

        listed = api_client.get('/api/v1/datarooms/')
        row = next(item for item in listed.data if item['id'] == str(dataroom.id))
        assert row['can_delete'] is False
        deleted = api_client.delete(f'/api/v1/datarooms/{dataroom.id}/')
        assert deleted.status_code == status.HTTP_403_FORBIDDEN
        assert Dataroom.objects.filter(id=dataroom.id).exists()

    def test_collaborator_with_delete_own_cannot_delete_another_users_dataroom(self, api_client, dataroom, user, organization):
        role = self._role_with_delete(organization, 'own')
        collab = User.objects.create_user(
            email="deleteown@test.com", username="deleteown@test.com", password="password",
            organization=organization, organization_role=role,
        )
        DataroomCollaborator.objects.create(dataroom=dataroom, user=collab, invited_by=user)
        api_client.force_authenticate(user=collab)

        listed = api_client.get('/api/v1/datarooms/')
        row = next(item for item in listed.data if item['id'] == str(dataroom.id))
        assert row['can_delete'] is False
        deleted = api_client.delete(f'/api/v1/datarooms/{dataroom.id}/')
        assert deleted.status_code == status.HTTP_403_FORBIDDEN

    def test_collaborator_with_delete_any_can_delete(self, api_client, dataroom, user, organization):
        role = self._role_with_delete(organization, '')
        collab = User.objects.create_user(
            email="deleteany@test.com", username="deleteany@test.com", password="password",
            organization=organization, organization_role=role,
        )
        DataroomCollaborator.objects.create(dataroom=dataroom, user=collab, invited_by=user)
        api_client.force_authenticate(user=collab)

        listed = api_client.get('/api/v1/datarooms/')
        row = next(item for item in listed.data if item['id'] == str(dataroom.id))
        assert row['can_delete'] is True
        deleted = api_client.delete(f'/api/v1/datarooms/{dataroom.id}/')
        assert deleted.status_code == status.HTTP_204_NO_CONTENT
        assert not Dataroom.objects.filter(id=dataroom.id).exists()

    def test_owner_can_delete_without_delete_grant(self, api_client, dataroom):
        listed = api_client.get('/api/v1/datarooms/')
        row = next(item for item in listed.data if item['id'] == str(dataroom.id))
        assert row['can_delete'] is True
        deleted = api_client.delete(f'/api/v1/datarooms/{dataroom.id}/')
        assert deleted.status_code == status.HTTP_204_NO_CONTENT

    def test_owner_can_share_dataroom_without_role_grant(self, api_client, dataroom):
        response = api_client.post('/api/v1/share-links/', {
            'dataroom': str(dataroom.id),
            'name': 'Owner Link',
        }, format='json')
        assert response.status_code == status.HTTP_201_CREATED

    def test_org_admin_share_requires_role_grant(self, api_client, dataroom, organization):
        from permissions_rbac.catalogue import PERM_DATAROOM_SHARE
        from permissions_rbac.models import DataroomRole, DataroomRolePermission
        from permissions_rbac.seed import ensure_default_roles_for_organization
        from permissions_rbac.services import invalidate_organization_rbac_cache, set_org_wide_role_assignments

        ensure_default_roles_for_organization(organization)
        admin_role = DataroomRole.objects.get(organization=organization, slug='admin')
        admin_role.permission_grants.filter(permission=PERM_DATAROOM_SHARE).delete()
        invalidate_organization_rbac_cache(str(organization.id))

        org_admin = User.objects.create_user(
            email='org-admin@test.com',
            username='org-admin@test.com',
            password='password',
            organization=organization,
            role='member',
        )
        set_org_wide_role_assignments(org_admin, [str(admin_role.id)])
        api_client.force_authenticate(user=org_admin)
        denied = api_client.post('/api/v1/share-links/', {
            'dataroom': str(dataroom.id),
            'name': 'Admin Blocked',
        }, format='json')
        assert denied.status_code == status.HTTP_403_FORBIDDEN

        DataroomRolePermission.objects.create(role=admin_role, permission=PERM_DATAROOM_SHARE, scope='')
        invalidate_organization_rbac_cache(str(organization.id))
        allowed = api_client.post('/api/v1/share-links/', {
            'dataroom': str(dataroom.id),
            'name': 'Admin Allowed',
        }, format='json')
        assert allowed.status_code == status.HTTP_201_CREATED

    def test_collaborator_folder_creation_sets_created_by(self, api_client, dataroom, user, organization):
        from permissions_rbac.models import DataroomRole
        from permissions_rbac.seed import ensure_default_roles_for_organization

        ensure_default_roles_for_organization(organization)
        manager_role = DataroomRole.objects.get(organization=organization, slug='member')
        collab = User.objects.create_user(
            email="folder_collab@test.com",
            username="folder_collab@test.com",
            password="password",
            organization=organization,
            name="Folder Collab",
            organization_role=manager_role,
        )
        DataroomCollaborator.objects.create(dataroom=dataroom, user=collab, invited_by=user)

        api_client.force_authenticate(user=collab)
        res = api_client.post('/api/v1/dataroom-folders/', {
            'dataroom': str(dataroom.id),
            'name': 'Collab Financials',
        }, format='json')

        assert res.status_code == status.HTTP_201_CREATED
        assert res.data['name'] == 'Collab Financials'
        assert res.data['created_by']['id'] == str(collab.id)
        assert res.data['created_by']['email'] == 'folder_collab@test.com'

        # Fetch dataroom items and verify folder created_by is serialized
        res_dr = api_client.get(f'/api/v1/datarooms/{dataroom.id}/')
        assert res_dr.status_code == status.HTTP_200_OK
        folder_item = next(i for i in res_dr.data['items'] if i['id'] == res.data['id'])
        assert folder_item['created_by']['id'] == str(collab.id)
        assert folder_item['created_by']['email'] == 'folder_collab@test.com'

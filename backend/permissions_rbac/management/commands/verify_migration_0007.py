"""Verify RBAC migration 0007 preserves access for a pre-migration-shaped dataset."""
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import connection

from datarooms.models import Dataroom, DataroomCollaborator
from permissions_rbac.catalogue import PERM_FILE_VIEW, ROLE_SLUG_MEMBER, ROLE_SLUG_SUPER_ADMIN
from permissions_rbac.models import DataroomRole, DataroomRolePermission, UserRoleAssignment
from permissions_rbac.seed import ensure_default_roles_for_organization
from permissions_rbac.services import get_effective_grants_for_dataroom, has_perm, user_is_super_admin

User = get_user_model()


class Command(BaseCommand):
    help = 'Seed pre-0007 style data, run migration 0007, assert access preserved.'

    def handle(self, *args, **options):
        from django.apps import apps

        migration = __import__(
            'permissions_rbac.migrations.0007_scoped_role_assignments',
            fromlist=['forwards'],
        )

        from core.models import Organization

        org, _ = Organization.objects.get_or_create(name='Migration Verify Org')
        User.objects.filter(organization=org).delete()
        Dataroom.objects.filter(organization=org).delete()

        ensure_default_roles_for_organization(org)
        custom, _ = DataroomRole.objects.get_or_create(
            organization=org,
            slug='verify-custom-member',
            defaults={'name': 'Verify Custom Member', 'is_system': False},
        )
        DataroomRolePermission.objects.get_or_create(
            role=custom, permission=PERM_FILE_VIEW, defaults={'scope': ''}
        )

        site_admin = User.objects.create_user(
            username='migrate-site-admin@verify.local',
            email='migrate-site-admin@verify.local',
            password='unused',
            organization=org,
            role='admin',
        )
        member = User.objects.create_user(
            username='migrate-member@verify.local',
            email='migrate-member@verify.local',
            password='unused',
            organization=org,
            role='member',
            organization_role=custom,
        )

        room_role, _ = DataroomRole.objects.get_or_create(
            organization=org,
            slug='verify-room-role',
            defaults={'name': 'Verify Room Role', 'is_system': False},
        )
        DataroomRolePermission.objects.get_or_create(
            role=room_role, permission=PERM_FILE_VIEW, defaults={'scope': ''}
        )

        room = Dataroom.objects.create(name='Verify Room', organization=org, created_by=member)
        collab = User.objects.create_user(
            username='migrate-collab@verify.local',
            email='migrate-collab@verify.local',
            password='unused',
            organization=org,
            role='member',
        )
        DataroomCollaborator.objects.create(
            dataroom=room,
            user=collab,
            invited_by=member,
            dataroom_role=room_role,
        )

        UserRoleAssignment.objects.filter(user__organization=org).delete()

        before = {
            'site_admin_role': site_admin.role,
            'member_view': has_perm(member, PERM_FILE_VIEW, dataroom=room),
            'collab_view': has_perm(collab, PERM_FILE_VIEW, dataroom=room),
        }

        migration.forwards(apps, None)

        site_admin.refresh_from_db()
        member.refresh_from_db()
        collab.refresh_from_db()

        after = {
            'site_admin_super': user_is_super_admin(site_admin),
            'site_admin_role_member': site_admin.role == 'member',
            'member_assignment': UserRoleAssignment.objects.filter(
                user=member, dataroom__isnull=True
            ).exists(),
            'member_view': has_perm(member, PERM_FILE_VIEW, dataroom=room),
            'collab_room_assignment': UserRoleAssignment.objects.filter(
                user=collab, dataroom=room
            ).exists(),
            'collab_view': has_perm(collab, PERM_FILE_VIEW, dataroom=room),
            'collab_grants': PERM_FILE_VIEW in get_effective_grants_for_dataroom(collab, room),
        }

        assert after['site_admin_super'], 'site admin must become Super Admin'
        assert after['site_admin_role_member'], 'site admin User.role should be member'
        assert after['member_assignment'], 'member org role should become assignment'
        assert before['member_view'] is True, 'seeded member must have file_view before migration'
        assert after['member_view'] is True, 'member file_view must be preserved'
        assert before['collab_view'] is True, 'seeded collab must have file_view before migration'
        assert after['collab_view'] is True, 'collab file_view must be preserved'
        assert after['collab_room_assignment'], 'collaborator dataroom_role should become room assignment'

        self.stdout.write(self.style.SUCCESS('Migration 0007 access preservation checks passed.'))
        self.stdout.write(f'Before: {before}')
        self.stdout.write(f'After: {after}')
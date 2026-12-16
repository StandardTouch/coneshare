"""Seed pre-0007-shaped data on a DB already migrated to permissions_rbac 0006.

Run: python3 manage.py shell < scripts/test_migrate_0007_postgres.py
"""
import sys

from django.contrib.auth import get_user_model
from django.db import connection

from core.models import Organization
from datarooms.models import Dataroom, DataroomCollaborator
from permissions_rbac.catalogue import PERM_FILE_VIEW
from permissions_rbac.models import DataroomRole, DataroomRolePermission
from permissions_rbac.seed import ensure_default_roles_for_organization

User = get_user_model()


def main():
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT 1 FROM django_migrations WHERE app = 'permissions_rbac' AND name = '0007_scoped_role_assignments'"
        )
        if cursor.fetchone():
            print('ERROR: 0007 already applied; use a fresh DB at 0006', file=sys.stderr)
            sys.exit(1)

    org, _ = Organization.objects.get_or_create(name='Migrate 0007 Test Org')
    ensure_default_roles_for_organization(org)

    custom = DataroomRole.objects.create(
        organization=org,
        slug='pre0007-custom',
        name='Pre0007 Custom',
        is_system=False,
    )
    DataroomRolePermission.objects.create(role=custom, permission=PERM_FILE_VIEW, scope='')

    room_role = DataroomRole.objects.create(
        organization=org,
        slug='pre0007-room',
        name='Pre0007 Room Role',
        is_system=False,
    )
    DataroomRolePermission.objects.create(role=room_role, permission=PERM_FILE_VIEW, scope='')

    admin = User.objects.create_user(
        username='pre0007-admin@migrate.test',
        email='pre0007-admin@migrate.test',
        password='unused',
        organization=org,
        role='admin',
    )
    member = User.objects.create_user(
        username='pre0007-member@migrate.test',
        email='pre0007-member@migrate.test',
        password='unused',
        organization=org,
        role='member',
        organization_role=custom,
    )
    room = Dataroom.objects.create(name='Pre0007 Room', organization=org, created_by=member)
    collab = User.objects.create_user(
        username='pre0007-collab@migrate.test',
        email='pre0007-collab@migrate.test',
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
    print(
        'Seeded org=%s admin=%s member=%s collab=%s' % (org.id, admin.id, member.id, collab.id)
    )


main()
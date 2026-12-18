"""Safely remove permissions_rbac tables, columns, and migration records.

Idempotent across:
- Fresh databases (no-op).
- Dev databases where permissions_rbac 0007 ran (restores Super Admins to core_user.role = 'admin').
- Production databases where permissions_rbac 0001-0006 ran (core_user.role is already intact).
Also restores ESIGN_ENABLED='true' in core_appconfiguration if RBAC tables existed
(since permissions_rbac 0005 previously deleted that row).
"""
from django.db import migrations


RBAC_TABLES = (
    'permissions_rbac_userroleassignment',
    'permissions_rbac_permissionauditlog',
    'permissions_rbac_dataroomfolderrolerule',
    'permissions_rbac_dataroomrolepermission',
    'permissions_rbac_siterolepermission',
    'permissions_rbac_dataroomrole',
)


def _column_exists(connection, cursor, table_name, column_name):
    existing_tables = set(connection.introspection.table_names(cursor))
    if table_name not in existing_tables:
        return False
    desc = connection.introspection.get_table_description(cursor, table_name)
    return any(col.name == column_name for col in desc)


def remove_rbac_forwards(apps, schema_editor):
    connection = schema_editor.connection
    is_postgres = connection.vendor == 'postgresql'
    quote = connection.ops.quote_name

    with connection.cursor() as cursor:
        existing_tables = set(connection.introspection.table_names(cursor))
        had_rbac = any(t in existing_tables for t in RBAC_TABLES)

        # 1. On dev (where 0007 flipped admins to 'member' and created org-wide super_admin assignments),
        #    restore core_user.role = 'admin' for every org-wide super_admin before dropping RBAC tables.
        if (
            'permissions_rbac_userroleassignment' in existing_tables
            and 'permissions_rbac_dataroomrole' in existing_tables
            and 'core_user' in existing_tables
        ):
            cursor.execute(
                """
                UPDATE core_user
                SET role = 'admin'
                WHERE id IN (
                    SELECT DISTINCT ura.user_id
                    FROM permissions_rbac_userroleassignment ura
                    INNER JOIN permissions_rbac_dataroomrole dr ON dr.id = ura.role_id
                    WHERE ura.dataroom_id IS NULL
                      AND dr.slug = 'super_admin'
                )
                """
            )

        # 2. Drop legacy RBAC FK columns from core_user and datarooms_dataroomcollaborator if present.
        for table_name, col_name in (
            ('core_user', 'organization_role_id'),
            ('datarooms_dataroomcollaborator', 'dataroom_role_id'),
        ):
            if _column_exists(connection, cursor, table_name, col_name):
                if is_postgres:
                    cursor.execute(
                        f'ALTER TABLE {quote(table_name)} DROP COLUMN IF EXISTS {quote(col_name)} CASCADE'
                    )
                else:
                    cursor.execute(
                        f'ALTER TABLE {quote(table_name)} DROP COLUMN {quote(col_name)}'
                    )

        # 3. Drop all permissions_rbac_* tables if present.
        for table_name in RBAC_TABLES:
            if table_name in existing_tables:
                if is_postgres:
                    cursor.execute(f'DROP TABLE IF EXISTS {quote(table_name)} CASCADE')
                else:
                    cursor.execute(f'DROP TABLE IF EXISTS {quote(table_name)}')

        # 4. Remove permissions_rbac entries from django_migrations.
        if 'django_migrations' in existing_tables:
            cursor.execute("DELETE FROM django_migrations WHERE app = 'permissions_rbac'")

        # 5. If this was an existing RBAC database, restore ESIGN_ENABLED='true' if missing
        #    (permissions_rbac 0005 previously deleted ESIGN_ENABLED from core_appconfiguration).
        if had_rbac and 'core_appconfiguration' in existing_tables:
            AppConfiguration = apps.get_model('core', 'AppConfiguration')
            AppConfiguration.objects.get_or_create(
                key='ESIGN_ENABLED',
                defaults={
                    'value': 'true',
                    'description': 'Enable electronic signature feature.',
                },
            )


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0009_user_organization_role'),
        ('datarooms', '0008_dataroomcollaborator_dataroom_role'),
    ]

    operations = [
        migrations.RunPython(remove_rbac_forwards, migrations.RunPython.noop),
    ]

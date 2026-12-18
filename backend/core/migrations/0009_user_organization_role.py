# Stub migration preserving history after removal of permissions_rbac.
# Existing databases already have this migration recorded; core.0010_remove_rbac
# cleans up the organization_role_id column and permissions_rbac tables.

from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0008_alter_user_language'),
    ]

    operations = []

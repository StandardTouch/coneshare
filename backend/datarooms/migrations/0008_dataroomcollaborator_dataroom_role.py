# Stub migration preserving history after removal of permissions_rbac.
# Existing databases already have this migration recorded; core.0010_remove_rbac
# cleans up the dataroom_role_id column and permissions_rbac tables.

from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ('datarooms', '0007_dataroom_banner_mode_dataroom_brand_logo_override_and_more'),
    ]

    operations = []

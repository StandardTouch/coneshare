import django.db.models.deletion
from django.db import migrations, models

import core.fields


def seed_groups(apps, schema_editor):
    Organization = apps.get_model('core', 'Organization')
    DataroomPermissionGroup = apps.get_model('datarooms', 'DataroomPermissionGroup')
    DataroomPermissionGroupItem = apps.get_model('datarooms', 'DataroomPermissionGroupItem')
    DataroomCollaborator = apps.get_model('datarooms', 'DataroomCollaborator')

    from datarooms.permission_catalog import DEFAULT_GROUPS, normalize_permission_map

    for organization in Organization.objects.all():
        viewer = None
        for spec in DEFAULT_GROUPS:
            group, _created = DataroomPermissionGroup.objects.get_or_create(
                organization=organization,
                slug=spec['slug'],
                defaults={
                    'name': spec['name'],
                    'description': spec['description'],
                    'is_system': True,
                },
            )
            if spec['slug'] == 'viewer':
                viewer = group
            normalized = normalize_permission_map(spec['permissions'])
            for key, value in normalized.items():
                enabled = value is True or value in ('own', 'any')
                scope = value if key in ('rename', 'move', 'remove') else ''
                DataroomPermissionGroupItem.objects.update_or_create(
                    group=group,
                    permission_key=key,
                    defaults={'enabled': enabled, 'scope': scope or ''},
                )
        if viewer:
            DataroomCollaborator.objects.filter(
                dataroom__organization=organization,
                permission_group__isnull=True,
            ).update(permission_group=viewer)


def noop(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0010_remove_rbac'),
        ('datarooms', '0008_dataroomcollaborator_dataroom_role'),
    ]

    operations = [
        migrations.CreateModel(
            name='DataroomPermissionGroup',
            fields=[
                ('id', core.fields.ULIDField(editable=False, primary_key=True, serialize=False)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('name', models.CharField(max_length=100)),
                ('slug', models.SlugField(max_length=50)),
                ('description', models.CharField(blank=True, default='', max_length=255)),
                ('is_system', models.BooleanField(default=False)),
                ('organization', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='dataroom_permission_groups', to='core.organization')),
            ],
            options={
                'ordering': ['name'],
            },
        ),
        migrations.CreateModel(
            name='DataroomPermissionGroupItem',
            fields=[
                ('id', core.fields.ULIDField(editable=False, primary_key=True, serialize=False)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('permission_key', models.CharField(max_length=64)),
                ('enabled', models.BooleanField(default=False)),
                ('scope', models.CharField(blank=True, default='', max_length=8)),
                ('group', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='items', to='datarooms.dataroompermissiongroup')),
            ],
        ),
        migrations.AddConstraint(
            model_name='dataroompermissiongroup',
            constraint=models.UniqueConstraint(fields=('organization', 'slug'), name='uq_dataroom_permission_group_org_slug'),
        ),
        migrations.AddConstraint(
            model_name='dataroompermissiongroup',
            constraint=models.UniqueConstraint(fields=('organization', 'name'), name='uq_dataroom_permission_group_org_name'),
        ),
        migrations.AddConstraint(
            model_name='dataroompermissiongroupitem',
            constraint=models.UniqueConstraint(fields=('group', 'permission_key'), name='uq_dataroom_permission_group_item_key'),
        ),
        migrations.AddField(
            model_name='dataroomcollaborator',
            name='permission_group',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='collaborators', to='datarooms.dataroompermissiongroup'),
        ),
        migrations.RunPython(seed_groups, noop),
    ]

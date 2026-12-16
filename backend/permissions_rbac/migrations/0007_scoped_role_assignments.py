"""Scoped user role assignments, Super Admin, Manager -> Member."""
import core.fields
import django.db.models.deletion
from django.db import migrations, models

from core.fields import generate_ulid


ROLE_SLUG_SUPER_ADMIN = 'super_admin'
ROLE_SLUG_ADMIN = 'admin'
ROLE_SLUG_MEMBER = 'member'
ROLE_SLUG_MANAGER = 'manager'


def _ensure_user_role_assignment(Assignment, *, user_id, role_id, dataroom_id):
    """Idempotent insert; historical models do not run BaseModel/ULIDField save hooks."""
    if dataroom_id is None:
        if Assignment.objects.filter(
            user_id=user_id, role_id=role_id, dataroom__isnull=True
        ).exists():
            return
    elif Assignment.objects.filter(
        user_id=user_id, role_id=role_id, dataroom_id=dataroom_id
    ).exists():
        return
    Assignment.objects.create(
        id=generate_ulid(),
        user_id=user_id,
        role_id=role_id,
        dataroom_id=dataroom_id,
    )


def forwards(apps, schema_editor):
    Organization = apps.get_model('core', 'Organization')
    User = apps.get_model('core', 'User')
    DataroomRole = apps.get_model('permissions_rbac', 'DataroomRole')
    DataroomRolePermission = apps.get_model('permissions_rbac', 'DataroomRolePermission')
    UserRoleAssignment = apps.get_model('permissions_rbac', 'UserRoleAssignment')
    DataroomCollaborator = apps.get_model('datarooms', 'DataroomCollaborator')

    all_perm_rows = list(
        DataroomRolePermission.objects.values_list('role_id', 'permission', 'scope').distinct()
    )

    def grants_for_role(role_id):
        return {perm: (scope or 'any') for rid, perm, scope in all_perm_rows if rid == role_id}

    for org in Organization.objects.all().iterator():
        super_role, _ = DataroomRole.objects.get_or_create(
            organization_id=org.id,
            slug=ROLE_SLUG_SUPER_ADMIN,
            defaults={
                'name': 'Super Admin',
                'description': 'Full access and Admin Panel',
                'is_system': True,
            },
        )
        if super_role.name != 'Super Admin':
            DataroomRole.objects.filter(id=super_role.id).update(name='Super Admin', is_system=True)

        admin_role = DataroomRole.objects.filter(organization_id=org.id, slug=ROLE_SLUG_ADMIN).first()
        manager_role = DataroomRole.objects.filter(organization_id=org.id, slug=ROLE_SLUG_MANAGER).first()
        member_role = DataroomRole.objects.filter(organization_id=org.id, slug=ROLE_SLUG_MEMBER).first()

        if manager_role and not member_role:
            DataroomRole.objects.filter(id=manager_role.id).update(
                slug=ROLE_SLUG_MEMBER,
                name='Member',
            )
            member_role = DataroomRole.objects.get(id=manager_role.id)
        elif not member_role:
            member_role, _ = DataroomRole.objects.get_or_create(
                organization_id=org.id,
                slug=ROLE_SLUG_MEMBER,
                defaults={'name': 'Member', 'description': '', 'is_system': True},
            )

        # Super Admin template: all current admin grants if admin exists, else all permission keys on admin role
        if admin_role:
            admin_grants = grants_for_role(admin_role.id)
        else:
            admin_grants = {}
        if admin_grants:
            perm_keys = admin_grants.keys()
        else:
            perm_keys = {
                row.permission
                for row in DataroomRolePermission.objects.filter(role__organization_id=org.id)
            }
        DataroomRolePermission.objects.filter(role_id=super_role.id).delete()
        DataroomRolePermission.objects.bulk_create(
            [
                DataroomRolePermission(role_id=super_role.id, permission=p, scope='')
                for p in perm_keys
            ],
            ignore_conflicts=True,
        )

        for user in User.objects.filter(organization_id=org.id).iterator():
            if getattr(user, 'role', '') == 'admin':
                _ensure_user_role_assignment(
                    UserRoleAssignment,
                    user_id=user.id,
                    role_id=super_role.id,
                    dataroom_id=None,
                )
                User.objects.filter(id=user.id).update(role='member', organization_role_id=None)
            elif user.organization_role_id:
                role_id = user.organization_role_id
                if manager_role and role_id == manager_role.id:
                    role_id = member_role.id
                _ensure_user_role_assignment(
                    UserRoleAssignment,
                    user_id=user.id,
                    role_id=role_id,
                    dataroom_id=None,
                )

        for collab in DataroomCollaborator.objects.filter(
            dataroom__organization_id=org.id,
            dataroom_role_id__isnull=False,
        ).iterator():
            _ensure_user_role_assignment(
                UserRoleAssignment,
                user_id=collab.user_id,
                role_id=collab.dataroom_role_id,
                dataroom_id=collab.dataroom_id,
            )
            DataroomCollaborator.objects.filter(id=collab.id).update(dataroom_role_id=None)


def backwards(apps, schema_editor):
    UserRoleAssignment = apps.get_model('permissions_rbac', 'UserRoleAssignment')
    UserRoleAssignment.objects.all().delete()


class Migration(migrations.Migration):
    atomic = True

    dependencies = [
        ('datarooms', '0008_dataroomcollaborator_dataroom_role'),
        ('permissions_rbac', '0006_file_view_scope'),
        ('core', '0009_user_organization_role'),
    ]

    operations = [
        migrations.CreateModel(
            name='UserRoleAssignment',
            fields=[
                (
                    'id',
                    core.fields.ULIDField(
                        default=core.fields.generate_ulid,
                        editable=False,
                        max_length=26,
                        primary_key=True,
                        serialize=False,
                        unique=True,
                        validators=[core.fields.validate_ulid],
                    ),
                ),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                (
                    'dataroom',
                    models.ForeignKey(
                        blank=True,
                        help_text='Null means all datarooms in the organization.',
                        null=True,
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name='role_assignments',
                        to='datarooms.dataroom',
                    ),
                ),
                (
                    'role',
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name='user_assignments',
                        to='permissions_rbac.dataroomrole',
                    ),
                ),
                (
                    'user',
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name='role_assignments',
                        to='core.user',
                    ),
                ),
            ],
        ),
        migrations.AddIndex(
            model_name='userroleassignment',
            index=models.Index(fields=['user', 'dataroom'], name='permissions_user_da_6e8ae5_idx'),
        ),
        migrations.AddIndex(
            model_name='userroleassignment',
            index=models.Index(fields=['role'], name='permissions_role_id_12b0c2_idx'),
        ),
        migrations.AddConstraint(
            model_name='userroleassignment',
            constraint=models.UniqueConstraint(
                condition=models.Q(('dataroom__isnull', True)),
                fields=('user', 'role'),
                name='permissions_rbac_user_role_org_unique',
            ),
        ),
        migrations.AddConstraint(
            model_name='userroleassignment',
            constraint=models.UniqueConstraint(
                condition=models.Q(('dataroom__isnull', False)),
                fields=('user', 'role', 'dataroom'),
                name='permissions_rbac_user_role_dataroom_unique',
            ),
        ),
        migrations.RunPython(forwards, backwards),
    ]
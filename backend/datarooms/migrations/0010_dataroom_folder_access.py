import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

import core.fields


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ('datarooms', '0009_dataroom_permission_groups'),
    ]

    operations = [
        migrations.AddField(
            model_name='dataroomfolder',
            name='access_restricted',
            field=models.BooleanField(
                default=False,
                help_text='When True, only listed collaborators can see this folder and its children.',
            ),
        ),
        migrations.CreateModel(
            name='DataroomFolderAccess',
            fields=[
                ('id', core.fields.ULIDField(editable=False, primary_key=True, serialize=False)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('folder', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='access_entries', to='datarooms.dataroomfolder')),
                ('user', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='dataroom_folder_access', to=settings.AUTH_USER_MODEL)),
            ],
        ),
        migrations.AddConstraint(
            model_name='dataroomfolderaccess',
            constraint=models.UniqueConstraint(fields=('folder', 'user'), name='uq_dataroom_folder_access_folder_user'),
        ),
    ]

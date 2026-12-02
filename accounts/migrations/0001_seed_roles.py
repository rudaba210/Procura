from django.db import migrations


ROLE_NAMES = (
    'Requester',
    'Procurement Officer',
    'Approver',
    'Contract Manager',
    'Administrator',
    'Management Viewer',
)


def create_role_groups(apps, schema_editor):
    Group = apps.get_model('auth', 'Group')
    for role_name in ROLE_NAMES:
        Group.objects.using(schema_editor.connection.alias).get_or_create(
            name=role_name,
        )


def remove_role_groups(apps, schema_editor):
    Group = apps.get_model('auth', 'Group')
    Group.objects.using(schema_editor.connection.alias).filter(
        name__in=ROLE_NAMES,
    ).delete()


class Migration(migrations.Migration):
    dependencies = [
        ('auth', '0012_alter_user_first_name_max_length'),
    ]

    operations = [
        migrations.RunPython(create_role_groups, remove_role_groups),
    ]

"""Ensure the Information Technology department exists for legacy IT students."""

from django.db import migrations


def ensure_departments(apps, schema_editor):
    Department = apps.get_model('students', 'Department')
    Department.objects.get_or_create(
        code='IT',
        defaults={
            'name': 'Information Technology',
            'description': 'Information Technology Department',
            'total_seats': 100,
        },
    )


def noop(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ('students', '0014_backfill_fee_invoice_numbers'),
    ]

    operations = [
        migrations.RunPython(ensure_departments, noop),
    ]

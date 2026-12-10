"""Backfill invoice numbers for legacy fee rows created before the field existed."""

import uuid

from django.db import migrations


def backfill(apps, schema_editor):
    Fee = apps.get_model('students', 'Fee')
    for fee in Fee.objects.filter(invoice_number__isnull=True).order_by('pk'):
        fee.invoice_number = f"INV-{fee.year}-{uuid.uuid4().hex[:6].upper()}"
        fee.save(update_fields=['invoice_number'])


def noop(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ('students', '0013_academicterm_activitylog_admissionapplication_and_more'),
    ]

    operations = [
        migrations.RunPython(backfill, noop),
    ]

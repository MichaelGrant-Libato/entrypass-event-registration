# Level 2: audit every reversal of a previously successful check-in.
from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ('registrations', '0002_registration_owner'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='CheckInUndo',
            fields=[
                ('id', models.BigAutoField(primary_key=True, serialize=False, auto_created=True, verbose_name='ID')),
                ('undone_at', models.DateTimeField(auto_now_add=True)),
                ('previous_checked_in_at', models.DateTimeField()),
                ('registration', models.ForeignKey(to='registrations.registration', on_delete=django.db.models.deletion.CASCADE, related_name='checkin_undos')),
                ('undone_by', models.ForeignKey(to=settings.AUTH_USER_MODEL, on_delete=django.db.models.deletion.PROTECT, related_name='checkin_undos_performed')),
                ('previous_checked_in_by', models.ForeignKey(to=settings.AUTH_USER_MODEL, on_delete=django.db.models.deletion.SET_NULL, null=True, blank=True, related_name='checkins_later_undone')),
            ],
            options={'ordering': ['-undone_at']},
        ),
    ]

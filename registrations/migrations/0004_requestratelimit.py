# Level 3: database-backed request throttling across production web workers.
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("registrations", "0003_checkinundo")]
    operations = [
        migrations.CreateModel(
            name="RequestRateLimit",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("key", models.CharField(max_length=64, unique=True)),
                ("window_started_at", models.DateTimeField()),
                ("hits", models.PositiveIntegerField(default=0)),
            ],
        ),
    ]

import django.core.validators
import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True
    dependencies = []
    operations = [
        migrations.CreateModel(
            name="Division",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=120, unique=True)),
            ],
            options={"ordering": ["name"]},
        ),
        migrations.CreateModel(
            name="Course",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("code", models.CharField(max_length=20, unique=True)),
                ("name", models.CharField(max_length=160)),
                ("division", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="courses", to="academics.division")),
            ],
            options={"ordering": ["code"]},
        ),
        migrations.CreateModel(
            name="Module",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("level", models.PositiveSmallIntegerField(validators=[django.core.validators.MinValueValidator(1)], verbose_name="year / level")),
                ("code", models.CharField(max_length=20)),
                ("name", models.CharField(max_length=160)),
                ("course", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="modules", to="academics.course")),
            ],
            options={
                "ordering": ["course__code", "level", "code"],
                "constraints": [models.UniqueConstraint(fields=("course", "level", "code"), name="unique_course_level_module")],
            },
        ),
    ]

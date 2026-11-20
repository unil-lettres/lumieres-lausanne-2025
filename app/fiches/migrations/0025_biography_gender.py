from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("fiches", "0024_alter_placecategory_options")]

    operations = [
        migrations.AddField(
            model_name="biography",
            name="gender",
            field=models.CharField(choices=[("H", "H"), ("F", "F")], max_length=1, null=True, verbose_name="Genre"),
        ),
    ]

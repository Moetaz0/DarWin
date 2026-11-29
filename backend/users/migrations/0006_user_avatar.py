from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("users", "0005_replace_location_with_coordinates"),
    ]

    operations = [
        migrations.AddField(
            model_name="user",
            name="avatar",
            field=models.ImageField(blank=True, upload_to="user_avatars/"),
        ),
    ]

import messaging.models
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("messaging", "0002_conversation_request_message_conversation_status_and_more"),
    ]

    operations = [
        migrations.AddField(
            model_name="message",
            name="image",
            field=models.ImageField(
                blank=True,
                upload_to=messaging.models.message_image_upload_path,
            ),
        ),
    ]

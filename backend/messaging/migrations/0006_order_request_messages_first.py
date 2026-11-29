from django.db import migrations


def order_request_messages_first(apps, schema_editor):
    Conversation = apps.get_model("messaging", "Conversation")
    Message = apps.get_model("messaging", "Message")
    database = schema_editor.connection.alias

    conversations = (
        Conversation.objects.using(database)
        .exclude(request_message="")
        .iterator()
    )
    for conversation in conversations:
        initial_message = (
            Message.objects.using(database)
            .filter(
                conversation_id=conversation.pk,
                sender_id=conversation.created_by_id,
                content=conversation.request_message,
            )
            .order_by("created_at", "pk")
            .first()
        )
        if initial_message:
            Message.objects.using(database).filter(pk=initial_message.pk).update(
                created_at=conversation.created_at,
            )


class Migration(migrations.Migration):

    dependencies = [
        ("messaging", "0005_backfill_request_messages"),
    ]

    operations = [
        migrations.RunPython(
            order_request_messages_first,
            migrations.RunPython.noop,
        ),
    ]

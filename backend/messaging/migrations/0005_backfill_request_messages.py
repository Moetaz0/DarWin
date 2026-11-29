from django.db import migrations


def create_initial_messages(apps, schema_editor):
    Conversation = apps.get_model("messaging", "Conversation")
    Message = apps.get_model("messaging", "Message")
    database = schema_editor.connection.alias

    conversations = (
        Conversation.objects.using(database)
        .exclude(request_message="")
        .iterator()
    )
    for conversation in conversations:
        has_initial_message = Message.objects.using(database).filter(
            conversation_id=conversation.pk,
            sender_id=conversation.created_by_id,
            content=conversation.request_message,
        ).exists()
        if not has_initial_message:
            initial_message = Message.objects.using(database).create(
                conversation_id=conversation.pk,
                sender_id=conversation.created_by_id,
                content=conversation.request_message,
            )
        else:
            initial_message = Message.objects.using(database).filter(
                conversation_id=conversation.pk,
                sender_id=conversation.created_by_id,
                content=conversation.request_message,
            ).order_by("created_at", "pk").first()
        if initial_message:
            Message.objects.using(database).filter(pk=initial_message.pk).update(
                created_at=conversation.created_at,
            )


class Migration(migrations.Migration):

    dependencies = [
        ("messaging", "0004_conversationreadstate"),
    ]

    operations = [
        migrations.RunPython(
            create_initial_messages,
            migrations.RunPython.noop,
        ),
    ]

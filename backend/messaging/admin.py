from django.contrib import admin

from .models import Conversation, Message, UserBlock, UserReport


class MessageInline(admin.TabularInline):
    model = Message
    extra = 0
    readonly_fields = ("sender", "content", "created_at")
    can_delete = False


@admin.register(Conversation)
class ConversationAdmin(admin.ModelAdmin):
    list_display = ("id", "title", "status", "created_by", "created_at")
    search_fields = ("title", "participants__username", "created_by__username")
    inlines = (MessageInline,)


@admin.register(Message)
class MessageAdmin(admin.ModelAdmin):
    list_display = ("id", "conversation", "sender", "created_at")
    search_fields = ("content", "sender__username")
    readonly_fields = ("conversation", "sender", "content", "created_at")


@admin.register(UserBlock)
class UserBlockAdmin(admin.ModelAdmin):
    list_display = ("blocker", "blocked", "created_at")
    search_fields = ("blocker__username", "blocked__username")


@admin.register(UserReport)
class UserReportAdmin(admin.ModelAdmin):
    list_display = ("reporter", "reported", "status", "created_at")
    list_filter = ("status",)
    search_fields = ("reporter__username", "reported__username", "reason")
    readonly_fields = ("reporter", "reported", "conversation", "reason", "created_at")

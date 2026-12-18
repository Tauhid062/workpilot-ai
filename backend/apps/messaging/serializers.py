from rest_framework import serializers

from .models import Message, MessageThread


class AuthorSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    full_name = serializers.CharField()


class ThreadMessageSerializer(serializers.ModelSerializer):
    author = serializers.SerializerMethodField()
    is_mine = serializers.SerializerMethodField()
    author_is_client = serializers.SerializerMethodField()

    class Meta:
        model = Message
        fields = ["id", "body", "author", "is_mine", "author_is_client", "created_at"]

    def get_author(self, obj) -> dict | None:
        return {"id": str(obj.author_id), "full_name": obj.author.full_name} if obj.author_id else None

    def get_is_mine(self, obj) -> bool:
        return obj.author_id == self.context["request"].user.pk

    def get_author_is_client(self, obj) -> bool:
        return obj.author_id in self.context.get("client_user_ids", set())


class ThreadSerializer(serializers.ModelSerializer):
    project = serializers.SerializerMethodField()
    unread_count = serializers.IntegerField(read_only=True, default=0)
    message_count = serializers.IntegerField(read_only=True, default=0)
    last_message = serializers.SerializerMethodField()

    class Meta:
        model = MessageThread
        fields = ["id", "subject", "project", "last_message_at", "unread_count", "message_count", "last_message",
                  "created_at"]

    def get_project(self, obj) -> dict:
        p = obj.project
        return {"id": str(p.pk), "name": p.name, "key": p.key, "client_name": p.client.name if p.client_id else ""}

    def get_last_message(self, obj) -> dict | None:
        if hasattr(obj, "_last_at"):
            if obj._last_at is None:
                return None
            return {"body": (obj._last_body or "")[:160], "author_name": obj._last_author or "",
                    "created_at": obj._last_at}
        m = obj.messages.order_by("-created_at").select_related("author").first()
        if m is None:
            return None
        return {"body": m.body[:160], "author_name": m.author.full_name if m.author_id else "", "created_at": m.created_at}


class ThreadCreateSerializer(serializers.Serializer):
    project = serializers.UUIDField()
    subject = serializers.CharField(max_length=200)
    body = serializers.CharField(max_length=10000)


class MessageCreateSerializer(serializers.Serializer):
    body = serializers.CharField(max_length=10000)

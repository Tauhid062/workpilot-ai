from rest_framework import serializers

from .models import BillingRecord


class BillingRecordSerializer(serializers.ModelSerializer):
    class Meta:
        model = BillingRecord
        fields = ["id", "kind", "from_plan", "plan", "amount", "currency", "period_start", "period_end", "description",
                  "is_simulated", "created_at"]


class ChangePlanSerializer(serializers.Serializer):
    plan = serializers.CharField(max_length=20)

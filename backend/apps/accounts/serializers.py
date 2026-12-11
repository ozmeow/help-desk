from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from .models import User


ROLE_NAME_TO_VALUE = {choice.name: choice.value for choice in User.Role}


class TokenRequestSerializer(serializers.Serializer):
    username = serializers.CharField(required=False)
    password = serializers.CharField(required=False)
    refresh_token = serializers.CharField(required=False)


class TokenResponseSerializer(serializers.Serializer):
    access_token = serializers.CharField()
    refresh_token = serializers.CharField(required=False)
    token_type = serializers.CharField()
    expires_in = serializers.IntegerField()
    refresh_expires_in = serializers.IntegerField(required=False)
    scope = serializers.CharField(required=False)


class MeSerializer(serializers.ModelSerializer):
    phone = serializers.CharField(allow_null=True, read_only=True)
    middle_name = serializers.CharField(allow_null=True, read_only=True)
    roles = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = (
            'id',
            'email',
            'phone',
            'last_name',
            'first_name',
            'middle_name',
            'requester_kind',
            'roles',
        )
        read_only_fields = fields

    @extend_schema_field(serializers.ListField(child=serializers.ChoiceField(choices=list(ROLE_NAME_TO_VALUE))))
    def get_roles(self, obj: User) -> list[str]:
        return [User.Role(obj.role).name]

    def to_representation(self, instance: User) -> dict:
        data = super().to_representation(instance)
        if not data.get('phone'):
            data['phone'] = None
        if not data.get('middle_name'):
            data['middle_name'] = None
        return data


class UserAdminSerializer(MeSerializer):
    class Meta(MeSerializer.Meta):
        fields = (*MeSerializer.Meta.fields, 'username', 'is_active')
        read_only_fields = fields


@extend_schema_field(serializers.ChoiceField(choices=list(ROLE_NAME_TO_VALUE)))
class RoleNameField(serializers.CharField):
    def to_internal_value(self, value):
        name = super().to_internal_value(value)
        if name not in ROLE_NAME_TO_VALUE:
            raise serializers.ValidationError('Недопустимая роль.')
        return ROLE_NAME_TO_VALUE[name]


class UserRoleSerializer(serializers.Serializer):
    role = RoleNameField()

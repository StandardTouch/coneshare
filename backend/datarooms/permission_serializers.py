from django.utils.text import slugify
from rest_framework import serializers

from .models import DataroomPermissionGroup
from .permission_catalog import (
    ALL_PERMISSION_KEYS,
    PERMISSION_GROUPS_UI,
    PERMISSION_LABELS,
    SCOPED_PERMISSION_KEYS,
    normalize_permission_map,
)
from .permission_groups import _write_group_items


class DataroomPermissionGroupSerializer(serializers.ModelSerializer):
    permissions = serializers.DictField(required=False)

    class Meta:
        model = DataroomPermissionGroup
        fields = [
            'id',
            'name',
            'slug',
            'description',
            'is_system',
            'permissions',
            'created_at',
            'updated_at',
        ]
        read_only_fields = ['id', 'slug', 'is_system', 'created_at', 'updated_at']

    def to_representation(self, instance):
        data = super().to_representation(instance)
        data['permissions'] = instance.permission_map()
        data['permission_groups'] = [
            {
                'id': group['id'],
                'label': group['label'],
                'items': [
                    {
                        'key': key,
                        'label': PERMISSION_LABELS.get(key, key),
                        'scoped': key in SCOPED_PERMISSION_KEYS,
                    }
                    for key in group['keys']
                ],
            }
            for group in PERMISSION_GROUPS_UI
        ]
        return data

    def validate_permissions(self, value):
        if value is None:
            return value
        unknown = set(value.keys()) - set(ALL_PERMISSION_KEYS)
        if unknown:
            raise serializers.ValidationError(f"Unknown permission keys: {', '.join(sorted(unknown))}")
        return normalize_permission_map(value)

    def create(self, validated_data):
        permissions = validated_data.pop('permissions', None)
        request = self.context['request']
        name = validated_data['name'].strip()
        slug_base = slugify(name) or 'group'
        slug = slug_base
        suffix = 2
        while DataroomPermissionGroup.objects.filter(
            organization=request.user.organization,
            slug=slug,
        ).exists():
            slug = f'{slug_base}-{suffix}'
            suffix += 1
        group = DataroomPermissionGroup.objects.create(
            organization=request.user.organization,
            name=name,
            slug=slug,
            description=validated_data.get('description', ''),
            is_system=False,
        )
        _write_group_items(group, permissions or {})
        return group

    def update(self, instance, validated_data):
        permissions = validated_data.pop('permissions', None)
        if 'name' in validated_data:
            instance.name = validated_data['name'].strip()
        if 'description' in validated_data:
            instance.description = validated_data.get('description', '')
        instance.save()
        if permissions is not None:
            _write_group_items(instance, permissions)
        return instance

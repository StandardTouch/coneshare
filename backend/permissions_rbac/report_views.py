"""Per-user dataroom access report for Super Admin."""
from __future__ import annotations

import csv
import io
from typing import Any, Dict, List

from django.contrib.auth import get_user_model
from django.db.models import Q
from django.http import HttpResponse
from rest_framework.response import Response
from rest_framework.views import APIView

from core.permissions import IsAdmin
from datarooms.models import Dataroom, DataroomCollaborator
from permissions_rbac.catalogue import (
    PERMISSION_DEFINITIONS,
    REPORT_ACTION_PERMISSIONS,
    REPORT_ACTION_DELETE,
    REPORT_ACTION_DOWNLOAD,
    REPORT_ACTION_SHARE,
    REPORT_ACTION_UPLOAD,
    REPORT_ACTION_VIEW,
)
from permissions_rbac.models import UserRoleAssignment
from permissions_rbac.services import get_effective_grants_for_dataroom, user_is_super_admin

User = get_user_model()


def _summary_actions(grants: Dict[str, str]) -> Dict[str, bool]:
    def has_any(codenames):
        return any(c in grants for c in codenames)

    return {
        REPORT_ACTION_VIEW: has_any(REPORT_ACTION_PERMISSIONS[REPORT_ACTION_VIEW]),
        REPORT_ACTION_DOWNLOAD: has_any(REPORT_ACTION_PERMISSIONS[REPORT_ACTION_DOWNLOAD]),
        REPORT_ACTION_UPLOAD: has_any(REPORT_ACTION_PERMISSIONS[REPORT_ACTION_UPLOAD]),
        REPORT_ACTION_DELETE: has_any(REPORT_ACTION_PERMISSIONS[REPORT_ACTION_DELETE]),
        REPORT_ACTION_SHARE: has_any(REPORT_ACTION_PERMISSIONS[REPORT_ACTION_SHARE]),
    }


def _permission_labels(grants: Dict[str, str]) -> List[str]:
    labels = []
    for codename in sorted(grants.keys()):
        definition = PERMISSION_DEFINITIONS.get(codename)
        labels.append(definition.label if definition else codename)
    return labels


def build_user_access_report(organization, user_filter=None, dataroom_filter=None, role_filter=None) -> List[Dict[str, Any]]:
    users = User.objects.filter(organization=organization).order_by('name', 'email')
    if user_filter:
        users = users.filter(
            Q(name__icontains=user_filter) | Q(email__icontains=user_filter)
        )

    datarooms = Dataroom.objects.filter(organization=organization)
    if dataroom_filter:
        datarooms = datarooms.filter(name__icontains=dataroom_filter)

    org_assignments = {
        str(row.user_id): row
        for row in UserRoleAssignment.objects.filter(
            user__organization=organization,
            dataroom__isnull=True,
        ).select_related('role', 'user')
    }
    assignment_rows = list(
        UserRoleAssignment.objects.filter(user__organization=organization)
        .select_related('role', 'user', 'dataroom')
    )
    assignments_by_user: Dict[str, Dict[str, Any]] = {}
    for row in assignment_rows:
        uid = str(row.user_id)
        assignments_by_user.setdefault(uid, {'org': [], 'rooms': {}})
        if row.dataroom_id is None:
            assignments_by_user[uid]['org'].append(row.role)
        else:
            assignments_by_user[uid]['rooms'].setdefault(str(row.dataroom_id), []).append(row.role)

    rows: List[Dict[str, Any]] = []
    for user in users:
        uid = str(user.id)
        accessible_rooms = []
        if user_is_super_admin(user):
            accessible_rooms = list(datarooms)
        else:
            collab_ids = set(
                DataroomCollaborator.objects.filter(user=user).values_list('dataroom_id', flat=True)
            )
            owned = Dataroom.objects.filter(organization=organization, created_by=user)
            accessible_rooms = list(
                datarooms.filter(Q(id__in=collab_ids) | Q(created_by=user)).distinct()
            )

        if not accessible_rooms:
            rows.append(
                {
                    'user_id': uid,
                    'name': user.name or '',
                    'email': user.email,
                    'dataroom_id': None,
                    'dataroom_name': None,
                    'roles': [],
                    'effective_summary': {},
                    'permission_labels': [],
                }
            )
            continue

        for room in accessible_rooms:
            if role_filter:
                user_assign = assignments_by_user.get(uid, {'org': [], 'rooms': {}})
                room_roles = user_assign['rooms'].get(str(room.id), [])
                all_roles = list(user_assign['org']) + room_roles
                if not any(role_filter.lower() in r.slug.lower() or role_filter.lower() in r.name.lower() for r in all_roles):
                    if not user_is_super_admin(user):
                        continue

            grants = get_effective_grants_for_dataroom(user, room)
            user_assign = assignments_by_user.get(uid, {'org': [], 'rooms': {}})
            role_entries = []
            for role in user_assign.get('org', []):
                role_entries.append(
                    {'id': str(role.id), 'name': role.name, 'slug': role.slug, 'scope': 'all_datarooms'}
                )
            for role in user_assign.get('rooms', {}).get(str(room.id), []):
                role_entries.append(
                    {'id': str(role.id), 'name': role.name, 'slug': role.slug, 'scope': 'dataroom'}
                )
            if user_is_super_admin(user) and room.created_by_id != user.id:
                role_entries.insert(
                    0,
                    {'id': '', 'name': 'Super Admin', 'slug': 'super_admin', 'scope': 'all_datarooms'},
                )

            rows.append(
                {
                    'user_id': uid,
                    'name': user.name or '',
                    'email': user.email,
                    'dataroom_id': str(room.id),
                    'dataroom_name': room.name,
                    'roles': role_entries,
                    'effective_summary': _summary_actions(grants),
                    'permission_labels': _permission_labels(grants),
                }
            )

    return rows


class AdminUserAccessReportView(APIView):
    permission_classes = [IsAdmin]

    def get(self, request):
        org = request.user.organization
        user_q = (request.query_params.get('user') or '').strip()
        dataroom_q = (request.query_params.get('dataroom') or '').strip()
        role_q = (request.query_params.get('role') or '').strip()
        export = (request.query_params.get('export') or '').lower() == 'csv'

        rows = build_user_access_report(org, user_q, dataroom_q, role_q)

        if export:
            buffer = io.StringIO()
            writer = csv.writer(buffer)
            writer.writerow(
                [
                    'name',
                    'email',
                    'dataroom',
                    'roles',
                    'view',
                    'download',
                    'upload',
                    'delete',
                    'share',
                    'permissions_detail',
                ]
            )
            for row in rows:
                role_str = '; '.join(
                    f"{r['name']} ({r['scope']})" for r in row.get('roles') or []
                )
                summary = row.get('effective_summary') or {}
                writer.writerow(
                    [
                        row['name'],
                        row['email'],
                        row.get('dataroom_name') or '',
                        role_str,
                        summary.get(REPORT_ACTION_VIEW, False),
                        summary.get(REPORT_ACTION_DOWNLOAD, False),
                        summary.get(REPORT_ACTION_UPLOAD, False),
                        summary.get(REPORT_ACTION_DELETE, False),
                        summary.get(REPORT_ACTION_SHARE, False),
                        '; '.join(row.get('permission_labels') or []),
                    ]
                )
            response = HttpResponse(buffer.getvalue(), content_type='text/csv')
            response['Content-Disposition'] = 'attachment; filename="user-access-report.csv"'
            return response

        return Response({'results': rows, 'count': len(rows)})
"""10:00 / 16:00 digests (Bizloop Task Workflow & Coordination System)."""

from collections import defaultdict
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.db.models import Q
from django.utils import timezone

from core.models import Role
from delivery.models import Task

from .models import Notification
from .telegram import escape

User = get_user_model()
PRIO = {'URGENT': '🔴', 'HIGH': '🟠', 'NORMAL': '🟢'}


def _line(t, now):
    due = ''
    if t.due_at:
        local = timezone.localtime(t.due_at)
        due = f' · due {local:%d/%m %H:%M}' + (' ⚠️ overdue' if t.due_at < now else '')
    prog = f' — {t.progress}%' if t.status == 'IN_PROGRESS' else ''
    return f'{PRIO.get(t.priority, "")} {escape(t.title)}{prog}{due}'


def personal_digest(user, slot_label, since):
    now = timezone.now()
    tasks = list(Task.objects.filter(assignee=user).filter(
        Q(status__in=Task.OPEN_STATUSES) | Q(status='DONE', completed_at__gte=since))
        .select_related('project').order_by('-priority', 'due_at'))
    if not tasks:
        return None
    by = defaultdict(list)
    for t in tasks:
        by[t.status].append(t)
    priority = [t for t in tasks if t.status in Task.OPEN_STATUSES and t.priority in ('URGENT', 'HIGH')]
    due_soon = [t for t in tasks if t.status in Task.OPEN_STATUSES and t.due_at and t.due_at <= now + timedelta(days=1)]
    parts = [f'<b>{slot_label} — Your Bizloop Task Update</b>']
    if priority:
        parts.append('<b>Priority</b>\n' + '\n'.join(_line(t, now) for t in priority[:10]))
    if by['IN_PROGRESS']:
        parts.append('<b>In Progress</b>\n' + '\n'.join(_line(t, now) for t in by['IN_PROGRESS'][:10]))
    pending = by['TODO'] + by['BACKLOG']
    if pending:
        parts.append('<b>Pending</b>\n' + '\n'.join(_line(t, now) for t in pending[:10]))
    if by['REVIEW']:
        parts.append('<b>In Review</b>\n' + '\n'.join(_line(t, now) for t in by['REVIEW'][:10]))
    if due_soon:
        parts.append('<b>Due within 24h</b>\n' + '\n'.join(_line(t, now) for t in due_soon[:10]))
    if by['BLOCKED']:
        parts.append('<b>Blocked</b>\n' + '\n'.join(f'⛔ {escape(t.title)}: {escape(t.blocker)}' for t in by['BLOCKED']))
    if by['DONE']:
        parts.append(f'<b>Completed since last update</b>\n' + '\n'.join(f'✅ {escape(t.title)}' for t in by['DONE'][:10]))
    return '\n\n'.join(parts)


def global_digest(slot_label, since, focus='ops'):
    """COO (ops) and HR (people) overview of every role's progress."""
    now = timezone.now()
    open_tasks = list(Task.objects.filter(status__in=Task.OPEN_STATUSES)
                      .select_related('assignee', 'assignee__profile', 'project'))
    done = list(Task.objects.filter(status='DONE', completed_at__gte=since).select_related('assignee'))
    new = [t for t in open_tasks if t.created_at >= since]
    title = 'Bizloop Operational Overview' if focus == 'ops' else 'Bizloop People & Workload Report'
    parts = [f'<b>{slot_label} — {title}</b>']

    by_branch = defaultdict(list)
    for t in open_tasks:
        by_branch[t.branch].append(t)
    if focus == 'ops':
        for branch, items in sorted(by_branch.items()):
            in_prog = [t for t in items if t.status == 'IN_PROGRESS']
            lines = [f'• {escape(t.title)} — {t.progress}% ({escape(t.assignee.get_full_name() or t.assignee.username)})'
                     for t in in_prog[:8]]
            parts.append(f'<b>{branch.title()}</b> · {len(items)} open\n' + ('\n'.join(lines) or '• nothing in progress'))
    else:
        load = defaultdict(lambda: {'open': 0, 'overdue': 0, 'blocked': 0, 'urgent': 0})
        for t in open_tasks:
            name = t.assignee.get_full_name() or t.assignee.username
            load[name]['open'] += 1
            load[name]['overdue'] += int(bool(t.due_at and t.due_at < now))
            load[name]['blocked'] += int(t.status == 'BLOCKED')
            load[name]['urgent'] += int(t.priority == 'URGENT')
        rows = sorted(load.items(), key=lambda kv: (-kv[1]['overdue'], -kv[1]['open']))
        parts.append('<b>Workload</b>\n' + '\n'.join(
            f'• {escape(n)}: {v["open"]} open, {v["overdue"]} overdue, {v["blocked"]} blocked'
            for n, v in rows[:25]) if rows else '<b>Workload</b>\n• no open tasks')
        idle_cut = now - timedelta(days=3)
        idle = (User.objects.filter(is_active=True, tasks__status__in=['TODO', 'IN_PROGRESS'])
                .exclude(tasks__updated_at__gte=idle_cut).distinct())
        names = [escape(u.get_full_name() or u.username) for u in idle[:15]]
        if names:
            parts.append('<b>No task updates in 3 days</b>\n' + '\n'.join(f'• {n}' for n in names))

    overdue = [t for t in open_tasks if t.due_at and t.due_at < now]
    if overdue:
        parts.append('<b>Delayed</b>\n' + '\n'.join(
            f'• {escape(t.title)} ({escape(t.assignee.get_full_name() or t.assignee.username)}) — due '
            f'{timezone.localtime(t.due_at):%d/%m}' for t in overdue[:15]))
    blocked = [t for t in open_tasks if t.status == 'BLOCKED']
    parts.append('<b>Blockers</b>\n' + ('\n'.join(f'⛔ {escape(t.title)}: {escape(t.blocker)}' for t in blocked[:15])
                                        or '• None'))
    if done:
        parts.append('<b>Completed</b>\n' + '\n'.join(f'✅ {escape(t.title)}' for t in done[:15]))
    if new:
        parts.append('<b>New Tasks</b>\n' + '\n'.join(f'• {escape(t.title)}' for t in new[:15]))
    if focus == 'ops':
        actions = [f'Unblock: {escape(t.title)}' for t in blocked[:5]] + \
                  [f'Follow up delayed: {escape(t.title)}' for t in overdue[:5]]
        parts.append('<b>Required COO Action</b>\n' + ('\n'.join(f'• {a}' for a in actions) or '• None'))
    return '\n\n'.join(parts)


def build_digests(slot_label, since):
    """Create digest notifications for every active user. Returns how many were created."""
    created = 0
    users = User.objects.filter(is_active=True).select_related('profile')
    for u in users:
        role = getattr(getattr(u, 'profile', None), 'role', None)
        if role == Role.COO:
            body = global_digest(slot_label, since, 'ops')
            mine = personal_digest(u, slot_label, since)
            if mine:
                body = mine + '\n\n—\n\n' + body
        elif role == Role.HR:
            body = global_digest(slot_label, since, 'people')
        else:
            body = personal_digest(u, slot_label, since)
        if body:
            Notification.objects.create(user=u, kind=Notification.Kind.DIGEST, title=f'{slot_label} task update',
                                        body=body, link='/tasks', read=False)
            created += 1
    return created

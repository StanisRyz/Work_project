"""Named workflow scope, shared by permissions, queues and recipients."""

from collections import defaultdict
from dataclasses import dataclass

from django.contrib.auth import get_user_model
from django.db import connection
from django.db.models import Exists, F, OuterRef, Q

from . import workshops
from .models import ActDefect, ActHistoryEvent, ActWorkflowResponsibility, ActWorkflowRouting


Scope = ActWorkflowResponsibility.Scope
KO_BY_WORKSHOP = {
    workshops.MP_SHOP: Scope.KO_MP,
    workshops.PIR_SHOP: Scope.KO_PIR,
    workshops.LAB_SHOP: Scope.KO_LAB,
    workshops.TR_SHOP: Scope.KO_TR,
}
TO_BY_WORKSHOP = {
    workshops.MP_SHOP: Scope.TO_MP,
    workshops.PIR_SHOP: Scope.TO_PIR,
    workshops.RL_SHOP: Scope.TO_RL,
    workshops.LAB_SHOP: Scope.TO_LAB,
    workshops.TR_SHOP: Scope.TO_TR,
}
# Existing installations can start each additional route independently.
OPTIONAL_ROUTES = {
    code: (KO_BY_WORKSHOP[code], TO_BY_WORKSHOP[code])
    for code in (workshops.LAB_SHOP, workshops.TR_SHOP)
}
STAGE_BY_STATUS = {
    'KO_REVIEW': 'KO_REVIEW',
    'TO_ANALYSIS': 'TO_ANALYSIS',
    'OTK_REVIEW': 'OTK_REVIEW',
}
ROUTED_STATUSES = (*STAGE_BY_STATUS, 'CREATED_OTK')


def routing_settings(*, shared=False, exclusive=False):
    """Read the switch or lock it before taking an act or account row lock.

    PostgreSQL permits unrelated act transitions to share the configuration
    lock. An admin update takes an exclusive lock, so a transition either
    commits using the previous assignments or starts with the new ones.
    SQLite's transaction already gives writes the database lock.
    """
    queryset = ActWorkflowRouting.objects.filter(pk=1)
    if exclusive:
        return queryset.select_for_update().first()
    if shared and connection.vendor == 'postgresql':
        table = connection.ops.quote_name(ActWorkflowRouting._meta.db_table)
        with connection.cursor() as cursor:
            cursor.execute(f'SELECT id FROM {table} WHERE id = %s FOR SHARE', [1])
    return queryset.first()


def load_routing(*, shared=False):
    settings = routing_settings(shared=shared)
    if not settings or not settings.enabled:
        return None
    return NamedActRouting.from_database()


def routing_for_act(act):
    if '_named_act_routing' not in act.__dict__:
        act._named_act_routing = load_routing()
    return act._named_act_routing


def missing_route_message(act, policy):
    """Check both stages before sending a draft or rerouting live work."""
    for code in {defect.workshop for defect in act.defects.all()}:
        if code not in OPTIONAL_ROUTES:
            continue
        if policy is None and code == workshops.TR_SHOP:
            continue  # ТР already has workshop roles.
        scopes = OPTIONAL_ROUTES[code]
        if policy is None or any(not policy.assignees.get(scope) for scope in scopes):
            label = workshops.get_profile(code).label
            return (
                f'Для «{label}» не настроен маршрут. Попросите администратора назначить '
                'ответственных за решение и анализ и включить именные назначения.'
            )
    return ''


def journal_user_ids(act):
    """Additional task assignees only. The journal is not a workflow stage."""
    if not any(defect.workshop == workshops.LAB_SHOP for defect in act.defects.all()):
        return set()
    policy = routing_for_act(act)
    if not policy:
        return set()
    from .permissions import lab_journal_profiles

    assigned = policy.assignees.get(Scope.JOURNAL_LAB, ())
    return set(lab_journal_profiles().filter(user_id__in=assigned).values_list('user_id', flat=True))


def is_returned_otk(act):
    return bool(act.ko_round) or act.history_events.filter(
        event_type=ActHistoryEvent.EventType.RETURNED_TO_OTK,
    ).exists()


def returned_otk_q():
    returned = ActHistoryEvent.objects.filter(
        act_id=OuterRef('pk'), event_type=ActHistoryEvent.EventType.RETURNED_TO_OTK,
    )
    return Q(ko_round__gt=0) | Q(Exists(returned))


def current_stage(act):
    code = act.status.code
    if code == 'CREATED_OTK' and is_returned_otk(act):
        return 'OTK_REWORK'
    return STAGE_BY_STATUS.get(code)


def ko_scope(defect):
    return KO_BY_WORKSHOP.get(defect.workshop, Scope.KO_LEGACY)


def rl_only_filter():
    defects = ActDefect.objects.filter(act_id=OuterRef('pk'))
    return Q(Exists(defects.filter(workshop=workshops.RL_SHOP))) & ~Q(
        Exists(defects.exclude(workshop=workshops.RL_SHOP))
    )


def resolved_this_round(defect, act):
    return bool(act.ko_round and defect.ko_round == act.ko_round and defect.ko_decision)


def to_scope(act):
    workshops_on_act = {defect.workshop for defect in act.defects.all()}
    if len(workshops_on_act) == 1:
        return TO_BY_WORKSHOP.get(next(iter(workshops_on_act)), Scope.TO_MIXED)
    return Scope.TO_MIXED


@dataclass
class NamedActRouting:
    assignees: dict

    @classmethod
    def from_database(cls):
        assignments = ActWorkflowResponsibility.objects.filter(
            profile__is_active=True, profile__user__is_active=True,
        ).values_list('scope', 'profile__user_id')
        assignees = defaultdict(set)
        for scope, user_id in assignments:
            assignees[scope].add(user_id)
        return cls(dict(assignees))

    def scopes_for(self, user):
        if not getattr(user, 'is_authenticated', False) or not user.is_active:
            return set()
        return {scope for scope, ids in self.assignees.items() if user.pk in ids}

    def scopes_for_stage(self, act, stage):
        if stage == 'KO_REVIEW':
            defects = list(act.defects.all())
            if not defects:
                return {Scope.KO_LEGACY}
            pending = [defect for defect in defects if not resolved_this_round(defect, act)]
            if {defect.workshop for defect in defects} == {workshops.RL_SHOP}:
                return {Scope.KO_RL} if pending and not act.legacy_combined_to else set()
            return {ko_scope(defect) for defect in pending}
        if stage == 'TO_ANALYSIS':
            return {to_scope(act)}
        if stage in ('OTK_REWORK', 'OTK_REVIEW'):
            return {Scope(stage)}
        return set()

    def user_ids(self, act, stage):
        return set().union(*(self.assignees.get(scope, set()) for scope in self.scopes_for_stage(act, stage)))

    def users(self, act, stage):
        return get_user_model().objects.select_related('userprofile__department').filter(
            pk__in=self.user_ids(act, stage),
        ).order_by('pk')

    def can_work(self, act, stage, user):
        return bool(
            getattr(user, 'is_authenticated', False)
            and user.is_active
            and user.pk in self.user_ids(act, stage)
        )


def enabled_filter():
    # The switch is part of the registry query, including the global header
    # count, so pages outside Acts do not need a separate lookup.
    return Q(Exists(ActWorkflowRouting.objects.filter(pk=1, enabled=True)))


def work_filter(user):
    """SQL version of the same scope rules, evaluated inside a registry query."""
    if not getattr(user, 'is_authenticated', False) or not user.is_active:
        return Q(pk__in=[])
    assignments = ActWorkflowResponsibility.objects.filter(
        profile__user_id=user.pk, profile__is_active=True, profile__user__is_active=True,
    )

    def owns(scope):
        return Q(Exists(assignments.filter(scope=scope)))

    condition = (
        (Q(status__code='CREATED_OTK') & returned_otk_q() & owns(Scope.OTK_REWORK))
        | (Q(status__code='OTK_REVIEW') & owns(Scope.OTK_REVIEW))
    )
    defects = ActDefect.objects.filter(act_id=OuterRef('pk'))
    pending = defects.exclude(
        act__ko_round__gt=0, ko_round=F('act__ko_round'), ko_decision__gt='',
    )
    ko_condition = owns(Scope.KO_LEGACY) & (
        Q(~Exists(defects)) | Q(Exists(pending.exclude(workshop__in=KO_BY_WORKSHOP)))
    )
    for workshop, scope in KO_BY_WORKSHOP.items():
        ko_condition |= owns(scope) & Q(Exists(pending.filter(workshop=workshop)))
    rl_only = rl_only_filter()
    rl_decision = rl_only & Q(legacy_combined_to=False) & owns(Scope.KO_RL) & Q(Exists(pending))
    condition |= Q(status__code='KO_REVIEW') & ((~rl_only & ko_condition) | rl_decision)

    to_condition = Q(pk__in=[])
    single_workshop = Q(pk__in=[])
    for workshop, scope in TO_BY_WORKSHOP.items():
        homogeneous = Q(Exists(defects.filter(workshop=workshop))) & Q(
            ~Exists(defects.exclude(workshop=workshop))
        )
        single_workshop |= homogeneous
        to_condition |= owns(scope) & homogeneous
    to_condition |= owns(Scope.TO_MIXED) & ~single_workshop
    return condition | (Q(status__code='TO_ANALYSIS') & to_condition)


def workflow_users(act, stage, *, pending=False):
    """Recipients of one existing route stage in either installation mode."""
    policy = routing_for_act(act)
    if policy is not None:
        return policy.users(act, stage)

    from accounts.models import UserProfile
    from tasks.services import active_users_for_role, active_users_for_roles

    from .permissions import creator_is_eligible_otk, ko_roles_for_act, pending_ko_roles, to_roles_for_act

    if stage == 'KO_REVIEW':
        return active_users_for_roles(pending_ko_roles(act) if pending else ko_roles_for_act(act))
    if stage == 'TO_ANALYSIS':
        return active_users_for_roles(to_roles_for_act(act))
    if stage == 'OTK_REWORK' and creator_is_eligible_otk(act):
        return [act.created_by]
    if stage in ('OTK_REWORK', 'OTK_REVIEW'):
        return active_users_for_role(UserProfile.Role.OTK)
    return []

from enum import StrEnum


class Role(StrEnum):
    ADMIN = "ADMIN"
    RESEARCHER = "RESEARCHER"
    REVIEWER = "REVIEWER"
    VIEWER = "VIEWER"


class AccountStatus(StrEnum):
    PENDING = "PENDING"
    ACTIVE = "ACTIVE"
    SUSPENDED = "SUSPENDED"
    DEACTIVATED = "DEACTIVATED"


class Permission(StrEnum):
    STUDY_READ = "STUDY_READ"
    RESEARCH_CREATE = "RESEARCH_CREATE"
    REVIEW_READ = "REVIEW_READ"
    REVIEW_WRITE = "REVIEW_WRITE"
    OPERATION_WRITE = "OPERATION_WRITE"
    USER_MANAGE = "USER_MANAGE"
    AUDIT_READ = "AUDIT_READ"


ROLE_PERMISSIONS: dict[Role, frozenset[Permission]] = {
    Role.ADMIN: frozenset(Permission),
    Role.RESEARCHER: frozenset(
        {
            Permission.STUDY_READ,
            Permission.RESEARCH_CREATE,
            Permission.REVIEW_READ,
            Permission.OPERATION_WRITE,
        }
    ),
    Role.REVIEWER: frozenset(
        {
            Permission.STUDY_READ,
            Permission.REVIEW_READ,
            Permission.REVIEW_WRITE,
            Permission.OPERATION_WRITE,
        }
    ),
    Role.VIEWER: frozenset({Permission.STUDY_READ, Permission.REVIEW_READ}),
}


def role_has_permission(role: str, permission: Permission) -> bool:
    try:
        return permission in ROLE_PERMISSIONS[Role(role)]
    except ValueError:
        return False

from typing import TypeVar, Any
from enum import StrEnum, unique

from pydantic import BaseModel, Field

T = TypeVar("T", bound="ConstantModel")


class ConstantModel(BaseModel):
    """
    Container for a single entity Constant record.
    """

    name: str = Field(..., frozen=True)
    description: str | None = Field(default="")
    values: dict[str, Any] = Field(default={})


@unique
class ModelActions(StrEnum):
    CREATE = "create"  # create a new resource
    UPDATE = "update"  # update an existing resource
    EDIT = "edit"  # edit an existing resource
    DESTROY = "destroy"  # destroy an existing resource
    DELETE = "delete"  # delete an existing resource
    REJECT = "reject"  # reject modification of an existing resource
    APPROVE = "approve"
    EXECUTE = "execute"
    RETRY = "retry"
    RECREATE = "recreate"
    SYNC = "sync"
    DRYRUN = "dryrun"
    DRYRUN_WITH_TEMP_STATE = "dryrun_with_temp_state"
    CHECK_DRIFT = "check_drift"  # compare the real infrastructure with the state, no changes are made
    DISABLE = "disable"
    ENABLE = "enable"
    DOWNLOAD = "download"
    CASCADE_DESTROY = "cascade_destroy"
    CASCADE_DRYRUN = "cascade_dryrun"
    CASCADE_EXECUTE = "cascade_execute"
    BUILD = "build"
    REMOVE_ACCESS = "remove_access"  # remove a user's policies, ownerships, subscriptions and tokens


@unique
class ModelStatus(StrEnum):
    QUEUED = "queued"
    IN_PROGRESS = "in_progress"
    DONE = "done"
    ERROR = "error"
    CANCELLED = "cancelled"
    UNKNOWN = "unknown"
    APPROVAL_PENDING = "approval_pending"
    PENDING = "pending"
    REJECTED = "rejected"
    READY = "ready"
    ENABLED = "enabled"
    DISABLED = "disabled"


@unique
class ModelState(StrEnum):
    PROVISION = "provision"
    PROVISIONED = "provisioned"
    DESTROY = "destroy"
    DESTROYED = "destroyed"


@unique
class DriftStatus(StrEnum):
    UNKNOWN = "unknown"  # outdated by a failed apply; checked first once the resource is DONE again
    IN_SYNC = "in_sync"
    DRIFTED = "drifted"
    ERROR = "error"  # no check succeeded yet, the last one failed


@unique
class WorkflowAction(StrEnum):
    CREATE = "create"
    DESTROY = "destroy"
    PLAN = "plan"
    APPLY = "apply"


@unique
class EventType(StrEnum):
    UPDATE = "update"
    EXECUTE = "execute"
    APPROVAL_REQUIRED = "approval_required"
    APPROVAL_RESULT = "approval_result"
    DRIFT_DETECTED = "drift_detected"
    DRIFT_UPDATED = "drift_updated"  # the drift result of a resource changed, the body holds only the drift


@unique
class VersionLifecycleState(StrEnum):
    PREVIEW = "preview"
    ACTIVE = "active"
    DEPRECATED = "deprecated"
    UNKNOWN = "unknown"
    ARCHIVED = "archived"

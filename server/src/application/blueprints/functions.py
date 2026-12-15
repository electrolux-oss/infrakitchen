from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from application.resources.schema import PATTERN_PLACEHOLDER_RE
from core.constants.model import ModelActions, ModelStatus
from core.users.functions import user_api_permission
from core.users.model import UserDTO

from .model import BlueprintNode


async def get_blueprint_actions(requester: UserDTO, status: ModelStatus | str) -> list[str]:
    """Get all actions available for a blueprint based on user permissions and blueprint status."""
    apis = await user_api_permission(requester, "blueprint")
    if not apis:
        return []
    requester_permissions = [apis["api:blueprint"]]

    if "write" not in requester_permissions and "admin" not in requester_permissions:
        return []

    if "admin" not in requester_permissions:
        return []

    actions: list[str] = []

    if status == ModelStatus.ENABLED:
        actions.append(ModelActions.EDIT)
        actions.append(ModelActions.DISABLE)
    if status == ModelStatus.DISABLED:
        actions.append(ModelActions.DELETE)
        actions.append(ModelActions.ENABLE)

    return actions


def node_labels(nodes: Iterable[BlueprintNode]) -> dict[UUID, str]:
    """
    Names of the nodes as the editor, the run page and the workflow show them: the node label,
    else the template name, numbered from the second copy on ('Redis', 'Redis (2)', ...).
    """
    copies: dict[UUID, int] = defaultdict(int)
    labels: dict[UUID, str] = {}
    for node in nodes:
        copies[node.template_id] += 1
        index = copies[node.template_id]
        labels[node.node_id] = node.label or (f"{node.template.name} ({index})" if index > 1 else node.template.name)
    return labels


# Text of a name, and for each placeholder filled during the run its name and where its value comes from
NameKey = tuple[str | tuple[str, str], ...]


@dataclass(frozen=True)
class NamePreview:
    """A resource name as far as it is known before the run."""

    # Equal keys mean equal names
    key: NameKey
    # The name with the placeholders filled during the run left as {name}
    display: str

    @property
    def resolved(self) -> bool:
        return all(isinstance(part, str) for part in self.key)


def preview_resource_name(
    pattern: str, values: dict[str, Any], sources: dict[str, str], parent_key: str
) -> NamePreview:
    """
    :param values: variable and dependency config values known before the run
    :param sources: where wired placeholders come from, by placeholder name
    :param parent_key: identifies the parents, where any other placeholder is filled from
    """
    key: list[str | tuple[str, str]] = []
    display: list[str] = []

    def add_text(text: str) -> None:
        display.append(text)
        if key and isinstance(key[-1], str):
            key[-1] += text
        else:
            key.append(text)

    position = 0
    for match in PATTERN_PLACEHOLDER_RE.finditer(pattern):
        add_text(pattern[position : match.start()])
        name = match.group(1)
        if name not in sources and values.get(name) is not None:
            add_text(str(values[name]))
        else:
            key.append((name, sources.get(name, parent_key)))
            display.append(match.group(0))
        position = match.end()
    add_text(pattern[position:])
    return NamePreview(key=tuple(key), display="".join(display))

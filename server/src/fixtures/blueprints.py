from typing import Literal, NotRequired, TypedDict
import uuid

from lorem import get_sentence
from sqlalchemy.ext.asyncio import AsyncSession

from application.blueprints.dependencies import get_blueprint_service
from application.blueprints.schema import BlueprintConfiguration, BlueprintConstant, BlueprintCreate, BlueprintNode
from application.templates.dependencies import get_template_service
from application.workflows.schema import WiringRule
from core.users.model import UserDTO
from fixtures.catalog import TEMPLATES_BY_KEY


def template_key(node: str) -> str:
    """
    Blueprint nodes are named by template key. Further copies of a template add a suffix after a colon,
    such as "redis:sessions": the first copy uses the template id as node id, the others a new one.
    """
    return node.split(":", 1)[0]


class WiringFixture(TypedDict):
    # Node keys
    source_template: str
    source_output: str
    target_template: str
    target_variable: str
    source_type: NotRequired[Literal["output", "dependency_config"]]
    target_type: NotRequired[Literal["variable", "dependency_config"]]


class ConstantFixture(TypedDict):
    name: str
    type: NotRequired[Literal["string", "number"]]


class ConstantWiringFixture(TypedDict):
    constant: str
    target_template: str
    target_variable: str
    target_type: NotRequired[Literal["variable", "dependency_config"]]


class BlueprintFixture(TypedDict):
    name: str
    description: str
    # Node keys, see template_key
    templates: list[str]
    # Names of nodes by node key; the others are named after their template
    node_labels: NotRequired[dict[str, str]]
    external_templates: NotRequired[list[str]]
    wiring: NotRequired[list[WiringFixture]]
    constants: NotRequired[list[ConstantFixture]]
    constant_wiring: NotRequired[list[ConstantWiringFixture]]
    labels: list[str]


def config_wires(source_template: str, target_templates: list[str]) -> list[WiringFixture]:
    """Wire each required dependency config of the source to the same named input of the targets."""
    source = TEMPLATES_BY_KEY[template_key(source_template)]
    return [
        {
            "source_template": source_template,
            "source_output": config,
            "source_type": "dependency_config",
            "target_template": target,
            "target_variable": config,
        }
        for config in source.required_configuration_variables
        for target in target_templates
        if config in {v.name for v in TEMPLATES_BY_KEY[template_key(target)].variables}
    ]


def output_wires(source: str, target: str, outputs: dict[str, str]) -> list[WiringFixture]:
    """Wire outputs of the source node to inputs of the target node, given as {output: variable}."""
    return [
        {"source_template": source, "source_output": output, "target_template": target, "target_variable": variable}
        for output, variable in outputs.items()
    ]


def vpc_wires(vpc: str, target: str) -> list[WiringFixture]:
    return output_wires(vpc, target, {"vpc_id": "vpc_id", "vpc_owner_id": "account"})


# vpc -> eks, rds and redis; eks -> namespace -> service account -> credentials for rds and redis;
# the abstract service names the service account through its required dependency config
PLATFORM_TEMPLATES = [
    "service",
    "vpc",
    "eks",
    "rds_postgres",
    "redis",
    "eks_namespace",
    "eks_service_account",
    "redis_iam",
    "rds_postgres_credentials",
]


CACHE_TEMPLATES = ["vpc", "redis", "redis:sessions", "vpc:secondary", "redis:secondary"]


blueprint_fixtures: list[BlueprintFixture] = [
    {
        "name": "Service Platform",
        "description": get_sentence(),
        "templates": PLATFORM_TEMPLATES,
        # Parents that are not part of the blueprint are pinned as external inputs:
        # vpc -> environment, service -> organization
        "external_templates": ["environment", "organization"],
        "wiring": [
            {
                "source_template": "vpc",
                "source_output": "vpc_id",
                "target_template": "eks",
                "target_variable": "vpc_id",
            },
            {
                "source_template": "vpc",
                "source_output": "vpc_owner_id",
                "target_template": "eks",
                "target_variable": "account",
            },
            {
                "source_template": "vpc",
                "source_output": "vpc_id",
                "target_template": "rds_postgres",
                "target_variable": "vpc_id",
            },
            {
                "source_template": "vpc",
                "source_output": "vpc_owner_id",
                "target_template": "rds_postgres",
                "target_variable": "account",
            },
            {
                "source_template": "vpc",
                "source_output": "vpc_id",
                "target_template": "redis",
                "target_variable": "vpc_id",
            },
            {
                "source_template": "vpc",
                "source_output": "vpc_owner_id",
                "target_template": "redis",
                "target_variable": "account",
            },
            {
                "source_template": "vpc",
                "source_output": "vpc_owner_id",
                "target_template": "eks_namespace",
                "target_variable": "account",
            },
            {
                "source_template": "vpc",
                "source_output": "vpc_owner_id",
                "target_template": "eks_service_account",
                "target_variable": "account",
            },
            {
                "source_template": "vpc",
                "source_output": "vpc_owner_id",
                "target_template": "redis_iam",
                "target_variable": "account",
            },
            {
                "source_template": "vpc",
                "source_output": "vpc_owner_id",
                "target_template": "rds_postgres_credentials",
                "target_variable": "account",
            },
            {
                "source_template": "eks",
                "source_output": "cluster_name",
                "target_template": "eks_namespace",
                "target_variable": "cluster_name",
            },
            {
                "source_template": "eks_namespace",
                "source_output": "cluster_name",
                "target_template": "eks_service_account",
                "target_variable": "cluster_name",
            },
            {
                "source_template": "eks_namespace",
                "source_output": "namespace",
                "target_template": "eks_service_account",
                "target_variable": "namespace",
            },
            {
                "source_template": "eks",
                "source_output": "oidc_provider_arn",
                "target_template": "eks_service_account",
                "target_variable": "oidc_provider_arn",
            },
            {
                "source_template": "eks",
                "source_output": "oidc_issuer_url",
                "target_template": "eks_service_account",
                "target_variable": "oidc_issuer_url",
            },
            {
                "source_template": "redis",
                "source_output": "cluster_arn",
                "target_template": "redis_iam",
                "target_variable": "cluster_arn",
            },
            {
                "source_template": "redis",
                "source_output": "iam_user_arn",
                "target_template": "redis_iam",
                "target_variable": "iam_user_arn",
            },
            {
                "source_template": "redis",
                "source_output": "redis_primary_endpoint",
                "target_template": "redis_iam",
                "target_variable": "redis_primary_endpoint",
            },
            {
                "source_template": "service",
                "source_output": "service_name",
                "source_type": "dependency_config",
                "target_template": "eks_service_account",
                "target_variable": "service_account_name",
            },
            {
                "source_template": "eks_service_account",
                "source_output": "iam_role_name",
                "target_template": "redis_iam",
                "target_variable": "aws_iam_role_name",
            },
            {
                "source_template": "rds_postgres",
                "source_output": "db_instance_resource_id",
                "target_template": "rds_postgres_credentials",
                "target_variable": "db_instance_resource_id",
            },
            {
                "source_template": "rds_postgres",
                "source_output": "db_instance_address",
                "target_template": "rds_postgres_credentials",
                "target_variable": "db_instance_address",
            },
            {
                "source_template": "rds_postgres",
                "source_output": "db_instance_port",
                "target_template": "rds_postgres_credentials",
                "target_variable": "db_instance_port",
            },
            {
                "source_template": "rds_postgres",
                "source_output": "db_name",
                "target_template": "rds_postgres_credentials",
                "target_variable": "db_name",
            },
            {
                "source_template": "eks_service_account",
                "source_output": "iam_role_name",
                "target_template": "rds_postgres_credentials",
                "target_variable": "aws_iam_role_name",
            },
            # the region of the selected environment goes to every template with a region input
            *config_wires("environment", PLATFORM_TEMPLATES),
        ],
        "constants": [
            {"name": "name", "type": "string"},
            {"name": "user_prefix", "type": "string"},
            {"name": "namespace", "type": "string"},
            {"name": "service_name", "type": "string"},
            {"name": "policy_name", "type": "string"},
            {"name": "db_username", "type": "string"},
        ],
        "constant_wiring": [
            {"constant": "name", "target_template": "vpc", "target_variable": "name"},
            {"constant": "name", "target_template": "eks", "target_variable": "name"},
            {"constant": "name", "target_template": "rds_postgres", "target_variable": "name"},
            {"constant": "name", "target_template": "redis", "target_variable": "name"},
            {"constant": "user_prefix", "target_template": "redis", "target_variable": "user_prefix"},
            {"constant": "namespace", "target_template": "eks_namespace", "target_variable": "namespace"},
            {
                "constant": "service_name",
                "target_template": "service",
                "target_variable": "service_name",
                "target_type": "dependency_config",
            },
            {"constant": "policy_name", "target_template": "redis_iam", "target_variable": "policy_name"},
            {
                "constant": "policy_name",
                "target_template": "rds_postgres_credentials",
                "target_variable": "policy_name",
            },
            {
                "constant": "db_username",
                "target_template": "rds_postgres_credentials",
                "target_variable": "db_username",
            },
        ],
        "labels": ["vpc", "eks", "rds", "redis", "service_account", "iam_credentials"],
    },
    {
        "name": "Isolated Caches",
        "description": get_sentence(),
        # The same template used more than once: the primary VPC holds a cache and a sessions Redis,
        # the secondary VPC its own Redis. Each Redis copy gets its parent from the VPC copy wired into it.
        "templates": CACHE_TEMPLATES,
        "node_labels": {
            "redis:sessions": "Sessions Redis",
            "vpc:secondary": "Secondary VPC",
            "redis:secondary": "Secondary Redis",
        },
        "external_templates": ["environment"],
        "wiring": [
            *vpc_wires("vpc", "redis"),
            *vpc_wires("vpc", "redis:sessions"),
            *vpc_wires("vpc:secondary", "redis:secondary"),
            *config_wires("environment", CACHE_TEMPLATES),
        ],
        "constants": [
            {"name": "primary_name", "type": "string"},
            {"name": "secondary_name", "type": "string"},
            {"name": "sessions_name", "type": "string"},
            {"name": "user_prefix", "type": "string"},
        ],
        # Copies sharing a parent need different names: the two Redis copies of the primary VPC
        # and the two VPCs of the environment each get their own name constant
        "constant_wiring": [
            {"constant": "primary_name", "target_template": "vpc", "target_variable": "name"},
            {"constant": "primary_name", "target_template": "redis", "target_variable": "name"},
            {"constant": "sessions_name", "target_template": "redis:sessions", "target_variable": "name"},
            {"constant": "secondary_name", "target_template": "vpc:secondary", "target_variable": "name"},
            {"constant": "secondary_name", "target_template": "redis:secondary", "target_variable": "name"},
            *[
                ConstantWiringFixture(constant="user_prefix", target_template=redis, target_variable="user_prefix")
                for redis in ["redis", "redis:sessions", "redis:secondary"]
            ],
        ],
        "labels": ["vpc", "redis"],
    },
]


def build_blueprint(fixture: BlueprintFixture, template_ids: dict[str, uuid.UUID]) -> BlueprintCreate:
    def template_id(key: str) -> uuid.UUID:
        tid = template_ids.get(template_key(key))
        if tid is None:
            raise ValueError(f"Template '{key}' not found for blueprint fixtures")
        return tid

    # The first copy of a template uses the template id as node id, further copies a new one
    node_ids: dict[str, uuid.UUID] = {}
    for key in fixture["templates"]:
        tid = template_id(key)
        node_ids[key] = tid if tid not in node_ids.values() else uuid.uuid4()

    def node_id(key: str) -> uuid.UUID:
        if key not in node_ids:
            raise ValueError(f"Node '{key}' is not part of blueprint '{fixture['name']}'")
        return node_ids[key]

    def source_node_id(key: str) -> uuid.UUID:
        # External templates are wired by template id
        return node_ids.get(key) or template_id(key)

    constants = {
        c["name"]: BlueprintConstant(id=uuid.uuid4(), name=c["name"], type=c.get("type", "string"))
        for c in fixture.get("constants", [])
    }

    return BlueprintCreate(
        name=fixture["name"],
        description=fixture["description"],
        nodes=[
            BlueprintNode(
                node_id=node_id(key), template_id=template_id(key), label=fixture.get("node_labels", {}).get(key)
            )
            for key in fixture["templates"]
        ],
        external_template_ids=[template_id(t) for t in fixture.get("external_templates", [])],
        wiring=[
            WiringRule(
                source_template_id=template_id(w["source_template"]),
                source_node_id=source_node_id(w["source_template"]),
                source_output=w["source_output"],
                target_template_id=template_id(w["target_template"]),
                target_node_id=node_id(w["target_template"]),
                target_variable=w["target_variable"],
                source_type=w.get("source_type", "output"),
                target_type=w.get("target_type", "variable"),
            )
            for w in fixture.get("wiring", [])
        ],
        configuration=BlueprintConfiguration(
            constants=list(constants.values()),
            constant_wires=[
                # Constant wires use the constant id as source template and its name as output
                WiringRule(
                    source_template_id=constants[cw["constant"]].id,
                    source_node_id=constants[cw["constant"]].id,
                    source_output=cw["constant"],
                    target_template_id=template_id(cw["target_template"]),
                    target_node_id=node_id(cw["target_template"]),
                    target_variable=cw["target_variable"],
                    target_type=cw.get("target_type", "variable"),
                )
                for cw in fixture.get("constant_wiring", [])
            ],
        ),
        labels=fixture["labels"],
    )


async def insert_blueprints(session: AsyncSession, user: UserDTO):
    blueprint_service = get_blueprint_service(session=session)
    template_service = get_template_service(session=session)

    template_ids = {t.template: t.id for t in await template_service.get_all()}

    for fixture in blueprint_fixtures:
        if await blueprint_service.get_all(filter={"name": fixture["name"]}):
            continue

        _ = await blueprint_service.create_blueprint(build_blueprint(fixture, template_ids), user)
        await session.commit()

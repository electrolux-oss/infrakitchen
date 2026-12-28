import logging
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from application.executors.model import Executor
from application.observed_graph.dependencies import get_observed_graph_service
from application.resources.model import Resource
from core.feature_flags.model import FeatureFlag

logger = logging.getLogger(__name__)

_AWS_PROVIDER = 'provider["registry.opentofu.org/hashicorp/aws"]'
_K8S_PROVIDER = 'provider["registry.opentofu.org/hashicorp/kubernetes"]'


def _block(
    *,
    mode: str,
    rtype: str,
    name: str,
    provider: str = _AWS_PROVIDER,
    attributes: dict[str, Any] | None = None,
    dependencies: list[str] | None = None,
    identity: dict[str, Any] | None = None,
    instances: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    if instances is None:
        inst: dict[str, Any] = {
            "schema_version": 0,
            "attributes": attributes or {},
            "sensitive_attributes": [],
        }
        if dependencies:
            inst["dependencies"] = dependencies
        if identity is not None:
            inst["identity_schema_version"] = 0
            inst["identity"] = identity
        instances = [inst]
    return {
        "mode": mode,
        "type": rtype,
        "name": name,
        "provider": provider,
        "instances": instances,
    }


def _tfstate(blocks: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "version": 4,
        "terraform_version": "1.12.0",
        "serial": 1,
        "lineage": "00000000-0000-0000-0000-000000000000",
        "outputs": {},
        "resources": blocks,
    }


def _kv_map(items: list[Any] | None) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for item in items or []:
        if isinstance(item, dict) and "name" in item:
            out[str(item["name"])] = item.get("value")
    return out


def _vpc_arn(region: str, account: str, vpc_id: str) -> str:
    return f"arn:aws:ec2:{region}:{account}:vpc/{vpc_id}"


def _build_resource_state(
    template_key: str,
    outputs: dict[str, Any],
    variables: dict[str, Any],
    parent_outputs: dict[str, dict[str, Any]],
) -> dict[str, Any] | None:
    account = str(variables.get("account") or outputs.get("account") or "123456789012")
    region = str(variables.get("region") or "eu-north-1")

    match template_key:
        case "account":
            role_arn = outputs.get("cicd_admin_role_arn")
            if not role_arn:
                return None
            return _tfstate(
                [_block(mode="managed", rtype="aws_iam_role", name="cicd_admin", attributes={"arn": role_arn})]
            )

        case "vpc":
            vpc_id = outputs.get("vpc_id")
            if not vpc_id:
                return None
            blocks = [
                _block(
                    mode="managed",
                    rtype="aws_vpc",
                    name="this",
                    attributes={"id": vpc_id, "arn": _vpc_arn(region, account, str(vpc_id))},
                ),
            ]
            for tier in ("private", "public"):
                sids = outputs.get(f"{tier}_subnets") or []
                if isinstance(sids, list) and sids:
                    blocks.append(
                        _block(
                            mode="managed",
                            rtype="aws_subnet",
                            name=tier,
                            instances=[
                                {
                                    "index_key": idx,
                                    "schema_version": 0,
                                    "attributes": {
                                        "id": sid,
                                        "arn": f"arn:aws:ec2:{region}:{account}:subnet/{sid}",
                                    },
                                    "sensitive_attributes": [],
                                    "dependencies": ["aws_vpc.this"],
                                }
                                for idx, sid in enumerate(sids)
                            ],
                        )
                    )
            return _tfstate(blocks)

        case "eks":
            cluster_arn = outputs.get("cluster_arn")
            if not cluster_arn:
                return None
            vpc_id = variables.get("vpc_id") or parent_outputs.get("vpc", {}).get("vpc_id")
            sg_id = outputs.get("cluster_security_group_id", "sg-0000000000000000")
            blocks: list[dict[str, Any]] = []
            vpc_deps: list[str] = []
            if vpc_id:
                blocks.append(
                    _block(
                        mode="data",
                        rtype="aws_vpc",
                        name="this",
                        attributes={"id": vpc_id, "arn": _vpc_arn(region, account, str(vpc_id))},
                    )
                )
                vpc_deps = ["data.aws_vpc.this"]
            cluster_name = outputs.get("cluster_name")
            node_group = outputs.get("node_group_name")
            node_group_arn = f"arn:aws:eks:{region}:{account}:nodegroup/{cluster_name}/{node_group}/default"
            blocks.extend(
                [
                    _block(
                        mode="managed",
                        rtype="aws_iam_role",
                        name="cluster",
                        attributes={"arn": outputs.get("cluster_role_arn")},
                    ),
                    _block(
                        mode="managed",
                        rtype="aws_iam_role",
                        name="node",
                        attributes={"arn": outputs.get("node_role_arn")},
                    ),
                    _block(
                        mode="managed",
                        rtype="aws_security_group",
                        name="cluster",
                        attributes={"id": sg_id, "arn": f"arn:aws:ec2:{region}:{account}:security-group/{sg_id}"},
                        dependencies=vpc_deps,
                    ),
                    _block(
                        mode="managed",
                        rtype="aws_eks_cluster",
                        name="this",
                        attributes={"arn": cluster_arn},
                        dependencies=["aws_iam_role.cluster", "aws_security_group.cluster", *vpc_deps],
                    ),
                    _block(
                        mode="managed",
                        rtype="aws_iam_openid_connect_provider",
                        name="this",
                        attributes={"arn": outputs.get("oidc_provider_arn")},
                        dependencies=["aws_eks_cluster.this"],
                    ),
                    _block(
                        mode="managed",
                        rtype="aws_eks_node_group",
                        name="this",
                        attributes={"arn": node_group_arn},
                        dependencies=["aws_eks_cluster.this", "aws_iam_role.node"],
                    ),
                ]
            )
            return _tfstate(blocks)

        case "eks_namespace":
            ns = outputs.get("namespace")
            cluster_arn = parent_outputs.get("eks", {}).get("cluster_arn")
            if not ns or not cluster_arn:
                return None
            return _tfstate(
                [
                    _block(mode="data", rtype="aws_eks_cluster", name="this", attributes={"arn": cluster_arn}),
                    _block(
                        mode="managed",
                        rtype="kubernetes_namespace_v1",
                        name="this",
                        provider=_K8S_PROVIDER,
                        attributes={"id": ns},
                        identity={"cluster": cluster_arn, "name": ns},
                        dependencies=["data.aws_eks_cluster.this"],
                    ),
                ]
            )

        case "eks_service_account":
            role_arn = outputs.get("iam_role_arn")
            if not role_arn:
                return None
            blocks = [
                _block(mode="managed", rtype="aws_iam_role", name="service_account", attributes={"arn": role_arn})
            ]
            ns = outputs.get("namespace")
            sa = outputs.get("service_account_name")
            if ns and sa:
                blocks.append(
                    _block(
                        mode="managed",
                        rtype="kubernetes_service_account_v1",
                        name="this",
                        provider=_K8S_PROVIDER,
                        attributes={"id": f"{ns}/{sa}", "role_arn": role_arn},
                        identity={"namespace": ns, "name": sa},
                        dependencies=["aws_iam_role.service_account"],
                    )
                )
            return _tfstate(blocks)

        case "redis":
            cluster_arn = outputs.get("cluster_arn")
            if not cluster_arn:
                return None
            vpc_id = variables.get("vpc_id") or parent_outputs.get("vpc", {}).get("vpc_id")
            blocks = []
            vpc_deps = []
            if vpc_id:
                blocks.append(
                    _block(
                        mode="data",
                        rtype="aws_vpc",
                        name="this",
                        attributes={"id": vpc_id, "arn": _vpc_arn(region, account, str(vpc_id))},
                    )
                )
                vpc_deps = ["data.aws_vpc.this"]
            blocks.extend(
                [
                    _block(
                        mode="managed",
                        rtype="aws_elasticache_replication_group",
                        name="this",
                        attributes={"arn": cluster_arn},
                        dependencies=vpc_deps,
                    ),
                    _block(
                        mode="managed",
                        rtype="aws_elasticache_user",
                        name="rw",
                        attributes={"arn": outputs.get("iam_user_arn")},
                        dependencies=["aws_elasticache_replication_group.this"],
                    ),
                    _block(
                        mode="managed",
                        rtype="aws_elasticache_user",
                        name="ro",
                        attributes={"arn": outputs.get("iam_user_read_only_arn")},
                        dependencies=["aws_elasticache_replication_group.this"],
                    ),
                ]
            )
            return _tfstate(blocks)

        case "redis_iam":
            policy_arn = outputs.get("policy_arn")
            if not policy_arn:
                return None
            sa_role_arn = parent_outputs.get("eks_service_account", {}).get("iam_role_arn")
            redis_user_arn = outputs.get("redis_user_arn")
            blocks = []
            deps = []
            if sa_role_arn:
                blocks.append(_block(mode="data", rtype="aws_iam_role", name="target", attributes={"arn": sa_role_arn}))
                deps.append("data.aws_iam_role.target")
            attrs: dict[str, Any] = {"arn": policy_arn}
            if redis_user_arn:
                attrs["redis_user_arn"] = redis_user_arn
            blocks.append(
                _block(
                    mode="managed", rtype="aws_iam_policy", name="redis_connect", attributes=attrs, dependencies=deps
                )
            )
            return _tfstate(blocks)

        case "rds_postgres":
            db_arn = outputs.get("db_instance_arn")
            if not db_arn:
                return None
            vpc_id = variables.get("vpc_id") or parent_outputs.get("vpc", {}).get("vpc_id")
            sg_id = outputs.get("security_group_id", "sg-0000000000000000")
            blocks = []
            vpc_deps = []
            if vpc_id:
                blocks.append(
                    _block(
                        mode="data",
                        rtype="aws_vpc",
                        name="this",
                        attributes={"id": vpc_id, "arn": _vpc_arn(region, account, str(vpc_id))},
                    )
                )
                vpc_deps = ["data.aws_vpc.this"]
            blocks.extend(
                [
                    _block(
                        mode="managed",
                        rtype="aws_security_group",
                        name="db",
                        attributes={"id": sg_id, "arn": f"arn:aws:ec2:{region}:{account}:security-group/{sg_id}"},
                        dependencies=vpc_deps,
                    ),
                    _block(
                        mode="managed",
                        rtype="aws_secretsmanager_secret",
                        name="master",
                        attributes={"arn": outputs.get("master_user_secret_arn")},
                    ),
                    _block(
                        mode="managed",
                        rtype="aws_db_instance",
                        name="this",
                        attributes={"arn": db_arn},
                        dependencies=["aws_security_group.db", "aws_secretsmanager_secret.master"],
                    ),
                ]
            )
            return _tfstate(blocks)

        case "rds_postgres_credentials":
            policy_arn = outputs.get("policy_arn")
            if not policy_arn:
                return None
            sa_role_arn = parent_outputs.get("eks_service_account", {}).get("iam_role_arn")
            db_arn = parent_outputs.get("rds_postgres", {}).get("db_instance_arn")
            blocks = []
            deps = []
            if sa_role_arn:
                blocks.append(_block(mode="data", rtype="aws_iam_role", name="target", attributes={"arn": sa_role_arn}))
                deps.append("data.aws_iam_role.target")
            if db_arn:
                blocks.append(_block(mode="data", rtype="aws_db_instance", name="target", attributes={"arn": db_arn}))
                deps.append("data.aws_db_instance.target")
            blocks.append(
                _block(
                    mode="managed",
                    rtype="aws_iam_policy",
                    name="rds_connect",
                    attributes={"arn": policy_arn},
                    dependencies=deps,
                )
            )
            return _tfstate(blocks)

        case _:
            pass

    return None


async def enable_observed_graph_flag(session: AsyncSession) -> None:
    """Turn Observed Graph on for fixture environments."""
    flag = (
        await session.execute(select(FeatureFlag).where(FeatureFlag.config_name == "observed_graph"))
    ).scalar_one_or_none()
    if flag is None:
        session.add(FeatureFlag(name="Observed Graph", config_name="observed_graph", enabled=True))
    else:
        flag.enabled = True


async def insert_observed_graph(session: AsyncSession) -> None:
    """Seed observed graph snapshots from existing fixture resources and executors."""
    await enable_observed_graph_flag(session)
    service = get_observed_graph_service(session=session)

    resources = list(
        (
            await session.execute(
                select(Resource).options(selectinload(Resource.template), selectinload(Resource.parents))
            )
        )
        .scalars()
        .unique()
        .all()
    )

    rds_arn_by_env: dict[str, tuple[str, str, str]] = {}
    captured_resources = 0
    for resource in resources:
        if resource.template is None or resource.template.abstract:
            continue
        outputs = _kv_map(resource.outputs)
        variables = _kv_map(resource.variables)
        parent_outputs = {
            p.template.template: _kv_map(p.outputs) for p in (resource.parents or []) if p.template is not None
        }
        state = _build_resource_state(resource.template.template, outputs, variables, parent_outputs)
        if state is None:
            continue
        await service.capture_snapshot("resource", resource.id, "opentofu", state)
        captured_resources += 1

        if resource.template.template == "rds_postgres" and outputs.get("db_instance_arn"):
            env = str(variables.get("environment_name") or "")
            if env and env not in rds_arn_by_env:
                rds_arn_by_env[env] = (
                    str(outputs["db_instance_arn"]),
                    str(variables.get("account") or "123456789012"),
                    str(variables.get("region") or "eu-north-1"),
                )

    executors = list((await session.execute(select(Executor))).scalars().all())
    captured_executors = 0
    for executor in executors:
        if not executor.name.startswith("db-migration-"):
            continue
        env = executor.name.removeprefix("db-migration-")
        target = rds_arn_by_env.get(env)
        if target is None:
            continue
        db_arn, account, _region = target
        state = _tfstate(
            [
                _block(mode="data", rtype="aws_db_instance", name="target", attributes={"arn": db_arn}),
                _block(
                    mode="managed",
                    rtype="aws_iam_role",
                    name="migration_runner",
                    attributes={"arn": f"arn:aws:iam::{account}:role/{executor.name}"},
                    dependencies=["data.aws_db_instance.target"],
                ),
            ]
        )
        await service.capture_snapshot("executor", executor.id, "opentofu", state)
        captured_executors += 1

    await session.commit()
    logger.info(
        "Observed graph fixtures created: %d resources, %d executors.",
        captured_resources,
        captured_executors,
    )

from application.observed_graph.extractors.opentofu import OpenTofuExtractor
from fixtures.observed_graph import _build_resource_state
from fixtures.resources import fake_outputs


def test_fixture_states_extract_and_link_across_templates():
    extractor = OpenTofuExtractor()
    base_ctx = {
        "account": "123456789012",
        "region": "eu-north-1",
        "environment_name": "dev",
        "name": "demo",
        "cidr_block": "10.0.0.0/16",
        "kubernetes_version": "1.31",
        "namespace": "ns-abc123",
        "service_account_name": "sa-abc123",
        "user_prefix": "demo-user",
        "policy_name": "demo_policy",
        "db_name": "appdb",
        "master_username": "postgres",
        "db_username": "app_user",
    }

    vpc_out = fake_outputs("vpc", base_ctx)
    eks_ctx = {**base_ctx, "vpc_id": vpc_out["vpc_id"]}
    eks_out = fake_outputs("eks", eks_ctx)
    ns_ctx = {**base_ctx, "cluster_name": eks_out["cluster_name"]}
    ns_out = fake_outputs("eks_namespace", ns_ctx)
    sa_ctx = {**ns_ctx, "namespace": ns_out["namespace"]}
    sa_out = fake_outputs("eks_service_account", sa_ctx)
    rds_ctx = {**base_ctx, "vpc_id": vpc_out["vpc_id"]}
    rds_out = fake_outputs("rds_postgres", rds_ctx)
    rds_creds_ctx = {
        **base_ctx,
        "aws_iam_role_name": sa_out["iam_role_name"],
        "db_instance_resource_id": rds_out["db_instance_resource_id"],
        "db_instance_address": rds_out["db_instance_address"],
    }
    rds_creds_out = fake_outputs("rds_postgres_credentials", rds_creds_ctx)
    redis_ctx = {**base_ctx, "vpc_id": vpc_out["vpc_id"]}
    redis_out = fake_outputs("redis", redis_ctx)
    redis_iam_ctx = {
        **base_ctx,
        "aws_iam_role_name": sa_out["iam_role_name"],
        "iam_user_arn": redis_out["iam_user_arn"],
        "redis_primary_endpoint": redis_out["redis_primary_endpoint"],
    }
    redis_iam_out = fake_outputs("redis_iam", redis_iam_ctx)

    cases = [
        ("vpc", vpc_out, base_ctx, {}),
        ("eks", eks_out, eks_ctx, {"vpc": vpc_out}),
        ("eks_namespace", ns_out, ns_ctx, {"eks": eks_out}),
        ("eks_service_account", sa_out, sa_ctx, {"eks_namespace": ns_out}),
        ("rds_postgres", rds_out, rds_ctx, {"vpc": vpc_out}),
        (
            "rds_postgres_credentials",
            rds_creds_out,
            rds_creds_ctx,
            {"eks_service_account": sa_out, "rds_postgres": rds_out},
        ),
        ("redis", redis_out, redis_ctx, {"vpc": vpc_out}),
        ("redis_iam", redis_iam_out, redis_iam_ctx, {"eks_service_account": sa_out, "redis": redis_out}),
    ]

    extracted = {}
    for key, out, ctx, parents in cases:
        state = _build_resource_state(key, out, ctx, parents)
        assert state is not None, f"expected state for {key}"
        snap = extractor.extract(state)
        assert snap.unidentified_count == 0, f"unidentified managed instances in {key}"
        extracted[key] = snap

    # Verify cross-unit data/ref hashes actually match parent managed identity hashes
    vpc_managed_hashes = {o.identity_hash for o in extracted["vpc"].objects if o.mode == "managed"}
    eks_data_hashes = {o.identity_hash for o in extracted["eks"].objects if o.mode == "data"}
    assert eks_data_hashes & vpc_managed_hashes

    eks_managed_hashes = {o.identity_hash for o in extracted["eks"].objects if o.mode == "managed"}
    ns_data_hashes = {o.identity_hash for o in extracted["eks_namespace"].objects if o.mode == "data"}
    assert ns_data_hashes & eks_managed_hashes

    redis_managed_hashes = {o.identity_hash for o in extracted["redis"].objects if o.mode == "managed"}
    redis_iam_ref_hashes = {o.ref_key_hash for o in extracted["redis_iam"].objects if o.mode == "ref"}
    assert redis_iam_ref_hashes & redis_managed_hashes

    rds_managed_hashes = {o.identity_hash for o in extracted["rds_postgres"].objects if o.mode == "managed"}
    rds_creds_data_hashes = {o.identity_hash for o in extracted["rds_postgres_credentials"].objects if o.mode == "data"}
    assert rds_creds_data_hashes & rds_managed_hashes

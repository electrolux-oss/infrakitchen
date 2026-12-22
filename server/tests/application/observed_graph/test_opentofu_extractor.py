import pytest

from application.observed_graph.extractors.identities import (
    AwsArnIdentityAdapter,
    ProviderIdentityAdapter,
)
from application.observed_graph.extractors.opentofu import OpenTofuExtractor, _strip_module_indices


def test_rejects_empty_or_non_v4_payload():
    ext = OpenTofuExtractor()
    with pytest.raises(ValueError):
        ext.extract({})
    with pytest.raises(ValueError):
        ext.extract({"version": 3, "resources": []})
    with pytest.raises(ValueError):
        ext.extract({"format_version": "1.0", "prior_state": {}})


def test_rejects_malformed_provider_address():
    state = {
        "version": 4,
        "resources": [
            {
                "mode": "managed",
                "type": "aws_iam_role",
                "name": "bad",
                "provider": "hashicorp/aws",
                "instances": [{"attributes": {}}],
            }
        ],
    }
    with pytest.raises(ValueError):
        OpenTofuExtractor().extract(state)


def test_adapters_run_independently_with_explicit_source_and_sensitive_check():
    state = {
        "version": 4,
        "terraform_version": "1.12.0",
        "lineage": "11111111-2222-3333-4444-555555555555",
        "serial": 42,
        "resources": [
            {
                "mode": "managed",
                "type": "aws_iam_role",
                "name": "app",
                "provider": 'provider["registry.opentofu.org/hashicorp/aws"]',
                "instances": [
                    {
                        "attributes": {
                            "id": "app-role",
                            "arn": "arn:aws:iam::111111111111:role/app-role",
                        },
                        "identity_schema_version": 0,
                        "identity": {"account_id": "111111111111", "name": "app-role"},
                    },
                    {
                        "deposed": "abc12345",
                        "attributes": {"id": "app-role-old"},
                        "identity_schema_version": 0,
                        "identity": {"account_id": "111111111111", "name": "app-role-old"},
                    },
                ],
            },
            {
                "mode": "managed",
                "type": "aws_iam_role_policy_attachment",
                "name": "no_id_or_arn",
                "provider": 'provider["registry.opentofu.org/hashicorp/aws"]',
                "instances": [
                    {
                        "attributes": {"id": "app-role/arn:aws:iam::aws:policy/ReadOnly"},
                        "dependencies": ["aws_iam_role.app"],
                    }
                ],
            },
            {
                "mode": "managed",
                "type": "aws_secretsmanager_secret",
                "name": "sensitive_arn",
                "provider": 'provider["registry.opentofu.org/hashicorp/aws"]',
                "instances": [
                    {
                        "attributes": {"arn": "arn:aws:secretsmanager:eu-west-1:111111111111:secret:s"},
                        "sensitive_attributes": [[{"type": "get_attr", "value": "arn"}]],
                    }
                ],
            },
            {
                "mode": "data",
                "type": "aws_vpc",
                "name": "selected",
                "provider": 'provider["registry.opentofu.org/hashicorp/aws"]',
                "instances": [
                    {
                        "attributes": {
                            "id": "vpc-123",
                            "arn": "arn:aws:ec2:eu-west-1:111111111111:vpc/vpc-123",
                        }
                    }
                ],
            },
        ],
    }

    snap = OpenTofuExtractor(identity_adapters=(ProviderIdentityAdapter(), AwsArnIdentityAdapter())).extract(state)
    assert snap.iac_version == "1.12.0"
    assert snap.state_lineage == "11111111-2222-3333-4444-555555555555"
    assert snap.state_serial == 42
    assert snap.managed_count == 4
    assert snap.identified_count == 2  # app (both adapters) + deposed app (provider_identity)
    assert snap.unidentified_count == 2  # attachment (no id/arn) + secret (arn marked sensitive)
    assert snap.data_count == 1

    by_mode_src = [(o.mode, o.address, o.identity_source) for o in snap.objects]
    assert ("managed", "aws_iam_role.app", "provider_identity") in by_mode_src
    assert ("managed", "aws_iam_role.app", "aws_arn") in by_mode_src
    assert ("managed", "aws_iam_role.app (deposed abc12345)", "provider_identity") in by_mode_src
    assert ("data", "data.aws_vpc.selected", "aws_arn") in by_mode_src
    assert len(by_mode_src) == 4


def test_strip_module_indices_handles_brackets_in_quoted_keys():
    assert _strip_module_indices('module.svc["a]b"].module.sub[0]') == "module.svc.module.sub"
    assert _strip_module_indices('module.svc["a\\"b]c"].module.sub') == "module.svc.module.sub"


def test_compiled_dag_hash_invariant_to_module_nesting_and_names_and_transitive_edges():
    flat_state = {
        "version": 4,
        "terraform_version": "1.12.0",
        "resources": [
            {
                "mode": "managed",
                "type": "aws_iam_role",
                "name": "r1",
                "provider": 'provider["registry.opentofu.org/hashicorp/aws"]',
                "instances": [{"attributes": {}}],
            },
            {
                "mode": "managed",
                "type": "aws_iam_policy",
                "name": "p1",
                "provider": 'provider["registry.opentofu.org/hashicorp/aws"]',
                "instances": [{"attributes": {}, "dependencies": ["aws_iam_role.r1"]}],
            },
            {
                "mode": "managed",
                "type": "aws_iam_role_policy_attachment",
                "name": "a1",
                "provider": 'provider["registry.opentofu.org/hashicorp/aws"]',
                "instances": [
                    {
                        "attributes": {},
                        "dependencies": ["aws_iam_policy.p1", "aws_iam_role.r1"],
                    }
                ],
            },
        ],
    }

    mod_state = {
        "version": 4,
        "terraform_version": "1.12.0",
        "resources": [
            {
                "module": 'module.wrapper["env]1"]',
                "mode": "managed",
                "type": "aws_iam_role",
                "name": "other_role",
                "provider": 'provider["registry.terraform.io/hashicorp/aws"]',
                "instances": [{"attributes": {}}],
            },
            {
                "module": 'module.wrapper["env]1"]',
                "mode": "managed",
                "type": "aws_iam_policy",
                "name": "other_policy",
                "provider": 'provider["registry.terraform.io/hashicorp/aws"]',
                "instances": [{"attributes": {}, "dependencies": ["module.wrapper.aws_iam_role.other_role"]}],
            },
            {
                "module": 'module.wrapper["env]1"]',
                "mode": "managed",
                "type": "aws_iam_role_policy_attachment",
                "name": "other_attach",
                "provider": 'provider["registry.terraform.io/hashicorp/aws"]',
                "instances": [{"attributes": {}, "dependencies": ["module.wrapper.aws_iam_policy.other_policy"]}],
            },
        ],
    }

    ext = OpenTofuExtractor()
    s1 = ext.extract(flat_state)
    s2 = ext.extract(mod_state)
    assert s1.edge_count == 2
    assert s2.edge_count == 2
    assert s1.internal_edges == [
        ("aws_iam_policy.p1", "aws_iam_role.r1"),
        ("aws_iam_role_policy_attachment.a1", "aws_iam_policy.p1"),
        ("aws_iam_role_policy_attachment.a1", "aws_iam_role.r1"),
    ]
    assert s1.compiled_dag_hash == s2.compiled_dag_hash


def test_aws_arn_references_cover_direct_attrs_json_policies_k8s_and_respect_sensitivity():
    role_arn = "arn:aws:iam::111111111111:role/app-role"
    bucket_arn = "arn:aws:s3:::my-prod-bucket"
    secret_arn = "arn:aws:secretsmanager:eu-west-1:111111111111:secret:hidden-abc"

    state = {
        "version": 4,
        "terraform_version": "1.10.6",
        "resources": [
            {
                "mode": "managed",
                "type": "aws_lambda_function",
                "name": "fn",
                "provider": 'provider["registry.opentofu.org/hashicorp/aws"]',
                "instances": [
                    {
                        "attributes": {
                            "arn": "arn:aws:lambda:eu-west-1:111111111111:function:fn",
                            "role": role_arn,
                            "policy": f'{{"Statement":[{{"Resource":["{bucket_arn}","arn:aws:s3:::*"]}}]}}',
                            "environment": {"variables": {"SECRET_ARN": secret_arn}},
                        },
                        "sensitive_attributes": [
                            [
                                {"type": "get_attr", "value": "environment"},
                                {"type": "get_attr", "value": "variables"},
                                {"type": "get_attr", "value": "SECRET_ARN"},
                            ]
                        ],
                    }
                ],
            },
            {
                "mode": "managed",
                "type": "kubernetes_service_account_v1",
                "name": "sa",
                "provider": 'provider["registry.opentofu.org/hashicorp/kubernetes"]',
                "instances": [
                    {"attributes": {"metadata": [{"annotations": {"eks.amazonaws.com/role-arn": role_arn}}]}}
                ],
            },
        ],
    }

    snap = OpenTofuExtractor().extract(state)
    refs = [(o.address, o.identity_source, o.identity_key, o.ref_key_hash) for o in snap.objects if o.mode == "ref"]
    ref_keys = {(addr, key) for addr, _src, key, _h in refs}

    assert ("aws_lambda_function.fn", role_arn) in ref_keys
    assert ("aws_lambda_function.fn", bucket_arn) in ref_keys
    # Wildcard ARN, own `arn`, and nested sensitive ARN must all be excluded
    assert all("*" not in key for _a, _s, key, _h in refs)
    assert ("aws_lambda_function.fn", "arn:aws:lambda:eu-west-1:111111111111:function:fn") not in ref_keys
    assert ("aws_lambda_function.fn", secret_arn) not in ref_keys
    # Cross-provider reference (kubernetes SA -> AWS IAM role ARN) works cleanly
    assert ("kubernetes_service_account_v1.sa", role_arn) in ref_keys
    # `ref_key_hash` matches across different Terraform resource types
    role_hashes = {h for _a, _s, key, h in refs if key == role_arn}
    assert len(role_hashes) == 1 and next(iter(role_hashes)) is not None


def test_azure_and_gcp_self_scoping_adapters_extract_owned_data_and_refs():
    vnet_id = (
        "/subscriptions/11111111-2222-3333-4444-555555555555/"
        "resourceGroups/Core-RG/providers/Microsoft.Network/virtualNetworks/core-vnet"
    )
    gcp_net = "https://www.googleapis.com/compute/v1/projects/my-gcp-proj/global/networks/core-vpc"

    state = {
        "version": 4,
        "terraform_version": "1.10.6",
        "resources": [
            {
                "mode": "managed",
                "type": "azurerm_virtual_network",
                "name": "core",
                "provider": 'provider["registry.opentofu.org/hashicorp/azurerm"]',
                "instances": [{"attributes": {"id": vnet_id}}],
            },
            {
                "mode": "managed",
                "type": "azurerm_subnet",
                "name": "sub",
                "provider": 'provider["registry.opentofu.org/hashicorp/azurerm"]',
                "instances": [
                    {
                        "attributes": {
                            "id": f"{vnet_id}/subnets/app",
                            # Different casing in reference must still normalize to the same ref_key_hash
                            "virtual_network_id": vnet_id.upper(),
                        }
                    }
                ],
            },
            {
                "mode": "managed",
                "type": "google_compute_network",
                "name": "vpc",
                "provider": 'provider["registry.opentofu.org/hashicorp/google"]',
                "instances": [{"attributes": {"self_link": gcp_net}}],
            },
            {
                "mode": "managed",
                "type": "google_compute_subnetwork",
                "name": "sub",
                "provider": 'provider["registry.opentofu.org/hashicorp/google-beta"]',
                "instances": [
                    {
                        "attributes": {
                            "self_link": "https://www.googleapis.com/compute/v1/projects/my-gcp-proj/regions/europe-west1/subnetworks/app",
                            "network": gcp_net,
                        }
                    }
                ],
            },
        ],
    }

    snap = OpenTofuExtractor().extract(state)
    assert snap.managed_count == 4
    assert snap.identified_count == 4
    assert snap.unidentified_count == 0

    az_vnet = next(o for o in snap.objects if o.mode == "managed" and o.object_type == "azurerm_virtual_network")
    az_ref = next(o for o in snap.objects if o.mode == "ref" and o.object_type == "azurerm_subnet")
    assert az_vnet.identity_source == "azure_resource_id"
    assert az_ref.ref_key_hash == az_vnet.ref_key_hash

    gcp_vpc = next(o for o in snap.objects if o.mode == "managed" and o.object_type == "google_compute_network")
    gcp_ref = next(o for o in snap.objects if o.mode == "ref" and o.object_type == "google_compute_subnetwork")
    assert gcp_vpc.identity_source == "gcp_self_link"
    assert gcp_ref.ref_key_hash == gcp_vpc.ref_key_hash


def test_globally_scoped_identity_matches_across_provider_aliases():
    gcp_net = "https://www.googleapis.com/compute/v1/projects/my-gcp-proj/global/networks/shared-vpc"
    state = {
        "version": 4,
        "resources": [
            {
                "mode": "managed",
                "type": "google_compute_network",
                "name": "vpc",
                "provider": 'provider["registry.opentofu.org/hashicorp/google"]',
                "instances": [{"attributes": {"self_link": gcp_net}}],
            },
            {
                "mode": "data",
                "type": "google_compute_network",
                "name": "vpc",
                "provider": 'provider["registry.opentofu.org/hashicorp/google-beta"]',
                "instances": [{"attributes": {"self_link": gcp_net}}],
            },
        ],
    }
    snap = OpenTofuExtractor().extract(state)
    managed = next(o for o in snap.objects if o.mode == "managed")
    data = next(o for o in snap.objects if o.mode == "data")
    assert managed.identity_hash == data.identity_hash
    assert managed.identity_hash == managed.ref_key_hash


def test_typed_sensitive_index_paths_redacted_and_malformed_fails_closed():
    public_arn = "arn:aws:s3:::public-bucket"
    secret_map_arn = "arn:aws:secretsmanager:eu-west-1:111111111111:secret:hidden-map"
    secret_list_arn = "arn:aws:secretsmanager:eu-west-1:111111111111:secret:hidden-list"
    malformed_arn = "arn:aws:secretsmanager:eu-west-1:111111111111:secret:malformed"
    state = {
        "version": 4,
        "resources": [
            {
                "mode": "managed",
                "type": "aws_lambda_function",
                "name": "fn",
                "provider": 'provider["registry.opentofu.org/hashicorp/aws"]',
                "instances": [
                    {
                        "attributes": {
                            "arn": "arn:aws:lambda:eu-west-1:111111111111:function:fn",
                            "tags": {"public": public_arn, "hidden": secret_map_arn},
                            "layers": [secret_list_arn, public_arn],
                        },
                        "sensitive_attributes": [
                            [
                                {"type": "get_attr", "value": "tags"},
                                {"type": "index", "value": {"type": "string", "value": "hidden"}},
                            ],
                            [
                                {"type": "get_attr", "value": "layers"},
                                {"type": "index", "value": {"type": "number", "value": 0}},
                            ],
                        ],
                    }
                ],
            },
            {
                "mode": "managed",
                "type": "aws_lambda_function",
                "name": "malformed_sens",
                "provider": 'provider["registry.opentofu.org/hashicorp/aws"]',
                "instances": [
                    {
                        "attributes": {
                            "arn": "arn:aws:lambda:eu-west-1:111111111111:function:malformed",
                            "role": malformed_arn,
                        },
                        "sensitive_attributes": [[{"type": "unknown_step"}]],
                    }
                ],
            },
        ],
    }
    snap = OpenTofuExtractor().extract(state)
    refs = {o.identity_key for o in snap.objects if o.mode == "ref"}
    assert public_arn in refs
    assert secret_map_arn not in refs
    assert secret_list_arn not in refs
    assert malformed_arn not in refs

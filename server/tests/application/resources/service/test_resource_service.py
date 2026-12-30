from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

import pytest
from pydantic.errors import PydanticUserError

from application.resources.model import Resource
from application.resources.schema import (
    DependencyConfig,
    ResourceResponse,
    ResourceWithConfigs,
    ResourceCreate,
    ResourceUpdate,
)
from application.resources.service import ResourceService
from core.config import InfrakitchenConfig
from core.constants.model import ModelActions, ModelState, ModelStatus
from core.errors import AccessDenied, DependencyError, EntityNotFound, EntityWrongState
from core.users.model import UserDTO

RESOURCE_ID = "abc123"


class TestGetById:
    @pytest.mark.asyncio
    async def test_get_by_id_not_found(self, mock_resource_service):
        mock_resource_service.crud.get_by_id.return_value = None

        with pytest.raises(ValueError) as exc:
            await mock_resource_service.get_by_id("invalid_id")
        assert str(exc.value) == "Invalid resource ID: invalid_id"

    @pytest.mark.asyncio
    async def test_get_by_id_success(self, monkeypatch, mock_resource_service, resource_response, mocked_resource):
        mock_resource_service.crud.get_by_id.return_value = mocked_resource
        mocked_validate = Mock(return_value=resource_response)
        monkeypatch.setattr(ResourceResponse, "model_validate", mocked_validate)

        result = await mock_resource_service.get_by_id(resource_response.id)

        assert result.id == resource_response.id
        assert result.name == resource_response.name
        assert result.template == resource_response.template
        assert result.source_code_version == resource_response.source_code_version
        assert result.storage == resource_response.storage
        assert result.integration_ids == resource_response.integration_ids
        assert result.variables == resource_response.variables

        mock_resource_service.crud.get_by_id.assert_awaited_once_with(resource_response.id)
        mocked_validate.assert_called_once_with(mocked_resource)

    @pytest.mark.asyncio
    async def test_get_by_id_error(self, monkeypatch, mock_resource_service, mocked_resource):
        mock_resource_service.crud.get_by_id.return_value = mocked_resource

        error = PydanticUserError(message="Error message", code="validate-by-alias-and-name-false")
        monkeypatch.setattr(ResourceResponse, "model_validate", Mock(side_effect=error))

        with pytest.raises(PydanticUserError) as exc:
            await mock_resource_service.get_by_id(mocked_resource.id)

        assert exc.value is error
        mock_resource_service.crud.get_by_id.assert_awaited_once_with(mocked_resource.id)


class TestGetAll:
    @pytest.mark.asyncio
    async def test_get_all_empty(self, mock_resource_service, mock_resource_crud):
        mock_resource_crud.get_all.return_value = []

        result = await mock_resource_service.get_all(limit=10)

        assert result == []
        mock_resource_crud.get_all.assert_awaited_once_with(limit=10)

    @pytest.mark.asyncio
    async def test_get_all_success(
        self,
        mock_resource_service,
        mock_resource_crud,
        monkeypatch,
        mocked_user_response,
        storage_response,
        template_response,
    ):
        resources = [
            Resource(
                id=uuid4(),
                name="Test Resource1",
                source_code_version=None,
                template={"id": uuid4(), "name": "template1"},
            ),
            Resource(id=uuid4(), name="Test Resource2", template="template2"),
        ]
        mock_resource_crud.get_all.return_value = resources

        resource_response_1 = ResourceResponse(
            id=uuid4(),
            name="Test Resource 1",
            template=template_response,
            creator=mocked_user_response,
            storage=storage_response,
            source_code_version=None,
        )
        resource_response_2 = ResourceResponse(
            id=uuid4(),
            name="Test Resource 2",
            template=template_response,
            creator=mocked_user_response,
            storage=storage_response,
            source_code_version=None,
        )

        def mock_model_validate_validate(arg):
            return resource_response_1 if arg.name == "Test Resource1" else resource_response_2

        monkeypatch.setattr(ResourceResponse, "model_validate", mock_model_validate_validate)

        result = await mock_resource_service.get_all(limit=10, offset=0)

        assert result == [resource_response_1, resource_response_2]
        mock_resource_crud.get_all.assert_awaited_once_with(limit=10, offset=0)

    @pytest.mark.asyncio
    async def test_get_all_error(self, mock_resource_service, mock_resource_crud, monkeypatch, mocked_resource):
        mock_resource_crud.get_all.return_value = [mocked_resource]

        error = PydanticUserError(message="Error message", code="validate-by-alias-and-name-false")
        monkeypatch.setattr(ResourceResponse, "model_validate", Mock(side_effect=error))

        with pytest.raises(PydanticUserError) as exc:
            await mock_resource_service.get_all(limit=10)

        assert exc.value is error
        mock_resource_crud.get_all.assert_awaited_once_with(limit=10)


class TestCount:
    @pytest.mark.asyncio
    async def test_count_success(self, mock_resource_service, mock_resource_crud):
        mock_resource_crud.count.return_value = 1

        result = await mock_resource_service.count(filter={"key": "value"})

        assert result == 1

        mock_resource_crud.count.assert_awaited_once_with(filter={"key": "value"})

    @pytest.mark.asyncio
    async def test_count_error(self, mock_resource_service, mock_resource_crud):
        error = RuntimeError("db failure")
        mock_resource_crud.count.side_effect = error

        with pytest.raises(RuntimeError) as exc:
            await mock_resource_service.count(filter={"key": "value"})

        assert exc.value is error
        mock_resource_crud.count.assert_awaited_once_with(filter={"key": "value"})


class TestCreate:
    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "expected_state,expected_status, disabled_approval_flow_feature",
        [
            (ModelState.PROVISION, ModelStatus.APPROVAL_PENDING, False),
            # Nothing to execute for abstract resources, without approval they are provisioned right away
            (ModelState.PROVISIONED, ModelStatus.DONE, True),
        ],
    )
    async def test_create_abstract_success(
        self,
        expected_state,
        expected_status,
        disabled_approval_flow_feature,
        mock_resource_service,
        mock_resource_crud,
        mock_template_crud,
        mock_revision_handler,
        mock_audit_log_handler,
        mock_event_sender,
        monkeypatch,
        template_response,
        mocked_resource,
        resource_response,
        mocked_user_response,
    ):
        if disabled_approval_flow_feature is True:
            InfrakitchenConfig().approval_flow = False

        template_response.abstract = True
        mocked_resource.abstract = True
        resource_response.abstract = True

        resource_create = ResourceCreate(
            name=mocked_resource.name,
            template_id=template_response.id,
        )

        expected_resource_body = {
            "name": mocked_resource.name,
            "template_id": template_response.id,
            "created_by": mocked_user_response.id,
            "abstract": True,
        }
        requester = mocked_user_response

        mock_template_crud.get_by_id.return_value = template_response

        new_resource = Resource(
            name=mocked_resource.name, template_id=template_response.id, created_by=requester.id, revision_number=1
        )
        mock_resource_crud.create.return_value = new_resource
        mock_resource_crud.get_by_id.return_value = mocked_resource

        monkeypatch.setattr(ResourceResponse, "model_validate", Mock(return_value=resource_response))

        result = await mock_resource_service.create(resource_create, requester)

        mock_resource_crud.create.assert_awaited_once_with(expected_resource_body)

        assert new_resource.state == expected_state
        assert new_resource.status == expected_status

        mock_revision_handler.handle_revision.assert_awaited_once_with(new_resource)
        mock_audit_log_handler.create_log.assert_awaited_once_with(
            new_resource.id, requester.id, ModelActions.CREATE, revision_number=1
        )
        response = ResourceResponse.model_validate(new_resource)
        mock_event_sender.send_event.assert_awaited_once_with(response, ModelActions.CREATE)

        assert result.template.id == template_response.id
        assert result.name == mocked_resource.name
        assert result.abstract is True
        InfrakitchenConfig().approval_flow = True

    @pytest.mark.asyncio
    async def test_create_success(
        self,
        mock_resource_service,
        mock_resource_crud,
        mock_template_crud,
        mock_revision_handler,
        mock_audit_log_handler,
        mock_event_sender,
        mocked_storage,
        mock_storage_crud,
        monkeypatch,
        template_response,
        mocked_resource,
        resource_response,
        mock_source_code_version_crud,
        source_code_version_response,
        storage_response,
        mocked_user_response,
    ):
        resource_create = ResourceCreate(
            name=mocked_resource.name,
            template_id=template_response.id,
            source_code_version_id=source_code_version_response.id,
            storage_id=storage_response.id,
            storage_path="path/to/storage",
        )

        expected_resource_body = {
            "name": mocked_resource.name,
            "template_id": template_response.id,
            "created_by": mocked_user_response.id,
            "source_code_version_id": source_code_version_response.id,
            "storage_id": storage_response.id,
            "storage_path": "path/to/storage",
            "variables": [],
        }
        requester = mocked_user_response

        mock_template_crud.get_by_id.return_value = template_response
        mock_storage_crud.get_by_id.return_value = mocked_storage
        mock_source_code_version_crud.get_by_id.return_value = source_code_version_response

        new_resource = Resource(
            name=mocked_resource.name, template_id=template_response.id, created_by=requester.id, revision_number=1
        )
        mock_resource_crud.create.return_value = new_resource
        mock_resource_crud.get_by_id.return_value = mocked_resource

        monkeypatch.setattr(ResourceResponse, "model_validate", Mock(return_value=resource_response))
        monkeypatch.setattr(ResourceService, "get_variable_schema", AsyncMock(return_value=[]))

        result = await mock_resource_service.create(resource_create, requester)

        mock_resource_crud.create.assert_awaited_once_with(expected_resource_body)

        assert new_resource.state == ModelState.PROVISION
        assert new_resource.status == ModelStatus.APPROVAL_PENDING

        mock_revision_handler.handle_revision.assert_awaited_once_with(new_resource)
        mock_audit_log_handler.create_log.assert_awaited_once_with(
            new_resource.id, requester.id, ModelActions.CREATE, revision_number=1
        )
        response = ResourceResponse.model_validate(new_resource)
        mock_event_sender.send_event.assert_awaited_once_with(response, ModelActions.CREATE)

        assert result.template.id == template_response.id
        assert result.name == mocked_resource.name
        assert result.source_code_version.id == source_code_version_response.id
        assert result.storage.id == storage_response.id

    @pytest.mark.asyncio
    async def test_create_error(
        self,
        mock_resource_service,
        mock_resource_crud,
        mocked_storage,
        mock_storage_crud,
        mocked_user_response,
        template_response,
        source_code_version_response,
        mock_source_code_version_crud,
        mock_template_crud,
        monkeypatch,
        mocked_resource,
        storage_response,
    ):
        resource_create = ResourceCreate(
            name=mocked_resource.name,
            template_id=template_response.id,
            source_code_version_id=source_code_version_response.id,
            storage_id=storage_response.id,
            storage_path="path/to/storage",
        )

        requester = mocked_user_response
        mock_storage_crud.get_by_id.return_value = mocked_storage
        mock_template_crud.get_by_id.return_value = template_response
        mock_source_code_version_crud.get_by_id.return_value = source_code_version_response
        monkeypatch.setattr(ResourceService, "get_variable_schema", AsyncMock(return_value=[]))

        error = RuntimeError("create fail")
        mock_resource_crud.create.side_effect = error

        with pytest.raises(RuntimeError) as exc:
            await mock_resource_service.create(resource_create, requester)

        assert exc.value is error
        mock_resource_crud.create.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_create_invalid_template_state(
        self,
        mock_resource_service,
        mocked_user,
        mocked_template,
        mock_template_crud,
        mocked_resource,
    ):
        mocked_template.abstract = True
        mocked_template.status = ModelStatus.DISABLED
        resource_create = ResourceCreate(
            name=mocked_resource.name,
            template_id=mocked_template.id,
        )

        requester = mocked_user
        mock_template_crud.get_by_id.return_value = mocked_template

        with pytest.raises(EntityWrongState, match="Template is not enabled"):
            await mock_resource_service.create(resource_create, requester)

    @pytest.mark.asyncio
    async def test_create_invalid_integration_state(
        self,
        mock_resource_service,
        mocked_user,
        mocked_template,
        mock_template_crud,
        mock_integration_crud,
        mocked_integration,
        mocked_resource,
        source_code_version_response,
        mock_source_code_version_crud,
        mock_user_permissions,
        monkeypatch,
    ):
        mocked_integration.status = ModelStatus.DISABLED
        resource_create = ResourceCreate(
            name=mocked_resource.name,
            template_id=mocked_template.id,
            source_code_version_id=source_code_version_response.id,
            integration_ids=[mocked_integration.id],
        )

        requester = mocked_user
        mock_template_crud.get_by_id.return_value = mocked_template
        mock_integration_crud.get_all.return_value = [mocked_integration]
        mock_source_code_version_crud.get_by_id.return_value = source_code_version_response
        mock_user_permissions(["read", "write"], monkeypatch, "core.users.functions.user_entity_permissions")

        with pytest.raises(
            EntityWrongState,
            match=f"Integration {str(mocked_integration.id)} is not enabled and cannot be assigned to resource",
        ):
            await mock_resource_service.create(resource_create, requester)

    @pytest.mark.asyncio
    async def test_create_scv_wrong_state(
        self,
        mock_resource_service,
        mocked_user,
        mocked_template,
        mock_template_crud,
        mocked_resource,
        source_code_version,
        mock_source_code_version_crud,
    ):
        source_code_version.status = ModelStatus.DISABLED
        source_code_version.template_id = mocked_template.id
        mocked_template.abstract = False
        mocked_template.status = ModelStatus.ENABLED

        resource_create = ResourceCreate(
            name=mocked_resource.name,
            template_id=mocked_template.id,
            source_code_version_id=source_code_version.id,
        )

        requester = mocked_user
        mock_template_crud.get_by_id.return_value = mocked_template
        mock_source_code_version_crud.get_by_id.return_value = source_code_version

        with pytest.raises(EntityWrongState, match="Source code version is disabled"):
            await mock_resource_service.create(resource_create, requester)

    # Test template configuration
    @pytest.mark.asyncio
    async def test_create_resource_with_allowed_provider_integration_types_success(
        self,
        mock_resource_service,
        mocked_user,
        mocked_template,
        mock_template_crud,
        mock_integration_crud,
        mock_resource_crud,
        mocked_integration,
        mocked_resource,
        source_code_version,
        mock_source_code_version_crud,
        mock_user_permissions,
        monkeypatch,
        mock_storage_crud,
        mocked_storage,
    ):
        source_code_version.template_id = mocked_template.id
        mocked_template.configuration["allowed_provider_integration_types"] = ["aws"]
        mocked_template.abstract = False
        mocked_integration.integration_provider = "aws"
        resource_create = ResourceCreate(
            name=mocked_resource.name,
            template_id=mocked_template.id,
            source_code_version_id=source_code_version.id,
            integration_ids=[mocked_integration.id],
            storage_id=mocked_storage.id,
            storage_path="path/to/storage",
        )

        requester = mocked_user
        mock_template_crud.get_by_id.return_value = mocked_template
        mock_storage_crud.get_by_id.return_value = mocked_storage
        mock_integration_crud.get_all.return_value = [mocked_integration]
        mock_source_code_version_crud.get_by_id.return_value = source_code_version
        mock_resource_crud.create.return_value = mocked_resource
        mock_resource_crud.get_by_id.return_value = mocked_resource
        mock_resource_service.get_variable_schema = AsyncMock(return_value=[])
        mock_user_permissions(["read", "write"], monkeypatch, "core.users.functions.user_entity_permissions")

        await mock_resource_service.create(resource_create, requester)
        mock_integration_crud.get_all.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_create_resource_with_postgresql_integration_fails(
        self,
        mock_resource_service,
        mocked_user,
        mocked_template,
        mock_template_crud,
        mock_integration_crud,
        mocked_integration,
        mocked_resource,
        source_code_version,
        mock_source_code_version_crud,
        mock_user_permissions,
        monkeypatch,
        mock_storage_crud,
        mocked_storage,
    ):
        source_code_version.template_id = mocked_template.id
        mocked_template.abstract = False
        mocked_integration.integration_provider = "aws"
        pg_integration = Mock(id=uuid4(), integration_provider="postgresql", status=ModelStatus.ENABLED)
        resource_create = ResourceCreate(
            name=mocked_resource.name,
            template_id=mocked_template.id,
            source_code_version_id=source_code_version.id,
            integration_ids=[mocked_integration.id, pg_integration.id],
            storage_id=mocked_storage.id,
            storage_path="path/to/storage",
        )

        mock_template_crud.get_by_id.return_value = mocked_template
        mock_storage_crud.get_by_id.return_value = mocked_storage
        mock_integration_crud.get_all.return_value = [mocked_integration, pg_integration]
        mock_source_code_version_crud.get_by_id.return_value = source_code_version
        mock_user_permissions(["read", "write"], monkeypatch, "core.users.functions.user_entity_permissions")

        with patch(
            "application.integrations.service.IntegrationDTO.model_validate",
            side_effect=lambda integration: integration,
        ):
            with pytest.raises(ValueError, match="can be used only for TF state storage"):
                await mock_resource_service.create(resource_create, mocked_user)

    @pytest.mark.asyncio
    async def test_create_policy_restricted_template_denied(
        self,
        mock_resource_service,
        mock_resource_crud,
        mock_template_crud,
        template_response,
        mocked_resource,
        mocked_user_response,
        monkeypatch,
    ):
        template_response.abstract = True
        template_response.policy_restricted = True
        mock_template_crud.get_by_id.return_value = template_response

        mock_access = AsyncMock(return_value=False)
        monkeypatch.setattr("application.resources.service.user_has_access_to_entity", mock_access)

        resource_create = ResourceCreate(
            name=mocked_resource.name,
            template_id=template_response.id,
        )

        with pytest.raises(AccessDenied, match="permission to create a resource from template"):
            await mock_resource_service.create_resource(resource_create, mocked_user_response)

        mock_access.assert_awaited_once_with(mocked_user_response, template_response.id, "read", "template")
        mock_resource_crud.create.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_create_policy_restricted_template_allowed(
        self,
        mock_resource_service,
        mock_resource_crud,
        mock_template_crud,
        template_response,
        mocked_resource,
        resource_response,
        mocked_user_response,
        monkeypatch,
    ):
        template_response.abstract = True
        template_response.policy_restricted = True
        mocked_resource.abstract = True
        resource_response.abstract = True
        mock_template_crud.get_by_id.return_value = template_response

        mock_access = AsyncMock(return_value=True)
        monkeypatch.setattr("application.resources.service.user_has_access_to_entity", mock_access)

        new_resource = Resource(
            name=mocked_resource.name,
            template_id=template_response.id,
            created_by=mocked_user_response.id,
            revision_number=1,
        )
        mock_resource_crud.create.return_value = new_resource
        mock_resource_crud.get_by_id.return_value = mocked_resource
        monkeypatch.setattr(ResourceResponse, "model_validate", Mock(return_value=resource_response))

        resource_create = ResourceCreate(
            name=mocked_resource.name,
            template_id=template_response.id,
        )

        result = await mock_resource_service.create_resource(resource_create, mocked_user_response)

        mock_access.assert_awaited_once_with(mocked_user_response, template_response.id, "read", "template")
        mock_resource_crud.create.assert_awaited_once()
        assert result == mocked_resource

    @pytest.mark.asyncio
    async def test_create_unrestricted_template_skips_policy_check(
        self,
        mock_resource_service,
        mock_resource_crud,
        mock_template_crud,
        template_response,
        mocked_resource,
        resource_response,
        mocked_user_response,
        monkeypatch,
    ):
        template_response.abstract = True
        template_response.policy_restricted = False
        mocked_resource.abstract = True
        resource_response.abstract = True
        mock_template_crud.get_by_id.return_value = template_response

        mock_access = AsyncMock(return_value=False)
        monkeypatch.setattr("application.resources.service.user_has_access_to_entity", mock_access)

        new_resource = Resource(
            name=mocked_resource.name,
            template_id=template_response.id,
            created_by=mocked_user_response.id,
            revision_number=1,
        )
        mock_resource_crud.create.return_value = new_resource
        mock_resource_crud.get_by_id.return_value = mocked_resource
        monkeypatch.setattr(ResourceResponse, "model_validate", Mock(return_value=resource_response))

        resource_create = ResourceCreate(
            name=mocked_resource.name,
            template_id=template_response.id,
        )

        result = await mock_resource_service.create_resource(resource_create, mocked_user_response)

        mock_access.assert_not_awaited()
        mock_resource_crud.create.assert_awaited_once()
        assert result == mocked_resource

    @pytest.mark.asyncio
    async def test_create_resource_with_allowed_provider_integration_types_failure(
        self,
        mock_resource_service,
        mocked_user,
        mocked_template,
        mock_template_crud,
        mock_integration_crud,
        mock_resource_crud,
        mocked_integration,
        mocked_resource,
        source_code_version,
        mock_source_code_version_crud,
        mock_user_permissions,
        monkeypatch,
    ):
        source_code_version.template_id = mocked_template.id
        mocked_template.configuration["allowed_provider_integration_types"] = ["gcp"]
        mocked_template.abstract = False
        mocked_integration.integration_provider = "aws"
        resource_create = ResourceCreate(
            name=mocked_resource.name,
            template_id=mocked_template.id,
            source_code_version_id=source_code_version.id,
            integration_ids=[mocked_integration.id],
        )

        requester = mocked_user
        mock_template_crud.get_by_id.return_value = mocked_template
        mock_integration_crud.get_all.return_value = [mocked_integration]
        mock_source_code_version_crud.get_by_id.return_value = source_code_version
        mock_resource_crud.create.return_value = mocked_resource
        mock_resource_crud.get_by_id.return_value = mocked_resource
        mock_user_permissions(["read", "write"], monkeypatch, "core.users.functions.user_entity_permissions")

        with pytest.raises(
            ValueError,
            match=f"Integration {mocked_integration.id} has provider {mocked_integration.integration_provider} "
            "which is not allowed for the template",
        ):
            await mock_resource_service.create(resource_create, requester)

    @pytest.mark.asyncio
    async def test_create_resource_with_one_resource_per_integration_failure(
        self,
        mock_resource_service,
        mocked_user,
        mocked_template,
        mock_template_crud,
        mock_integration_crud,
        mock_resource_crud,
        mocked_integration,
        mocked_resource,
        source_code_version,
        mock_source_code_version_crud,
        mock_user_permissions,
        monkeypatch,
    ):
        source_code_version.template_id = mocked_template.id
        mocked_template.configuration["one_resource_per_integration"] = ["aws"]
        mocked_template.abstract = False
        resource_create = ResourceCreate(
            name=mocked_resource.name,
            template_id=mocked_template.id,
            source_code_version_id=source_code_version.id,
            integration_ids=[mocked_integration.id],
        )

        requester = mocked_user
        mock_template_crud.get_by_id.return_value = mocked_template
        mock_integration_crud.get_all.return_value = [mocked_integration]
        mock_source_code_version_crud.get_by_id.return_value = source_code_version
        mock_resource_crud.create.return_value = mocked_resource
        mock_resource_crud.get_resource_by_template_and_integrations.return_value = [mocked_resource]
        mock_user_permissions(["read", "write"], monkeypatch, "core.users.functions.user_entity_permissions")

        with pytest.raises(
            DependencyError,
            match=r"Cannot create resource because integration\(s\)",
        ) as exc:
            await mock_resource_service.create(resource_create, requester)

        assert len(exc.value.metadata) == 1

    @pytest.mark.asyncio
    async def test_create_missing_required_configuration_variables(
        self,
        mock_resource_service,
        mocked_user,
        mocked_template,
        mock_template_crud,
        mocked_resource,
        source_code_version,
        mock_source_code_version_crud,
    ):
        source_code_version.template_id = mocked_template.id
        mocked_template.configuration["required_configuration_variables"] = ["env", "region"]
        mocked_template.abstract = False
        resource_create = ResourceCreate(
            name=mocked_resource.name,
            template_id=mocked_template.id,
            source_code_version_id=source_code_version.id,
            dependency_config=[
                DependencyConfig(name="env", value="prod"),
            ],
        )

        requester = mocked_user
        mock_template_crud.get_by_id.return_value = mocked_template
        mock_source_code_version_crud.get_by_id.return_value = source_code_version

        with pytest.raises(ValueError, match="Missing required dependency config variable\\(s\\): region"):
            await mock_resource_service.create(resource_create, requester)

    @pytest.mark.asyncio
    async def test_create_abstract_missing_required_configuration_variables(
        self,
        mock_resource_service,
        mock_resource_crud,
        mocked_user,
        mocked_template,
        mock_template_crud,
        mocked_resource,
    ):
        mocked_template.configuration["required_configuration_variables"] = ["service_name"]
        mocked_template.abstract = True
        resource_create = ResourceCreate(name=mocked_resource.name, template_id=mocked_template.id)
        mock_template_crud.get_by_id.return_value = mocked_template

        with pytest.raises(ValueError, match="Missing required dependency config variable\\(s\\): service_name"):
            await mock_resource_service.create(resource_create, mocked_user)

        mock_resource_crud.create.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_create_all_required_configuration_variables_present(
        self,
        mock_resource_service,
        mock_resource_crud,
        mocked_user,
        mocked_template,
        mock_template_crud,
        mocked_resource,
        resource_response,
        source_code_version,
        mock_source_code_version_crud,
        mocked_storage,
        mock_storage_crud,
        storage_response,
        monkeypatch,
    ):
        source_code_version.template_id = mocked_template.id
        mocked_template.configuration["required_configuration_variables"] = ["env"]
        mocked_template.abstract = False
        resource_create = ResourceCreate(
            name=mocked_resource.name,
            template_id=mocked_template.id,
            source_code_version_id=source_code_version.id,
            storage_id=storage_response.id,
            storage_path="path/to/storage",
            dependency_config=[
                DependencyConfig(name="env", value="prod"),
            ],
        )

        requester = mocked_user
        mock_template_crud.get_by_id.return_value = mocked_template
        mock_source_code_version_crud.get_by_id.return_value = source_code_version
        mock_storage_crud.get_by_id.return_value = mocked_storage

        new_resource = Resource(
            name=mocked_resource.name, template_id=mocked_template.id, created_by=requester.id, revision_number=1
        )
        mock_resource_crud.create.return_value = new_resource
        mock_resource_crud.get_by_id.return_value = mocked_resource
        monkeypatch.setattr(ResourceResponse, "model_validate", Mock(return_value=resource_response))
        monkeypatch.setattr(ResourceService, "get_variable_schema", AsyncMock(return_value=[]))

        result = await mock_resource_service.create(resource_create, requester)

        assert result is not None
        mock_resource_crud.create.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_create_all_required_configuration_variables_present_via_project_inheritance(
        self,
        mock_resource_service,
        mock_project_crud,
        mock_resource_crud,
        mocked_user,
        mocked_template,
        mock_template_crud,
        mocked_resource,
        resource_response,
        source_code_version,
        mock_source_code_version_crud,
        mocked_project,
        mocked_storage,
        mock_storage_crud,
        storage_response,
        monkeypatch,
    ):
        source_code_version.template_id = mocked_template.id
        mocked_template.configuration["required_configuration_variables"] = ["env"]
        mocked_template.abstract = False
        mocked_project.dependency_config = [
            DependencyConfig(name="env", value="prod", inherited_by_children=True),
        ]
        resource_create = ResourceCreate(
            name=mocked_resource.name,
            template_id=mocked_template.id,
            source_code_version_id=source_code_version.id,
            storage_id=storage_response.id,
            storage_path="path/to/storage",
            project_id=mocked_project.id,
        )

        requester = mocked_user
        mock_template_crud.get_by_id.return_value = mocked_template
        mock_source_code_version_crud.get_by_id.return_value = source_code_version
        mock_project_crud.get_by_id.return_value = mocked_project
        mock_storage_crud.get_by_id.return_value = mocked_storage

        new_resource = Resource(
            name=mocked_resource.name, template_id=mocked_template.id, created_by=requester.id, revision_number=1
        )
        mock_resource_crud.create.return_value = new_resource
        mock_resource_crud.get_by_id.return_value = mocked_resource
        monkeypatch.setattr(ResourceResponse, "model_validate", Mock(return_value=resource_response))
        monkeypatch.setattr(ResourceService, "get_variable_schema", AsyncMock(return_value=[]))

        result = await mock_resource_service.create(resource_create, requester)

        assert result is not None
        mock_resource_crud.create.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_create_denies_integration_without_write_access(
        self,
        mock_resource_service,
        mocked_user,
        mocked_template,
        mock_template_crud,
        mock_integration_crud,
        mocked_integration,
        mocked_resource,
        source_code_version_response,
        mock_source_code_version_crud,
        mock_user_permissions,
        monkeypatch,
    ):
        resource_create = ResourceCreate(
            name=mocked_resource.name,
            template_id=mocked_template.id,
            source_code_version_id=source_code_version_response.id,
            integration_ids=[mocked_integration.id],
        )

        requester = mocked_user
        mock_template_crud.get_by_id.return_value = mocked_template
        mock_integration_crud.get_all.return_value = [mocked_integration]
        mock_source_code_version_crud.get_by_id.return_value = source_code_version_response
        mock_user_permissions(["read"], monkeypatch, "core.users.functions.user_entity_permissions")

        with pytest.raises(
            AccessDenied,
            match=f"You don't have write access to integration {mocked_integration.id}",
        ):
            await mock_resource_service.create(resource_create, requester)

    @pytest.mark.asyncio
    async def test_create_inherited_integration_is_exempt(
        self,
        mock_resource_service,
        mock_resource_crud,
        mocked_user,
        mock_integration_crud,
        mocked_integration,
        mocked_resource,
        template_response,
        resource_response,
        source_code_version_response,
        mock_source_code_version_crud,
        mock_user_permissions,
        mock_storage_crud,
        mocked_storage,
        monkeypatch,
    ):
        # parent template + parent resource that already owns the integration
        template_id = source_code_version_response.template.id
        parent_template_id = uuid4()
        template_response_with_parent = template_response
        template_response_with_parent.id = template_id
        template_response_with_parent.parents = [parent_template_id]

        parent_resource = Mock(
            id=uuid4(),
            template=Mock(id=parent_template_id),
            state=ModelState.PROVISIONED,
            integration_ids=[mocked_integration],
        )

        resource_create = ResourceCreate(
            name=mocked_resource.name,
            template_id=template_id,
            source_code_version_id=source_code_version_response.id,
            integration_ids=[mocked_integration.id],
            storage_id=mocked_storage.id,
            storage_path="path/to/storage",
            parents=[parent_resource.id],
        )

        requester = mocked_user
        mock_resource_service.template_service.get_by_id = AsyncMock(return_value=template_response_with_parent)
        mock_resource_crud.get_all.return_value = [parent_resource]
        mock_integration_crud.get_all.return_value = [mocked_integration]
        mock_source_code_version_crud.get_by_id.return_value = source_code_version_response
        mock_resource_crud.create.return_value = mocked_resource
        mock_resource_crud.get_by_id.return_value = mocked_resource
        mock_storage_crud.get_by_id.return_value = mocked_storage
        monkeypatch.setattr(ResourceResponse, "model_validate", Mock(return_value=resource_response))
        monkeypatch.setattr(ResourceService, "get_variable_schema", AsyncMock(return_value=[]))
        permissions_mock = mock_user_permissions(["read"], monkeypatch, "core.users.functions.user_entity_permissions")

        await mock_resource_service.create(resource_create, requester)

        for call in permissions_mock.await_args_list:
            assert call.args[1] != mocked_integration.id, (
                "user_entity_permissions should not be called for inherited integrations"
            )

    @pytest.mark.asyncio
    async def test_create_denies_workspace_without_write_access(
        self,
        mock_resource_service,
        mock_resource_crud,
        mock_template_crud,
        mock_storage_crud,
        mock_source_code_version_crud,
        monkeypatch,
        template_response,
        mocked_resource,
        resource_response,
        source_code_version_response,
        storage_response,
        mocked_user_response,
        mock_user_permissions,
    ):
        workspace_id = uuid4()
        resource_create = ResourceCreate(
            name=mocked_resource.name,
            template_id=template_response.id,
            source_code_version_id=source_code_version_response.id,
            storage_id=storage_response.id,
            storage_path="path/to/storage",
            workspace_id=workspace_id,
        )

        mock_template_crud.get_by_id.return_value = template_response
        mock_storage_crud.get_by_id.return_value = storage_response
        mock_source_code_version_crud.get_by_id.return_value = source_code_version_response
        mock_resource_crud.create.return_value = mocked_resource
        mock_resource_crud.get_by_id.return_value = mocked_resource
        monkeypatch.setattr(ResourceResponse, "model_validate", Mock(return_value=resource_response))
        monkeypatch.setattr(ResourceService, "get_variable_schema", AsyncMock(return_value=[]))
        mock_user_permissions(["read"], monkeypatch, "core.users.functions.user_entity_permissions")

        with pytest.raises(
            AccessDenied,
            match=f"You don't have write access to workspace {workspace_id}",
        ):
            await mock_resource_service.create(resource_create, mocked_user_response)

    @pytest.mark.asyncio
    async def test_create_denies_secret_without_write_access(
        self,
        mock_resource_service,
        mock_resource_crud,
        mock_template_crud,
        template_response,
        mocked_resource,
        source_code_version_response,
        storage_response,
        mocked_user_response,
        mock_user_permissions,
        monkeypatch,
    ):
        secret_id = uuid4()
        resource_create = ResourceCreate(
            name=mocked_resource.name,
            template_id=template_response.id,
            source_code_version_id=source_code_version_response.id,
            storage_id=storage_response.id,
            storage_path="path/to/storage",
            secret_ids=[secret_id],
        )
        mock_template_crud.get_by_id.return_value = template_response
        mock_resource_crud.get_all.return_value = []
        mock_user_permissions(["read"], monkeypatch, "core.users.functions.user_entity_permissions")

        with pytest.raises(AccessDenied, match=f"You don't have write access to secret {secret_id}"):
            await mock_resource_service.create(resource_create, mocked_user_response)

    @pytest.mark.asyncio
    async def test_create_inherited_workspace_is_exempt(
        self,
        mock_resource_service,
        mock_resource_crud,
        mocked_user,
        mocked_resource,
        template_response,
        resource_response,
        source_code_version_response,
        mock_source_code_version_crud,
        mock_user_permissions,
        mock_storage_crud,
        mocked_storage,
        monkeypatch,
    ):
        # parent resource already linked to the workspace the user can only read
        workspace_id = uuid4()
        parent_template_id = uuid4()
        template_response.id = source_code_version_response.template.id
        template_response.parents = [parent_template_id]

        parent_resource = Mock(
            id=uuid4(),
            template=Mock(id=parent_template_id),
            state=ModelState.PROVISIONED,
            integration_ids=[],
            workspace_id=workspace_id,
        )

        resource_create = ResourceCreate(
            name=mocked_resource.name,
            template_id=template_response.id,
            source_code_version_id=source_code_version_response.id,
            storage_id=mocked_storage.id,
            storage_path="path/to/storage",
            parents=[parent_resource.id],
            workspace_id=workspace_id,
        )

        mock_resource_service.template_service.get_by_id = AsyncMock(return_value=template_response)
        mock_resource_crud.get_all.return_value = [parent_resource]
        mock_source_code_version_crud.get_by_id.return_value = source_code_version_response
        mock_resource_crud.create.return_value = mocked_resource
        mock_resource_crud.get_by_id.return_value = mocked_resource
        mock_storage_crud.get_by_id.return_value = mocked_storage
        monkeypatch.setattr(ResourceResponse, "model_validate", Mock(return_value=resource_response))
        monkeypatch.setattr(ResourceService, "get_variable_schema", AsyncMock(return_value=[]))
        permissions_mock = mock_user_permissions(["read"], monkeypatch, "core.users.functions.user_entity_permissions")

        await mock_resource_service.create(resource_create, mocked_user)

        for call in permissions_mock.await_args_list:
            assert call.args[1] != workspace_id, "user_entity_permissions should not be called for inherited workspace"

    @pytest.mark.asyncio
    @pytest.mark.parametrize("scv_status", [ModelStatus.IN_PROGRESS, ModelStatus.ERROR, ModelStatus.READY])
    async def test_create_scv_not_done(
        self,
        scv_status,
        mock_resource_service,
        mocked_user,
        mocked_template,
        mock_template_crud,
        mocked_resource,
        source_code_version,
        mock_source_code_version_crud,
    ):
        source_code_version.status = scv_status
        source_code_version.template_id = mocked_template.id
        mocked_template.abstract = False
        mocked_template.status = ModelStatus.ENABLED

        resource_create = ResourceCreate(
            name=mocked_resource.name,
            template_id=mocked_template.id,
            source_code_version_id=source_code_version.id,
        )

        mock_template_crud.get_by_id.return_value = mocked_template
        mock_source_code_version_crud.get_by_id.return_value = source_code_version

        with pytest.raises(EntityWrongState, match="Source code version is not in DONE state"):
            await mock_resource_service.create(resource_create, mocked_user)


class TestPatch:
    @pytest.mark.asyncio
    async def test_patch_denies_newly_added_integration_without_write_access(
        self,
        mock_resource_service,
        mock_resource_crud,
        mocked_user,
        mocked_resource,
        mock_user_permissions,
        monkeypatch,
    ):
        new_integration_id = uuid4()
        mocked_resource.state = ModelState.PROVISION
        mocked_resource.status = ModelStatus.READY
        mock_resource_crud.get_by_id.return_value = mocked_resource

        # Existing resource pydantic carries the original integration_ids only.
        # patch tries to add a brand new integration the user has no write access to.
        existing_pydantic = Mock(
            abstract=False,
            integration_ids=[Mock(id=mocked_resource.integration_ids[0].id)],
            template=Mock(id=mocked_resource.template_id),
            parents=[],
        )
        monkeypatch.setattr(ResourceResponse, "model_validate", Mock(return_value=existing_pydantic))

        resource_patch = ResourceUpdate(integration_ids=[new_integration_id])
        mock_user_permissions(["read"], monkeypatch, "core.users.functions.user_entity_permissions")

        with pytest.raises(
            AccessDenied,
            match=f"You don't have write access to integration {new_integration_id}",
        ):
            await mock_resource_service.update_resource(mocked_resource.id, resource_patch, mocked_user)

    @pytest.mark.asyncio
    async def test_patch_parent_inherited_integration_is_exempt(
        self,
        mock_resource_service,
        mock_resource_crud,
        mocked_user,
        mocked_integration,
        mock_user_permissions,
        monkeypatch,
    ):
        # existing resource has no integrations of its own, but its parent has one;
        # patching the resource to add the parent's integration must not be denied.
        parent_integration = Mock(id=mocked_integration.id)
        parent = Mock(integration_ids=[parent_integration])
        existing_resource = Mock(
            id=uuid4(),
            state=ModelState.PROVISION,
            status=ModelStatus.READY,
            template_id=uuid4(),
            integration_ids=[],
            parents=[parent],
            project=None,
        )
        mock_resource_crud.get_by_id.return_value = existing_resource
        monkeypatch.setattr("application.resources.service.to_dict", Mock(return_value={}))

        existing_pydantic = Mock(
            abstract=False,
            integration_ids=[],
            template=Mock(id=existing_resource.template_id),
            parents=[],
        )
        monkeypatch.setattr(ResourceResponse, "model_validate", Mock(return_value=existing_pydantic))

        mock_resource_service.template_service.get_by_id = AsyncMock(
            return_value=Mock(configuration=Mock(allowed_provider_integration_types=None))
        )
        mock_resource_service.integration_service.get_all_dto = AsyncMock(
            return_value=[Mock(id=mocked_integration.id, status=ModelStatus.ENABLED, integration_provider="aws")]
        )

        resource_patch = ResourceUpdate(integration_ids=[mocked_integration.id])
        permissions_mock = mock_user_permissions(["read"], monkeypatch, "core.users.functions.user_entity_permissions")

        await mock_resource_service.update_resource(existing_resource.id, resource_patch, mocked_user)

        for call in permissions_mock.await_args_list:
            assert call.args[1] != mocked_integration.id, (
                "user_entity_permissions should not be called for parent-inherited integrations"
            )

    @pytest.mark.asyncio
    async def test_patch_existing_integration_is_exempt(
        self,
        mock_resource_service,
        mock_resource_crud,
        mocked_user,
        mocked_resource,
        mock_user_permissions,
        monkeypatch,
    ):
        existing_integration_id = mocked_resource.integration_ids[0].id
        mocked_resource.state = ModelState.PROVISION
        mocked_resource.status = ModelStatus.READY
        mock_resource_crud.get_by_id.return_value = mocked_resource

        existing_pydantic = Mock(
            abstract=False,
            integration_ids=[Mock(id=existing_integration_id)],
            template=Mock(id=mocked_resource.template_id),
            parents=[],
        )
        monkeypatch.setattr(ResourceResponse, "model_validate", Mock(return_value=existing_pydantic))

        mock_resource_service.template_service.get_by_id = AsyncMock(
            return_value=Mock(configuration=Mock(allowed_provider_integration_types=None))
        )
        mock_resource_service.integration_service.get_all_dto = AsyncMock(
            return_value=[Mock(id=existing_integration_id, status=ModelStatus.ENABLED, integration_provider="aws")]
        )

        resource_patch = ResourceUpdate(integration_ids=[existing_integration_id])
        permissions_mock = mock_user_permissions(["read"], monkeypatch, "core.users.functions.user_entity_permissions")

        await mock_resource_service.update_resource(mocked_resource.id, resource_patch, mocked_user)

        for call in permissions_mock.await_args_list:
            assert call.args[1] != existing_integration_id, (
                "user_entity_permissions should not be called for already-attached integrations"
            )

    @pytest.mark.asyncio
    async def test_patch_postgresql_integration_fails(
        self,
        mock_resource_service,
        mock_resource_crud,
        mocked_user,
        mocked_resource,
        monkeypatch,
    ):
        existing_integration_id = mocked_resource.integration_ids[0].id
        pg_integration_id = uuid4()
        mocked_resource.state = ModelState.PROVISION
        mocked_resource.status = ModelStatus.READY
        mock_resource_crud.get_by_id.return_value = mocked_resource

        existing_pydantic = Mock(
            abstract=False,
            integration_ids=[Mock(id=existing_integration_id), Mock(id=pg_integration_id)],
            template=Mock(id=mocked_resource.template_id),
            parents=[],
        )
        monkeypatch.setattr(ResourceResponse, "model_validate", Mock(return_value=existing_pydantic))

        mock_resource_service.template_service.get_by_id = AsyncMock(
            return_value=Mock(configuration=Mock(allowed_provider_integration_types=None))
        )
        mock_resource_service.integration_service.get_all_dto = AsyncMock(
            return_value=[
                Mock(id=existing_integration_id, status=ModelStatus.ENABLED, integration_provider="aws"),
                Mock(id=pg_integration_id, status=ModelStatus.ENABLED, integration_provider="postgresql"),
            ]
        )

        resource_patch = ResourceUpdate(integration_ids=[existing_integration_id, pg_integration_id])

        with pytest.raises(ValueError, match="can be used only for TF state storage"):
            await mock_resource_service.update_resource(mocked_resource.id, resource_patch, mocked_user)

    @pytest.mark.asyncio
    async def test_patch_denies_changing_workspace_without_write_access(
        self,
        mock_resource_service,
        mock_resource_crud,
        mocked_user,
        mock_user_permissions,
        monkeypatch,
    ):
        existing_workspace_id = uuid4()
        new_workspace_id = uuid4()
        existing_resource = Mock(
            id=uuid4(),
            state=ModelState.PROVISION,
            status=ModelStatus.READY,
            template_id=uuid4(),
            integration_ids=[],
            parents=[],
            workspace_id=existing_workspace_id,
        )
        mock_resource_crud.get_by_id.return_value = existing_resource
        monkeypatch.setattr("application.resources.service.to_dict", Mock(return_value={}))

        existing_pydantic = Mock(
            abstract=False,
            integration_ids=[],
            template=Mock(id=existing_resource.template_id),
            parents=[],
        )
        monkeypatch.setattr(ResourceResponse, "model_validate", Mock(return_value=existing_pydantic))

        mock_resource_service.template_service.get_by_id = AsyncMock(
            return_value=Mock(configuration=Mock(allowed_provider_integration_types=None))
        )
        mock_resource_service.integration_service.get_all_dto = AsyncMock(return_value=[])

        resource_patch = ResourceUpdate(workspace_id=new_workspace_id)
        mock_user_permissions(["read"], monkeypatch, "core.users.functions.user_entity_permissions")

        with pytest.raises(
            AccessDenied,
            match=f"You don't have write access to workspace {new_workspace_id}",
        ):
            await mock_resource_service.update_resource(existing_resource.id, resource_patch, mocked_user)

    @pytest.mark.asyncio
    @pytest.mark.parametrize("scv_status", [ModelStatus.IN_PROGRESS, ModelStatus.ERROR, ModelStatus.READY])
    async def test_patch_scv_not_done(
        self,
        scv_status,
        mock_resource_service,
        mock_resource_crud,
        mocked_user,
        mocked_resource,
        source_code_version,
        monkeypatch,
    ):
        resource_id = uuid4()
        mocked_resource.id = resource_id
        mocked_resource.state = ModelState.PROVISIONED
        mocked_resource.status = ModelStatus.DONE
        mocked_resource.abstract = False

        source_code_version.status = scv_status
        source_code_version.template = Mock(id=mocked_resource.template_id)

        mock_resource_crud.get_by_id.return_value = mocked_resource
        existing_pydantic = Mock(
            abstract=False,
            integration_ids=[],
            template=Mock(id=mocked_resource.template_id),
            parents=[],
        )
        monkeypatch.setattr(ResourceResponse, "model_validate", Mock(return_value=existing_pydantic))
        mock_resource_service.service_source_code_version.get_by_id = AsyncMock(return_value=source_code_version)

        resource_patch = ResourceUpdate(source_code_version_id=source_code_version.id)

        with pytest.raises(EntityWrongState, match="Source code version is not in DONE state"):
            await mock_resource_service.update_resource(str(resource_id), resource_patch, mocked_user)


class TestDelete:
    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "state,status",
        [
            (ModelState.DESTROYED, ModelStatus.DONE),
            (ModelState.PROVISION, ModelStatus.REJECTED),
            (ModelState.PROVISION, ModelStatus.READY),
            (ModelState.PROVISION, ModelStatus.APPROVAL_PENDING),
        ],
    )
    async def test_delete_success(
        self,
        state,
        status,
        mock_resource_service,
        mock_resource_crud,
        mocked_resource,
        mock_log_crud,
        mock_revision_handler,
        mock_audit_log_handler,
        mock_task_entity_crud,
        mock_permission_crud,
        mock_subscription_crud,
        mock_user_dto,
    ):
        existing_resource = mocked_resource
        existing_resource.state = state
        existing_resource.status = status

        mock_resource_crud.get_by_id.return_value = existing_resource
        await mock_resource_service.delete(resource_id=existing_resource.id, requester=mock_user_dto)

        mock_resource_crud.get_by_id.assert_awaited_once_with(existing_resource.id)
        mock_resource_crud.delete.assert_awaited_once_with(existing_resource)
        mock_log_crud.delete_by_entity_id.assert_awaited_once_with(existing_resource.id)
        mock_revision_handler.delete_revisions.assert_awaited_once_with(existing_resource.id)
        mock_audit_log_handler.create_log.assert_awaited_once()
        audit_args, audit_kwargs = mock_audit_log_handler.create_log.await_args
        assert audit_args == (existing_resource.id, mock_user_dto.id, ModelActions.DELETE)
        entity_snapshot = audit_kwargs["action_metadata"]
        assert entity_snapshot["id"] == str(existing_resource.id)
        assert entity_snapshot["name"] == existing_resource.name
        assert entity_snapshot["entityName"] == "resource"
        assert entity_snapshot["state"] == state
        assert entity_snapshot["status"] == status
        mock_task_entity_crud.delete_by_entity_id.assert_awaited_once_with(existing_resource.id)
        mock_permission_crud.delete_entity_permissions.assert_awaited_once_with("resource", existing_resource.id)
        mock_subscription_crud.delete_many_by_entity_id.assert_awaited_once_with("resource", existing_resource.id)

    @pytest.mark.asyncio
    async def test_delete_resource_does_not_exist(
        self,
        mock_resource_service,
        mock_resource_crud,
        mock_log_crud,
        mock_revision_handler,
        mock_audit_log_handler,
        mock_permission_crud,
        mock_subscription_crud,
    ):
        requester = Mock(spec=UserDTO)

        mock_resource_crud.get_by_id.return_value = None

        with pytest.raises(EntityNotFound, match="Resource not found"):
            await mock_resource_service.delete(resource_id=RESOURCE_ID, requester=requester)
        mock_log_crud.delete_by_entity_id.assert_not_awaited()
        mock_revision_handler.delete_revisions.assert_not_awaited()
        mock_audit_log_handler.create_log.assert_not_awaited()
        mock_permission_crud.delete_entity_permissions.assert_not_awaited()
        mock_subscription_crud.delete_many_by_entity_id.assert_not_awaited()


class TestGetTree:
    @pytest.mark.asyncio
    async def test_get_tree_success(self, mock_resource_service, mock_resource_crud):
        raw_node = {
            "id": f"{uuid4()}",
            "template_id": uuid4(),
            "name": "Test Resource",
            "state": "state",
            "status": "status",
            "children": [],
            "parent_id": None,
            "template_name": "template1",
        }
        tree = [raw_node]
        mock_resource_crud.get_tree_to_parent.return_value = tree

        result = await mock_resource_service.get_tree(resource_id=RESOURCE_ID, direction="parents")

        mock_resource_crud.get_tree_to_parent.assert_awaited_once_with(RESOURCE_ID)
        assert result.name == "Test Resource"
        assert result.template_id == raw_node["template_id"]

    @pytest.mark.asyncio
    async def test_get_tree_does_not_exist(self, mock_resource_service, mock_resource_crud):
        mock_resource_crud.get_tree_to_parent.return_value = None

        with pytest.raises(EntityNotFound, match="Resource not found"):
            await mock_resource_service.get_tree(resource_id=RESOURCE_ID, direction="parents")

    @pytest.mark.asyncio
    async def test_get_tree_shared_dependency(self, mock_resource_service, mock_resource_crud):
        # Diamond A -> B -> D, A -> C -> D, D -> E. The recursive query returns one row per path,
        # so D and E show up more than once.
        a, b, c, d, e = (uuid4() for _ in range(5))
        names = {a: "A", b: "B", c: "C", d: "D", e: "E"}
        template_ids = {node_id: uuid4() for node_id in names}

        def row(node_id, link_id):
            return {
                "id": node_id,
                "template_id": template_ids[node_id],
                "child_id": link_id,
                "name": names[node_id],
                "state": "state",
                "status": "status",
                "template_name": "template1",
            }

        mock_resource_crud.get_tree_to_children.return_value = [
            row(a, None),
            row(b, a),
            row(c, a),
            row(d, b),
            row(d, c),
            row(e, d),
            row(e, d),
        ]

        result = await mock_resource_service.get_tree(resource_id=RESOURCE_ID, direction="children")

        assert result.name == "A"
        assert result.template_id == template_ids[a]
        assert [child.name for child in result.children] == ["B", "C"]
        for branch in result.children:
            assert [child.name for child in branch.children] == ["D"]
            assert [child.name for child in branch.children[0].children] == ["E"]

        node_ids = []

        def collect(node):
            node_ids.append(node.node_id)
            for child in node.children:
                collect(child)

        collect(result)
        assert len(node_ids) == len(set(node_ids)) == 7


class TestParentConfigs:
    @pytest.mark.asyncio
    async def test_get_parents_configs(self, mock_resource_service, many_resource_response):
        list_of_ids = [r.id for r in many_resource_response]
        list_of_resources_in_dict = [r.model_dump() for r in many_resource_response]
        mock_resource_service.crud.get_parents_with_configs.return_value = list_of_resources_in_dict
        mock_resource_service.crud.get_parent_ids.return_value = list_of_ids
        result = await mock_resource_service.get_parents_with_configs(
            resource_id=list_of_ids[:-1],
        )
        assert isinstance(result, list)
        assert len(result) == 4
        assert all(isinstance(item, ResourceWithConfigs) for item in result)


class TestSCVSchema:
    @pytest.mark.asyncio
    async def test_get_source_code_version_schema(self, mock_source_code_version_service, mock_resource_service):
        scv_short1 = {
            "id": uuid4(),
            "source_code_version": "test_scv",
            "source_code_folder": "test_folder/test",
        }
        scv_short2 = {
            "id": uuid4(),
            "source_code_version": "test_scv2",
            "source_code_folder": "test_folder/test2",
        }
        # Mock the return value of get_configs_by_scv_id
        mock_source_code_version_service.crud.get_configs_by_scv_id.return_value = [
            {
                "id": uuid4(),
                "index": 0,
                "source_code_version": scv_short1,
                "required": False,
                "default": None,
                "frozen": False,
                "unique": False,
                "name": "Config 1",
                "description": "Test config",
                "type": "string",
                "options": [],
                "reference": None,
            },
            {
                "id": uuid4(),
                "index": 1,
                "source_code_version": scv_short1,
                "required": True,
                "default": None,
                "frozen": False,
                "unique": True,
                "name": "Config 2",
                "description": "Test config 2",
                "type": "string",
                "options": [],
                "reference": None,
            },
            {
                "id": uuid4(),
                "index": 2,
                "source_code_version": scv_short1,
                "required": False,
                "default": None,
                "frozen": False,
                "unique": False,
                "name": "Config 3",
                "description": "Test config 3",
                "type": "string",
                "options": [],
                "reference": None,
            },
        ]

        # Mock the return value of get_all
        resource1 = {
            "id": uuid4(),
            "name": "Resource1",
            "template": {"id": uuid4(), "name": "Resource1", "template": "template_one"},
            "source_code_version": scv_short1,
            "storage": {"id": uuid4(), "name": "Storage1"},
            "creator": {"id": uuid4(), "name": "User1", "identifier": "user1", "provider": "provider1"},
            "variables": [
                {
                    "name": "var1",
                    "value": "value1",
                    "required": True,
                    "frozen": False,
                    "unique": False,
                },
                {
                    "name": "var2",
                    "value": "value2",
                    "required": True,
                    "frozen": False,
                    "unique": True,
                },
            ],
        }

        resource2 = {
            "id": uuid4(),
            "name": "Resource2",
            "template": {"id": uuid4(), "name": "Resource2", "template": "template_two"},
            "source_code_version": scv_short2,
            "storage": {"id": uuid4(), "name": "Storage2"},
            "creator": {"id": uuid4(), "name": "User2", "identifier": "user2", "provider": "provider2"},
            "variables": [
                {
                    "name": "var3",
                    "value": "value3",
                    "required": True,
                    "frozen": False,
                    "unique": False,
                },
                {
                    "name": "var4",
                    "value": None,
                    "required": False,
                    "frozen": False,
                    "unique": True,
                },
            ],
        }
        mock_resource_service.crud.get_all.return_value = [resource1, resource2]

        # Call the function with test data
        # TODO: finish this test


class TestGetResourceActions:
    @pytest.fixture(autouse=True)
    def opentofu_resource(self, monkeypatch):
        # the mocked resource has no source code, drift checks need OpenTofu code
        monkeypatch.setattr("application.resources.service.resource_supports_drift_check", lambda resource: True)

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "status,state,user_permissions,expected_actions",
        [
            # Wrong resource state
            (
                ModelState.PROVISION,
                ModelStatus.IN_PROGRESS,
                ["read", "write", "admin"],
                [],
            ),
            # Read permission only
            (
                ModelStatus.DONE,
                ModelState.PROVISIONED,
                ["read"],
                [],
            ),
            # Write permission
            (
                ModelStatus.DONE,
                ModelState.PROVISIONED,
                ["read", "write"],
                [
                    ModelActions.DESTROY,
                    ModelActions.CASCADE_DESTROY,
                    ModelActions.EDIT,
                    ModelActions.EXECUTE,
                    ModelActions.DOWNLOAD,
                    ModelActions.DRYRUN,
                    ModelActions.CHECK_DRIFT,
                ],
            ),
            (
                ModelStatus.READY,
                ModelState.PROVISION,
                ["read", "write"],
                [
                    ModelActions.EDIT,
                    ModelActions.EXECUTE,
                    ModelActions.DOWNLOAD,
                    ModelActions.DELETE,
                    ModelActions.DRYRUN,
                ],
            ),
            (
                ModelStatus.ERROR,
                ModelState.PROVISION,
                ["read", "write"],
                [
                    ModelActions.DESTROY,
                    ModelActions.CASCADE_DESTROY,
                    ModelActions.DOWNLOAD,
                    ModelActions.EXECUTE,
                    ModelActions.DRYRUN,
                    ModelActions.EDIT,
                ],
            ),
            (
                ModelStatus.APPROVAL_PENDING,
                ModelState.PROVISION,
                ["read", "write"],
                [ModelActions.EDIT, ModelActions.DRYRUN, ModelActions.DOWNLOAD, ModelActions.DELETE],
            ),
            (
                ModelStatus.APPROVAL_PENDING,
                ModelState.DESTROY,
                ["read", "write"],
                [ModelActions.DRYRUN, ModelActions.DOWNLOAD],
            ),
            (
                ModelStatus.DONE,
                ModelState.DESTROYED,
                ["read", "write"],
                [ModelActions.RECREATE],
            ),
            (ModelStatus.DONE, ModelState.DESTROYED, ["read", "write"], [ModelActions.RECREATE]),
            (
                ModelStatus.ERROR,
                ModelState.DESTROY,
                ["read", "write"],
                [
                    ModelActions.RECREATE,
                    ModelActions.DOWNLOAD,
                    ModelActions.EXECUTE,
                    ModelActions.DRYRUN,
                    ModelActions.EDIT,
                ],
            ),
            (
                ModelStatus.READY,
                ModelState.DESTROY,
                ["read", "write"],
                [
                    ModelActions.RECREATE,
                    ModelActions.DOWNLOAD,
                    ModelActions.EXECUTE,
                    ModelActions.DRYRUN,
                    ModelActions.EDIT,
                ],
            ),
            (ModelStatus.REJECTED, ModelState.PROVISION, ["read", "write"], [ModelActions.RECREATE]),
            # Admin permission
            (
                ModelStatus.APPROVAL_PENDING,
                ModelState.PROVISION,
                ["read", "write", "admin"],
                [
                    ModelActions.EDIT,
                    ModelActions.DRYRUN,
                    ModelActions.DOWNLOAD,
                    ModelActions.APPROVE,
                    ModelActions.REJECT,
                    ModelActions.DELETE,
                ],
            ),
            (
                ModelStatus.ERROR,
                ModelState.PROVISION,
                ["read", "write", "admin"],
                [
                    ModelActions.DESTROY,
                    ModelActions.CASCADE_DESTROY,
                    ModelActions.DOWNLOAD,
                    ModelActions.EXECUTE,
                    ModelActions.DRYRUN,
                    ModelActions.EDIT,
                ],
            ),
            (
                ModelStatus.DONE,
                ModelState.DESTROYED,
                ["read", "write", "admin"],
                [ModelActions.RECREATE, ModelActions.DELETE],
            ),
            (
                ModelStatus.ERROR,
                ModelState.DESTROY,
                ["read", "write"],
                [
                    ModelActions.RECREATE,
                    ModelActions.DOWNLOAD,
                    ModelActions.EXECUTE,
                    ModelActions.DRYRUN,
                    ModelActions.EDIT,
                ],
            ),
            (
                ModelStatus.READY,
                ModelState.DESTROY,
                ["read", "write"],
                [
                    ModelActions.RECREATE,
                    ModelActions.DOWNLOAD,
                    ModelActions.EXECUTE,
                    ModelActions.DRYRUN,
                    ModelActions.EDIT,
                ],
            ),
            (ModelStatus.REJECTED, ModelState.PROVISION, ["read", "write"], [ModelActions.RECREATE]),
        ],
    )
    async def test_get_resource_user_actions_without_temporary_state(
        self,
        status,
        state,
        user_permissions,
        expected_actions,
        mock_resource_service,
        mock_resource_crud,
        mocked_resource,
        monkeypatch,
        mock_user_dto,
        mock_user_permissions,
        mocked_resource_temp_state_handler,
    ):
        resource_id = uuid4()
        existing_resource = mocked_resource
        existing_resource.id = resource_id
        existing_resource.status = status
        existing_resource.state = state

        mocked_resource_temp_state_handler.get_by_resource_id.return_value = None
        mock_user_permissions(user_permissions, monkeypatch, "application.resources.functions.user_entity_permissions")
        mock_resource_crud.get_by_id.return_value = mocked_resource

        result = await mock_resource_service.get_actions(resource_id=mocked_resource.id, requester=mock_user_dto)

        assert sorted(result) == sorted(expected_actions)

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "status,state,user_permissions,expected_actions",
        [
            # Write permission
            (
                ModelStatus.DONE,
                ModelState.PROVISIONED,
                ["read", "write"],
                [
                    ModelActions.DESTROY,
                    ModelActions.CASCADE_DESTROY,
                    ModelActions.EDIT,
                    ModelActions.EXECUTE,
                    ModelActions.DOWNLOAD,
                    "has_temporary_state",
                    "dryrun_with_temp_state",
                    ModelActions.DRYRUN,
                    ModelActions.CHECK_DRIFT,
                ],
            ),
            (
                ModelStatus.READY,
                ModelState.PROVISION,
                ["read", "write"],
                [
                    ModelActions.EDIT,
                    ModelActions.EXECUTE,
                    ModelActions.DOWNLOAD,
                    ModelActions.DELETE,
                    "has_temporary_state",
                    "dryrun_with_temp_state",
                    ModelActions.DRYRUN,
                ],
            ),
            # Admin permission
            (
                ModelStatus.DONE,
                ModelState.PROVISIONED,
                ["read", "write", "admin"],
                [
                    ModelActions.DESTROY,
                    ModelActions.CASCADE_DESTROY,
                    ModelActions.EDIT,
                    ModelActions.EXECUTE,
                    ModelActions.DOWNLOAD,
                    "has_temporary_state",
                    "dryrun_with_temp_state",
                    ModelActions.APPROVE,
                    ModelActions.REJECT,
                    ModelActions.DRYRUN,
                    ModelActions.CHECK_DRIFT,
                ],
            ),
            (
                ModelStatus.READY,
                ModelState.PROVISION,
                ["read", "write", "admin"],
                [
                    ModelActions.EDIT,
                    ModelActions.EXECUTE,
                    ModelActions.DOWNLOAD,
                    ModelActions.DELETE,
                    "has_temporary_state",
                    "dryrun_with_temp_state",
                    ModelActions.APPROVE,
                    ModelActions.REJECT,
                    ModelActions.DRYRUN,
                ],
            ),
            (
                ModelStatus.ERROR,
                ModelState.DESTROY,
                ["read", "write"],
                [
                    ModelActions.RECREATE,
                    ModelActions.DOWNLOAD,
                    ModelActions.EXECUTE,
                    ModelActions.DRYRUN,
                    ModelActions.EDIT,
                    "has_temporary_state",
                    "dryrun_with_temp_state",
                ],
            ),
            (
                ModelStatus.ERROR,
                ModelState.DESTROY,
                ["read", "write", "admin"],
                [
                    ModelActions.RECREATE,
                    ModelActions.DOWNLOAD,
                    ModelActions.EXECUTE,
                    ModelActions.DRYRUN,
                    ModelActions.EDIT,
                    "has_temporary_state",
                    "dryrun_with_temp_state",
                    ModelActions.APPROVE,
                    ModelActions.REJECT,
                ],
            ),
        ],
    )
    async def test_get_resource_user_actions_with_temporary_state(
        self,
        status,
        state,
        user_permissions,
        expected_actions,
        mock_resource_service,
        mock_resource_crud,
        mocked_resource,
        monkeypatch,
        mock_user_dto,
        mock_user_permissions,
        mocked_resource_temp_state_handler,
        mocked_resource_temp_state,
    ):
        resource_id = uuid4()
        existing_resource = mocked_resource
        existing_resource.id = resource_id
        existing_resource.status = status
        existing_resource.state = state

        mocked_resource_temp_state_handler.get_by_resource_id.return_value = mocked_resource_temp_state
        mock_user_permissions(user_permissions, monkeypatch, "application.resources.functions.user_entity_permissions")
        mock_resource_crud.get_by_id.return_value = mocked_resource

        result = await mock_resource_service.get_actions(resource_id=mocked_resource.id, requester=mock_user_dto)

        assert sorted(result) == sorted(expected_actions)


class TestSyncWorkspace:
    @pytest.mark.asyncio
    async def test_sync_workspace_resource_not_found(
        self,
        mock_resource_service,
        mock_resource_crud,
    ):
        mock_resource_crud.get_by_id.return_value = None
        requester = Mock(spec=UserDTO)

        with pytest.raises(EntityNotFound, match="Resource not found"):
            await mock_resource_service.sync_workspace(resource_id=RESOURCE_ID, requester=requester)

        mock_resource_crud.get_by_id.assert_awaited_once_with(RESOURCE_ID)

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "state",
        [
            ModelState.PROVISION,
            ModelState.DESTROY,
        ],
    )
    async def test_sync_workspace_wrong_state(
        self,
        state,
        mock_resource_service,
        mock_resource_crud,
        mocked_resource,
    ):
        mocked_resource.state = state
        mock_resource_crud.get_by_id.return_value = mocked_resource
        requester = Mock(spec=UserDTO)

        with pytest.raises(ValueError, match="Resource cannot be synced because of the wrong state"):
            await mock_resource_service.sync_workspace(resource_id=str(mocked_resource.id), requester=requester)

        mock_resource_crud.get_by_id.assert_awaited_once_with(str(mocked_resource.id))

    @pytest.mark.asyncio
    async def test_sync_workspace_no_workspace_id(
        self,
        mock_resource_service,
        mock_resource_crud,
        mocked_resource,
    ):
        mocked_resource.state = ModelState.PROVISIONED
        mocked_resource.workspace_id = None
        mock_resource_crud.get_by_id.return_value = mocked_resource
        requester = Mock(spec=UserDTO)

        with pytest.raises(EntityNotFound, match="Resource doesn't have assigned workspace"):
            await mock_resource_service.sync_workspace(resource_id=str(mocked_resource.id), requester=requester)

        mock_resource_crud.get_by_id.assert_awaited_once_with(str(mocked_resource.id))

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "state",
        [
            ModelState.PROVISIONED,
            ModelState.DESTROYED,
        ],
    )
    async def test_sync_workspace_success(
        self,
        state,
        mock_resource_service,
        mock_resource_crud,
        mock_event_sender,
        mock_audit_log_handler,
        mocked_resource,
        mock_user_dto,
    ):
        mocked_resource.state = state
        mocked_resource.workspace_id = uuid4()
        mock_resource_crud.get_by_id.return_value = mocked_resource

        result = await mock_resource_service.sync_workspace(
            resource_id=str(mocked_resource.id), requester=mock_user_dto
        )

        mock_resource_crud.get_by_id.assert_awaited_once_with(str(mocked_resource.id))
        mock_audit_log_handler.create_log.assert_awaited_once_with(
            mocked_resource.id,
            mock_user_dto.id,
            ModelActions.SYNC,
            revision_number=mocked_resource.revision_number,
        )
        mock_event_sender.send_task.assert_awaited_once_with(
            mocked_resource.id,
            requester=mock_user_dto,
            action=ModelActions.SYNC,
            audit_log_id=mock_audit_log_handler.audit_log_id,
        )
        assert result == mocked_resource


class TestResourceProjectMustBeEnabled:
    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        ("project_status", "error", "message"),
        [
            (ModelStatus.DISABLED, EntityWrongState, "Project is not enabled"),
            (None, EntityNotFound, "Project not found"),
        ],
    )
    async def test_create_requires_enabled_project(
        self,
        mock_resource_service,
        mock_project_crud,
        mock_resource_crud,
        mock_template_crud,
        mocked_template,
        mocked_project,
        mocked_user,
        project_status,
        error,
        message,
    ):
        mock_template_crud.get_by_id.return_value = mocked_template
        if project_status is None:
            mock_project_crud.get_by_id.return_value = None
        else:
            mocked_project.status = project_status
            mock_project_crud.get_by_id.return_value = mocked_project

        resource_create = ResourceCreate(name="r", template_id=mocked_template.id, project_id=mocked_project.id)

        with pytest.raises(error, match=message):
            await mock_resource_service.create(resource_create, mocked_user)
        mock_resource_crud.create.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_update_cannot_move_to_disabled_project(
        self, mock_resource_service, mock_project_crud, mock_resource_crud, mocked_resource, mocked_project, mocked_user
    ):
        mocked_resource.state = ModelState.PROVISION
        mocked_resource.status = ModelStatus.READY
        mocked_resource.project_id = None
        mock_resource_crud.get_by_id.return_value = mocked_resource
        mocked_project.status = ModelStatus.DISABLED
        mock_project_crud.get_by_id.return_value = mocked_project

        with pytest.raises(EntityWrongState, match="Project is not enabled"):
            await mock_resource_service.update_resource(
                str(mocked_resource.id), ResourceUpdate(project_id=mocked_project.id), mocked_user
            )
        mock_resource_crud.update.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_update_keeping_disabled_project_is_not_blocked(
        self, mock_resource_service, mock_project_crud, mock_resource_crud, mocked_resource, mocked_project, mocked_user
    ):
        # a resource already in a project that got disabled can still be edited
        mocked_resource.state = ModelState.PROVISION
        mocked_resource.status = ModelStatus.READY
        mocked_resource.project_id = mocked_project.id
        mock_resource_crud.get_by_id.return_value = mocked_resource
        mocked_project.status = ModelStatus.DISABLED
        mock_project_crud.get_by_id.return_value = mocked_project

        await mock_resource_service.update_resource(
            str(mocked_resource.id), ResourceUpdate(project_id=mocked_project.id), mocked_user
        )
        mock_project_crud.get_by_id.assert_not_awaited()

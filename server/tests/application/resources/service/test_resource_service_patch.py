from unittest.mock import ANY, AsyncMock, Mock, call
from uuid import uuid4

import pytest

from application.resources.schema import (
    ResourceResponse,
    ResourceUpdate,
)
from application.common.schema import DependencyTag
from core.base_models import PatchBodyModel
from core.config import InfrakitchenConfig
from core.constants.model import EventType, ModelActions, ModelState, ModelStatus
from core.errors import DependencyError, EntityNotFound, EntityWrongState
from core.users.model import UserDTO
from core.utils.model_tools import model_db_dump

RESOURCE_ID = "abc123"


class TestPatch:
    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "state,status, expected_state, expected_status",
        [
            (ModelState.PROVISIONED, ModelStatus.DONE, ModelState.PROVISIONED, ModelStatus.DONE),
            (ModelState.PROVISIONED, ModelStatus.READY, ModelState.PROVISIONED, ModelStatus.READY),
            (ModelState.PROVISION, ModelStatus.READY, ModelState.PROVISION, ModelStatus.READY),
            (ModelState.PROVISION, ModelStatus.ERROR, ModelState.PROVISION, ModelStatus.ERROR),
            (ModelState.DESTROY, ModelStatus.ERROR, ModelState.DESTROY, ModelStatus.ERROR),
            (ModelState.DESTROY, ModelStatus.READY, ModelState.DESTROY, ModelStatus.READY),
        ],
    )
    async def test_patch_success_and_create_temp_state(
        self,
        state,
        status,
        expected_state,
        expected_status,
        mock_resource_service,
        mock_resource_crud,
        mock_revision_handler,
        mock_audit_log_handler,
        mock_event_sender,
        mocked_resource,
        mocked_user_response,
        mocked_resource_temp_state_handler,
    ):
        mock_resource_service.publish_notification_event = AsyncMock()
        resource_patch = ResourceUpdate(description="Resource description")
        resource_id = uuid4()
        existing_resource = mocked_resource
        updated_resource = mocked_resource
        existing_resource.id = resource_id
        existing_resource.state = state
        existing_resource.status = status
        existing_resource.abstract = True

        updated_resource.id = resource_id
        updated_resource.state = expected_state
        updated_resource.status = expected_status
        updated_resource.abstract = True

        mock_resource_crud.get_by_id.return_value = existing_resource
        requester = mocked_user_response

        result = await mock_resource_service.update_resource(
            resource_id=resource_id, resource=resource_patch, requester=requester
        )

        assert result.state == expected_state
        assert result.status == expected_status

        mock_resource_crud.get_by_id.assert_awaited_once_with(resource_id)

        mocked_resource_temp_state_handler.set_resource_temp_state.assert_awaited_once_with(
            resource_id=resource_id, value=resource_patch.model_dump(exclude_unset=True), created_by=requester.id
        )

        response = ResourceResponse.model_validate(updated_resource)
        mock_event_sender.send_event.assert_awaited_once_with(response, ModelActions.UPDATE)

        mock_audit_log_handler.create_log.assert_not_awaited()
        mock_resource_crud.patch.assert_not_awaited()
        mock_revision_handler.handle_revision.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_patch_with_temp_state_notifies_approvers(
        self,
        mock_resource_service,
        mock_resource_crud,
        mock_event_sender,
        mocked_resource,
        mocked_user_response,
    ):
        mock_resource_service.publish_notification_event = AsyncMock()
        mocked_resource.id = uuid4()
        mocked_resource.state = ModelState.PROVISIONED
        mocked_resource.status = ModelStatus.DONE
        mocked_resource.abstract = True
        mock_resource_crud.get_by_id.return_value = mocked_resource

        await mock_resource_service.update_resource(
            resource_id=mocked_resource.id,
            resource=ResourceUpdate(description="Resource description"),
            requester=mocked_user_response,
        )

        events = [c.args[0] for c in mock_event_sender.send_notification.await_args_list]
        approval_events = [e for e in events if e.event_type == EventType.APPROVAL_REQUIRED]
        assert len(approval_events) == 1
        event = approval_events[0]
        assert event.entity_id == str(mocked_resource.id)
        assert event.entity_name == mocked_resource.name
        assert event.actor_id == str(mocked_user_response.id)
        # Subscribers aren't told about an edit until it is approved
        mock_resource_service.publish_notification_event.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_patch_resource_does_not_exist(self, mock_resource_service, mock_resource_crud, mock_user_dto):
        resource_update = Mock(spec=ResourceUpdate)
        mock_resource_crud.get_by_id.return_value = None

        with pytest.raises(EntityNotFound, match="Resource not found"):
            await mock_resource_service.update_resource(
                resource_id=RESOURCE_ID, resource=resource_update, requester=mock_user_dto
            )

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "state,status",
        [
            (ModelState.PROVISION, ModelStatus.QUEUED),
            (ModelState.DESTROY, ModelStatus.APPROVAL_PENDING),
            (ModelState.DESTROY, ModelStatus.IN_PROGRESS),
            (ModelState.DESTROYED, ModelStatus.DONE),
            (ModelState.PROVISIONED, ModelStatus.IN_PROGRESS),
        ],
    )
    async def test_patch_resource_has_invalid_status(
        self, state, status, mock_resource_service, mock_resource_crud, mocked_resource, mock_user_dto
    ):
        resource_update = ResourceUpdate(description="Resource description")

        existing_resource = mocked_resource
        existing_resource.id = uuid4()
        existing_resource.status = status
        existing_resource.state = state
        existing_resource.source_code_version_id = None
        mock_resource_crud.get_by_id.return_value = existing_resource

        with pytest.raises(ValueError, match="Entity cannot be updated, has wrong"):
            await mock_resource_service.update_resource(
                resource_id=existing_resource.id, resource=resource_update, requester=mock_user_dto
            )

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "state,status,expected_state,expected_status",
        [
            (ModelState.PROVISIONED, ModelStatus.DONE, ModelState.PROVISIONED, ModelStatus.DONE),
            (ModelState.PROVISIONED, ModelStatus.ERROR, ModelState.PROVISIONED, ModelStatus.ERROR),
            (ModelState.PROVISIONED, ModelStatus.READY, ModelState.PROVISIONED, ModelStatus.READY),
            (ModelState.PROVISION, ModelStatus.READY, ModelState.PROVISION, ModelStatus.READY),
            (ModelState.PROVISION, ModelStatus.ERROR, ModelState.PROVISION, ModelStatus.ERROR),
        ],
    )
    async def test_patch_all_fields(
        self,
        state,
        status,
        expected_state,
        expected_status,
        mock_resource_service,
        mock_template_crud,
        mocked_template,
        mock_resource_crud,
        mocked_user_response,
        mocked_resource,
        mocked_resource_temp_state_handler,
        mock_revision_handler,
        mock_user_permissions,
        monkeypatch,
    ):
        mock_resource_service.publish_notification_event = AsyncMock()
        resource_patch = ResourceUpdate(
            name="name",
            description="desc",
            source_code_version_id=uuid4(),
            integration_ids=[],
            secret_ids=[],
            labels=["label1"],
            workspace_id=uuid4(),
            variables=[],
            dependency_tags=[],
            dependency_config=[],
        )
        resource_patch.source_code_version_id = None
        resource_patch.storage_id = None
        resource_patch.storage_path = None

        resource_id = uuid4()
        existing_resource = mocked_resource
        existing_resource.id = resource_id
        existing_resource.state = state
        existing_resource.status = status

        mock_resource_crud.get_by_id.return_value = existing_resource
        mock_resource_service.resource_temp_state_handler = mocked_resource_temp_state_handler
        mock_resource_service.revision_handler = mock_revision_handler
        mock_template_crud.get_by_id.return_value = mocked_template
        mock_user_permissions(
            ["read", "write", "admin"], monkeypatch, "application.resources.service.user_entity_permissions"
        )
        mock_user_permissions(["read", "write", "admin"], monkeypatch, "core.users.functions.user_entity_permissions")

        result = await mock_resource_service.update_resource(
            resource_id=str(resource_id), resource=resource_patch, requester=mocked_user_response
        )

        assert result.state == expected_state
        assert result.status == expected_status
        mock_resource_crud.get_by_id.assert_awaited_once_with(str(resource_id))
        expected_resource = {
            key: value
            for key, value in model_db_dump(resource_patch, exclude_unset=True).items()
            if value != getattr(existing_resource, key)
        }
        mocked_resource_temp_state_handler.set_resource_temp_state.assert_awaited_once_with(
            resource_id=resource_id, value=expected_resource, created_by=mocked_user_response.id
        )

    @pytest.mark.asyncio
    async def test_patch_back_to_applied_value_discards_pending_change(
        self,
        mock_resource_service,
        mock_resource_crud,
        mocked_resource,
        mocked_user_response,
        mocked_resource_temp_state_handler,
        mock_revision_handler,
        mock_event_sender,
        mock_user_permissions,
        monkeypatch,
    ):
        resource_id = uuid4()
        mocked_resource.id = resource_id
        mocked_resource.state = ModelState.PROVISIONED
        mocked_resource.status = ModelStatus.DONE
        mock_resource_crud.get_by_id.return_value = mocked_resource
        mock_resource_service.resource_temp_state_handler = mocked_resource_temp_state_handler
        mock_resource_service.revision_handler = mock_revision_handler
        mocked_resource_temp_state_handler.discard_keys = AsyncMock(return_value=True)
        mock_user_permissions(
            ["read", "write", "admin"], monkeypatch, "application.resources.service.user_entity_permissions"
        )
        mock_user_permissions(["read", "write", "admin"], monkeypatch, "core.users.functions.user_entity_permissions")

        resource_patch = ResourceUpdate(description=mocked_resource.description)
        await mock_resource_service.update_resource(
            resource_id=str(resource_id), resource=resource_patch, requester=mocked_user_response
        )

        mocked_resource_temp_state_handler.discard_keys.assert_awaited_once_with(resource_id, ["description"])
        mocked_resource_temp_state_handler.set_resource_temp_state.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_patch_back_to_default_value_discards_pending_change(
        self,
        mock_resource_service,
        mock_resource_crud,
        mocked_resource,
        mocked_user_response,
        mocked_resource_temp_state_handler,
        mock_revision_handler,
        mock_event_sender,
        mock_user_permissions,
        monkeypatch,
    ):
        resource_id = uuid4()
        mocked_resource.id = resource_id
        mocked_resource.state = ModelState.PROVISIONED
        mocked_resource.status = ModelStatus.DONE
        mocked_resource.labels = []
        mock_resource_crud.get_by_id.return_value = mocked_resource
        mock_resource_service.resource_temp_state_handler = mocked_resource_temp_state_handler
        mock_resource_service.revision_handler = mock_revision_handler
        mocked_resource_temp_state_handler.discard_keys = AsyncMock(return_value=True)
        mock_user_permissions(
            ["read", "write", "admin"], monkeypatch, "application.resources.service.user_entity_permissions"
        )
        mock_user_permissions(["read", "write", "admin"], monkeypatch, "core.users.functions.user_entity_permissions")

        # labels=[] is the field default, so it is dropped from the change body
        resource_patch = ResourceUpdate(labels=[])
        await mock_resource_service.update_resource(
            resource_id=str(resource_id), resource=resource_patch, requester=mocked_user_response
        )

        mocked_resource_temp_state_handler.discard_keys.assert_awaited_once_with(resource_id, ["labels"])
        mocked_resource_temp_state_handler.set_resource_temp_state.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_patch_partial_revert_keeps_only_changed_fields_pending(
        self,
        mock_resource_service,
        mock_resource_crud,
        mocked_resource,
        mocked_user_response,
        mocked_resource_temp_state_handler,
        mock_revision_handler,
        mock_event_sender,
        mock_user_permissions,
        monkeypatch,
    ):
        resource_id = uuid4()
        mocked_resource.id = resource_id
        mocked_resource.state = ModelState.PROVISIONED
        mocked_resource.status = ModelStatus.DONE
        mock_resource_crud.get_by_id.return_value = mocked_resource
        mock_resource_service.resource_temp_state_handler = mocked_resource_temp_state_handler
        mock_resource_service.revision_handler = mock_revision_handler
        mock_resource_service.publish_approval_required_event = AsyncMock()
        mocked_resource_temp_state_handler.discard_keys = AsyncMock(return_value=True)
        mock_user_permissions(
            ["read", "write", "admin"], monkeypatch, "application.resources.service.user_entity_permissions"
        )
        mock_user_permissions(["read", "write", "admin"], monkeypatch, "core.users.functions.user_entity_permissions")

        resource_patch = ResourceUpdate(description=mocked_resource.description, labels=["changed-label"])
        await mock_resource_service.update_resource(
            resource_id=str(resource_id), resource=resource_patch, requester=mocked_user_response
        )

        mocked_resource_temp_state_handler.discard_keys.assert_awaited_once_with(resource_id, ["description"])
        mocked_resource_temp_state_handler.set_resource_temp_state.assert_awaited_once_with(
            resource_id=resource_id, value={"labels": ["changed-label"]}, created_by=mocked_user_response.id
        )

    @pytest.mark.asyncio
    async def test_patch_selected_fields_apply_directly_when_project_allows_unapproved_edits(
        self,
        mock_resource_service,
        mock_resource_crud,
        mocked_resource,
        mocked_project,
        mocked_user_response,
        mocked_resource_temp_state_handler,
        mock_event_sender,
        mock_audit_log_handler,
        mock_revision_handler,
    ):
        mock_resource_service.publish_notification_event = AsyncMock()
        resource_id = uuid4()
        updated_resource = mocked_resource
        updated_resource.id = resource_id
        updated_resource.project = mocked_project
        updated_resource.project.configuration = {"allow_unapproved_metadata_edits": ["description", "labels"]}
        updated_resource.state = ModelState.PROVISIONED
        updated_resource.status = ModelStatus.DONE
        updated_resource.revision_number = 4
        mock_revision_handler.handle_revision.return_value = 5

        resource_patch = ResourceUpdate(description="Updated description", labels=["ops", "documented"])

        mock_resource_crud.get_by_id.side_effect = [updated_resource, updated_resource]

        result = await mock_resource_service.update_resource(
            resource_id=str(resource_id), resource=resource_patch, requester=mocked_user_response
        )

        assert result is updated_resource
        mock_resource_crud.update.assert_awaited_once_with(
            updated_resource,
            model_db_dump(resource_patch, exclude_unset=True, exclude_defaults=True),
        )
        mocked_resource_temp_state_handler.set_resource_temp_state.assert_not_awaited()
        # An edit applied without approval is still a change: it gets a revision and an audit row
        mock_revision_handler.handle_revision.assert_awaited_once_with(updated_resource)
        mock_audit_log_handler.create_log.assert_awaited_once_with(
            resource_id,
            mocked_user_response.id,
            ModelActions.UPDATE,
            revision_number=5,
            set_current=True,
        )

        response = ResourceResponse.model_validate(updated_resource)
        mock_event_sender.send_event.assert_awaited_once_with(response, ModelActions.UPDATE)

    @pytest.mark.asyncio
    async def test_patch_unselected_fields_still_create_temp_state_when_project_allows_unapproved_edits(
        self,
        mock_resource_service,
        mock_resource_crud,
        mocked_resource,
        mocked_project,
        mocked_user_response,
        mocked_resource_temp_state_handler,
    ):
        mock_resource_service.publish_notification_event = AsyncMock()
        resource_id = uuid4()
        existing_resource = mocked_resource
        existing_resource.id = resource_id
        existing_resource.project = mocked_project
        existing_resource.project.configuration = {"allow_unapproved_metadata_edits": ["description"]}
        existing_resource.state = ModelState.PROVISIONED
        existing_resource.status = ModelStatus.DONE
        existing_resource.abstract = True

        resource_patch = ResourceUpdate(
            description="Updated description",
            dependency_tags=[DependencyTag(name="team", value="ops")],
        )

        mock_resource_crud.get_by_id.return_value = existing_resource

        await mock_resource_service.update_resource(
            resource_id=str(resource_id), resource=resource_patch, requester=mocked_user_response
        )

        mock_resource_crud.update.assert_not_awaited()
        mocked_resource_temp_state_handler.set_resource_temp_state.assert_awaited_once_with(
            resource_id=resource_id,
            value=model_db_dump(resource_patch, exclude_unset=True, exclude_defaults=True),
            created_by=mocked_user_response.id,
        )

    @pytest.mark.asyncio
    async def test_patch_error(self, mock_resource_service, mock_resource_crud, mocked_user_response):
        resource_update = Mock(spec=ResourceUpdate)

        error = RuntimeError("get resource fail")
        mock_resource_crud.get_by_id.side_effect = error

        with pytest.raises(RuntimeError) as exc:
            await mock_resource_service.update_resource(
                resource_id=RESOURCE_ID, resource=resource_update, requester=mocked_user_response
            )

        assert exc.value is error

    @pytest.mark.asyncio
    async def test_patch_resource_with_allowed_provider_integration_types_success(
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
    ):
        mock_resource_service.publish_notification_event = AsyncMock()
        source_code_version.template_id = mocked_template.id
        mocked_resource.state = ModelState.PROVISIONED
        mocked_resource.status = ModelStatus.DONE
        mocked_template.configuration["allowed_provider_integration_types"] = ["aws"]
        mocked_template.abstract = False
        mocked_integration.integration_provider = "aws"
        resource_patch = ResourceUpdate(
            integration_ids=[mocked_integration.id],
        )

        mock_resource_crud.get_by_id.return_value = mocked_resource
        mock_template_crud.get_by_id.return_value = mocked_template
        mock_integration_crud.get_all.return_value = [mocked_integration]
        mock_source_code_version_crud.get_by_id.return_value = source_code_version
        mock_resource_crud.patch.return_value = mocked_resource

        await mock_resource_service.update_resource(
            resource_id=mocked_resource.id, resource=resource_patch, requester=mocked_user
        )
        mock_integration_crud.get_all.assert_awaited_once()
        mock_resource_crud.get_by_id.assert_awaited_once_with(mocked_resource.id)
        mock_template_crud.get_by_id.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_patch_resource_with_disallowed_provider_integration_types_failure(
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
    ):
        mock_resource_service.publish_notification_event = AsyncMock()
        source_code_version.template_id = mocked_template.id
        mocked_resource.state = ModelState.PROVISIONED
        mocked_resource.status = ModelStatus.DONE
        mocked_template.configuration["allowed_provider_integration_types"] = ["aws"]
        mocked_template.abstract = False
        mocked_integration.integration_provider = "gcp"
        resource_patch = ResourceUpdate(
            integration_ids=[mocked_integration.id],
        )

        mock_resource_crud.get_by_id.return_value = mocked_resource
        mock_template_crud.get_by_id.return_value = mocked_template
        mock_integration_crud.get_all.return_value = [mocked_integration]
        mock_source_code_version_crud.get_by_id.return_value = source_code_version

        with pytest.raises(
            ValueError,
            match=f"Integration {mocked_integration.id} has provider {mocked_integration.integration_provider} "
            "which is not allowed for the template",
        ):
            await mock_resource_service.update_resource(
                resource_id=mocked_resource.id, resource=resource_patch, requester=mocked_user
            )


class TestPatchAction:
    # Approve action
    @pytest.mark.asyncio
    async def test_patch_approve_after_resource_created(
        self,
        mock_resource_service,
        mock_resource_crud,
        mock_audit_log_handler,
        mock_event_sender,
        mocked_resource_temp_state_handler,
        mock_revision_handler,
        mocked_user,
        mocked_resource,
    ):
        mock_resource_service.publish_notification_event = AsyncMock()
        patch_body = PatchBodyModel(action=ModelActions.APPROVE)

        resource_id = uuid4()
        existing_resource = mocked_resource
        existing_resource.id = resource_id
        existing_resource.status = ModelStatus.APPROVAL_PENDING
        existing_resource.state = ModelState.PROVISION

        mock_resource_crud.get_by_id.return_value = existing_resource
        mocked_resource_temp_state_handler.get_by_resource_id.return_value = None

        result = await mock_resource_service.patch_action(
            resource_id=resource_id, body=patch_body, requester=mocked_user
        )

        mock_resource_crud.get_by_id.assert_awaited_once_with(resource_id)
        mocked_resource_temp_state_handler.get_by_resource_id.assert_awaited_once_with(resource_id=resource_id)
        mock_resource_crud.update.assert_not_awaited()
        mock_revision_handler.handle_revision.assert_not_awaited()
        mocked_resource_temp_state_handler.delete_by_resource_id.assert_not_awaited()

        mock_audit_log_handler.create_log.assert_awaited_once_with(
            existing_resource.id, mocked_user.id, ModelActions.APPROVE, revision_number=1
        )

        response = ResourceResponse.model_validate(existing_resource)
        mock_event_sender.send_event.assert_awaited_once_with(response, ModelActions.APPROVE)

        assert result.status == ModelStatus.READY
        assert result.state == ModelState.PROVISION

    @pytest.mark.asyncio
    @pytest.mark.parametrize("action, approved", [(ModelActions.APPROVE, True), (ModelActions.REJECT, False)])
    async def test_patch_approval_decision_notifies_change_requester(
        self,
        action,
        approved,
        mock_resource_service,
        mock_resource_crud,
        mock_audit_log_handler,
        mock_event_sender,
        mocked_resource_temp_state_handler,
        mocked_user,
        mocked_resource,
    ):
        mock_resource_service.publish_notification_event = AsyncMock()
        mocked_resource.id = uuid4()
        mocked_resource.status = ModelStatus.APPROVAL_PENDING
        mocked_resource.state = ModelState.PROVISION
        mock_resource_crud.get_by_id.return_value = mocked_resource
        mocked_resource_temp_state_handler.get_by_resource_id.return_value = None
        creator_id = uuid4()
        mock_audit_log_handler.get_last_actor_id = AsyncMock(return_value=creator_id)

        await mock_resource_service.patch_action(
            resource_id=mocked_resource.id, body=PatchBodyModel(action=action), requester=mocked_user
        )

        events = [c.args[0] for c in mock_event_sender.send_notification.await_args_list]
        [event] = [e for e in events if e.event_type == EventType.APPROVAL_RESULT]
        assert (event.recipient_id, event.actor_id) == (str(creator_id), str(mocked_user.id))
        assert event.title == ("Resource change approved" if approved else "Resource change rejected")
        assert event.entity_name == mocked_resource.name
        mock_resource_service.publish_notification_event.assert_awaited_once_with(
            mocked_resource, action, mocked_user, change_requester_id=creator_id
        )

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "state, status, expected_state, expected_status",
        [
            (ModelState.PROVISIONED, ModelStatus.DONE, ModelState.PROVISIONED, ModelStatus.DONE),
            (ModelState.PROVISIONED, ModelStatus.READY, ModelState.PROVISIONED, ModelStatus.READY),
            (ModelState.PROVISION, ModelStatus.READY, ModelState.PROVISION, ModelStatus.READY),
            (ModelState.PROVISION, ModelStatus.ERROR, ModelState.PROVISION, ModelStatus.ERROR),
            (ModelState.DESTROY, ModelStatus.ERROR, ModelState.DESTROY, ModelStatus.ERROR),
            (ModelState.DESTROY, ModelStatus.READY, ModelState.DESTROY, ModelStatus.READY),
        ],
    )
    async def test_patch_approve_when_provisioned_resource_edited(
        self,
        state,
        status,
        expected_state,
        expected_status,
        mock_resource_service,
        mock_resource_crud,
        mock_audit_log_handler,
        mock_event_sender,
        mocked_resource_temp_state_handler,
        mocked_resource_temp_state,
        mock_revision_handler,
        mocked_user,
        mocked_resource,
    ):
        mock_resource_service.publish_notification_event = AsyncMock()
        patch_body = PatchBodyModel(action=ModelActions.APPROVE)

        resource_id = uuid4()
        existing_resource = mocked_resource
        existing_resource.id = resource_id
        existing_resource.status = status
        existing_resource.state = state

        mock_resource_crud.get_by_id.return_value = existing_resource
        for key, value in mocked_resource_temp_state.value.items():
            setattr(existing_resource, key, value)

        mock_resource_crud.update.return_value = existing_resource
        mocked_resource_temp_state_handler.get_by_resource_id.return_value = mocked_resource_temp_state
        # the approved edit writes revision 2 on top of revision 1
        mock_revision_handler.handle_revision.return_value = 2

        result = await mock_resource_service.patch_action(
            resource_id=resource_id, body=patch_body, requester=mocked_user
        )

        mocked_resource_temp_state_handler.get_by_resource_id.assert_awaited_once_with(resource_id=resource_id)
        mock_resource_crud.update.assert_awaited_once_with(existing_resource, mocked_resource_temp_state.value)

        mock_audit_log_handler.create_log.assert_has_calls(
            [
                call(existing_resource.id, mocked_user.id, ModelActions.APPROVE, revision_number=1),
                call(
                    existing_resource.id,
                    mocked_resource_temp_state.created_by,
                    ModelActions.UPDATE,
                    # logged after the edit is applied, against the new revision
                    revision_number=2,
                    # the approve row stays the request's main row
                    set_current=False,
                ),
            ]
        )
        mock_revision_handler.handle_revision.assert_awaited_once_with(existing_resource)
        mocked_resource_temp_state_handler.delete_by_resource_id.assert_awaited_once_with(
            resource_id=existing_resource.id
        )

        mock_resource_crud.refresh.assert_has_calls([call(existing_resource)])

        response = ResourceResponse.model_validate(existing_resource)
        mock_event_sender.send_event.assert_awaited_once_with(response, ModelActions.APPROVE)

        assert result.status == expected_status
        assert result.state == expected_state

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "state, status, expected_state, expected_status",
        [
            (ModelState.PROVISIONED, ModelStatus.DONE, ModelState.PROVISIONED, ModelStatus.READY),
            (ModelState.PROVISIONED, ModelStatus.READY, ModelState.PROVISIONED, ModelStatus.READY),
            (ModelState.PROVISION, ModelStatus.READY, ModelState.PROVISION, ModelStatus.READY),
            (ModelState.PROVISION, ModelStatus.ERROR, ModelState.PROVISION, ModelStatus.READY),
            (ModelState.DESTROY, ModelStatus.ERROR, ModelState.DESTROY, ModelStatus.READY),
        ],
    )
    async def test_patch_approve_when_provisioned_resource_edited_include_variables(
        self,
        state,
        status,
        expected_state,
        expected_status,
        mock_resource_service,
        mock_resource_crud,
        mock_audit_log_handler,
        mock_event_sender,
        mocked_resource_temp_state_handler,
        mocked_resource_temp_state,
        mock_revision_handler,
        mocked_user,
        mocked_resource,
    ):
        mock_resource_service.publish_notification_event = AsyncMock()
        patch_body = PatchBodyModel(action=ModelActions.APPROVE)

        resource_id = uuid4()
        existing_resource = mocked_resource
        existing_resource.id = resource_id
        existing_resource.status = status
        existing_resource.state = state

        mock_resource_crud.get_by_id.return_value = existing_resource
        for key, value in mocked_resource_temp_state.value.items():
            setattr(existing_resource, key, value)

        # set variables to test the variables are updated after approval
        mocked_resource_temp_state.value["variables"] = [{"name": "var1", "value": "value1"}]
        existing_resource.variables = [{"name": "var1", "value": "old_value"}]

        mock_resource_crud.update.return_value = existing_resource
        mocked_resource_temp_state_handler.get_by_resource_id.return_value = mocked_resource_temp_state
        # the approved edit writes revision 2 on top of revision 1
        mock_revision_handler.handle_revision.return_value = 2

        result = await mock_resource_service.patch_action(
            resource_id=resource_id, body=patch_body, requester=mocked_user
        )

        mocked_resource_temp_state_handler.get_by_resource_id.assert_awaited_once_with(resource_id=resource_id)
        mock_resource_crud.update.assert_awaited_once_with(existing_resource, mocked_resource_temp_state.value)

        mock_audit_log_handler.create_log.assert_has_calls(
            [
                call(existing_resource.id, mocked_user.id, ModelActions.APPROVE, revision_number=1),
                call(
                    existing_resource.id,
                    mocked_resource_temp_state.created_by,
                    ModelActions.UPDATE,
                    # logged after the edit is applied, against the new revision
                    revision_number=2,
                    # the approve row stays the request's main row
                    set_current=False,
                ),
            ]
        )
        mock_revision_handler.handle_revision.assert_awaited_once_with(existing_resource)
        mocked_resource_temp_state_handler.delete_by_resource_id.assert_awaited_once_with(
            resource_id=existing_resource.id
        )

        mock_resource_crud.refresh.assert_has_calls([call(existing_resource)])

        response = ResourceResponse.model_validate(existing_resource)
        mock_event_sender.send_event.assert_awaited_once_with(response, ModelActions.APPROVE)

        assert result.status == expected_status
        assert result.state == expected_state

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "state, status, expected_state, expected_status",
        [
            (ModelState.PROVISIONED, ModelStatus.DONE, ModelState.PROVISIONED, ModelStatus.DONE),
            (ModelState.PROVISIONED, ModelStatus.READY, ModelState.PROVISIONED, ModelStatus.READY),
            (ModelState.PROVISION, ModelStatus.READY, ModelState.PROVISION, ModelStatus.READY),
            (ModelState.PROVISION, ModelStatus.ERROR, ModelState.PROVISION, ModelStatus.ERROR),
        ],
    )
    async def test_patch_approve_when_provisioned_resource_edited_with_empty_variables(
        self,
        state,
        status,
        expected_state,
        expected_status,
        mock_resource_service,
        mock_resource_crud,
        mock_audit_log_handler,
        mock_event_sender,
        mocked_resource_temp_state_handler,
        mocked_resource_temp_state,
        mock_revision_handler,
        mocked_user,
        mocked_resource,
    ):
        mock_resource_service.publish_notification_event = AsyncMock()
        patch_body = PatchBodyModel(action=ModelActions.APPROVE)

        resource_id = uuid4()
        existing_resource = mocked_resource
        existing_resource.id = resource_id
        existing_resource.status = status
        existing_resource.state = state

        mock_resource_crud.get_by_id.return_value = existing_resource

        mocked_resource_temp_state.value["variables"] = []
        mocked_resource_temp_state.value["description"] = "Updated description"
        existing_resource.variables = [{"name": "var1", "value": "old_value"}]

        mock_resource_crud.update.return_value = existing_resource
        mocked_resource_temp_state_handler.get_by_resource_id.return_value = mocked_resource_temp_state
        # the approved edit writes revision 2 on top of revision 1
        mock_revision_handler.handle_revision.return_value = 2

        result = await mock_resource_service.patch_action(
            resource_id=resource_id, body=patch_body, requester=mocked_user
        )

        mocked_resource_temp_state_handler.get_by_resource_id.assert_awaited_once_with(resource_id=resource_id)
        mock_resource_crud.update.assert_awaited_once_with(existing_resource, mocked_resource_temp_state.value)

        mock_audit_log_handler.create_log.assert_has_calls(
            [
                call(existing_resource.id, mocked_user.id, ModelActions.APPROVE, revision_number=1),
                call(
                    existing_resource.id,
                    mocked_resource_temp_state.created_by,
                    ModelActions.UPDATE,
                    # logged after the edit is applied, against the new revision
                    revision_number=2,
                    # the approve row stays the request's main row
                    set_current=False,
                ),
            ]
        )
        mock_revision_handler.handle_revision.assert_awaited_once_with(existing_resource)
        mocked_resource_temp_state_handler.delete_by_resource_id.assert_awaited_once_with(
            resource_id=existing_resource.id
        )

        mock_resource_crud.refresh.assert_has_calls([call(existing_resource)])

        response = ResourceResponse.model_validate(existing_resource)
        mock_event_sender.send_event.assert_awaited_once_with(response, ModelActions.APPROVE)
        mock_event_sender.send_task.assert_not_awaited()

        assert result.status == expected_status
        assert result.state == expected_state

    @pytest.mark.asyncio
    async def test_patch_approve_destroy(
        self,
        mock_resource_service,
        mock_resource_crud,
        mock_audit_log_handler,
        mock_event_sender,
        mocked_user,
        mocked_resource,
    ):
        mock_resource_service.publish_notification_event = AsyncMock()
        patch_body = PatchBodyModel(action=ModelActions.APPROVE)

        resource_id = uuid4()
        existing_resource = mocked_resource
        existing_resource.id = resource_id
        existing_resource.status = ModelStatus.APPROVAL_PENDING
        existing_resource.state = ModelState.DESTROY
        existing_resource.pre_destroy_state = ModelState.PROVISION
        existing_resource.pre_destroy_status = ModelStatus.ERROR

        mock_resource_crud.get_by_id.return_value = existing_resource

        result = await mock_resource_service.patch_action(
            resource_id=resource_id, body=patch_body, requester=mocked_user
        )

        mock_resource_crud.get_by_id.assert_awaited_once_with(resource_id)

        mock_audit_log_handler.create_log.assert_awaited_once_with(
            existing_resource.id, mocked_user.id, ModelActions.APPROVE, revision_number=1
        )
        response = ResourceResponse.model_validate(existing_resource)
        mock_event_sender.send_event.assert_awaited_once_with(response, ModelActions.APPROVE)

        assert result.status == ModelStatus.READY
        assert result.state == ModelState.DESTROY
        assert existing_resource.pre_destroy_state is None
        assert existing_resource.pre_destroy_status is None

    @pytest.mark.asyncio
    async def test_patch_resource_does_not_exist(self, mock_resource_service, mock_resource_crud):
        patch_body = PatchBodyModel(action=ModelActions.APPROVE)
        requester = Mock(spec=UserDTO)

        mock_resource_crud.get_by_id.return_value = None

        with pytest.raises(EntityNotFound, match="Resource not found"):
            await mock_resource_service.patch_action(resource_id=RESOURCE_ID, body=patch_body, requester=requester)

    @pytest.mark.asyncio
    async def test_patch_approve_invalid_status(
        self, mock_resource_service, mock_resource_crud, mocked_user, mocked_resource
    ):
        patch_body = PatchBodyModel(action=ModelActions.APPROVE)

        existing_resource = mocked_resource
        existing_resource.id = uuid4()
        existing_resource.status = ModelStatus.REJECTED
        existing_resource.state = ModelState.PROVISION
        mock_resource_crud.get_by_id.return_value = existing_resource

        with pytest.raises(ValueError) as exc:
            await mock_resource_service.patch_action(
                resource_id=existing_resource.id, body=patch_body, requester=mocked_user
            )

        assert "Resource has wrong state for approval" in str(exc.value)

    # Reject action
    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "state,status,expected_state,expected_status",
        [
            (ModelState.PROVISION, ModelStatus.APPROVAL_PENDING, ModelState.PROVISION, ModelStatus.REJECTED),
            (ModelState.DESTROY, ModelStatus.APPROVAL_PENDING, ModelState.PROVISIONED, ModelStatus.DONE),
        ],
    )
    async def test_patch_reject(
        self,
        state,
        status,
        expected_state,
        expected_status,
        mock_resource_service,
        mock_resource_crud,
        mock_audit_log_handler,
        mock_event_sender,
        mocked_resource_temp_state_handler,
        mock_revision_handler,
        mocked_user,
        mocked_resource,
    ):
        mock_resource_service.publish_notification_event = AsyncMock()
        patch_body = PatchBodyModel(action=ModelActions.REJECT)
        resource_id = uuid4()
        existing_resource = mocked_resource
        existing_resource.id = str(resource_id)
        existing_resource.status = status
        existing_resource.state = state

        mock_resource_crud.get_by_id.return_value = existing_resource
        mocked_resource_temp_state_handler.get_by_resource_id.return_value = None

        result = await mock_resource_service.patch_action(
            resource_id=resource_id, body=patch_body, requester=mocked_user
        )

        mock_resource_crud.get_by_id.assert_awaited_once_with(resource_id)
        mocked_resource_temp_state_handler.get_by_resource_id.assert_awaited_with(resource_id=resource_id)

        mock_resource_crud.update.assert_not_awaited()
        mock_revision_handler.handle_revision.assert_not_awaited()
        mocked_resource_temp_state_handler.delete_by_resource_id.assert_not_awaited()
        mock_audit_log_handler.create_log.assert_awaited_once_with(
            resource_id, mocked_user.id, ModelActions.REJECT, revision_number=1
        )

        response = ResourceResponse.model_validate(existing_resource)
        mock_event_sender.send_event.assert_awaited_once_with(response, ModelActions.REJECT)
        assert result.status == expected_status
        assert result.state == expected_state

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "state,status,expected_state,expected_status",
        [
            (ModelState.PROVISIONED, ModelStatus.DONE, ModelState.PROVISIONED, ModelStatus.DONE),
            (ModelState.PROVISIONED, ModelStatus.READY, ModelState.PROVISIONED, ModelStatus.READY),
            (ModelState.PROVISION, ModelStatus.READY, ModelState.PROVISION, ModelStatus.READY),
            (ModelState.DESTROY, ModelStatus.ERROR, ModelState.DESTROY, ModelStatus.ERROR),
        ],
    )
    async def test_patch_reject_when_provisioned_resource_edited(
        self,
        state,
        status,
        expected_state,
        expected_status,
        mock_resource_service,
        mock_resource_crud,
        mock_audit_log_handler,
        mock_event_sender,
        mocked_resource_temp_state_handler,
        mocked_resource_temp_state,
        mock_revision_handler,
        mocked_user,
        mocked_resource,
    ):
        mock_resource_service.publish_notification_event = AsyncMock()
        patch_body = PatchBodyModel(action=ModelActions.REJECT)
        resource_id = uuid4()
        existing_resource = mocked_resource
        existing_resource.id = resource_id
        existing_resource.status = status
        existing_resource.state = state

        mock_resource_crud.get_by_id.return_value = existing_resource
        mocked_resource_temp_state_handler.get_by_resource_id.return_value = mocked_resource_temp_state

        result = await mock_resource_service.patch_action(
            resource_id=resource_id, body=patch_body, requester=mocked_user
        )

        mock_resource_crud.get_by_id.assert_awaited_once_with(resource_id)
        mocked_resource_temp_state_handler.get_by_resource_id.assert_awaited_once_with(resource_id=existing_resource.id)

        mock_resource_crud.update.assert_not_awaited()
        mock_revision_handler.handle_revision.assert_not_awaited()
        mocked_resource_temp_state_handler.delete_by_resource_id.assert_awaited_once_with(
            resource_id=existing_resource.id
        )

        mock_audit_log_handler.create_log.assert_awaited_once_with(
            existing_resource.id, mocked_user.id, ModelActions.REJECT, revision_number=1
        )

        response = ResourceResponse.model_validate(existing_resource)
        mock_event_sender.send_event.assert_awaited_once_with(response, ModelActions.REJECT)

        assert result.status == expected_status
        assert result.state == expected_state

    # Destroy action
    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "state,status",
        [
            (ModelState.PROVISION, ModelStatus.ERROR),
            (ModelState.PROVISIONED, ModelStatus.ERROR),
            (ModelState.PROVISIONED, ModelStatus.READY),
            (ModelState.PROVISIONED, ModelStatus.DONE),
        ],
    )
    async def test_reject_destroy_restores_previous_state_and_status(
        self,
        state,
        status,
        mock_resource_service,
        mock_resource_crud,
        mocked_resource_temp_state_handler,
        mocked_resource,
        mocked_user,
        monkeypatch,
    ):
        monkeypatch.setattr(InfrakitchenConfig(), "approval_flow", True)
        mocked_resource.state = state
        mocked_resource.status = status
        mock_resource_crud.get_by_id.return_value = mocked_resource
        mocked_resource_temp_state_handler.get_by_resource_id.return_value = None
        mock_resource_service.publish_notification_event = AsyncMock()

        pending = await mock_resource_service.patch_action(
            mocked_resource.id, PatchBodyModel(action=ModelActions.DESTROY), mocked_user
        )
        assert (pending.state, pending.status) == (ModelState.DESTROY, ModelStatus.APPROVAL_PENDING)

        restored = await mock_resource_service.patch_action(
            mocked_resource.id, PatchBodyModel(action=ModelActions.REJECT), mocked_user
        )
        assert (restored.state, restored.status) == (state, status)
        assert mocked_resource.pre_destroy_state is None
        assert mocked_resource.pre_destroy_status is None

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "state,status,expected_state,expected_status, disabled_approval_flow_feature",
        [
            (ModelState.PROVISIONED, ModelStatus.DONE, ModelState.DESTROY, ModelStatus.READY, True),
            (ModelState.PROVISIONED, ModelStatus.DONE, ModelState.DESTROY, ModelStatus.APPROVAL_PENDING, False),
            (ModelState.PROVISION, ModelStatus.ERROR, ModelState.DESTROY, ModelStatus.READY, True),
            (ModelState.PROVISION, ModelStatus.ERROR, ModelState.DESTROY, ModelStatus.APPROVAL_PENDING, False),
        ],
    )
    async def test_patch_destroy_without_temp_state(
        self,
        state,
        status,
        expected_state,
        expected_status,
        disabled_approval_flow_feature,
        mock_resource_service,
        mock_resource_crud,
        mock_audit_log_handler,
        mock_event_sender,
        mocked_resource_temp_state_handler,
        mock_revision_handler,
        mocked_user,
        mocked_resource,
    ):
        mock_resource_service.publish_notification_event = AsyncMock()
        if disabled_approval_flow_feature is True:
            InfrakitchenConfig().approval_flow = False

        patch_body = PatchBodyModel(action=ModelActions.DESTROY)

        resource_id = uuid4()
        existing_resource = mocked_resource
        existing_resource.id = resource_id
        existing_resource.status = status
        existing_resource.state = state

        mock_resource_crud.get_by_id.return_value = existing_resource
        mocked_resource_temp_state_handler.get_by_resource_id.return_value = None

        result = await mock_resource_service.patch_action(
            resource_id=resource_id, body=patch_body, requester=mocked_user
        )

        mock_resource_crud.get_by_id.assert_awaited_once_with(resource_id)
        mocked_resource_temp_state_handler.get_by_resource_id.assert_awaited_once_with(resource_id=resource_id)

        mock_resource_crud.update.assert_not_awaited()
        mock_revision_handler.handle_revision.assert_not_awaited()
        mocked_resource_temp_state_handler.delete_by_resource_id.assert_not_awaited()

        mock_audit_log_handler.create_log.assert_awaited_once_with(
            existing_resource.id, mocked_user.id, ModelActions.DESTROY, revision_number=1
        )

        response = ResourceResponse.model_validate(existing_resource)
        mock_event_sender.send_event.assert_awaited_once_with(response, ModelActions.DESTROY)

        assert result.status == expected_status
        assert result.state == expected_state
        if disabled_approval_flow_feature:
            assert existing_resource.pre_destroy_state is None
            assert existing_resource.pre_destroy_status is None
        InfrakitchenConfig().approval_flow = True

    @pytest.mark.asyncio
    async def test_patch_destroy_with_temp_state(
        self,
        mock_resource_service,
        mock_resource_crud,
        mock_audit_log_handler,
        mock_event_sender,
        mocked_resource_temp_state_handler,
        mocked_resource_temp_state,
        mock_revision_handler,
        mocked_user,
        mocked_resource,
    ):
        mock_resource_service.publish_notification_event = AsyncMock()
        patch_body = PatchBodyModel(action=ModelActions.DESTROY)

        resource_id = uuid4()
        existing_resource = mocked_resource
        existing_resource.id = resource_id
        existing_resource.status = ModelStatus.READY
        existing_resource.state = ModelState.PROVISIONED

        mock_resource_crud.get_by_id.return_value = existing_resource
        mocked_resource_temp_state_handler.get_by_resource_id.return_value = mocked_resource_temp_state

        with pytest.raises(ValueError) as exc:
            await mock_resource_service.patch_action(resource_id=resource_id, body=patch_body, requester=mocked_user)

        assert "Cannot delete a resource with hanging updates" in str(exc.value)

        mock_resource_crud.get_by_id.assert_awaited_once_with(resource_id)
        mocked_resource_temp_state_handler.get_by_resource_id.assert_awaited_once_with(resource_id=resource_id)

        mock_resource_crud.update.assert_not_awaited()
        mock_revision_handler.handle_revision.assert_not_awaited()
        mocked_resource_temp_state_handler.delete_by_resource_id.assert_not_awaited()
        mock_resource_crud.refresh.assert_not_awaited()
        mock_audit_log_handler.create_log.assert_awaited_once()
        mock_event_sender.send_event.assert_not_awaited()

    # Recreate action
    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "state,status,expected_state,expected_status, disabled_approval_flow_feature",
        [
            (ModelState.PROVISION, ModelStatus.REJECTED, ModelState.PROVISION, ModelStatus.READY, True),
            (ModelState.PROVISION, ModelStatus.REJECTED, ModelState.PROVISION, ModelStatus.APPROVAL_PENDING, False),
            (ModelState.DESTROY, ModelStatus.READY, ModelState.PROVISIONED, ModelStatus.READY, False),
            (ModelState.DESTROY, ModelStatus.ERROR, ModelState.PROVISIONED, ModelStatus.READY, False),
            (ModelState.DESTROYED, ModelStatus.DONE, ModelState.PROVISION, ModelStatus.APPROVAL_PENDING, False),
        ],
    )
    async def test_patch_recreate(
        self,
        state,
        status,
        expected_state,
        expected_status,
        disabled_approval_flow_feature,
        mock_resource_service,
        mock_resource_crud,
        mock_audit_log_handler,
        mock_event_sender,
        mock_revision_handler,
        mocked_user,
        mocked_resource,
    ):
        mock_resource_service.publish_notification_event = AsyncMock()
        if disabled_approval_flow_feature is True:
            InfrakitchenConfig().approval_flow = False

        patch_body = PatchBodyModel(action=ModelActions.RECREATE)

        resource_id = uuid4()
        existing_resource = mocked_resource
        existing_resource.id = resource_id
        existing_resource.status = status
        existing_resource.state = state

        mock_resource_crud.get_by_id.return_value = existing_resource

        result = await mock_resource_service.patch_action(
            resource_id=resource_id, body=patch_body, requester=mocked_user
        )

        mock_resource_crud.get_by_id.assert_awaited_once_with(resource_id)
        mock_resource_crud.update.assert_not_awaited()
        mock_revision_handler.handle_revision.assert_not_awaited()

        mock_audit_log_handler.create_log.assert_awaited_once_with(
            existing_resource.id, mocked_user.id, ModelActions.RECREATE, revision_number=1
        )

        response = ResourceResponse.model_validate(existing_resource)
        mock_event_sender.send_event.assert_awaited_once_with(response, ModelActions.RECREATE)

        assert result.status == expected_status
        assert result.state == expected_state

        InfrakitchenConfig().approval_flow = True

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "state,status",
        [
            (ModelState.PROVISIONED, ModelStatus.DONE),
            (ModelState.PROVISIONED, ModelStatus.READY),
            (ModelState.PROVISION, ModelStatus.READY),
            (ModelState.PROVISION, ModelStatus.ERROR),
            (ModelState.PROVISION, ModelStatus.IN_PROGRESS),
            (ModelState.PROVISIONED, ModelStatus.IN_PROGRESS),
            (ModelState.PROVISIONED, ModelStatus.QUEUED),
            (ModelState.PROVISION, ModelStatus.QUEUED),
        ],
    )
    async def test_patch_recreate_invalid_status(
        self, status, state, mock_resource_service, mock_resource_crud, mocked_user, mocked_resource
    ):
        patch_body = PatchBodyModel(action=ModelActions.RECREATE)

        existing_resource = mocked_resource
        existing_resource.id = uuid4()
        existing_resource.status = status
        existing_resource.state = state
        mock_resource_crud.get_by_id.return_value = existing_resource

        with pytest.raises(EntityWrongState, match="Entity cannot be recreated, has wrong state"):
            await mock_resource_service.patch_action(
                resource_id=existing_resource.id, body=patch_body, requester=mocked_user
            )

    @pytest.mark.asyncio
    async def test_patch_recreate_dependency_wrong_state(
        self,
        mock_resource_service,
        mock_resource_crud,
        mocked_user,
        mocked_resource,
    ):
        patch_body = PatchBodyModel(action=ModelActions.RECREATE)

        existing_resource = mocked_resource
        parent_resource2 = mocked_resource
        parent_resource = mocked_resource
        parent_resource.id = uuid4()
        parent_resource.state = ModelState.DESTROYED
        parent_resource.status = ModelStatus.DONE
        parent_resource2.id = uuid4()
        parent_resource2.state = ModelState.PROVISIONED
        parent_resource2.status = ModelStatus.READY
        existing_resource.id = uuid4()
        existing_resource.status = ModelStatus.REJECTED
        existing_resource.state = ModelState.PROVISION
        existing_resource.parents = [parent_resource, parent_resource2]
        mock_resource_crud.get_by_id.return_value = existing_resource

        with pytest.raises(DependencyError, match="Parent resource has wrong state.") as exc:
            await mock_resource_service.patch_action(
                resource_id=existing_resource.id, body=patch_body, requester=mocked_user
            )

        assert exc.value.metadata[0]["id"] == parent_resource.id

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "state,status,expected_state,expected_status",
        [
            (ModelState.PROVISION, ModelStatus.READY, ModelState.PROVISION, ModelStatus.READY),
            (ModelState.PROVISIONED, ModelStatus.READY, ModelState.PROVISIONED, ModelStatus.READY),
            (ModelState.PROVISIONED, ModelStatus.ERROR, ModelState.PROVISIONED, ModelStatus.ERROR),
            (ModelState.DESTROY, ModelStatus.READY, ModelState.DESTROY, ModelStatus.READY),
        ],
    )
    async def test_patch_execute_action(
        self,
        state,
        status,
        expected_state,
        expected_status,
        mock_resource_service,
        mock_resource_crud,
        mocked_resource,
        mock_audit_log_handler,
        mock_event_sender,
        mock_revision_handler,
        mocked_user,
    ):
        patch_body = PatchBodyModel(action=ModelActions.EXECUTE)

        resource_id = uuid4()
        existing_resource = mocked_resource
        existing_resource.id = resource_id
        existing_resource.status = status
        existing_resource.state = state

        mock_resource_crud.get_by_id.return_value = existing_resource

        result = await mock_resource_service.patch_action(
            resource_id=resource_id, body=patch_body, requester=mocked_user
        )

        mock_resource_crud.get_by_id.assert_awaited_once_with(resource_id)
        mock_resource_crud.update.assert_not_awaited()
        mock_revision_handler.handle_revision.assert_not_awaited()

        mock_audit_log_handler.create_log.assert_awaited_once_with(
            existing_resource.id, mocked_user.id, ModelActions.EXECUTE, revision_number=1
        )

        response = ResourceResponse.model_validate(existing_resource)
        mock_event_sender.send_event.assert_awaited_once_with(response, ModelActions.EXECUTE)

        assert result.status == expected_status
        assert result.state == expected_state

    @pytest.mark.asyncio
    async def test_retry_action(
        self,
        mock_resource_service,
        mock_resource_crud,
        mocked_resource,
        mock_audit_log_handler,
        mock_event_sender,
        mock_revision_handler,
        mocked_user,
    ):
        patch_body = PatchBodyModel(action=ModelActions.RETRY)
        resource_id = uuid4()
        existing_resource = mocked_resource
        existing_resource.id = resource_id
        existing_resource.status = ModelStatus.QUEUED
        existing_resource.state = ModelState.PROVISIONED
        mock_resource_crud.get_by_id.return_value = existing_resource
        result = await mock_resource_service.patch_action(
            resource_id=resource_id, body=patch_body, requester=mocked_user
        )
        mock_resource_crud.get_by_id.assert_awaited_once_with(resource_id)
        mock_revision_handler.handle_revision.assert_not_awaited()
        mock_audit_log_handler.create_log.assert_awaited_once_with(
            existing_resource.id, mocked_user.id, ModelActions.RETRY, revision_number=1
        )
        response = ResourceResponse.model_validate(existing_resource)
        mock_event_sender.send_event.assert_awaited_once_with(response, ModelActions.RETRY)
        assert result.status == ModelStatus.QUEUED
        assert result.state == ModelState.PROVISIONED


class TestToolSelection:
    @pytest.fixture
    def editable_resource(self, mock_resource_service, mock_resource_crud, mocked_resource):
        mock_resource_service.publish_notification_event = AsyncMock()
        mocked_resource.id = uuid4()
        mocked_resource.state = ModelState.PROVISIONED
        mocked_resource.status = ModelStatus.DONE
        mocked_resource.abstract = True
        mock_resource_crud.get_by_id.return_value = mocked_resource
        return mocked_resource

    @pytest.mark.asyncio
    async def test_patch_tool_is_validated(
        self,
        mock_resource_service,
        mock_tool_service,
        mocked_resource_temp_state_handler,
        editable_resource,
        mocked_user_response,
    ):
        tool_id = uuid4()

        await mock_resource_service.update_resource(
            resource_id=editable_resource.id,
            resource=ResourceUpdate(tool_id=tool_id),
            requester=mocked_user_response,
        )

        mock_tool_service.validate_ready.assert_awaited_once_with(tool_id)
        value = mocked_resource_temp_state_handler.set_resource_temp_state.call_args.kwargs["value"]
        assert value == {"tool_id": tool_id}

    @pytest.mark.asyncio
    async def test_patch_tool_not_ready(
        self,
        mock_resource_service,
        mock_tool_service,
        mocked_resource_temp_state_handler,
        editable_resource,
        mocked_user_response,
    ):
        mock_tool_service.validate_ready.side_effect = EntityWrongState("Tool is not downloaded")

        with pytest.raises(EntityWrongState, match="not downloaded"):
            await mock_resource_service.update_resource(
                resource_id=editable_resource.id,
                resource=ResourceUpdate(tool_id=uuid4()),
                requester=mocked_user_response,
            )

        mocked_resource_temp_state_handler.set_resource_temp_state.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_patch_keeps_disabled_tool(
        self,
        mock_resource_service,
        mock_tool_service,
        editable_resource,
        mocked_user_response,
    ):
        # a disabled tool fails validate_ready, but the resource already uses it
        editable_resource.tool_id = uuid4()
        mock_tool_service.validate_ready.side_effect = EntityWrongState("Tool is not downloaded")

        await mock_resource_service.update_resource(
            resource_id=editable_resource.id,
            resource=ResourceUpdate(tool_id=editable_resource.tool_id, description="new"),
            requester=mocked_user_response,
        )

        mock_tool_service.validate_ready.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_patch_reset_tool(
        self,
        mock_resource_service,
        mock_tool_service,
        mocked_resource_temp_state_handler,
        editable_resource,
        mocked_user_response,
    ):
        editable_resource.tool_id = uuid4()

        await mock_resource_service.update_resource(
            resource_id=editable_resource.id, resource=ResourceUpdate(tool_id=None), requester=mocked_user_response
        )

        mock_tool_service.validate_ready.assert_not_awaited()
        value = mocked_resource_temp_state_handler.set_resource_temp_state.call_args.kwargs["value"]
        assert value == {"tool_id": None}

    @pytest.mark.asyncio
    async def test_patch_worker_template_is_validated(
        self,
        mock_resource_service,
        stub_worker_template_service,
        mocked_resource_temp_state_handler,
        editable_resource,
        mocked_user_response,
    ):
        worker_template_id = uuid4()

        await mock_resource_service.update_resource(
            resource_id=editable_resource.id,
            resource=ResourceUpdate(worker_template_id=worker_template_id),
            requester=mocked_user_response,
        )

        stub_worker_template_service.validate_selectable.assert_awaited_once_with(worker_template_id, ANY)
        # like other changes, the selection waits for approval
        value = mocked_resource_temp_state_handler.set_resource_temp_state.call_args.kwargs["value"]
        assert value == {"worker_template_id": worker_template_id}

    @pytest.mark.asyncio
    async def test_patch_worker_template_disabled(
        self,
        mock_resource_service,
        stub_worker_template_service,
        mocked_resource_temp_state_handler,
        editable_resource,
        mocked_user_response,
    ):
        stub_worker_template_service.validate_selectable.side_effect = EntityWrongState("Worker template x is disabled")

        with pytest.raises(EntityWrongState, match="disabled"):
            await mock_resource_service.update_resource(
                resource_id=editable_resource.id,
                resource=ResourceUpdate(worker_template_id=uuid4()),
                requester=mocked_user_response,
            )

        mocked_resource_temp_state_handler.set_resource_temp_state.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_patch_reset_worker_template(
        self,
        mock_resource_service,
        stub_worker_template_service,
        mocked_resource_temp_state_handler,
        editable_resource,
        mocked_user_response,
    ):
        editable_resource.worker_template_id = uuid4()

        await mock_resource_service.update_resource(
            resource_id=editable_resource.id,
            resource=ResourceUpdate(worker_template_id=None),
            requester=mocked_user_response,
        )

        stub_worker_template_service.validate_selectable.assert_not_awaited()
        value = mocked_resource_temp_state_handler.set_resource_temp_state.call_args.kwargs["value"]
        assert value == {"worker_template_id": None}

    @pytest.mark.asyncio
    async def test_applied_worker_template_retargets_queued_tasks(
        self, mock_resource_service, stub_worker_template_service, editable_resource
    ):
        await mock_resource_service._update(editable_resource, {"worker_template_id": uuid4()})

        stub_worker_template_service.retarget_tasks.assert_awaited_once_with("resource", editable_resource.id)

    @pytest.mark.asyncio
    async def test_applied_change_without_worker_template_keeps_routing(
        self, mock_resource_service, stub_worker_template_service, editable_resource
    ):
        await mock_resource_service._update(editable_resource, {"name": "renamed"})

        stub_worker_template_service.retarget_tasks.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_approve_tool_change_requires_execution(
        self,
        mock_resource_service,
        mock_resource_crud,
        mocked_resource_temp_state_handler,
        mocked_resource_temp_state,
        editable_resource,
        mocked_user,
    ):
        editable_resource.abstract = False
        mocked_resource_temp_state.value = {"tool_id": str(uuid4())}
        mocked_resource_temp_state_handler.get_by_resource_id.return_value = mocked_resource_temp_state
        mock_resource_crud.update.return_value = editable_resource

        result = await mock_resource_service.patch_action(
            resource_id=editable_resource.id, body=PatchBodyModel(action=ModelActions.APPROVE), requester=mocked_user
        )

        assert result.state == ModelState.PROVISIONED
        assert result.status == ModelStatus.READY


@pytest.mark.asyncio
async def test_check_drift_queues_the_task(
    monkeypatch, mock_resource_service, mock_resource_crud, mock_event_sender, mocked_user, mocked_resource
):
    monkeypatch.setattr("application.resources.functions.resource_supports_drift_check", lambda resource: True)
    mocked_resource.state = ModelState.PROVISIONED
    mocked_resource.status = ModelStatus.DONE
    mock_resource_crud.get_by_id.return_value = mocked_resource

    await mock_resource_service.patch_action(
        resource_id=mocked_resource.id, body=PatchBodyModel(action=ModelActions.CHECK_DRIFT), requester=mocked_user
    )

    assert mock_event_sender.send_task.call_args.kwargs["action"] == ModelActions.CHECK_DRIFT


@pytest.mark.asyncio
@pytest.mark.parametrize("status", [ModelStatus.IN_PROGRESS, ModelStatus.READY, ModelStatus.ERROR])
async def test_check_drift_needs_a_resource_without_pending_changes(
    monkeypatch, mock_resource_service, mock_resource_crud, mock_event_sender, mocked_user, mocked_resource, status
):
    # the plan would report the changes waiting for an apply, or left by a failed one, as drift
    monkeypatch.setattr("application.resources.functions.resource_supports_drift_check", lambda resource: True)
    mocked_resource.state = ModelState.PROVISIONED
    mocked_resource.status = status
    mock_resource_crud.get_by_id.return_value = mocked_resource

    with pytest.raises(EntityWrongState):
        await mock_resource_service.patch_action(
            resource_id=mocked_resource.id, body=PatchBodyModel(action=ModelActions.CHECK_DRIFT), requester=mocked_user
        )

    mock_event_sender.send_task.assert_not_awaited()


@pytest.mark.asyncio
async def test_check_drift_needs_opentofu_code(
    mock_resource_service, mock_resource_crud, mock_event_sender, mocked_user, mocked_resource
):
    mocked_resource.state = ModelState.PROVISIONED
    mocked_resource.status = ModelStatus.DONE
    mocked_resource.abstract = True
    mock_resource_crud.get_by_id.return_value = mocked_resource

    with pytest.raises(ValueError, match="OpenTofu"):
        await mock_resource_service.patch_action(
            resource_id=mocked_resource.id, body=PatchBodyModel(action=ModelActions.CHECK_DRIFT), requester=mocked_user
        )

from datetime import datetime
from unittest.mock import ANY, AsyncMock, Mock
from uuid import uuid4

import pytest

from application.resources import service as resource_service_module
from application.resources.functions import add_resource_parent_subscriptions
from application.resources.model import Resource
from application.resources.schema import ResourceUpdate, ResourceVariableSchema
from core.base_models import PatchBodyModel
from core.constants.model import ModelActions, ModelState, ModelStatus
from core.errors import EntityNotFound, EntityWrongState


def _parent(state: ModelState = ModelState.PROVISIONED, parent_id=None) -> Mock:
    parent = Mock(
        id=parent_id or uuid4(),
        template=Mock(id=uuid4()),
        state=state,
        integration_ids=[],
        secret_ids=[],
        workspace_id=None,
    )
    parent.name = "parent-resource"
    parent.template.name = "parent-template"
    return parent


def _orm_parent(child: Resource) -> Resource:
    return Resource(
        id=uuid4(),
        name="orm-parent",
        template_id=child.template_id,
        template=child.template,
        state=ModelState.PROVISIONED,
        status=ModelStatus.DONE,
        integration_ids=[],
        secret_ids=[],
        parents=[],
        children=[],
        variables=[],
        outputs=[],
        dependency_tags=[],
        dependency_config=[],
        created_at=datetime.now(),
        updated_at=datetime.now(),
    )


@pytest.fixture
def provisioned_abstract_resource(mocked_resource):
    mocked_resource.abstract = True
    mocked_resource.state = ModelState.PROVISIONED
    mocked_resource.status = ModelStatus.DONE
    return mocked_resource


@pytest.fixture
def template_with_one_parent(mock_resource_service):
    template = Mock(parents=[Mock(id=uuid4())])
    mock_resource_service.template_service.get_by_id = AsyncMock(return_value=template)
    return template


class TestUpdateParents:
    @pytest.mark.asyncio
    async def test_parents_change_creates_pending_change(
        self,
        mock_resource_service,
        mock_resource_crud,
        provisioned_abstract_resource,
        template_with_one_parent,
        mocked_user_response,
        mocked_resource_temp_state_handler,
    ):
        resource = provisioned_abstract_resource
        parent = _parent()
        mock_resource_crud.get_by_id.return_value = resource
        mock_resource_crud.get_all.return_value = [parent]
        mock_resource_crud.get_tree_to_children.return_value = [{"id": resource.id}]

        await mock_resource_service.update_resource(
            str(resource.id), ResourceUpdate(parents=[parent.id]), mocked_user_response
        )

        mock_resource_crud.update.assert_not_awaited()
        mocked_resource_temp_state_handler.set_resource_temp_state.assert_awaited_once()
        value = mocked_resource_temp_state_handler.set_resource_temp_state.await_args.kwargs["value"]
        assert value == {"parents": [parent.id]}

    @pytest.mark.asyncio
    async def test_reverting_parents_discards_pending_change(
        self,
        mock_resource_service,
        mock_resource_crud,
        provisioned_abstract_resource,
        mocked_user_response,
        mocked_resource_temp_state_handler,
    ):
        resource = provisioned_abstract_resource
        current_parent = _orm_parent(resource)
        resource.parents = [current_parent]
        mock_resource_crud.get_by_id.return_value = resource
        mocked_resource_temp_state_handler.discard_keys = AsyncMock(return_value=True)

        await mock_resource_service.update_resource(
            str(resource.id), ResourceUpdate(parents=[current_parent.id]), mocked_user_response
        )

        mocked_resource_temp_state_handler.discard_keys.assert_awaited_once_with(resource.id, ["parents"])
        mocked_resource_temp_state_handler.set_resource_temp_state.assert_not_awaited()

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        ("setup", "error", "message"),
        [
            ("duplicate", ValueError, "more than once"),
            ("unknown", EntityNotFound, "not found"),
            ("self", ValueError, "own parent"),
            ("descendant", ValueError, "descendants"),
            ("unprovisioned", EntityWrongState, r"parent-resource \(parent-template\)"),
        ],
    )
    async def test_invalid_parents_are_rejected(
        self,
        setup,
        error,
        message,
        mock_resource_service,
        mock_resource_crud,
        provisioned_abstract_resource,
        template_with_one_parent,
        mocked_user_response,
        mocked_resource_temp_state_handler,
    ):
        resource = provisioned_abstract_resource
        mock_resource_crud.get_by_id.return_value = resource
        mock_resource_crud.get_tree_to_children.return_value = [{"id": resource.id}]
        parent = _parent()
        parent_ids = [parent.id]
        mock_resource_crud.get_all.return_value = [parent]

        if setup == "duplicate":
            parent_ids = [parent.id, parent.id]
        elif setup == "unknown":
            mock_resource_crud.get_all.return_value = []
        elif setup == "self":
            parent = _parent(parent_id=resource.id)
            parent_ids = [resource.id]
            mock_resource_crud.get_all.return_value = [parent]
        elif setup == "descendant":
            mock_resource_crud.get_tree_to_children.return_value = [{"id": resource.id}, {"id": parent.id}]
        elif setup == "unprovisioned":
            parent.state = ModelState.PROVISION

        with pytest.raises(error, match=message):
            await mock_resource_service.update_resource(
                str(resource.id), ResourceUpdate(parents=parent_ids), mocked_user_response
            )
        mocked_resource_temp_state_handler.set_resource_temp_state.assert_not_awaited()
        mock_resource_crud.update.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_parents_always_need_approval_even_if_project_lists_them(
        self,
        mock_resource_service,
        mock_resource_crud,
        provisioned_abstract_resource,
        template_with_one_parent,
        mocked_project,
        mocked_user_response,
        mocked_resource_temp_state_handler,
    ):
        resource = provisioned_abstract_resource
        resource.project = mocked_project
        resource.project.configuration = {"allow_unapproved_metadata_edits": ["parents"]}
        parent = _parent()
        mock_resource_crud.get_by_id.return_value = resource
        mock_resource_crud.get_all.return_value = [parent]
        mock_resource_crud.get_tree_to_children.return_value = [{"id": resource.id}]

        await mock_resource_service.update_resource(
            str(resource.id), ResourceUpdate(parents=[parent.id]), mocked_user_response
        )

        mock_resource_crud.update.assert_not_awaited()
        mocked_resource_temp_state_handler.set_resource_temp_state.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_parents_apply_directly_before_first_approval(
        self,
        mock_resource_service,
        mock_resource_crud,
        mocked_resource,
        template_with_one_parent,
        mocked_user_response,
        mocked_resource_temp_state_handler,
    ):
        resource = mocked_resource
        resource.abstract = True
        resource.state = ModelState.PROVISION
        resource.status = ModelStatus.APPROVAL_PENDING
        parent = _parent()
        mock_resource_crud.get_by_id.return_value = resource
        mock_resource_crud.get_all.return_value = [parent]
        mock_resource_crud.get_tree_to_children.return_value = [{"id": resource.id}]
        mock_resource_service.publish_notification_event = AsyncMock()
        mock_resource_service._on_parents_changed = AsyncMock()

        await mock_resource_service.update_resource(
            str(resource.id), ResourceUpdate(parents=[parent.id]), mocked_user_response
        )

        mock_resource_crud.update.assert_awaited_once_with(resource, {"parents": [parent.id]})
        mocked_resource_temp_state_handler.set_resource_temp_state.assert_not_awaited()
        mock_resource_service._on_parents_changed.assert_awaited_once_with(resource, set(), mocked_user_response)

    @pytest.mark.asyncio
    async def test_inputs_from_old_parents_follow_new_parents(
        self,
        mock_resource_service,
        mock_resource_crud,
        mocked_resource,
        template_with_one_parent,
        mocked_user_response,
        mocked_resource_temp_state_handler,
    ):
        resource = mocked_resource
        resource.state = ModelState.PROVISIONED
        resource.status = ModelStatus.DONE
        resource.source_code_version_id = uuid4()
        resource.variables = [
            {"name": "vpc_id", "value": "vpc-old", "type": "string", "sensitive": False, "description": ""},
            {"name": "subnet_id", "value": "subnet-by-hand", "type": "string", "sensitive": False, "description": ""},
        ]
        parent = _parent()
        mock_resource_crud.get_by_id.return_value = resource
        mock_resource_crud.get_all.return_value = [parent]
        mock_resource_crud.get_tree_to_children.return_value = [{"id": resource.id}]
        new_schema = [
            ResourceVariableSchema(name="vpc_id", type="string", value="vpc-new"),
            ResourceVariableSchema(name="subnet_id", type="string", value="subnet-new"),
        ]
        old_schema = [
            ResourceVariableSchema(name="vpc_id", type="string", value="vpc-old"),
            ResourceVariableSchema(name="subnet_id", type="string", value="subnet-old"),
        ]
        mock_resource_service.get_variable_schema = AsyncMock(side_effect=[new_schema, old_schema])

        await mock_resource_service.update_resource(
            str(resource.id), ResourceUpdate(parents=[parent.id]), mocked_user_response
        )

        value = mocked_resource_temp_state_handler.set_resource_temp_state.await_args.kwargs["value"]
        assert value["parents"] == [parent.id]
        assert {v["name"]: v["value"] for v in value["variables"]} == {
            "vpc_id": "vpc-new",
            "subnet_id": "subnet-by-hand",
        }

    @pytest.mark.asyncio
    async def test_approving_parents_marks_for_apply_and_copies_from_new_parents(
        self,
        mock_resource_service,
        mock_resource_crud,
        mocked_resource,
        mocked_user,
        mocked_resource_temp_state_handler,
        monkeypatch,
    ):
        resource = mocked_resource
        resource.state = ModelState.PROVISIONED
        resource.status = ModelStatus.DONE
        new_parent_id = uuid4()
        temp_state = Mock(id=uuid4(), value={"parents": [str(new_parent_id)]}, created_by=uuid4())
        mock_resource_crud.get_by_id.return_value = resource
        mock_resource_crud.update.return_value = resource
        mocked_resource_temp_state_handler.get_by_resource_id.return_value = temp_state
        approve_entity = AsyncMock()
        monkeypatch.setattr(resource_service_module, "approve_entity", approve_entity)
        mock_resource_service._on_parents_changed = AsyncMock()
        mock_resource_service.publish_notification_event = AsyncMock()
        mock_resource_service.publish_approval_result_event = AsyncMock()

        await mock_resource_service.patch_action(
            resource_id=resource.id, body=PatchBodyModel(action=ModelActions.APPROVE), requester=mocked_user
        )

        approve_entity.assert_awaited_once_with(resource, abstract=resource.abstract)
        mock_resource_service._on_parents_changed.assert_awaited_once_with(resource, set(), mocked_user)


class TestOnParentsChanged:
    @pytest.mark.asyncio
    @pytest.mark.parametrize("previous_count, expected_added", [(1, 1), (2, 0)])
    async def test_copies_only_from_added_parents(
        self, previous_count, expected_added, mock_resource_service, mocked_user, monkeypatch
    ):
        parents = [Mock(id=uuid4()), Mock(id=uuid4())]
        resource = Mock(id=uuid4(), parents=parents)
        add_policy = AsyncMock()
        add_subscriptions = AsyncMock()
        monkeypatch.setattr(resource_service_module, "add_resource_parent_policy", add_policy)
        monkeypatch.setattr(resource_service_module, "add_resource_parent_subscriptions", add_subscriptions)

        previous = {str(p.id) for p in parents[:previous_count]}
        await mock_resource_service._on_parents_changed(resource, previous, mocked_user)

        if expected_added:
            add_policy.assert_awaited_once_with(
                resource_id=resource.id, parent_ids=[parents[1].id], permission_service=ANY, requester=mocked_user
            )
            add_subscriptions.assert_awaited_once_with(
                resource_id=resource.id, parent_ids=[parents[1].id], subscription_service=ANY, requester=mocked_user
            )
        else:
            add_policy.assert_not_awaited()
            add_subscriptions.assert_not_awaited()


class TestParentSubscriptions:
    @pytest.mark.asyncio
    async def test_skips_users_already_subscribed_and_duplicates(self, mocked_user):
        already_subscribed, shared, other = uuid4(), uuid4(), uuid4()
        subscription_service = Mock()
        subscription_service.get_all = AsyncMock(
            side_effect=[
                [Mock(user_id=already_subscribed), Mock(user_id=shared), Mock(user_id=shared), Mock(user_id=other)],
                [Mock(user_id=already_subscribed)],
            ]
        )
        subscription_service.create = AsyncMock()

        await add_resource_parent_subscriptions(uuid4(), [uuid4(), uuid4()], subscription_service, mocked_user)

        created_for = [c.kwargs["user_id"] for c in subscription_service.create.await_args_list]
        assert created_for == [shared, other]

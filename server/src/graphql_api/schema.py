import strawberry
from strawberry.extensions import MaxAliasesLimiter, MaxTokensLimiter, QueryDepthLimiter
from strawberry.extensions.query_depth_limiter import IgnoreContext
from graphql_api.extensions import AuthenticatedIntrospectionExtension, GraphQLFailureFlagExtension
from graphql_api.helpers import MAX_PAGE_SIZE

from graphql_api.modules.config.queries import ConfigQuery
from graphql_api.modules.cloud_resource.queries import CloudResourceQuery
from graphql_api.modules.auth_provider.queries import AuthProviderQuery
from graphql_api.modules.auth_provider.mutations import AuthProviderMutation
from graphql_api.modules.audit_log.queries import AuditLogQuery
from graphql_api.modules.administration.queries import AdministrationQuery
from graphql_api.modules.administration.mutations import AdministrationMutation
from graphql_api.modules.event.subscriptions import EventSubscription
from graphql_api.modules.log.subscriptions import LogSubscription
from graphql_api.modules.notification.subscriptions import NotificationSubscription
from graphql_api.modules.batch_operation.queries import BatchOperationQuery
from graphql_api.modules.batch_operation.mutations import BatchOperationMutation
from graphql_api.modules.tool.queries import ToolQuery
from graphql_api.modules.tool.mutations import ToolMutation
from graphql_api.modules.blueprint.queries import BlueprintQuery
from graphql_api.modules.blueprint.mutations import BlueprintMutation
from graphql_api.modules.project.queries import ProjectQuery
from graphql_api.modules.project.mutations import ProjectMutation
from graphql_api.modules.service.queries import ServiceQuery
from graphql_api.modules.service.mutations import ServiceMutation
from graphql_api.modules.service_build.queries import ServiceBuildQuery
from graphql_api.modules.service_build.mutations import ServiceBuildMutation
from graphql_api.modules.resource.queries import ResourceQuery
from graphql_api.modules.template.queries import TemplateQuery
from graphql_api.modules.template.mutations import TemplateMutation
from graphql_api.modules.integration.queries import IntegrationQuery
from graphql_api.modules.integration.mutations import IntegrationMutation
from graphql_api.modules.use_case.mutations import UseCaseMutation
from graphql_api.modules.label.queries import LabelQuery
from graphql_api.modules.source_code.queries import SourceCodeQuery
from graphql_api.modules.source_code.mutations import SourceCodeMutation
from graphql_api.modules.source_code_version.queries import SourceCodeVersionQuery
from graphql_api.modules.source_code_version.mutations import SourceCodeVersionMutation
from graphql_api.modules.secret.queries import SecretQuery
from graphql_api.modules.secret.mutations import SecretMutation
from graphql_api.modules.worker_template.queries import WorkerTemplateQuery
from graphql_api.modules.worker_template.mutations import WorkerTemplateMutation
from graphql_api.modules.storage.queries import StorageQuery
from graphql_api.modules.storage.mutations import StorageMutation
from graphql_api.modules.scheduler.queries import SchedulerQuery
from graphql_api.modules.scheduler.mutations import SchedulerMutation
from graphql_api.modules.executor.queries import ExecutorQuery
from graphql_api.modules.executor.mutations import ExecutorMutation
from graphql_api.modules.favorite.queries import FavoriteQuery
from graphql_api.modules.ai_assist.queries import AiAssistQuery
from graphql_api.modules.ai_assist.mutations import AiAssistMutation
from graphql_api.modules.ai_assist.subscriptions import AiAssistSubscription
from graphql_api.modules.favorite.mutations import FavoriteMutation
from graphql_api.modules.permission.queries import PermissionQuery
from graphql_api.modules.permission.mutations import PermissionMutation
from graphql_api.modules.resource_temp_state.queries import ResourceTempStateQuery
from graphql_api.modules.revision.queries import RevisionQuery
from graphql_api.modules.task.mutations import TaskMutation
from graphql_api.modules.task.queries import TaskQuery
from graphql_api.modules.workflow.queries import WorkflowQuery
from graphql_api.modules.workflow.mutations import WorkflowMutation
from graphql_api.modules.workspace.queries import WorkspaceQuery
from graphql_api.modules.workspace.mutations import WorkspaceMutation
from graphql_api.modules.worker.queries import WorkerQuery
from graphql_api.modules.task_queue.mutations import TaskQueueMutation
from graphql_api.modules.task_queue.queries import TaskQueueQuery
from graphql_api.modules.providers.slack.queries import SlackQuery
from graphql_api.modules.providers.github.queries import GithubQuery
from graphql_api.modules.providers.bitbucket.queries import BitbucketQuery
from graphql_api.modules.providers.azure_devops.queries import AzureDevopsQuery
from graphql_api.modules.providers.kubernetes.queries import KubernetesQuery
from graphql_api.modules.providers.kubernetes.mutations import KubernetesMutation
from graphql_api.modules.providers.slack.mutations import SlackMutation
from graphql_api.modules.user.queries import UserQuery
from graphql_api.modules.user.mutations import UserMutation
from graphql_api.modules.notification.queries import NotificationQuery
from graphql_api.modules.notification.mutations import NotificationMutation
from graphql_api.modules.resource.mutations import ResourceMutation
from graphql_api.modules.log.queries import LogQuery
from graphql_api.modules.validation_rule.mutations import ValidationRuleMutation
from graphql_api.modules.validation_rule.queries import ValidationRuleQuery
from graphql_api.modules.auth.mutations import AuthMutation
from graphql_api.modules.auth.queries import AuthQuery
from graphql_api.modules.golden_state.queries import GoldenStateQuery
from graphql_api.modules.drift.queries import DriftQuery
from graphql_api.modules.drift.mutations import DriftMutation
from graphql_api.modules.general_settings.queries import GeneralSettingsQuery
from graphql_api.modules.general_settings.mutations import GeneralSettingsMutation
from graphql_api.modules.mcp_settings.queries import McpSettingsQuery
from graphql_api.modules.mcp_settings.mutations import McpSettingsMutation
from graphql_api.modules.ai_assist_settings.queries import AiAssistSettingsQuery
from graphql_api.modules.ai_assist_settings.mutations import AiAssistSettingsMutation
from graphql_api.modules.announcement.queries import AnnouncementQuery
from graphql_api.modules.announcement.mutations import AnnouncementMutation
from graphql_api.modules.finops.queries import FinopsQuery
from graphql_api.modules.finops.mutations import FinopsMutation
from graphql_api.modules.observed_graph.queries import ObservedGraphQuery


@strawberry.type
class Query(
    AiAssistQuery,
    AdministrationQuery,
    ConfigQuery,
    CloudResourceQuery,
    AuthProviderQuery,
    AuditLogQuery,
    BatchOperationQuery,
    ToolQuery,
    BlueprintQuery,
    ProjectQuery,
    ResourceQuery,
    ServiceQuery,
    ServiceBuildQuery,
    TemplateQuery,
    IntegrationQuery,
    LabelQuery,
    SourceCodeQuery,
    SourceCodeVersionQuery,
    SecretQuery,
    WorkerTemplateQuery,
    SchedulerQuery,
    StorageQuery,
    ExecutorQuery,
    FavoriteQuery,
    PermissionQuery,
    ResourceTempStateQuery,
    RevisionQuery,
    TaskQuery,
    WorkflowQuery,
    WorkspaceQuery,
    WorkerQuery,
    TaskQueueQuery,
    GithubQuery,
    BitbucketQuery,
    AzureDevopsQuery,
    KubernetesQuery,
    SlackQuery,
    UserQuery,
    LogQuery,
    ValidationRuleQuery,
    NotificationQuery,
    AuthQuery,
    GoldenStateQuery,
    DriftQuery,
    GeneralSettingsQuery,
    McpSettingsQuery,
    AiAssistSettingsQuery,
    AnnouncementQuery,
    FinopsQuery,
    ObservedGraphQuery,
):
    pass


@strawberry.type
class Mutation(
    AiAssistMutation,
    AdministrationMutation,
    DriftMutation,
    GeneralSettingsMutation,
    McpSettingsMutation,
    AiAssistSettingsMutation,
    AnnouncementMutation,
    AuthMutation,
    AuthProviderMutation,
    SlackMutation,
    KubernetesMutation,
    UserMutation,
    NotificationMutation,
    ProjectMutation,
    ResourceMutation,
    ServiceMutation,
    ServiceBuildMutation,
    TemplateMutation,
    ToolMutation,
    BlueprintMutation,
    IntegrationMutation,
    SourceCodeMutation,
    SourceCodeVersionMutation,
    StorageMutation,
    SecretMutation,
    WorkerTemplateMutation,
    SchedulerMutation,
    ExecutorMutation,
    FavoriteMutation,
    BatchOperationMutation,
    PermissionMutation,
    TaskMutation,
    TaskQueueMutation,
    WorkflowMutation,
    WorkspaceMutation,
    ValidationRuleMutation,
    UseCaseMutation,
    FinopsMutation,
):
    pass


@strawberry.type
class Subscription(
    AiAssistSubscription,
    EventSubscription,
    LogSubscription,
    NotificationSubscription,
):
    pass


def _is_tree_query(context: IgnoreContext) -> bool:
    # Tree nodes are built server-side in one pass and nest up to MAX_TREE_DEPTH (100) levels
    return context.field_name in ("resourceTree", "templateTree")


schema = strawberry.Schema(
    query=Query,
    mutation=Mutation,
    subscription=Subscription,
    extensions=[
        GraphQLFailureFlagExtension,
        AuthenticatedIntrospectionExtension,
        lambda: QueryDepthLimiter(max_depth=10, should_ignore=_is_tree_query),
        # Batch dialogs send one alias per selected resource, so this follows the page size cap
        lambda: MaxAliasesLimiter(max_alias_count=MAX_PAGE_SIZE),
        lambda: MaxTokensLimiter(max_token_count=60_000),
    ],
)

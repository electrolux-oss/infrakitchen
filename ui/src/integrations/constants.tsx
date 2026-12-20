/* eslint-disable @eslint-react/no-missing-key --
   instruction steps are static data; IntegrationCreate keys each step when it renders the list. */
import { InlineCode } from "../common/components/code/InlineCode";
import {
  AwsIcon,
  AzureIcon,
  ClaudeIcon,
  GeminiIcon,
  LlamaCppIcon,
  BitbucketIcon,
  CloudflareIcon,
  DatadogIcon,
  GitHubIcon,
  GitIcon,
  GitLabIcon,
  GoogleCloudIcon,
  MongoDBIcon,
  PostgreSQLIcon,
  SlackIcon,
} from "../icons/Icons";

import { ConnectionType, IntegrationType, Provider } from "./types";

const AI_SHARING_INSTRUCTIONS = [
  <>
    Users chat through this integration in <strong>AI Assist</strong> once they
    have read access to it. Share it from its <strong>Policies</strong> tab
  </>,
  "Tool calls made by the AI run with the permissions of the user who is chatting",
];

export const providers: Provider[] = [
  {
    type: IntegrationType.GIT,
    connectionType: ConnectionType.TOKEN,
    name: "Bitbucket",
    icon: BitbucketIcon,
    slug: "bitbucket",
    instructions: [
      <>
        Go to{" "}
        <a
          href="https://id.atlassian.com/manage-profile/security/api-tokens"
          target="_blank"
          rel="noopener noreferrer"
        >
          <strong>Bitbucket API Tokens</strong>
        </a>{" "}
        and click <strong>Create API token</strong>
      </>,
      "Select 'Create API token with scopes'",
      "Set an appropriate expiration date",
      "Select API token APP -> Bitbucket",
      <>
        Select scopes based on your needs. At a minimum, select the following
        scopes:{" "}
        <pre>{`read:project:bitbucket\nread:pullrequest:bitbucket\nread:repository:bitbucket\nread:user:bitbucket\nread:workspace:bitbucket\nwrite:pullrequest:bitbucket\nwrite:repository:bitbucket`}</pre>
      </>,
      "Copy the generated token and paste it below",
    ],
    tokenLink: "",
  },
  {
    type: IntegrationType.GIT,
    connectionType: ConnectionType.SSH,
    name: "Bitbucket SSH",
    icon: BitbucketIcon,
    slug: "bitbucket",
    instructions: [
      <>
        Generate a new SSH key pair on your local machine using the command:{" "}
        <InlineCode disableCopy>ssh-keygen -t rsa -b 4096</InlineCode>
      </>,
      <>
        Add the public key to your Bitbucket account by going to{" "}
        <strong>Personal settings → SSH keys → Add key</strong>
      </>,
      <>
        Copy the contents of your private key file (usually located at{" "}
        <InlineCode disableCopy>~/.ssh/id_rsa</InlineCode>) and paste it below
      </>,
    ],
    tokenLink: "",
  },
  {
    type: IntegrationType.GIT,
    connectionType: ConnectionType.TOKEN,
    name: "GitHub",
    icon: GitHubIcon,
    slug: "github",
    instructions: [
      <>
        Go to{" "}
        <a
          href="https://github.com/settings/personal-access-tokens"
          target="_blank"
          rel="noopener noreferrer"
        >
          <strong>GitHub Personal Access Tokens</strong>
        </a>{" "}
        and click <strong>Generate new token</strong>
      </>,
      "Give your token a descriptive name (e.g., 'InfraKitchen Integration')",
      "Set an appropriate expiration date",
      <>
        Under <strong>Repository access</strong>, select the repositories based
        on your needs
      </>,
      <>
        Under <strong>Repository permissions</strong>, grant{" "}
        <strong>Contents: Read</strong> and <strong>Metadata: Read</strong>{" "}
        (required for accessing private repositories)
      </>,
      <>
        If you need to create pull requests, also grant{" "}
        <strong>Pull requests: Write</strong> and{" "}
        <strong>Contents: Write</strong>
      </>,
      <>
        Click <strong>Generate token</strong>
      </>,
      "Copy the generated token and paste it below",
    ],
    tokenLink: "",
  },
  {
    type: IntegrationType.GIT,
    connectionType: ConnectionType.APP,
    name: "GitHub App",
    icon: GitHubIcon,
    slug: "github",
    instructions: [
      <>
        Go to{" "}
        <strong>
          Settings → Developer settings → GitHub Apps → New GitHub App
        </strong>{" "}
        (under your organization's settings for an org-owned app)
      </>,
      <>
        Turn off <strong>Webhook → Active</strong>; no callback URL is needed
      </>,
      <>
        Under <strong>Repository permissions</strong>, grant{" "}
        <strong>Contents: Read</strong> (or <strong>Read and write</strong> with{" "}
        <strong>Pull requests: Read and write</strong> to create pull requests)
      </>,
      <>
        Create the app, note its <strong>App ID</strong>, and under{" "}
        <strong>Private keys</strong> click{" "}
        <strong>Generate a private key</strong>
      </>,
      <>
        Click <strong>Install App</strong>, choose the repositories, and copy
        the installation ID from the end of the installation's{" "}
        <strong>Configure</strong> URL
      </>,
      "Paste the App ID, installation ID and private key below",
    ],
    tokenLink: "",
  },
  {
    type: IntegrationType.GIT,
    connectionType: ConnectionType.SSH,
    name: "GitHub SSH",
    icon: GitHubIcon,
    slug: "github",
    instructions: [
      <>
        Generate a new SSH key pair on your local machine using the command:{" "}
        <InlineCode disableCopy>ssh-keygen -t rsa -b 4096</InlineCode>
      </>,
      <>
        Add the public key to your GitHub account by going to{" "}
        <strong>Settings → SSH and GPG keys → New SSH key</strong>
      </>,
      <>
        Copy the contents of your private key file (usually located at{" "}
        <InlineCode disableCopy>~/.ssh/id_rsa</InlineCode>) and paste it below
      </>,
    ],
    tokenLink: "",
  },
  {
    type: IntegrationType.GIT,
    connectionType: ConnectionType.TOKEN,
    name: "GitLab",
    icon: GitLabIcon,
    slug: "gitlab",
    instructions: [
      <>
        Go to{" "}
        <a
          href="https://gitlab.com/-/user_settings/personal_access_tokens"
          target="_blank"
          rel="noopener noreferrer"
        >
          <strong>GitLab</strong>
        </a>{" "}
        or your own instance URL and either
      </>,
      <>
        create a <strong>personal access token</strong>, a{" "}
        <strong>group access token</strong> or a{" "}
        <strong>project access token</strong>
      </>,
      "Give your token a descriptive name (e.g., 'InfraKitchen Integration')",
      "Set an appropriate expiration date",
      <>
        Under <strong>Select a role</strong>, select the access level based on
        your needs
      </>,
      <>
        Under <strong>Select scopes</strong>, grant <strong>read_api</strong>{" "}
        and <strong>read_repository</strong> (required for accessing private
        repositories)
      </>,
      <>
        If you need to create pull requests, then grant <strong>api</strong> and{" "}
        <strong>write_repository</strong> instead
      </>,
      <>
        Click <strong>Create token</strong>
      </>,
      "Copy the generated token and paste it below",
    ],
    tokenLink: "",
  },
  {
    type: IntegrationType.GIT,
    connectionType: ConnectionType.TOKEN,
    name: "Azure Repos",
    icon: AzureIcon,
    slug: "azure_devops",
    instructions: [
      "Go to User settings → Personal access tokens → New Token in your Azure DevOps account",
      "Give your token a descriptive name (e.g., 'InfraKitchen Integration')",
      "Set an appropriate expiration date",
      <>
        Under <strong>Scopes</strong>, select <strong>Custom defined</strong>
      </>,
      <>
        Select the following scopes based on your needs:{" "}
        <pre>Code (Read, write &amp; manage)</pre>
      </>,
      <>
        Click <strong>Create</strong>
      </>,
      "Copy the generated token and paste it below",
    ],
    tokenLink: "",
  },
  {
    type: IntegrationType.GIT,
    connectionType: ConnectionType.SSH,
    name: "Azure Repos SSH",
    icon: AzureIcon,
    slug: "azure_devops",
    instructions: [
      <>
        Generate a new SSH key pair on your local machine using the command:{" "}
        <InlineCode disableCopy>ssh-keygen -t rsa -b 4096</InlineCode>
      </>,
      <>
        Add the public key to your Azure DevOps account by going to{" "}
        <strong>User settings → SSH Public Keys → Add</strong>
      </>,
      <>
        Copy the contents of your private key file (usually located at{" "}
        <InlineCode disableCopy>~/.ssh/id_rsa</InlineCode>) and paste it below
      </>,
    ],
    tokenLink: "",
  },
  {
    type: IntegrationType.GIT,
    connectionType: ConnectionType.TOKEN,
    name: "Public Git Repository",
    icon: GitIcon,
    slug: "git_public",
    instructions: [
      "Since this is a public repository, no authentication token is required",
      "Simply provide the repository URL in the configuration below",
    ],
    tokenLink: "",
  },
  {
    type: IntegrationType.CLOUD,
    name: "AWS",
    icon: AwsIcon,
    slug: "aws",
    instructions: [
      <>
        Log in to the <strong>AWS Console</strong> and navigate to the{" "}
        <strong>IAM service</strong>
      </>,
      <>
        Create a new <strong>IAM user</strong> or select an existing one for
        this integration
      </>,
      <>
        Attach appropriate <strong>AWS managed policies</strong> or define{" "}
        <strong>custom policies</strong> based on the AWS infrastructure you
        want InfraKitchen to manage
      </>,
      <>
        Generate an <strong>Access Key</strong> for the IAM user
      </>,
      <>
        <i>Optional - For enhanced security using role assumption:</i>
      </>,
      <>
        Create an <strong>IAM role</strong> with the necessary permissions
        instead of attaching policies directly to the IAM user
      </>,
      <>
        In the {"role's"} <strong>trust policy</strong>, allow the IAM user to
        assume this role
      </>,
      <>
        Attach the <InlineCode disableCopy>sts:AssumeRole</InlineCode>{" "}
        permission to the IAM user for this specific role
      </>,
      <>
        Provide the <strong>AWS Account ID</strong>,{" "}
        <strong>Access Key ID</strong>, <strong>Secret Access Key</strong>, and{" "}
        <strong>Role Name</strong> (optional) in the configuration below
      </>,
      <>
        <i>Alternative (super admins only) - when InfraKitchen runs in EKS:</i>{" "}
        choose <strong>Kubernetes Service Account</strong> to use the IAM role
        linked to the InfraKitchen pods (IRSA / EKS Pod Identity) instead of
        access keys. The optional role name is then assumed from that pod role.
      </>,
    ],
    tokenLink: "",
  },
  {
    type: IntegrationType.CLOUD,
    name: "Azure",
    icon: AzureIcon,
    slug: "azurerm",
    instructions: [
      <>
        Log in to the <strong>Azure Portal</strong> and navigate to the{" "}
        <strong>Azure Active Directory</strong> service
      </>,
      <>
        Create a new <strong>App Registration</strong> for this integration
      </>,
      <>
        Note down the <strong>Application (client) ID</strong> and{" "}
        <strong>Directory (tenant) ID</strong>
      </>,
      <>
        Navigate to <strong>Certificates &amp; secrets</strong> and create a new{" "}
        <strong>Client Secret</strong>. Note down the secret value as it will be
        shown only once
      </>,
      <>
        Assign appropriate <strong>roles</strong> to the App Registration at the
        subscription or resource group level based on the Azure resources you
        want InfraKitchen to manage
      </>,
      <>
        Provide the <strong>Client ID</strong>, <strong>Client Secret</strong>,
        and <strong>Tenant ID</strong> in the configuration below
      </>,
    ],
    tokenLink: "",
  },
  {
    type: IntegrationType.CLOUD,
    name: "Google Cloud",
    icon: GoogleCloudIcon,
    slug: "gcp",
    instructions: [
      <>
        Choose your <strong>Authentication Method</strong> below:{" "}
        <strong>
          <a
            href="https://docs.cloud.google.com/iam/docs/keys-create-delete"
            target="_blank"
            rel="noopener noreferrer"
          >
            Service Account Key
          </a>
        </strong>{" "}
        or{" "}
        <strong>
          <a
            href="https://docs.cloud.google.com/iam/docs/workload-identity-federation"
            target="_blank"
            rel="noopener noreferrer"
          >
            Workload Identity Federation (OIDC)
          </a>
        </strong>{" "}
        (InfraKitchen issues the OIDC token for you)
      </>,
      <>
        For <strong>Workload Identity Federation (OIDC)</strong>: in Google
        Cloud IAM create a <strong>Workload Identity Pool</strong>, then add an{" "}
        <strong>OIDC</strong> provider
      </>,
      <>
        Save the integration first, then open the integration page and copy the
        generated <strong>Issuer URL</strong> into the {"provider's"}{" "}
        <strong>Issuer (URL)</strong> field. If InfraKitchen is publicly
        reachable, GCP fetches the keys automatically; if not, download the{" "}
        <strong>JWKS</strong> from the integration page and upload it into the{" "}
        {"provider's"} JWK field
      </>,
      <>
        Set the provider <strong>Audience</strong> (or use the default audience)
        and paste the full provider resource name into{" "}
        <strong>GCP WIF Pool Provider Audience</strong> in the form below
      </>,
      "Grant the federated principal direct IAM roles",
      <>
        InfraKitchen must have{" "}
        <InlineCode disableCopy>INFRAKITCHEN_URL</InlineCode> configured for the
        OIDC method, otherwise <strong>Test Connection</strong> and OpenTofu
        runs will fail
      </>,
    ],
    tokenLink: "",
  },
  {
    type: IntegrationType.CLOUD,
    name: "MongoDB Atlas",
    icon: MongoDBIcon,
    slug: "mongodb_atlas",
    instructions: [],
    tokenLink: "",
  },
  {
    type: IntegrationType.CLOUD,
    name: "Datadog",
    icon: DatadogIcon,
    slug: "datadog",
    instructions: [],
    tokenLink: "",
  },
  {
    type: IntegrationType.CLOUD,
    name: "Cloudflare",
    icon: CloudflareIcon,
    slug: "cloudflare",
    instructions: [
      <>
        In the Cloudflare dashboard go to{" "}
        <a
          href="https://dash.cloudflare.com/profile/api-tokens"
          target="_blank"
          rel="noopener noreferrer"
        >
          <strong>My Profile &gt; API Tokens</strong>
        </a>{" "}
        (or <strong>Manage Account &gt; Account API Tokens</strong> for a token
        that is not tied to a user) and click <strong>Create Token</strong>
      </>,
      "Grant only the permissions your OpenTofu modules need (e.g. Zone > DNS > Edit) and limit the token to the accounts and zones they manage",
      <>
        Optionally add the <strong>Account ID</strong> (shown on the account
        overview page). It is required to test account-owned tokens and is
        passed to your modules as{" "}
        <InlineCode disableCopy>var.cloudflare_account_id</InlineCode>
      </>,
      <>
        OpenTofu runs receive the token as{" "}
        <InlineCode disableCopy>CLOUDFLARE_API_TOKEN</InlineCode>, so the{" "}
        <InlineCode disableCopy>provider &quot;cloudflare&quot;</InlineCode>{" "}
        block needs no credentials
      </>,
    ],
    tokenLink: "https://dash.cloudflare.com/profile/api-tokens",
    tokenLinkLabel: "Open Cloudflare API Tokens",
  },
  {
    type: IntegrationType.CLOUD,
    name: "PostgreSQL",
    icon: PostgreSQLIcon,
    slug: "postgresql",
    instructions: [
      "One integration owns one database. It is created with the integration when missing (the user needs CREATEDB), an existing database is reused",
      "For an existing database the user needs CREATE on it and USAGE/CREATE on its public schema (OpenTofu/Terraform keeps the state ID sequence there)",
      "Host, port and database cannot be changed after creation",
    ],
    tokenLink: "",
  },
  {
    type: IntegrationType.NOTIFICATION,
    name: "Slack",
    icon: SlackIcon,
    slug: "slack",
    instructions: [
      <>
        Go to{" "}
        <a
          href="https://api.slack.com/apps"
          target="_blank"
          rel="noopener noreferrer"
        >
          <strong>Slack API Apps</strong>
        </a>{" "}
        and click <strong>Create New App</strong>
      </>,
      "Select 'From scratch'",
      "Give your app a name (e.g., 'InfraKitchen Integration') and select your workspace",
      <>
        Click <strong>Create App</strong>
      </>,
      <>
        In the left sidebar, go to <strong>OAuth &amp; Permissions</strong>
      </>,
      <>
        Under <strong>Scopes</strong>, add the following bot token scopes based
        on your needs:{" "}
        <pre>{`chat:write\nchannels:read\ngroups:read\nim:read\nmpim:read`}</pre>
      </>,
      <>
        Click <strong>Install to Workspace</strong> and authorize the
        permissions
      </>,
      <>
        Copy the generated <strong>Bot User OAuth Token</strong> and paste it
        below
      </>,
    ],

    tokenLink: "",
  },
  {
    type: IntegrationType.CONTAINER_REGISTRY,
    name: "Amazon ECR",
    icon: AwsIcon,
    slug: "aws_ecr",
    instructions: [
      "Enter the AWS account ID and region of the registry",
      "Choose an existing AWS integration to authenticate with, or enter AWS credentials for this registry only",
      <>
        The credentials need <InlineCode>ecr:GetAuthorizationToken</InlineCode>{" "}
        plus pull and push permissions on the repositories, e.g. the{" "}
        <InlineCode>AmazonEC2ContainerRegistryPowerUser</InlineCode> managed
        policy
      </>,
      "For a registry in another account, allow the account of the credentials in the repository policies, or set a role to assume in the registry account",
    ],
    tokenLink: "",
  },
  {
    type: IntegrationType.AI,
    name: "Claude",
    icon: ClaudeIcon,
    slug: "anthropic",
    instructions: [
      <>
        In the Claude Console go to{" "}
        <a
          href="https://platform.claude.com/keys/api-keys"
          target="_blank"
          rel="noopener noreferrer"
        >
          <strong>Settings &gt; API Keys</strong>
        </a>{" "}
        and click <strong>Create Key</strong>
      </>,
      "Paste the key below. It is stored encrypted and never shown again",
      ...AI_SHARING_INSTRUCTIONS,
    ],
    tokenLink: "https://platform.claude.com/keys/api-keys",
    tokenLinkLabel: "Open Claude Console",
  },
  {
    type: IntegrationType.AI,
    name: "Amazon Bedrock",
    icon: AwsIcon,
    slug: "bedrock",
    instructions: [
      "Enable access to the Claude models in the Amazon Bedrock console of the region you use. Anthropic models also need a one-time AWS Marketplace subscription, which an AWS user with Marketplace permissions makes by using the model once, e.g. in the Bedrock playground",
      "Choose an existing AWS integration to authenticate with, or enter AWS credentials for Bedrock only",
      <>
        The credentials need <InlineCode>bedrock:InvokeModel</InlineCode>,{" "}
        <InlineCode>bedrock:InvokeModelWithResponseStream</InlineCode>,{" "}
        <InlineCode>bedrock:ListFoundationModels</InlineCode> and{" "}
        <InlineCode>bedrock:ListInferenceProfiles</InlineCode>
      </>,
      "Using an AWS integration gives its users' AI Assist the permissions of that integration",
      ...AI_SHARING_INSTRUCTIONS,
    ],
    tokenLink: "https://console.aws.amazon.com/bedrock/",
    tokenLinkLabel: "Open Amazon Bedrock",
  },
  {
    type: IntegrationType.AI,
    name: "Gemini",
    icon: GeminiIcon,
    slug: "gemini",
    instructions: [
      <>
        In Google AI Studio go to{" "}
        <a
          href="https://aistudio.google.com/api-keys"
          target="_blank"
          rel="noopener noreferrer"
        >
          <strong>API Keys</strong>
        </a>{" "}
        and click <strong>Create API key</strong>
      </>,
      "Paste the key below. It is stored encrypted and never shown again",
      ...AI_SHARING_INSTRUCTIONS,
    ],
    tokenLink: "https://aistudio.google.com/api-keys",
    tokenLinkLabel: "Open Google AI Studio",
  },
  {
    type: IntegrationType.AI,
    name: "llama.cpp",
    icon: LlamaCppIcon,
    slug: "llamacpp",
    instructions: [
      <>
        Run <InlineCode disableCopy>llama-server</InlineCode> with a model that
        supports tool calling, e.g.{" "}
        <InlineCode>
          llama-server -m model.gguf --host 0.0.0.0 --port 8080
        </InlineCode>
        . Give it a large context (<InlineCode disableCopy>-c</InlineCode>): AI
        Chat sends a long system prompt and tool list with every call
      </>,
      <>
        Optionally start it with <InlineCode disableCopy>--api-key</InlineCode>{" "}
        and paste the same key below. It is stored encrypted and never shown
        again
      </>,
      "Enter the server URL as InfraKitchen's server reaches it, then Test Connection",
      ...AI_SHARING_INSTRUCTIONS,
    ],
    // self-hosted: no provider console to link to
    tokenLink: "",
  },
];

/**
 * Providers to pick from, sorted by name: one entry per provider, since the
 * SSH and app variants are tabs of the provider's setup form.
 */
export const pickableProviders: Provider[] = providers
  .filter(
    (provider) =>
      provider.connectionType !== ConnectionType.SSH &&
      provider.connectionType !== ConnectionType.APP,
  )
  .sort((a, b) => a.name.localeCompare(b.name));

/** Display name of each integration type, in the order types are listed. */
export const integrationTypeLabels: Record<IntegrationType, string> = {
  [IntegrationType.GIT]: "Git",
  [IntegrationType.CLOUD]: "Cloud",
  [IntegrationType.NOTIFICATION]: "Notification",
  [IntegrationType.CONTAINER_REGISTRY]: "Container Registry",
  [IntegrationType.AI]: "AI",
};

/** Integration types in listing order. */
export const integrationTypes = Object.keys(
  integrationTypeLabels,
) as IntegrationType[];

/** Integration types as select options, in listing order. */
export const integrationTypeOptions = integrationTypes.map((type) => ({
  label: integrationTypeLabels[type],
  value: type,
}));

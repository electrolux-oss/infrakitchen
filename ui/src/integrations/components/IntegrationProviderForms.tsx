import { useState } from "react";

import { Control, Controller, FieldErrors, useWatch } from "react-hook-form";

import { InlineCode } from "../../common/components/code/InlineCode";
import ReferenceInput from "../../common/components/inputs/ReferenceInput";
import { useConfig } from "../../common/context";
import { IkEntity } from "../../types";
import {
  FormControl,
  FormControlLabel,
  FormHelperText,
  InputLabel,
  MenuItem,
  Select,
  Switch,
  TextField,
} from "../../ui";

import { AiModelField } from "./AiModelField";

interface FormValues {
  configuration: object;
}

const GithubProviderFields = ({
  control,
  errors,
  readonly,
  fixedAuthMethod,
}: {
  control: Control<any>;
  errors: FieldErrors<FormValues>;
  readonly: boolean;
  fixedAuthMethod?: "token" | "app";
}) => {
  const watchedAuthMethod = useWatch({
    control,
    name: "configuration.github_auth_method",
    defaultValue: "token",
  });
  const authMethod = fixedAuthMethod ?? watchedAuthMethod;
  const configErrors = errors.configuration as any;

  return (
    <>
      {!fixedAuthMethod && (
        <Controller
          name="configuration.github_auth_method"
          control={control}
          defaultValue="token"
          render={({ field }) => (
            <FormControl fullWidth margin="normal">
              <InputLabel id="github-auth-method-label">
                Authentication Method
              </InputLabel>
              <Select
                {...field}
                labelId="github-auth-method-label"
                label="Authentication Method"
                disabled={readonly}
              >
                <MenuItem value="token">Personal Access Token</MenuItem>
                <MenuItem value="app">GitHub App</MenuItem>
              </Select>
              <FormHelperText>
                A GitHub App gets a short-lived installation token for every
                operation, so no personal token is stored.
              </FormHelperText>
            </FormControl>
          )}
        />
      )}
      {authMethod === "app" ? (
        <>
          <Controller
            name="configuration.github_app_id"
            control={control}
            defaultValue=""
            rules={{
              required: "GitHub App ID is required",
              pattern: {
                value: /^\s*\d+\s*$/,
                message: "Use the numeric App ID",
              },
            }}
            render={({ field }) => (
              <TextField
                {...field}
                label="GitHub App ID"
                fullWidth
                margin="normal"
                error={!!configErrors?.github_app_id}
                helperText={
                  configErrors?.github_app_id?.message ||
                  "The numeric App ID from the app's General settings page (not the Client ID)"
                }
                required
                readOnly={readonly}
              />
            )}
          />
          <Controller
            name="configuration.github_app_installation_id"
            control={control}
            defaultValue=""
            rules={{
              required: "Installation ID is required",
              pattern: {
                value: /^\s*\d+\s*$/,
                message: "Use the numeric installation ID",
              },
            }}
            render={({ field }) => (
              <TextField
                {...field}
                label="Installation ID"
                fullWidth
                margin="normal"
                error={!!configErrors?.github_app_installation_id}
                helperText={
                  configErrors?.github_app_installation_id?.message ||
                  "The number at the end of the installation's Configure URL, e.g. …/settings/installations/12345678"
                }
                required
                readOnly={readonly}
              />
            )}
          />
          <Controller
            name="configuration.github_app_private_key"
            control={control}
            defaultValue=""
            rules={{ required: "GitHub App private key is required" }}
            render={({ field }) => (
              <TextField
                {...field}
                label="GitHub App Private Key"
                multiline
                minRows={4}
                maxRows={8}
                fullWidth
                margin="normal"
                error={!!configErrors?.github_app_private_key}
                helperText={
                  configErrors?.github_app_private_key?.message ||
                  "Contents of the .pem file generated under Private keys; stored encrypted"
                }
                required
                readOnly={readonly}
                inputClassName="font-mono"
              />
            )}
          />
        </>
      ) : (
        <Controller
          name="configuration.github_client_secret"
          control={control}
          defaultValue=""
          rules={{
            required: "GitHub Personal Access Token is required",
          }}
          render={({ field }) => (
            <TextField
              {...field}
              label="GitHub Personal Access Token"
              fullWidth
              margin="normal"
              type="password"
              error={!!configErrors?.github_client_secret}
              helperText={
                configErrors?.github_client_secret?.message ||
                "The token will be securely stored and encrypted"
              }
              required
              readOnly={readonly}
            />
          )}
        />
      )}
    </>
  );
};

const GcpProviderFields = ({
  control,
  errors,
  readonly,
  isCreateMode,
}: {
  control: Control<any>;
  errors: FieldErrors<FormValues>;
  readonly: boolean;
  isCreateMode: boolean;
}) => {
  const authMethod = useWatch({
    control,
    name: "configuration.gcp_auth_method",
    defaultValue: "service_account_key",
  });

  return (
    <>
      <Controller
        name="configuration.gcp_auth_method"
        control={control}
        defaultValue="service_account_key"
        render={({ field }) => (
          <FormControl fullWidth margin="normal">
            <InputLabel id="gcp-auth-method-label">
              Authentication Method
            </InputLabel>
            <Select
              {...field}
              labelId="gcp-auth-method-label"
              label="Authentication Method"
              disabled={readonly}
            >
              <MenuItem value="service_account_key">
                Service Account Key
              </MenuItem>
              <MenuItem value="workload_identity_federation_oidc">
                Workload Identity Federation (OIDC)
              </MenuItem>
            </Select>
            <FormHelperText>
              Choose a service account key or Workload Identity Federation with
              an InfraKitchen-issued OIDC identity.
            </FormHelperText>
          </FormControl>
        )}
      />
      <Controller
        name="configuration.gcp_project_id"
        control={control}
        defaultValue=""
        rules={{
          required: "GCP Project ID is required",
        }}
        render={({ field }) => (
          <TextField
            {...field}
            label="GCP Project ID"
            fullWidth
            margin="normal"
            error={!!(errors.configuration as FieldErrors)?.gcp_project_id}
            helperText={
              (errors.configuration as any)?.gcp_project_id?.message ||
              "Your Google Cloud Project ID"
            }
            required
            readOnly={readonly}
          />
        )}
      />
      {authMethod === "workload_identity_federation_oidc" && (
        <>
          <Controller
            name="configuration.gcp_wif_pool_provider_audience"
            control={control}
            defaultValue=""
            rules={{
              required: "Workload Identity pool provider audience is required",
              pattern: {
                value:
                  /^\/\/iam\.googleapis\.com\/projects\/\d+\/locations\/global\/workloadIdentityPools\/[^/]+\/providers\/[^/]+$/,
                message:
                  "Use the full provider resource name: //iam.googleapis.com/projects/PROJECT_NUMBER/locations/global/workloadIdentityPools/POOL_ID/providers/PROVIDER_ID",
              },
            }}
            render={({ field }) => (
              <TextField
                {...field}
                label="GCP WIF Pool Provider Audience"
                fullWidth
                margin="normal"
                multiline
                minRows={2}
                error={
                  !!(errors.configuration as FieldErrors)
                    ?.gcp_wif_pool_provider_audience
                }
                helperText={
                  (errors.configuration as any)?.gcp_wif_pool_provider_audience
                    ?.message ||
                  "Full provider resource name, e.g. //iam.googleapis.com/projects/PROJECT_NUMBER/locations/global/workloadIdentityPools/POOL_ID/providers/PROVIDER_ID"
                }
                required
                readOnly={readonly}
                inputClassName="font-mono"
              />
            )}
          />
          <Controller
            name="configuration.gcp_wif_service_account_email"
            control={control}
            defaultValue=""
            render={({ field }) => (
              <TextField
                {...field}
                label="GCP Service Account Email (optional)"
                fullWidth
                margin="normal"
                error={
                  !!(errors.configuration as FieldErrors)
                    ?.gcp_wif_service_account_email
                }
                helperText={
                  (errors.configuration as any)?.gcp_wif_service_account_email
                    ?.message ||
                  "Optional. Service account to impersonate after federation. Leave empty to grant IAM roles directly to the federated principal."
                }
                readOnly={readonly}
              />
            )}
          />
          <Controller
            name="configuration.gcp_wif_service_account_impersonation_url"
            control={control}
            defaultValue=""
            rules={{
              pattern: {
                value:
                  /^https:\/\/iamcredentials\.googleapis\.com\/v1\/projects\/-\/serviceAccounts\/[^/:]+@[^/:]+\.iam\.gserviceaccount\.com:generateAccessToken$/,
                message:
                  "Use https://iamcredentials.googleapis.com/v1/projects/-/serviceAccounts/SERVICE_ACCOUNT_EMAIL:generateAccessToken",
              },
            }}
            render={({ field }) => (
              <TextField
                {...field}
                label="Service Account Impersonation URL (optional)"
                fullWidth
                margin="normal"
                multiline
                minRows={2}
                error={
                  !!(errors.configuration as FieldErrors)
                    ?.gcp_wif_service_account_impersonation_url
                }
                helperText={
                  (errors.configuration as any)
                    ?.gcp_wif_service_account_impersonation_url?.message ||
                  "Optional. Overrides the generated IAMCredentials impersonation endpoint when you need to supply the exact service_account_impersonation_url value."
                }
                readOnly={readonly}
                inputClassName="font-mono"
              />
            )}
          />
          <span className="mt-2 block text-caption text-fg-muted">
            InfraKitchen issues a signed OIDC token for this integration. After
            saving, open the integration page to copy the{" "}
            <strong>Issuer URL</strong> for your GCP Workload Identity provider
            and, if InfraKitchen is not publicly reachable by GCP, download the{" "}
            <strong>JWKS</strong> to upload into the provider configuration.
          </span>
        </>
      )}
      {authMethod !== "workload_identity_federation_oidc" && (
        <Controller
          name="configuration.gcp_service_account_key"
          control={control}
          defaultValue=""
          rules={{
            required: "Service Account Key is required",
          }}
          render={({ field }) => (
            <TextField
              {...field}
              label="GCP Service Account Key"
              fullWidth
              margin="normal"
              type="password"
              error={
                !!(errors.configuration as FieldErrors)?.gcp_service_account_key
              }
              helperText={
                (errors.configuration as any)?.gcp_service_account_key
                  ?.message || "JSON key for your GCP Service Account"
              }
              required
              readOnly={readonly}
            />
          )}
        />
      )}
      {isCreateMode && (
        <Controller
          name="createStorage"
          control={control}
          defaultValue={false}
          render={({ field }) => (
            <>
              <FormControlLabel
                className="-ml-[3.5px]"
                control={<Switch {...field} checked={field.value} />}
                label="Automatically create storage for OpenTofu/Terraform remote state management"
              />
              <span className="mt-1 block text-caption text-fg-muted">
                Google storage bucket named{" "}
                <InlineCode disableCopy>
                  infrakitchen-{"{GCP Project ID}"}-bucket
                </InlineCode>{" "}
                will be created in <InlineCode disableCopy>us</InlineCode>{" "}
                region.
              </span>
            </>
          )}
        />
      )}
    </>
  );
};

type EcrAuthSource = "integration" | "credentials";

const AwsEcrProviderFields = ({
  control,
  errors,
  readonly,
}: {
  control: Control<any>;
  errors: FieldErrors<FormValues>;
  readonly: boolean;
}) => {
  const { ikApi } = useConfig();
  const [buffer, setBuffer] = useState<Record<string, IkEntity[]>>({});
  const storedAccessKeyId = useWatch({
    control,
    name: "configuration.aws_access_key_id",
  });
  // Not part of the configuration: the backend infers the source from the fields that are set.
  // Fields of the hidden source unregister, so only one source is submitted.
  const [authSource, setAuthSource] = useState<EcrAuthSource>(() =>
    storedAccessKeyId ? "credentials" : "integration",
  );
  const configErrors = errors.configuration as any;

  return (
    <>
      <Controller
        name="configuration.aws_account"
        control={control}
        defaultValue=""
        rules={{
          required: "Account ID is required",
          pattern: {
            value: /^\d{12}$/,
            message: "AWS Account ID must be a 12-digit number",
          },
        }}
        render={({ field }) => (
          <TextField
            {...field}
            label="Registry AWS Account ID"
            fullWidth
            margin="normal"
            required
            placeholder="123456789012"
            error={!!configErrors?.aws_account}
            helperText={
              configErrors?.aws_account?.message ||
              "Account that owns the registry; it can differ from the account of the credentials"
            }
            readOnly={readonly}
          />
        )}
      />
      <Controller
        name="configuration.aws_region"
        control={control}
        defaultValue="us-east-1"
        rules={{ required: "Region is required" }}
        render={({ field }) => (
          <TextField
            {...field}
            label="Registry Region"
            fullWidth
            margin="normal"
            required
            placeholder="us-east-1"
            error={!!configErrors?.aws_region}
            helperText={
              configErrors?.aws_region?.message || "Region of the registry"
            }
            readOnly={readonly}
          />
        )}
      />
      <FormControl fullWidth margin="normal">
        <InputLabel id="aws-ecr-auth-source-label">Authentication</InputLabel>
        <Select
          labelId="aws-ecr-auth-source-label"
          label="Authentication"
          value={authSource}
          onChange={(e) => setAuthSource(e.target.value as EcrAuthSource)}
          disabled={readonly}
        >
          <MenuItem value="integration">Use an AWS integration</MenuItem>
          <MenuItem value="credentials">AWS credentials</MenuItem>
        </Select>
        <FormHelperText>
          Reuse the credentials of an existing AWS integration, or enter
          credentials for this registry only.
        </FormHelperText>
      </FormControl>
      {authSource === "integration" && (
        <Controller
          name="configuration.aws_integration_id"
          control={control}
          defaultValue=""
          shouldUnregister
          rules={{ required: "AWS integration is required" }}
          render={({ field }) => (
            <ReferenceInput
              {...field}
              ikApi={ikApi}
              buffer={buffer}
              setBuffer={setBuffer}
              entity_name="integrations"
              filter={{
                integration_type: "cloud",
                integration_provider: "aws",
              }}
              value={field.value}
              label="AWS Integration"
              required
              readOnly={readonly}
              error={!!configErrors?.aws_integration_id}
              helpertext={
                configErrors?.aws_integration_id?.message ||
                "Its credentials (and assumed role) are used to get ECR authorization tokens"
              }
            />
          )}
        />
      )}
      {authSource === "credentials" && (
        <>
          <Controller
            name="configuration.aws_access_key_id"
            control={control}
            defaultValue=""
            shouldUnregister
            rules={{ required: "Access key ID is required" }}
            render={({ field }) => (
              <TextField
                {...field}
                label="AWS Access Key ID"
                fullWidth
                required
                margin="normal"
                placeholder="AKIA..."
                error={!!configErrors?.aws_access_key_id}
                helperText={
                  configErrors?.aws_access_key_id?.message ||
                  "Access Key ID of an IAM user allowed to call ecr:GetAuthorizationToken"
                }
                readOnly={readonly}
              />
            )}
          />
          <Controller
            name="configuration.aws_secret_access_key"
            control={control}
            defaultValue=""
            shouldUnregister
            rules={{ required: "Secret access key is required" }}
            render={({ field }) => (
              <TextField
                {...field}
                label="AWS Secret Access Key"
                type="password"
                fullWidth
                required
                margin="normal"
                error={!!configErrors?.aws_secret_access_key}
                helperText={
                  configErrors?.aws_secret_access_key?.message ||
                  "Stored encrypted"
                }
                readOnly={readonly}
              />
            )}
          />
          <Controller
            name="configuration.aws_assumed_role_name"
            control={control}
            defaultValue=""
            shouldUnregister
            render={({ field }) => (
              <TextField
                {...field}
                label="AWS Assumed Role Name"
                fullWidth
                margin="normal"
                helperText="Optional: role to assume in the registry account"
                readOnly={readonly}
              />
            )}
          />
          <Controller
            name="configuration.aws_partition"
            control={control}
            defaultValue=""
            shouldUnregister
            render={({ field }) => (
              <TextField
                {...field}
                label="AWS Partition"
                placeholder="aws"
                fullWidth
                margin="normal"
                helperText="Optional: e.g. aws-cn for AWS China. Defaults to aws if empty"
                readOnly={readonly}
              />
            )}
          />
        </>
      )}
    </>
  );
};

const BedrockProviderFields = ({
  control,
  errors,
  readonly,
  integrationId,
}: {
  control: Control<any>;
  errors: FieldErrors<FormValues>;
  readonly: boolean;
  integrationId?: string;
}) => {
  const { ikApi } = useConfig();
  const [buffer, setBuffer] = useState<Record<string, IkEntity[]>>({});
  const storedAccessKeyId = useWatch({
    control,
    name: "configuration.aws_access_key_id",
  });
  // Not part of the configuration: the backend infers the source from the fields that are set.
  // Fields of the hidden source unregister, so only one source is submitted.
  const [authSource, setAuthSource] = useState<EcrAuthSource>(() =>
    storedAccessKeyId ? "credentials" : "integration",
  );
  const configErrors = errors.configuration as any;

  return (
    <>
      <Controller
        name="configuration.aws_region"
        control={control}
        defaultValue="us-east-1"
        rules={{ required: "Region is required" }}
        render={({ field }) => (
          <TextField
            {...field}
            label="AWS Region"
            fullWidth
            margin="normal"
            required
            placeholder="us-east-1"
            error={!!configErrors?.aws_region}
            helperText={
              configErrors?.aws_region?.message ||
              "Region where the Bedrock models are enabled"
            }
            readOnly={readonly}
          />
        )}
      />
      <FormControl fullWidth margin="normal">
        <InputLabel id="bedrock-auth-source-label">Authentication</InputLabel>
        <Select
          labelId="bedrock-auth-source-label"
          label="Authentication"
          value={authSource}
          onChange={(e) => setAuthSource(e.target.value as EcrAuthSource)}
          disabled={readonly}
        >
          <MenuItem value="integration">Use an AWS integration</MenuItem>
          <MenuItem value="credentials">AWS credentials</MenuItem>
        </Select>
        <FormHelperText>
          Reuse the credentials of an existing AWS integration, or enter
          credentials for Bedrock only.
        </FormHelperText>
      </FormControl>
      {authSource === "integration" && (
        <Controller
          name="configuration.aws_integration_id"
          control={control}
          defaultValue=""
          shouldUnregister
          rules={{ required: "AWS integration is required" }}
          render={({ field }) => (
            <ReferenceInput
              {...field}
              ikApi={ikApi}
              buffer={buffer}
              setBuffer={setBuffer}
              entity_name="integrations"
              filter={{
                integration_type: "cloud",
                integration_provider: "aws",
              }}
              value={field.value}
              label="AWS Integration"
              required
              readOnly={readonly}
              error={!!configErrors?.aws_integration_id}
              helpertext={
                configErrors?.aws_integration_id?.message ||
                "Its credentials (and assumed role) are used to call Bedrock"
              }
            />
          )}
        />
      )}
      {authSource === "credentials" && (
        <>
          <Controller
            name="configuration.aws_access_key_id"
            control={control}
            defaultValue=""
            shouldUnregister
            rules={{ required: "Access key ID is required" }}
            render={({ field }) => (
              <TextField
                {...field}
                label="AWS Access Key ID"
                fullWidth
                required
                margin="normal"
                placeholder="AKIA..."
                error={!!configErrors?.aws_access_key_id}
                helperText={
                  configErrors?.aws_access_key_id?.message ||
                  "Access Key ID of an IAM user allowed to invoke Bedrock models"
                }
                readOnly={readonly}
              />
            )}
          />
          <Controller
            name="configuration.aws_secret_access_key"
            control={control}
            defaultValue=""
            shouldUnregister
            rules={{ required: "Secret access key is required" }}
            render={({ field }) => (
              <TextField
                {...field}
                label="AWS Secret Access Key"
                type="password"
                fullWidth
                required
                margin="normal"
                error={!!configErrors?.aws_secret_access_key}
                helperText={
                  configErrors?.aws_secret_access_key?.message ||
                  "Stored encrypted"
                }
                readOnly={readonly}
              />
            )}
          />
        </>
      )}
      <AiModelField
        control={control}
        provider="bedrock"
        modelKey="bedrock_model"
        listingKeys={[
          "aws_region",
          "aws_integration_id",
          "aws_access_key_id",
          "aws_secret_access_key",
        ]}
        listingNeeds="the region"
        defaultModel=""
        hint="Claude model or inference profile ID, e.g. eu.anthropic.claude-<model>-<version>-v1:0 (newer models need the region prefix, e.g. eu.)"
        error={configErrors?.bedrock_model?.message}
        readonly={readonly}
        integrationId={integrationId}
      />
    </>
  );
};

const AwsProviderFields = ({
  control,
  errors,
  readonly,
  isCreateMode,
}: {
  control: Control<any>;
  errors: FieldErrors<FormValues>;
  readonly: boolean;
  isCreateMode: boolean;
}) => {
  const { bootstrapPermissions } = useConfig();
  const isSuperAdmin = bootstrapPermissions?.["*"] === "admin";
  const authMethod = useWatch({
    control,
    name: "configuration.aws_auth_method",
    defaultValue: "access_key",
  });
  // Non-admins can see, but not edit, an integration that uses the pod role.
  const lockedServiceAccount =
    !isSuperAdmin && authMethod === "service_account";

  return (
    <>
      <Controller
        name="configuration.aws_auth_method"
        control={control}
        defaultValue="access_key"
        render={({ field }) => (
          <FormControl fullWidth margin="normal">
            <InputLabel id="aws-auth-method-label">
              Authentication Method
            </InputLabel>
            <Select
              {...field}
              labelId="aws-auth-method-label"
              label="Authentication Method"
              disabled={readonly || lockedServiceAccount}
            >
              <MenuItem value="access_key">Access Key</MenuItem>
              {(isSuperAdmin || authMethod === "service_account") && (
                <MenuItem value="service_account">
                  Kubernetes Service Account (IRSA / EKS Pod Identity)
                </MenuItem>
              )}
            </Select>
            <FormHelperText>
              {isSuperAdmin
                ? "Access Key uses IAM user keys. Kubernetes Service Account uses the IAM role linked to the InfraKitchen pods (super admins only)."
                : lockedServiceAccount
                  ? "This integration uses the InfraKitchen pod service account. Only super admins can change it."
                  : "Uses IAM user access keys."}
            </FormHelperText>
          </FormControl>
        )}
      />
      <Controller
        name="configuration.aws_account"
        defaultValue=""
        rules={{
          required: "Account ID is required",
        }}
        control={control}
        render={({ field }) => (
          <TextField
            {...field}
            label="AWS Account ID"
            fullWidth
            margin="normal"
            required
            placeholder="123456789012"
            error={!!(errors.configuration as FieldErrors)?.aws_account}
            helperText={
              (errors.configuration as any)?.aws_account?.message ||
              "Your AWS Account ID (12-digit number)"
            }
            readOnly={readonly}
          />
        )}
      />
      {authMethod === "access_key" && (
        <>
          <Controller
            name="configuration.aws_access_key_id"
            control={control}
            defaultValue=""
            rules={{
              required: "Access key ID is required",
            }}
            render={({ field }) => (
              <TextField
                {...field}
                label="AWS Access Key ID"
                fullWidth
                required
                margin="normal"
                placeholder="AKIA..."
                error={
                  !!(errors.configuration as FieldErrors)?.aws_access_key_id
                }
                helperText={
                  (errors.configuration as any)?.aws_access_key_id?.message ||
                  "AWS Access Key ID from your IAM user (starts with AKIA)"
                }
                readOnly={readonly}
              />
            )}
          />
          <Controller
            name="configuration.aws_secret_access_key"
            control={control}
            defaultValue=""
            rules={{
              required: "Secret access key is required",
            }}
            render={({ field }) => (
              <TextField
                {...field}
                label="AWS Secret Access Key"
                type="password"
                fullWidth
                required
                margin="normal"
                placeholder="Enter your Secret Access Key"
                helperText={
                  (errors.configuration as any)?.aws_secret_access_key
                    ?.message ||
                  "AWS Secret Access Key corresponding to your Access Key ID. It will be stored securely and encrypted."
                }
                error={
                  !!(errors.configuration as FieldErrors)?.aws_secret_access_key
                }
                readOnly={readonly}
              />
            )}
          />
        </>
      )}
      <Controller
        name="configuration.aws_assumed_role_name"
        control={control}
        defaultValue=""
        render={({ field }) => (
          <TextField
            {...field}
            label="AWS Assumed Role Name"
            placeholder="Your role name"
            fullWidth
            margin="normal"
            error={
              !!(errors.configuration as FieldErrors)?.aws_assumed_role_name
            }
            helperText={
              authMethod === "service_account"
                ? "Optional: role in the target account to assume from the pod's role"
                : "Optional: Role name to assume"
            }
            readOnly={readonly}
          />
        )}
      />
      <Controller
        name="configuration.aws_partition"
        control={control}
        defaultValue=""
        render={({ field }) => (
          <TextField
            {...field}
            label="AWS Partition"
            placeholder="aws"
            fullWidth
            margin="normal"
            error={!!(errors.configuration as FieldErrors)?.aws_partition}
            helperText="Optional: partition used to build the assumed role ARN, e.g. aws-cn for AWS China. Defaults to aws if empty"
            readOnly={readonly}
          />
        )}
      />
      <Controller
        name="configuration.aws_session_duration"
        control={control}
        defaultValue="3600"
        render={({ field }) => (
          <TextField
            {...field}
            label="AWS Session Duration (seconds)"
            placeholder="3600"
            type="number"
            fullWidth
            margin="normal"
            error={
              !!(errors.configuration as FieldErrors)?.aws_session_duration
            }
            helperText="Duration for the assumed role session in seconds"
            readOnly={readonly}
          />
        )}
      />
      <Controller
        name="configuration.aws_default_region"
        control={control}
        defaultValue=""
        render={({ field }) => (
          <TextField
            {...field}
            label="AWS Default Region"
            fullWidth
            margin="normal"
            error={!!(errors.configuration as FieldErrors)?.aws_default_region}
            helperText={
              (errors.configuration as any)?.aws_default_region?.message ||
              "Default AWS region for resource management (default to us-east-1 if not specified)"
            }
            readOnly={readonly}
          />
        )}
      />
      {isCreateMode && (
        <Controller
          name="createStorage"
          control={control}
          defaultValue={false}
          render={({ field }) => (
            <>
              <FormControlLabel
                className="-ml-[3.5px]"
                control={<Switch {...field} checked={field.value} />}
                label="Automatically create S3 bucket for OpenTofu/Terraform remote state management"
              />
              <span className="mt-1 block text-caption text-fg-muted">
                S3 bucket named{" "}
                <InlineCode disableCopy>
                  infrakitchen-{"{AWS_ACCOUNT_ID}"}-bucket
                </InlineCode>{" "}
                will be created in{" "}
                <InlineCode disableCopy>us-east-1</InlineCode> region.
              </span>
            </>
          )}
        />
      )}
    </>
  );
};

export const renderFieldsForProvider = (
  provider: string,
  control: Control<any>,
  errors: FieldErrors<FormValues>,
  readonly: boolean = false,
  isCreateMode: boolean = false,
  /** Set when editing a saved integration. */
  integrationId?: string,
) => {
  switch (provider) {
    case "aws":
      return (
        <AwsProviderFields
          control={control}
          errors={errors}
          readonly={readonly}
          isCreateMode={isCreateMode}
        />
      );

    case "gcp":
      return (
        <GcpProviderFields
          control={control}
          errors={errors}
          readonly={readonly}
          isCreateMode={isCreateMode}
        />
      );

    case "azurerm":
      return (
        <>
          <Controller
            name="configuration.client_id"
            control={control}
            defaultValue=""
            rules={{
              required: "Client ID is required",
            }}
            render={({ field }) => (
              <TextField
                {...field}
                label="Client ID"
                fullWidth
                margin="normal"
                error={!!(errors.configuration as FieldErrors)?.client_id}
                helperText={
                  (errors.configuration as any)?.client_id?.message ||
                  "Azure Resource Manager Client ID"
                }
                required
                readOnly={readonly}
              />
            )}
          />
          <Controller
            name="configuration.subscription_id"
            control={control}
            defaultValue=""
            rules={{
              required: "Subscription ID is required",
            }}
            render={({ field }) => (
              <TextField
                {...field}
                label="Subscription ID"
                fullWidth
                margin="normal"
                error={!!(errors.configuration as FieldErrors)?.subscription_id}
                helperText={
                  (errors.configuration as any)?.subscription_id?.message ||
                  "Azure Resource Manager Subscription ID"
                }
                required
                readOnly={readonly}
              />
            )}
          />
          <Controller
            name="configuration.tenant_id"
            control={control}
            defaultValue=""
            rules={{
              required: "Tenant ID is required",
            }}
            render={({ field }) => (
              <TextField
                {...field}
                label="Tenant ID"
                fullWidth
                margin="normal"
                error={!!(errors.configuration as FieldErrors)?.tenant_id}
                helperText={
                  (errors.configuration as any)?.tenant_id?.message ||
                  "Azure Resource Manager Tenant ID"
                }
                required
                readOnly={readonly}
              />
            )}
          />
          <Controller
            name="configuration.client_secret"
            control={control}
            defaultValue=""
            rules={{
              required: "Client Secret is required",
            }}
            render={({ field }) => (
              <TextField
                {...field}
                label="Client Secret"
                fullWidth
                margin="normal"
                type="password"
                error={!!(errors.configuration as FieldErrors)?.client_secret}
                helperText={
                  (errors.configuration as any)?.client_secret?.message ||
                  "Azure Resource Manager Client Secret"
                }
                required
                readOnly={readonly}
              />
            )}
          />
        </>
      );
    case "azure_devops":
      return (
        <>
          <Controller
            name="configuration.organization"
            control={control}
            defaultValue=""
            rules={{
              required: "Azure Organization is required",
            }}
            render={({ field }) => (
              <TextField
                {...field}
                label="Azure Organization"
                fullWidth
                margin="normal"
                error={!!(errors.configuration as FieldErrors)?.organization}
                helperText={
                  (errors.configuration as any)?.organization?.message ||
                  "Your Azure DevOps organization name"
                }
                required
                readOnly={readonly}
              />
            )}
          />
          <Controller
            name="configuration.azure_access_token"
            control={control}
            defaultValue=""
            rules={{
              required: "Azure Access Token is required",
            }}
            render={({ field }) => (
              <TextField
                {...field}
                label="Azure Access Token"
                fullWidth
                margin="normal"
                type="password"
                error={
                  !!(errors.configuration as FieldErrors)?.azure_access_token
                }
                helperText={
                  (errors.configuration as any)?.azure_access_token?.message ||
                  "Personal Access Token for Azure DevOps"
                }
                required
                readOnly={readonly}
              />
            )}
          />
        </>
      );
    case "azure_devops_ssh":
      return (
        <>
          <Controller
            name="configuration.azure_ssh_private_key"
            control={control}
            defaultValue=""
            rules={{
              required: "Azure SSH Private Key is required",
            }}
            render={({ field }) => (
              <TextField
                {...field}
                label="Azure SSH Private Key"
                multiline
                minRows={4}
                maxRows={8}
                fullWidth
                margin="normal"
                error={
                  !!(errors.configuration as FieldErrors)?.azure_ssh_private_key
                }
                helperText={
                  (errors.configuration as any)?.azure_ssh_private_key
                    ?.message ||
                  "SSH private key for Azure DevOps repository access"
                }
                required
                readOnly={readonly}
              />
            )}
          />
        </>
      );

    case "mongodb_atlas":
      return (
        <>
          <Controller
            name="configuration.mongodb_atlas_org_id"
            control={control}
            defaultValue=""
            rules={{ required: "Org ID is required" }}
            render={({ field }) => (
              <TextField
                {...field}
                label="MongoDB Atlas Org ID"
                fullWidth
                margin="normal"
                error={
                  !!(errors.configuration as FieldErrors)?.mongodb_atlas_org_id
                }
                helperText={
                  (errors.configuration as any)?.mongodb_atlas_org_id
                    ?.message || "Your MongoDB Atlas Organization ID"
                }
                required
                readOnly={readonly}
              />
            )}
          />

          <Controller
            name="configuration.mongodb_atlas_public_key"
            control={control}
            defaultValue=""
            rules={{ required: "Public key is required" }}
            render={({ field }) => (
              <TextField
                {...field}
                label="MongoDB Atlas Public Key"
                fullWidth
                margin="normal"
                error={
                  !!(errors.configuration as FieldErrors)
                    ?.mongodb_atlas_public_key
                }
                helperText={
                  (errors.configuration as any)?.mongodb_atlas_public_key
                    ?.message || "Your MongoDB Atlas API Public Key"
                }
                required
                readOnly={readonly}
              />
            )}
          />

          <Controller
            name="configuration.mongodb_atlas_private_key"
            control={control}
            defaultValue=""
            rules={{ required: "Private key is required" }}
            render={({ field }) => (
              <TextField
                {...field}
                label="MongoDB Atlas Private Key"
                fullWidth
                margin="normal"
                type="password"
                error={
                  !!(errors.configuration as FieldErrors)
                    ?.mongodb_atlas_private_key
                }
                helperText={
                  (errors.configuration as any)?.mongodb_atlas_private_key
                    ?.message || "Your MongoDB Atlas API Private Key"
                }
                required
                readOnly={readonly}
              />
            )}
          />
        </>
      );

    case "postgresql":
      return (
        <>
          <Controller
            name="configuration.pg_host"
            control={control}
            defaultValue={""}
            rules={{ required: "Host is required" }}
            render={({ field }) => (
              <TextField
                {...field}
                label="Host"
                fullWidth
                margin="normal"
                error={!!(errors.configuration as FieldErrors)?.pg_host}
                helperText={
                  (errors.configuration as any)?.pg_host?.message ||
                  "PostgreSQL server hostname"
                }
                required
                readOnly={readonly}
              />
            )}
          />
          <Controller
            name="configuration.pg_port"
            control={control}
            defaultValue={5432}
            rules={{ required: "Port is required" }}
            render={({ field }) => (
              <TextField
                {...field}
                label="Port"
                fullWidth
                margin="normal"
                type="number"
                error={!!(errors.configuration as FieldErrors)?.pg_port}
                helperText={
                  (errors.configuration as any)?.pg_port?.message ||
                  "PostgreSQL server port"
                }
                required
                readOnly={readonly}
              />
            )}
          />
          <Controller
            name="configuration.pg_database"
            control={control}
            defaultValue={""}
            rules={{ required: "Database is required" }}
            render={({ field }) => (
              <TextField
                {...field}
                label="Database"
                fullWidth
                margin="normal"
                error={!!(errors.configuration as FieldErrors)?.pg_database}
                helperText={
                  (errors.configuration as any)?.pg_database?.message ||
                  "Created if it does not exist, one database per integration"
                }
                required
                readOnly={readonly}
              />
            )}
          />
          <Controller
            name="configuration.pg_maintenance_database"
            control={control}
            defaultValue="postgres"
            rules={{ required: "Maintenance database is required" }}
            render={({ field }) => (
              <TextField
                {...field}
                label="Maintenance Database"
                fullWidth
                margin="normal"
                error={
                  !!(errors.configuration as FieldErrors)
                    ?.pg_maintenance_database
                }
                helperText={
                  (errors.configuration as any)?.pg_maintenance_database
                    ?.message ||
                  "Existing database used to create the database when it does not exist"
                }
                required
                readOnly={readonly}
              />
            )}
          />
          <Controller
            name="configuration.pg_user"
            control={control}
            defaultValue={""}
            rules={{ required: "User is required" }}
            render={({ field }) => (
              <TextField
                {...field}
                label="User"
                fullWidth
                margin="normal"
                error={!!(errors.configuration as FieldErrors)?.pg_user}
                helperText={
                  (errors.configuration as any)?.pg_user?.message ||
                  "PostgreSQL user"
                }
                required
                readOnly={readonly}
              />
            )}
          />
          <Controller
            name="configuration.pg_password"
            control={control}
            defaultValue={""}
            rules={{ required: "Password is required" }}
            render={({ field }) => (
              <TextField
                {...field}
                label="Password"
                fullWidth
                margin="normal"
                type="password"
                error={!!(errors.configuration as FieldErrors)?.pg_password}
                helperText={
                  (errors.configuration as any)?.pg_password?.message ||
                  "PostgreSQL user password"
                }
                required
                readOnly={readonly}
              />
            )}
          />
          <Controller
            name="configuration.pg_sslmode"
            control={control}
            defaultValue="require"
            render={({ field }) => (
              <FormControl fullWidth margin="normal">
                <InputLabel id="pg-sslmode-label">SSL Mode</InputLabel>
                <Select
                  {...field}
                  labelId="pg-sslmode-label"
                  label="SSL Mode"
                  disabled={readonly}
                >
                  {[
                    "disable",
                    "allow",
                    "prefer",
                    "require",
                    "verify-ca",
                    "verify-full",
                  ].map((mode) => (
                    <MenuItem key={mode} value={mode}>
                      {mode}
                    </MenuItem>
                  ))}
                </Select>
                <FormHelperText>
                  libpq sslmode for the connection
                </FormHelperText>
              </FormControl>
            )}
          />
        </>
      );

    case "datadog":
      return (
        <>
          <Controller
            name="configuration.datadog_api_url"
            control={control}
            defaultValue=""
            rules={{ required: "API URL is required" }}
            render={({ field }) => (
              <TextField
                {...field}
                label="Datadog API URL"
                fullWidth
                margin="normal"
                error={!!(errors.configuration as FieldErrors)?.datadog_api_url}
                helperText={
                  !!(errors.configuration as FieldErrors)?.datadog_api_url
                    ?.message
                }
                required
                readOnly={readonly}
              />
            )}
          />

          <Controller
            name="configuration.datadog_api_key"
            control={control}
            defaultValue=""
            rules={{
              required: "Datadog API Key is required",
            }}
            render={({ field }) => (
              <TextField
                {...field}
                label="Datadog API Key"
                fullWidth
                margin="normal"
                type="password"
                error={
                  !!(errors.configuration as FieldErrors)?.data_dog_api_key
                }
                helperText={
                  (errors.configuration as any)?.data_dog_api_key?.message ||
                  "Your Datadog API key for authentication"
                }
                required
                readOnly={readonly}
              />
            )}
          />

          <Controller
            name="configuration.datadog_app_key"
            control={control}
            defaultValue=""
            rules={{
              required: "Datadog App Key is required",
            }}
            render={({ field }) => (
              <TextField
                {...field}
                label="Datadog App Key"
                fullWidth
                margin="normal"
                type="password"
                error={
                  !!(errors.configuration as FieldErrors)?.data_dog_app_key
                }
                helperText={
                  (errors.configuration as any)?.data_dog_app_key?.message ||
                  "Your Datadog Application key"
                }
                required
                readOnly={readonly}
              />
            )}
          />
        </>
      );

    case "cloudflare":
      return (
        <>
          <Controller
            name="configuration.cloudflare_api_token"
            control={control}
            defaultValue=""
            rules={{ required: "Cloudflare API Token is required" }}
            render={({ field }) => (
              <TextField
                {...field}
                label="Cloudflare API Token"
                fullWidth
                margin="normal"
                type="password"
                error={
                  !!(errors.configuration as FieldErrors)?.cloudflare_api_token
                }
                helperText={
                  (errors.configuration as any)?.cloudflare_api_token
                    ?.message ||
                  "API token with the permissions your OpenTofu modules need"
                }
                required
                readOnly={readonly}
              />
            )}
          />

          <Controller
            name="configuration.cloudflare_account_id"
            control={control}
            defaultValue=""
            rules={{
              pattern: {
                value: /^\s*[0-9a-fA-F]{32}\s*$/,
                message: "Account ID must be 32 hexadecimal characters",
              },
            }}
            render={({ field }) => (
              <TextField
                {...field}
                label="Cloudflare Account ID"
                fullWidth
                margin="normal"
                error={
                  !!(errors.configuration as FieldErrors)?.cloudflare_account_id
                }
                helperText={
                  (errors.configuration as any)?.cloudflare_account_id
                    ?.message ||
                  "Optional. Required for account-owned tokens; available to modules as var.cloudflare_account_id"
                }
                readOnly={readonly}
              />
            )}
          />
        </>
      );

    case "anthropic":
      return (
        <>
          <Controller
            name="configuration.anthropic_api_key"
            control={control}
            defaultValue=""
            rules={{ required: "Claude API key is required" }}
            render={({ field }) => (
              <TextField
                {...field}
                label="Claude API Key"
                fullWidth
                margin="normal"
                type="password"
                error={
                  !!(errors.configuration as FieldErrors)?.anthropic_api_key
                }
                helperText={
                  (errors.configuration as any)?.anthropic_api_key?.message ||
                  "API key from the Claude Console"
                }
                required
                readOnly={readonly}
              />
            )}
          />

          <AiModelField
            control={control}
            provider="anthropic"
            modelKey="anthropic_model"
            listingKeys={["anthropic_api_key"]}
            defaultModel="claude-opus-5-5"
            hint="Default model for AI Assist, e.g. claude-opus-5-5, claude-sonnet-5-5 or claude-haiku-5-5"
            error={(errors.configuration as any)?.anthropic_model?.message}
            readonly={readonly}
            integrationId={integrationId}
          />

          <Controller
            name="configuration.anthropic_effort"
            control={control}
            defaultValue="medium"
            render={({ field }) => (
              <FormControl fullWidth margin="normal">
                <InputLabel id="anthropic-effort-label">Effort</InputLabel>
                <Select
                  {...field}
                  labelId="anthropic-effort-label"
                  label="Effort"
                  disabled={readonly}
                >
                  {["low", "medium", "high", "xhigh", "max"].map((effort) => (
                    <MenuItem key={effort} value={effort}>
                      {effort}
                    </MenuItem>
                  ))}
                </Select>
                <FormHelperText>
                  How thoroughly the model works. Higher effort is slower and
                  uses more tokens
                </FormHelperText>
              </FormControl>
            )}
          />
        </>
      );

    case "gemini":
      return (
        <>
          <Controller
            name="configuration.gemini_api_key"
            control={control}
            defaultValue=""
            rules={{ required: "Gemini API key is required" }}
            render={({ field }) => (
              <TextField
                {...field}
                label="Gemini API Key"
                fullWidth
                margin="normal"
                type="password"
                error={!!(errors.configuration as FieldErrors)?.gemini_api_key}
                helperText={
                  (errors.configuration as any)?.gemini_api_key?.message ||
                  "API key from Google AI Studio"
                }
                required
                readOnly={readonly}
              />
            )}
          />

          <AiModelField
            control={control}
            provider="gemini"
            modelKey="gemini_model"
            listingKeys={["gemini_api_key"]}
            defaultModel="gemini-4-hydrogen"
            hint="Default model for AI Assist, e.g. gemini-4-hydrogen (free tier), gemini-4-neon or gemini-4-carbon (paid only)"
            error={(errors.configuration as any)?.gemini_model?.message}
            readonly={readonly}
            integrationId={integrationId}
          />

          <Controller
            name="configuration.gemini_thinking_level"
            control={control}
            defaultValue="default"
            render={({ field }) => (
              <FormControl fullWidth margin="normal">
                <InputLabel id="gemini-thinking-level-label">
                  Thinking level
                </InputLabel>
                <Select
                  {...field}
                  labelId="gemini-thinking-level-label"
                  label="Thinking level"
                  disabled={readonly}
                >
                  {["default", "minimal", "low", "medium", "high", "xhigh"].map(
                    (level) => (
                      <MenuItem key={level} value={level}>
                        {level === "default" ? "Model default" : level}
                      </MenuItem>
                    ),
                  )}
                </Select>
                <FormHelperText>
                  How much the model reasons before answering. Not every model
                  supports every level; Test Connection does not check it
                </FormHelperText>
              </FormControl>
            )}
          />
        </>
      );

    case "llamacpp":
      return (
        <>
          <Controller
            name="configuration.llamacpp_base_url"
            control={control}
            defaultValue=""
            rules={{
              required: "Server URL is required",
              pattern: {
                value: /^https?:\/\/\S+$/,
                message: "Start the URL with http:// or https://",
              },
            }}
            render={({ field }) => (
              <TextField
                {...field}
                label="Server URL"
                fullWidth
                margin="normal"
                placeholder="http://llama.internal:8080"
                error={
                  !!(errors.configuration as FieldErrors)?.llamacpp_base_url
                }
                helperText={
                  (errors.configuration as any)?.llamacpp_base_url?.message ||
                  "Address of llama-server as InfraKitchen's server reaches it"
                }
                required
                readOnly={readonly}
              />
            )}
          />

          <Controller
            name="configuration.llamacpp_api_key"
            control={control}
            defaultValue=""
            render={({ field }) => (
              <TextField
                {...field}
                value={field.value ?? ""}
                label="API Key"
                fullWidth
                margin="normal"
                type="password"
                helperText="Only when llama-server runs with --api-key"
                readOnly={readonly}
              />
            )}
          />

          <AiModelField
            control={control}
            provider="llamacpp"
            modelKey="llamacpp_model"
            listingKeys={["llamacpp_base_url", "llamacpp_api_key"]}
            listingNeeds="the server URL"
            defaultModel=""
            required={false}
            hint="Leave blank to use the model the server runs. A server in router mode needs one"
            error={(errors.configuration as any)?.llamacpp_model?.message}
            readonly={readonly}
            integrationId={integrationId}
          />

          <Controller
            name="configuration.llamacpp_reasoning"
            control={control}
            defaultValue="default"
            render={({ field }) => (
              <FormControl fullWidth margin="normal">
                <InputLabel id="llamacpp-reasoning-label">Reasoning</InputLabel>
                <Select
                  {...field}
                  labelId="llamacpp-reasoning-label"
                  label="Reasoning"
                  disabled={readonly}
                >
                  <MenuItem value="default">Server default</MenuItem>
                  <MenuItem value="off">Off</MenuItem>
                  <MenuItem value="low">Low</MenuItem>
                  <MenuItem value="medium">Medium</MenuItem>
                  <MenuItem value="high">High</MenuItem>
                </Select>
                <FormHelperText>
                  For reasoning models. The chat template decides what each
                  level does; models without reasoning ignore it
                </FormHelperText>
              </FormControl>
            )}
          />

          <Controller
            name="configuration.llamacpp_max_tokens"
            control={control}
            defaultValue={0}
            rules={{ min: { value: 0, message: "Must be 0 or more" } }}
            render={({ field }) => (
              <TextField
                {...field}
                onChange={(event) =>
                  field.onChange(
                    event.target.value === "" ? 0 : Number(event.target.value),
                  )
                }
                type="number"
                label="Max output tokens"
                fullWidth
                margin="normal"
                error={
                  !!(errors.configuration as FieldErrors)?.llamacpp_max_tokens
                }
                helperText={
                  (errors.configuration as any)?.llamacpp_max_tokens?.message ||
                  "Per model call. 0 leaves it to the server, which stops when the context is full"
                }
                readOnly={readonly}
              />
            )}
          />

          <Controller
            name="configuration.llamacpp_verify_tls"
            control={control}
            defaultValue={true}
            render={({ field }) => (
              <>
                <FormControlLabel
                  className="-ml-[3.5px]"
                  control={
                    <Switch
                      {...field}
                      checked={field.value}
                      disabled={readonly}
                    />
                  }
                  label="Verify the server's TLS certificate"
                />
                <span className="mt-1 block text-caption text-fg-muted">
                  Turn off only for an https server with a self-signed
                  certificate
                </span>
              </>
            )}
          />
        </>
      );

    case "github":
      return (
        <GithubProviderFields
          control={control}
          errors={errors}
          readonly={readonly}
          fixedAuthMethod={isCreateMode ? "token" : undefined}
        />
      );

    case "github_app":
      return (
        <GithubProviderFields
          control={control}
          errors={errors}
          readonly={readonly}
          fixedAuthMethod="app"
        />
      );

    case "github_ssh":
      return (
        <>
          <Controller
            name="configuration.github_ssh_private_key"
            control={control}
            defaultValue=""
            rules={{ required: "SSH key is required" }}
            render={({ field }) => (
              <TextField
                {...field}
                label="GitHub SSH Private Key"
                multiline
                minRows={4}
                maxRows={8}
                fullWidth
                margin="normal"
                error={
                  !!(errors.configuration as FieldErrors)
                    ?.github_ssh_private_key
                }
                helperText={
                  (errors.configuration as any)?.github_ssh_private_key
                    ?.message || "SSH private key for GitHub repository access"
                }
                required
                readOnly={readonly}
              />
            )}
          />
        </>
      );

    case "gitlab":
      return (
        <>
          <Controller
            name="configuration.gitlab_server_url"
            control={control}
            defaultValue="https://gitlab.com"
            rules={{ required: "GitLab Server URL is required" }}
            render={({ field }) => (
              <TextField
                {...field}
                label="GitLab Server URL"
                fullWidth
                margin="normal"
                error={
                  !!(errors.configuration as FieldErrors)?.gitlab_server_url
                }
                helperText={
                  !!(errors.configuration as FieldErrors)?.gitlab_server_url
                    ?.message
                }
                required
                readOnly={readonly}
              />
            )}
          />

          <Controller
            name="configuration.gitlab_token"
            control={control}
            defaultValue=""
            rules={{
              required: "GitLab Token is required",
            }}
            render={({ field }) => (
              <TextField
                {...field}
                label="GitLab Token"
                fullWidth
                margin="normal"
                type="password"
                error={!!(errors.configuration as FieldErrors)?.gitlab_token}
                helperText={
                  (errors.configuration as any)?.gitlab_token?.message ||
                  "The token will be securely stored and encrypted"
                }
                required
                readOnly={readonly}
              />
            )}
          />
        </>
      );

    case "bitbucket_ssh":
      return (
        <>
          <Controller
            name="configuration.bitbucket_ssh_private_key"
            control={control}
            defaultValue=""
            rules={{ required: "SSH key is required" }}
            render={({ field }) => (
              <TextField
                {...field}
                label="Bitbucket SSH Private Key"
                multiline
                minRows={4}
                maxRows={8}
                fullWidth
                margin="normal"
                error={
                  !!(errors.configuration as FieldErrors)
                    ?.bitbucket_ssh_private_key
                }
                helperText={
                  (errors.configuration as any)?.bitbucket_ssh_private_key
                    ?.message ||
                  "SSH private key for Bitbucket repository access"
                }
                required
                readOnly={readonly}
              />
            )}
          />
        </>
      );

    case "bitbucket":
      return (
        <>
          <Controller
            name="configuration.bitbucket_user"
            control={control}
            defaultValue=""
            rules={{ required: "User email is required" }}
            render={({ field }) => (
              <TextField
                {...field}
                label="Bitbucket User Email"
                fullWidth
                margin="normal"
                error={!!(errors.configuration as FieldErrors)?.bitbucket_user}
                helperText={
                  (errors.configuration as any)?.bitbucket_user?.message ||
                  "Email address associated with your Bitbucket account"
                }
                required
                readOnly={readonly}
              />
            )}
          />

          <Controller
            name="configuration.bitbucket_key"
            control={control}
            defaultValue=""
            rules={{ required: "Bitbucket API token is required" }}
            render={({ field }) => (
              <TextField
                {...field}
                label="Bitbucket API Token"
                fullWidth
                margin="normal"
                type="password"
                error={!!(errors.configuration as FieldErrors)?.bitbucket_key}
                helperText={
                  (errors.configuration as any)?.bitbucket_key?.message ||
                  "App password or API token for Bitbucket access"
                }
                required
                readOnly={readonly}
              />
            )}
          />
        </>
      );
    case "vault":
      return (
        <>
          <Controller
            name="configuration.vault_domain"
            control={control}
            defaultValue=""
            rules={{ required: "Vault domain is required" }}
            render={({ field }) => (
              <TextField
                {...field}
                label="Vault Domain"
                fullWidth
                margin="normal"
                error={!!(errors.configuration as FieldErrors)?.vault_domain}
                helperText={
                  (errors.configuration as any)?.vault_domain?.message ||
                  "Vault server domain or URL"
                }
                required
                readOnly={readonly}
              />
            )}
          />

          <Controller
            name="configuration.vault_token"
            control={control}
            defaultValue=""
            rules={{ required: "Vault token is required" }}
            render={({ field }) => (
              <TextField
                {...field}
                label="Vault Token"
                fullWidth
                margin="normal"
                type="password"
                error={!!(errors.configuration as FieldErrors)?.vault_token}
                helperText={
                  (errors.configuration as any)?.vault_token?.message ||
                  "Vault authentication token"
                }
                required
                readOnly={readonly}
              />
            )}
          />
        </>
      );
    case "slack":
      return (
        <>
          <Controller
            name="configuration.slack_bot_token"
            control={control}
            defaultValue=""
            rules={{ required: "Slack token is required" }}
            render={({ field }) => (
              <TextField
                {...field}
                label="Slack Bot Token"
                fullWidth
                margin="normal"
                type="password"
                error={!!(errors.configuration as FieldErrors)?.slack_token}
                helperText={
                  (errors.configuration as any)?.slack_token?.message ||
                  "Bot User OAuth Token for Slack API authentication"
                }
                required
                readOnly={readonly}
              />
            )}
          />
        </>
      );
    case "aws_ecr":
      return (
        <AwsEcrProviderFields
          control={control}
          errors={errors}
          readonly={readonly}
        />
      );
    case "bedrock":
      return (
        <BedrockProviderFields
          control={control}
          errors={errors}
          readonly={readonly}
          integrationId={integrationId}
        />
      );
    default:
      return null;
  }
};

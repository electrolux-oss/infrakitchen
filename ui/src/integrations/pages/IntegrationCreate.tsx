import { useCallback, useState, useMemo } from "react";

import { Control, useForm, Controller } from "react-hook-form";
import { useNavigate } from "react-router";

import { useConfig, LabelInput } from "../../common";
import CreatePageContainer from "../../common/CreatePageContainer";
import {
  useCreatePageBack,
  useCreateParams,
} from "../../common/hooks/useCreatePrefill";
import { notify, notifyError } from "../../common/hooks/useNotification";
import { HeroArrowTopRightOnSquareIcon } from "../../icons";
import {
  Button,
  TextField,
  Card,
  CardContent,
  CardHeader,
  Tab,
  Tabs,
  StepNumber,
} from "../../ui";
import { buttonClasses } from "../../ui/Button";
import { CREATE_INTEGRATION_WITH_STORAGE_MUTATION } from "../../use_cases/graphql";
import { cn } from "../../utils/cn";
import { renderFieldsForProvider } from "../components/IntegrationProviderForms";
import { providers } from "../constants";
import {
  GqlIntegration,
  VALIDATE_INTEGRATION_CONFIG_MUTATION,
} from "../graphql";
import {
  ConnectionType,
  IntegrationType,
  IntegrationValidationResult,
  IntegrationWithStorageCreate,
} from "../types";

const connectionTypeLabels: Record<ConnectionType, string> = {
  [ConnectionType.TOKEN]: "Token Authentication",
  [ConnectionType.SSH]: "SSH Key Authentication",
  [ConnectionType.APP]: "GitHub App",
};

const connectionCredentialLabels: Record<ConnectionType, string> = {
  [ConnectionType.TOKEN]: "token",
  [ConnectionType.SSH]: "SSH key",
  [ConnectionType.APP]: "App credentials",
};

const IntegrationCreatePage = () => {
  // In the global Create dialog the provider is picked there, not in the URL.
  const { provider } = useCreateParams();
  const navigate = useNavigate();
  const handleBack = useCreatePageBack("integrations");
  const { linkPrefix, ikApi } = useConfig();

  const providerVariants = useMemo(
    () => providers.filter((p) => provider === p.slug),
    [provider],
  );

  const hasMultipleAuthMethods = providerVariants.length > 1;

  const [connectionType, setConnectionType] = useState<ConnectionType>(
    ConnectionType.TOKEN,
  );

  const providerObject = useMemo(
    () =>
      providerVariants.find((p) => p.connectionType === connectionType) ||
      providerVariants[0],
    [providerVariants, connectionType],
  );

  const {
    control,
    handleSubmit,
    trigger,
    getValues,
    formState: { errors },
  } = useForm<IntegrationWithStorageCreate>({
    mode: "onChange",
    defaultValues: {
      name: "",
      integrationType: providerObject?.type,
      integrationProvider: providerObject?.slug,
      description: "",
      labels: [],
      createStorage: false,
      configuration: {},
    },
  });

  const formProviderSlug =
    connectionType === ConnectionType.SSH
      ? `${providerObject.slug}_ssh`
      : providerObject.slug;

  const fieldsProviderSlug =
    connectionType === ConnectionType.APP
      ? `${providerObject.slug}_app`
      : formProviderSlug;

  const authMethodConfiguration = useMemo(
    () =>
      providerObject.slug === "github" && connectionType !== ConnectionType.SSH
        ? {
            github_auth_method:
              connectionType === ConnectionType.APP ? "app" : "token",
          }
        : {},
    [providerObject.slug, connectionType],
  );

  const handleSave = useCallback(
    async (data: any) => {
      const isValid = await trigger();
      if (!isValid) {
        notifyError(new Error("Fix validation errors before saving."));
        return;
      }

      try {
        const response = await ikApi.graphqlRequest<{
          createIntegrationWithStorage: GqlIntegration;
        }>(CREATE_INTEGRATION_WITH_STORAGE_MUTATION, {
          input: {
            name: data.name,
            description: data.description,
            labels: data.labels,
            integrationType: data.integrationType,
            integrationProvider: formProviderSlug,
            createStorage: data.createStorage,
            configuration: {
              ...data.configuration,
              ...authMethodConfiguration,
              integration_provider: formProviderSlug,
            },
          },
        });

        const createdId = response.createIntegrationWithStorage.id;
        if (createdId) {
          navigate(`${linkPrefix}integrations/${createdId}`);
          notify("Integration created successfully!", "success");
        }
      } catch (error: any) {
        notifyError(error);
      }
    },
    [
      ikApi,
      linkPrefix,
      trigger,
      navigate,
      formProviderSlug,
      authMethodConfiguration,
    ],
  );

  const handleValidation = useCallback(async () => {
    const isValid = await trigger();
    if (!isValid) {
      notifyError(new Error("Fix validation errors before testing."));
      return;
    }
    const { name, description, labels, configuration, integrationType } =
      getValues();

    const input = {
      name,
      description,
      labels,
      integrationType,
      integrationProvider: formProviderSlug,
      configuration: {
        ...configuration,
        ...authMethodConfiguration,
        integration_provider: formProviderSlug,
      },
    };

    try {
      const response = await ikApi.graphqlRequest<{
        validateIntegrationConfig: IntegrationValidationResult;
      }>(VALIDATE_INTEGRATION_CONFIG_MUTATION, { input });

      const result = response.validateIntegrationConfig;
      if (result.isValid) {
        notify("Validation successful!", "success");
      } else {
        notifyError(
          new Error(
            `Validation failed: ${result.message || "No message provided."}`,
          ),
        );
      }
    } catch (error: any) {
      notifyError(error);
    }
  }, [ikApi, getValues, trigger, formProviderSlug, authMethodConfiguration]);

  const hasInstructions =
    (providerObject?.instructions.length ?? 0) > 0 ||
    Boolean(providerObject?.tokenLink);

  if (!providerObject) {
    return (
      <CreatePageContainer title="Integration Not Found">
        <h5 className="m-0 text-h5">
          The specified integration provider was not found.
        </h5>
        <Button className="mt-4" onClick={handleBack}>
          Go Back
        </Button>
      </CreatePageContainer>
    );
  }

  return (
    <CreatePageContainer
      title={`Set up ${providerObject?.name} Integration`}
      bottomActions={
        <>
          <Button onClick={handleValidation}>Test Connection</Button>
          <Button onClick={handleBack}>Cancel</Button>
          <Button
            variant="contained"
            onClick={handleSubmit(handleSave, () =>
              notifyError(new Error("Fix validation errors before saving.")),
            )}
          >
            Save
          </Button>
        </>
      }
    >
      {hasMultipleAuthMethods && (
        <div className="mb-6">
          <Tabs
            appearance="segmented"
            value={connectionType}
            onChange={(_, newValue: ConnectionType) => {
              setConnectionType(newValue);
            }}
            aria-label="Authentication method"
          >
            {providerVariants.map((variant) => (
              <Tab
                key={variant.connectionType}
                label={connectionTypeLabels[variant.connectionType!]}
                value={variant.connectionType}
              />
            ))}
          </Tabs>
        </div>
      )}
      <Card className="w-full min-w-80">
        <CardHeader
          title={
            <div className="flex items-center">
              {providerObject.icon && (
                <span className="flex size-12 shrink-0 items-center justify-center rounded-surface border border-solid border-divider bg-canvas">
                  <providerObject.icon width="28" height="28" />
                </span>
              )}
              <div className="ml-4">
                <h2 className="m-0 text-h6">
                  {providerObject.name} Integration Setup
                </h2>
                <p className="m-0 text-body2 text-fg-muted">
                  {`Connect ${providerObject.name} to integrate with InfraKitchen.`}
                </p>
              </div>
            </div>
          }
        />
        {hasInstructions && (
          <CardContent>
            {/* Inline code inside instruction steps renders through the shared
              InlineCode component; block snippets keep the code-font look. */}
            <div className="mx-6 rounded-surface bg-hover p-4 [&_pre]:m-1 [&_pre]:overflow-x-auto [&_pre]:rounded-code [&_pre]:bg-hover [&_pre]:p-2 [&_pre]:font-mono [&_pre]:text-[0.85em] [&_pre]:whitespace-pre-wrap">
              <p className="m-0 mb-2 text-body2 font-semibold">
                How to connect to {providerObject.name}:
              </p>
              <div className="flex flex-col gap-2">
                {providerObject.instructions.map((line, index) => (
                  // eslint-disable-next-line @eslint-react/no-array-index-key -- ordered, static setup steps
                  <div className="flex gap-3" key={index}>
                    <StepNumber className="mt-[0.8px]" step={index + 1} />
                    <span className="self-center">{line}</span>
                  </div>
                ))}
              </div>
              {providerObject.tokenLink && (
                <a
                  className={cn(buttonClasses({}), "mt-4 no-underline")}
                  href={providerObject.tokenLink}
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  {providerObject.tokenLinkLabel ??
                    `Open ${providerObject.name} Settings`}
                  <span className="ml-2 inline-flex text-[14px]">
                    <HeroArrowTopRightOnSquareIcon fontSize="inherit" />
                  </span>
                </a>
              )}
            </div>
          </CardContent>
        )}
      </Card>{" "}
      <Card className="w-full min-w-80 rounded-surface border border-divider shadow-none">
        <CardHeader
          title="Integration Details"
          subheader={
            providerObject.type === IntegrationType.CONTAINER_REGISTRY
              ? `Provide your integration name and ${providerObject.name} registry details`
              : providerObject.type === IntegrationType.AI
                ? `Provide your integration name and ${providerObject.name} ${providerObject.slug === "llamacpp" ? "server details" : "API key"}`
                : `Provide your integration name and ${providerObject.name} ${connectionCredentialLabels[connectionType]}`
          }
        />

        <CardContent>
          <Controller
            name="name"
            control={control}
            rules={{
              required: "Integration Name is required",
              pattern: {
                value: /^[a-zA-Z0-9_-]+$/,
                message:
                  "Only letters, numbers, underscore, and hyphen allowed",
              },
            }}
            render={({ field }) => (
              <TextField
                {...field}
                label="Integration Name"
                error={!!errors.name}
                required
                helperText={
                  errors.name ? errors.name.message : "Provide a unique name"
                }
                fullWidth
                margin="normal"
              />
            )}
          />
          <Controller
            name="description"
            control={control}
            render={({ field }) => (
              <TextField
                {...field}
                label="Description"
                helperText={
                  errors.description
                    ? errors.description.message
                    : "Provide a short description"
                }
                fullWidth
                margin="normal"
              />
            )}
          />

          <Controller
            name="labels"
            control={control}
            render={({ field }) => <LabelInput {...field} errors={errors} />}
          />
          {renderFieldsForProvider(
            fieldsProviderSlug,
            control as Control<any>,
            errors,
            false,
            true,
          )}
        </CardContent>
      </Card>
    </CreatePageContainer>
  );
};

IntegrationCreatePage.path = "/integrations/:provider/setup";

export { IntegrationCreatePage };

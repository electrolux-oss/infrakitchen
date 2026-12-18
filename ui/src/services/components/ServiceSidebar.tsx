import { useCallback, useMemo, useRef, useState } from "react";

import { UserAvatar } from "../../common";
import {
  EntitySidebar,
  SidebarSection,
} from "../../common/components/cards/EntitySidebar";
import { SidebarDetailsSection } from "../../common/components/cards/SidebarDetailsSection";
import { CommonEditableField } from "../../common/components/editors/CommonEditableField";
import { EditableDescriptionField } from "../../common/components/editors/EditableDescriptionField";
import { EditableNameField } from "../../common/components/editors/EditableNameField";
import { EditableTagsField } from "../../common/components/editors/EditableTagsField";
import { MultiSelectEditor } from "../../common/components/editors/MultiSelectEditor";
import { compareUsersActiveFirst } from "../../common/components/entities/UserAvatarList";
import {
  CommonField,
  EntityReference,
} from "../../common/components/fields/CommonField";
import ReferenceInput from "../../common/components/inputs/ReferenceInput";
import { useConfig } from "../../common/context";
import { useEntityProvider } from "../../common/context/EntityContext";
import { useEntityFieldSaver } from "../../common/hooks/useEntityFieldSaver";
import { notifyError } from "../../common/hooks/useNotification";
import { HeroChevronDownIcon } from "../../icons";
import { SubscribeNotificationButton } from "../../notifications/components/SubscribeNotificationButton";
import { IkEntity } from "../../types";
import { Button, Collapse, TextField } from "../../ui";
import {
  ACTIVE_USERS_FILTER,
  GqlUserOwner,
  USERS_SHORT_QUERY,
} from "../../users/graphql";
import { cn } from "../../utils/cn";
import { GqlService } from "../graphql";
import {
  ServiceUpdateFieldInput,
  UPDATE_SERVICE_MUTATION,
} from "../graphql/mutations";
import { useServiceNotificationDialog } from "../hooks";
import { gitIntegrationHint } from "../repositoryUrl";

import { platformLabel } from "./builds";
import { PlatformSelector } from "./PlatformSelector";
import { BaseImageRegistries, ServiceRegistries } from "./ServiceRegistries";

type UserOption = GqlUserOwner & { displayName?: string | null };

type RepositoryValue = { url: string; integrationId: string | null };

const getUserLabel = (user: UserOption) => {
  const label = user.displayName || user.identifier;
  return user.deactivated ? `${label} (deactivated)` : label;
};

const sameUserSet = (a: UserOption[] | null, b: UserOption[] | null) => {
  const x = (a || []).map((user) => user.id).sort();
  const y = (b || []).map((user) => user.id).sort();

  return x.length === y.length && x.join("|") === y.join("|");
};

const ownersDisplay = (owners: UserOption[] | null) => {
  if (!owners || owners.length === 0) {
    return <p className="m-0 text-body2 text-fg-muted">None</p>;
  }

  return (
    <div className="flex flex-wrap gap-2">
      {owners.map((owner) => (
        <UserAvatar
          key={owner.id}
          id={owner.id}
          identifier={owner.identifier}
          deactivated={owner.deactivated}
        />
      ))}
    </div>
  );
};

export interface ServiceSidebarProps {
  service: GqlService;
  onSubscriptionChange?: () => void;
}

/**
 * Right context sidebar for the service detail page: groups the
 * service's description, relations and history so the main column can focus
 * on its policies, notifications and activity.
 */
export const ServiceSidebar = ({
  service,
  onSubscriptionChange,
}: ServiceSidebarProps) => {
  const { ikApi } = useConfig();
  const { actions, userEntityPermissions } = useEntityProvider();
  const canEdit = actions.includes("edit");
  const canEditOwners = userEntityPermissions.includes("admin");

  const { loading, isSubscribed, handleSubscribe, handleUnsubscribe } =
    useServiceNotificationDialog({
      serviceId: String(service.id),
      onSubscriptionChange,
    });

  const [users, setUsers] = useState<UserOption[]>([]);
  const [buffer, setBuffer] = useState<Record<string, IkEntity | IkEntity[]>>(
    {},
  );
  const ownersLoadedRef = useRef(false);
  const [showAdvanced, setShowAdvanced] = useState(
    service.buildContext !== ".",
  );

  const loadUsers = useCallback(async () => {
    if (ownersLoadedRef.current) {
      return;
    }

    ownersLoadedRef.current = true;

    try {
      const response = await ikApi.graphqlRequest<{ users: UserOption[] }>(
        USERS_SHORT_QUERY,
        {
          filter: ACTIVE_USERS_FILTER,
          sort: ["identifier", "ASC"],
          range: [0, 999],
        },
      );
      setUsers(response.users || []);
    } catch (error) {
      ownersLoadedRef.current = false;
      notifyError(error);
    }
  }, [ikApi]);

  const saveField = useEntityFieldSaver<ServiceUpdateFieldInput>(
    UPDATE_SERVICE_MUTATION,
    service.id,
    "Service",
  );

  const ownerValues = useMemo<UserOption[]>(
    () =>
      (service.owners || [])
        .map((owner) => {
          const loadedUser = users.find((user) => user.id === owner.id);
          return loadedUser || owner;
        })
        .sort(compareUsersActiveFirst),
    [service.owners, users],
  );

  return (
    <EntitySidebar ariaLabel="Service details">
      <SidebarSection
        title="About"
        action={
          <SubscribeNotificationButton
            isSubscribed={isSubscribed}
            isLoading={loading}
            onSubscribeClick={() => {
              void handleSubscribe();
            }}
            onUnsubscribeClick={() => {
              void handleUnsubscribe();
            }}
            entityName="service"
            showIncludeChildren={false}
          />
        }
      >
        <EditableNameField
          value={service.name}
          canEdit={canEdit}
          onSave={(value) => saveField({ name: value })}
        />
        <EditableDescriptionField
          value={service.description}
          canEdit={canEdit}
          onSave={(value) => saveField({ description: value })}
        />
        <EditableTagsField
          value={service.labels || []}
          canEdit={canEdit}
          onSave={(value) => saveField({ labels: value })}
        />
      </SidebarSection>

      <SidebarSection title="Relations">
        <CommonField
          name={"Project"}
          value={
            service.project ? (
              <EntityReference {...service.project} entityName="project" />
            ) : null
          }
          span="full"
        />
        <CommonEditableField<UserOption[]>
          name={"Owners"}
          canEdit={canEditOwners}
          value={ownerValues}
          ariaLabel="Edit owners"
          isEqual={sameUserSet}
          display={ownersDisplay(ownerValues)}
          onSave={(value) =>
            saveField({ owners: value.map((owner) => owner.id) })
          }
          onEditStart={loadUsers}
          renderEditor={({ value, onChange }) => (
            <MultiSelectEditor<UserOption>
              value={value}
              onChange={onChange}
              ariaLabel="Owners"
              placeholder="Select users"
              helperText="Users allowed to edit this service. Project owners can always edit it."
              options={users}
              getOptionLabel={getUserLabel}
            />
          )}
          span="full"
        />
        <CommonEditableField<RepositoryValue>
          name={"Code Repository"}
          canEdit={canEdit}
          value={{
            url: service.sourceCode?.sourceCodeUrl ?? "",
            integrationId: service.sourceCode?.integration?.id ?? null,
          }}
          ariaLabel="Edit code repository"
          isEqual={(a, b) =>
            a.url.trim() === b.url.trim() && a.integrationId === b.integrationId
          }
          display={
            service.sourceCode ? (
              <div className="flex min-w-0 flex-col gap-1">
                <span className="text-body2 break-all">
                  {service.sourceCode.sourceCodeUrl}
                </span>
                {service.sourceCode.integration && (
                  <span className="min-w-0">
                    <EntityReference
                      id={service.sourceCode.integration.id}
                      entityName="integration"
                      name={service.sourceCode.integration.name}
                      provider={
                        service.sourceCode.integration.integrationProvider
                      }
                    />
                  </span>
                )}
              </div>
            ) : (
              <span className="text-body2 text-fg-muted">Not set</span>
            )
          }
          onSave={(value) =>
            saveField({
              repositoryUrl: value.url.trim(),
              repositoryIntegrationId: value.url.trim()
                ? value.integrationId
                : null,
            })
          }
          renderEditor={({ value, onChange }) => (
            <>
              <TextField
                value={value.url}
                onChange={(e) => onChange({ ...value, url: e.target.value })}
                placeholder="git@github.com:org/repo.git"
                helperText="Where the service's code lives. Leave empty to unlink."
                aria-label="Repository URL"
                fullWidth
                margin="normal"
                autoFocus
              />
              <ReferenceInput
                ikApi={ikApi}
                buffer={buffer}
                setBuffer={setBuffer}
                entity_name="integrations"
                filter={{ integration_type: "git" }}
                value={value.integrationId}
                onChange={(integrationId: string | null) =>
                  onChange({ ...value, integrationId })
                }
                ariaLabel="Git integration"
                label="Git Integration"
                required={!!value.url.trim()}
                helpertext={gitIntegrationHint(value.url)}
              />
            </>
          )}
          span="full"
        />
      </SidebarSection>

      <SidebarSection title="Image Build">
        <ServiceRegistries service={service} canEdit={canEdit} />
        <BaseImageRegistries service={service} canEdit={canEdit} />
        <CommonEditableField<string>
          name={"Dockerfile"}
          canEdit={canEdit}
          value={service.dockerfilePath}
          ariaLabel="Edit Dockerfile path"
          display={service.dockerfilePath}
          onSave={(value) => saveField({ dockerfilePath: value.trim() })}
          renderEditor={({ value, onChange }) => (
            <TextField
              value={value}
              onChange={(e) => onChange(e.target.value)}
              helperText="Path from the repository root"
              aria-label="Dockerfile path"
              fullWidth
              margin="normal"
              autoFocus
            />
          )}
          span="full"
        />
        <CommonEditableField<string[]>
          name={"Platforms"}
          info="Default platforms of a build; each build can choose its own"
          canEdit={canEdit}
          value={service.buildPlatforms}
          ariaLabel="Edit build platforms"
          isEqual={(a, b) => a.join(",") === b.join(",")}
          display={service.buildPlatforms.map(platformLabel).join(", ")}
          onSave={(value) => {
            if (value.length === 0) {
              const error = new Error("Choose at least one platform");
              notifyError(error);
              return Promise.reject(error);
            }
            return saveField({ buildPlatforms: value });
          }}
          renderEditor={({ value, onChange }) => (
            <PlatformSelector value={value} onChange={onChange} />
          )}
          span="full"
        />
        <div className="col-span-full">
          <Button
            variant="text"
            size="small"
            className="-ml-2"
            endIcon={
              <HeroChevronDownIcon
                fontSize="small"
                className={cn(
                  "transition-transform",
                  showAdvanced && "rotate-180",
                )}
              />
            }
            aria-expanded={showAdvanced}
            onClick={() => setShowAdvanced((open) => !open)}
          >
            Advanced
          </Button>
          <Collapse in={showAdvanced} unmountOnExit>
            <CommonEditableField<string>
              name={"Build Context"}
              canEdit={canEdit}
              value={service.buildContext}
              ariaLabel="Edit build context"
              display={
                service.buildContext === "."
                  ? ". (repository root)"
                  : service.buildContext
              }
              onSave={(value) => saveField({ buildContext: value.trim() })}
              renderEditor={({ value, onChange }) => (
                <TextField
                  value={value}
                  onChange={(e) => onChange(e.target.value)}
                  helperText="Directory from the repository root, . for the root"
                  aria-label="Build context"
                  fullWidth
                  margin="normal"
                  autoFocus
                />
              )}
              span="full"
            />
          </Collapse>
        </div>
      </SidebarSection>

      <SidebarDetailsSection entity={service} />
    </EntitySidebar>
  );
};

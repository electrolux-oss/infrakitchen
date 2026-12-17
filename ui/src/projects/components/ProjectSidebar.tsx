import { useCallback, useMemo, useRef, useState } from "react";

import { UserAvatarList } from "../../common";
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
import { Entity } from "../../common/components/entities/Entity";
import { compareUsersActiveFirst } from "../../common/components/entities/UserAvatarList";
import { CommonField } from "../../common/components/fields/CommonField";
import { PlaceholderText } from "../../common/components/fields/PlaceholderDescription";
import ReferenceInput from "../../common/components/inputs/ReferenceInput";
import { StatusLabel } from "../../common/components/labels";
import { useConfig } from "../../common/context";
import { useEntityProvider } from "../../common/context/EntityContext";
import { useEntityFieldSaver } from "../../common/hooks/useEntityFieldSaver";
import { notifyError } from "../../common/hooks/useNotification";
import { SubscribeNotificationButton } from "../../notifications/components/SubscribeNotificationButton";
import { IkEntity } from "../../types";
import {
  ACTIVE_USERS_FILTER,
  GqlUserOwner,
  USERS_SHORT_QUERY,
} from "../../users/graphql";
import { GqlProject } from "../graphql";
import {
  ProjectUpdateFieldInput,
  UPDATE_PROJECT_MUTATION,
} from "../graphql/mutations";
import { useProjectNotificationDialog } from "../hooks";

type UserOption = GqlUserOwner & { displayName?: string | null };

const getUserLabel = (user: UserOption) => {
  const label = user.displayName || user.identifier;
  return user.deactivated ? `${label} (deactivated)` : label;
};

const sameUserSet = (a: UserOption[] | null, b: UserOption[] | null) => {
  const x = (a || []).map((user) => user.id).sort();
  const y = (b || []).map((user) => user.id).sort();

  return x.length === y.length && x.join("\u0000") === y.join("\u0000");
};

const ownersDisplay = (owners: UserOption[] | null) =>
  owners?.length ? <UserAvatarList users={owners} /> : <PlaceholderText />;

export interface ProjectSidebarProps {
  project: GqlProject;
  onSubscriptionChange?: () => void;
}

/**
 * Right context sidebar for the project detail page: groups the
 * project's description, status, relations and history so the main column can
 * focus on its golden state, resources and settings.
 */
export const ProjectSidebar = ({
  project,
  onSubscriptionChange,
}: ProjectSidebarProps) => {
  const { ikApi } = useConfig();
  const { actions } = useEntityProvider();
  const canEdit = actions.includes("edit");

  const { loading, isSubscribed, handleSubscribe, handleUnsubscribe } =
    useProjectNotificationDialog({
      projectId: String(project.id),
      onSubscriptionChange,
    });

  const [buffer, setBuffer] = useState<Record<string, IkEntity | IkEntity[]>>(
    {},
  );
  const [users, setUsers] = useState<UserOption[]>([]);
  const ownersLoadedRef = useRef(false);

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

  const saveField = useEntityFieldSaver<ProjectUpdateFieldInput>(
    UPDATE_PROJECT_MUTATION,
    project.id,
    "Project",
  );

  const ownerValues = useMemo<UserOption[]>(
    () =>
      (project.owners || [])
        .map((owner) => {
          const loadedUser = users.find((user) => user.id === owner.id);
          return loadedUser || owner;
        })
        .sort(compareUsersActiveFirst),
    [project.owners, users],
  );

  return (
    <EntitySidebar ariaLabel="Project details">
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
            entityName="project"
            showIncludeChildren={false}
          />
        }
      >
        <EditableNameField
          value={project.name}
          canEdit={canEdit}
          onSave={(value) => saveField({ name: value })}
        />
        <EditableDescriptionField
          value={project.description}
          canEdit={canEdit}
          onSave={(value) => saveField({ description: value })}
        />
        <CommonField
          name="Status"
          value={<StatusLabel status={project.status} />}
          span="full"
        />
        <EditableTagsField
          value={project.labels || []}
          canEdit={canEdit}
          onSave={(value) => saveField({ labels: value })}
        />
      </SidebarSection>

      <SidebarSection title="Relations">
        <CommonEditableField<string | null>
          name={"Workspace"}
          canEdit={canEdit}
          value={project.workspace?.id ?? null}
          ariaLabel="Edit workspace"
          display={
            project.workspace ? (
              <Entity
                entity={{ ...project.workspace, entityType: "workspace" }}
              />
            ) : null
          }
          onSave={(value) => saveField({ workspaceId: value })}
          renderEditor={({ value, onChange }) => (
            <ReferenceInput
              ikApi={ikApi}
              buffer={buffer}
              setBuffer={setBuffer}
              entity_name="workspaces"
              showFields={["name", "workspace_provider"]}
              value={value}
              onChange={onChange}
              ariaLabel="Workspace"
              placeholder="Select workspace…"
            />
          )}
          span="full"
        />
        <CommonEditableField<UserOption[]>
          name={"Owners"}
          canEdit={canEdit}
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
              placeholder="Select users…"
              helperText="Optional users allowed to edit this project"
              options={users}
              getOptionLabel={getUserLabel}
            />
          )}
          span="full"
        />
      </SidebarSection>

      <SidebarDetailsSection entity={project} />
    </EntitySidebar>
  );
};

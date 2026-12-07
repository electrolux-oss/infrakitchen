import { LogLiveTail } from "../../common";
import { EntityRefreshButton } from "../../common/components/buttons/EntityRefreshButton";
import { EntityContainer } from "../../common/components/cards/EntityContainer";
import { entityIcons } from "../../common/components/entities/entityIcons";
import { useEntityPageId } from "../../common/components/entity_preview/EntityPreviewContext";
import { EntityProvider } from "../../common/context/EntityContext";
import { WorkspaceActions } from "../components/WorkspaceActions";
import { WorkspaceContent } from "../components/WorkspaceContent";
import { WORKSPACE_DETAIL_FIELDS } from "../graphql";

export const WorkspacePage = () => {
  const workspace_id = useEntityPageId("workspace_id");

  return (
    <EntityProvider
      entity_name="workspace"
      entity_id={workspace_id || ""}
      entityFields={WORKSPACE_DETAIL_FIELDS}
    >
      <EntityContainer
        titleIcon={entityIcons.workspace}
        actions={
          <>
            <WorkspaceActions />
            <EntityRefreshButton />
          </>
        }
      >
        <WorkspaceContent />
        <LogLiveTail />
      </EntityContainer>
    </EntityProvider>
  );
};

WorkspacePage.path = "/workspaces/:workspace_id/:tab?";

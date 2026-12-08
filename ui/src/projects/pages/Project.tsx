import { CreateMenuButton } from "../../common/components/buttons/CreateMenuButton";
import { EntityRefreshButton } from "../../common/components/buttons/EntityRefreshButton";
import { EntityContainer } from "../../common/components/cards/EntityContainer";
import { entityIcons } from "../../common/components/entities/entityIcons";
import { useEntityPageId } from "../../common/components/entity_preview/EntityPreviewContext";
import { useRegisterCreatePrefill } from "../../common/context/CreateDialogContext";
import {
  EntityProvider,
  useEntityProvider,
} from "../../common/context/EntityContext";
import { ProjectContent } from "../components/ProjectContent";
import { projectCreateOptions } from "../createOptions";
import { PROJECT_DETAIL_FIELDS } from "../graphql";

const CreateResourceButton = () => {
  const { entity } = useEntityProvider();

  // A service belongs to a project, so the global Create dialog presets it too.
  useRegisterCreatePrefill(
    entity?.id ? { "services/create": { project_id: entity.id } } : {},
  );

  if (!entity) return null;
  return <CreateMenuButton options={projectCreateOptions(entity)} />;
};

export const ProjectPage = () => {
  const project_id = useEntityPageId("project_id");

  return (
    <EntityProvider
      entity_name="project"
      entity_id={project_id || ""}
      entityFields={PROJECT_DETAIL_FIELDS}
    >
      <EntityContainer
        titleIcon={entityIcons.project}
        actions={
          <>
            <CreateResourceButton />
            <EntityRefreshButton />
          </>
        }
      >
        <ProjectContent />
      </EntityContainer>
    </EntityProvider>
  );
};

ProjectPage.path = "projects/:project_id/:tab?";

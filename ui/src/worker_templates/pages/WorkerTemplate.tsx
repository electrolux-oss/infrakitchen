import { EntityRefreshButton } from "../../common/components/buttons/EntityRefreshButton";
import { EntityContainer } from "../../common/components/cards/EntityContainer";
import { entityIcons } from "../../common/components/entities/entityIcons";
import { useEntityPageId } from "../../common/components/entity_preview/EntityPreviewContext";
import { EntityProvider } from "../../common/context/EntityContext";
import { WorkerTemplateContent } from "../components/WorkerTemplateContent";
import { WorkerTemplateHeaderActions } from "../components/WorkerTemplateHeaderActions";
import { WORKER_TEMPLATE_DETAIL_FIELDS } from "../graphql";

export const WorkerTemplatePage = () => {
  const worker_template_id = useEntityPageId("worker_template_id");

  return (
    <EntityProvider
      entity_name="workerTemplate"
      entity_id={worker_template_id || ""}
      entityFields={WORKER_TEMPLATE_DETAIL_FIELDS}
    >
      <EntityContainer
        titleIcon={entityIcons.worker_template}
        actions={
          <>
            <WorkerTemplateHeaderActions />
            <EntityRefreshButton />
          </>
        }
      >
        <WorkerTemplateContent />
      </EntityContainer>
    </EntityProvider>
  );
};

WorkerTemplatePage.path = "/worker_templates/:worker_template_id/:tab?";

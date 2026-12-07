import { LogLiveTail } from "../../common";
import { CreateMenuButton } from "../../common/components/buttons/CreateMenuButton";
import { EntityRefreshButton } from "../../common/components/buttons/EntityRefreshButton";
import { EntityContainer } from "../../common/components/cards/EntityContainer";
import { entityIcons } from "../../common/components/entities/entityIcons";
import { useEntityPageId } from "../../common/components/entity_preview/EntityPreviewContext";
import {
  EntityProvider,
  useEntityProvider,
} from "../../common/context/EntityContext";
import { getRepoNameFromUrl } from "../../common/utils";
import { TASK_QUEUE_STATUS_SELECTION } from "../../workers/graphql";
import { SourceCodeContent } from "../components/SourceCodeContent";
import { sourceCodeCreateOptions } from "../createOptions";
import { SOURCE_CODE_DETAIL_FIELDS } from "../graphql";

// Queue state is fetched with the entity in the same request
const PAGE_FIELDS = `${SOURCE_CODE_DETAIL_FIELDS}${TASK_QUEUE_STATUS_SELECTION}`;

export const SourceCodePage = () => {
  const source_code_id = useEntityPageId("source_code_id");

  return (
    <EntityProvider
      entity_name="sourceCode"
      entity_id={source_code_id || ""}
      entityFields={PAGE_FIELDS}
    >
      <SourceCodePageContent />
    </EntityProvider>
  );
};

const SourceCodeCreateActions = () => {
  const { entity } = useEntityProvider();
  if (!entity) return null;
  return <CreateMenuButton options={sourceCodeCreateOptions(entity)} />;
};

const SourceCodePageContent = () => {
  const { entity } = useEntityProvider();

  return (
    // Code repositories are headed by the repository name from their URL, as
    // the overview card was.
    <EntityContainer
      titleIcon={entityIcons.source_code}
      title={
        entity?.sourceCodeUrl
          ? getRepoNameFromUrl(entity.sourceCodeUrl)
          : undefined
      }
      actions={
        <>
          <SourceCodeCreateActions />
          <EntityRefreshButton />
        </>
      }
    >
      <SourceCodeContent />
      <LogLiveTail />
    </EntityContainer>
  );
};

SourceCodePage.path = "/source_codes/:source_code_id/:tab?";

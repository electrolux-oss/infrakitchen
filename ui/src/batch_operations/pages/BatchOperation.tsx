import { EntityRefreshButton } from "../../common/components/buttons/EntityRefreshButton";
import { EntityContainer } from "../../common/components/cards/EntityContainer";
import { useEntityPageId } from "../../common/components/entity_preview/EntityPreviewContext";
import { EntityProvider } from "../../common/context/EntityContext";
import { HeroBoltIcon } from "../../icons";
import { BatchOperationContent } from "../components/BatchOperationContent";
import { BATCH_OPERATION_FIELDS } from "../graphql";

export const BatchOperationPage = () => {
  const batch_operation_id = useEntityPageId("batch_operation_id");

  return (
    <EntityProvider
      entity_name="batchOperation"
      entity_id={batch_operation_id || ""}
      entityFields={BATCH_OPERATION_FIELDS}
    >
      <EntityContainer
        titleIcon={<HeroBoltIcon />}
        actions={<EntityRefreshButton />}
      >
        <BatchOperationContent />
      </EntityContainer>
    </EntityProvider>
  );
};

BatchOperationPage.path = "/batch_operations/:batch_operation_id/:tab?";

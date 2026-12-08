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
import { TASK_QUEUE_STATUS_SELECTION } from "../../workers/graphql";
import { StorageContent } from "../components/StorageContent";
import { storageCreateOptions } from "../createOptions";
import { STORAGE_DETAIL_FIELDS } from "../graphql";

// Queue state is fetched with the entity in the same request
const PAGE_FIELDS = `${STORAGE_DETAIL_FIELDS}${TASK_QUEUE_STATUS_SELECTION}`;

const StorageCreateActions = () => {
  const { entity } = useEntityProvider();
  if (!entity) return null;
  return <CreateMenuButton options={storageCreateOptions(entity)} />;
};

export const StoragePage = () => {
  const storage_id = useEntityPageId("storage_id");

  return (
    <EntityProvider
      entity_name="storage"
      entity_id={storage_id || ""}
      entityFields={PAGE_FIELDS}
    >
      <EntityContainer
        titleIcon={entityIcons.storage}
        actions={
          <>
            <StorageCreateActions />
            <EntityRefreshButton />
          </>
        }
      >
        <StorageContent />
        <LogLiveTail />
      </EntityContainer>
    </EntityProvider>
  );
};

StoragePage.path = "/storages/:storage_id/:tab?";

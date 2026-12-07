import { EntityRefreshButton } from "../../common/components/buttons/EntityRefreshButton";
import { EntityContainer } from "../../common/components/cards/EntityContainer";
import { entityIcons } from "../../common/components/entities/entityIcons";
import { useEntityPageId } from "../../common/components/entity_preview/EntityPreviewContext";
import {
  EntityProvider,
  useEntityProvider,
} from "../../common/context/EntityContext";
import { ServiceContent } from "../components/ServiceContent";
import { SERVICE_DETAIL_FIELDS } from "../graphql";

export const ServicePage = () => {
  const service_id = useEntityPageId("service_id");

  return (
    <EntityProvider
      entity_name="service"
      entity_id={service_id || ""}
      entityFields={SERVICE_DETAIL_FIELDS}
    >
      <ServicePageContent />
    </EntityProvider>
  );
};

const ServicePageContent = () => {
  const { entity } = useEntityProvider();

  return (
    <EntityContainer
      titleIcon={entityIcons.service}
      title={entity?.name}
      actions={<EntityRefreshButton />}
    >
      <ServiceContent />
    </EntityContainer>
  );
};

ServicePage.path = "services/:service_id/:tab?";

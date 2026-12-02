import { useNavigate } from "react-router";

import { PermissionWrapper } from "../../common";
import { entityIcons } from "../../common/components/entities/entityIcons";
import { EntityFetchTable } from "../../common/components/entity_table/EntityFetchTable";
import { useConfig } from "../../common/context/ConfigContext";
import PageContainer from "../../common/PageContainer";
import { HeroPlusCircleIcon } from "../../icons";
import { Button } from "../../ui";
import { serviceTableColumns } from "../components/serviceTableConfig";
import { SERVICE_FIELD_MAP } from "../graphql";

export const ServicesPage = () => {
  const { linkPrefix } = useConfig();
  const navigate = useNavigate();

  const actions = (
    <div>
      <PermissionWrapper
        requiredPermission="api:service"
        permissionAction="write"
      >
        <Button
          onClick={() => navigate(`${linkPrefix}services/create`)}
          startIcon={<HeroPlusCircleIcon />}
        >
          Create
        </Button>
      </PermissionWrapper>
    </div>
  );

  return (
    <PageContainer
      title="Services"
      icon={entityIcons.service}
      description="Services describe what runs inside a project and who owns it."
      actions={actions}
    >
      <EntityFetchTable
        title="Services"
        entityName="service"
        columns={serviceTableColumns}
        entityFieldMap={SERVICE_FIELD_MAP}
        defaultSort={{ field: "name", sort: "asc" }}
        syncFiltersToUrl
        viewToggle
        defaultView="grid"
      />
    </PageContainer>
  );
};

ServicesPage.path = "services";

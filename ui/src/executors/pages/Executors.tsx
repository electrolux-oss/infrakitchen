import { useNavigate } from "react-router";

import { PermissionWrapper, useConfig } from "../../common";
import { entityIcons } from "../../common/components/entities/entityIcons";
import { EntityFetchTable } from "../../common/components/entity_table/EntityFetchTable";
import PageContainer from "../../common/PageContainer";
import { HeroPlusCircleIcon } from "../../icons";
import { Button } from "../../ui";
import { executorColumns } from "../components/executorTableConfig";
import { EXECUTOR_FIELD_MAP } from "../graphql/fragments";

export const ExecutorsPage = () => {
  const { linkPrefix } = useConfig();
  const navigate = useNavigate();

  return (
    <PageContainer
      title="Executors"
      icon={entityIcons.executor}
      description="Run infrastructure code from a repository whenever you need to, without a reusable template."
      actions={
        <PermissionWrapper
          requiredPermission="api:executor"
          permissionAction="read"
        >
          <Button
            onClick={() => navigate(`${linkPrefix}executors/create`)}
            startIcon={<HeroPlusCircleIcon />}
          >
            Create
          </Button>
        </PermissionWrapper>
      }
    >
      <EntityFetchTable
        viewToggle
        title="Executors"
        entityName="executor"
        columns={executorColumns}
        entityFieldMap={EXECUTOR_FIELD_MAP}
        syncFiltersToUrl
      />
    </PageContainer>
  );
};

ExecutorsPage.path = "/executors";

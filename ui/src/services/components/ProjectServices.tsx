import { useCallback } from "react";

import { useNavigate } from "react-router";

import { PermissionWrapper } from "../../common";
import { EntityFetchTable } from "../../common/components/entity_table/EntityFetchTable";
import { buildAdvancedApiFilters } from "../../common/components/filter_panel/buildAdvancedApiFilters";
import { useConfig } from "../../common/context/ConfigContext";
import { HeroPlusCircleIcon } from "../../icons";
import { Button } from "../../ui";
import { SERVICE_FIELD_MAP } from "../graphql";

import { serviceTableColumns } from "./serviceTableConfig";

interface ProjectServicesProps {
  projectId: string;
}

// Every row belongs to this project, so its column says nothing here.
const PROJECT_SERVICES_COLUMN_VISIBILITY = { project: false };

export const ProjectServices = ({ projectId }: ProjectServicesProps) => {
  const { linkPrefix } = useConfig();
  const navigate = useNavigate();

  const buildApiFilters = useCallback(
    (filterValues: Record<string, any>) => ({
      ...buildAdvancedApiFilters(filterValues),
      project_id: [projectId],
    }),
    [projectId],
  );

  return (
    <EntityFetchTable
      title="Services"
      entityName="service"
      columns={serviceTableColumns}
      entityFieldMap={SERVICE_FIELD_MAP}
      defaultColumnVisibilityModel={PROJECT_SERVICES_COLUMN_VISIBILITY}
      filterStorageKey="filter_project_services"
      buildApiFilters={buildApiFilters}
      defaultSort={{ field: "name", sort: "asc" }}
      viewToggle
      defaultView="grid"
      toolbarActions={
        <PermissionWrapper
          requiredPermission="api:service"
          permissionAction="write"
        >
          <Button
            onClick={() =>
              navigate(`${linkPrefix}services/create?project_id=${projectId}`)
            }
            startIcon={<HeroPlusCircleIcon />}
          >
            Create Service
          </Button>
        </PermissionWrapper>
      }
    />
  );
};

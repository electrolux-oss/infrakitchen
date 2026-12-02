import { useCallback } from "react";

import { useNavigate } from "react-router";

import { PermissionWrapper, useConfig } from "../../common";
import { entityIcons } from "../../common/components/entities/entityIcons";
import { EntityFetchTable } from "../../common/components/entity_table/EntityFetchTable";
import { buildAdvancedApiFilters } from "../../common/components/filter_panel/buildAdvancedApiFilters";
import PageContainer from "../../common/PageContainer";
import { HeroPlusCircleIcon } from "../../icons";
import { Button } from "../../ui";
import {
  storageColumns,
  storageDefaultColumnVisibilityModel,
} from "../components/storageTableConfig";
import { STORAGE_FIELD_MAP } from "../graphql/fragments";

export const StoragesPage = () => {
  const { linkPrefix } = useConfig();

  const navigate = useNavigate();

  const buildApiFilters = useCallback((filterValues: Record<string, any>) => {
    return buildAdvancedApiFilters(filterValues);
  }, []);

  return (
    <PageContainer
      title="Storage"
      icon={entityIcons.storage}
      description="Backends that hold Terraform or OpenTofu state for your resources and executors."
      actions={
        <PermissionWrapper
          requiredPermission="api:storage"
          permissionAction="write"
        >
          <Button
            onClick={() => navigate(`${linkPrefix}storages/create`)}
            startIcon={<HeroPlusCircleIcon />}
          >
            Create
          </Button>
        </PermissionWrapper>
      }
    >
      <EntityFetchTable
        viewToggle
        title="Storages"
        entityName="storage"
        columns={storageColumns}
        entityFieldMap={STORAGE_FIELD_MAP}
        buildApiFilters={buildApiFilters}
        defaultColumnVisibilityModel={storageDefaultColumnVisibilityModel}
        syncFiltersToUrl
      />
    </PageContainer>
  );
};

StoragesPage.path = "/storages";

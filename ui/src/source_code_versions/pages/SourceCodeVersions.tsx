import { useNavigate } from "react-router";

import { useConfig, PermissionWrapper } from "../../common";
import { EntityFetchTable } from "../../common/components/entity_table/EntityFetchTable";
import PageContainer from "../../common/PageContainer";
import { HeroPlusCircleIcon, HeroTagIcon } from "../../icons";
import { Button } from "../../ui";
import {
  sourceCodeVersionColumns,
  sourceCodeVersionDefaultColumnVisibilityModel,
} from "../components/sourceCodeVersionTableConfig";
import { SCV_FIELD_MAP } from "../graphql/fragments";

export const SourceCodeVersionsPage = () => {
  const { linkPrefix } = useConfig();

  const navigate = useNavigate();

  return (
    <PageContainer
      title="Template Versions"
      icon={<HeroTagIcon />}
      actions={
        <PermissionWrapper
          requiredPermission="api:source_code_version"
          permissionAction="write"
        >
          <Button
            startIcon={<HeroPlusCircleIcon />}
            onClick={() => navigate(`${linkPrefix}source_code_versions/create`)}
          >
            Create
          </Button>
        </PermissionWrapper>
      }
    >
      <EntityFetchTable
        viewToggle
        title="Code Versions"
        entityName="sourceCodeVersion"
        columns={sourceCodeVersionColumns}
        defaultColumnVisibilityModel={
          sourceCodeVersionDefaultColumnVisibilityModel
        }
        entityFieldMap={SCV_FIELD_MAP}
        syncFiltersToUrl
      />
    </PageContainer>
  );
};

SourceCodeVersionsPage.path = "/source_code_versions";

import { useNavigate } from "react-router";

import { PermissionWrapper } from "../../common";
import { entityIcons } from "../../common/components/entities/entityIcons";
import { EntityFetchTable } from "../../common/components/entity_table/EntityFetchTable";
import { useConfig } from "../../common/context/ConfigContext";
import PageContainer from "../../common/PageContainer";
import { HeroPlusCircleIcon } from "../../icons";
import { Button, Link } from "../../ui";
import { projectTableColumns } from "../components/projectTableConfig";
import { PROJECT_FIELD_MAP } from "../graphql";

export const ProjectsPage = () => {
  const { linkPrefix } = useConfig();
  const navigate = useNavigate();

  const actions = (
    <div>
      <PermissionWrapper
        requiredPermission="api:project"
        permissionAction="write"
      >
        <Button
          onClick={() => navigate(`${linkPrefix}projects/create`)}
          startIcon={<HeroPlusCircleIcon />}
        >
          Create
        </Button>
      </PermissionWrapper>
    </div>
  );

  return (
    <PageContainer
      title="Projects"
      icon={entityIcons.project}
      description={
        <>
          <Link
            href="https://opensource.electrolux.one/infrakitchen/concepts/project"
            target="_blank"
            rel="noopener"
            color="inherit"
            className="decoration-current"
          >
            Projects
          </Link>{" "}
          group related resources under shared defaults and access rules.
        </>
      }
      actions={actions}
    >
      <EntityFetchTable
        title="Projects"
        entityName="project"
        columns={projectTableColumns}
        entityFieldMap={PROJECT_FIELD_MAP}
        defaultSort={{ field: "name", sort: "asc" }}
        syncFiltersToUrl
        viewToggle
        defaultView="grid"
      />
    </PageContainer>
  );
};

ProjectsPage.path = "projects";

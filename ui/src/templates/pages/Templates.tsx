import { useNavigate } from "react-router";

import { PermissionWrapper } from "../../common";
import { entityIcons } from "../../common/components/entities/entityIcons";
import { EntityFetchTable } from "../../common/components/entity_table/EntityFetchTable";
import { useConfig } from "../../common/context/ConfigContext";
import PageContainer from "../../common/PageContainer";
import { HeroArrowDownCircleIcon, HeroPlusCircleIcon } from "../../icons";
import { Button, Link } from "../../ui";
import { templateTableColumns } from "../components/templateTableConfig";
import { TEMPLATE_FIELD_MAP } from "../graphql";

export const TemplatesPage = () => {
  const { linkPrefix } = useConfig();
  const navigate = useNavigate();

  const actions = (
    <div>
      <PermissionWrapper
        requiredPermission="api:template"
        permissionAction="write"
      >
        <Button
          onClick={() => navigate(`${linkPrefix}templates/create`)}
          startIcon={<HeroPlusCircleIcon />}
        >
          Create
        </Button>
        <Button
          className="ml-2"
          onClick={() => navigate(`${linkPrefix}templates/import`)}
          startIcon={<HeroArrowDownCircleIcon />}
        >
          Import
        </Button>
      </PermissionWrapper>
    </div>
  );

  return (
    <PageContainer
      title="Templates"
      icon={entityIcons.template}
      description={
        <>
          <Link
            href="https://opensource.electrolux.one/infrakitchen/concepts/template"
            target="_blank"
            rel="noopener"
            color="inherit"
            className="decoration-current"
          >
            Templates
          </Link>{" "}
          are versioned, reusable building blocks that enable consistent
          self-service infrastructure provisioning and management.
        </>
      }
      actions={actions}
    >
      <EntityFetchTable
        title="Templates"
        entityName="template"
        columns={templateTableColumns}
        entityFieldMap={TEMPLATE_FIELD_MAP}
        defaultSort={{ field: "name", sort: "asc" }}
        syncFiltersToUrl
        viewToggle
        defaultView="grid"
      />
    </PageContainer>
  );
};

TemplatesPage.path = "/templates";

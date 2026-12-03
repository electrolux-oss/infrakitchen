import { useState } from "react";

import { useNavigate } from "react-router";

import { PermissionWrapper } from "../../common";
import { entityIcons } from "../../common/components/entities/entityIcons";
import { EntityFetchTable } from "../../common/components/entity_table/EntityFetchTable";
import { useConfig } from "../../common/context/ConfigContext";
import PageContainer from "../../common/PageContainer";
import { HeroPlusCircleIcon } from "../../icons";
import { Button, Link } from "../../ui";
import { IntegrationCreateDialog } from "../components/IntegrationCreateDialog";
import { integrationTableColumns } from "../components/integrationTableConfig";

const IntegrationsPage = () => {
  const { linkPrefix } = useConfig();
  const navigate = useNavigate();
  const [createOpen, setCreateOpen] = useState(false);

  const actions = (
    <PermissionWrapper
      requiredPermission="api:integration"
      permissionAction="write"
    >
      <Button
        startIcon={<HeroPlusCircleIcon />}
        onClick={() => setCreateOpen(true)}
      >
        Create
      </Button>
      {createOpen && (
        <IntegrationCreateDialog
          onClose={() => setCreateOpen(false)}
          onSelect={(provider) => {
            setCreateOpen(false);
            navigate(`${linkPrefix}integrations/${provider.slug}/setup`);
          }}
        />
      )}
    </PermissionWrapper>
  );

  return (
    <PageContainer
      title="Integrations"
      icon={entityIcons.integration}
      description={
        <>
          Manage your{" "}
          <Link
            href="https://opensource.electrolux.one/infrakitchen/integrations/overview/"
            target="_blank"
            rel="noopener"
            color="inherit"
            className="decoration-current"
          >
            integrations
          </Link>
          .{" "}
          <span style={{ fontStyle: "italic", fontSize: "0.9em" }}>
            Need another one?{" "}
            <Link
              href="https://github.com/electrolux-oss/infrakitchen/issues"
              target="_blank"
              rel="noopener"
              color="inherit"
              className="decoration-current"
            >
              Let us know
            </Link>
            !
          </span>
        </>
      }
      actions={actions}
    >
      <EntityFetchTable
        title="Integrations"
        entityName="integration"
        columns={integrationTableColumns}
        defaultSort={{ field: "name", sort: "asc" }}
        syncFiltersToUrl
        viewToggle
        defaultView="grid"
      />
    </PageContainer>
  );
};

IntegrationsPage.path = "/integrations";

export { IntegrationsPage };

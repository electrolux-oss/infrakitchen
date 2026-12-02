import { ReactNode, useState } from "react";

import { useNavigate } from "react-router";

import { PermissionWrapper } from "../../common";
import { entityIcons } from "../../common/components/entities/entityIcons";
import { EntityFetchTable } from "../../common/components/entity_table/EntityFetchTable";
import { useConfig } from "../../common/context/ConfigContext";
import PageContainer from "../../common/PageContainer";
import {
  HeroArchiveBoxIcon,
  HeroBellIcon,
  HeroCloudIcon,
  HeroCodeBracketSquareIcon,
} from "../../icons";
import {
  Button,
  ListItemIcon,
  ListItemText,
  Menu,
  MenuItem,
  Link,
} from "../../ui";
import { integrationTableColumns } from "../components/integrationTableConfig";
import { integrationTypeOptions, pickableProviders } from "../constants";
import { IntegrationType } from "../types";

const CONNECT_ICONS: Record<IntegrationType, ReactNode> = {
  [IntegrationType.GIT]: <HeroCodeBracketSquareIcon />,
  [IntegrationType.CLOUD]: <HeroCloudIcon />,
  [IntegrationType.NOTIFICATION]: <HeroBellIcon />,
  [IntegrationType.CONTAINER_REGISTRY]: <HeroArchiveBoxIcon />,
};

const IntegrationsPage = () => {
  const { linkPrefix } = useConfig();
  const navigate = useNavigate();
  const [connectMenu, setConnectMenu] = useState<{
    anchor: HTMLElement;
    type: IntegrationType;
  } | null>(null);

  const actions = (
    <PermissionWrapper
      requiredPermission="api:integration"
      permissionAction="write"
    >
      <div className="flex gap-2">
        {integrationTypeOptions.map(({ label, value }) => (
          <Button
            key={value}
            startIcon={CONNECT_ICONS[value]}
            onClick={(e) =>
              setConnectMenu({ anchor: e.currentTarget, type: value })
            }
          >
            Connect {label}
          </Button>
        ))}
      </div>
      <Menu
        anchorEl={connectMenu?.anchor}
        open={Boolean(connectMenu)}
        onClose={() => setConnectMenu(null)}
        anchorOrigin={{ vertical: "bottom", horizontal: "left" }}
        transformOrigin={{ vertical: "top", horizontal: "left" }}
      >
        {pickableProviders
          .filter((provider) => provider.type === connectMenu?.type)
          .map((provider) => (
            <MenuItem
              key={provider.slug}
              onClick={() => {
                setConnectMenu(null);
                navigate(`${linkPrefix}integrations/${provider.slug}/setup`);
              }}
            >
              <ListItemIcon className="text-fg">
                <provider.icon width="20" height="20" />
              </ListItemIcon>
              <ListItemText>{provider.name}</ListItemText>
            </MenuItem>
          ))}
      </Menu>
    </PermissionWrapper>
  );

  return (
    <PageContainer
      title="Integrations"
      icon={entityIcons.integration}
      description={
        <>
          Manage your Git and Cloud{" "}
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

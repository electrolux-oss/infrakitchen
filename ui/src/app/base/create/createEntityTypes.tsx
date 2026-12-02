import { ReactNode, useMemo } from "react";

import { entityIcons } from "../../../common/components/entities/entityIcons";
import { useConfig } from "../../../common/context/ConfigContext";
import { usePermissionProvider } from "../../../common/context/PermissionContext";
import {
  getCreateRoute,
  isRouteAccessible,
  LazyRouteDefinition,
} from "../../../filterRoutes";
import { HeroShieldCheckIcon } from "../../../icons";

export interface CreateEntityType {
  key: string;
  label: string;
  /** Defaults to the entity's icon in `entityIcons`. */
  icon?: ReactNode;
  /** Create page path without the leading slash; also the prefill key. */
  path: string;
  /** Listed under "Administration". */
  admin?: boolean;
  /** Needs an integration provider picked before the form can show. */
  needsProvider?: boolean;
}

export interface AllowedCreateEntityType extends CreateEntityType {
  icon: ReactNode;
  Component: NonNullable<LazyRouteDefinition["Component"]>;
}

/**
 * Entities the global Create dialog offers, in menu order. The page
 * component, permission and feature flag come from the route at `path`.
 */
export const CREATE_ENTITY_TYPES: CreateEntityType[] = [
  {
    key: "resource",
    label: "Resource",
    path: "resources/create",
  },
  {
    key: "template",
    label: "Template",
    path: "templates/create",
  },
  {
    key: "source_code_version",
    label: "Template Version",
    path: "source_code_versions/create",
  },
  {
    key: "source_code",
    label: "Code Repository",
    path: "source_codes/create",
  },
  {
    key: "integration",
    label: "Integration",
    path: "integrations/:provider/setup",
    needsProvider: true,
  },
  {
    key: "storage",
    label: "Storage",
    path: "storages/create",
  },
  {
    key: "secret",
    label: "Secret",
    path: "secrets/create",
  },
  {
    key: "workspace",
    label: "Workspace",
    path: "workspaces/create",
  },
  {
    key: "executor",
    label: "Executor",
    path: "executors/create",
  },
  {
    key: "project",
    label: "Project",
    path: "projects/create",
  },
  {
    key: "service",
    label: "Service",
    path: "services/create",
  },
  {
    key: "blueprint",
    label: "Blueprint",
    path: "blueprints/create",
  },
  {
    key: "batch_operation",
    label: "Batch Operation",
    path: "batch_operations/create",
  },
  {
    key: "user",
    label: "Service Account User",
    path: "users/create",
    admin: true,
  },
  {
    key: "role",
    label: "Role",
    icon: <HeroShieldCheckIcon />,
    path: "roles/create",
    admin: true,
  },
  {
    key: "auth_provider",
    label: "Auth Provider",
    path: "auth_providers/create",
    admin: true,
  },
  {
    key: "worker_template",
    label: "Worker Template",
    path: "worker_templates/create",
    admin: true,
  },
];

/** Entity types the user may create, with their create page component. */
export function useAllowedCreateEntityTypes(): AllowedCreateEntityType[] {
  const { checkActionPermission } = usePermissionProvider();
  const { globalConfig } = useConfig();

  return useMemo(
    () =>
      CREATE_ENTITY_TYPES.flatMap((type) => {
        // Offered exactly when the router would let the user open the page.
        const route = getCreateRoute(type.path);
        if (
          !route?.Component ||
          !isRouteAccessible(route, checkActionPermission, globalConfig)
        ) {
          return [];
        }
        return [
          {
            ...type,
            icon: type.icon ?? entityIcons[type.key],
            Component: route.Component,
          },
        ];
      }),
    [checkActionPermission, globalConfig],
  );
}

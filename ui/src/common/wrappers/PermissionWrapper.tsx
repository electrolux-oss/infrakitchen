import { ReactNode } from "react";

import { usePermissionProvider } from "../context";
import { useEntityProvider } from "../context/EntityContext";

type PermissionAction = "read" | "write" | "admin";

interface PermissionWrapperProps {
  children: ReactNode;
  requiredPermission?: string;
  permissionAction?: PermissionAction;
  /** The user's policies on one entity; any of them granting the action also allows it. */
  entityPermissions?: string[];
}

/** Whether the current user may perform `action` on `resource`. */
export const useHasPermission = (
  resource: string,
  action: PermissionAction,
): boolean => {
  const { permissions } = usePermissionProvider();
  if (permissions["*"] === "admin") return true;

  const userPermission = permissions[resource];
  if (!userPermission) return false;

  switch (action) {
    case "read":
      return true;
    case "write":
      return userPermission === "write" || userPermission === "admin";
    case "admin":
      return userPermission === "admin";
    default:
      return false;
  }
};

export const PermissionWrapper = (props: PermissionWrapperProps) => {
  const { children, requiredPermission, permissionAction, entityPermissions } =
    props;
  const allowedByApi = useHasPermission(
    requiredPermission ?? "",
    permissionAction ?? "read",
  );
  const allowedByEntity =
    !!permissionAction && !!entityPermissions?.includes(permissionAction);
  if (
    requiredPermission &&
    permissionAction &&
    !allowedByApi &&
    !allowedByEntity
  ) {
    return null;
  }
  return <>{children}</>;
};

/**
 * PermissionWrapper for content inside an EntityProvider: the API policy or the
 * user's policy on the current entity grants access.
 */
export const EntityPermissionWrapper = (
  props: Omit<PermissionWrapperProps, "entityPermissions">,
) => {
  const { userEntityPermissions } = useEntityProvider();
  return (
    <PermissionWrapper {...props} entityPermissions={userEntityPermissions} />
  );
};

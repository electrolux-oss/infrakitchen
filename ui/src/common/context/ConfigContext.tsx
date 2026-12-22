import {
  createContext,
  useState,
  ReactNode,
  useCallback,
  useMemo,
  use,
} from "react";

import { InfraKitchenApi } from "../../api/InfraKitchenApi";
import { GqlUserShort, USER_SHORT_FIELDS } from "../../users/graphql";
import { useEffectOnce } from "../hooks/useEffectOnce";
import { notifyError } from "../hooks/useNotification";

// every platform name starts with it: admins may only add a suffix
export const PRODUCT_NAME = "InfraKitchen";

export interface Announcement {
  id: string;
  message: string;
  color: string;
  enabled: boolean;
  updatedAt: string;
}

export interface ServerInfo {
  version: string;
  versionUrl: string;
  repository: string;
  repositoryUrl: string;
  sourceCommit: string;
  sourceCommitShort: string;
  sourceUrl: string;
  python: string;
  hostMetadata: Record<string, string>;
}

interface ConfigContextType {
  linkPrefix: string;
  ikApi: InfraKitchenApi;
  webSocketEnabled?: boolean;
  entities?: string[];
  bootstrapPermissions?: Record<string, string>;
  bootstrapLoading?: boolean;
  bootstrapError?: string | null;
  serverInfo?: ServerInfo | null;
  serverInfoLoading?: boolean;
  serverInfoError?: string | null;
  refreshGlobalConfig?: () => Promise<void>;
  // the saved platform name, or the unsaved one an admin is typing in Settings
  platformName?: string;
  setPlatformNamePreview?: (preview: string | null) => void;
  // the enabled announcements, shown on every page
  announcements?: Announcement[];
  // replace the shown announcements, e.g. after an admin changed them; disabled ones are dropped
  setAnnouncements?: (announcements: Announcement[]) => void;
}

interface GlobalConfigType {
  [key: string]: any;
}

export const ConfigContext = createContext<
  (ConfigContextType & GlobalConfigType) | undefined
>(undefined);

export const ConfigProvider = ({
  children,
  initialLinkPrefix = "/",
  initialIkApi,
  webSocketEnabled = true,
}: {
  children: ReactNode;
  initialLinkPrefix?: string;
  initialIkApi: InfraKitchenApi;
  webSocketEnabled?: boolean;
}) => {
  const [config, setConfig] = useState<ConfigContextType & GlobalConfigType>({
    linkPrefix: initialLinkPrefix,
    ikApi: initialIkApi,
    webSocketEnabled,
    globalConfig: {},
    bootstrapPermissions: {},
    bootstrapLoading: true,
    bootstrapError: null,
    serverInfo: null,
    serverInfoLoading: true,
    serverInfoError: null,
  });

  const [platformNamePreview, setPlatformNamePreview] = useState<string | null>(
    null,
  );

  const getBootstrapConfig = useCallback(async (): Promise<void> => {
    try {
      const response = await initialIkApi.graphqlRequest<{
        globalConfig: GlobalConfigType;
        entities: string[];
        userApiPolicies: Record<string, string>;
        currentUser: GqlUserShort | null;
        serverInfo: ServerInfo;
      }>(
        `{
          globalConfig {
            approvalFlow
            demoMode
            platformName
            announcements {
              id
              message
              color
              enabled
              updatedAt
            }
            websocket
            services
            finops
            aiAssist
            observedGraph
            cloudProviderRegistry
            gitProviderRegistry
            notificationProviderRegistry
            containerRegistryProviderRegistry
            storageProviderRegistry
            secretProviderRegistry
          }
          entities
          userApiPolicies
          currentUser {
            ${USER_SHORT_FIELDS}
          }
          serverInfo {
            version
            versionUrl
            repository
            repositoryUrl
            sourceCommit
            sourceCommitShort
            sourceUrl
            python
            hostMetadata
          }
        }`,
      );

      const gql = response.globalConfig;
      const mappedGlobalConfig = {
        approval_flow: gql.approvalFlow,
        demo_mode: gql.demoMode,
        platform_name: gql.platformName,
        announcements: gql.announcements,
        websocket: gql.websocket,
        services: gql.services,
        finops: gql.finops,
        ai_assist: gql.aiAssist,
        observed_graph: gql.observedGraph,
        cloud_provider_registry: gql.cloudProviderRegistry,
        git_provider_registry: gql.gitProviderRegistry,
        container_registry_provider_registry:
          gql.containerRegistryProviderRegistry,
        storage_provider_registry: gql.storageProviderRegistry,
        secret_provider_registry: gql.secretProviderRegistry,
        entities: response.entities,
      };

      setConfig((prevConfig) => ({
        ...prevConfig,
        entities: response.entities,
        globalConfig: mappedGlobalConfig,
        bootstrapPermissions: response.userApiPolicies || {},
        bootstrapLoading: false,
        bootstrapError: null,
        currentUser: response.currentUser,
        serverInfo: response.serverInfo,
        serverInfoLoading: false,
        serverInfoError: null,
      }));
    } catch (error: any) {
      notifyError(error);
      setConfig((prevConfig) => ({
        ...prevConfig,
        bootstrapLoading: false,
        bootstrapError: error?.message || "Failed to load bootstrap config",
        serverInfoLoading: false,
        serverInfoError: error?.message || "Failed to load server info",
      }));
    }
  }, [initialIkApi]);

  useEffectOnce(() => {
    getBootstrapConfig();
  });

  const setAnnouncements = useCallback((announcements: Announcement[]) => {
    setConfig((prevConfig) => ({
      ...prevConfig,
      globalConfig: {
        ...prevConfig.globalConfig,
        announcements: announcements.filter(
          (announcement) => announcement.enabled,
        ),
      },
    }));
  }, []);

  const value = useMemo(
    () => ({
      ...config,
      refreshGlobalConfig: getBootstrapConfig,
      platformName:
        platformNamePreview ||
        config.globalConfig?.platform_name ||
        PRODUCT_NAME,
      setPlatformNamePreview,
      announcements: (config.globalConfig?.announcements ??
        []) as Announcement[],
      setAnnouncements,
    }),
    [config, getBootstrapConfig, platformNamePreview, setAnnouncements],
  );

  return <ConfigContext value={value}>{children}</ConfigContext>;
};

export const useConfig = () => {
  const context = use(ConfigContext);
  if (!context) {
    throw new Error("useConfig must be used within a ConfigProvider");
  }
  return context;
};

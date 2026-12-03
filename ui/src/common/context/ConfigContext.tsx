import {
  createContext,
  useContext,
  useState,
  ReactNode,
  useCallback,
  useMemo,
} from "react";

import { InfraKitchenApi } from "../../api/InfraKitchenApi";
import { GqlUserShort, USER_SHORT_FIELDS } from "../../users/graphql";
import { useEffectOnce } from "../hooks/useEffectOnce";
import { notifyError } from "../hooks/useNotification";

export interface GeneralSettingsPreview {
  name: string;
  announcement: string;
  announcementColor: string;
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
  // the saved instance name and announcement, or the unsaved ones an admin is typing in Settings
  instanceName?: string;
  announcement?: string;
  announcementColor?: string;
  // an admin is previewing unsaved general settings
  generalSettingsPreviewing?: boolean;
  setGeneralSettingsPreview?: (preview: GeneralSettingsPreview | null) => void;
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

  const [generalSettingsPreview, setGeneralSettingsPreview] =
    useState<GeneralSettingsPreview | null>(null);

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
            instanceName
            announcement
            announcementColor
            websocket
            services
            aiChat
            cloudProviderRegistry
            gitProviderRegistry
            notificationProviderRegistry
            containerRegistryProviderRegistry
            storageProviderRegistry
            secretProviderRegistry
            aiProviderRegistry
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
        instance_name: gql.instanceName,
        announcement: gql.announcement,
        announcement_color: gql.announcementColor,
        websocket: gql.websocket,
        services: gql.services,
        ai_chat: gql.aiChat,
        cloud_provider_registry: gql.cloudProviderRegistry,
        git_provider_registry: gql.gitProviderRegistry,
        container_registry_provider_registry:
          gql.containerRegistryProviderRegistry,
        storage_provider_registry: gql.storageProviderRegistry,
        secret_provider_registry: gql.secretProviderRegistry,
        ai_provider_registry: gql.aiProviderRegistry,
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

  const value = useMemo(
    () => ({
      ...config,
      refreshGlobalConfig: getBootstrapConfig,
      instanceName:
        generalSettingsPreview?.name ??
        config.globalConfig?.instance_name ??
        "",
      announcement:
        generalSettingsPreview?.announcement ??
        config.globalConfig?.announcement ??
        "",
      announcementColor:
        generalSettingsPreview?.announcementColor ??
        config.globalConfig?.announcement_color ??
        "blue",
      generalSettingsPreviewing: generalSettingsPreview !== null,
      setGeneralSettingsPreview,
    }),
    [config, getBootstrapConfig, generalSettingsPreview],
  );

  return (
    <ConfigContext.Provider value={value}>{children}</ConfigContext.Provider>
  );
};

export const useConfig = () => {
  const context = useContext(ConfigContext);
  if (!context) {
    throw new Error("useConfig must be used within a ConfigProvider");
  }
  return context;
};

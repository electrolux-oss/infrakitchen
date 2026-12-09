import { AI_ASSIST_SETTINGS_FIELDS } from "./queries";

export const UPDATE_FEATURE_FLAG_MUTATION = `
  mutation UpdateFeatureFlag($input: FeatureFlagUpdateInput!) {
    updateFeatureFlag(input: $input) {
      name
      configName
      enabled
      updatedBy
    }
  }
`;

export const RELOAD_FEATURE_FLAGS_MUTATION = `
  mutation ReloadFeatureFlags {
    reloadFeatureFlags {
      status
    }
  }
`;

export const RELOAD_PERMISSIONS_MUTATION = `
  mutation ReloadPermissions {
    reloadPermissions {
      status
    }
  }
`;

export const CREATE_SCHEDULER_MUTATION = `
  mutation CreateScheduler($input: SchedulerJobCreateInput!) {
    createScheduler(input: $input) {
      id
      type
      script
      cron
      createdAt
    }
  }
`;

export const UPDATE_SCHEDULER_MUTATION = `
  mutation UpdateScheduler($id: UUID!, $input: SchedulerJobUpdateInput!) {
    updateScheduler(id: $id, input: $input) {
      id
      type
      script
      cron
      createdAt
    }
  }
`;

export const DELETE_SCHEDULER_MUTATION = `
  mutation DeleteScheduler($id: UUID!) {
    deleteScheduler(id: $id)
  }
`;

export const UPDATE_DRIFT_SETTINGS_MUTATION = `
  mutation UpdateDriftSettings($input: DriftSettingsInput!) {
    updateDriftSettings(input: $input) {
      enabled
      intervalHours
    }
  }
`;

export const UPDATE_GENERAL_SETTINGS_MUTATION = `
  mutation UpdateGeneralSettings($input: GeneralSettingsInput!) {
    updateGeneralSettings(input: $input) {
      platformNameSuffix
    }
  }
`;

const ANNOUNCEMENT_FIELDS = `
  id
  message
  color
  enabled
  updatedAt
`;

export const CREATE_ANNOUNCEMENT_MUTATION = `
  mutation CreateAnnouncement($input: AnnouncementInput!) {
    createAnnouncement(input: $input) {
      ${ANNOUNCEMENT_FIELDS}
    }
  }
`;

export const UPDATE_ANNOUNCEMENT_MUTATION = `
  mutation UpdateAnnouncement($id: UUID!, $input: AnnouncementInput!) {
    updateAnnouncement(id: $id, input: $input) {
      ${ANNOUNCEMENT_FIELDS}
    }
  }
`;

export const DELETE_ANNOUNCEMENT_MUTATION = `
  mutation DeleteAnnouncement($id: UUID!) {
    deleteAnnouncement(id: $id)
  }
`;

export const UPDATE_MCP_SETTINGS_MUTATION = `
  mutation UpdateMcpSettings($changes: [McpOptionChangeInput!]!) {
    updateMcpSettings(changes: $changes) {
      key
      group
      label
      kind
      destructive
      enabled
    }
  }
`;

export const UPDATE_AI_ASSIST_SETTINGS_MUTATION = `
  mutation UpdateAiAssistSettings($input: AiAssistSettingsInput!) {
    updateAiAssistSettings(input: $input) {
      ${AI_ASSIST_SETTINGS_FIELDS}
    }
  }
`;

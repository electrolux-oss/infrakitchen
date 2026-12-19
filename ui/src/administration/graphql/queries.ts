export const FEATURE_FLAGS_QUERY = `
  query FeatureFlags {
    featureFlags {
      name
      configName
      enabled
      updatedBy
    }
  }
`;

export const SCHEDULERS_QUERY = `
  query Schedulers {
    schedulers {
      id
      type
      script
      cron
      createdAt
    }
  }
`;

export const GENERAL_SETTINGS_QUERY = `
  query GeneralSettings {
    generalSettings {
      platformNameSuffix
    }
  }
`;

export const ANNOUNCEMENTS_QUERY = `
  query Announcements {
    announcements {
      id
      message
      color
      enabled
      updatedAt
    }
  }
`;

export const DRIFT_SETTINGS_QUERY = `
  query DriftSettings {
    driftSettings {
      enabled
      intervalHours
    }
  }
`;

export const MCP_SETTINGS_QUERY = `
  query McpSettings {
    mcpSettings {
      key
      group
      label
      kind
      destructive
      enabled
    }
  }
`;

export const AI_ASSIST_SETTINGS_FIELDS = `
  instructions
  instructionsCustomized
  defaultInstructions
  maxToolIterations
  turnTimeoutSeconds
  toolTimeoutSeconds
  maxToolResultChars
  maxTokens
  maxParallelToolCalls
  maxActiveTurnsPerUser
  maxInputChars
  turnLeaseSeconds
  heartbeatSeconds
  streamFlushMs
  maxJsonRetries
`;

export const AI_ASSIST_SETTINGS_QUERY = `
  query AiAssistSettings {
    aiAssistSettings {
      ${AI_ASSIST_SETTINGS_FIELDS}
    }
  }
`;

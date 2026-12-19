import React from "react";

import { IconProps } from "../icons/Icons";
import type { LabelTone } from "../ui";

export interface IntegrationCreate {
  id: string;
  name: string;
  description: string;
  integrationType: string;
  integrationProvider: string;
  labels: string[];
  configuration: object;
}

export interface IntegrationWithStorageCreate extends IntegrationCreate {
  createStorage: boolean;
}

export enum IntegrationType {
  GIT = "git",
  CLOUD = "cloud",
  NOTIFICATION = "notification",
  CONTAINER_REGISTRY = "container_registry",
  AI = "ai",
}

export enum ConnectionType {
  SSH = "ssh",
  TOKEN = "token",
  APP = "app",
}

/**
 * Maps an integration type to the chip color used on integration cards and
 * overviews, so every type chip renders the same hue everywhere. Cloud is
 * info (blue), notification is warning (orange), container registry is
 * success (green), AI is primary, and everything else (git) falls back to
 * secondary.
 */
export const integrationTypeChipColor = (integrationType: string): LabelTone =>
  integrationType === IntegrationType.CLOUD
    ? "info"
    : integrationType === IntegrationType.NOTIFICATION
      ? "warning"
      : integrationType === IntegrationType.CONTAINER_REGISTRY
        ? "success"
        : integrationType === IntegrationType.AI
          ? "primary"
          : "secondary";

export interface Provider {
  type: IntegrationType;
  connectionType?: ConnectionType;
  name: string;
  icon: React.FC<IconProps>;
  slug: string;
  /**
   * Step-by-step setup instructions. Rendered as React nodes so inline code
   * segments can use the shared InlineCode component instead of raw HTML
   * strings; plain-text steps are plain strings.
   */
  instructions: React.ReactNode[];
  tokenLink: string;
  /** Text of the button that opens `tokenLink`; defaults to "Open {name} Settings". */
  tokenLinkLabel?: string;
}

/** A model an AI integration's credentials can use. */
export interface AiModelOption {
  id: string;
  displayName: string | null;
}

export interface IntegrationValidationResult {
  isValid: boolean;
  message: string | null;
}

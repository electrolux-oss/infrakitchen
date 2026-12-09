import React, { useEffect } from "react";

import { useNavigate, useParams } from "react-router";

import { useConfig } from "../../common";
import PageContainer from "../../common/PageContainer";
import { HeroCog6ToothIcon } from "../../icons";
import { Tab, Tabs } from "../../ui";
import {
  AiAssistSettingsSection,
  AnnouncementsSection,
  DriftSettingsSection,
  FeatureFlagSection,
  GeneralSettingsSection,
  McpSettingsSection,
  PermissionsSection,
  SchedulerJobsSection,
} from "../components";

const ADMIN_TABS = [
  { path: "general", label: "General" },
  { path: "permissions", label: "Permissions" },
  { path: "feature-flags", label: "Feature Flags" },
  { path: "scheduler", label: "Scheduler" },
  { path: "drift", label: "Drift Detection" },
  { path: "mcp", label: "MCP" },
  { path: "ai-assist", label: "AI Assist" },
] as const;

type AdminTab = (typeof ADMIN_TABS)[number]["path"];

const DEFAULT_TAB: AdminTab = "general";

const isAdminTab = (value: string | undefined): value is AdminTab =>
  ADMIN_TABS.some((tab) => tab.path === value);

export const AdminPage = () => {
  const { tab } = useParams();
  const navigate = useNavigate();
  const { linkPrefix } = useConfig();

  const activeTab: AdminTab = isAdminTab(tab) ? tab : DEFAULT_TAB;

  useEffect(() => {
    if (!isAdminTab(tab)) {
      navigate(`${linkPrefix}admin/${DEFAULT_TAB}`, { replace: true });
    }
  }, [tab, navigate, linkPrefix]);

  const handleTabChange = (
    _event: React.SyntheticEvent,
    newValue: AdminTab,
  ) => {
    navigate(`${linkPrefix}admin/${newValue}`);
  };

  return (
    <PageContainer
      title="Settings"
      icon={<HeroCog6ToothIcon />}
      description="Manage the platform name, announcements, permissions, feature flags, scheduled jobs, drift detection, what AI agents may do through MCP and AI assist, and AI assist's instructions and limits."
    >
      <div className="w-full">
        <div className="mt-4">
          <Tabs
            className="mb-3 border-b border-divider"
            value={activeTab}
            onChange={handleTabChange}
            aria-label="Settings tabs"
          >
            {ADMIN_TABS.map((item) => (
              <Tab key={item.path} value={item.path} label={item.label} />
            ))}
          </Tabs>
        </div>

        <div role="tabpanel" hidden={activeTab !== "general"}>
          <GeneralSettingsSection />
          <AnnouncementsSection />
        </div>
        <div role="tabpanel" hidden={activeTab !== "permissions"}>
          <PermissionsSection />
        </div>
        <div role="tabpanel" hidden={activeTab !== "feature-flags"}>
          <FeatureFlagSection />
        </div>
        <div role="tabpanel" hidden={activeTab !== "scheduler"}>
          <SchedulerJobsSection />
        </div>
        <div role="tabpanel" hidden={activeTab !== "drift"}>
          <DriftSettingsSection />
        </div>
        <div role="tabpanel" hidden={activeTab !== "mcp"}>
          <McpSettingsSection />
        </div>
        <div role="tabpanel" hidden={activeTab !== "ai-assist"}>
          <AiAssistSettingsSection />
        </div>
      </div>
    </PageContainer>
  );
};

AdminPage.path = "/admin/:tab?";

import { useState } from "react";

import { Outlet } from "react-router";

import { Toaster } from "sonner";

import { breakpointUp, useColorScheme, useMediaQuery } from "../../ui";
import {
  EntityPreviewHost,
  EntityPreviewHostContext,
  PublishEntityPreviewHostContext,
} from "../components/entity_preview/EntityPreviewSlot";

// Errors stay until closed, so they get their own bottom-right stack instead
// of covering the page top. The header position vars come from
// DashboardLayout; pages without it fall back to sonner's 24px.
// Wide screens: in the header's empty middle, compact to fit its 48px.
const IN_HEADER = { top: "calc(var(--ik-header-top, 16px) + 8px)" };
const IN_HEADER_STYLE = { fontSize: "0.875rem", padding: "5px 12px" };
const BELOW_HEADER = { top: "calc(var(--ik-header-bottom, 12px) + 12px)" };
const BELOW_HEADER_STYLE = { fontSize: "0.95rem", padding: "16px" };

export const RouterSnackbarWrapper = () => {
  const { resolvedMode } = useColorScheme();
  const inHeader = useMediaQuery(breakpointUp.lg);
  // Lets entity links in toasts open the dashboard's preview panel.
  const [previewHost, setPreviewHost] = useState<EntityPreviewHost | null>(
    null,
  );
  return (
    <PublishEntityPreviewHostContext value={setPreviewHost}>
      <EntityPreviewHostContext value={previewHost}>
        <Toaster
          id="global"
          position={inHeader ? "top-center" : "top-right"}
          offset={inHeader ? IN_HEADER : BELOW_HEADER}
          mobileOffset={BELOW_HEADER}
          richColors
          closeButton
          theme={resolvedMode}
          visibleToasts={5}
          // No swipe, so text can be copied.
          swipeDirections={[]}
          style={{ ["--width" as any]: inHeader ? "420px" : "520px" }}
          toastOptions={{
            style: inHeader ? IN_HEADER_STYLE : BELOW_HEADER_STYLE,
          }}
        />
        <Toaster
          id="errors"
          position="bottom-right"
          richColors
          closeButton
          theme={resolvedMode}
          visibleToasts={3}
          style={{ ["--width" as any]: "480px" }}
        />
      </EntityPreviewHostContext>
      <Outlet />
    </PublishEntityPreviewHostContext>
  );
};

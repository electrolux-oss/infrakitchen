import * as React from "react";

import { Outlet } from "react-router";

import { getAnnouncementColor } from "../../../common/announcementColors";
import { EntityPreviewHostProvider } from "../../../common/components/entity_preview/EntityPreviewHostProvider";
import { EntityPreviewPage } from "../../../common/components/entity_preview/EntityPreviewSlot";
import { CreatePrefillRegistryProvider } from "../../../common/context/CreateDialogContext";
import { getDetailRoute, isRouteAccessible } from "../../../filterRoutes";

import DashboardHeader from "./DashboardHeader";
import DashboardSidebar from "./DashboardSidebar";

import {
  breakpointUp,
  Alert,
  GradientCircularProgress,
  HeroMegaphoneIcon,
  HeroXMarkIcon,
  IconButton,
  InfrakitchenLogo,
  useLocalStorage,
  useConfig,
  useMediaQuery,
  usePermissionProvider,
} from "@/index";

export default function DashboardLayout() {
  const { loading, checkActionPermission } = usePermissionProvider();
  const { platformName, announcements = [], globalConfig } = useConfig();
  const { get, setKey } = useLocalStorage<Record<string, boolean>>();
  const announcementStorage =
    useLocalStorage<Record<string, Record<string, string>>>();
  // announcement id -> its updatedAt when closed: it comes back once an admin edits it
  const [dismissedAnnouncements, setDismissedAnnouncements] = React.useState<
    Record<string, string>
  >(() => announcementStorage.get("dismissed_announcements") ?? {});
  const visibleAnnouncements = announcements.filter(
    (announcement) =>
      dismissedAnnouncements[announcement.id] !== announcement.updatedAt,
  );
  const handleDismissAnnouncement = (id: string, updatedAt: string) => {
    // only the current announcements are kept, so deleted ones do not pile up
    const dismissed = Object.fromEntries(
      announcements
        .filter((announcement) => announcement.id in dismissedAnnouncements)
        .map((announcement) => [
          announcement.id,
          dismissedAnnouncements[announcement.id],
        ]),
    );
    dismissed[id] = updatedAt;
    setDismissedAnnouncements(dismissed);
    announcementStorage.setKey("dismissed_announcements", dismissed);
  };

  const desktopNavigationStorageKey = "dashboard_desktop_navigation_expanded";

  const [isDesktopNavigationExpanded, setIsDesktopNavigationExpanded] =
    React.useState(() => get(desktopNavigationStorageKey) ?? true);
  const [isMobileNavigationExpanded, setIsMobileNavigationExpanded] =
    React.useState(false);

  const isOverMdViewport = useMediaQuery(breakpointUp.md);

  const isNavigationExpanded = isOverMdViewport
    ? isDesktopNavigationExpanded
    : isMobileNavigationExpanded;

  const setIsNavigationExpanded = React.useCallback(
    (newExpanded: boolean) => {
      if (isOverMdViewport) {
        setIsDesktopNavigationExpanded(newExpanded);
      } else {
        setIsMobileNavigationExpanded(newExpanded);
      }
    },
    [
      isOverMdViewport,
      setIsDesktopNavigationExpanded,
      setIsMobileNavigationExpanded,
    ],
  );

  const handleToggleHeaderMenu = React.useCallback(
    (isExpanded: boolean) => {
      setIsNavigationExpanded(isExpanded);
    },
    [setIsNavigationExpanded],
  );

  React.useEffect(() => {
    setKey(desktopNavigationStorageKey, isDesktopNavigationExpanded);
  }, [isDesktopNavigationExpanded, setKey]);

  const layoutRef = React.useRef<HTMLDivElement>(null);

  // Header position for the toast offsets in RouterSnackbarWrapper.
  const headerSpacerRef = React.useRef<HTMLDivElement>(null);
  React.useLayoutEffect(() => {
    const spacer = headerSpacerRef.current;
    if (!spacer?.parentElement) return;
    const root = document.documentElement;
    const update = () => {
      const { top, bottom } = spacer.getBoundingClientRect();
      root.style.setProperty("--ik-header-top", `${top}px`);
      root.style.setProperty("--ik-header-bottom", `${bottom}px`);
    };
    update();
    // Announcements above the header resize its column.
    const observer = new ResizeObserver(update);
    observer.observe(spacer.parentElement);
    return () => {
      observer.disconnect();
      root.style.removeProperty("--ik-header-top");
      root.style.removeProperty("--ik-header-bottom");
    };
  }, [loading]);
  // The main column, which the entity preview panel is portaled into.
  const [previewSlot, setPreviewSlot] = React.useState<HTMLDivElement | null>(
    null,
  );
  // An entity previews with the component of its detail route, under the
  // same permission and feature flag as that route. Every entity link asks,
  // so answers are cached per type until permissions or config change.
  const getPreviewPage = React.useMemo(() => {
    const cache = new Map<string, EntityPreviewPage | null>();
    return (type?: string): EntityPreviewPage | null => {
      if (!type) return null;
      let page = cache.get(type);
      if (page === undefined) {
        const route = getDetailRoute(type);
        page =
          route?.Component &&
          isRouteAccessible(route, checkActionPermission, globalConfig)
            ? route.Component
            : null;
        cache.set(type, page);
      }
      return page;
    };
  }, [checkActionPermission, globalConfig]);

  if (loading) {
    return (
      <div className="flex h-[100vh] items-center justify-center">
        <GradientCircularProgress />
      </div>
    );
  }

  return (
    <div
      // 100vh on mobile browsers includes the area behind the address bar;
      // dvh tracks the actually visible viewport.
      className="flex h-[100vh] w-full flex-col overflow-hidden supports-[height:100dvh]:h-[100dvh]"
      ref={layoutRef}
    >
      {visibleAnnouncements.map((announcement) => (
        <Alert
          key={announcement.id}
          severity={getAnnouncementColor(announcement.color).severity}
          variant="filled"
          icon={<HeroMegaphoneIcon fontSize="inherit" />}
          action={
            <IconButton
              size="small"
              className="text-inherit hover:bg-black/10"
              aria-label="Close announcement"
              onClick={() =>
                handleDismissAnnouncement(
                  announcement.id,
                  announcement.updatedAt,
                )
              }
            >
              <HeroXMarkIcon />
            </IconButton>
          }
          className="shrink-0 rounded-none border-x-0 border-t-0 whitespace-pre-line print:hidden"
        >
          {announcement.message}
        </Alert>
      ))}
      {/* The header's Create dialog prefills from the page below it. */}
      <CreatePrefillRegistryProvider>
        <div className="relative flex min-h-0 w-full flex-1 flex-col">
          <DashboardHeader
            logo={<InfrakitchenLogo />}
            title={platformName}
            menuOpen={isNavigationExpanded}
            onToggleMenu={handleToggleHeaderMenu}
          />
          <div ref={headerSpacerRef} className="h-12 shrink-0 print:hidden" />
          <EntityPreviewHostProvider
            slot={previewSlot}
            getPreviewPage={getPreviewPage}
          >
            <div className="flex min-h-0 w-full flex-1">
              <DashboardSidebar
                expanded={isNavigationExpanded}
                setExpanded={setIsNavigationExpanded}
              />
              {/* The preview panel is portaled in here, positioned over the
                  column (`relative`) beside the scrolling <main>. */}
              <div
                ref={setPreviewSlot}
                className="relative flex min-h-0 w-full min-w-0 flex-1 flex-col"
              >
                <main className="flex min-h-0 flex-1 flex-col overflow-auto">
                  <React.Suspense
                    fallback={
                      <div className="flex flex-1 items-center justify-center">
                        <GradientCircularProgress />
                      </div>
                    }
                  >
                    <Outlet />
                  </React.Suspense>
                </main>
              </div>
            </div>
          </EntityPreviewHostProvider>
        </div>
      </CreatePrefillRegistryProvider>
    </div>
  );
}

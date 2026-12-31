import * as React from "react";

import { matchPath, useLocation } from "react-router";

import DashboardSidebarContext from "../../context/DashboardSidebarContext";
import { useAuth } from "../auth/AuthContext";

import DashboardSidebarDividerItem from "./DashboardSidebarDividerItem";
import DashboardSidebarPageItem, { PinIcon } from "./DashboardSidebarPageItem";
import DashboardSidebarToggleItem from "./DashboardSidebarToggleItem";
import { drawerTransition, SIDEBAR_ITEM_CLASS } from "./mixins";

import { useHasPermission } from "@/common/wrappers/PermissionWrapper";
import { DRAWER_WIDTH, MINI_DRAWER_WIDTH } from "@/constants";
import {
  usePermissionProvider,
  useLocalStorage,
  HeroCog6ToothIcon,
  HeroFingerPrintIcon,
} from "@/index";
import { breakpointUp, useMediaQuery } from "@/index";
import {
  HeroRectangleGroupIcon,
  HeroArrowsRightLeftIcon,
  HeroShieldCheckIcon,
  HeroUserGroupIcon,
  HeroCodeBracketSquareIcon,
  HeroCodeBracketIcon,
  HeroWrenchScrewdriverIcon,
  HeroChartBarIcon,
  HeroTagIcon,
  HeroServerStackIcon,
  HeroCogIcon,
  HeroPuzzlePieceIcon,
  HeroFolderIcon,
  HeroBookOpenIcon,
  HeroEyeIcon,
  HeroEyeSlashIcon,
  Tooltip,
  ListItemIcon,
  ListItemText,
  HeroArrowTopRightOnSquareIcon,
  HeroSquare3Stack3DIcon,
  HeroKeyIcon,
  HeroAdjustmentsHorizontalIcon,
  HeroRectangleStackIcon,
  HeroCpuChipIcon,
  HeroUsersIcon,
  HeroClipboardDocumentCheckIcon,
  HeroClipboardDocumentListIcon,
  HeroCircleStackIcon,
  HeroCubeTransparentIcon,
  HeroCommandLineIcon,
  HeroBoltIcon,
  HeroCurrencyDollarIcon,
  HeroSparklesIcon,
} from "@/index";
import { cn } from "@/index";
import { useConfig } from "@/index";

interface SidebarPage {
  id: string;
  title: string;
  icon: React.ReactNode;
  href: string;
  label?: string;
  permissionKey?: string;
  permissionAction?: string;
  enabled?: boolean;
}
const configurations = [
  "integrations",
  "source_codes",
  "workspaces",
  "storages",
  "secrets",
  "tools",
];
const operations = ["tasks", "workflows", "workers"];
const management = [
  "users",
  "roles",
  "audit_logs",
  "auth_providers",
  "worker_templates",
  "ai_assist_usage",
  "admin",
];
export interface DashboardSidebarProps {
  expanded?: boolean;
  setExpanded: (expanded: boolean) => void;
  disableCollapsibleSidebar?: boolean;
}

export default function DashboardSidebar({
  expanded = true,
  setExpanded,
  disableCollapsibleSidebar = false,
}: DashboardSidebarProps) {
  const { pathname } = useLocation();
  const { globalConfig } = useConfig();

  const isOverSmViewport = useMediaQuery(breakpointUp.sm);
  const isOverMdViewport = useMediaQuery(breakpointUp.md);

  const [isFullyExpanded, setIsFullyExpanded] = React.useState(expanded);
  const [isFullyCollapsed, setIsFullyCollapsed] = React.useState(!expanded);

  React.useEffect(() => {
    if (expanded) {
      const drawerWidthTransitionTimeout = setTimeout(() => {
        setIsFullyExpanded(true);
      }, 225);

      return () => clearTimeout(drawerWidthTransitionTimeout);
    }

    setIsFullyExpanded(false);

    return () => {};
  }, [expanded]);

  React.useEffect(() => {
    if (!expanded) {
      const drawerWidthTransitionTimeout = setTimeout(() => {
        setIsFullyCollapsed(true);
      }, 195);

      return () => clearTimeout(drawerWidthTransitionTimeout);
    }

    setIsFullyCollapsed(false);

    return () => {};
  }, [expanded]);

  // On phones the sidebar is a temporary overlay drawer: it is either fully
  // open or hidden, so it never uses the mini (icons-only) layout. Switching
  // to mini while the drawer slides out made items jump around.
  const isPhoneViewport = !isOverSmViewport;
  const mini = !disableCollapsibleSidebar && !expanded && !isPhoneViewport;

  const handleSetSidebarExpanded = React.useCallback(
    (newExpanded: boolean) => () => {
      setExpanded(newExpanded);
    },
    [setExpanded],
  );

  const { user } = useAuth();
  const { get, setKey } =
    useLocalStorage<
      Record<
        string,
        { expandedGroups: Record<string, boolean>; pinnedItems: string[] }
      >
    >();
  const storageKey = `dashboard_sidebar_${user?.id}`;
  const saved = user ? get(storageKey) : undefined;
  const groups = saved?.expandedGroups ?? {};
  const pins = Array.isArray(saved?.pinnedItems)
    ? Array.from(
        new Set(saved.pinnedItems.filter((id) => typeof id === "string")),
      )
    : [];
  const { permissions, checkActionPermission } = usePermissionProvider();
  const admin = useHasPermission("*", "admin");
  const pages: SidebarPage[] = [
    {
      id: "dashboard",
      icon: <HeroChartBarIcon />,
      title: "Dashboard",
      href: "/",
    },
    {
      id: "projects",
      icon: <HeroFolderIcon />,
      title: "Projects",
      href: "/projects",
      permissionKey: "project",
    },
    {
      id: "services",
      icon: <HeroRectangleStackIcon />,
      title: "Services",
      href: "/services",
      permissionKey: "service",
      enabled: !!globalConfig?.services,
    },
    {
      id: "templates",
      icon: <HeroSquare3Stack3DIcon />,
      title: "Templates",
      href: "/templates",
      permissionKey: "template",
    },
    {
      id: "source_code_versions",
      icon: <HeroTagIcon />,
      title: "Template Versions",
      href: "/source_code_versions",
      permissionKey: "source_code_version",
    },
    {
      id: "resources",
      icon: <HeroCircleStackIcon />,
      title: "Resources",
      href: "/resources",
      permissionKey: "resource",
    },
    {
      id: "batch_operations",
      icon: <HeroBoltIcon />,
      title: "Batch Operations",
      href: "/batch_operations",
      permissionKey: "batch_operation",
    },
    {
      id: "executors",
      icon: <HeroCpuChipIcon />,
      title: "Executors",
      href: "/executors",
      permissionKey: "executor",
    },
    {
      id: "blueprints",
      icon: <HeroRectangleGroupIcon />,
      title: "Blueprints",
      label: "alpha",
      href: "/blueprints",
      permissionKey: "blueprint",
    },
    {
      id: "landscape",
      icon: <HeroCubeTransparentIcon />,
      title: "Landscape",
      href: "/landscape",
      permissionKey: "resource",
    },
    {
      id: "finops",
      icon: <HeroCurrencyDollarIcon />,
      title: "Costs",
      href: "/finops",
      permissionKey: "cost",
      enabled: !!globalConfig?.finops,
    },
    {
      id: "integrations",
      icon: <HeroPuzzlePieceIcon />,
      title: "Integrations",
      href: "/integrations",
      permissionKey: "integration",
    },
    {
      id: "source_codes",
      icon: <HeroCodeBracketSquareIcon />,
      title: "Code Repositories",
      href: "/source_codes",
      permissionKey: "source_code",
    },
    {
      id: "workspaces",
      icon: <HeroCodeBracketIcon />,
      title: "Workspaces",
      href: "/workspaces",
      permissionKey: "workspace",
    },
    {
      id: "storages",
      icon: <HeroServerStackIcon />,
      title: "Storage",
      href: "/storages",
      permissionKey: "storage",
    },
    {
      id: "secrets",
      icon: <HeroKeyIcon />,
      title: "Secrets",
      href: "/secrets",
      permissionKey: "secret",
    },
    {
      id: "tools",
      icon: <HeroCommandLineIcon />,
      title: "IaC Tools",
      href: "/tools",
      permissionKey: "tool",
    },
    {
      id: "tasks",
      icon: <HeroClipboardDocumentCheckIcon />,
      title: "Tasks",
      href: "/tasks",
      permissionKey: "task",
    },
    {
      id: "workflows",
      icon: <HeroArrowsRightLeftIcon />,
      title: "Workflows",
      href: "/workflows",
      permissionKey: "workflow",
    },
    {
      id: "workers",
      icon: <HeroCogIcon />,
      title: "Workers",
      href: "/workers",
      permissionKey: "worker",
    },
    {
      id: "users",
      icon: <HeroUsersIcon />,
      title: "Users",
      href: "/users",
      permissionKey: "user",
    },
    {
      id: "roles",
      icon: <HeroUserGroupIcon />,
      title: "Roles",
      href: "/roles",
      permissionKey: "permission",
    },
    {
      id: "audit_logs",
      icon: <HeroClipboardDocumentListIcon />,
      title: "Audit Logs",
      href: "/audit_logs",
      permissionKey: "audit_log",
    },
    {
      id: "ai_assist_usage",
      icon: <HeroSparklesIcon />,
      title: "AI Assist",
      href: "/ai-assist-usage",
      permissionKey: "integration",
      permissionAction: "write",
      enabled: !!globalConfig?.ai_assist,
    },
    {
      id: "auth_providers",
      icon: <HeroFingerPrintIcon />,
      title: "Auth Providers",
      href: "/auth_providers",
      permissionKey: "auth_provider",
      enabled: admin,
    },
    {
      id: "worker_templates",
      icon: <HeroCogIcon />,
      title: "Worker Templates",
      href: "/worker_templates",
      permissionKey: "worker_template",
      enabled: admin,
    },
    {
      id: "admin",
      icon: <HeroCog6ToothIcon />,
      title: "Settings",
      href: "/admin",
      permissionKey: "*",
      enabled: admin,
    },
  ];
  const visible = new Map(
    pages
      .filter(({ enabled, permissionKey, permissionAction }) => {
        if (enabled === false) return false;
        if (!permissionKey) return true;
        const resource = `api:${permissionKey}`;
        return (
          (permissions[resource] || permissions["*"]) &&
          (!permissionAction ||
            checkActionPermission(resource, permissionAction))
        );
      })
      .map((page) => [page.id, page]),
  );
  if (!visible.has("templates")) visible.delete("source_code_versions");
  const pinned = pins.filter((id) => visible.has(id));
  const mainMenuVisible = !pinned.length || groups.mainMenu !== false;
  const menuLabel = mainMenuVisible ? "Hide main menu" : "Show main menu";
  function toggleMainMenu() {
    if (!user) return;
    setKey(storageKey, {
      expandedGroups: {
        ...groups,
        mainMenu: !mainMenuVisible,
        ...(mainMenuVisible && { pinned: true }),
      },
      pinnedItems: pins,
    });
  }
  function togglePin(id: string) {
    if (user)
      setKey(storageKey, {
        expandedGroups:
          pinned.length === 1 && pinned[0] === id
            ? { ...groups, mainMenu: true }
            : groups,
        pinnedItems: pins.includes(id)
          ? pins.filter((key) => key !== id)
          : [...pins, id],
      });
  }
  function isActive(id: string) {
    const href = visible.get(id)?.href;
    return !!href && !!matchPath(href === "/" ? "/" : href + "/*", pathname);
  }
  const expandedGroups: Record<string, boolean> = {
    pinned: true,
    configurations: configurations.some(isActive),
    operations: operations.some(isActive),
    management: management.some(isActive),
  };
  for (const key of Object.keys(expandedGroups)) {
    if (typeof groups[key] === "boolean") expandedGroups[key] = groups[key];
  }
  function handlePageItemClick(id: string, nested: boolean) {
    if (nested) {
      if (user)
        setKey(storageKey, {
          expandedGroups: { ...groups, [id]: !expandedGroups[id] },
          pinnedItems: pins,
        });
    } else if (!isOverSmViewport) setExpanded(false);
  }
  function renderPage(id: string) {
    const page = visible.get(id);
    if (!page) return null;
    return (
      <DashboardSidebarPageItem
        key={id}
        {...page}
        selected={isActive(id)}
        pinned={pins.includes(id)}
        onPin={() => togglePin(id)}
      />
    );
  }
  function renderGroup(
    id: string,
    title: string,
    icon: React.ReactNode,
    items: string[],
  ) {
    return (
      <DashboardSidebarPageItem
        id={id}
        title={title}
        icon={icon}
        expanded={expandedGroups[id]}
        nestedNavigation={
          <div className="pl-2.5">{items.map((key) => renderPage(key))}</div>
        }
      />
    );
  }
  const hasDrawerTransitions =
    isOverSmViewport && (!disableCollapsibleSidebar || isOverMdViewport);

  const getDrawerContent = (viewport: "phone" | "tablet" | "desktop") => (
    <nav
      aria-label={`${viewport.charAt(0).toUpperCase()}${viewport.slice(1)}`}
      className="flex h-full flex-col overflow-hidden"
      style={
        hasDrawerTransitions
          ? { transition: drawerTransition(isFullyExpanded, "padding") }
          : undefined
      }
    >
      <div
        // the docked drawer starts below the header, the phone drawer slides over it
        className={cn(
          "shrink-0",
          viewport === "phone" ? "h-14 max-sm:landscape:h-12" : "h-2 sm:h-4",
        )}
      />
      <div
        className={cn(
          mini ? "[scrollbar-gutter:stable]" : "[scrollbar-gutter:auto]",
          "min-h-0 flex-1 overflow-auto overflow-x-hidden",
        )}
      >
        <ul
          // Same top padding in both modes, so items stay at the same
          // vertical position when collapsing/expanding.
          className={cn(
            "m-0 flex list-none flex-col pt-2",
            mini ? "px-0" : "px-2",
          )}
          style={{ width: mini ? MINI_DRAWER_WIDTH : "auto" }}
        >
          {pinned.length > 0 &&
            renderGroup("pinned", "Pinned", <PinIcon filled />, pinned)}
          {mainMenuVisible && (
            <>
              {renderPage("dashboard")}
              {renderPage("projects")}
              {renderPage("services")}
              {renderPage("templates")}
              {renderPage("source_code_versions")}
              {renderPage("resources")}
              {renderPage("batch_operations")}
              {renderPage("executors")}
              {renderPage("blueprints")}
              {renderPage("landscape")}
              {renderPage("finops")}
              <DashboardSidebarDividerItem />
              {renderGroup(
                "configurations",
                "Configurations",
                <HeroAdjustmentsHorizontalIcon />,
                configurations,
              )}
              {renderGroup(
                "operations",
                "Operations",
                <HeroWrenchScrewdriverIcon />,
                operations,
              )}
              {renderGroup(
                "management",
                "Management",
                <HeroShieldCheckIcon />,
                management,
              )}
              <DashboardSidebarPageItem
                id="documentation"
                title="Documentation"
                icon={<HeroBookOpenIcon />}
                action={
                  <HeroArrowTopRightOnSquareIcon className="size-3.5! shrink-0" />
                }
                href="https://opensource.electrolux.one/infrakitchen/"
              />
            </>
          )}
        </ul>
      </div>
      {pinned.length > 0 && (
        <div className="shrink-0 px-2">
          <Tooltip title={mini ? menuLabel : ""} placement="right">
            <button
              type="button"
              className={cn(
                SIDEBAR_ITEM_CLASS,
                mini && "h-[34px] justify-center",
              )}
              aria-expanded={mainMenuVisible}
              aria-label={menuLabel}
              onClick={toggleMainMenu}
            >
              <ListItemIcon className="mr-0 flex items-center justify-center">
                {mainMenuVisible ? <HeroEyeSlashIcon /> : <HeroEyeIcon />}
              </ListItemIcon>
              {!mini && <ListItemText primary={menuLabel} />}
            </button>
          </Tooltip>
        </div>
      )}
      {viewport === "desktop" && !disableCollapsibleSidebar ? (
        <DashboardSidebarToggleItem
          expanded={expanded}
          setExpanded={setExpanded}
        />
      ) : null}
    </nav>
  );
  const drawerWidth = mini ? MINI_DRAWER_WIDTH : DRAWER_WIDTH;
  const widthTransition = drawerTransition(expanded, "width");

  // A docked drawer: a spacer that reserves the width in the layout, with
  // the panel absolutely positioned over the full height.
  const renderPermanentDrawer = (
    viewport: "tablet" | "desktop",
    visibility: string,
  ) => (
    <div
      className={cn(
        "relative shrink-0 overflow-x-hidden print:hidden",
        visibility,
      )}
      style={{ width: drawerWidth, transition: widthTransition }}
    >
      <div
        className="absolute inset-y-0 left-0 z-[1200] box-border overflow-x-hidden border-r border-divider bg-canvas"
        style={{ width: drawerWidth, transition: widthTransition }}
      >
        {getDrawerContent(viewport)}
      </div>
    </div>
  );

  const sidebarContextValue = {
    onPageItemClick: handlePageItemClick,
    mini,
    fullyExpanded: isFullyExpanded || isPhoneViewport,
    fullyCollapsed: isFullyCollapsed && !isPhoneViewport,
    hasDrawerTransitions,
  };
  return (
    <DashboardSidebarContext value={sidebarContextValue}>
      {/* Phones (and tablets without collapsing): an overlay drawer that
          slides in over a dimmed backdrop. Kept mounted for fast opening. */}
      <div
        className={cn(
          "print:hidden",
          disableCollapsibleSidebar ? "block md:hidden" : "block sm:hidden",
        )}
      >
        <div
          aria-hidden
          className={cn(
            "fixed inset-0 z-[1200] bg-black/50 transition-opacity duration-200",
            expanded ? "opacity-100" : "pointer-events-none opacity-0",
          )}
          onClick={handleSetSidebarExpanded(false)}
        />
        <div
          className={cn(
            "fixed inset-y-0 left-0 z-[1200] box-border overflow-x-hidden border-r border-divider bg-canvas shadow-[0_8px_10px_-5px_rgba(0,0,0,0.2),0_16px_24px_2px_rgba(0,0,0,0.14),0_6px_30px_5px_rgba(0,0,0,0.12)] transition-transform",
            expanded ? "translate-x-0" : "-translate-x-full",
          )}
          style={{ width: DRAWER_WIDTH }}
          onKeyDown={(event) => {
            if (event.key === "Escape") setExpanded(false);
          }}
        >
          {getDrawerContent("phone")}
        </div>
      </div>
      {renderPermanentDrawer(
        "tablet",
        disableCollapsibleSidebar ? "hidden" : "hidden sm:block md:hidden",
      )}
      {renderPermanentDrawer("desktop", "hidden md:block")}
    </DashboardSidebarContext>
  );
}

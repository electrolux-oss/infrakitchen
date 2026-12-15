import { useState } from "react";

import {
  HeroMagnifyingGlassIcon,
  HeroChevronDownIcon,
  HeroChevronLeftIcon,
} from "../../icons";
import {
  Button,
  Checkbox,
  IconButton,
  InputAdornment,
  Switch,
  Tab,
  Tabs,
  TextField,
  Tooltip,
} from "../../ui";
import { cn } from "../../utils/cn";
import {
  TemplateIndex,
  ProjectSummary,
  GroupBy,
  ATTENTION_RULES,
} from "../types";

export const ProjectList = ({
  projects,
  selected,
  onToggle,
  onSelectMany,
  onHide,
  className,
  templates,
  excluded,
  onExclude,
  groupBy,
  onGroupByChange,
  alertsOnly,
  onAlertsOnlyChange,
  alertCount,
}: {
  /** Null until the graph has loaded. */
  alertCount: number | null;
  alertsOnly: boolean;
  onAlertsOnlyChange: (alertsOnly: boolean) => void;
  groupBy: GroupBy;
  onGroupByChange: (groupBy: GroupBy) => void;
  projects: ProjectSummary[];
  templates?: TemplateIndex;
  /** Templates unchecked to hide their resources from the graph. */
  excluded: Set<string>;
  onExclude: (ids: string[], excluded: boolean) => void;
  selected: Set<string>;
  onToggle: (id: string) => void;
  onSelectMany: (ids: string[], checked: boolean) => void;
  onHide: () => void;
  className: string;
}) => {
  const [search, setSearch] = useState("");
  const [collapsed, setCollapsed] = useState<Set<string>>(() => new Set());
  const toggleCollapsed = (key: string) =>
    setCollapsed((current) => {
      const next = new Set(current);
      if (!next.delete(key)) next.add(key);
      return next;
    });
  const query = search.trim().toLowerCase();
  const namedTemplates = [...(templates?.values() ?? [])]
    .filter((t) => t.name.toLowerCase().includes(query))
    .sort((a, b) => a.name.localeCompare(b.name));
  // Only the templates the selected projects use are listed, and all start
  // checked; unchecking one hides its resources without touching the projects
  const matchedTemplates = namedTemplates.filter((t) =>
    [...t.projectIds].some((id) => selected.has(id)),
  );
  const isChecked = (t: { id: string }) => !excluded.has(t.id);
  const selectedTemplates = matchedTemplates.filter(isChecked).length;
  const allTemplates =
    matchedTemplates.length > 0 &&
    selectedTemplates === matchedTemplates.length;
  const matchedTemplate = (p: ProjectSummary) =>
    query
      ? namedTemplates.find((t) => t.projectIds.has(p.id))?.name
      : undefined;
  const shown = projects.filter(
    (p) => p.name.toLowerCase().includes(query) || matchedTemplate(p),
  );
  const selectedShown = shown.filter((p) => selected.has(p.id)).length;
  const allShown = shown.length > 0 && selectedShown === shown.length;
  const noAlerts = alertCount === 0 && !alertsOnly;
  return (
    <aside
      className={cn(
        "flex w-80 shrink-0 flex-col gap-2 rounded-surface border border-divider bg-paper p-2",
        className,
      )}
    >
      <div className="flex items-center gap-1">
        <TextField
          className="min-w-0 flex-1"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Search projects or templates…"
          size="small"
          startAdornment={
            <InputAdornment position="start">
              <HeroMagnifyingGlassIcon
                className="text-fg-muted"
                fontSize="small"
              />
            </InputAdornment>
          }
        />
        <Tooltip title="Hide projects">
          <IconButton size="small" aria-label="Hide projects" onClick={onHide}>
            <HeroChevronLeftIcon fontSize="small" />
          </IconButton>
        </Tooltip>
      </div>
      <section
        className={cn(
          "flex min-h-0 flex-col",
          collapsed.has("projects") ? "flex-none" : "flex-1",
        )}
      >
        {shown.length > 0 && (
          <div className="h-9 shrink-0 bg-paper">
            <div className="flex h-full items-center rounded-md pr-2 hover:bg-hover">
              <IconButton
                size="small"
                className="hover:bg-transparent"
                aria-label={
                  collapsed.has("projects")
                    ? "Expand projects"
                    : "Collapse projects"
                }
                aria-expanded={!collapsed.has("projects")}
                onClick={() => toggleCollapsed("projects")}
              >
                <HeroChevronDownIcon
                  fontSize="small"
                  className={cn(
                    "transition-transform",
                    collapsed.has("projects") && "-rotate-90",
                  )}
                />
              </IconButton>
              <label
                className="flex min-w-0 flex-1 cursor-pointer items-center gap-1"
                title={
                  query ? "Select all matching projects" : "Select all projects"
                }
              >
                <span className="truncate text-caption font-medium text-fg-muted uppercase">
                  Projects
                </span>
                <span className="min-w-0 flex-1 pl-1.5 text-caption text-fg-muted">
                  {selectedShown}/{shown.length}
                </span>
                <span className="shrink-0 text-caption text-fg-muted">
                  {query ? "Matching" : "All"}
                </span>
                <Switch
                  size="small"
                  checked={allShown}
                  onChange={(_, checked) =>
                    onSelectMany(
                      shown.map((p) => p.id),
                      checked,
                    )
                  }
                />
              </label>
            </div>
          </div>
        )}
        <ul className="m-0 min-h-0 flex-1 list-none overflow-y-auto p-0">
          {!collapsed.has("projects") &&
            shown.map((p) => (
              <li key={p.id}>
                <label className="group flex cursor-pointer items-center rounded-md pr-2 hover:bg-hover">
                  <Checkbox
                    checked={selected.has(p.id)}
                    onChange={() => onToggle(p.id)}
                  />
                  <span className="min-w-0 flex-1 truncate text-body2 text-fg">
                    {p.name}
                    {!p.name.toLowerCase().includes(query) && (
                      <span className="block truncate text-caption text-fg-muted">
                        {matchedTemplate(p)}
                      </span>
                    )}
                  </span>
                  <Button
                    variant="text"
                    size="small"
                    className="hidden h-5 min-h-0 px-1.5 text-caption! group-hover:inline-flex"
                    title="Show only this project"
                    onClick={(e) => {
                      e.preventDefault();
                      onSelectMany(
                        projects.filter((o) => o.id !== p.id).map((o) => o.id),
                        false,
                      );
                      onSelectMany([p.id], true);
                    }}
                  >
                    Only
                  </Button>
                  <span className="text-caption text-fg-muted">
                    {(p.resourcesCount ?? 0) + (p.servicesCount ?? 0)}
                  </span>
                </label>
              </li>
            ))}
          {!shown.length && !matchedTemplates.length && (
            <li className="p-2 text-body2 text-fg-muted">
              No matching projects or templates.
            </li>
          )}
        </ul>
      </section>
      <section
        className={cn(
          "flex min-h-0 flex-col border-t border-divider pt-1",
          collapsed.has("templates") ? "flex-none" : "flex-1",
        )}
      >
        <div className="h-9 shrink-0 bg-paper">
          <div className="flex h-full items-center rounded-md pr-2 hover:bg-hover">
            <IconButton
              size="small"
              className="hover:bg-transparent"
              aria-label={
                collapsed.has("templates")
                  ? "Expand templates"
                  : "Collapse templates"
              }
              aria-expanded={!collapsed.has("templates")}
              onClick={() => toggleCollapsed("templates")}
            >
              <HeroChevronDownIcon
                fontSize="small"
                className={cn(
                  "transition-transform",
                  collapsed.has("templates") && "-rotate-90",
                )}
              />
            </IconButton>
            <label
              className="flex min-w-0 flex-1 cursor-pointer items-center gap-1"
              title={
                query ? "Show all matching templates" : "Show all templates"
              }
            >
              <span className="truncate text-caption font-medium text-fg-muted uppercase">
                Templates
              </span>
              <span className="min-w-0 flex-1 pl-1.5 text-caption text-fg-muted">
                {selectedTemplates}/{matchedTemplates.length}
              </span>
              <span className="shrink-0 text-caption text-fg-muted">
                {query ? "Matching" : "All"}
              </span>
              <Switch
                size="small"
                checked={allTemplates}
                onChange={(_, checked) =>
                  onExclude(
                    matchedTemplates.map((t) => t.id),
                    !checked,
                  )
                }
              />
            </label>
          </div>
        </div>
        <ul className="m-0 min-h-0 flex-1 list-none overflow-y-auto p-0">
          {!collapsed.has("templates") && matchedTemplates.length === 0 && (
            <li className="px-2 pb-1 text-caption text-fg-muted">
              {selected.size
                ? "No matching templates."
                : "Select a project to filter by its templates."}
            </li>
          )}
          {!collapsed.has("templates") && matchedTemplates.length > 0 && (
            <li className="px-2 pb-1 text-caption text-fg-muted">
              Deselect a template to remove its resources from the graph.
            </li>
          )}
          {!collapsed.has("templates") &&
            matchedTemplates.map((t) => {
              const resourceCount = [...t.counts]
                .filter(([id]) => selected.has(id))
                .reduce((sum, [, n]) => sum + n, 0);
              const checked = isChecked(t);
              return (
                <li key={t.id}>
                  <label className="group flex cursor-pointer items-center rounded-md pr-2 hover:bg-hover">
                    <Checkbox
                      checked={checked}
                      onChange={() => {
                        onExclude([t.id], checked);
                      }}
                    />
                    <span className="min-w-0 flex-1 truncate text-body2 text-fg">
                      {t.name}
                    </span>
                    <Button
                      variant="text"
                      size="small"
                      className="hidden h-5 min-h-0 px-1.5 text-caption! group-hover:inline-flex"
                      title="Show only this template"
                      onClick={(e) => {
                        e.preventDefault();
                        onExclude(
                          [...(templates?.keys() ?? [])].filter(
                            (id) => id !== t.id,
                          ),
                          true,
                        );
                        onExclude([t.id], false);
                      }}
                    >
                      Only
                    </Button>
                    <span className="text-caption text-fg-muted">
                      {resourceCount}
                    </span>
                  </label>
                </li>
              );
            })}
        </ul>
      </section>
      <div className="flex flex-col gap-2 border-t border-divider pt-2">
        <span className="px-1 text-caption font-medium text-fg-muted uppercase">
          View
        </span>
        <div className="flex flex-col gap-1">
          <span className="px-1 text-body2 text-fg">Group by</span>
          <Tooltip title="Collapse resources into one node per template or project">
            <Tabs
              appearance="segmented"
              variant="fullWidth"
              value={groupBy}
              onChange={(_, value: GroupBy) => onGroupByChange(value)}
              aria-label="Group resources by"
            >
              <Tab value="template" label="Template" />
              <Tab value="project" label="Project" />
              <Tab value="none" label="None" />
            </Tabs>
          </Tooltip>
        </div>
        <label
          className={cn(
            "flex items-center justify-between gap-2 px-1 text-body2",
            noAlerts ? "text-fg-muted" : "cursor-pointer text-fg",
          )}
          title={
            noAlerts
              ? `No resources use ${ATTENTION_RULES}`
              : `Show only resources that use ${ATTENTION_RULES}, with their project, template and integration`
          }
        >
          <span>
            Needs attention only
            {alertCount !== null && selected.size > 0 && (
              <span className="pl-1.5 text-caption text-fg-muted">
                {alertCount}
              </span>
            )}
          </span>
          <Switch
            size="small"
            checked={alertsOnly}
            disabled={noAlerts}
            onChange={(_, checked) => onAlertsOnlyChange(checked)}
          />
        </label>
      </div>
    </aside>
  );
};

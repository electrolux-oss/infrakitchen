import { useMemo, useState } from "react";

import { CodeBlock } from "../../common/components/code/CodeBlock";
import { entityIcons } from "../../common/components/entities/entityIcons";
import { EntityLink } from "../../common/components/entities/EntityLink";
import {
  HeroCheckCircleIcon,
  HeroChevronDownIcon,
  HeroChevronRightIcon,
  HeroExclamationCircleIcon,
  HeroWrenchScrewdriverIcon,
} from "../../icons";
import {
  Collapse,
  Label,
  Spinner,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  ToggleButton,
  ToggleButtonGroup,
} from "../../ui";
import { cn } from "../../utils/cn";
import { ToolRunState } from "../hooks/useAiChat";
import { AiEntityRef, AiToolResultBlock } from "../types";

const MAX_TABLE_ROWS = 50;
const MAX_TABLE_COLUMNS = 8;
const MAX_ENTITY_CHIPS = 12;

const TOOL_TITLES: Record<string, string> = {
  graphql_query: "Queried InfraKitchen",
  resource_tree: "Read resource tree",
  list_schema_types: "Listed API types",
  get_schema: "Read API schema",
  list_docs: "Listed docs",
  read_doc: "Read a doc",
};

const humanize = (value: string) => value.replaceAll("_", " ");

/** "create_resource" → "Create resource", "patch_action_resource" → "Run action on resource". */
export const toolTitle = (name: string): string => {
  if (TOOL_TITLES[name]) return TOOL_TITLES[name];
  if (name.startsWith("patch_action_"))
    return `Run action on ${humanize(name.slice("patch_action_".length))}`;
  if (name.startsWith("patch_"))
    return `Update ${humanize(name.slice("patch_".length))}`;
  if (name.startsWith("create_"))
    return `Create ${humanize(name.slice("create_".length))}`;
  const text = humanize(name);
  return text.charAt(0).toUpperCase() + text.slice(1);
};

type Row = Record<string, unknown>;

const isPlainObject = (value: unknown): value is Row =>
  typeof value === "object" && value !== null && !Array.isArray(value);

/** The first non-empty list of objects in a result, e.g. `data.resources`. */
const findRows = (value: unknown, depth = 0): Row[] | null => {
  if (depth > 4) return null;
  if (Array.isArray(value)) {
    return value.length > 0 && value.every(isPlainObject)
      ? (value as Row[])
      : null;
  }
  if (isPlainObject(value)) {
    for (const child of Object.values(value)) {
      const rows = findRows(child, depth + 1);
      if (rows) return rows;
    }
  }
  return null;
};

const formatCell = (value: unknown): string => {
  if (value === null || value === undefined) return "";
  if (typeof value === "object") return JSON.stringify(value);
  return String(value);
};

const JsonResultTable = ({ rows }: { rows: Row[] }) => {
  const columns = useMemo(() => {
    const keys: string[] = [];
    for (const row of rows.slice(0, MAX_TABLE_ROWS)) {
      for (const [key, value] of Object.entries(row)) {
        const scalar = value === null || typeof value !== "object";
        if (scalar && key !== "entityName" && !keys.includes(key))
          keys.push(key);
      }
    }
    // name first, ids last: the name links to the entity
    return keys
      .sort((a, b) => Number(b === "name") - Number(a === "name"))
      .sort((a, b) => Number(a === "id") - Number(b === "id"))
      .slice(0, MAX_TABLE_COLUMNS);
  }, [rows]);

  return (
    <TableContainer className="max-h-80 overflow-auto">
      <Table size="small">
        <TableHead>
          <TableRow>
            {columns.map((column) => (
              <TableCell key={column} className="font-semibold">
                {column}
              </TableCell>
            ))}
          </TableRow>
        </TableHead>
        <TableBody>
          {rows.slice(0, MAX_TABLE_ROWS).map((row, index) => (
            <TableRow key={String(row.id ?? index)}>
              {columns.map((column) => (
                <TableCell key={column} className="max-w-64 truncate">
                  {column === "name" &&
                  typeof row.entityName === "string" &&
                  typeof row.id === "string" ? (
                    <EntityLink
                      id={row.id}
                      entityName={row.entityName}
                      name={formatCell(row.name)}
                    />
                  ) : (
                    formatCell(row[column])
                  )}
                </TableCell>
              ))}
            </TableRow>
          ))}
        </TableBody>
      </Table>
      {rows.length > MAX_TABLE_ROWS ? (
        <div className="px-2 py-1 text-caption text-fg-muted">
          Showing {MAX_TABLE_ROWS} of {rows.length} rows
        </div>
      ) : null}
    </TableContainer>
  );
};

export const EntityChips = ({ entities }: { entities: AiEntityRef[] }) => {
  if (entities.length === 0) return null;
  return (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
      {entities.slice(0, MAX_ENTITY_CHIPS).map((ref) => (
        <span
          key={`${ref.entity}:${ref.id}`}
          className="inline-flex items-center gap-1 text-body2 [&_svg]:size-3.5 [&_svg]:text-fg-muted"
        >
          {entityIcons[ref.entity] ?? null}
          <EntityLink
            id={ref.id}
            entityName={ref.entity}
            name={ref.name || ref.id.slice(0, 8)}
          />
        </span>
      ))}
      {entities.length > MAX_ENTITY_CHIPS ? (
        <span className="text-caption text-fg-muted">
          +{entities.length - MAX_ENTITY_CHIPS} more
        </span>
      ) : null}
    </div>
  );
};

interface ToolCallCardProps {
  name: string;
  input?: Record<string, unknown>;
  /** Tool input still being written by the model. */
  partialInput?: string;
  /** From the tool's annotations on the server; unknown counts as a write. */
  readOnly?: boolean | null;
  result?: AiToolResultBlock;
  runState?: ToolRunState;
  liveEntities?: AiEntityRef[];
}

/** A tool the AI called: what it asked for, whether it worked, and what came back. */
export const ToolCallCard = ({
  name,
  readOnly,
  input,
  partialInput,
  result,
  runState,
  liveEntities,
}: ToolCallCardProps) => {
  const [open, setOpen] = useState(false);
  const [view, setView] = useState<"table" | "raw">("table");
  const write = !readOnly;

  const parsed = useMemo(() => {
    if (!result || result.is_error || result.truncated) return null;
    try {
      return JSON.parse(result.content) as unknown;
    } catch {
      return null;
    }
  }, [result]);
  const rows = useMemo(() => findRows(parsed), [parsed]);

  const failed = result ? result.is_error : runState === "error";
  const finished = !!result || runState === "done" || runState === "error";
  const entities = result?.entities ?? liveEntities ?? [];

  const inputText =
    partialInput ??
    (name === "graphql_query" && typeof input?.query === "string"
      ? [
          input.query,
          input.variables
            ? `\n# variables\n${JSON.stringify(input.variables, null, 2)}`
            : "",
        ].join("")
      : JSON.stringify(input ?? {}, null, 2));

  return (
    <div
      className={cn(
        "rounded-surface border border-divider bg-paper",
        write && "border-l-4 border-l-warning",
      )}
    >
      <button
        type="button"
        className="flex w-full cursor-pointer items-center gap-2 border-0 bg-transparent px-3 py-2 text-left text-body2 text-fg [&_svg]:size-4"
        onClick={() => setOpen((value) => !value)}
        aria-expanded={open}
      >
        {open ? <HeroChevronDownIcon /> : <HeroChevronRightIcon />}
        <HeroWrenchScrewdriverIcon className="text-fg-muted" />
        <span className="min-w-0 flex-1 truncate font-medium">
          {toolTitle(name)}
        </span>
        {write ? <Label size="small" tone="warning" label="Write" /> : null}
        {!finished ? (
          <Spinner size={14} />
        ) : failed ? (
          <HeroExclamationCircleIcon className="text-error" />
        ) : (
          <HeroCheckCircleIcon className="text-success" />
        )}
      </button>
      {entities.length > 0 && !open ? (
        <div className="px-3 pb-2">
          <EntityChips entities={entities} />
        </div>
      ) : null}
      <Collapse in={open} unmountOnExit>
        <div className="flex flex-col gap-3 border-t border-divider px-3 py-3">
          <div>
            <div className="mb-1 text-caption text-fg-muted">
              {name === "graphql_query" ? "Query" : "Input"}
            </div>
            <CodeBlock>{inputText}</CodeBlock>
          </div>
          {result ? (
            <div>
              <div className="mb-1 flex items-center gap-2 text-caption text-fg-muted">
                <span>{result.is_error ? "Error" : "Result"}</span>
                {result.truncated ? (
                  <Label size="small" tone="warning" label="Truncated" />
                ) : null}
                <span className="flex-1" />
                {rows ? (
                  <ToggleButtonGroup
                    size="small"
                    exclusive
                    value={view}
                    onChange={(_, value) => value && setView(value)}
                  >
                    <ToggleButton value="table">Table</ToggleButton>
                    <ToggleButton value="raw">Raw</ToggleButton>
                  </ToggleButtonGroup>
                ) : null}
              </div>
              {entities.length > 0 ? (
                <div className="mb-2">
                  <EntityChips entities={entities} />
                </div>
              ) : null}
              {rows && view === "table" ? (
                <JsonResultTable rows={rows} />
              ) : (
                <CodeBlock>
                  {parsed ? JSON.stringify(parsed, null, 2) : result.content}
                </CodeBlock>
              )}
            </div>
          ) : null}
        </div>
      </Collapse>
    </div>
  );
};

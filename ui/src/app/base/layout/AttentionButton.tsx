import * as React from "react";

import { useLocation, useNavigate } from "react-router";

import { DriftSummary, GoldenStateSummary } from "../../../dashboard/types";

import {
  Badge,
  HeroExclamationTriangleIcon,
  IconButton,
  Tooltip,
  useConfig,
} from "@/index";

const ATTENTION_QUERY = `
  query HeaderAttention {
    driftReport { drifted }
    goldenStateReport {
      projects { updateAvailable deprecated critical }
    }
  }
`;

const REFRESH_MS = 5 * 60 * 1000;

interface AttentionResponse {
  driftReport: Pick<DriftSummary, "drifted"> | null;
  goldenStateReport: {
    projects: Pick<
      GoldenStateSummary["projects"][number],
      "updateAvailable" | "deprecated" | "critical"
    >[];
  } | null;
}

/** Header icon shown only when resources have drifted or are out of date. */
export function AttentionButton() {
  const { ikApi } = useConfig();
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const [drifted, setDrifted] = React.useState(0);
  const [outdated, setOutdated] = React.useState(0);

  React.useEffect(() => {
    let cancelled = false;
    const load = async () => {
      try {
        const res =
          await ikApi.graphqlRequest<AttentionResponse>(ATTENTION_QUERY);
        if (cancelled) return;
        setDrifted(res?.driftReport?.drifted ?? 0);
        setOutdated(
          (res?.goldenStateReport?.projects ?? []).reduce(
            (sum, p) =>
              sum +
              (p.updateAvailable || 0) +
              (p.deprecated || 0) +
              (p.critical || 0),
            0,
          ),
        );
      } catch {
        // Header indicator is best-effort; stay hidden on failure
      }
    };
    load();
    const timer = setInterval(load, REFRESH_MS);
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
    // Re-check on navigation so changes made in the UI show up promptly
  }, [ikApi, pathname]);

  const count = drifted + outdated;
  if (count === 0) return null;

  const plural = (n: number) => `${n} resource${n === 1 ? "" : "s"}`;
  const lines = [
    drifted ? `${plural(drifted)} drifted from the deployed state` : null,
    outdated ? `${plural(outdated)} on an outdated template version` : null,
  ].filter((line): line is string => line !== null);
  const text = `Needs attention: ${lines.join(", ")}`;

  return (
    <Tooltip
      title={
        <div>
          {lines.map((line) => (
            <div key={line}>{line}</div>
          ))}
          <div className="opacity-70">Click to open the dashboard</div>
        </div>
      }
    >
      <IconButton
        className="border-0 bg-transparent text-error hover:bg-transparent [&_svg]:size-4.5"
        size="small"
        aria-label={text}
        onClick={() => navigate("/")}
      >
        <Badge badgeContent={count} color="error" max={99} size="small">
          <HeroExclamationTriangleIcon />
        </Badge>
      </IconButton>
    </Tooltip>
  );
}

import * as React from "react";

import { useNavigate } from "react-router";

import {
  Badge,
  HeroExclamationTriangleIcon,
  IconButton,
  Tooltip,
  useAttention,
} from "@/index";

/** Header icon shown only when resources have drifted or are out of date. */
export function AttentionButton() {
  const { drifted, outdated } = useAttention();
  const navigate = useNavigate();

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

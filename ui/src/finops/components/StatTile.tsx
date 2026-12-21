import { type ReactNode } from "react";

import { FieldInfo } from "../../common/components/fields/FieldInfo";
import { Card } from "../../ui";

export function StatTile({
  label,
  value,
  detail,
  hint,
  badge,
  icon,
}: {
  badge?: ReactNode;
  icon?: ReactNode;
  label: string;
  hint?: string;
  value: string;
  detail?: ReactNode;
}) {
  return (
    <Card className="flex min-w-0 flex-1 flex-col gap-1">
      <span className="flex h-5 items-center gap-1 text-caption text-fg-muted">
        {label}
        {hint ? <FieldInfo text={hint} /> : null}
      </span>
      <div className="flex min-w-0 items-center gap-2">
        {icon}
        <span className="truncate text-h6 font-semibold text-fg tabular-nums">
          {value}
        </span>
        {badge}
      </div>
      {detail ? (
        <span className="text-caption text-fg-muted">{detail}</span>
      ) : null}
    </Card>
  );
}

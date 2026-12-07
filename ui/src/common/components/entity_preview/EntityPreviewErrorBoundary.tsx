import { Component, ReactNode } from "react";

import { Alert, AlertTitle } from "../../../ui";

interface EntityPreviewErrorBoundaryProps {
  /** Entity type for the message, e.g. "Resource". */
  entityLabel: string;
  children: ReactNode;
}

interface EntityPreviewErrorBoundaryState {
  error: Error | null;
}

/**
 * Keeps an error in the previewed page inside the panel. Without it the error
 * would take down the whole dashboard, and again on every reload, since the
 * previewed entity stays in the URL. Key it by entity so switching entities
 * starts over.
 */
export class EntityPreviewErrorBoundary extends Component<
  EntityPreviewErrorBoundaryProps,
  EntityPreviewErrorBoundaryState
> {
  state: EntityPreviewErrorBoundaryState = { error: null };

  static getDerivedStateFromError(error: Error) {
    return { error };
  }

  render() {
    const { error } = this.state;
    if (!error) return this.props.children;
    return (
      <div className="p-4">
        <Alert severity="error">
          <AlertTitle>
            This {this.props.entityLabel.toLowerCase()} cannot be shown here
          </AlertTitle>
          {error.message}
        </Alert>
      </div>
    );
  }
}

import { DialogActions, DialogContent } from "../ui/Dialog";

import { useCreateDialog } from "./context/CreateDialogContext";
import PageContainer, { PageContainerProps } from "./PageContainer";

/**
 * Outer container of a create page. As a route it is a regular PageContainer;
 * inside the global Create dialog it becomes the dialog's scrolling content
 * with the bottom actions as the dialog footer (the dialog header holds the
 * entity type picker, so the title is left out).
 */
export default function CreatePageContainer(props: PageContainerProps) {
  const dialog = useCreateDialog();

  if (!dialog) return <PageContainer {...props} />;

  return (
    <>
      <DialogContent dividers>
        <div className="flex min-w-0 flex-col items-center">
          {props.banner}
          {props.children}
        </div>
      </DialogContent>
      {props.bottomActions ? (
        <DialogActions className="justify-center gap-4 px-6 py-3">
          {props.bottomActions}
        </DialogActions>
      ) : null}
    </>
  );
}

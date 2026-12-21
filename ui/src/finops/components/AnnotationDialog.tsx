import { useEffect, useState } from "react";

import { useConfig } from "../../common";
import { CommonDialog } from "../../common/components/dialogs";
import { notify, notifyError } from "../../common/hooks/useNotification";
import { Button, TextField } from "../../ui";
import {
  CREATE_ANNOTATION_MUTATION,
  UPDATE_ANNOTATION_MUTATION,
} from "../graphql";
import { CostAnnotation } from "../types";

interface AnnotationForm {
  title: string;
  description: string;
  annotationDate: string;
}

const emptyForm = (): AnnotationForm => ({
  title: "",
  description: "",
  annotationDate: new Date().toLocaleDateString("sv-SE"),
});

export function AnnotationDialog({
  open,
  annotation,
  onClose,
  onSaved,
}: {
  open: boolean;
  annotation: CostAnnotation | null;
  onClose: () => void;
  onSaved: () => void;
}) {
  const { ikApi } = useConfig();
  const [form, setForm] = useState<AnnotationForm>(emptyForm);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (!open) return;
    setForm(
      annotation
        ? {
            title: annotation.title,
            description: annotation.description,
            annotationDate: annotation.annotationDate,
          }
        : emptyForm(),
    );
  }, [open, annotation]);

  const save = async () => {
    setSaving(true);
    try {
      const input = { ...form, title: form.title.trim() };
      if (annotation) {
        await ikApi.graphqlRequest(UPDATE_ANNOTATION_MUTATION, {
          id: annotation.id,
          input,
        });
      } else {
        await ikApi.graphqlRequest(CREATE_ANNOTATION_MUTATION, { input });
      }
      notify(annotation ? "Annotation updated" : "Annotation added", "success");
      onSaved();
    } catch (error) {
      notifyError(error);
    } finally {
      setSaving(false);
    }
  };

  return (
    <CommonDialog
      open={open}
      onClose={onClose}
      title={annotation ? "Edit annotation" : "New annotation"}
      content={
        <div className="flex flex-col gap-6 pt-2">
          <TextField
            label="Title"
            size="small"
            required
            placeholder="e.g. Rightsized production databases"
            value={form.title}
            onChange={(event) =>
              setForm({ ...form, title: event.target.value })
            }
          />
          <TextField
            label="Date"
            size="small"
            type="date"
            required
            className="w-48"
            value={form.annotationDate}
            onChange={(event) =>
              setForm({ ...form, annotationDate: event.target.value })
            }
          />
          <TextField
            label="Description"
            size="small"
            multiline
            minRows={3}
            value={form.description}
            onChange={(event) =>
              setForm({ ...form, description: event.target.value })
            }
          />
        </div>
      }
      actions={
        <Button
          variant="contained"
          onClick={save}
          loading={saving}
          disabled={!form.title.trim() || !form.annotationDate}
        >
          {annotation ? "Save" : "Create"}
        </Button>
      }
    />
  );
}

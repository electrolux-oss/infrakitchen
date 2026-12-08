import { useState } from "react";

import { LogLiveTail, PermissionWrapper } from "../../common";
import { CreateMenuButton } from "../../common/components/buttons/CreateMenuButton";
import { EntityRefreshButton } from "../../common/components/buttons/EntityRefreshButton";
import { EntityContainer } from "../../common/components/cards/EntityContainer";
import { entityIcons } from "../../common/components/entities/entityIcons";
import { useEntityPageId } from "../../common/components/entity_preview/EntityPreviewContext";
import { EntityStatusChip } from "../../common/components/labels/EntityStatusChip";
import {
  EntityProvider,
  useEntityProvider,
} from "../../common/context/EntityContext";
import {
  HeroAdjustmentsHorizontalIcon,
  HeroShareIcon,
  HeroTagIcon,
} from "../../icons";
import { Button, Label } from "../../ui";
import { TASK_QUEUE_STATUS_SELECTION } from "../../workers/graphql";
import { SourceCodeVersionContent } from "../components/SourceCodeVersionContent";
import { TemplateVersionReorderDialog } from "../components/TemplateVersionReorderDialog";
import { sourceCodeVersionCreateOptions } from "../createOptions";
import { GqlSourceCodeVersion, SCV_DETAIL_FIELDS } from "../graphql";

// Queue state is fetched with the entity in the same request
const PAGE_FIELDS = `${SCV_DETAIL_FIELDS}${TASK_QUEUE_STATUS_SELECTION}`;

export const SourceCodeVersionPage = () => {
  const source_code_version_id = useEntityPageId("source_code_version_id");

  return (
    <EntityProvider
      entity_name="sourceCodeVersion"
      entity_id={source_code_version_id || ""}
      entityFields={PAGE_FIELDS}
    >
      <SourceCodeVersionPageContent />
    </EntityProvider>
  );
};

const SourceCodeVersionPageContent = () => {
  const { entity, refreshEntity } = useEntityProvider();
  const sourceCodeVersion = entity as GqlSourceCodeVersion | undefined;
  const [dialogOpen, setDialogOpen] = useState(false);

  // The identifier ("repo/folder/:tag") is unwieldy as a heading; lead with the
  // template name and show the git ref and status next to it.
  const templateName = sourceCodeVersion?.template?.name;
  const gitRef =
    sourceCodeVersion?.sourceCodeVersion || sourceCodeVersion?.sourceCodeBranch;

  return (
    <>
      <EntityContainer
        title={templateName}
        titleIcon={entityIcons.source_code_version}
        titleAdornment={
          sourceCodeVersion && templateName ? (
            <>
              {gitRef && (
                <Label
                  label={gitRef}
                  size="large"
                  icon={
                    sourceCodeVersion.sourceCodeVersion ? (
                      <HeroTagIcon />
                    ) : (
                      <HeroShareIcon />
                    )
                  }
                />
              )}
              {sourceCodeVersion.status && (
                <EntityStatusChip status={sourceCodeVersion.status} />
              )}
            </>
          ) : undefined
        }
        actions={
          <>
            {sourceCodeVersion && (
              <CreateMenuButton
                options={sourceCodeVersionCreateOptions(sourceCodeVersion)}
              />
            )}
            {sourceCodeVersion?.template?.id ? (
              <PermissionWrapper
                requiredPermission="api:source_code_version"
                permissionAction="write"
              >
                <Button
                  startIcon={<HeroAdjustmentsHorizontalIcon />}
                  onClick={() => setDialogOpen(true)}
                >
                  Manage Versions
                </Button>
              </PermissionWrapper>
            ) : null}
            <EntityRefreshButton />
          </>
        }
      >
        <SourceCodeVersionContent />
        <LogLiveTail />
      </EntityContainer>
      {sourceCodeVersion?.template?.id ? (
        <TemplateVersionReorderDialog
          open={dialogOpen}
          templateId={sourceCodeVersion.template.id}
          templateName={sourceCodeVersion.template.name}
          onClose={() => setDialogOpen(false)}
          onSaved={() => refreshEntity?.()}
        />
      ) : null}
    </>
  );
};

SourceCodeVersionPage.path = "/source_code_versions/:source_code_version_id";

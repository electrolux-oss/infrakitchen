import { CreateMenuButton } from "../../common/components/buttons/CreateMenuButton";
import { EntityRefreshButton } from "../../common/components/buttons/EntityRefreshButton";
import { EntityContainer } from "../../common/components/cards/EntityContainer";
import { entityIcons } from "../../common/components/entities/entityIcons";
import { useEntityPageId } from "../../common/components/entity_preview/EntityPreviewContext";
import { EntityStatusChip, Label } from "../../common/components/labels";
import {
  EntityProvider,
  useEntityProvider,
} from "../../common/context/EntityContext";
import { TemplateContent } from "../components/TemplateContent";
import { templateCreateOptions } from "../createOptions";
import { TEMPLATE_DETAIL_FIELDS } from "../graphql";

export const TemplatePage = () => {
  const template_id = useEntityPageId("template_id");

  return (
    <EntityProvider
      entity_name="template"
      entity_id={template_id || ""}
      entityFields={TEMPLATE_DETAIL_FIELDS}
    >
      <TemplatePageContent />
    </EntityProvider>
  );
};

const TemplatePageContent = () => {
  const { entity } = useEntityProvider();

  return (
    <EntityContainer
      titleIcon={entityIcons.template}
      titleAdornment={
        entity?.abstract || entity?.policyRestricted ? (
          <>
            {entity?.abstract && <Label tone="info" label="ABSTRACT" />}
            {entity?.policyRestricted && (
              <Label tone="warning" label="POLICY RESTRICTED" />
            )}
            <EntityStatusChip status={entity.status} state={entity.state} />
          </>
        ) : undefined
      }
      actions={
        <>
          {entity && (
            <CreateMenuButton options={templateCreateOptions(entity)} />
          )}
          <EntityRefreshButton />
        </>
      }
    >
      <TemplateContent />
    </EntityContainer>
  );
};

TemplatePage.path = "/templates/:template_id/:tab?";

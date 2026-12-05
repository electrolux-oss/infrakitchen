import { useEffect, useState } from "react";

import { useConfig } from "../../common";
import { BaseCard } from "../../common/components/cards/BaseCard";
import { PRODUCT_NAME } from "../../common/context/ConfigContext";
import { notify, notifyError } from "../../common/hooks/useNotification";
import { Button, InputAdornment, TextField } from "../../ui";
import {
  GENERAL_SETTINGS_QUERY,
  UPDATE_GENERAL_SETTINGS_MUTATION,
} from "../graphql";

interface GeneralSettings {
  platformNameSuffix: string;
}

// the same limit as the server
const MAX_PLATFORM_NAME_SUFFIX_LENGTH = 50;

// the same as the server: InfraKitchen always stays, before the suffix if there is one
const withProductName = (suffix: string) =>
  suffix ? `${PRODUCT_NAME} ${suffix}` : PRODUCT_NAME;

export const GeneralSettingsSection = () => {
  const { ikApi, refreshGlobalConfig, setPlatformNamePreview } = useConfig();
  const [saved, setSaved] = useState("");
  const [suffix, setSuffix] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const load = async () => {
      try {
        const result = await ikApi.graphqlRequest<{
          generalSettings: GeneralSettings;
        }>(GENERAL_SETTINGS_QUERY);
        setSaved(result.generalSettings.platformNameSuffix);
        setSuffix(result.generalSettings.platformNameSuffix);
      } catch (error: any) {
        notifyError(error);
      } finally {
        setLoading(false);
      }
    };
    load();
  }, [ikApi]);

  const trimmed = suffix.trim();
  const valid = trimmed.length <= MAX_PLATFORM_NAME_SUFFIX_LENGTH;
  const changed = trimmed !== saved;
  const platformName = withProductName(trimmed);

  // preview the unsaved name in the header and the browser tab while typing; leaving the page drops it
  useEffect(() => {
    setPlatformNamePreview?.(changed && valid ? platformName : null);
  }, [changed, valid, platformName, setPlatformNamePreview]);
  useEffect(
    () => () => setPlatformNamePreview?.(null),
    [setPlatformNamePreview],
  );

  const handleSave = async () => {
    try {
      setLoading(true);
      const result = await ikApi.graphqlRequest<{
        updateGeneralSettings: GeneralSettings;
      }>(UPDATE_GENERAL_SETTINGS_MUTATION, {
        input: { platformNameSuffix: trimmed },
      });
      setSaved(result.updateGeneralSettings.platformNameSuffix);
      setSuffix(result.updateGeneralSettings.platformNameSuffix);
      await refreshGlobalConfig?.();
      notify("General settings updated successfully", "success");
    } catch (error: any) {
      notifyError(error);
    } finally {
      setLoading(false);
    }
  };

  return (
    <BaseCard
      name="General"
      description="General settings for this platform."
      className="mt-8"
      actions={
        <Button
          variant="contained"
          size="medium"
          onClick={handleSave}
          disabled={loading || !changed || !valid}
        >
          Save
        </Button>
      }
    >
      <div className="col-span-full flex flex-col gap-3">
        <TextField
          label="Platform name suffix"
          value={suffix}
          placeholder="Acme"
          disabled={loading}
          error={!valid}
          helperText={
            valid
              ? `The header and the browser tab title show "${platformName}". ${PRODUCT_NAME} always stays; leave this empty to show only ${PRODUCT_NAME}.`
              : `Use at most ${MAX_PLATFORM_NAME_SUFFIX_LENGTH} characters.`
          }
          startAdornment={
            <InputAdornment position="start">
              <span className="text-body2 text-fg-muted">{PRODUCT_NAME}</span>
            </InputAdornment>
          }
          onChange={(event) => setSuffix(event.target.value)}
        />
      </div>
    </BaseCard>
  );
};

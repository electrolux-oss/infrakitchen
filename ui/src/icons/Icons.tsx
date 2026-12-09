import React from "react";

import { Icon } from "@iconify/react";
import deviconOpentofuData from "@iconify-icons/devicon/opentofu";
import deviconPlainAwsData from "@iconify-icons/devicon-plain/amazonwebservices";
import deviconPlainAzureData from "@iconify-icons/devicon-plain/azure";
import deviconPlainGitData from "@iconify-icons/devicon-plain/git";
import deviconPlainGitlabData from "@iconify-icons/devicon-plain/gitlab";
import deviconPlainGoogleData from "@iconify-icons/devicon-plain/google";
import deviconPlainGooglecloudData from "@iconify-icons/devicon-plain/googlecloud";
import deviconPlainMongodbData from "@iconify-icons/devicon-plain/mongodb";
import deviconPlainPostgresqlData from "@iconify-icons/devicon-plain/postgresql";
import deviconPlainSlackData from "@iconify-icons/devicon-plain/slack";
import simpleIconsAnthropicData from "@iconify-icons/simple-icons/anthropic";
import simpleIconsBitbucketData from "@iconify-icons/simple-icons/bitbucket";
import simpleIconsCloudflareData from "@iconify-icons/simple-icons/cloudflare";
import simpleIconsDatadogData from "@iconify-icons/simple-icons/datadog";
import simpleIconsGithubData from "@iconify-icons/simple-icons/github";
import simpleIconsGoogleGeminiData from "@iconify-icons/simple-icons/googlegemini";
import simpleIconsKubernetesData from "@iconify-icons/simple-icons/kubernetes";
import simpleIconsMicrosoftData from "@iconify-icons/simple-icons/microsoft";
import simpleIconsOpentofuData from "@iconify-icons/simple-icons/opentofu";

import {
  HeroCloudIcon,
  HeroCpuChipIcon,
  HeroUserCircleIcon,
} from "./heroicons";

// Brand and provider icons take Iconify's props (width/height/color/className/style).
export type IconProps = Omit<React.ComponentProps<typeof Icon>, "icon">;

export const AwsIcon: React.FC<IconProps> = (props) => (
  <Icon icon={deviconPlainAwsData} ssr {...props} />
);

export const AzureIcon: React.FC<IconProps> = (props) => (
  <Icon icon={deviconPlainAzureData} ssr {...props} />
);

export const MicrosoftIcon: React.FC<IconProps> = (props) => (
  <Icon icon={simpleIconsMicrosoftData} ssr {...props} />
);

export const GoogleCloudIcon: React.FC<IconProps> = (props) => (
  <Icon icon={deviconPlainGooglecloudData} ssr {...props} />
);

export const GoogleIcon: React.FC<IconProps> = (props) => (
  <Icon icon={deviconPlainGoogleData} ssr {...props} />
);

export const GitHubIcon: React.FC<IconProps> = (props) => (
  <Icon icon={simpleIconsGithubData} ssr {...props} />
);

export const GitLabIcon: React.FC<IconProps> = (props) => (
  <Icon icon={deviconPlainGitlabData} ssr {...props} />
);

// Not in the pinned @iconify-icons/simple-icons snapshot; path from simple-icons.
const simpleIconsBackstageData = {
  body: '<path d="M19.5188 9.3003a4.5194 4.5194 0 0 0 .7533-.5808 7.0485 7.0485 0 0 0 .1289-.1288 4.6555 4.6555 0 0 0 .4441-.5254 3.5672 3.5672 0 0 0 .354-.6032 2.721 2.721 0 0 0 .2436-.9185c.0835-1.086-.56-2.166-1.995-3.0369L13.6692 0 6.9335 6.454 2.548 10.6558l6.0826 3.6916a6.25 6.25 0 0 0 3.2351.919c1.3958 0 2.7333-.4928 3.7201-1.4388 1.0732-1.0283 1.4294-2.3591.7674-3.4653a2.7568 2.7568 0 0 0-.3809-.4968 4.9944 4.9944 0 0 0 1.0821.1204h.0084a4.7653 4.7653 0 0 0 1.7363-.3243 4.53 4.53 0 0 0 .7197-.3613Zm-5.6317 3.35c-1.0821 1.0367-2.8229 1.189-4.24.3304l-4.2085-2.5546 3.7779-3.6204 4.2796 2.5977c1.542.9348 1.4574 2.2247.391 3.2469zm.5001-4.6051-3.957-2.4023 3.6075-3.4585 3.8854 2.358c1.4529.8804 1.6416 2.0723.591 3.0805a3.3992 3.3992 0 0 1-4.1269.4223Zm1.6725 10.6418c-1.0961 1.0501-2.586 1.6293-4.194 1.6293a6.93 6.93 0 0 1-3.5902-1.0194L2.548 15.8238v1.3817l6.0826 3.6916a6.2506 6.2506 0 0 0 3.2351.9197c1.3958 0 2.7333-.4935 3.7201-1.439.7214-.691 1.1202-1.5195 1.1023-2.3237v-.1003a4.888 4.888 0 0 1-.6284.7354zm0-2.1844c-1.0961 1.0502-2.586 1.6287-4.194 1.6287a6.9345 6.9345 0 0 1-3.5902-1.0188L2.548 13.64v1.3824l6.0826 3.6915a6.2506 6.2506 0 0 0 3.2351.9197c1.3958 0 2.7333-.4934 3.7201-1.4389.7214-.6911 1.1202-1.5195 1.1023-2.3244v-.0997a4.888 4.888 0 0 1-.6284.7354zm0-2.1844c-1.0961 1.0508-2.586 1.6293-4.194 1.6293a6.9345 6.9345 0 0 1-3.5902-1.0188l-5.7275-3.472v1.3823l6.0826 3.6916a6.25 6.25 0 0 0 3.2351.9191c1.3958 0 2.7333-.4929 3.7201-1.4383.7214-.6917 1.1202-1.5195 1.1023-2.3244v-.102a4.8218 4.8218 0 0 1-.6284.7371zm4.688 1.4417a5.2733 5.2733 0 0 1-3.3718 1.4484v1.4988a4.5704 4.5704 0 0 0 2.898-1.253c.784-.7493 1.184-1.5743 1.1761-2.3882v-.1226a5.3164 5.3164 0 0 1-.7023.8205zm-4.688 5.1086c-1.0961 1.0508-2.586 1.6293-4.194 1.6293a6.93 6.93 0 0 1-3.5902-1.0193L2.548 18.007v1.3823l6.0826 3.691A6.2506 6.2506 0 0 0 11.8657 24c1.3958 0 2.7333-.4929 3.7201-1.4389.7214-.6911 1.1202-1.5195 1.1023-2.3238v-.1003a4.833 4.833 0 0 1-.6284.7354zM20.863 9.0987c-.038.0386-.0756.0773-.1148.1154a5.2856 5.2856 0 0 1-.596.4845 5.1165 5.1165 0 0 1-.6496.392 5.2946 5.2946 0 0 1-1.4697.4879 5.4716 5.4716 0 0 1-.7931.088 3.07 3.07 0 0 1 .07.2744 2.9836 2.9836 0 0 1 .0638.672v.5411h.0032a4.7277 4.7277 0 0 0 1.4198-.3108 4.5368 4.5368 0 0 0 1.478-.9421c.0449-.043.084-.0874.1267-.131a4.5972 4.5972 0 0 0 .4441-.5254 3.5712 3.5712 0 0 0 .354-.6016 2.7193 2.7193 0 0 0 .242-.9213c.0046-.0689.0111-.1384.0106-.2073v-.1131q-.0605.0863-.126.173a5.4178 5.4178 0 0 1-.4627.5243zm0 4.3643c-.0386.0392-.0733.079-.112.1176a5.276 5.276 0 0 1-3.3717 1.4484v1.4938a4.5704 4.5704 0 0 0 2.8979-1.253 4.1172 4.1172 0 0 0 .9219-1.2602 2.7198 2.7198 0 0 0 .242-.9208c.0047-.0694.0111-.1383.0106-.2078v-.1226c-.0414.06-.0818.1204-.1272.1798a5.359 5.359 0 0 1-.4615.5248zm0-2.1844c-.0386.0392-.0733.079-.112.1176a5.219 5.219 0 0 1-.5954.4845 5.1321 5.1321 0 0 1-.6513.392 5.3472 5.3472 0 0 1-2.125.5702v1.4955a4.5732 4.5732 0 0 0 2.8979-1.253c.0448-.0431.084-.0873.1266-.131a4.5972 4.5972 0 0 0 .4441-.5254 3.5712 3.5712 0 0 0 .3512-.6026 2.7198 2.7198 0 0 0 .242-.9208c.0047-.0694.0111-.139.0106-.2078v-.1232c-.0414.0604-.0818.121-.1272.1803a5.359 5.359 0 0 1-.4615.5248z"/>',
  width: 24,
  height: 24,
};

export const BackstageIcon: React.FC<IconProps> = (props) => (
  <Icon icon={simpleIconsBackstageData} ssr {...props} />
);

export const KubernetesIcon: React.FC<IconProps> = (props) => (
  <Icon icon={simpleIconsKubernetesData} ssr {...props} />
);

export const BitbucketIcon: React.FC<IconProps> = (props) => (
  <Icon icon={simpleIconsBitbucketData} ssr {...props} />
);

export const GitIcon: React.FC<IconProps> = (props) => (
  <Icon icon={deviconPlainGitData} ssr {...props} />
);

export const MongoDBIcon: React.FC<IconProps> = (props) => (
  <Icon icon={deviconPlainMongodbData} ssr {...props} />
);

export const PostgreSQLIcon: React.FC<IconProps> = (props) => (
  <Icon icon={deviconPlainPostgresqlData} ssr {...props} />
);

export const DatadogIcon: React.FC<IconProps> = (props) => (
  <Icon icon={simpleIconsDatadogData} ssr {...props} />
);

export const CloudflareIcon: React.FC<IconProps> = (props) => (
  <Icon icon={simpleIconsCloudflareData} ssr {...props} />
);

export const AnthropicIcon: React.FC<IconProps> = (props) => (
  <Icon icon={simpleIconsAnthropicData} ssr {...props} />
);

export const GeminiIcon: React.FC<IconProps> = (props) => (
  <Icon icon={simpleIconsGoogleGeminiData} ssr {...props} />
);

// llama.cpp has no logo in the icon sets
export const LlamaCppIcon: React.FC<IconProps> = ({
  className,
  style,
  width,
  height,
}) => (
  <HeroCpuChipIcon
    className={className}
    style={style}
    width={width}
    height={height}
  />
);

export const OpenTofuIcon: React.FC<IconProps> = (props) => (
  <Icon icon={simpleIconsOpentofuData} ssr {...props} />
);

// Full-colour logo; OpenTofuIcon above is monochrome.
export const openTofuColorIconData = deviconOpentofuData;

export const OpenTofuColorIcon: React.FC<IconProps> = (props) => (
  <Icon icon={openTofuColorIconData} ssr {...props} />
);

export const SlackIcon: React.FC<IconProps> = (props) => (
  <Icon icon={deviconPlainSlackData} ssr {...props} />
);

const providerIcons = new Map<string, React.ElementType>([
  ["aws", AwsIcon],
  ["azure", AzureIcon],
  ["azurerm", AzureIcon],
  ["azure_devops", AzureIcon],
  ["azure_devops_ssh", AzureIcon],
  ["microsoft", MicrosoftIcon],
  ["github", GitHubIcon],
  ["github_ssh", GitHubIcon],
  ["google", GoogleIcon],
  ["gitlab", GitLabIcon],
  ["backstage", BackstageIcon],
  ["bitbucket", BitbucketIcon],
  ["bitbucket_ssh", BitbucketIcon],
  ["git_public", GitIcon],
  ["gcp", GoogleCloudIcon],
  ["mongodb_atlas", MongoDBIcon],
  ["datadog", DatadogIcon],
  ["cloudflare", CloudflareIcon],
  ["postgresql", PostgreSQLIcon],
  ["opentofu", OpenTofuIcon],
  ["kubernetes", KubernetesIcon],
  ["slack", SlackIcon],
  ["aws_ecr", AwsIcon],
  ["anthropic", AnthropicIcon],
  ["gemini", GeminiIcon],
  ["llamacpp", LlamaCppIcon],
  ["guest", HeroUserCircleIcon],
]);

export const getProviderIcon = (type: string | undefined) => {
  if (providerIcons.has(type as string)) {
    return providerIcons.get(type as string) as any;
  }

  return HeroCloudIcon as any;
};

export const IconField = (type: string | undefined, size?: number) => {
  const LabelIcon: any = getProviderIcon(type);
  const sizeProps = size ? { width: size, height: size } : {};
  return <LabelIcon {...sizeProps} />;
};

/**
 * Provider icon rendered at a fixed size inside a non-shrinking wrapper.
 * Use inside flex rows/table cells: flexbox cannot rescale or squeeze the SVG,
 * so the icon renders identically in every row regardless of content length.
 */
export const ProviderIcon: React.FC<{
  provider?: string;
  size?: number;
}> = ({ provider, size = 18 }) => (
  <span
    className="inline-flex shrink-0 items-center justify-center leading-[0] [&_svg]:size-[var(--icon-size)] [&_svg]:shrink-0"
    style={{ "--icon-size": `${size}px` } as React.CSSProperties}
    aria-hidden
  >
    {IconField(provider, size)}
  </span>
);

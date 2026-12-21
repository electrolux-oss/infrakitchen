import { useNavigate, useParams } from "react-router";

import PageContainer from "../../common/PageContainer";
import { HeroCurrencyDollarIcon } from "../../icons";
import { Tab, Tabs } from "../../ui";
import { Annotations } from "../components/Annotations";
import { Budgets } from "../components/Budgets";
import { CostOverview } from "../components/CostOverview";
import { CostSources } from "../components/CostSources";

const TABS = [
  { value: "overview", label: "Overview" },
  { value: "budgets", label: "Budgets" },
  { value: "annotations", label: "Annotations" },
  { value: "sources", label: "Sources" },
];

export const FinopsPage = () => {
  const { tab = "overview" } = useParams();
  const navigate = useNavigate();
  const current = TABS.some((item) => item.value === tab) ? tab : "overview";

  return (
    <PageContainer
      title="Costs"
      icon={<HeroCurrencyDollarIcon />}
      description="Cloud costs synced from your integrations' billing APIs."
    >
      <div className="flex w-full flex-col gap-4">
        <Tabs
          value={current}
          onChange={(_, value: string) => navigate(`/finops/${value}`)}
        >
          {TABS.map((item) => (
            <Tab key={item.value} value={item.value} label={item.label} />
          ))}
        </Tabs>
        {current === "overview" ? <CostOverview /> : null}
        {current === "budgets" ? <Budgets /> : null}
        {current === "annotations" ? <Annotations /> : null}
        {current === "sources" ? <CostSources /> : null}
      </div>
    </PageContainer>
  );
};

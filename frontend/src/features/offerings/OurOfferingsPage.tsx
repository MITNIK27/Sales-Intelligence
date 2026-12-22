import { useSearchParams } from "react-router-dom";

import { PageHeader } from "@/components/PageHeader";
import { Tabs } from "@/components/Tabs";
import { DocumentsSection } from "@/features/offerings/DocumentsSection";
import { InternalSearch } from "@/features/offerings/search/InternalSearch";
import { WebsiteOfferingsSection } from "@/features/offerings/WebsiteOfferingsSection";
import {
  OFFERINGS_LABEL,
  OFFERINGS_TAGLINE,
  type OfferingsTab,
  offeringsTab,
} from "@/lib/offerings";

const TABS: { id: OfferingsTab; label: string }[] = [
  { id: "documents", label: "Documents" },
  { id: "website", label: "Website offerings" },
];

// Everything we know about what we sell, under one roof: a search over it at the top, then our
// documents and the offerings read from the website, each in its own tab. The chosen tab is kept in the address (?tab=), so old links and
// citations land on the right one.
export function OurOfferingsPage() {
  const [params, setParams] = useSearchParams();
  const tab = offeringsTab(params.get("tab"));

  function selectTab(next: OfferingsTab) {
    // A document left open belongs to the documents tab only.
    setParams({ tab: next }, { replace: true });
  }

  return (
    <div>
      <PageHeader title={OFFERINGS_LABEL} description={OFFERINGS_TAGLINE} />

      <InternalSearch />

      <Tabs
        tabs={TABS}
        active={tab}
        onChange={selectTab}
        label="Our offerings"
      />
      {tab === "documents" ? <DocumentsSection /> : <WebsiteOfferingsSection />}
    </div>
  );
}

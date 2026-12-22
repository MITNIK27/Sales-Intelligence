import { useSearchParams } from "react-router-dom";

import { SearchBox, useListSearch } from "@/components/ListSearch";
import { PageHeader } from "@/components/PageHeader";
import { Tabs } from "@/components/Tabs";
import { DocumentsSection } from "@/features/offerings/DocumentsSection";
import { OfferingsSearchResults } from "@/features/offerings/OfferingsSearchResults";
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

// Everything we know about what we sell, under one roof: "Ask what we can offer" at the top, then
// our documents and the offerings read from the website, each in its own tab. The chosen tab is
// kept in the address (?tab=), so old links and citations land on the right one. The search in the
// header finds documents, services and products at once; while it has words in it, the results
// take the place of the tabs.
export function OurOfferingsPage() {
  const [params, setParams] = useSearchParams();
  const tab = offeringsTab(params.get("tab"));
  const search = useListSearch();

  function selectTab(next: OfferingsTab) {
    // A document left open belongs to the documents tab only.
    setParams({ tab: next }, { replace: true });
  }

  return (
    <div>
      <PageHeader
        title={OFFERINGS_LABEL}
        description={OFFERINGS_TAGLINE}
        action={
          <SearchBox
            search={search}
            label="Search our offerings"
            placeholder="Documents, services and products"
          />
        }
      />

      <InternalSearch />

      {search.query ? (
        <OfferingsSearchResults query={search.query} onClear={search.close} />
      ) : (
        <>
          <Tabs
            tabs={TABS}
            active={tab}
            onChange={selectTab}
            label="Our offerings"
          />
          {tab === "documents" ? (
            <DocumentsSection />
          ) : (
            <WebsiteOfferingsSection />
          )}
        </>
      )}
    </div>
  );
}

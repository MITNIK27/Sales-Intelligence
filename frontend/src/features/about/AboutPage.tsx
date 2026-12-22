import {
  ArrowRight,
  ArrowUpRight,
  BadgeCheck,
  Check,
  CheckCircle2,
  ChevronDown,
  Coins,
  Eye,
  Gavel,
  Lightbulb,
  Mail,
  MailCheck,
  MessageCircleQuestion,
  Mic,
  Package,
  PenLine,
  Radar,
  Reply,
  ScanSearch,
  Search,
  Send,
  ShieldCheck,
  Sparkles,
  UserCheck,
  Waypoints,
  X,
  type LucideIcon,
} from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import { Link, useSearchParams } from "react-router-dom";

import { apiPost } from "@/api/client";
import { useAuth } from "@/auth/AuthProvider";
import { FlowSteps } from "@/components/FlowSteps";
import {
  APPROVAL_LOOP,
  EVERYWHERE,
  INTRO,
  LEARNING_LOOP,
  PAGES,
  PITCH_CHAIN,
  PRINCIPLES,
  rolesVisibleTo,
  WORKFLOW,
  type PageGroup,
  type PageGuide,
} from "@/features/about/aboutContent";
import { markShownInThisTab, safeNext } from "@/features/about/firstVisit";
import { StylePrecedence } from "@/features/writing/StylePrecedence";
import { NAV_GROUPS } from "@/lib/nav";
import { PAGE_SCROLL_ID } from "@/lib/pageScroll";
import { cn } from "@/lib/utils";

const SECTIONS = [
  { id: "journey", label: "The journey" },
  { id: "pitch", label: "The pitch" },
  { id: "in-charge", label: "You decide" },
  { id: "voice", label: "Your voice" },
  { id: "pages", label: "Every page" },
  { id: "roles", label: "Roles" },
] as const;

type SectionId = (typeof SECTIONS)[number]["id"];

const WORKFLOW_ICONS: LucideIcon[] = [
  Search,
  Gavel,
  UserCheck,
  Waypoints,
  Mail,
  Reply,
];
const PITCH_ICONS: LucideIcon[] = [
  Radar,
  Lightbulb,
  Package,
  BadgeCheck,
  MessageCircleQuestion,
];
const APPROVAL_ICONS: LucideIcon[] = [Sparkles, Eye, Gavel, CheckCircle2];
const PRINCIPLE_ICONS: LucideIcon[] = [Gavel, MailCheck, ShieldCheck, Coins];
const LEARNING_ICONS: LucideIcon[] = [Sparkles, Send, ScanSearch, Check];
const EVERYWHERE_ICONS: LucideIcon[] = [Search, Mic, MessageCircleQuestion];

// The sidebar's icon for a page, so the guide and the menu look the same.
function iconFor(page: PageGuide): LucideIcon {
  if (!page.to) return PenLine;
  return (
    NAV_GROUPS.flatMap((g) => g.items).find((i) => i.to === page.to)?.icon ??
    PenLine
  );
}

function scrollToSection(id: string) {
  const el = document.getElementById(id);
  if (!el) return;
  const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  el.scrollIntoView({ behavior: reduce ? "auto" : "smooth", block: "start" });
}

// Which section is being read, for the bar at the top: the last one whose heading has passed the
// top of the page (under the bar), or the last section once the page is scrolled to the end. The
// page scrolls inside the app's panel, not the window, so that panel is what is watched.
function useActiveSection(): SectionId {
  const [active, setActive] = useState<SectionId>(SECTIONS[0].id);
  useEffect(() => {
    const panel = document.getElementById(PAGE_SCROLL_ID);
    if (!panel) return;
    const update = () => {
      const line = panel.getBoundingClientRect().top + 120;
      let current: SectionId = SECTIONS[0].id;
      for (const s of SECTIONS) {
        const el = document.getElementById(s.id);
        if (el && el.getBoundingClientRect().top <= line) current = s.id;
      }
      if (panel.scrollTop + panel.clientHeight >= panel.scrollHeight - 4)
        current = SECTIONS[SECTIONS.length - 1].id;
      setActive(current);
    };
    update();
    panel.addEventListener("scroll", update, { passive: true });
    return () => panel.removeEventListener("scroll", update);
  }, []);
  return active;
}

function SectionNav({ active }: { active: SectionId }) {
  return (
    <nav
      aria-label="Sections of this page"
      className="sticky top-0 z-20 -mx-8 mb-2 border-b border-border bg-background px-8"
    >
      <ol className="flex gap-1 overflow-x-auto py-2">
        {SECTIONS.map((s, i) => {
          const current = s.id === active;
          return (
            <li key={s.id} className="shrink-0">
              <button
                type="button"
                aria-current={current ? "true" : undefined}
                onClick={() => scrollToSection(s.id)}
                className={cn(
                  "flex items-center gap-2 px-4 py-2 text-sm font-medium transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring",
                  current
                    ? "bg-card text-primary-text"
                    : "text-muted-foreground hover:bg-card hover:text-foreground",
                )}
              >
                <span
                  aria-hidden="true"
                  className={cn(
                    "text-xs font-bold tabular-nums",
                    current ? "text-primary-text" : "text-muted-foreground/70",
                  )}
                >
                  {String(i + 1).padStart(2, "0")}
                </span>
                {s.label}
              </button>
            </li>
          );
        })}
      </ol>
    </nav>
  );
}

function Section({
  id,
  number,
  eyebrow,
  title,
  lead,
  children,
}: {
  id: SectionId;
  number: number;
  eyebrow: string;
  title: string;
  lead: ReactNode;
  children: ReactNode;
}) {
  return (
    <section
      id={id}
      aria-labelledby={`${id}-title`}
      className="scroll-mt-20 border-b border-border py-10 last:border-b-0"
    >
      <header className="mb-6">
        <p className="flex items-center gap-3 text-xs font-semibold uppercase tracking-widest text-primary-text">
          <span className="tabular-nums">
            {String(number).padStart(2, "0")}
          </span>
          <span aria-hidden="true" className="h-px w-8 bg-primary" />
          {eyebrow}
        </p>
        <h2
          id={`${id}-title`}
          className="mt-3 text-3xl font-bold leading-tight"
        >
          {title}
        </h2>
        <p className="mt-2 text-base text-muted-foreground">{lead}</p>
      </header>
      {children}
    </section>
  );
}

// A page named in the journey: its sidebar icon and name, opening the page. Styled as a small
// button so it reads as a way to go there.
function PageLink({ title }: { title: string }) {
  const page = PAGES.find((p) => p.title === title);
  if (!page?.to) return null;
  const Icon = iconFor(page);
  return (
    <Link
      to={page.to}
      className="flex items-center gap-2 border border-border px-2 py-1 font-medium text-foreground transition-colors hover:border-primary hover:text-primary-text"
    >
      <Icon className="size-3.5 shrink-0" aria-hidden="true" />
      {title}
    </Link>
  );
}

// A plain label for where a link of the pitch comes from. Not a link: muted, with a dot.
function SourceTag({ children }: { children: ReactNode }) {
  return (
    <span className="inline-flex items-center gap-2 bg-muted px-2 py-1 font-semibold text-muted-foreground">
      <span aria-hidden="true" className="size-2 bg-muted-foreground" />
      {children}
    </span>
  );
}

function Hero() {
  const stats: [string, string][] = [
    [String(WORKFLOW.length), "steps from a market to a sent email"],
    [String(PITCH_CHAIN.length), "links in every pitch, each with its source"],
    ["0", "emails sent without you: you send them yourself"],
  ];
  return (
    <section className="grid gap-10 bg-sidebar p-10 text-white lg:grid-cols-12">
      <div className="lg:col-span-7">
        <p className="flex items-center gap-3 text-xs font-semibold uppercase tracking-widest text-sidebar-foreground">
          <span aria-hidden="true" className="size-2 bg-primary" />
          About SI · Sales Intelligence
        </p>
        <h1 className="mt-4 text-4xl font-bold leading-tight">
          From the market you want to an email worth reading.
        </h1>
        <p className="mt-4 max-w-2xl text-base leading-relaxed text-sidebar-foreground">
          {INTRO}
        </p>
        <div className="mt-8 flex flex-wrap gap-3">
          <Link
            to="/market-discovery"
            className="inline-flex h-10 items-center gap-2 bg-primary px-5 text-base font-semibold text-primary-foreground hover:bg-primary-hover"
          >
            Find companies
            <ArrowRight className="size-4" aria-hidden="true" />
          </Link>
          <Link
            to="/profile/writing"
            className="inline-flex h-10 items-center gap-2 border border-sidebar-foreground/50 px-5 text-base font-semibold text-white hover:border-white hover:bg-sidebar-accent"
          >
            <PenLine className="size-4" aria-hidden="true" />
            Set my writing style
          </Link>
        </div>
      </div>
      <ul className="grid content-center gap-px bg-sidebar-accent lg:col-span-5">
        {stats.map(([value, label]) => (
          <li
            key={label}
            className="flex items-center gap-6 bg-sidebar px-6 py-5"
          >
            <span className="w-12 text-5xl font-bold tabular-nums text-white">
              {value}
            </span>
            <span className="text-sm text-sidebar-foreground">{label}</span>
          </li>
        ))}
      </ul>
    </section>
  );
}

// One page as a tile, built like the dashboard's: white and bordered. Its name opens the page
// (arrow at the top right, crimson edge on hover); "How to use it" opens its steps and tip in place.
function PageTile({ page }: { page: PageGuide }) {
  const Icon = iconFor(page);
  const to = page.to ?? page.opensAt;
  const head = (
    <>
      {to && (
        <ArrowUpRight
          className="absolute right-4 top-4 size-4 text-primary-text"
          aria-hidden="true"
        />
      )}
      <span
        aria-hidden="true"
        className="grid size-9 place-items-center bg-accent text-primary-text"
      >
        <Icon className="size-5" />
      </span>
      <div>
        <h4 className="pr-6 text-base font-semibold">{page.title}</h4>
        <p className="mt-1 text-sm text-muted-foreground">{page.what}</p>
      </div>
    </>
  );
  return (
    <div className="flex h-full flex-col border border-border bg-card transition-colors duration-200 has-[a:hover]:border-primary">
      {to ? (
        <Link
          to={to}
          className="relative flex flex-col gap-3 p-5 pb-3 hover:bg-primary/5 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-primary"
        >
          {head}
        </Link>
      ) : (
        <div className="relative flex flex-col gap-3 p-5 pb-3">{head}</div>
      )}
      <details className="group/how mx-5 border-t border-border">
        <summary className="flex cursor-pointer list-none items-center justify-between gap-2 py-2.5 text-sm font-semibold text-primary-text hover:underline focus-visible:outline-2 focus-visible:outline-primary [&::-webkit-details-marker]:hidden">
          How to use it
          <ChevronDown
            className="size-4 transition-transform group-open/how:rotate-180 motion-reduce:transition-none"
            aria-hidden="true"
          />
        </summary>
        <ol className="mb-3 flex list-decimal flex-col gap-2 pl-5 text-sm leading-relaxed text-muted-foreground">
          {page.how.map((step) => (
            <li key={step}>{step}</li>
          ))}
        </ol>
        {page.tip && (
          <p className="mb-3 flex gap-2 bg-muted px-3 py-2 text-xs leading-relaxed text-muted-foreground">
            <Lightbulb
              className="mt-px size-3.5 shrink-0 text-primary-text"
              aria-hidden="true"
            />
            {page.tip}
          </p>
        )}
      </details>
      <p className="mx-5 mt-auto border-t border-border py-3 text-sm">
        <span className="text-muted-foreground">You get </span>
        {page.gets.charAt(0).toLowerCase() + page.gets.slice(1)}
      </p>
      {page.where && (
        <p className="mx-5 -mt-1 pb-3 text-xs text-muted-foreground">
          Find it: {page.where}
        </p>
      )}
    </div>
  );
}

const QUICK_STARTS: { label: string; to: string }[] = [
  { label: "Ask what we can offer", to: "/offerings" },
  { label: "Find companies", to: "/market-discovery" },
  { label: "Check one company", to: "/qualification/check" },
];

// The welcome on a person's first visit, above the guide. Shown once: the server records it as
// soon as it appears. Plain card, crimson edge, no gradient or glow.
function Welcome({
  name,
  next,
  onClose,
}: {
  name: string | null;
  next: string | null;
  onClose: () => void;
}) {
  return (
    <section
      aria-labelledby="welcome-title"
      className="relative mb-6 border border-border border-l-4 border-l-primary bg-card p-6"
    >
      <button
        type="button"
        onClick={onClose}
        aria-label="Close the welcome"
        title="Close"
        className="absolute right-3 top-3 flex size-8 items-center justify-center text-muted-foreground hover:bg-muted hover:text-foreground focus-visible:outline-2 focus-visible:outline-primary"
      >
        <X className="size-4" aria-hidden="true" />
      </button>
      <h2 id="welcome-title" className="pr-10 text-2xl font-bold">
        Welcome to Sales Intelligence{name ? `, ${name}` : ""}.
      </h2>
      <p className="mt-2 max-w-3xl text-base leading-relaxed text-muted-foreground">
        Start here: a few minutes on how SI works, the reasons behind every
        email, and what each page is for. You will see this welcome only once.
        The guide stays under About SI at the bottom of the menu.
      </p>
      <div className="mt-5 flex flex-wrap items-center gap-3">
        <button
          type="button"
          onClick={() => scrollToSection("journey")}
          className="inline-flex h-10 items-center gap-2 bg-primary px-5 text-base font-semibold text-primary-foreground hover:bg-primary-hover focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary"
        >
          Read the guide
          <ArrowRight className="size-4" aria-hidden="true" />
        </button>
        <Link
          to={next ?? "/"}
          className="inline-flex h-10 items-center gap-2 border border-border px-5 text-base font-semibold hover:border-primary hover:text-primary-text"
        >
          {next ? "Continue where I was going" : "Go to the dashboard"}
        </Link>
      </div>
      <p className="mt-5 flex flex-wrap items-center gap-2 border-t border-border pt-4 text-sm">
        <span className="text-muted-foreground">Or start with</span>
        {QUICK_STARTS.map((start) => (
          <Link
            key={start.to}
            to={start.to}
            className="border border-border px-2.5 py-1 font-medium hover:border-primary hover:text-primary-text"
          >
            {start.label}
          </Link>
        ))}
      </p>
    </section>
  );
}

// About SI: what the application is for and how to use each part of it, for everyone who signs in.
// Pages a role cannot open are left out, as in the sidebar.
export function AboutPage() {
  const { can, me, refresh } = useAuth();
  const active = useActiveSection();
  const [params, setParams] = useSearchParams();
  const unseen = !!me?.user && me.user.guide_seen_at == null;
  // Decided on arrival, so the welcome stays while the person reads, even after it is recorded.
  const [welcome, setWelcome] = useState(
    () => params.get("welcome") === "1" || unseen,
  );
  const next = safeNext(params.get("next"));

  // Record the first showing at once: this tab first (so moving on never bounces back here), then
  // the server (so no other computer or browser shows it again).
  useEffect(() => {
    if (!unseen) return;
    markShownInThisTab();
    apiPost("/auth/guide-seen")
      .then(() => refresh())
      .catch(() => {
        // Not recorded: it shows once more on a later visit, which is harmless.
      });
    // Only on arrival.
  }, []);

  function closeWelcome() {
    setWelcome(false);
    setParams({}, { replace: true });
  }
  const pages = PAGES.filter((p) => !p.action || can(p.action));
  const myRole = me?.user?.role;
  const roles = rolesVisibleTo(myRole);

  return (
    <div className="mx-auto w-full max-w-[1320px]">
      {welcome && (
        <Welcome
          name={me?.name?.split(" ")[0] ?? null}
          next={next}
          onClose={closeWelcome}
        />
      )}
      <Hero />
      <SectionNav active={active} />

      <Section
        id="journey"
        number={1}
        eyebrow="The journey"
        title="From a market to a sent email, in six steps."
        lead="SI does the searching, checking and drafting; you make every call that matters."
      >
        <FlowSteps
          label="From a market to a sent email"
          steps={WORKFLOW.map((step, i) => ({
            icon: WORKFLOW_ICONS[i] ?? Check,
            title: step.title,
            text: step.text,
            foot: (
              <>
                <span className="block text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                  Where you do it
                </span>
                <span className="mt-2 flex flex-wrap gap-2">
                  {step.where.map((w) => (
                    <PageLink key={w} title={w} />
                  ))}
                </span>
              </>
            ),
          }))}
        />
      </Section>

      <Section
        id="pitch"
        number={2}
        eyebrow="The pitch"
        title="Every email stands on a chain of reasons you can check."
        lead="Each link shows its source. Choose another signal or proof, edit the ask, then approve it, or use it as talking points."
      >
        <FlowSteps
          label="The five links of a pitch"
          steps={PITCH_CHAIN.map((link, i) => ({
            icon: PITCH_ICONS[i] ?? Check,
            title: link.title,
            text: (
              <>
                <span>{link.text}</span>
                <span className="mt-3 block border-l-2 border-border bg-background px-3 py-2 text-foreground">
                  <span className="block text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                    For example
                  </span>
                  {link.example}
                </span>
              </>
            ),
            foot: <SourceTag>{link.tag}</SourceTag>,
          }))}
        />
        <ul
          aria-label="What the tags mean"
          className="mt-6 space-y-2 border border-border bg-card px-5 py-4 text-sm"
        >
          <li className="flex items-center gap-3">
            <span
              aria-hidden="true"
              className="size-2 shrink-0 bg-chip-success-fg"
            />
            <span className="bg-chip-success-bg px-2 py-0.5 text-xs font-semibold text-chip-success-fg">
              Verified
            </span>
            <span className="text-muted-foreground">
              The source supports it, so the email may say it plainly.
            </span>
          </li>
          <li className="flex items-center gap-3">
            <span
              aria-hidden="true"
              className="size-2 shrink-0 bg-chip-warning-fg"
            />
            <span className="whitespace-nowrap bg-chip-warning-bg px-2 py-0.5 text-xs font-semibold text-chip-warning-fg">
              Our inference
            </span>
            <span className="text-muted-foreground">
              SI is reasoning from the source; the email suggests it, never
              asserts it.
            </span>
          </li>
        </ul>
      </Section>

      <Section
        id="in-charge"
        number={3}
        eyebrow="You decide"
        title="SI suggests. A person decides."
        lead="The same four steps apply to offerings, pitches, writing styles and learned rules."
      >
        <FlowSteps
          label="How a suggestion becomes something SI uses"
          steps={APPROVAL_LOOP.map((beat, i) => ({
            icon: APPROVAL_ICONS[i] ?? Check,
            title: beat.title,
            text: beat.text,
          }))}
        />
        <div className="mt-8 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {PRINCIPLES.map((p, i) => {
            const Icon = PRINCIPLE_ICONS[i] ?? Check;
            return (
              <div key={p.title} className="border border-border bg-card p-5">
                <div className="flex items-center gap-3">
                  <Icon
                    className="size-5 shrink-0 text-primary-text"
                    aria-hidden="true"
                  />
                  <h3 className="font-bold">{p.title}</h3>
                </div>
                <p className="mt-2 text-sm leading-relaxed text-muted-foreground">
                  {p.text}
                </p>
              </div>
            );
          })}
        </div>
      </Section>

      <Section
        id="voice"
        number={4}
        eyebrow="Your voice"
        title="Emails that sound like you, not like a template."
        lead={
          <>
            Your style decides how an email reads, never what it claims. Set it
            on{" "}
            <Link
              to="/profile/writing"
              className="font-semibold text-primary-text hover:underline"
            >
              My writing style
            </Link>
            .
          </>
        }
      >
        <h3 className="mb-4 text-lg font-bold">Which style writes an email</h3>
        <StylePrecedence />
        <h3 className="mb-4 mt-10 text-lg font-bold">
          Learning from your edits{" "}
          <span className="text-sm font-normal text-muted-foreground">
            (off until you turn it on)
          </span>
        </h3>
        <FlowSteps
          label="How SI learns from your edits"
          steps={LEARNING_LOOP.map((beat, i) => ({
            icon: LEARNING_ICONS[i] ?? Check,
            title: beat.title,
            text: beat.text,
          }))}
        />
      </Section>

      <Section
        id="pages"
        number={5}
        eyebrow="Every page"
        title="What each page is for, and how to get the most from it."
        lead="Grouped as in the menu. Select a page's name to open it, or How to use it for its steps."
      >
        <h3 className="mb-3 text-base font-semibold">Handy everywhere</h3>
        <div className="mb-10 grid gap-4 md:grid-cols-3">
          {EVERYWHERE.map((item, i) => {
            const Icon = EVERYWHERE_ICONS[i] ?? Check;
            return (
              <div
                key={item.title}
                className="flex flex-col gap-2 border border-border bg-card p-5"
              >
                <div className="flex items-center gap-3">
                  <Icon
                    className="size-5 shrink-0 text-primary-text"
                    aria-hidden="true"
                  />
                  <h4 className="font-bold">{item.title}</h4>
                </div>
                <p className="text-sm leading-relaxed text-muted-foreground">
                  {item.text}
                </p>
                <p className="mt-auto border-t border-border pt-2 text-xs text-muted-foreground">
                  Where: {item.where}
                </p>
              </div>
            );
          })}
        </div>
        <div className="space-y-8">
          {NAV_GROUPS.map((g) => g.label as PageGroup)
            .concat("Account")
            .map((group) => {
              const inGroup = pages.filter((p) => p.group === group);
              if (inGroup.length === 0) return null;
              return (
                <div key={group}>
                  <h3 className="mb-3 text-base font-semibold">{group}</h3>
                  <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
                    {inGroup.map((page) => (
                      <PageTile key={page.title} page={page} />
                    ))}
                  </div>
                </div>
              );
            })}
        </div>
      </Section>

      <Section
        id="roles"
        number={6}
        eyebrow="Roles"
        title="Everyone does the daily work. Some also look after the team."
        lead={
          <>
            A manager or an admin sets each person's role. Yours is on your{" "}
            <Link
              to="/profile"
              className="font-semibold text-primary-text hover:underline"
            >
              Profile
            </Link>
            .
          </>
        }
      >
        <div
          className={cn(
            "grid gap-4",
            roles.length === 2 && "md:grid-cols-2",
            roles.length >= 3 && "md:grid-cols-3",
          )}
        >
          {roles.map((r) => {
            const mine = r.id === myRole;
            return (
              <div
                key={r.id}
                className={cn(
                  "border bg-card p-5",
                  mine
                    ? "border-primary ring-1 ring-inset ring-primary"
                    : "border-border",
                )}
              >
                <div className="flex items-center justify-between gap-2">
                  <h3 className="text-lg font-bold">{r.role}</h3>
                  {mine && (
                    <span className="bg-primary px-2 py-0.5 text-xs font-semibold text-primary-foreground">
                      You
                    </span>
                  )}
                </div>
                <p className="mt-2 text-sm leading-relaxed text-muted-foreground">
                  {r.part}
                </p>
              </div>
            );
          })}
        </div>
      </Section>
    </div>
  );
}

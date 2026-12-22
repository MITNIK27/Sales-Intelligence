import {
  Activity,
  ArrowRight,
  Coins,
  Compass,
  FileText,
  FolderSync,
  History,
  Layers,
  Link2,
  Package,
  PenLine,
  Send,
  ShieldCheck,
  Target,
  Trash2,
  UserCog,
  Users,
  XCircle,
  Zap,
  type LucideIcon,
} from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";

import type { WritingStyles } from "@/api/types";
import { useAuth } from "@/auth/AuthProvider";
import { ROLE_LABEL } from "@/auth/types";
import { PageHeader } from "@/components/PageHeader";
import { ROLES } from "@/features/about/aboutContent";
import { RESPONSIBILITY, initials } from "@/features/users/userLabels";
import { listWritingStyles } from "@/features/writing/api";
import { StylePrecedence } from "@/features/writing/StylePrecedence";
import { inUseText } from "@/features/writing/writingStyle";
import { formatDate, timeAgo } from "@/lib/format";

const RESPONSIBILITY_ICON: Record<string, LucideIcon> = {
  "users.manage": UserCog,
  "users.grant_admin": ShieldCheck,
  "usage.view": Coins,
  "offerings.manage": Package,
  "role_categories.manage": Target,
  "documents.manage": FileText,
  "documents.delete": Trash2,
  "documents.add_drive_link": Link2,
  "documents.manage_drive": FolderSync,
  "bulk.jobs": Layers,
  "bulk.dismiss": XCircle,
  "system.view": Activity,
  "activity.view": History,
  "writing_defaults.manage": PenLine,
};

// The everyday work everyone signed in does, with where it happens.
const DAILY: { to: string; icon: LucideIcon; title: string; text: string }[] = [
  {
    to: "/market-discovery",
    icon: Compass,
    title: "Find companies",
    text: "Describe a market and get a ranked worklist.",
  },
  {
    to: "/qualification/check",
    icon: Zap,
    title: "Check one company",
    text: "A quick yes, maybe or no, with evidence.",
  },
  {
    to: "/companies",
    icon: Users,
    title: "Work the accounts",
    text: "Confirm people, approve pitches, write emails.",
  },
  {
    to: "/outreach",
    icon: Send,
    title: "Send and follow up",
    text: "Your drafts and who is due a follow-up.",
  },
];

// Which style writes this person's emails, with the order it is chosen in.
function WritingStyleCard() {
  const [styles, setStyles] = useState<{
    mine: WritingStyles;
    team: WritingStyles;
  } | null>(null);

  useEffect(() => {
    Promise.all([listWritingStyles("mine"), listWritingStyles("team")])
      .then(([mine, team]) => setStyles({ mine, team }))
      .catch(() => setStyles(null));
  }, []);

  return (
    <section
      aria-labelledby="profile-style"
      className="border border-border bg-card"
    >
      <div className="flex flex-wrap items-start justify-between gap-4 border-b border-border p-6">
        <div>
          <h2 id="profile-style" className="text-lg font-bold">
            Your writing style
          </h2>
          <p className="mt-1 text-sm text-muted-foreground">
            {styles
              ? inUseText(styles.mine, styles.team)
              : "How the emails written for you should sound: your tone, length, greeting and sign-off."}
          </p>
        </div>
        <Link
          to="/profile/writing"
          className="inline-flex h-10 items-center gap-2 bg-primary px-4 text-sm font-semibold text-primary-foreground hover:bg-primary-hover"
        >
          <PenLine className="size-4" aria-hidden="true" />
          {styles?.mine.in_use === "mine"
            ? "See my style"
            : "Set my writing style"}
        </Link>
      </div>
      <div className="p-6">
        <StylePrecedence inUse={styles?.mine.in_use} compact />
      </div>
    </section>
  );
}

// The signed-in person's own account: who they are, the part they play and their writing style.
// Name and photo come from their Google account; the role is set on User Management.
export function ProfilePage() {
  const { me } = useAuth();
  const user = me?.user;
  if (!me || !user) return null;
  const name = me.name ?? user.display_name ?? user.email;
  const role = ROLES.find((r) => r.id === user.role);
  // Only what a person looks after; everyday actions everyone has have no entry.
  const looksAfter = me.actions.filter((action) => action in RESPONSIBILITY);

  const facts: [string, string][] = [
    ["Email", user.email],
    ["Role", ROLE_LABEL[user.role]],
    ["Status", user.status === "active" ? "Active" : "Deactivated"],
    [
      "Last signed in",
      user.last_sign_in_at ? timeAgo(user.last_sign_in_at) : "Just now",
    ],
    ["Member since", formatDate(user.created_at)],
    ...(user.invited_by_name
      ? ([["Added by", user.invited_by_name]] as [string, string][])
      : []),
  ];

  return (
    <div className="mx-auto w-full max-w-[1320px]">
      <PageHeader
        title="Profile"
        description="Your account, the part you play in Sales Intelligence, and how your emails are written."
      />
      <div className="grid items-start gap-6 lg:grid-cols-12">
        <aside className="border border-border bg-card lg:col-span-4">
          <div className="flex flex-col items-center bg-sidebar px-6 py-10 text-center text-white">
            <span
              className="grid size-20 place-items-center rounded-full bg-primary text-2xl font-semibold text-primary-foreground"
              aria-hidden="true"
            >
              {initials(me.name ?? user.display_name, user.email)}
            </span>
            <h2 className="mt-4 max-w-full truncate text-xl font-bold">
              {name}
            </h2>
            <p className="max-w-full truncate text-sm text-sidebar-foreground">
              {user.email}
            </p>
            <span className="mt-3 bg-sidebar-accent px-3 py-1 text-xs font-semibold uppercase tracking-wide">
              {ROLE_LABEL[user.role]}
            </span>
          </div>
          <dl className="divide-y divide-border text-sm">
            {facts.map(([label, value]) => (
              <div
                key={label}
                className="flex items-baseline justify-between gap-4 px-6 py-3"
              >
                <dt className="text-muted-foreground">{label}</dt>
                <dd className="min-w-0 truncate text-right font-medium">
                  {value}
                </dd>
              </div>
            ))}
          </dl>
          <p className="border-t border-border px-6 py-4 text-xs text-muted-foreground">
            Your name comes from your Google account. Your role is set by a
            manager or an admin on User Management.
          </p>
        </aside>

        <div className="space-y-6 lg:col-span-8">
          <section
            aria-labelledby="profile-part"
            className="border border-border bg-card"
          >
            <div className="border-b border-border p-6">
              <p className="text-xs font-semibold uppercase tracking-widest text-primary-text">
                As a {ROLE_LABEL[user.role].toLowerCase()}
              </p>
              <h2 id="profile-part" className="mt-1 text-lg font-bold">
                Your part in the team
              </h2>
              {role && (
                <p className="mt-2 text-sm leading-relaxed text-muted-foreground">
                  {role.part}
                </p>
              )}
            </div>
            <div className="p-6">
              <h3 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                Your everyday work
              </h3>
              <ul className="mt-3 grid gap-3 sm:grid-cols-2">
                {DAILY.map((d) => {
                  const Icon = d.icon;
                  return (
                    <li key={d.to}>
                      <Link
                        to={d.to}
                        className="group flex h-full items-start gap-3 border border-border p-4 transition-colors hover:border-primary"
                      >
                        <span
                          aria-hidden="true"
                          className="grid size-10 shrink-0 place-items-center bg-accent text-primary-text"
                        >
                          <Icon className="size-5" />
                        </span>
                        <span className="min-w-0 flex-1">
                          <span className="flex items-center justify-between gap-2 font-semibold group-hover:text-primary-text">
                            {d.title}
                            <ArrowRight
                              className="size-4 shrink-0 text-muted-foreground group-hover:text-primary-text"
                              aria-hidden="true"
                            />
                          </span>
                          <span className="mt-0.5 block text-sm text-muted-foreground">
                            {d.text}
                          </span>
                        </span>
                      </Link>
                    </li>
                  );
                })}
              </ul>

              {looksAfter.length > 0 && (
                <>
                  <h3 className="mt-8 text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                    You also look after
                  </h3>
                  <ul className="mt-3 grid gap-x-6 gap-y-3 text-sm sm:grid-cols-2">
                    {looksAfter.map((action) => {
                      const Icon = RESPONSIBILITY_ICON[action] ?? ShieldCheck;
                      return (
                        <li key={action} className="flex items-start gap-3">
                          <Icon
                            className="mt-0.5 size-4 shrink-0 text-primary-text"
                            aria-hidden="true"
                          />
                          {RESPONSIBILITY[action] ?? action}
                        </li>
                      );
                    })}
                  </ul>
                </>
              )}
            </div>
          </section>

          <WritingStyleCard />
        </div>
      </div>
    </div>
  );
}

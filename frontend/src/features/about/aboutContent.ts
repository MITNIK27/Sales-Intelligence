import { ACTIONS, type UserRole } from "@/auth/types";

// The words on the About SI page. Kept apart from the screen so a test can check that every page
// in the sidebar is explained here (see aboutContent.test.ts).

export type PageGroup = "Workspace" | "Configure" | "Tools" | "Account";

export interface PageGuide {
  // The sidebar path this explains; null for places reached another way (the account menu).
  to: string | null;
  title: string;
  // The sidebar group it sits in, or "Account" for the account menu.
  group: PageGroup;
  where?: string;
  // Where a page reached another way opens, so its tile can link to it.
  opensAt?: string;
  // One line: what the page is for.
  what: string;
  // How to use it, step by step.
  how: string[];
  // What you have when you are done.
  gets: string;
  tip?: string;
  // Shown only to roles allowed this action, like the sidebar.
  action?: string;
}

export const INTRO =
  'Sales Intelligence (SI) helps InfoBeans\' sales and customer-success teams go from "the kind of company we want to sell to" to a well-reasoned email for the right person. It finds companies, checks whether each is worth pursuing, decides what to pitch and drafts the email, and shows the evidence for every step so you can trust it and correct it.';

export const PRINCIPLES: { title: string; text: string }[] = [
  {
    title: "You decide",
    text: "SI suggests; a person approves. Offerings, contacts, pitches, writing styles and learned rules are used only after someone approves them.",
  },
  {
    title: "Nothing is sent for you",
    text: "SI never sends an email. You send it from your own mailbox, then mark it as sent in SI so follow-ups and the record stay right.",
  },
  {
    title: "Every fact has a source",
    text: 'Facts show where they came from: a quote, a link and a date, or a page in one of our documents. "Verified" means the source supports it; "Our inference" means SI is reasoning from it. Read inferences before you rely on them.',
  },
  {
    title: "AI steps cost credits",
    text: "Searching for companies, research, answers about our offerings, pitches, emails, writing styles and learning from edits call paid services. Reading, editing, approving, speaking into a box and searching a list do not.",
  },
];

export interface WorkflowStep {
  title: string;
  text: string;
  // Where it happens, as page titles from PAGES.
  where: string[];
}

export const WORKFLOW: WorkflowStep[] = [
  {
    title: "Find companies",
    text: "Describe a market, upload a list, or check a single company.",
    where: ["Market Discovery", "Upload CSV", "Quick Check"],
  },
  {
    title: "Judge them",
    text: "SI qualifies each company with cited evidence and ranks it. Mark the ones not worth pursuing as Not a fit; they stay out of later searches.",
    where: ["Companies"],
  },
  {
    title: "Confirm the people",
    text: "Confirm the contacts worth writing to and discard the rest.",
    where: ["Companies"],
  },
  {
    title: "Review the pitch",
    text: "Check the signal, need, offering, proof and ask. Choose another signal or proof if a better one is listed, then approve it.",
    where: ["Companies"],
  },
  {
    title: "Write and send",
    text: "SI writes the email from the approved pitch, in your style. Edit it, send it from your mailbox, mark it as sent.",
    where: ["Companies", "Outreach"],
  },
  {
    title: "Follow up",
    text: "See who is due a follow-up and when to send it.",
    where: ["Outreach"],
  },
];

// The pitch, link by link, with a made-up example so the idea reads at a glance.
export const PITCH_CHAIN: {
  title: string;
  text: string;
  example: string;
  tag: string;
}[] = [
  {
    title: "Signal",
    text: "A fact about the company, with its quote, link and date.",
    example: '"We are moving our customer platforms to the cloud this year."',
    tag: "Sourced",
  },
  {
    title: "Likely need",
    text: "What that fact suggests they need, in one line.",
    example: "Help moving and running those platforms without disruption.",
    tag: "Verified or Our inference",
  },
  {
    title: "Our offering",
    text: "The one offering that meets that need, with why it fits.",
    example: "Cloud migration services.",
    tag: "From Our Offerings",
  },
  {
    title: "Proof",
    text: "A case study or result from our documents, quoted as written.",
    example: "A similar migration for a retailer, cited to the page.",
    tag: "From our documents",
  },
  {
    title: "The ask",
    text: "One easy next step that suits the person's role.",
    example: "A short conversation about their plans.",
    tag: "You can edit it",
  },
];

// A person decides: the same four beats for offerings, pitches, styles and learned rules.
export const APPROVAL_LOOP: { title: string; text: string }[] = [
  {
    title: "SI suggests",
    text: "An offering, a pitch, a writing style or a learned rule.",
  },
  {
    title: "You check it",
    text: "Every fact shows its source; inferences are marked.",
  },
  {
    title: "You decide",
    text: "Approve it, change it, or set it aside.",
  },
  {
    title: "Only then is it used",
    text: "Nothing reaches an email before a person approves it.",
  },
];

// How SI learns from your edits, once you turn it on.
export const LEARNING_LOOP: { title: string; text: string }[] = [
  { title: "SI writes", text: "An email from the approved pitch." },
  { title: "You edit and send", text: "What you send is recorded as is." },
  {
    title: "SI reads your edits",
    text: "And suggests short rules, such as how you open.",
  },
  {
    title: "You accept the good ones",
    text: "Only accepted rules shape your next emails.",
  },
];

// Things that work the same on many pages, shown before the page tiles.
export const EVERYWHERE: { title: string; text: string; where: string }[] = [
  {
    title: "Search any list",
    text: 'Select the magnifier beside a list, or press "/", and type. Every word you type must appear in the row. Esc or the X closes the search and shows everything again.',
    where:
      "Companies, Outreach drafts, Role Categories, User Management and Our Offerings",
  },
  {
    title: "Speak instead of typing",
    text: "Select the microphone in a box and speak; pauses are fine. Nothing is searched until you press the button in the listening bar. Your browser turns speech into text, so it costs nothing.",
    where:
      "Ask what we can offer, Quick Check and Market Discovery, in Chrome or Edge",
  },
  {
    title: "Ask about what we sell",
    text: "On Our Offerings, ask a question in plain words and get an answer written only from our documents and offerings, with every claim linked to its source.",
    where: "Our Offerings",
  },
];

export const PAGES: PageGuide[] = [
  {
    to: "/",
    title: "Dashboard",
    group: "Workspace",
    what: "Where your day starts: your recent searches, what to do next, and how companies are moving from found to drafted.",
    how: [
      "Look at what needs you first.",
      "Open a search to see its companies and the pitches waiting for you.",
    ],
    gets: "A clear next step, without hunting for it.",
  },
  {
    to: "/offerings",
    title: "Our Offerings",
    group: "Workspace",
    what: "Everything about what InfoBeans sells, in one place: answers from our own material, our documents, and the offerings from our website.",
    how: [
      'Ask what we can offer: type or speak a question, such as "Salesforce in Indian insurance companies". It answers only from our documents and offerings, shows which ones fit, the proof we can show, what we have no material for and how to get ready, and cites every source.',
      "Choose areas (Storage, ServiceNow, Salesforce, BFSI, AI Led Engineering or Other) to read only those documents. Ask follow-ups in the same conversation, then go to Market Discovery or Quick Check. Your earlier questions are kept for you alone.",
      "The magnifier at the top right finds documents, services and products at once, grouped, with the matching words marked. Each tab also has its own search.",
      "Documents tab: upload files or whole folders, or add Google Drive links. Files are read one at a time, and each shows where it is in line. Folders keep their structure and open to show their files. A changed Drive file becomes a new version. Managers check all links, pause, remove and delete.",
      "Website offerings tab: the website check proposes new, changed and removed offerings. Open the list of changes, tick the ones you want, and press Approve (N) or Reject (N), or decide one at a time. Offerings you add by hand are never changed by the check.",
    ],
    gets: "An approved list of what we sell, proof for every pitch, and answers you can trace to the page they came from.",
    tip: "Only Google Gemini reads document content. When we have no material on something, the search says so instead of guessing.",
  },
  {
    to: "/market-discovery",
    title: "Market Discovery",
    group: "Workspace",
    what: "Find new companies from a plain description of the market you want.",
    how: [
      "Describe the companies you want, typed or spoken, and choose the offerings and roles to focus on.",
      "Check how SI understood you, then start the run.",
      "One background run finds companies, checks them, ranks them by Priority Score, sorts their people by role and builds a pitch for the main contacts.",
      'Open the worklist. Contacts with a pitch show "Pitch ready to review".',
    ],
    gets: "A ranked worklist of companies, with evidence, sorted people and pitches ready to review.",
    tip: "A run uses paid services, so check how SI understood you before you start it.",
  },
  {
    to: "/qualification/check",
    title: "Quick Check",
    group: "Workspace",
    what: "A fast answer about one company: is it worth pursuing, and what might fit.",
    how: [
      "Type or say a company name or website, and add a focus area under Advanced if you have one.",
      "Read the yes, maybe or no, with its evidence and the offerings that might fit. If it found the wrong company, choose Not this one.",
      "Save the company if you want to work on it. Your earlier checks are listed below, to open again.",
    ],
    gets: "A reasoned yes, maybe or no for one company.",
    tip: "Nothing is saved until you save the company.",
  },
  {
    to: "/companies",
    title: "Companies",
    group: "Workspace",
    what: "Every company you are working on, and those marked Not a fit.",
    how: [
      "Find a company with the magnifier: it looks in names, websites and industries across every page of the list.",
      "Overview: what SI knows about the company and its website.",
      "Brief: per business area, how the evidence connects to what we could offer, with verified, inferred and unsupported links shown differently.",
      "People: confirm contacts, build and approve a pitch, and write the email.",
      "Recommendations: what to pitch and why.",
    ],
    gets: "Everything about one company in one place: evidence, people, pitches and emails.",
    tip: "Not a fit keeps a company out of later searches. Undo it on the Not a fit tab.",
  },
  {
    to: "/outreach",
    title: "Outreach",
    group: "Workspace",
    what: "Your emails and follow-ups in one place.",
    how: [
      'Drafts: review, edit or copy each email, and open "Why this email" to see its pitch. The magnifier finds drafts by company, person, subject or words in the email.',
      "Send it from your mailbox, then mark it as sent here.",
      "Follow-ups: who is due a follow-up, and the best time to send it.",
    ],
    gets: "Every email and follow-up, with the reasoning behind it.",
    tip: "Finish your edits before you mark an email sent: what is on screen is what is recorded.",
  },
  {
    to: "/role-categories",
    title: "Role Categories",
    group: "Configure",
    what: "The kinds of people you sell to, such as technology or finance leaders.",
    how: [
      "Keep the categories that match who you sell to.",
      "SI uses them to sort each company's people and pick who to write to.",
      "The magnifier finds a category by name, description or framing.",
    ],
    gets: "People sorted by how much they matter to the deal.",
  },
  {
    to: "/users",
    title: "User Management",
    group: "Configure",
    what: "Who can use SI, and in which role.",
    how: [
      "Invite people by their InfoBeans email.",
      "Change roles, deactivate accounts and answer access requests.",
      "The magnifier finds people by name, email, role or status.",
    ],
    gets: "The right people, each with the right role.",
    action: ACTIONS.usersManage,
  },
  {
    to: "/monitor",
    title: "Monitor",
    group: "Configure",
    what: "Whether the system is healthy: the worker, background jobs, errors and logs.",
    how: [
      "Check here first when a search or a job seems stuck.",
      "Look at the worker's status, the recent jobs, and any errors and logs.",
    ],
    gets: "A quick answer to 'is something wrong?'",
    action: ACTIONS.systemView,
  },
  {
    to: "/upload",
    title: "Upload CSV",
    group: "Tools",
    what: "Bring in a list of companies and contacts you already have.",
    how: [
      "Upload the CSV file.",
      "SI adds the companies and contacts and skips ones it already has.",
    ],
    gets: "Your existing list in SI, without duplicates.",
  },
  {
    to: null,
    title: "My writing style",
    group: "Account",
    where: "Account menu (your initials, top right)",
    opensAt: "/profile/writing",
    what: "How the emails written for you should sound.",
    how: [
      "Start from the team default, today's built-in style or a blank page.",
      "Describe how you write and paste or upload a few of your own emails. SI shows any names, emails or phone numbers it finds first, so you can replace them.",
      "SI proposes rules and a template for each kind of email, with a sample. Edit it, ask for a change, then approve it.",
      "Turn on Learn from my edits if you want SI to suggest rules from how you change its emails.",
    ],
    gets: "Emails that sound like you, with facts still only from the pitch.",
    tip: "Earlier versions are kept and can be used again.",
  },
];

// Each role in human terms: the part someone plays, not a list of features.
export const ROLES: { id: UserRole; role: string; part: string }[] = [
  {
    id: "rep",
    role: "Rep",
    part: "Finds and wins new business: searches, Quick Check, companies, pitches, emails and follow-ups. Keeps the shared material current with everyone else: offerings, role categories, documents (upload and add Drive links; never delete) and bulk jobs.",
  },
  {
    id: "manager",
    role: "Manager",
    part: "Does the everyday work and looks after the team: who has access, what AI and search cost, the team's default writing style, and the documents library (deleting documents, checking and pausing Drive links).",
  },
  {
    id: "admin",
    role: "Admin",
    part: "Looks after the team and the system: everything a manager does, plus team activity and system health on the dashboard, the Monitor, and who becomes an admin.",
  },
];

// The roles a person is shown on About SI: their own and the ones below it. Nobody reads about what
// a higher role can do (a rep does not see the manager's part, a manager does not see the admin's).
const ROLE_RANK: Record<UserRole, number> = { rep: 0, manager: 1, admin: 2 };

export function rolesVisibleTo(role: UserRole | undefined): typeof ROLES {
  const rank = ROLE_RANK[role ?? "rep"];
  return ROLES.filter((r) => ROLE_RANK[r.id] <= rank);
}

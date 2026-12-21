# ADR 0021: Google Drive links as a source of documents, until the Expona decision

**Status:** accepted
**Date:** 2026-12-17

## Context

InfoBeans' sales material, the same material the team's Google Gem draws on, is not in one place. It
is a set of separate links to Slides decks, Drive folders and Sheets, spread over five business units
(Storage, ServiceNow, Salesforce, BFSI and AI Led Engineering), all in the infobeans.com Google
Workspace. Some of the sheets hold content themselves (the AILE projects and accelerators) and some
list case studies with links to the files that describe them. One of the ServiceNow collections is a
Google Site, which is not Drive.

The documents library (ADR 0015) already turns a file into passages, vectors and knowledge cards, and
the flows already use them as proof and as the basis for offering fit. Until the Expona decision (the
review recommended keeping our own knowledge layer for now and joining Expona later, behind the same
seam), the simplest way to make the tool stronger is to feed that library from the places the material
already lives.

## Decision

1. **Drive is a source of documents, not a second knowledge system.** Files read from Drive go
   through the same path as an upload (`create_document` and `add_version`, then the `ingest_document`
   job). Search, cards, proof, offering fit and Quick Check need no change. The seam in
   `documents/knowledge.py` and `retrieval.py` stays, so Expona can still plug in behind it.
2. **Sources are a list of links.** A person adds a link to a file, a folder or a sheet and says which
   business unit it belongs to. There is no single "the" folder. A document keeps the link it came
   from, when Drive says it last changed, and the business unit (a label for now; it is not tied to
   offerings).
3. **A sheet is read cell by cell, and its Drive links are followed.** The plain CSV export gives only
   the first tab and drops the links behind cell text, so the Sheets API is used. Each tab becomes a
   section of Markdown and each row a paragraph with its column names ("Client: X | Industry: Y"),
   and the result goes in as a `.md` document, which needs no new parser. The Drive links found in a
   sheet become sources of their own, one level deep (a setting), at most once each. Other addresses
   are kept and listed as not read.
4. **Read-only, and whose access reads is one setting (`DRIVE_ACCESS`).** Whatever access is used
   asks for the read-only Drive and Sheets scopes only and never writes to Drive; the sync does not
   know whose access it is.
   - **Now (owner, 2026-12-18): `user`, the manager's own access.** Links are owned by many people,
     and a service account is not an InfoBeans user, so files shared "anyone at InfoBeans with the
     link" do not open for it, and the Workspace may not allow sharing with it at all. A link alone is
     not enough either: a restricted deck answers 401 without sign-in (tested 2026-12-18). So the
     person who checks gives read-only Google access in a Google window. Since 2026-12-21 (owner) it is
     **asked once and kept**: the window gives a one-time code, the server turns it into a lasting
     read-only permission and keeps it in `drive_connections`, encrypted with `DRIVE_TOKEN_KEY` (in
     `.env`, never in the database or a zip), so the person's later checks never show the window,
     signing out included. The server refuses it unless Google says it was given to this app
     (`GOOGLE_OAUTH_CLIENT_ID`), by the signed-in person's own account, with all three read-only scopes
     and nothing beyond reading and who the person is. Only the worker decrypts it, at the start of a
     check, and makes an hour's access from it, renewed as needed; the job holds only who checks. It is
     cancelled at Google and deleted when the person is switched off, and forgotten when Google stops
     accepting it (revoked in Google, or unused for about six months); the next check then asks again.
     Tested before building (2026-12-21, consent screen "Internal"): the permission was given, stored,
     and used again without a window. Remaining risk: someone with both the database and the server's
     `.env` could read what connected people can open, until it is cancelled; InfoBeans IT should know
     SI keeps this access. Nothing from IT is needed to run it, but there is no automatic daily check,
     and what is read depends on what that person can open (the result says whose access was used).
     (Before 2026-12-21 each check carried an hour's access in `drive_access_grants`; migration
     `b5e8c1f3a926` dropped that table.)
   - **Later, with IT: `service_account`**, or a reader account of our own in the Workspace with a
     group as the address owners share with. Checked every `drive_check_hours`. The key
     (`DRIVE_SERVICE_ACCOUNT_*`) never goes in a release zip.
   A link that cannot be opened is shown as "not shared yet" with who could not open it, because
   Google answers the same for a file that is not shared and a link that is wrong.
5. **Freshness is recorded, as the offerings sync does.** For each file we keep what Drive said last
   changed (the revision, or the modified time) and when we last looked. An unchanged file is not
   read again; a changed one becomes a new version, so the old one stays searched until the new one
   is ready. A file that disappears or is unshared is marked removed and kept, because proof may
   rest on it; a person decides what to do.
6. **Same rules as an upload.** The size limit is `documents_max_upload_mb` (20 MB), one setting for
   both. A Google Doc or deck is exported to Word or PowerPoint first. Google itself refuses to export
   a file whose result is over 10 MB (`exportSizeLimitExceeded`, a 403 like a sharing refusal, seen on
   the first real deck, 2026-12-18), whatever the format and whatever our limit. For a **deck** the
   sync then reads it through the **Slides API** (`drive/slides.py`, a third read-only scope,
   `presentations.readonly`): one "Slide N" section per slide (the same locator a PowerPoint gets), its
   title, text in reading order, tables and speaker notes; pictures are not read and the file's row
   says so. A Doc over the limit is skipped with Google's reason. Passages go to Gemini only (G1) and
   quotes are checked against their passage (G2, G9). No prompt changes, so no new eval.
7. **Not decided here.** What must never be shown (contracts, pricing) is for the business to say; until
   then a manager can remove a link and a file. The Google Site is not read. Web links inside sheets
   would use the website reader the offerings sync already has, as a later step.

## Consequences

- The Gem's material becomes searchable, with its source link and date, in the same library as
  uploads. Pitch proof can say "From Drive: <file>, updated <date>".
- With a manager's own access: Google sign-in for this app must be allowed to ask for read-only Drive,
  Sheets and Slides access (the Drive, Sheets and Slides APIs switched on in the Firebase project's
  Google Cloud project, and the three scopes on its consent screen). Links the manager cannot open are listed with
  who could not open them. Moving to a service account later is a setting, not a rebuild.
- With a service account: someone with Workspace admin rights has to create it, and each owner has to
  share their links with it. The screen lists exactly which ones are still missing.
- Content is read whole into our own store, so access in Drive is not what limits who sees it in our
  tool; the library's own roles are. Anything that must stay private belongs behind the exclusion list
  the business has yet to give us.
- When Expona is ready to join, the Drive sync can keep running as one more source behind the same
  seam, or be retired; nothing downstream depends on it.

## Who does what (owner, 2026-12-21)
- Everyone (reps too) sees the Drive links, adds a link and checks a link they added. A rep checks
  only their own links: read with a rep's Google access, a link they cannot open would be marked
  "not shared" and its files as gone.
- Managers and admins check all links, stop a check, pause, change the business unit, remove a link,
  and take a file out or let it back in. Deleting any document (upload or Drive) is theirs only:
  reps upload, link, view and refer, and never delete. All in `auth/permissions.py`.
- Logs say what failed and where (document name, id, version, step), never the text: database
  errors carry no values (`hide_parameters`), and one log line is at most 2,000 characters.

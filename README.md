# Lists

A small local app for keeping any number of named lists. Each list has a
name and a purpose ("Gifts", "Movies to watch", ...) and its own items; every
list has the same item structure - name, description, any number of links (each
an address with an optional label such as "Menu" or "Reviews"), a date you need
it by, who it's for, and a done checkbox.

(This started life as the `gifts` app - the existing gift items live on in a
list called "Gifts". The app's port is still `8030` from then, and the DB
file is still `gifts.db`.)

## Run it

```bash
cd lists
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
python -m app.main
```

Then open http://127.0.0.1:8030 (host/port are set in `app/config.py`).

The SQLite database (`gifts.db`) is not created by the app itself - `alembic
upgrade head` creates it. This only needs to be run once for a fresh
install; see below for how schema changes are handled from here on.

## Accounts and access

There is no sign-in form. Cloudflare Access already authenticates everyone
before a request reaches the app and tells it who it was, so the app just
reads that email (`app/auth.py`). Passing the gate is not enough to use the
app, though: Cloudflare's allowed group is shared with the other apps, so each
app decides for itself who is **enabled**. A person has a row in `users` with
`status` `active` (enabled) or `removed`; anyone with no row, or a removed one, gets
a 403 explaining that (and the HTML pages show a plain "no access" page with a Log
out link instead of an empty app). Accounts are only created by the administrator's
decision: approving an invite, or adding the person on the Users page. The
administrators in `ADMIN_EMAILS` always get an account on first sight (and, before
`ADMIN_EMAILS` is set in production, the first person in does, taking over the
pre-accounts data). `GET /api/me` says who you are.

- **Users page** (`/users.html`, administrator only): everyone with an account and what they
  own, and the one thing only this app can do. **Adding, removing and restoring people, and
  choosing which apps they can use, is the dashboard's Users page** (it drives the routes
  `GET/POST /api/admin/users` and `POST .../{id}/revoke` here; this page links to it). *Remove
  access* sets `removed` here only - it never touches Cloudflare, because another app may still
  want them - and deletes nothing, so restoring puts it all back. *Delete account data* is a
  separate step on this page, offered only for someone already removed (`DELETE .../{id}`): it
  erases the lists they own (for everyone they were shared with), their items and their links,
  contacts, categories, link labels, their place on other people's lists and the requests
  they made, behind a confirmation that spells out the counts. The email row stays,
  removed, so signing in again can't hand them a fresh account. Administrators can't
  be removed or deleted.

- **Roles on a list:** `owner` (whoever created it - exactly one), `edit`
  (works with the items: add, edit, check off, delete, reorder, import, move,
  switch sort mode) and `view` (read only). Only the owner can rename, change
  the purpose or priority labels, lock, delete a list or change who has access. Anyone can
  leave a list they were given access to. A list you aren't on is a 404, the same as one
  that doesn't exist.
- **Who has access:** the owner manages it from "Edit list" -> "Who has access" on the
  list's own page, or with the **Share** button inside the list's expanded card on the
  lists page - both mount the same component (shared-assets' `access.js`, shared with
  trip-planning), so they behave identically and errors show right under the email box.
  The box suggests people from `GET /api/me/people` for an administrator only (everyone with an account in any app, with the
  name the dashboard has for them); an ordinary person gets no suggestions and types the whole address, since suggestions would
  show who else uses the apps
  (`GET/POST /api/lists/{id}/members`, `PATCH/DELETE .../members/{user_id}`).
  Only someone who can use the app *right now* can be added: they need an active
  account here, and Cloudflare is asked (read-only) that they are still in the
  Invitees group (or an administrator). Being in the group for another app isn't
  enough. Anyone else is a 404 ("That person can't sign in yet"), which the page
  turns into an offer to request an invite; someone the administrator removed is a
  409 saying only the administrator can restore them. If Cloudflare can't be asked
  it's a 502, and with Cloudflare unconfigured (local development) the account is
  all there is to go on.
- **Inviting someone to the app itself:** anyone signed in can ask for a person with no account to be let in, without sharing anything
  (the **Invites** page, for everyone; `GET/POST /api/app-invites`, `DELETE /api/app-invites/{id}`). It uses the same allowance,
  administrator approval and Cloudflare step as a list invite, but approving only lets them in and gives them an account (they are
  emailed how to sign in) - nothing is shared, they start with an empty Lists. The panel is shared-assets' `app-invites.js`. Stored as
  an `invites` row with `for_app` set and no list; one per email. The administrator also sees every **declined** request (to the app or to one list) on the Invites page, with **Allow again**
  (`GET /api/admin/invites/declined`, `POST /api/admin/invites/{id}/reinstate`): it removes the declined request so anyone may ask for
  that person again, and the original asker gets that invite back.
- **Inviting people who can't sign in yet:** the owner asks for an email to be let in, with a
  role on that list (`GET/POST /api/lists/{id}/invites`, `DELETE
  .../invites/{invite_id}` to withdraw a waiting one). It sits waiting until an
  administrator (anyone in `ADMIN_EMAILS`) approves it on the **Invites** page
  (`/invites.html`, `GET /api/admin/invites`, `POST .../{id}/approve` or
  `.../decline`): approving adds the email to the Cloudflare Access group that
  lets people through the login gate (`shared_python.cloudflare` (the shared-python package)) and puts them on the
  list, so it's already there when they first sign in. Details:
  - Each person may ask for `INVITES_PER_USER` different people (default 5;
    administrators are unlimited and their own requests are approved at once).
    A request counts until the person withdraws it while it's waiting - being
    declined or approved doesn't give the invite back, and neither does
    deleting the list.
  - Approval refuses (the request stays waiting) if Cloudflare isn't set up
    (production only; locally the Cloudflare step is skipped), refuses the
    change, or the group already holds `ACCESS_SEAT_CAP` emails (default 50,
    Cloudflare's free limit).
  - The administrator is told about each new request over whichever channels
    are configured (`app/notify.py`): ntfy, Pushover and email, any combination.
    A channel that fails never fails the request.
  - The *person* is told too, by email only (they may never have used the app,
    so push isn't an option): when their invite is approved, and when an owner
    adds someone who already has an account. The message says who gave them
    access, to which list, with a link - and, for someone who hasn't signed in
    here before, that Cloudflare will email them a one-time PIN. It needs only
    `SMTP_HOST` + `SMTP_FROM` and is skipped silently without them; a failed
    send is logged (type only) and never undoes the approval. A declined
    request sends nothing.
  - Settings, all in `/etc/personal-apps/shared.env` (see `DEPLOYMENT.md`):
    `CF_API_TOKEN`, `CF_ACCOUNT_ID`, `CF_INVITEES_GROUP_ID`, `INVITES_PER_USER`,
    `ACCESS_SEAT_CAP`; `NTFY_TOPIC` (+ `NTFY_SERVER`, `NTFY_TOKEN`);
    `PUSHOVER_APP_TOKEN` + `PUSHOVER_USER_KEY`; `SMTP_HOST`, `SMTP_PORT`,
    `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM` + `NOTIFY_EMAIL`.
- **Each person arranges lists themselves:** a list's position on your index and
  the category you filed it under belong to *you* (`list_members`), so sharing
  never rearranges anyone else's page. Categories are private to their creator,
  and names are unique per person. When someone is *given* access (added, or an
  invite approved), the category the owner filed the list under is copied once into
  their own categories and the list is filed under it for them (their same-named
  category is reused, keeping their colour); nothing stays linked, existing members
  aren't backfilled, and unsharing then resharing copies it again
  (`crud._category_for_new_member`).
- **Contacts:** your address book is yours alone. A shared list offers its
  *owner's* contacts as "who is it for" - to everyone, as names only (no email
  or address, `GET /api/lists/{id}/contacts`). Moving an item to a list with a
  different owner clears its recipient.
- **Existing data:** the migration parks everything that existed before accounts
  on a placeholder user, and the first person to sign in takes it over, so it all
  becomes theirs. Set `ADMIN_EMAILS` (comma-separated, in
  `/etc/personal-apps/shared.env`) to restrict that to specific emails - do it
  before inviting anyone else.
- **Production sign-in check:** `CF_TEAM_DOMAIN` and `CF_ACCESS_AUD` (see
  `DEPLOYMENT.md`) are required - the app verifies Cloudflare's signed token
  and answers 503 to everything if they're missing. It never trusts the plain
  email header: only Access sets it, and a hostname that bypasses Access lets a
  visitor send any value they like.
- **Local development:** there's no Cloudflare, so every request is
  `DEV_USER_EMAIL` (default `dev@localhost.test`). To be someone else, send a
  `Cf-Access-Authenticated-User-Email` header or run
  `document.cookie = "dev_user=bob@example.com; path=/"` in the browser console
  (delete the cookie to go back). Neither works in production.

Tests (`pytest`, after `pip install -r requirements-dev.txt`) run the real
migrations on a throwaway database and check every endpoint against the access
rules, plus the token checks.

## API-first design

The backend (`app/`) is a plain JSON REST API (`/api/gifts`, `/api/contacts`,
`/docs` for the interactive Swagger UI) with no knowledge of the frontend.
The frontend (`static/`) is a thin vanilla-JS client with no build step,
talking to the API over `fetch`. That separation means the backend can be
tested and used entirely on its own, and the frontend can later be swapped
for something richer without touching the API.

List endpoints (all need you to be signed in; see "Accounts and access" for
who may do what):

- `GET /api/lists` - the lists you're on, in *your* manual order, each with
  `item_count`, `open_count`, your `my_role`, the `owner_email` and how many
  people share it (`member_count`)
- `PUT /api/lists/order` - body `{"list_ids": [...]}`; saves that order for
  *your* lists index (400 if an id repeats or isn't a list you're on)
- `POST /api/lists` - create a list (`name` required, `purpose` optional)
- `GET /api/lists/{id}` - fetch one list
- `PATCH /api/lists/{id}` - update `name` / `purpose` / `locked` / `category_id`
  (`null` clears it), plus
  `sort_mode` (`manual`, `priority`, `recipient` / `recipient_desc`, or `price` on a list that tracks costs), `track_costs`
  (owner only; see "Tracking costs" in Notes) and `priority_labels` (exactly five
  names for priority levels 1-5; a blank one falls back to its default, `null`
  resets all five). Every list response carries `priority_labels` fully
  resolved, so clients never need the defaults (Low, Medium, High, Critical,
  Blocker) themselves
- `GET /api/lists/{id}/contacts` - who its items can be for (the owner's
  contacts, names only)
- `GET /api/lists/{id}/members` (owner) - everyone on the list
- `POST /api/lists/{id}/members` (owner) - body `{"email": "...", "role": "edit" | "view"}`; the person must already have an account (404 otherwise)
- `PATCH /api/lists/{id}/members/{user_id}` (owner) - change a role
- `GET /api/lists/{id}/invites` (owner) - requests still waiting or declined
- `POST /api/lists/{id}/invites` (owner) - ask for a new person to be let in, same body as `members`
- `DELETE /api/lists/{id}/invites/{invite_id}` (owner) - withdraw a waiting request
- `GET/POST /api/app-invites`, `DELETE /api/app-invites/{id}` - the signed-in person's own requests to let someone into the app itself (body `{"email": "..."}`)
- `DELETE /api/lists/{id}/members/{user_id}` - the owner removes anyone; anyone
  else can remove only themselves
- `DELETE /api/lists/{id}` - (owner) delete a list, for everyone it's shared with. 409s if the list is `locked`
  (unlock it first - `force` doesn't override this), or while it still has
  items (same guard as contacts) unless you pass `?force=true`, which deletes
  the items along with the list and returns `deleted_items`
- `GET /api/lists/{id}/items` - the list's items, not-done first, then by the
  list's `sort_mode`: `manual` (the drag order, default), `priority`
  (highest first, items with no priority last, ties in manual order) or `price`
  (dearest first, unpriced last) or `recipient` / `recipient_desc` (by the name of the
  person it is for, A-Z or Z-A: first name, then last, ignoring case; items for nobody
  last either way, ties in manual order)
- `POST /api/lists/{id}/items` - add an item to the end of the list (`name` is
  the only required field)
- `PUT /api/lists/{id}/items/order` - body `{"item_ids": [...]}`; saves that
  order as the list's manual order (400 if an id repeats or isn't in the list)
- `POST /api/lists/{id}/items/import/preview` - body `{"text": "..."}`; returns
  the items that text would create, without saving anything
- `POST /api/lists/{id}/items/import` - same body; creates those items (400 if
  the text contains none)

Import format: every line starting with `-` starts a new item. Any non-dash
lines after it are treated as the same item wrapped onto another line (a stray
line break from copy/paste) and joined onto its name with a space. Text before
the first dash, blank lines, and `---` separators are ignored (see
`app/importer.py`).

Send a copy (a one-time snapshot to paste somewhere, as opposed to sharing access):

- `POST /api/lists/{id}/email` - emails the same copy to one address: the copy's
  options plus `to`. Anyone who can see the list may (view-only included), up to
  `COPY_EMAILS_PER_DAY` (default 10) in any 24 hours; administrators are unlimited.
  The server makes the email itself from the options (the browser never supplies
  the text), sends it from the app's `SMTP_FROM` with the sender as Reply-To, and ends
  it with a note saying who it is from. Answers `{"sent_to", "left_today"}`; 429 over
  the limit, 503 with no mail server set up, 502 if the send failed (neither of those
  uses up the allowance). Only the sender and time are kept (table `copy_emails`),
  never the recipient or the content.
- `POST /api/lists/{id}/copy` - the list as `{"text", "html", "count"}`, for anyone
  who can see it, view-only members included. The body chooses what goes in; every
  field is optional: `links` (default true), `description`, `needed_by`, `priority`,
  `progress`, `recipient` (the contact's name only), `heading` (the list's name
  above; default true), `style` (`bulleted` default, `numbered`, `checkboxes`,
  `plain`), `done` (`show` default, `hide`, `strike`: drawn struck through in the
  rich version and marked "(done)" in the text) and `order` (`list` default, as the
  list shows them, or `priority`, highest first with done items last). The item's
  name is always there. Nothing about who the list is shared with is ever included.

Category endpoints (labels a list can belong to, managed on `/categories.html`):

- `GET /api/categories` - all categories in their manual order
- `POST /api/categories` - create one (`name`; `color` as `#rrggbb`, default a neutral
  grey `#cbd5e1`, and `text_color` `dark`/`light`, default dark - so the category
  dropdowns can create one from just a name, to be recoloured on the Categories
  page); appended to the end, 409 on a duplicate name
- `PATCH /api/categories/{id}` - rename / recolor
- `POST /api/categories/reorder` - body `{"ordered_ids": [...]}`
- `DELETE /api/categories/{id}` - 409s while any list still uses it

Link label endpoints (your own choices for labelling an item's links, managed on
`/link-labels.html`; private to you):

- `GET /api/link-labels` - all of them in their manual order
- `POST /api/link-labels` - create one (`name`, up to 40 characters; 409 if you
  already have one with that name, ignoring case)
- `PATCH /api/link-labels/{id}` - rename
- `POST /api/link-labels/reorder` - body `{"ordered_ids": [...]}`
- `DELETE /api/link-labels/{id}` - always allowed: links keep their own copy of the
  label's text, so deleting or renaming one here changes no link

Item endpoints (acting on one existing item):

- `GET /api/items/{id}` - fetch one item
- `PATCH /api/items/{id}` - update any subset of fields, including
  `recipient_id`, `done`, `progress` (0-100), `priority` (1-5, or `null` for
  none) and `list_id` (moves the item to the end of another list; it can't be
  cleared - every item belongs to exactly one list)
- `DELETE /api/items/{id}` - delete an item
- `POST /api/items/{id}/copy` - this item as a copy to paste elsewhere (see "Send a
  copy" below), for anyone who can see the list
- `POST /api/items/{id}/scrape` - (re-)run the scraper for the item's first link
  (400 if it has none) and persist the result onto the item

An item's links are `links`: a list of `{"label": "Menu" or null, "url": "https://..."}`
in order, up to 20, on create and in `PATCH`. Sending `links` replaces the whole set
(`[]` clears it); leaving it out changes nothing. Only `http://` and `https://`
addresses are accepted (the address ends up as a clickable link for everyone the list
is shared with), labels are up to 40 characters and a blank one means no label. The
first link is the primary one. Responses also carry `url`, the first link's address
(`null` with no links), for anything that still wants a single URL; it is read-only
and a `url` in a request is ignored.

Contact endpoints (the "who is it for" list, managed on `/contacts.html`):

- `GET /api/contacts` - list all contacts
- `POST /api/contacts` - create a contact (`first_name` is the only required
  field; `last_name`, `email`, `address` are optional)
- `PATCH /api/contacts/{id}` - update any subset of fields
- `DELETE /api/contacts/{id}` - delete a contact (409s if any item is still
  assigned to them - reassign or delete those items first)

## Schema changes (Alembic)

Schema is owned by migrations under `migrations/versions/`, not by wiping
`gifts.db`. To change the schema:

```bash
# 1. Edit app/models.py as usual
# 2. Generate a migration from the diff
alembic revision --autogenerate -m "short description"
# 3. Look over the generated file in migrations/versions/ - autogenerate
#    is good but not infallible (e.g. it won't detect a plain column rename
#    on its own)
# 4. Apply it
alembic upgrade head
```

This preserves existing data. Useful commands: `alembic current` (what
revision the db is at), `alembic check` (does the db match `models.py`
right now), `alembic downgrade -1` (undo the last migration).

SQLite can't `ALTER TABLE` to add a constraint directly, so
`migrations/env.py` has `render_as_batch=True` set, which makes autogenerate
wrap those changes in `op.batch_alter_table(...)` (SQLite rebuilds the table
under the hood). If autogenerate produces a `batch_op.create_foreign_key(None,
...)` / `drop_constraint(None, ...)` call, give it an explicit name in both
`upgrade()` and `downgrade()` - SQLite's batch mode needs a name to
reference, and will fail with `ValueError: Constraint must have a name`
otherwise.

## Upgrading to Postgres later

Everything goes through SQLAlchemy + Alembic, so moving off SQLite is mostly
a matter of swapping `DATABASE_URL` in `app/database.py` (and
`sqlalchemy.url` in `alembic.ini`) for a Postgres connection string,
installing a driver (`psycopg`), and running `alembic upgrade head` against
the new database - no application code depends on SQLite specifics.

## Scraping framework

`app/scraping/` holds the strategy framework for pulling a title, description,
and image out of an item's URL:

- `base.py` - `ScraperStrategy` interface (`matches(url)` / `scrape(url)`)
  and the `ScrapedContent` result shape
- `og_tags.py` - shared helper that fetches a page and reads its Open Graph
  meta tags (`og:title`, `og:description`, `og:image`); takes a
  `user_agent` override since Instagram/Facebook need a crawler UA to serve
  their server-rendered markup, while most other sites (retailers, in
  particular) just want a normal browser UA
- `instagram.py`, `facebook.py` - social-post strategies, matching on
  hostname and delegating to `og_tags` with the crawler UA
- `generic.py` - catch-all fallback for everything else (most item links are
  ordinary retailer product pages), delegating to `og_tags` with a normal
  browser UA
- `registry.py` - picks the first strategy whose `matches()` returns true
  for a given URL; `generic.py` is registered last since it matches
  everything
- `service.py` - orchestrates a scrape and persists the outcome (success,
  failed, or unsupported) onto the item via `crud.save_scrape_result`

Adding support for a site that needs special handling later is just a new
`ScraperStrategy` subclass registered ahead of `GenericScraper` in
`registry.py`.

Note: some sites (Instagram/Facebook among them) gate content behind a login
wall or block automated requests outright, so a scrape can legitimately come
back `failed` even though a strategy matched. That's surfaced back to the UI
rather than treated as a crash - scraping is a nice-to-have on top of the
manually-entered fields, never a requirement.

## Deploying

Runs as a systemd service on the Digital Ocean droplet, reached through a
Cloudflare Tunnel (no inbound ports opened on the droplet) and gated by
Cloudflare Access - see `deploy/lists.service`.

One-time setup on the droplet:

```bash
sudo mkdir -p /opt/apps/lists && sudo chown deploy:deploy /opt/apps/lists
# as the deploy user:
git clone https://github.com/ecooperman/lists.git /opt/apps/lists
cd /opt/apps/lists
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
sudo cp deploy/lists.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now lists
```

Then add an ingress entry for `127.0.0.1:8030` to `/etc/cloudflared/config.yml`,
route DNS for its hostname (`cloudflared tunnel route dns <tunnel-name>
<hostname>`), and add a Cloudflare Access policy for that hostname.

Ongoing deploys are automatic: `.github/workflows/deploy.yml` runs on every
push to `main` - it SSHes in, pulls, reinstalls dependencies, runs `alembic
upgrade head`, and restarts the service. Needs these repo secrets set once
(Settings -> Secrets and variables -> Actions): `DO_HOST`, `DO_USER` (the
`deploy` user), `DO_SSH_KEY` (that user's private key).

## Notes

- Pages: `/` is the lists index (each list with how many items are left; click
  a row to open the list, or its arrow to expand its items in place - the same
  cards as on the list's own page: rename, check off, edit any field, delete or
  (in manual order) drag them into a new order right there; on a mouse the
  list's name and description edit in place too. Adding or importing items and
  the list's settings are on its own page),
  `/list.html?id=N` is one list's items (the same `page.html?id=N` pattern
  trip-planning uses), `/contacts.html` manages contacts and
  `/categories.html` manages categories, `/link-labels.html` manages link labels. Editing,
  locking and deleting a list is the "Edit list" button on that list's own
  page; "Import items" is next to it.
- An item's links live in `item_links` (address, optional label, position). The
  label is plain text copied onto the link, not a pointer into anyone's label list:
  a shared list is read by people who don't have your Link Labels page, and
  renaming or deleting a label there must not change what they see. The page is
  just each person's own dropdown choices (`link_labels`, unique per person ignoring
  case, drag order), modeled on categories; "Add new label..." in the dropdown adds
  to it on the spot, and a link whose label isn't in your list (an editor's own
  wording, a label since deleted) still shows it. The first link is the primary
  one: its site shows on the collapsed row (with "+N" for the others) and it is the
  one "Fetch preview" fetches; drag the handle to change which that is. Making a
  different link the first one discards the fetched preview (it was of the old one).
  On a mouse each label and address reads as text until clicked, like the other
  fields (on touch they are plain inputs); links save themselves as you edit them,
  like progress, not with the Save button.
- "Send a copy" is the list page's button (and each list's expanded card on the
  index) for anyone who can see the list; an item's "Copy links" button copies just
  its name and links. The text is made by the server (`app/sendcopy.py`) so an
  emailed copy can later match it exactly; the browser puts both the plain text and
  the rich version (labels become clickable links) on the clipboard, and remembers
  the last choices per list on that device only. Below Copy, the panel has an "Or
  email it to" box that sends the same copy by email (list page and index card, not
  the per-item Copy links).
- Categories (name, color, dark/light text, a drag order) are modeled on
  trip-planning's and time-management's, except a list has at most one. Set a
  list's from the dropdown inside its expanded card on the index (saves when
  you pick) or in "Edit list".
- The lists index has two views, chosen with the "Sort" dropdown (remembered
  per device in localStorage, not saved with any list):
  - **By category** (the default once at least one category exists): lists are
    grouped under a heading for each category, in the Categories page's order,
    with "No category" last; empty categories get no heading. The cards don't
    repeat the category, since the heading says it. Drag a list by its grip
    handle to reorder it *within* its category - the other categories' lists
    don't move, and a list can't be dragged under a different heading (use the
    category dropdown for that; the card stays open as it moves).
  - **Manual (flat)**: one list in your manual order, each card showing its
    category as a colored pill. Dragging here saves the order of every list, so
    it's only offered when the filter isn't narrowing what's shown.

  The category filter works in both views.
- A list can be locked: a locked list shows a "Locked" badge and its Delete
  button is disabled until you uncheck "Locked" and Save. Deleting an
  unlocked list that has items asks you to confirm and says how many items
  will be deleted with it; an empty list just asks for a plain confirm.
- Import is two steps - paste, "Preview" (shows exactly what will be created),
  then "Import N items" - so a bad paste never writes anything.
- Only `name` is required on an item - everything else (recipient,
  description, links, needed-by date) is optional and can be filled in later.
- Items are collapsed-by-default accordion cards - the same pattern as the
  jobs admin page in time-management (`jobs.html`/`jobs.js`): a single-line
  summary (name, recipient, first link's site, date) that expands in place into
  the full edit form, rather than a separate view/edit mode or a modal. The
  edit form's "List" dropdown moves the item to another list.
- Editing has two modes, chosen per device. With a mouse
  (`Global.supportsInlineEdit()`, from shared-assets) it's click-to-edit:
  - **Headers:** an item's (or, on the index, a list's) name in the
    accordion header is editable in place - click it, or Tab to it and press
    Enter - without expanding the card. Only the right-hand strip (badges and
    chevron) expands/collapses the card on a mouse device, and the gap between
    the title and that strip does nothing, so a click near the title can't
    expand instead of edit.
  - **Expanded fields:** each field in the expanded card also reads as text
    and edits the same way.
  - **Saving:** clicking away / Tab / Enter saves just that field, Esc
    cancels, a dropdown saves when you pick, and the summary row updates in
    place.

  On touch devices - where tap-to-edit competes with scrolling and a
  keyboard-dismiss would trigger a save - the whole header row is the
  expand/collapse button and the expanded card is the classic form with one
  Save button. Both are driven by the same field definitions in
  `itemFieldDefs()` in `static/item-card.js`, the module that builds an item's
  card for both the list page (`list.js`) and the expanded lists on the index
  (`lists.js`). Each page hands it a small context (the list, all lists, the
  contacts, and a `reload()`), so an item behaves the same in either place; on
  the index, checking off, deleting or moving an item also refreshes the
  header counts and any other open list it was moved into.
- "Add Item" is a toggle button that reveals an inline add form (again
  mirroring the jobs admin page's "+ Add New Job Opportunity"), not a modal.
- Ordering: each list is in manual order by default - drag an item by the
  grip handle at the left of its row (touch and mouse; done items stay at the
  bottom and can't be dragged). The same drag works on the lists index inside an
  expanded list; it re-reads the list's sort mode each time it opens, so a
  stale page can't overwrite the manual order. The "Sort" dropdown above the
  items switches the list to priority order, which is saved per list; the manual order is
  kept underneath and is what breaks ties, and dragging is off in that mode.
  New and imported items are added to the end of the list.
- Priority is a fixed 1-5 scale (an item may have none) so ordering means the
  same thing on every list, but each list names the levels itself: the
  defaults are Low, Medium, High, Critical, Blocker, and "Edit list" has five
  fields to rename them (or "Reset to defaults"). The item's badge, its
  dropdown and the index preview all show the list's own names.
- Progress: a slider (steps of 10) in the expanded item fills the item's row
  behind it and shows a percent badge; it saves on release and a done item
  hides it.
- Each item has a checkbox in its summary row to mark it done without
  expanding the card - done items sort to the bottom of the list and show
  with a struck-through name. `done_at` is recorded automatically when the
  checkbox is checked (and cleared if unchecked).
- "Who is it for?" is a dropdown of contacts, not a free-text field -
  contacts are managed separately on `/contacts.html` (linked from the nav
  bar), the same "categories" pattern used in time-management. Only
  `first_name` is required on a contact; `last_name`, `email`, and `address`
  are optional. A contact can't be deleted while an item still references
  them (409, mirroring the category-in-use check in time-management).
- The "Fetch preview" button only appears when an item has a link, and calls
  `POST /api/items/{id}/scrape`. It can be re-run any time (e.g. after a
  transient failure) via "Re-fetch preview", and lives inside the expanded
  card alongside the scraped preview (if any).
- **Expand all / Collapse all.** A small text button beside the count on the lists index ("All lists") and on a
  list's page ("Items"): it opens every card when any is closed, and closes them all once every one is open (it hides
  with fewer than two cards). Implemented once as `mountToggleAll` in `static/common.js`, which clicks each card's own
  toggle, so opening works exactly as by hand. On the index, expanding all loads every list's items.
- **Tracking costs.** A list's owner can tick "Track costs" in Edit list. Each item then has
  an *estimate* and a *final cost* (`estimate_cents`, `final_cents`: whole cents, the house
  money convention; both optional). An item counts at its final cost once that is entered,
  otherwise at its estimate (`cost_cents` on the item, `COALESCE(final, estimate)` in the totals;
  a final cost of 0 is a real answer). The list response then carries `cost_total_cents`,
  `cost_bought_cents` (done items) and `unpriced_count` (items with neither price); the page
  shows Total / Bought / Still to buy (= total minus bought) above the items, each item shows its
  price as a badge, and the lists index shows the total on the list's card. "Price (highest
  first)" becomes a sort option; turning tracking off puts a list sorted by price back to
  manual. Prices are kept (just not shown) when tracking is off or an item moves to a list that
  doesn't track costs. "Send a copy" has a "Prices and total" option (lists that track costs only): each item gets a
  `Price:` line and, when more than one item is copied, a closing `Total:` (with a note of how many have no price);
  it works for the clipboard copy and the emailed one (`prices` in the copy options).
- Every list shares the same item fields for now (including the gift-flavored
  "Who is it for?" / "Needed by"); per-list fields would be the next layer.

## To do

The running to-do list for all projects is `../TODO.md` (in the personal-projects
folder, one level up; not in git).

# Feature Specification: Existing CRM Baseline

**Feature Branch**: `001-existing-crm-baseline`

**Created**: 2026-11-08

**Status**: Draft

**Input**: Baseline of the existing academy CRM (backend `backend`, frontend `frontend`):
accounts, contacts, activities, lookup tables, dashboard, profile, sign-in. This spec records
what exists today so every later feature can preserve it ("keep all current features").

> **Important finding:** the two halves are not connected. The server side stores real
> accounts, contacts and activities behind sign-in. The screens show built-in sample data
> held only in the browser; anything entered there disappears on reload, and the sign-in
> screen accepts any input. The behavior below describes both halves, and notes the gap
> wherever they differ.

## User Scenarios & Testing _(mandatory)_

### User Story 1 - Manage client accounts (Priority: P1)

A team member keeps a list of client companies (accounts) with contact details, industry,
website, description and an active/inactive status. They browse the list, open one account
to see its details and related activity timeline, create new accounts and edit existing ones.

**Why this priority**: accounts are the anchor record every other record hangs off.

**Independent Test**: create an account, see it at the top of the list, open it, edit its
industry, and see the change on the detail page.

**Acceptance Scenarios**:

1. **Given** the accounts list, **When** the user chooses "New Account" and saves a name,
   **Then** the account appears first in the list with an initial-letter logo.
2. **Given** an account, **When** the user opens it, **Then** they see name, email, phone,
   industry, website, description, status, created date, last activity, a summary of
   related contacts/activities, and an activity timeline.
3. **Given** an account's detail page, **When** the user chooses "Edit Account" and saves,
   **Then** the changed values are shown.
4. **Given** an account address that does not exist, **When** it is opened, **Then**
   "Account not found" is shown.

---

### User Story 2 - Manage contacts (Priority: P1)

A team member keeps people (contacts), optionally linked to an account, with name, email,
phone, address, role/job title, notes and active/inactive status. They search the list,
open a contact, edit it, and see that contact's activities.

**Why this priority**: contacts are who the team actually talks to.

**Independent Test**: create a contact linked to an account, search for them by name,
open them and see their details.

**Acceptance Scenarios**:

1. **Given** the contacts list, **When** the user types in search, **Then** the list narrows
   to contacts matching the text.
2. **Given** the "New Contact" form, **When** the user picks an associated account from the
   existing accounts and saves, **Then** the contact appears first in the list.
3. **Given** a contact's detail page, **Then** it shows contact information, address, notes,
   account, created date, last activity, contact stats and an activity timeline, with
   "Edit" and "Add Activity" actions.
4. **Given** a contact address that does not exist, **Then** "Contact not found" is shown.

---

### User Story 3 - Log activities (Priority: P1)

A team member records interactions (Call, Email, Meeting or Note) with a date, a
description and a linked contact. They browse and search all activities, open one to see
details, and edit it.

**Why this priority**: the activity history is the CRM's memory of each relationship.

**Independent Test**: from a contact, add a Call activity with a description, then find it
in the activities list and in the contact's timeline.

**Acceptance Scenarios**:

1. **Given** the activity form, **When** the user saves without a description, **Then**
   saving is refused with "Description is required".
2. **Given** a contact, **When** the user adds an activity from that contact, **Then** the
   activity is linked to that contact and appears in their timeline.
3. **Given** the activities list, **Then** each row shows type, title, linked contact and
   date, with a search box and filters control.
4. **Given** an activity's detail page, **Then** it shows type, date/time, description/notes,
   associated contact and an "Edit Activity" action.

---

### User Story 4 - Sign in and reach protected pages (Priority: P1)

A person signs in to reach the CRM. Every page except sign-in requires being signed in.
The sign-in screen also offers a sign-up mode (full name, email, password, confirm password)
and a "Forgot password" link.

**Why this priority**: all data is meant to be private to the team.

**Independent Test**: open any CRM page while signed out and get sent to sign-in; sign in
and reach the dashboard.

**Acceptance Scenarios**:

1. **Given** a signed-out visitor, **When** they open any page, **Then** they are redirected
   to sign-in.
2. **Given** the server side, **When** a request arrives without valid credentials, **Then**
   it is refused.
3. **Given** valid credentials, **When** the person requests access, **Then** they receive a
   short-lived access credential and a longer-lived refresh credential.

---

### User Story 5 - Dashboard, profile and navigation (Priority: P2)

After sign-in the user lands on a dashboard with three tiles (total accounts, total
contacts, total activities, each with a "this month" change) that link to the lists, and a
"Create Your First Account" call to action. A sidebar links to all sections, a top bar has
a global search box and "New Account". A profile page shows the user's professional details,
performance figures, and notification and dark-mode toggles.

**Why this priority**: navigation and overview, not core data.

**Independent Test**: sign in, see the three tiles, click each one and land on its list.

**Acceptance Scenarios**:

1. **Given** the dashboard, **When** a tile is clicked, **Then** the matching list opens.
2. **Given** the profile page, **Then** it shows email, phone, employee ID, joined date and
   performance figures.

---

### User Story 6 - Maintain lookup lists (Priority: P3)

An administrator maintains three short lists: contact sources, contact statuses and
activity statuses. Each entry is a label of up to 20 characters.

**Why this priority**: supporting data; not yet used by contacts or activities.

**Independent Test**: add a contact source "Instagram" and see it in the list.

**Acceptance Scenarios**:

1. **Given** the contact-sources list, **When** an entry is added, edited or removed,
   **Then** the list reflects it.

### Edge Cases

- A contact's linked account is deleted: the server deletes the contact too, and that
  contact's activities with it (cascading removal).
- The user who created an account or contact is deleted: their accounts and contacts are
  deleted as well.
- An account or contact is created through the server: the creator is recorded
  automatically from the signed-in user.
- Lists longer than 20 items are split into pages of 20, with links to the next and
  previous pages.
- A contact has no first name: their display name is empty.

## Requirements _(mandatory)_

### Functional Requirements

**Accounts**
- **FR-001**: Users MUST be able to create, view, list, update and delete accounts.
- **FR-002**: An account MUST have a name (max 64 characters); email, phone (max 20),
  industry, website and description are optional.
- **FR-003**: Industry MUST be one of: Finance, Healthcare, Insurance, Legal, Manufacturing,
  Publishing, Real Estate, Software (server list). The screens currently offer a different
  list (Finance, Technology, Software, Manufacturing).
- **FR-004**: Accounts MUST record who created them and when; new accounts default to
  inactive on the server.

**Contacts**
- **FR-005**: Users MUST be able to create, view, list, update and delete contacts.
- **FR-006**: A contact MUST have an email; first name, last name, phone, address,
  description and linked account are optional.
- **FR-007**: Contacts MUST record who created them and when; new contacts default to
  inactive on the server.
- **FR-008**: The contacts list MUST be searchable by text.

**Activities**
- **FR-009**: Users MUST be able to create, view, list, update and delete activities.
- **FR-010**: An activity MUST have a description in the screens; on the server the
  description and linked contact are optional, and the creation time is recorded.
- **FR-011**: The screens MUST offer activity types Call, Email, Meeting and Note, and an
  activity date. The server does not yet store type or date (only creation time).

**Lookups**
- **FR-012**: Administrators MUST be able to create, view, list, update and delete contact
  sources, contact statuses and activity statuses (label, max 20 characters).

**Access & platform**
- **FR-013**: Every data operation MUST require a signed-in user.
- **FR-014**: The system MUST issue access and refresh credentials on sign-in, and renew
  access from a refresh credential.
- **FR-015**: Lists MUST be paginated at 20 items per page.
- **FR-016**: The system MUST publish interactive API documentation and a machine-readable
  API description.
- **FR-017**: The system MUST provide an administration back-office for staff users.

**Screens**
- **FR-018**: The interface MUST provide the dashboard, accounts list/detail, contacts
  list/detail, activities list/detail, profile and sign-in screens described above, with
  a sidebar and a top bar holding global search and "New Account".
- **FR-019**: Create/edit forms for accounts, contacts and activities MUST open as
  overlays from any screen.

### Key Entities

- **Account**: a client company. Name, email, phone, industry, website, description,
  active flag, creator, creation time. Has many contacts.
- **Contact**: a person. First/last name, email, phone, address, description, active flag,
  creator, creation time; optionally belongs to one account. Has many activities.
- **Activity**: an interaction. Description, creation time; optionally linked to one contact.
- **Contact Source / Contact Status / Activity Status**: short labeled lists, not yet
  linked to contacts or activities.
- **User**: a team member who signs in; creator of accounts and contacts.

## Success Criteria _(mandatory)_

### Measurable Outcomes

- **SC-001**: Every capability listed in FR-001 to FR-019 still works, backed by real stored
  data, after the production rebuild (verified by an acceptance checklist).
- **SC-002**: No record entered through the screens is lost on reload or sign-out.
- **SC-003**: A signed-out visitor cannot read or change any record (verified by tests).
- **SC-004**: Existing stored data survives the move to production storage without loss
  (record counts match before and after).

## Assumptions

- This spec documents behavior; it does not approve keeping the gaps. Later features
  (starting with 002 foundation) connect the screens to the server, replace sample data,
  and make sign-in real.
- Fields shown in the screens but missing on the server (contact role/job title, activity
  type and date, account "last activity", logo color, profile performance figures, employee
  ID) are treated as intended features to add, not to remove.
- Sign-up, "Forgot password", the notification and dark-mode toggles, the "this month"
  change figures, and the filter buttons are visual only today; their intended behavior is
  defined in later specs.
- The branding "Reliq" in the screens is placeholder branding to be replaced by Bizloop.
- Cascading removals (FR edge cases) are current behavior; the foundation spec is expected
  to replace them with safer rules in line with constitution principle IV.

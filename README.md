# FamilyOS for Home Assistant

A Home Assistant integration for [FamilyOS](https://github.com/onurceri/family-os), the self-hosted family organizer.
It brings the family's calendar, shopping lists, tasks and chores into Home Assistant, and lets Home Assistant add to
them. It talks to FamilyOS with an app key through FamilyOS's public API, so it only does what the key's role allows.

Needs FamilyOS 0.4.1 or newer and Home Assistant 2026.10 or newer. It polls FamilyOS (local polling, every 60 seconds by
default); FamilyOS says what changed, so asking is cheap.

You need a running FamilyOS first: see [FamilyOS](https://github.com/onurceri/family-os) and its guides
[Home Assistant](https://github.com/onurceri/family-os/blob/main/docs/guide/home-assistant.md) and
[Connected apps](https://github.com/onurceri/family-os/blob/main/docs/guide/connected-apps.md). This integration is the
other direction from FamilyOS's own Home Assistant extension: that one lets FamilyOS read Home Assistant, this one lets
Home Assistant read and change FamilyOS.

## Install

### From the Marketplace (Home Assistant 2026.11 or newer)

The easiest start is this link: [Add the FamilyOS repository to your Home Assistant](https://my.home-assistant.io/redirect/marketplace_repository/?owner=onurceri&repository=familyos-homeassistant&category=integration).

Or add it by hand:

1. Open **Settings → Marketplace** and select **Add from link** (upper right). The Marketplace first asks you to connect a GitHub account (you enter a code on github.com).
2. Enter `onurceri/familyos-homeassistant`; if asked for the type, choose **Integrations**. Select **Add**.
3. Open **FamilyOS**, download it, and restart Home Assistant if it asks.

### With HACS (Home Assistant 2026.10)

1. In HACS, open the menu (three dots), **Custom repositories**.
2. Add `https://github.com/onurceri/familyos-homeassistant` with the category **Integration**.
3. Find **FamilyOS** in HACS, download it and restart Home Assistant.

### By hand

Copy the `custom_components/familyos` folder into your Home Assistant `config/custom_components` folder and restart.

## Set up

1. **In FamilyOS**, as an admin, open **Settings → You → Connected apps** and press **Add an app**.
   - **Name**: "Home Assistant".
   - **Role**: what Home Assistant may do. A **Guest** app can only look (changes are refused). A **Member** app can
     change what a member can. Pick a role of your own to allow less.
   - **What happens to its changes**: *Changes apply* (what the role allows happens at once; for a Home Assistant you
     trust) or *Changes wait for approval* (every change becomes a suggestion a person approves in FamilyOS; for when an
     AI sits behind Home Assistant, a voice assistant, say).
   - **May act for**: leave empty unless you want to use *Act for* below.
   - **Key lasts**: how long the key is valid.
   - Copy the key when it appears. It is shown once.
2. **In Home Assistant**, open **Settings → Devices & services → Add integration**, choose **FamilyOS**, and enter your
   FamilyOS address (for example `http://192.168.1.20:3000` or `https://family.example.com`) and the key.
   Use an IP address or a real host name: `.local` names do not always resolve from Home Assistant's container.
   When FamilyOS runs as the Home Assistant app, the address is `http://4a24c910-familyos:3000` if its repository was added with the button or the exact URL; otherwise use Home Assistant's IP address with port 3000 (for example `http://192.168.1.20:3000`).

### Changing the key

- Rotation or a leaked key: add a new key to the app in FamilyOS, then in Home Assistant open **Settings → Devices &
  services → FamilyOS**, the **⋯** menu, **Reconfigure**, and enter it; then revoke the old key. A key for another
  FamilyOS (another address) is refused.
- If FamilyOS refuses the key (revoked or expired), Home Assistant asks for a new one (**Repair** on the integration).
- If the app is only paused in FamilyOS, there is no prompt: the entities show as unavailable and return after it is resumed.

## What you get

One device, **FamilyOS**, with:

| Entity | What it does |
|---|---|
| `calendar.familyos_calendar` | The family calendar. Shows events (repeating ones expanded), and can add, change and delete events, including one date of a repeating event. Its state is the event on now, or the next one. |
| `todo.familyos_shopping_<list>` | One for each shopping list. Add items, rename them, tick them off and put them back, delete them. Items keep their FamilyOS ids. New lists get their entity at the next poll. |
| `todo.familyos_tasks` | The family's tasks. Add, rename, set a due date (or date and time) and notes, complete, reopen and delete. |
| `sensor.familyos_chores_due_today` | How many chores are due today. The titles are in the `chores` attribute. |
| `sensor.familyos_chores_overdue` | How many chores are late, with their titles in `chores`. |
| `sensor.familyos_waiting_for_approval` | How many suggestions wait for a person to approve them in FamilyOS (the app's own, or those of the person it acts for). What each is about is in the `suggestions` attribute. Unavailable when the app's role may not propose. |

An entity becomes **unavailable** (not an error) when FamilyOS cannot be reached, when its feature is switched off in
FamilyOS (**Settings → Family → Extensions**), or when the app's role may not use it.

### Services

| Service | Fields | What it does |
|---|---|---|
| `familyos.post_note` | `text`, `pinned` | Puts a note on the family board. |
| `familyos.edit_note` | `note` (the id `post_note` answers with), and any of `text`, `paper`, `ends_on` | Changes a note. The app owns the notes it posts and can change them itself; for others, only the author or someone who manages the board may. |
| `familyos.remove_note` | `note` | Takes a note off the board. Same rule. |
| `familyos.complete_chore` | `chore` (title or id), `due_date` (default: the date it is due), `done_by` (member id) | Marks a chore done. An app is nobody, so give `done_by` or set *Act for* below. |

All take `config_entry_id` when you have more than one FamilyOS, and return `{status: applied | drafted, ...}` when
called with a response.

### Options

**Settings → Devices & services → FamilyOS → Configure**:

- **How often to ask FamilyOS**: 15 to 3600 seconds, 60 by default.
- **Act for**: the id of a family member this app may act for (it starts with `member_`; the app's *May act for* list
  in FamilyOS must include them). When set, every call is made **as that person**: it can do only what both the
  person and the app's role allow, their own things stay theirs (a chore marked done counts as theirs), and a
  supervised person's changes wait for approval. Left empty, the **app's own role** applies and nothing is done as
  anyone.

## When a change waits for approval

In *Changes wait for approval* mode, or when acting for a supervised person, a change becomes a suggestion. Home Assistant
shows a notification, **"Waiting for approval in FamilyOS: Milk"**, and keeps the item as it was until a person approves
it in FamilyOS and the next poll brings the result.

## Limits

- Changing **how an event repeats**, and changing or deleting **"this and following"** events, are refused from Home
  Assistant with a message. Change those in FamilyOS. Adding a repeating event (daily, weekly on chosen days, monthly,
  with an interval and an end date) works; other rules (`COUNT`, yearly, ...) are refused.
- A date of a repeating event moved in FamilyOS is an event of its own there; Home Assistant shows it as that series'
  instance (same `uid`), and only dates within the window it reads (about 60 days ahead) are known as moved.
- Shopping quantities and categories are not shown or set; an item is its title.

## Privacy and safety

The key is kept in Home Assistant's config entry (in `.storage` and in backups), so guard it like any token; a leaked key
can do no more than the app's role allows, and you can revoke it in FamilyOS. Home Assistant sends data only to the
FamilyOS address you gave.

## Languages and help

Languages: English, German, Spanish, Dutch, Turkish.

Issues: https://github.com/onurceri/familyos-homeassistant/issues; library bugs: the
[familyos-client](https://github.com/onurceri/familyos-client) repo.

## License

AGPL-3.0-or-later, the same as FamilyOS.

## Development

```bash
uv venv --python 3.14 .venv && source .venv/bin/activate
uv pip install -r requirements_test.txt
ruff check . && ruff format --check . && mypy custom_components/familyos
pytest tests
```

The tests mock the client ([familyos-client](https://github.com/onurceri/familyos-client)); nothing needs a running
FamilyOS.

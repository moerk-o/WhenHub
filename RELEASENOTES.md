### ✨ New Features

- **Services to create, update and delete events** ([#24](https://github.com/moerk-o/WhenHub/issues/24), [#25](https://github.com/moerk-o/WhenHub/issues/25))
  - `whenhub.create_event` creates a Trip, Milestone, Anniversary, Special Event, DST event or Custom Pattern from a script or automation, including bulk creation
  - `whenhub.update_event` changes any field the options flow can change, addressed by `device_id`; Custom Patterns can be changed field by field, dependent fields of a previous frequency or day rule are dropped automatically
  - `whenhub.delete_event` removes an event with its device and entities
  - Dates are plain ISO strings (`1983-04-17`), so a birthday decades back is a copy-paste instead of scrolling a date picker (see [#10](https://github.com/moerk-o/WhenHub/issues/10))
  - All three services return a response (created device, changed fields with old and new value, removed entities); fourteen translated error messages name the field and the problem
  - See the [Services section of the README](https://github.com/moerk-o/WhenHub/blob/main/README.md#services) for all fields, responses and examples

- **Clearer Repairs notifications** ([#49](https://github.com/moerk-o/WhenHub/issues/49))
  - Titles name the event type and the event: *Milestone "School start" expired* instead of *WhenHub event expired: School start*
  - The expiry dialog says what OK does before you press it, and how to keep the event instead
  - Dates follow the language of the user (`2026-08-26` in English, `26.08.2026` in German)

- **Help texts on every form field**: each field in the setup and options dialogs now explains what it does, including all Custom Pattern steps

- **Marketplace ready**: the integration shows up correctly in the Home Assistant Marketplace and the "Add integration" dialog

### 🐞 Bug Fixes

- **Day counters used the wrong time zone and rolled over late** ([#37](https://github.com/moerk-o/WhenHub/issues/37))
  - "Today" now comes from the Home Assistant time zone instead of the process time zone; in containers without `TZ` the day could be wrong for hours
  - All sensors, the calendar and the expiry notification switch exactly at local midnight instead of up to an hour later

- **Editing an event lost entity customizations** ([#36](https://github.com/moerk-o/WhenHub/issues/36))
  - Renamed entity IDs, areas, icons and disabled entities survive every change to an event; URL and Memo sensors still disappear when their field is cleared

- **Custom Pattern image upload was never saved** ([#34](https://github.com/moerk-o/WhenHub/issues/34)): uploaded images for Custom Pattern events are stored again, and replacing an existing image works. Thanks to [@isi-collab](https://github.com/isi-collab) for the precise report, cause included.

- **4th Advent one week early** ([#45](https://github.com/moerk-o/WhenHub/issues/45)): when Christmas Eve is a Sunday (2028, 2034), it is the 4th Advent itself

- **Trips one day short in the calendar** ([#46](https://github.com/moerk-o/WhenHub/issues/46)): the Home Assistant calendar shows the last day of a trip, and the calendar entity is `on` on that day

- **Calendar ignored entity date sources** ([#27](https://github.com/moerk-o/WhenHub/issues/27)): the calendar now uses the same resolved dates as the sensors; an event whose date source is unavailable is skipped instead of shown with a placeholder date

- **Image entity state** ([#23](https://github.com/moerk-o/WhenHub/issues/23)): the event image entity reports when the image last changed instead of `idle`, so dashboards refresh the picture

- **Repairs issue outlived its event** ([#28](https://github.com/moerk-o/WhenHub/issues/28)): deleting an event removes its "date source entity removed" notification

- **Double reload on update** ([#29](https://github.com/moerk-o/WhenHub/issues/29)): `update_event` reloads the event once

### 🔧 Infrastructure

- Tests run on the official `pytest-homeassistant` package

- Code modernized to current Home Assistant APIs; nothing changes for users

### ⚠️ Breaking Changes

- **Minimum Home Assistant version is 2024.12** (declared in `hacs.json`).

**Full Changelog**: https://github.com/moerk-o/WhenHub/compare/v3.0.0...v3.1.0

---

# v3.0.0

### 💣 Breaking Changes

- **Entity IDs are now standardized to English keys** ([#14](https://github.com/moerk-o/WhenHub/issues/14))

  A common use case for WhenHub is building reusable dashboard cards and automations — a card that shows the countdown for any trip, or an automation that triggers when any anniversary is today. To make this work, you need to be able to predict the entity IDs without looking them up first.

  That was not reliably possible before: entity IDs were generated from the translated sensor name, so the same sensor had different IDs depending on the Home Assistant system language. On a German installation, the event date sensor was called `sensor.mein_urlaub_ereignisdatum` — on an English one, `sensor.my_vacation_event_date`. Sharing a dashboard card or automation between two HA instances simply did not work without manual adjustments.

  **Starting with v3.0.0, entity IDs always use a fixed English type key as their suffix**, regardless of the HA language setting. A sensor that was `ereignisdatum` on German is now `event_date` everywhere. This makes entity IDs predictable, shareable, and template-friendly.

  **Migration: all entity IDs are automatically renamed on first startup after the update.** No manual action is required for the migration itself — but if you have existing dashboards, automations, or scripts that reference WhenHub entity IDs, **you will need to update those references.**

  **Affected suffixes (all installations):**

  | Old suffix | New suffix |
  |---|---|
  | `days_until_start` | `days_until` |
  | `trip_days_remaining` | `trip_left_days` |
  | `trip_percent_remaining` | `trip_left_percent` |
  | `daylight_saving_time_active` | `is_dst_active` |

  **Additional suffixes affected on non-English Home Assistant installations** (e.g. German): all entity ID suffixes were previously in the system language and are now standardized to English.

  **Example (German installation):**
  - Before: `sensor.johns_geburtstag_ereignisdatum`
  - After: `sensor.johns_geburtstag_event_date`

### ✨ New Features

- **Entity as date source** ([#9](https://github.com/moerk-o/WhenHub/issues/9))
  - Trip, Milestone, and Anniversary events can now use a Home Assistant entity (`device_class: date` or `timestamp`) as their date source instead of a fixed date
  - Enable per date field via the toggle next to the date input in the config/options flow
  - The coordinator reads the entity state on every update — date changes are reflected immediately
  - When an entity source is active, the **Event Date** sensor shows a different icon (`mdi:calendar-sync`) and exposes the source entity ID as an attribute


- **Expiry Notifications** ([#13](https://github.com/moerk-o/WhenHub/issues/13))
  - Trip, Milestone, and Custom Pattern events can now notify you when they expire
  - An actionable issue appears in **Settings → System → Repairs** with a one-click removal flow
  - Enable per event via the "Notify when expired" toggle (off by default)
  - Auto-resolves if you update the event dates so it is no longer expired

### 🐞 Bug Fixes

- **Image upload validation** ([#12](https://github.com/moerk-o/WhenHub/issues/12))
  - Uploaded files are now validated server-side: only JPEG, PNG, WebP and GIF are accepted
  - Files larger than 5 MB are rejected with a clear error message
  - Options flow now shows translated error messages (previously displayed raw error keys)


### 📝 Documentation

- For the complete v2.x.x release history, see [RELEASENOTES_v2.md](RELEASENOTES_v2.md)

**Full Changelog**: https://github.com/moerk-o/WhenHub/compare/v2.3.0...v3.0.0

---

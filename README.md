# WhenHub

> Countdowns, day counters and calendar entries for trips, milestones, anniversaries and holidays in Home Assistant.

[![GitHub Release](https://img.shields.io/github/v/release/moerk-o/WhenHub?style=flat-square)](https://github.com/moerk-o/WhenHub/releases)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg?style=flat-square)](https://opensource.org/licenses/MIT)

## Overview

**The origin story:** The kids kept asking "How much longer until vacation?" or "How many days until my birthday?". I thought, there's got to be something I can do with Home Assistant! Now WhenHub displays an image of the event on the tablet with a big number showing the remaining days and the duration as text below.

Every event you add becomes a device with sensors, binary sensors and an image entity. You can use them in dashboards, templates and automations.

### Event Types

| Type | What it tracks | Example |
|---|---|---|
| [Trip](#trip-events) | A period with a start and an end date | Vacation, visiting grandma |
| [Milestone](#milestone-events) | A single date that happens once | School event, the day the new pet arrives |
| [Anniversary](#anniversary-events) | A date that repeats every year | Birthday, wedding day |
| [Special Event](#special-events) | Predefined holidays and daylight saving time changes | Christmas Eve, Easter, next clock change |
| [Custom Pattern](#custom-pattern) | Your own repeating rule (a Special Event category) | Mother's Day, every other Monday |

In addition:

- The [WhenHub Calendar](#whenhub-calendar) shows your events in the Home Assistant calendar.
- Three [services](#services) create, change and remove events from automations and scripts.
- [Repairs notifications](#repairs-notifications) tell you when an event has expired or a date source is broken.

## Installation

Requires Home Assistant 2024.12 or newer.

### Marketplace (Home Assistant 2026.11 and newer)

1. Go to **Settings** → **Marketplace** and search for "WhenHub"
2. Open the repository page and select **Install** — restart Home Assistant when the Marketplace asks for it
3. Go to **Settings** → **Devices & Services** → **Add Integration**
4. Search for "WhenHub" and follow the configuration wizard

### HACS (Home Assistant 2026.10 and older)

1. Open HACS in your Home Assistant instance
2. Search for "WhenHub"
3. Click **Download**
4. Restart Home Assistant
5. Go to **Settings** → **Devices & Services** → **Add Integration**
6. Search for "WhenHub" and follow the configuration wizard

### Manual

1. Download the latest version from the [Releases page](https://github.com/moerk-o/WhenHub/releases)
2. Extract the files to the `custom_components/whenhub` directory of your Home Assistant installation
3. Restart Home Assistant
4. Go to **Settings** → **Devices & Services** → **Add Integration**
5. Search for "WhenHub" and follow the configuration wizard

## Configuration

### Adding an Event

1. Go to **Settings** → **Devices & Services** → **Add Integration** and search for "WhenHub".
2. Choose the event type: Trip, Milestone, Anniversary, Special Event or WhenHub Calendar.
3. Fill in the form. Each field has a short help text.

![Choosing the event type](assets/add-event-type.png)

WhenHub suggests a name, for example "Trip", "Christmas Eve" or "Yearly Pattern". If the name is already taken, it appends a number ("Trip 2"). You can change the name in the dialog Home Assistant shows after setup.

Add one entry per event. Each entry creates its own device.

### Optional Fields

These fields appear in the forms of several event types. They are all optional.

| Field | Event types | What it does |
|---|---|---|
| **Upload image** / **Or enter image path** | All | The picture of the event entity. See [Image Management](#image-management). |
| **URL** | All | A link, for example to a booking page. Creates a **URL** sensor. |
| **Memo** | All | Free-text notes, Markdown is supported. Creates a **Memo** sensor. |
| **Notify when expired** | Trip, Milestone, Custom Pattern | Shows a notification in Repairs once the event is over. Off by default. See [Expiry Notifications](#expiry-notifications). |

The URL and Memo sensors exist only while their field has a value. Clear the field and the sensor is removed. Home Assistant limits a state to 255 characters: a longer memo or URL makes the sensor show `unknown`.

### Entity as Date Source

Trip, Milestone and Anniversary events can take a date from another Home Assistant entity instead of a fixed date. The entity needs the device class `date` or `timestamp`.

1. Turn on **Use an HA entity as … date source** next to the date field.
2. In the next step, pick the entity.

WhenHub reads the entity whenever its state changes. A timestamp is converted to the local date.

- The **Event date** sensor shows the icon `mdi:calendar-sync` and an attribute with the source entity ID.
- While the entity is `unavailable` or `unknown`, or its state is not a valid date, the sensors of the event are unavailable.
- If the entity gets a new entity ID, WhenHub follows the rename automatically.
- If the entity is deleted, or a trip's end date from an entity falls before its start date, a [Repairs notification](#repairs-notifications) appears.

### Changing an Event

1. Go to **Settings** → **Devices & Services** → **WhenHub**.
2. Select **Configure** on the event.
3. Change the settings and save. The event reloads with the new values.

| Event type | What you can change |
|---|---|
| Trip | Dates or date entities, image, URL, memo, expiry notification |
| Milestone | Date or date entity, image, URL, memo, expiry notification |
| Anniversary | Date or date entity, image, URL, memo |
| Special Event | Holiday (within its category), image, URL, memo |
| Daylight Saving Time | Region, change, image, URL, memo |
| Custom Pattern | All pattern steps, image, URL, memo, expiry notification (only with an end condition) |
| WhenHub Calendar | Scope, type filter or event selection |

You cannot change the event type or the Special Event category. Create a new event instead.

Changes you made to the entities stay when you edit an event. This includes entity IDs, names, icons, areas and disabled entities. When you rename an event, its entity IDs stay the same.

### Entity Names and IDs

Entity IDs are built from the event name and a fixed English key, for example `sensor.business_trip_days_until`. The key does not depend on the Home Assistant language. The tables in the event type sections list the name shown in Home Assistant (English) and the key.

The sensor with the key `days_until` is named "Days until start" for every event type.

### When Values Change

All day counters use the time zone configured in Home Assistant. The sensors move to the next day at local midnight. WhenHub also refreshes every hour as a safety net. Events with an entity as date source update as soon as that entity changes.

## Trip Events

A trip has a start date and an end date.

### Configuration

| Field | Description |
|---|---|
| **Start date** | The day the trip begins. Or an entity, see [Entity as Date Source](#entity-as-date-source). |
| **End date** | The day the trip ends. It must be after the start date. Or an entity. |
| Optional fields | Image, URL, memo, **Notify when expired** (when the end date has passed). See [Optional Fields](#optional-fields). |

### Available Entities

![Device page of a trip](assets/device-page.png)

| Entity | Key | Description |
|---|---|---|
| Days until start | `days_until` | Days until the start date. 0 on the start day, negative afterwards. |
| Days until end | `days_until_end` | Days until the end date. 0 on the end day, negative afterwards. |
| Event date | `event_date` | The start date (timestamp). Attributes below. |
| Trip days remaining | `trip_left_days` | During the trip: the days left, today included. 0 before and after the trip. |
| Trip percent remaining | `trip_left_percent` | 100 % before the start, goes down during the trip, 0 % on the last day and after. |
| Trip starts today | `trip_starts_today` | Binary sensor, on on the start day |
| Trip active today | `trip_active_today` | Binary sensor, on from the start day to the end day |
| Trip ends today | `trip_ends_today` | Binary sensor, on on the end day |
| Event image | `event_image` | Image entity, see [Image Management](#image-management) |
| URL, Memo | `url`, `memo` | Only when the field is set |

Attributes of **Event date**:

| Attribute | Description |
|---|---|
| `event_name` | Name of the event |
| `event_type` | `trip` |
| `end_date` | End date, `YYYY-MM-DD` |
| `trip_duration_days` | Length of the trip in days, start and end day included |
| `breakdown_years` … `breakdown_days` | Countdown until the start, see [Countdown Breakdown Attributes](#countdown-breakdown-attributes) |
| `start_date_source_entity` | Only when the start date comes from an entity |
| `end_date_source_entity` | Only when the end date comes from an entity |

## Milestone Events

A milestone has a single date that happens once.

### Configuration

| Field | Description |
|---|---|
| **Target date** | The important day. Or an entity, see [Entity as Date Source](#entity-as-date-source). |
| Optional fields | Image, URL, memo, **Notify when expired** (when the target date has passed). See [Optional Fields](#optional-fields). |

### Available Entities

| Entity | Key | Description |
|---|---|---|
| Days until start | `days_until` | Days until the target date. 0 on the day, negative afterwards. |
| Event date | `event_date` | The target date (timestamp). Attributes below. |
| Is today | `is_today` | Binary sensor, on on the target date |
| Event image | `event_image` | Image entity, see [Image Management](#image-management) |
| URL, Memo | `url`, `memo` | Only when the field is set |

Attributes of **Event date**: `event_name`, `event_type` (`milestone`), `breakdown_years` … `breakdown_days` ([Countdown Breakdown Attributes](#countdown-breakdown-attributes)) and `date_source_entity` (only when the date comes from an entity).

## Anniversary Events

An anniversary repeats every year on the date of the original event.

### Configuration

| Field | Description |
|---|---|
| **Original date** | The date of the first event, for example the birth date. Or an entity, see [Entity as Date Source](#entity-as-date-source). |
| Optional fields | Image, URL, memo. See [Optional Fields](#optional-fields). |

### Available Entities

| Entity | Key | Description |
|---|---|---|
| Days until next | `days_until_next` | Days until the next anniversary. 0 on the day. |
| Days since last | `days_since_last` | Days since the most recent anniversary. 0 on the day. |
| Event date | `event_date` | Date of the next anniversary (timestamp), today on the day itself. Attributes below. |
| Occurrences count | `occurrences_count` | How often the date has occurred, the original date and today included |
| Next date | `next_date` | Date of the next anniversary (timestamp), same as Event date |
| Last date | `last_date` | Date of the most recent anniversary (timestamp), today on the day itself |
| Is today | `is_today` | Binary sensor, on on the anniversary |
| Event image | `event_image` | Image entity, see [Image Management](#image-management) |
| URL, Memo | `url`, `memo` | Only when the field is set |

Attributes of **Event date**:

| Attribute | Description |
|---|---|
| `event_name` | Name of the event |
| `event_type` | `anniversary` |
| `initial_date` | Original date, `YYYY-MM-DD` |
| `years_on_next` | Number of years at the next anniversary |
| `breakdown_years` … `breakdown_days` | Countdown until the next anniversary, see [Countdown Breakdown Attributes](#countdown-breakdown-attributes) |
| `date_source_entity` | Only when the date comes from an entity |

### Leap Year Handling

If the original date is February 29, the anniversary falls on February 28 in years that are not leap years.

## Special Events

Special events are holidays and daylight saving time changes that repeat every year. WhenHub calculates the dates itself.

### Configuration

1. **Event category**: Traditional Holidays, Calendar Holidays, Daylight Saving Time or Custom Pattern.
2. Depending on the category:
   - Traditional and Calendar Holidays: pick the **Special event** from the list below.
   - Daylight Saving Time: pick the **Region** and the **Event type**, see [Daylight Saving Time](#daylight-saving-time-dst).
   - Custom Pattern: a guided setup follows, see [Custom Pattern](#custom-pattern).
3. Optional fields: image, URL, memo. See [Optional Fields](#optional-fields).

### Available Entities

| Entity | Key | Description |
|---|---|---|
| Days until start | `days_until` | Days until the next occurrence. 0 on the day. |
| Days since last | `days_since_last` | Days since the previous occurrence. On the day itself, this counts from the year before. |
| Event date | `event_date` | Date of the next occurrence (timestamp), today on the day itself. Attributes below. |
| Next date | `next_date` | Same as Event date |
| Last date | `last_date` | Date of the previous occurrence (timestamp), before today |
| Is today | `is_today` | Binary sensor, on on the day |
| Daylight Saving Time active | `is_dst_active` | Binary sensor, only for DST events. On while summer time is in effect. The icon changes with the state. |
| Event image | `event_image` | Image entity, see [Image Management](#image-management) |
| URL, Memo | `url`, `memo` | Only when the field is set |

Attributes of **Event date**:

| Attribute | Description |
|---|---|
| `event_name` | Name of the event |
| `event_type` | `special` |
| `special_type` | Holiday key, for example `christmas_eve`. Empty for DST events. |
| `special_name` | Internal holiday name from WhenHub's list (German, for example `Heilig Abend`). Empty for DST events. |
| `breakdown_years` … `breakdown_days` | Countdown until the next occurrence, see [Countdown Breakdown Attributes](#countdown-breakdown-attributes) |

### Available Special Events

The key is what the [services](#services) use in `special_type`.

#### Traditional Holidays (11 Events)

| Holiday | Key | Date |
|---|---|---|
| Christmas Eve | `christmas_eve` | December 24 |
| Christmas Day | `christmas_day` | December 25 |
| Boxing Day | `boxing_day` | December 26 |
| Halloween | `halloween` | October 31 |
| St. Nicholas Day | `nikolaus` | December 6 |
| Easter Sunday | `easter` | Calculated, see [Date Calculation Details](#date-calculation-details) |
| Pentecost Sunday | `pentecost` | 49 days after Easter Sunday |
| 1st Advent | `advent_1` | Three weeks before the 4th Advent |
| 2nd Advent | `advent_2` | Two weeks before the 4th Advent |
| 3rd Advent | `advent_3` | One week before the 4th Advent |
| 4th Advent | `advent_4` | The last Sunday on or before December 24 |

#### Calendar Holidays (2 Events)

| Holiday | Key | Date |
|---|---|---|
| New Year's Day | `new_year` | January 1 |
| New Year's Eve | `new_years_eve` | December 31 |

#### Daylight Saving Time (DST)

Tracks the days when the clocks change. The region is preselected from your Home Assistant time zone (EU if no region matches). You can change it.

| Region | Key | Summer time starts | Winter time starts |
|---|---|---|---|
| EU | `eu` | Last Sunday of March | Last Sunday of October |
| USA | `usa` | 2nd Sunday of March | 1st Sunday of November |
| Australia | `australia` | 1st Sunday of October | 1st Sunday of April |
| New Zealand | `new_zealand` | Last Sunday of September | 1st Sunday of April |

| Event type | Key | Counts down to |
|---|---|---|
| Next change | `next_change` | The next change, summer or winter time |
| Summer time | `next_summer` | The next start of summer time |
| Winter time | `next_winter` | The next start of winter time |

Every DST event also has the **Daylight Saving Time active** binary sensor.

### Date Calculation Details

#### Easter Algorithm

Easter Sunday is calculated with the Gauss Easter algorithm for the Gregorian calendar. This gives the Western (Catholic and Protestant) date. No lunar data or external service is needed. Pentecost is derived from it.

#### Advent Calculation

WhenHub takes December 24 and goes back to the last Sunday on or before it. That Sunday is the 4th Advent. The 3rd, 2nd and 1st Advent are one, two and three weeks earlier. If December 24 itself is a Sunday, as in 2028, December 24 is the 4th Advent.

## Custom Pattern

Custom Pattern lets you define your own repeating rule — from simple "every Monday" to "4th Thursday of November every year". It is a category of Special Events. The pattern follows the [RFC 5545 iCalendar RRULE standard](https://www.rfc-editor.org/rfc/rfc5545), the same standard Google Calendar, Outlook and Apple Calendar use.

### Why Custom Pattern?

Many recurring dates follow weekday rules and move every year. Without Custom Pattern you would update them by hand each year. Examples (sorted by calendar date):

| # | Event | Rule |
|---|-------|------|
| 1 | **Early May Bank Holiday** (UK) | 1st Monday in May |
| 2 | **Mother's Day** (DE/AT/CH/US/...) | 2nd Sunday in May |
| 3 | **Memorial Day** (US) | Last Monday in May |
| 4 | **Tag der Deutschen Einheit** (DE) | October 3 (fixed) |
| 5 | **Fars dag** (Father's Day, Sweden) | 2nd Sunday in November |
| 6 | **Thanksgiving** (US) | 4th Thursday in November |
| 7 | **Your team meeting** | Every Monday |
| 8 | **Medication reminder** | Every 3 days |
| 9 | **Quarterly review** | First Monday of every 3rd month |

→ [See the example configurations below](#example-configurations)

### Configuration Flow

Choose **Special Event** → **Custom Pattern**. The steps that follow depend on the frequency.

![Custom Pattern: yearly pattern step](assets/custom-pattern-step.png)

**Step 1 — Frequency, anchor date, interval**

| Field | Description |
|-------|-------------|
| **Frequency** | Yearly, Monthly, Weekly or Daily |
| **Anchor date** | The starting point of the pattern, for example `2020-01-01`. Occurrences are counted from here. A date in the past is fine. |
| **Repeat every N times** | `1` = every year/month/week/day, `2` = every other one, up to 99 |

**Step 2 — Rules for the period**

- *Yearly:* choose the **Month** and the **Day rule**.
- *Monthly:* choose the **Day rule**.
- *Weekly:* choose one or more **Days of the week**, for example Monday, Wednesday and Friday.
- *Daily:* no extra step, the end condition follows.

Day rules (Yearly and Monthly):

| Rule | Next step asks for | Example |
|------|---------|---------|
| Nth weekday | **Occurrence** (1st to 4th) and **Weekday** | 2nd Sunday in May → Mother's Day |
| Last weekday | **Weekday** | Last Monday in May → Memorial Day |
| Fixed day of month | **Day of month** (1–31) | The 15th of each month |

With a fixed day, months that do not have that day are skipped. Day 31 only occurs in months with 31 days.

**Step 3 — End condition**

| Option | Meaning |
|--------|---------|
| No end | Repeats forever |
| Until a specific date | Repeats until the **Last date**, that date included |
| After a number of occurrences | Stops after the **Total occurrences** (1–9999), counted from the anchor date |

**Step 4 — Image, URL and Memo**

The [optional fields](#optional-fields) image, URL and memo. **Notify when expired** is not part of the setup. Once the pattern has an end condition, you find it on this step when you [change the event](#changing-an-event).

### Example Configurations

All examples use the end condition "No end".

| # | Event | Frequency, interval | Anchor date | Rule | Next date |
|---|---|---|---|---|---|
| 1 | Early May Bank Holiday (UK) | Yearly, 1 | 2020-01-01 | May → Nth weekday → 1st → Monday | May 3, 2027 |
| 2 | Mother's Day (DE/AT/CH/US/...) | Yearly, 1 | 2020-01-01 | May → Nth weekday → 2nd → Sunday | May 9, 2027 |
| 3 | Memorial Day (US) | Yearly, 1 | 2020-01-01 | May → Last weekday → Monday | May 31, 2027 |
| 4 | Tag der Deutschen Einheit (DE) | Yearly, 1 | 2020-01-01 | October → Fixed day of month → 3 | October 3, 2027 |
| 5 | Fars dag (Sweden) | Yearly, 1 | 2020-01-01 | November → Nth weekday → 2nd → Sunday | November 14, 2027 |
| 6 | Thanksgiving (US) | Yearly, 1 | 2020-01-01 | November → Nth weekday → 4th → Thursday | November 25, 2027 |
| 7 | Your team meeting | Weekly, 1 | Any Monday | Days of the week: Monday | Every Monday |
| 8 | Medication reminder | Daily, 3 | First intake date | — | Every 3rd day. Use "After a number of occurrences" if the course is finite. |
| 9 | Quarterly review | Monthly, 3 | 2026-01-01 | Nth weekday → 1st → Monday | January 4, 2027 (after January 5, April 6, July 6 and October 5, 2026) |

### Available Entities

| Entity | Key | Description |
|---|---|---|
| Days until start | `days_until` | Days until the next *future* occurrence. Never 0, see below. |
| Days since last | `days_since_last` | Days since the most recent occurrence. 0 on an occurrence day. |
| Event date | `event_date` | Date of the next future occurrence (timestamp). Attributes below. |
| Next date | `next_date` | Same as Event date. Never today, even when today is an occurrence. |
| Last date | `last_date` | Date of the most recent occurrence (timestamp), today included |
| Occurrence count | `occurrence_count` | How often the pattern has occurred since the anchor date, today included |
| Is today | `is_today` | Binary sensor, on on an occurrence day |
| Event image | `event_image` | Image entity, see [Image Management](#image-management) |
| URL, Memo | `url`, `memo` | Only when the field is set |

Attributes of **Event date**: `event_name`, `event_type` (`special`), `cp_freq` (the frequency), `occurrence_count` and `breakdown_years` … `breakdown_days` ([Countdown Breakdown Attributes](#countdown-breakdown-attributes)).

### The Anchor Date

The anchor date defines where counting starts. For Weekly patterns it sets the phase: with an interval above 1 it decides which weeks are "on". For Daily patterns it is the starting point of the interval. For Yearly and Monthly patterns with an interval above 1 it decides which years or months count.

**Tip:** For "every other Monday", set the anchor date to a Monday that should be an occurrence. The pattern then fires on every second Monday from there.

### Occurrence Count vs. Days Until

On an occurrence day:
- `is_today` is `on`
- `last_date` is today
- `next_date` is the next *future* occurrence
- `days_until` counts the days to the next future occurrence (not 0)
- `occurrence_count` includes today

## WhenHub Calendar

The WhenHub Calendar shows your WhenHub events in the Home Assistant calendar, like any other calendar integration. It creates a single calendar entity instead of sensors.

![WhenHub events in the Home Assistant calendar](assets/calendar-view.png)

### Configuration

Choose **WhenHub Calendar** as the event type and set the **Scope**:

- **All events** — every WhenHub event
- **Filter by type** — only the event types you select (Trip, Milestone, Anniversary, Special Event). Custom Pattern and DST events count as Special Events.
- **Select specific events** — pick individual events by name

The suggested name follows your Home Assistant language ("WhenHub Calendar" or "WhenHub Kalender"). A number is appended if the name is taken. You can change the name in the dialog Home Assistant shows after setup.

### Multiple Calendars

For most users, one calendar with all events is enough.

If you want more, add further WhenHub Calendars with different scopes, for example one for all events and one for trips only. Each calendar is a separate entry and a separate calendar in Home Assistant.

### Available Entities

| Entity | Description |
|---|---|
| Calendar entity, named like the calendar | `on` while one of its events is active today (a trip is running, its last day included, or a milestone, anniversary, special event or pattern occurs today), otherwise `off` |

### How Events Appear in the Calendar

All events are all-day events.

| WhenHub type | In the calendar |
|---|---|
| Trip | One event from the start date to the end date, both days included |
| Milestone | One event on the target date |
| Anniversary | Every year, with the number of years, for example "Birthday Jon (16.)" |
| Special Event | Every year on the calculated date |
| Custom Pattern | Every occurrence within the range the calendar shows |

> **Events with a date from an entity:** The calendar shows the date the entity currently reports — the same date the sensors show — and follows it when the entity changes. While the source entity is unavailable or unknown, the event is left out of the calendar instead of being shown with an outdated date. It reappears as soon as the entity delivers a valid date again.

### Changing the Calendar

Select **Configure** on the calendar entry to change the scope, the type filter or the event selection. The calendar reloads after saving. The device model on the integration page shows the current scope.

## Image Management

Every event has an **Event image** entity. Without an image of your own, WhenHub generates a default image with the color of the event type:

| Event type | Default image |
|---|---|
| Trip | Blue background with a star |
| Milestone | Red background with a flag |
| Anniversary | Pink background with a heart |
| Special Event (all categories) | Purple background with a star |

![Event image entity](assets/image-card.png)

### Adding an Image

The form has two fields. Use one or both:

1. **Upload image** — drag and drop a file or click to select it. The image is stored in the WhenHub entry, so there are no files to manage on the server. Supported formats: JPEG, PNG, WebP, GIF. Maximum file size: 5 MB.
2. **Or enter image path** — a path to an image on your Home Assistant server. `/local/images/trip.jpg` points to `www/images/trip.jpg` in your configuration directory. An absolute file path also works. If the file is missing, the default image is shown.

If you fill in both, the uploaded file wins.

### Changing or Removing an Image

Select **Configure** on the event, then:

- Upload a new file to replace the current image.
- Turn on **Remove current image** and save to go back to the default image. This option appears only when the event has an image.
- If you upload nothing, the current uploaded image stays.

### Image Entity

You can use the image entity in dashboards, for example in a picture entity card.

**State:** the ISO timestamp of the last image change (`image_last_updated`), as Home Assistant requires for image entities. The timestamp is renewed whenever the event is changed or Home Assistant restarts. This tells the frontend to load the image again instead of showing a cached copy.

**Attributes:**

| Attribute | Description |
|---|---|
| `image_type` | `"user_defined"` (your image) or `"system_defined"` (default image) |
| `image_path` | The path for path-based images, `"base64_data"` for uploads, or `"default_svg"` |

## Countdown Breakdown Attributes

The **Event date** sensor of every event type splits the remaining time into parts. Use them in cards or templates to build countdown text in your own language.

| Attribute | Description |
|---|---|
| `breakdown_years` | Years (integer) |
| `breakdown_months` | Months (integer) |
| `breakdown_weeks` | Weeks (integer) |
| `breakdown_days` | Days (integer) |

The values use fixed approximations: 365 days per year and 30 days per month. On the day itself and after the date has passed, all four are 0.

## Repairs Notifications

WhenHub reports in **Settings** → **System** → **Repairs** when an event needs your attention.

| Notification | When it appears | How it goes away |
|---|---|---|
| **WhenHub event expired** | The event is over and **Notify when expired** is on | Select **Fix** and remove the event, change the event to a future date, or turn the option off |
| **Date source entity removed** | An entity used as a date source was deleted. The sensors of the event are unavailable. | The entity comes back, or you choose another entity or a fixed date, or you delete the event |
| **Trip date order invalid** | A trip's end date from an entity is before its start date. The sensors of the trip are unavailable. | Automatically, once the end date is after the start date again |

![Expiry notification in Repairs](assets/repairs-expired.png)

### Expiry Notifications

WhenHub can tell you when an event is over, so you can remove it.

**Supported event types:**
- **Trip** — the day after the end date
- **Milestone** — the day after the target date
- **Custom Pattern** — when the pattern has no more future occurrences. Only with an end condition.

**How to enable:** Turn on **Notify when expired**. For trips and milestones the option is in the setup form and under **Configure**. For Custom Patterns it is under **Configure** on the last step, and in `create_event` / `update_event`; it needs an end condition. It is off by default.

**How it works:**
1. Once the event is over, a notification appears in **Settings** → **System** → **Repairs**.
2. Select **Fix** to open a confirmation dialog.
3. Confirm with **Submit** to remove the event and all its entities for good.

> **Before confirming:** Check if any dashboards, automations or scripts use the entities of this event — they will stop working after the removal. You can also ignore the notification and keep the event.

**Auto-resolve:** If you change the event so that it lies in the future again, the notification disappears with the next update.

## Services

WhenHub events can be created, changed and removed from automations and scripts. Three
services cover what the configuration UI does:

| Service | Purpose |
|---|---|
| `whenhub.create_event` | Create a Trip, Milestone, Anniversary, Special Event, DST event or Custom Pattern |
| `whenhub.update_event` | Change fields of an existing event |
| `whenhub.delete_event` | Remove an event including its device and entities |

The services are registered when the integration loads, so at least one WhenHub event or
calendar has to exist before they show up in **Developer Tools → Actions**.

Custom Patterns are supported by all three services: `create_event` takes the pattern
fields (`cp_*`, see [Custom Pattern fields](#custom-pattern-fields)), `update_event`
changes them, and `delete_event` works on a Custom Pattern like on any other event.
Calendars cannot be changed or removed with these services.

### `whenhub.create_event`

```yaml
action: whenhub.create_event
data:
  event_type: trip
  name: Business Trip
  start_date: "2026-07-12"
  end_date: "2026-07-26"
  image_path: /local/whenhub/business-trip.jpg
  memo: Check-in at 9 am
  notify_on_expiry: true
response_variable: created
```

| Parameter | Required | Description |
|---|---|---|
| `event_type` | yes | `trip`, `milestone`, `anniversary`, `special`, `dst` or `custom_pattern` |
| `name` | yes | Becomes the entry title and the device name |
| `auto_rename` | no (`false`) | Append a number instead of failing when the name is taken |
| `start_date`, `end_date` | Trip | ISO dates, `YYYY-MM-DD`. The end date must be after the start date |
| `target_date` | Milestone, Anniversary | ISO date. For an anniversary this is the original date, e.g. the date of birth |
| `start_date_entity`, `end_date_entity`, `target_date_entity` | no | Take the date from an entity instead of the matching date field. Needs device class `date` or `timestamp`. Passing both the date and the entity for the same field is an error |
| `special_type` | Special | Holiday key, e.g. `easter`, `christmas_eve`, `new_year` — see [Available Special Events](#available-special-events). The category is derived from it |
| `dst_region` | DST | `eu`, `usa`, `australia` or `new_zealand` |
| `dst_type` | no (`next_change`) | `next_change`, `next_summer` or `next_winter` |
| `cp_*` | Custom Pattern | The pattern fields, see [Custom Pattern fields](#custom-pattern-fields) |
| `image_path` | no | Path of an image, e.g. `/local/whenhub/business-trip.jpg`. Uploading a file is only possible in the UI |
| `url` | no | Creates the URL sensor |
| `memo` | no | Markdown text, creates the memo sensor |
| `notify_on_expiry` | no (`false`) | `true` only for `trip`, `milestone` and a `custom_pattern` with an end condition — other events cannot expire; `false` is accepted everywhere |

A name that already exists is rejected. This protects against a faulty automation that
fires every night and would otherwise pile up "Business Trip 2", "Business Trip 3" and so
on. Pass `auto_rename: true` when you do want the numbering, for example when creating a
list of events in a loop.

Response:

```yaml
device_id: 1a2b3c4d5e6f7890abcdef1234567890
entry_id: 01M177T7QDGBASRJX2GNYZGJP4
name: Business Trip
event_type: trip
```

`name` is the name that was actually used, which differs from the one you passed when
`auto_rename` stepped in. Keep the `device_id` if the automation wants to change or
remove the event later.

### `whenhub.update_event`

```yaml
action: whenhub.update_event
data:
  device_id: 1a2b3c4d5e6f7890abcdef1234567890
  end_date: "2026-08-02"
  memo: Check-in moved to 11 am
response_variable: result
```

| Parameter | Required | Description |
|---|---|---|
| `device_id` | yes | The event to change. Every WhenHub event is a device |
| `name` | no | Rename the event. A name that is already taken is rejected. Entity IDs stay as they are — that is Home Assistant behaviour |
| `start_date`, `end_date`, `target_date` | no | Set a fixed date |
| `start_date_entity`, `end_date_entity`, `target_date_entity` | no | Switch the field to an entity source |
| `replace_date_source` | no (`false`) | Allow a fixed date to overwrite an active entity source |
| `special_type`, `dst_region`, `dst_type` | no | Only on the matching event type. A new `special_type` may come from another holiday category |
| `cp_*` | no | Change the pattern of a Custom Pattern event, see [Custom Pattern fields](#custom-pattern-fields) |
| `image_path`, `url`, `memo` | no | An empty string clears the field and removes the URL or memo sensor. An uploaded image takes precedence over `image_path` and cannot be removed with the service |
| `notify_on_expiry` | no | `true` only for trips, milestones, and Custom Patterns that have an end condition; `false` is accepted everywhere |

Only the fields you pass are changed; everything else stays untouched. The event type
itself cannot be changed, and neither can a field that does not belong to the event type
— `target_date` on a trip is an error, not a silent no-op. After a successful change the
event is reloaded, so its sensors already show the new values when the call returns.

Setting a fixed date on a field that currently reads from an entity is refused, because
silently dropping the entity source would be a surprise. Add `replace_date_source: true`
when that is what you mean:

```yaml
action: whenhub.update_event
data:
  device_id: 1a2b3c4d5e6f7890abcdef1234567890
  target_date: "2026-09-01"
  replace_date_source: true
```

The other direction — pointing a field that holds a fixed date at an entity — needs no
extra parameter, as nothing is lost.

Response:

```yaml
device_id: 1a2b3c4d5e6f7890abcdef1234567890
name: Business Trip
changed:
  end_date:
    old: "2026-07-26"
    new: "2026-08-02"
  memo:
    old: Check-in at 9 am
    new: Check-in moved to 11 am
```

`changed` lists only the fields whose value actually differs. A call that sets everything
to the value it already has returns `changed: {}` and does not reload the event. When a
field switches between a fixed date and an entity, both keys appear:

```yaml
changed:
  target_date:
    old: "2026-07-01"
    new: null
  target_date_entity:
    old: null
    new: sensor.next_appointment
```

### `whenhub.delete_event`

> **Warning:** `delete_event` removes the event immediately. There is no confirmation
> dialog and no undo. The config entry, the device, and every sensor, binary sensor and
> image entity of that event are gone, and any dashboard card, automation or script that
> references those entities stops working. Check what depends on the event before you
> call this from an automation.

```yaml
action: whenhub.delete_event
data:
  device_id: 1a2b3c4d5e6f7890abcdef1234567890
response_variable: removed
```

| Parameter | Required | Description |
|---|---|---|
| `device_id` | yes | The event to remove |

Any open [Repairs notification](#repairs-notifications) for that event is removed with it.

Response:

```yaml
device_id: 1a2b3c4d5e6f7890abcdef1234567890
entry_id: 01M177T7QDGBASRJX2GNYZGJP4
name: Business Trip
event_type: trip
removed_entities:
  - binary_sensor.business_trip_trip_active_today
  - binary_sensor.business_trip_trip_ends_today
  - binary_sensor.business_trip_trip_starts_today
  - image.business_trip_event_image
  - sensor.business_trip_days_until
  - sensor.business_trip_days_until_end
  - sensor.business_trip_event_date
  - sensor.business_trip_memo
  - sensor.business_trip_trip_left_days
  - sensor.business_trip_trip_left_percent
```

`event_type` uses the same values as `create_event`.
`removed_entities` is read before the event is removed, so the list is complete — useful
for reporting back what disappeared.

### Custom Pattern fields

A Custom Pattern is described by up to twelve fields. Which ones you need depends on the
frequency and, for yearly and monthly patterns, on the day rule — the same choices the
guided setup asks for step by step.

| Parameter | Needed for | Values |
|---|---|---|
| `cp_freq` | always | `yearly`, `monthly`, `weekly` or `daily` |
| `cp_dtstart` | always | Anchor date `YYYY-MM-DD` — the first possible date, occurrences are counted from here |
| `cp_interval` | optional (`1`) | Repeat every N periods, e.g. `2` for every other week |
| `cp_bymonth` | yearly | Month `1`–`12` |
| `cp_day_rule` | yearly, monthly | `nth_weekday` (e.g. 4th Thursday), `last_weekday` (e.g. last Friday) or `fixed_day` (e.g. the 15th) |
| `cp_byday_pos` | `nth_weekday` | `1`–`4` |
| `cp_byday_weekday` | `nth_weekday`, `last_weekday` | `mon` … `sun`, `monday` … `sunday`, or `0` (Monday) … `6` (Sunday) |
| `cp_bymonthday` | `fixed_day` | Day of the month `1`–`31` |
| `cp_byday_list` | weekly | One or more weekdays as a list (`[mon, wed]`) or comma-separated (`mon, wed`) |
| `cp_end_type` | optional (`none`) | `none` (repeats forever), `until` or `count` |
| `cp_until` | `cp_end_type: until` | Last possible date `YYYY-MM-DD`, not before `cp_dtstart` |
| `cp_count` | `cp_end_type: count` | Total number of occurrences, at least `1` |

Fields that do not fit the pattern are rejected rather than ignored — a `cp_bymonth` on a
weekly pattern is an error, and so is a pattern that would never occur. The error message
names the field and what is wrong with it.

Thanksgiving, the 4th Thursday of November:

```yaml
action: whenhub.create_event
data:
  event_type: custom_pattern
  name: Thanksgiving
  cp_freq: yearly
  cp_dtstart: "2024-11-28"
  cp_bymonth: 11
  cp_day_rule: nth_weekday
  cp_byday_pos: 4
  cp_byday_weekday: thu
```

Training every other Monday and Wednesday until the summer break, with a Repairs
notification when it is over:

```yaml
action: whenhub.create_event
data:
  event_type: custom_pattern
  name: Training
  cp_freq: weekly
  cp_interval: 2
  cp_dtstart: "2026-01-05"
  cp_byday_list: [mon, wed]
  cp_end_type: until
  cp_until: "2026-07-24"
  notify_on_expiry: true
```

**Changing a pattern.** `update_event` takes only the fields you want to change; the rest
of the stored pattern stays as it is. When you switch the frequency, the day rule or the
end condition, the fields that belonged to the old choice are dropped, so pass the fields
the new choice needs in the same call:

```yaml
action: whenhub.update_event
data:
  device_id: 1a2b3c4d5e6f7890abcdef1234567890
  cp_freq: weekly
  cp_byday_list: [mon, wed]
```

Here month, day rule, occurrence and weekday of the former yearly pattern disappear from
the event and show up in `changed` with `new: null`. Setting `cp_end_type: none` also
switches an expiry notification off, as a pattern without an end can never expire.

### Responses and Errors

All three services use `SupportsResponse.OPTIONAL`. Add `response_variable` to work with
the result; leave it out and the service simply runs, which is what you want behind a
dashboard button or in a script that does not care about the details.

A call that cannot be carried out fails with an error message and changes nothing. This
happens, for example, when the device is not a WhenHub event, a required field is
missing, a date is not in the format `YYYY-MM-DD`, a field does not fit the event type,
or the date source entity does not exist or has the wrong device class.

### Example: notification with a delete button

Two automations. The first notices that a trip is over and sends a push notification with
two buttons, the second acts on the answer and reports what was removed.

```yaml
automation:
  - alias: "WhenHub: offer to remove the finished trip"
    triggers:
      - trigger: numeric_state
        entity_id: sensor.business_trip_days_until_end
        below: 0
    actions:
      - action: notify.mobile_app_pixel
        data:
          title: Business Trip is over
          message: Remove the event and all its entities?
          data:
            actions:
              - action: WHENHUB_DELETE_BUSINESS_TRIP
                title: Delete
              - action: WHENHUB_KEEP
                title: Keep

  - alias: "WhenHub: remove the trip when confirmed"
    triggers:
      - trigger: event
        event_type: mobile_app_notification_action
        event_data:
          action: WHENHUB_DELETE_BUSINESS_TRIP
    actions:
      - action: whenhub.delete_event
        data:
          device_id: 1a2b3c4d5e6f7890abcdef1234567890
        response_variable: removed
      - action: notify.mobile_app_pixel
        data:
          title: WhenHub event removed
          message: >-
            {{ removed.name }} is gone, including
            {{ removed.removed_entities | count }} entities.
```

Find the `device_id` under **Settings → Devices & Services → WhenHub → <event>**; it is
the last part of the device page URL. In the visual automation editor the `device_id`
field shows a device picker instead.

If you would rather let WhenHub ask on its own, enable `notify_on_expiry` on the event:
Home Assistant then shows a repair notification with a **Fix** button that removes the
event after a confirmation. See [Expiry Notifications](#expiry-notifications).

## Technical Details

| Property | Value |
|----------|-------|
| Minimum Home Assistant version | 2024.12 |
| Updates | At local midnight (Home Assistant time zone) and every hour; immediately when a date source entity changes |
| IoT Class | `calculated` |
| Integration type | `device` — every event and every calendar is a device |
| Platforms | Sensor, Binary Sensor, Image, Calendar |
| Config Flow | Full UI configuration |
| Services | `create_event`, `update_event`, `delete_event` |

## Localization

The configuration dialogs, entity names, Repairs notifications and service descriptions are translated. Suggested holiday names follow your Home Assistant language.

**Currently supported languages:**

- English (fallback)
- German (Deutsch)

## Documentation

- Technical reference: [`TECHNICAL_REFERENCE.md`](TECHNICAL_REFERENCE.md)
- Release history: [`RELEASENOTES.md`](RELEASENOTES.md) or [Releases](https://github.com/moerk-o/WhenHub/releases)
- Release history up to v2.x (archive): [`RELEASENOTES_v2.md`](RELEASENOTES_v2.md)

## Contributing

Contributions are welcome. Open an issue for a bug or a feature request, or send a pull request.

## License

This project is licensed under the MIT License — see the [LICENSE](LICENSE) file for details.

## Acknowledgments

- Development assisted by [Claude](https://claude.ai/) (Anthropic)

---

**Like WhenHub?** Instead of buying me a coffee, give the project a star on GitHub.

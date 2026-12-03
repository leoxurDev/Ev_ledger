# User Guide

## Accounts & Tariffs

1. **Sign up** with a username and a password of at least 10 characters (standard Django password checks apply). Email and social login are intentionally omitted; password resets are handled by staff through Django Admin.
2. On signup, you are logged in automatically and given three editable **example** tariffs:
   - `Home` (`₹8.00/kWh`, default)
   - `Public AC` (`₹18.00/kWh`)
   - `Public DC` (`₹24.00/kWh`)
   These are starter examples, not official utility or charging-network rates. Edit or delete them in **Settings**.

## Garage & Catalogue

- **Browse Indian EV catalogue**: Search by brand, model, or variant, filter by brand, and copy a variant into your garage. You can override the car's name and usable battery capacity (kWh). Gross pack ratings are labelled as gross rather than confirmed usable capacity.
- **Add custom car**: Enter a unique car name, usable capacity (kWh), and optional AC/DC charging limits (kW).
- **Delete car**: Deleting a car permanently deletes its charging sessions and cycle-reading imports (the confirmation screen warns you with the exact counts first).

## Logging Charging Sessions

- **Percent mode**: Enter `Start %` and `End %` (`0 <= start < end <= 100`). Energy added is `(end - start) * usable_capacity / 100`.
- **kWh mode**: Enter energy added to the battery (`0 < kWh <= usable_capacity`). If `Start %` is omitted, the app looks up the latest earlier session's `End %` for that car; if none exists, it ended at `99.9%` or above, or using it would exceed `100%`, you are asked to enter the actual starting %.
- **Rates & snapshots**: A typed manual rate overrides the selected preset. The applied rate is snapshotted onto the session so future tariff edits or deletions never change historical costs.
- **Note on energy**: Energy means energy added to the battery, not wall-side charger losses.

## Dashboard & DC Streak Reminder

- **Latest recorded SOC** is a recorded value from your latest session by session time (IST), not live vehicle telemetry.
- **Estimated cycles** equals `total logged kWh / usable capacity`, formatted to 2 decimal places.
- **DC streak reminder**: After 3 consecutive DC sessions (newest first by session time, then ID), the dashboard and car detail show `"Use AC for your next charge"` (`DC streak: 3/3`, or `4 in a row`, or `50+ in a row` beyond the 50-session lookback). A newer AC session resets the streak. This is a reminder only, not a restriction or battery-health diagnosis.

## Manufacturer Cycle Import & CSV Export

- On any car's detail page, use **Import a cycle reading** with a small UTF-8 CSV (header + 1 data row; defaults to `cycle_count`, customizable heading). Malformed uploads leave any prior valid reading intact. Imported readings stay separate from session-based cycle estimates.
- In **Settings** or **Sessions**, download CSV exports for all cars or one car. Empty exports still contain the header row.

"""Services for validating and importing manufacturer cycle readings."""

import csv
import io
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from django.core.exceptions import ValidationError

MAX_CYCLE_CSV_BYTES = 65536


def parse_cycle_csv(uploaded_file, column_name: str = "cycle_count") -> Decimal:
    """
    Validate a small UTF-8 CSV with a header row and exactly one data row.

    Returns the parsed finite nonnegative cycle reading rounded to 2 decimal places.
    """
    if uploaded_file is None:
        raise ValidationError("Please choose a CSV file to upload.")

    if uploaded_file.size == 0:
        raise ValidationError("The uploaded CSV file is empty.")

    if uploaded_file.size > MAX_CYCLE_CSV_BYTES:
        raise ValidationError("CSV file is too large. Maximum allowed size is 64 KB.")

    target_column = (column_name or "").strip()
    if not target_column:
        raise ValidationError("Column heading is required.")

    raw_bytes = uploaded_file.read()
    try:
        text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValidationError("File must be valid UTF-8 encoded text.") from exc

    reader = csv.reader(io.StringIO(text))
    rows = [row for row in reader if any(cell.strip() for cell in row)]

    if len(rows) < 2:
        raise ValidationError("CSV must include a header row and one data row.")
    if len(rows) > 2:
        raise ValidationError("CSV must contain only one data row for this car.")

    headers = [cell.strip() for cell in rows[0]]
    data_row = rows[1]

    if target_column not in headers:
        raise ValidationError(f"Column '{target_column}' was not found in the CSV header.")

    col_index = headers.index(target_column)
    if col_index >= len(data_row):
        raise ValidationError(f"Data row is missing a value for '{target_column}'.")

    raw_value = data_row[col_index].strip()
    if not raw_value:
        raise ValidationError(f"Value for '{target_column}' cannot be blank.")

    try:
        reading = Decimal(raw_value)
    except (InvalidOperation, ValueError) as exc:
        raise ValidationError(f"'{raw_value}' is not a valid numeric cycle reading.") from exc

    if not reading.is_finite():
        raise ValidationError("Cycle reading must be a finite number.")
    if reading < Decimal("0"):
        raise ValidationError("Cycle reading cannot be negative.")

    return reading.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

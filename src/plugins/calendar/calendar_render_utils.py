import calendar
from datetime import date, datetime, timedelta

from PIL import Image, ImageDraw, ImageFont

def _get_font(size, bold=False):
    """Load a lightweight system font."""
    font_paths = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
        if bold else
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf"
        if bold else
        "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf",
    ]

    for path in font_paths:
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue

    return ImageFont.load_default()

def _parse_event_date(value):
    """Parse Google Calendar date/dateTime values."""
    if not value:
        return None

    try:
        if "T" not in value:
            return datetime.combine(
                date.fromisoformat(value),
                datetime.min.time()
            )

        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))

        if dt.tzinfo:
            dt = dt.astimezone()

        return dt.replace(tzinfo=None)

    except (ValueError, TypeError):
        return None

def render_calendar_image(events, settings, start, end, width, height):
    """Main calendar image renderer."""

    theme = settings.get("theme", "light")

    if theme == "dark":
        bg = "#171717"
        fg = "#FFFFFF"
        secondary = "#AAAAAA"
        grid = "#444444"
        panel = "#292929"
    else:
        bg = "#FFFFFF"
        fg = "#222222"
        secondary = "#777777"
        grid = "#DDDDDD"
        panel = "#F2F2F2"

    image = Image.new("RGB", (width, height), bg)
    draw = ImageDraw.Draw(image)

    title_font = _get_font(max(16, width // 28), True)
    heading_font = _get_font(max(11, width // 48), True)
    body_font = _get_font(max(10, width // 55))
    small_font = _get_font(max(9, width // 65))

    layout = settings.get("layout", "timeGridDay")

    # Header
    header_height = max(42, height // 9)

    if layout in ("dayGridMonth", "listMonth"):
        title = start.strftime("%B %Y")
    elif layout == "timeGridWeek":
        title = (
            f"{start.strftime('%b %d')} - "
            f"{(end - timedelta(days=1)).strftime('%b %d, %Y')}"
        )
    else:
        title = start.strftime("%A, %B %d, %Y")

    draw.text(
        (width // 2, header_height // 2),
        title,
        fill=fg,
        font=title_font,
        anchor="mm"
    )

    draw.line(
        (8, header_height, width - 8, header_height),
        fill=grid,
        width=1
    )

    # Normalize events
    normalized = []

    for event in events:
        event_start = _parse_event_date(event.get("start"))
        event_end = _parse_event_date(event.get("end"))

        if event_start is None:
            continue

        normalized.append({
            **event,
            "_start": event_start,
            "_end": event_end or event_start + timedelta(hours=1)
        })

    if layout == "timeGridDay":
        _draw_day_view(
            draw, normalized, start, width, height,
            header_height, settings, fg, secondary,
            grid, panel, heading_font, body_font, small_font
        )

    elif layout == "timeGridWeek":
        _draw_week_view(
            draw, normalized, start, width, height,
            header_height, settings, fg, secondary,
            grid, panel, heading_font, body_font, small_font
        )

    elif layout == "dayGridMonth":
        _draw_month_view(
            draw, normalized, start, width, height,
            header_height, fg, secondary, grid,
            panel, heading_font, small_font
        )

    elif layout == "listMonth":
        _draw_list_view(
            draw, normalized, start, width, height,
            header_height, fg, secondary, grid,
            panel, heading_font, body_font, small_font
        )

    return image

def _draw_day_view(
     draw, events, start, width, height,
    header_height, settings, fg, secondary,
    grid, panel, heading_font, body_font, small_font
):
    """Draw a single-day hourly calendar."""

    start_hour = int(settings.get("startTimeInterval", 0) or 0)
    end_hour = int(settings.get("endTimeInterval", 24) or 24)

    start_hour = max(0, min(23, start_hour))
    end_hour = max(start_hour + 1, min(24, end_hour))

    top = header_height + 12
    bottom = height - 12
    left = 65
    right = width - 12

    hour_count = end_hour - start_hour
    row_height = (bottom - top) / hour_count

    for hour in range(start_hour, end_hour):
        y = int(top + (hour - start_hour) * row_height)

        label = datetime.strptime(
            str(hour), "%H"
        ).strftime("%I %p").lstrip("0")

        draw.text(
            (left - 8, y),
            label,
            fill=secondary,
            font=small_font,
            anchor="rm"
        )

        draw.line(
            (left, y, right, y),
            fill=grid,
            width=1
        )

    for event in events:
        event_start = event["_start"]
        event_end = event["_end"]

        if event_start.date() != start.date():
            continue

        start_minutes = (
            event_start.hour * 60 + event_start.minute
        )
        end_minutes = (
            event_end.hour * 60 + event_end.minute
        )

        start_minutes = max(start_hour * 60, start_minutes)
        end_minutes = min(end_hour * 60, end_minutes)

        if end_minutes <= start_minutes:
            continue

        y1 = top + (
            (start_minutes - start_hour * 60) / 60
        ) * row_height

        y2 = top + (
            (end_minutes - start_hour * 60) / 60
        ) * row_height

        color = event.get("color", "#3788d8")

        x1 = left + 4
        x2 = right - 2

        draw.rounded_rectangle(
            (x1, int(y1 + 2), x2, int(max(y1 + 15, y2 - 2))),
            radius=4,
            fill=color
        )

        text_color = _contrast_color(color)

        draw.text(
            (x1 + 7, int(y1 + 4)),
            event.get("title", "Untitled"),
            fill=text_color,
            font=body_font
        )

        if y2 - y1 > 32:
            time_label = (
                event_start.strftime("%I:%M %p").lstrip("0")
            )

            draw.text(
                (x1 + 7, int(y1 + 20)),
                time_label,
                fill=text_color,
                font=small_font
            )

def _draw_week_view(
     draw, events, start, width, height,
    header_height, settings, fg, secondary,
    grid, panel, heading_font, body_font, small_font
):
    """Draw seven daily columns."""

    start_hour = int(settings.get("startTimeInterval", 0) or 0)
    end_hour = int(settings.get("endTimeInterval", 24) or 24)

    start_hour = max(0, min(23, start_hour))
    end_hour = max(start_hour + 1, min(24, end_hour))

    top = header_height + 38
    bottom = height - 10
    left = 42
    right = width - 6

    col_width = (right - left) / 7
    row_height = (bottom - top) / (end_hour - start_hour)

    for day in range(7):
        day_date = start.date() + timedelta(days=day)
        x = int(left + day * col_width)

        draw.text(
            (x + col_width / 2, header_height + 20),
            day_date.strftime("%a %d"),
            fill=fg,
            font=small_font,
            anchor="mm"
        )

        draw.line(
            (x, header_height + 34, x, bottom),
            fill=grid
        )

    for hour in range(start_hour, end_hour):
        y = int(top + (hour - start_hour) * row_height)

        label = datetime.strptime(
            str(hour), "%H"
        ).strftime("%I %p").lstrip("0")

        draw.text(
            (left - 5, y),
            label,
            fill=secondary,
            font=small_font,
            anchor="rm"
        )

        draw.line((left, y, right, y), fill=grid)

    for event in events:
        event_start = event["_start"]
        event_end = event["_end"]

        day_index = (
            event_start.date() - start.date()
        ).days

        if not 0 <= day_index < 7:
            continue

        if event.get("allDay"):
            continue

        start_minutes = (
            event_start.hour * 60 + event_start.minute
        )
        end_minutes = (
            event_end.hour * 60 + event_end.minute
        )

        start_minutes = max(start_hour * 60, start_minutes)
        end_minutes = min(end_hour * 60, end_minutes)

        if end_minutes <= start_minutes:
            continue

        x1 = int(left + day_index * col_width + 2)
        x2 = int(left + (day_index + 1) * col_width - 2)

        y1 = top + (
            (start_minutes - start_hour * 60) / 60
        ) * row_height

        y2 = top + (
            (end_minutes - start_hour * 60) / 60
        ) * row_height

        color = event.get("color", "#3788d8")

        draw.rounded_rectangle(
            (x1, int(y1 + 1), x2, int(max(y1 + 12, y2 - 1))),
            radius=3,
            fill=color
        )

        draw.text(
            (x1 + 3, int(y1 + 3)),
            event.get("title", "")[:16],
            fill=_contrast_color(color),
            font=small_font
        )

def _draw_month_view(
     draw, events, start, width, height,
    header_height, fg, secondary, grid,
    panel, heading_font, small_font
):
    """Draw a traditional monthly calendar."""

    first_day = start.date()
    weekday = (first_day.weekday() + 1) % 7

    days_in_month = calendar.monthrange(
        first_day.year, first_day.month
    )[1]

    top = header_height + 30
    bottom = height - 8
    left = 8
    right = width - 8

    col_width = (right - left) / 7
    row_height = (bottom - top) / 6

    for i, day_name in enumerate(
        ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]
    ):
        x = left + i * col_width + col_width / 2

        draw.text(
            (x, header_height + 15),
            day_name,
            fill=secondary,
            font=small_font,
            anchor="mm"
        )

    for row in range(6):
        for col in range(7):
            x1 = int(left + col * col_width)
            y1 = int(top + row * row_height)
            x2 = int(left + (col + 1) * col_width)
            y2 = int(top + (row + 1) * row_height)

            draw.rectangle(
                (x1, y1, x2, y2),
                outline=grid
            )

            day_number = row * 7 + col - weekday + 1

            if not 1 <= day_number <= days_in_month:
                continue

            draw.text(
                (x1 + 5, y1 + 3),
                str(day_number),
                fill=fg,
                font=heading_font
            )

            current_date = date(
                first_day.year,
                first_day.month,
                day_number
            )

            matching = [
                event for event in events
                if event["_start"].date() == current_date
            ]

            for index, event in enumerate(matching[:3]):
                event_y = y1 + 22 + index * 17

                color = event.get("color", "#3788d8")

                draw.rectangle(
                    (x1 + 3, event_y, x1 + 7, event_y + 12),
                    fill=color
                )

                title = event.get("title", "")

                max_chars = max(5, int(col_width / 6))

                draw.text(
                    (x1 + 10, event_y - 1),
                    title[:max_chars],
                    fill=fg,
                    font=small_font
                )

            if len(matching) > 3:
                draw.text(
                    (x1 + 10, y2 - 15),
                    f"+{len(matching) - 3} more",
                    fill=secondary,
                    font=small_font
                )

def _draw_list_view(
     draw, events, start, width, height,
    header_height, fg, secondary, grid,
    panel, heading_font, body_font, small_font
):
    """Draw a chronological list of events."""

    events = sorted(
        events,
        key=lambda event: event["_start"]
    )

    top = header_height + 10
    left = 12
    right = width - 12

    row_height = max(
        32,
        min(52, (height - top - 10) // 9)
    )

    previous_date = None

    for event in events:
        event_start = event["_start"]
        current_date = event_start.date()

        if previous_date != current_date:
            if top + 24 > height:
                break

            draw.text(
                (left, top),
                current_date.strftime("%A, %B %d"),
                fill=secondary,
                font=heading_font
            )

            top += 24
            previous_date = current_date

        if top + row_height > height:
            break

        color = event.get("color", "#3788d8")

        draw.rounded_rectangle(
            (left, top + 2, left + 5, top + row_height - 4),
            radius=2,
            fill=color
        )

        if event.get("allDay"):
            time_label = "All day"
        else:
            time_label = event_start.strftime("%I:%M %p").lstrip("0")

        draw.text(
            (left + 13, top + 3),
            time_label,
            fill=secondary,
            font=small_font
        )

        draw.text(
            (left + 100, top + 3),
            event.get("title", "Untitled"),
            fill=fg,
            font=body_font
        )

        top += row_height

        draw.line(
            (left + 12, top, right, top),
            fill=grid
        )

def _contrast_color( hex_color):
    """Choose readable text for colored event backgrounds."""

    try:
        color = hex_color.lstrip("#")

        r = int(color[0:2], 16)
        g = int(color[2:4], 16)
        b = int(color[4:6], 16)

        brightness = (r * 299 + g * 587 + b * 114) / 1000

        return "#000000" if brightness > 150 else "#FFFFFF"

    except (ValueError, TypeError):
        return "#FFFFFF"

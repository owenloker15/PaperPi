import calendar
import os
from datetime import date, datetime, timedelta

from google.oauth2 import service_account
from googleapiclient.discovery import build
from flask import current_app, render_template
from PIL import Image, ImageDraw, ImageFont

from plugins.baseplugin import BasePlugin
from .calendar_render_utils import render_calendar_image

class CalendarPlugin(BasePlugin):
    SCOPES = [
        "https://www.googleapis.com/auth/calendar.readonly"
    ]

    def __init__(self, id, name):
        super().__init__(id, name)
        self.service = None

    def render_image(self, app):
        plugin_settings = super().get_settings()

        calendar_ids = plugin_settings.get(
            "calendarIDs[]",
            plugin_settings.get("calendarURLs[]", [])
        )
        calendar_colors = plugin_settings["calendarColors[]"]
        calendar_layout = plugin_settings["layout"]

        start, end = self._get_start_end(calendar_layout)

        self._initialize_google_calendar()

        events = self._create_events(
            calendar_ids,
            calendar_colors,
            start,
            end
        )

        with app.app_context():
            width = app.config.get("CALENDAR_WIDTH", 600)
            height = app.config.get("CALENDAR_HEIGHT", 448)

            image = render_calendar_image(
                events,
                plugin_settings,
                start,
                end,
                width,
                height
            )

            display_manager = current_app.config["Display_Manager"]
            display_manager.update_display(image)

    def _initialize_google_calendar(self):
        """
        Initialize Google Calendar API using service account credentials.

        Set GOOGLE_APPLICATION_CREDENTIALS to the path of your
        service account JSON credentials file.
        """
        credentials_path = os.environ.get(
            "GOOGLE_APPLICATION_CREDENTIALS"
        )

        if not credentials_path:
            raise RuntimeError(
                "GOOGLE_APPLICATION_CREDENTIALS environment variable "
                "is not configured."
            )

        try:
            credentials = service_account.Credentials.from_service_account_file(
                credentials_path,
                scopes=self.SCOPES
            )

            self.service = build(
                "calendar",
                "v3",
                credentials=credentials,
                cache_discovery=False
            )

        except Exception as e:
            raise RuntimeError(
                f"Failed to initialize Google Calendar API: {str(e)}"
            )

    def _create_events(self, calendar_ids, calendar_colors, start, end):
        cleaned_events = []

        for calendar_id, calendar_color in zip(
            calendar_ids, calendar_colors
        ):
            events = self._fetch_calendar_events(
                calendar_id,
                start,
                end
            )

            cleaned_events.extend(
                self._clean_events(events, calendar_color)
            )

        return cleaned_events

    def _fetch_calendar_events(self, calendar_id, start, end):
        """
        Fetch calendar events from Google Calendar.

        singleEvents=True expands recurring events into individual
        occurrences within the requested date range.
        """
        try:
            events = []
            page_token = None

            while True:
                response = self.service.events().list(
                    calendarId=calendar_id,
                    timeMin=start.isoformat(),
                    timeMax=end.isoformat(),
                    singleEvents=True,
                    orderBy="startTime",
                    maxResults=2500,
                    pageToken=page_token
                ).execute()

                events.extend(response.get("items", []))

                page_token = response.get("nextPageToken")

                if not page_token:
                    break

            return events

        except Exception as e:
            raise RuntimeError(
                f"Failed to fetch Google Calendar "
                f"'{calendar_id}': {str(e)}"
            )

    def _get_start_end(self, calendar_layout):
        # Use the system's local timezone.
        current_dt = datetime.now().astimezone().date()
        local_tz = datetime.now().astimezone().tzinfo

        if calendar_layout == "timeGridDay":
            start_date = current_dt
            end_date = start_date + timedelta(days=1)

        elif calendar_layout == "timeGridWeek":
            # Start on Sunday.
            start_date = current_dt - timedelta(
                days=(current_dt.weekday() + 1) % 7
            )
            end_date = start_date + timedelta(days=7)

        elif calendar_layout in ("dayGridMonth", "listMonth"):
            # First day of current month.
            start_date = current_dt.replace(day=1)

            # First day of next month (exclusive).
            month_end = calendar.monthrange(
                current_dt.year,
                current_dt.month
            )[1]

            end_date = current_dt.replace(day=month_end) + timedelta(days=1)

        else:
            raise ValueError(
                f"Unsupported layout: {calendar_layout}"
            )

        start = datetime.combine(
            start_date,
            datetime.min.time(),
            tzinfo=local_tz
        )

        end = datetime.combine(
            end_date,
            datetime.min.time(),
            tzinfo=local_tz
        )

        return start, end

    def _clean_events(self, events, color):
        event_list = []

        for event in events:
            summary = event.get("summary", "Untitled Event")

            # Google Calendar returns either dateTime or date.
            start_data = event.get("start", {})
            end_data = event.get("end", {})

            if "dateTime" in start_data:
                start_str = start_data["dateTime"]
                all_day = False

            elif "date" in start_data:
                start_str = start_data["date"]
                all_day = True

            else:
                continue

            event_dict = {
                "title": summary,
                "start": start_str,
                "allDay": all_day,
                "color": color
            }

            if "dateTime" in end_data:
                event_dict["end"] = end_data["dateTime"]

            elif "date" in end_data:
                # Google Calendar already uses exclusive end dates
                # for all-day events.
                event_dict["end"] = end_data["date"]

            event_list.append(event_dict)

        return event_list


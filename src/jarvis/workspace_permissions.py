"""The two owner-only effects at the enrolled agent's Google boundary."""

from collections.abc import Mapping
from typing import cast

# Google's readOnlyHint is advisory. The host owns replay and journals every
# qualified mutation before dispatch. Discovery supplies the current schemas.
_READS = {
    "gmail": {
        "get_draft",
        "get_message",
        "get_thread",
        "list_drafts",
        "list_filters",
        "list_labels",
        "search_threads",
    },
    "calendar": {
        "get_event",
        "list_calendars",
        "list_events",
        "search_events",
        "suggest_time",
    },
    "drive": {
        "download_file_content",
        "get_file_metadata",
        "get_file_permissions",
        "get_shared_drive_metadata",
        "list_file_revisions",
        "list_recent_files",
        "read_file_content",
        "search_files",
    },
    "sheets": {"get_spreadsheet", "get_values"},
    "docs": {"read_doc"},
}
_WRITES = {
    "gmail": {
        "create_draft",
        "create_filter",
        "create_label",
        "label_message",
        "label_thread",
        "mark_message_spam",
        "mark_thread_spam",
        "trash_message",
        "trash_thread",
        "unlabel_message",
        "unlabel_thread",
        "unmark_message_spam",
        "unmark_thread_spam",
        "untrash_message",
        "untrash_thread",
        "update_draft",
        "update_label",
        "update_message_labels",
    },
    "calendar": {"create_event"},
    "drive": {"copy_file", "create_file", "trash_file", "update_file"},
    "sheets": {
        "append_values",
        "batch_clear_values",
        "copy_sheet_to_another_spreadsheet",
        "insert_dimension",
        "update_formulas",
        "update_spreadsheet",
        "update_values",
    },
    "docs": {"update_doc"},
}
_CALENDAR_CREATE_FIELDS = {
    "addGoogleMeetUrl",
    "allDay",
    "attachments",
    "attendeeEmails",
    "attendees",
    "availability",
    "calendarId",
    "colorId",
    "description",
    "endTime",
    "eventType",
    "googleMeetUrl",
    "guestPermissions",
    "location",
    "notificationLevel",
    "overrideReminders",
    "recurrenceData",
    "startTime",
    "summary",
    "timeZone",
    "useDefaultReminders",
    "visibility",
    "workingLocationProperties",
}
_ASCII_LOWER = str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz")


def matches_workspace_email(value: object, account: str | None) -> bool:
    if not isinstance(value, str) or not account:
        return False
    return value.translate(_ASCII_LOWER) == account.translate(_ASCII_LOWER)


def require_owner_calendar(calendar: object, account: str | None) -> None:
    from jarvis.workspace_mcp import WorkspaceError

    if calendar != "primary" and not matches_workspace_email(calendar, account):
        raise WorkspaceError("participation_unverified", known_no_effect=True)


def agent_read_only(product: str, operation: str) -> bool | None:
    if operation in _READS.get(product, ()):
        return True
    if operation in _WRITES.get(product, ()):
        return False
    return None


def require_agent_operation(product: str, operation: str) -> None:
    from jarvis.workspace_mcp import WorkspaceError

    if agent_read_only(product, operation) is not None:
        return
    if product == "calendar" and operation in {"update_event", "delete_event"}:
        raise WorkspaceError("participant_condition_unavailable", known_no_effect=True)
    if (product, operation) in {
        ("calendar", "respond_to_event"),
        ("drive", "request_access"),
    } or (product == "gmail" and operation.startswith(("send", "reply", "forward"))):
        raise WorkspaceError("owner_action_required", known_no_effect=True)
    raise WorkspaceError("unsupported", known_no_effect=True)


def require_agent_arguments(
    product: str,
    operation: str,
    arguments: Mapping[str, object],
    *,
    account: str | None = None,
) -> None:
    from jarvis.workspace_mcp import WorkspaceError

    require_agent_operation(product, operation)
    if (product, operation) == ("gmail", "create_filter"):
        if arguments.keys() - {"action", "criteria"}:
            raise WorkspaceError("unsupported", known_no_effect=True)
        action = arguments.get("action", {})
        if not isinstance(action, dict) or action.keys() - {
            "addLabelIds",
            "removeLabelIds",
        }:
            raise WorkspaceError("owner_action_required", known_no_effect=True)
    if (product, operation) != ("calendar", "create_event"):
        return
    if arguments.keys() - _CALENDAR_CREATE_FIELDS:
        raise WorkspaceError("participation_unverified", known_no_effect=True)
    require_owner_calendar(arguments.get("calendarId", "primary"), account)
    if arguments.get("eventType", "DEFAULT") not in (
        "EVENT_TYPE_UNSPECIFIED",
        "DEFAULT",
        "WORKING_LOCATION",
        "BIRTHDAY",
        "FROM_GMAIL",
    ):
        raise WorkspaceError("owner_action_required", known_no_effect=True)
    for field in ("attendees", "attendeeEmails"):
        attendees = arguments.get(field, [])
        if not isinstance(attendees, list):
            raise WorkspaceError("participation_unverified", known_no_effect=True)
        for member in cast(list[object], attendees):
            if field == "attendees":
                if not isinstance(member, dict):
                    raise WorkspaceError(
                        "participation_unverified", known_no_effect=True
                    )
                person = cast(dict[str, object], member)
                if (
                    person.keys()
                    - {
                        "email",
                        "self",
                        "displayName",
                        "optionalAttendee",
                        "organizer",
                        "resource",
                        "responseStatus",
                        "comment",
                        "additionalGuests",
                    }
                    or person.get("additionalGuests", 0) != 0
                ):
                    raise WorkspaceError(
                        "participation_unverified", known_no_effect=True
                    )
                member = person.get("email")
            if not matches_workspace_email(member, account):
                raise WorkspaceError(
                    "event_has_other_participants", known_no_effect=True
                )

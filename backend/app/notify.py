"""Messages to users. Name the app's events in ``EVENTS`` and call ``tell`` where an event happens."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from wekalp_core import notifications
from wekalp_core.users import User

from . import settings
from .access import logged_in

api = APIRouter(prefix="/api")

# The app's events and their starting rules: who is told, and in which words. {names} are filled in by ``tell``.
# "claim_waiting": {"title": "A claim waits for you", "text": "Claim {number} of {amount}.", "to_roles": ["approver"]}
# The bell in the menu shows as soon as there is one event. An administrator's later changes are kept.
EVENTS: dict[str, dict] = {}

# The app's email sender, a function (address, title, text), or None: then messages show in the app only.
# Emails never leave inside a user's request: they wait, and the app's clock sends them within a minute.
SEND_EMAIL = None


def set_up() -> None:
    """Tells core the events above. Runs at setup and at every start: it only adds what is new."""
    with Session(settings.engine()) as db:
        notifications.set_up_events(db, EVENTS)
        db.commit()


def tell(db, event: str, facts: dict | None = None, item_type: str | None = None, item_id=None, also: tuple[str, ...] = (),
         only: list[str] | None = None) -> int:
    """Says that an event happened, on the session of the work, after the work. It never fails the work. ``also`` names
    more users for this one message, for example the person who raised the item. ``only`` keeps it to some of the people
    the event names, for example those of one branch: core's ``users_who_see(db, "<table>", row)``."""
    return notifications.tell(db, event, facts, item_type, item_id, also, only)


def send_emails() -> int:
    """Hands the waiting emails to ``SEND_EMAIL``. The app's clock calls it once a minute."""
    if SEND_EMAIL is None:
        return 0
    with Session(settings.engine()) as db:
        sent = notifications.send_emails(db, SEND_EMAIL)
        db.commit()
    return sent


@api.get("/notifications")
def messages(user: User = Depends(logged_in)):
    """The user's own messages, newest first, with the number not yet read. ``on`` says whether the app has events at all."""
    with Session(settings.engine()) as db:
        return {"on": bool(EVENTS), "unread": notifications.unread_count(db, user.user_name),
                "messages": [{"id": one.id, "title": one.title, "text": one.text, "item_type": one.item_type, "item_id": one.item_id,
                              "read": one.read_at is not None, "when": settings.utc(one.created_at)}
                             for one in notifications.list_notifications(db, user.user_name)]}


@api.post("/notifications/read")
def read(notification_id: int | None = None, user: User = Depends(logged_in)):
    """Marks one message as read, or all of the user's messages."""
    with Session(settings.engine()) as db:
        notifications.mark_read(db, user.user_name, notification_id)
        db.commit()
    return {"ok": True}

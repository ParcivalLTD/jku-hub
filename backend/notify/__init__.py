"""Push notifications to the owner's own ntfy server (docs/notifications.md).

* ``rules``: which messages are due. Pure: no database, no clock, no network.
* ``ntfy``: deliver one message.
* ``service``: one notification run (load, dedupe, baseline, send, retry, record).
"""

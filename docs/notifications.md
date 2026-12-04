# Notifications (ntfy)

JKU Hub sends push messages to **your own** ntfy server. Nothing is sent unless a target is set.

## Configuration

| Setting | Meaning |
|---|---|
| `JKU_HUB_NTFY_URL` | full topic URL, e.g. `https://ntfy.example.org/jkuhub-7f3a…` (use a long random topic name) |
| `jku-hub set-ntfy-token` | optional access token, stored in the OS keyring |
| `JKU_HUB_NTFY_DETAILS` | `false` (default): messages say *what kind* of thing happened ("New grade", "Class cancelled"), never course names, grades or rooms. `true`: they include them. |
| `JKU_HUB_NTFY_ALLOW_PUBLIC` | `false` (default): the public `ntfy.sh` is refused, because it is a third party. |

## Rules

Every message has a **key**; a key is sent at most once (stored in the `Notification` table).
On the very first run, everything that would be due is recorded as sent **without sending**, so
switching notifications on never floods the phone.

| Trigger | Key | Message (details off / details on) |
|---|---|---|
| Change `grade` added or updated | `change:<id>` | "New grade" / "New grade: <title> – <grade>" |
| Change `event` removed (start in the future) | `change:<id>` | "Class cancelled or removed" / "+ <title>, <day time>" |
| Change `event` moved / room_changed | `change:<id>` | "Class moved" / "Room changed" / "+ details" |
| Change `exam` added / moved / room_changed / removed | `change:<id>` | "Exam …" |
| Change `deadline` added | `change:<id>` | "New deadline" / "+ <title>, due <day time>" |
| Change `activity` added | `change:<id>` | "New material in Moodle" / "+ <name>" |
| Open deadline due in ≤ 48 h (and > 6 h) | `due48:<deadline id>:<due>` | "Deadline in 2 days" / "+ <title>" |
| Open deadline due in ≤ 6 h | `due6:<deadline id>:<due>` | "Deadline in 6 hours" / "+ <title>" |
| Exam registration window opened (begin ≤ now < end) | `regopen:<exam id>:<begin>` | "Exam registration open" |
| Exam registration closes in ≤ 24 h | `regclose:<exam id>:<end>` | "Exam registration closes soon" |
| Registered exam: unregister deadline in ≤ 24 h | `unreg:<exam id>:<deadline>` | "Last day to unregister from an exam" |
| Term period `mainRegistration` starts today / ends tomorrow | `term:<term>:<kind>:<start|end>` | "Course registration opens today" / "… ends tomorrow" |
| A connector becomes `auth_required` | `auth:<connector>:<last_error_at>` | "JKU login needed" (always without details) |

"Open deadline": not done, not hidden, not removed, not a meeting, `moodle_open` is not `false`.
Grades and cancellations are priority `high`; reminders and the login message `default`;
everything else `low`. Changes older than 7 days are not announced.

## When and how

- A run happens after every sync and every 10 minutes (reminders fall between syncs).
  Only one run at a time.
- The login message is sent once per expiry, not after every failed sync.
- The first failed message ends the run, so a server that is down is not hammered; the rest wait
  for the next run. A failed message gets up to 3 more attempts while it is still due, then it is
  dropped. The latest problem is shown in *Settings* (`last_error`, safe text: never the token,
  the topic or the message).
- *Settings* → *Send a test message* sends a fixed test text right away (`POST /api/notifications/test`).
- State: table `Notification` (one row per key), AppState `notify:baseline`, `notify:retries`,
  `notify:last_sent_at`, `notify:last_error`. Code: `backend/notify/`.

// Development only: invented settings, calendar feed, ntfy and local-AI answers for mock-api.mjs.
// Everything here is made up; nothing is sent anywhere.
//
// Switches (POST /__mock):
//   {"feedOff": true}       the feed is off (and {"feedOn": true} creates a new link)
//   {"badFeedPath": true}   the API sends a feed path that leads to another host
//   {"notify": "off" | "on" | "details" | "never" | "error" | "refused" | "xss"}
//   {"testFails": 502}      the test message fails with this status (409, 502 or 500)
//   {"ai": "off" | "on" | "unreachable" | "unchecked" | "xss"}
//   {"aiFails": 409}        the weekly plan fails with this status (409, 503 or 500)
//   {"aiLatency": 3000}     the local model takes this long
//   {"moodleContent": true} {"failSettings": true} {"failFeedAction": true}

import { Failure } from './mock-campus.mjs';

const MIN = 60_000;
const HOUR = 60 * MIN;

/** Shown wherever text from the backend appears, to prove it stays text. */
export const XSS = '<img src=x onerror=alert(1)><script>alert(2)</script>';

const newSecret = () => crypto.randomUUID().replaceAll('-', '') + crypto.randomUUID().slice(0, 8);

const NOTIFY = {
  off: { configured: false, target: null, details: false, sent: null, error: null, refused: null },
  on: {
    configured: true,
    target: 'ntfy.example.org/jkuhub-7f3a9c…',
    details: false,
    sent: 3 * HOUR,
    error: null,
    refused: null,
  },
  details: {
    configured: true,
    target: 'ntfy.example.org/jkuhub-7f3a9c…',
    details: true,
    sent: 26 * HOUR,
    error: null,
    refused: null,
  },
  never: {
    configured: true,
    target: 'push.beispiel.example:8443/jkuhub-2c81…',
    details: false,
    sent: null,
    error: null,
    refused: null,
  },
  error: {
    configured: true,
    target: 'ntfy.example.org/jkuhub-7f3a9c…',
    details: false,
    sent: 2 * 24 * HOUR,
    error: 'ntfy.example.org answered 500 three times; the message "New grade" was dropped',
    refused: null,
  },
  refused: {
    configured: true,
    target: 'ntfy.sh/jkuhub-0b5e…',
    details: false,
    sent: null,
    error: null,
    refused:
      'ntfy.sh is a public third-party server. Set JKU_HUB_NTFY_ALLOW_PUBLIC=true to allow it',
  },
  xss: {
    configured: true,
    target: `https://user:tk_secret@ntfy.example.org/${XSS}?auth=tk_x`,
    details: true,
    sent: 5 * MIN,
    error: `send failed: ${XSS}`,
    refused: `refused: ${XSS}`,
  },
};

const AI = {
  off: { enabled: false, model: null, reachable: null },
  on: { enabled: true, model: 'mock-llama3.1:8b', reachable: true },
  unreachable: { enabled: true, model: 'mock-qwen2.5:14b', reachable: false },
  unchecked: { enabled: true, model: 'mock-llama3.1:8b', reachable: null },
  xss: { enabled: true, model: `<b>bold</b>${XSS}`, reachable: true },
};

const PLAN = `Suggestion for this week (invented by the mock, may be wrong)

- Mon: after Erfundene Algorithmen, start Übungsblatt 5 (about 2 hours).
- Tue: classes until 17:00. In the evening, 45 minutes of Lineare Beispielgebra.
- Wed: finish and submit Übungsblatt 5 before it is due.
- Thu: Checkmark Einheit 6; then prepare for Friday's exam.
- Fri: exam Erfundene Algorithmen at 09:00, HS 91. Afternoon off.
- Sat–Sun: Projektabgabe Teil 1, about 4 hours in two blocks.

**Tip:** keep Thursday evening free for the exam.`;

const XSS_PLAN = `<script>alert('plan')</script>
<img src=x onerror="alert('img')">
**Bold?** [click me](javascript:alert(1)) <a href="javascript:alert(1)">a link</a>
# Not a heading
\u202eright-to-left override\u202c and a null\u0000 byte



${'Very-long-word-without-any-break-'.repeat(8)}end`;

export function createSettings({ now, iso, dayOf, mondayOf }) {
  let secret = newSecret();
  /** Moments set by the test message; until then the preset's times are used. */
  let sentAt = null;
  let sendError = null;

  function notifications(flags) {
    const preset = NOTIFY[flags.notify ?? 'on'] ?? NOTIFY.on;
    const sent = sentAt ?? (preset.sent === null ? null : now() - preset.sent);
    return {
      configured: preset.configured,
      target: preset.target,
      details: preset.details,
      last_sent_at: sent === null ? null : iso(sent),
      last_error: sendError ?? preset.error,
      refused: preset.refused,
    };
  }

  const aiOf = (flags) => AI[flags.ai ?? 'on'] ?? AI.on;

  return {
    setFlags(flags) {
      if (flags.feedOff) secret = null;
      if (flags.feedOn) secret = newSecret();
      if (flags.notify !== undefined) {
        sentAt = null;
        sendError = null;
      }
    },

    settings(flags) {
      if (flags.failSettings) throw new Failure(500, 'the database is locked');
      return {
        feed: {
          enabled: secret !== null,
          path:
            secret === null
              ? null
              : flags.badFeedPath
                ? `//evil.example/feed/${secret}.ics`
                : `/feed/${secret}.ics`,
        },
        notifications: notifications(flags),
        ai: aiOf(flags),
        moodle_content: flags.moodleContent === true,
      };
    },

    rotate(flags) {
      if (flags.failFeedAction) throw new Failure(500, `could not write to the database ${XSS}`);
      secret = newSecret();
      return { path: `/feed/${secret}.ics` };
    },

    disable(flags) {
      if (flags.failFeedAction) throw new Failure(500, 'could not write to the database');
      secret = null;
      return null;
    },

    test(flags) {
      const n = notifications(flags);
      if (!n.configured) throw new Failure(409, 'notifications are not configured');
      if (n.refused) throw new Failure(502, n.refused);
      const status = Number(flags.testFails ?? (flags.notify === 'xss' ? 502 : 0));
      if (status === 409) throw new Failure(409, 'notifications are not configured');
      if (status) {
        sendError = `ntfy.example.org refused the test message: 403 forbidden${flags.notify === 'xss' ? ` ${XSS}` : ''}`;
        throw new Failure(status, sendError);
      }
      sentAt = now();
      sendError = null;
      return null;
    },

    async weeklyPlan(flags, body) {
      const ai = aiOf(flags);
      if (flags.aiLatency) await new Promise((r) => setTimeout(r, Number(flags.aiLatency)));
      const week = body.week_start ?? mondayOf(dayOf(now()));
      if (!/^\d{4}-\d{2}-\d{2}$/.test(week)) throw new Failure(422, 'week_start is not a date');
      const status = Number(flags.aiFails ?? 0);
      if (!ai.enabled || status === 409) throw new Failure(409, 'AI is switched off');
      if (ai.reachable === false || status === 503) {
        throw new Failure(
          503,
          `the local model at 127.0.0.1:11434 did not answer${flags.ai === 'xss' ? ` ${XSS}` : ''}`,
        );
      }
      if (status) throw new Failure(status, `the model crashed ${XSS}`);
      return {
        text: flags.ai === 'xss' ? XSS_PLAN : PLAN,
        model: ai.model,
        generated_at: iso(now()),
        week_start: mondayOf(week),
      };
    },

    /** GET /feed/<secret>.ics: no login, like calendar apps need it. null for any other secret. */
    feed(pathname, events) {
      if (secret === null || pathname !== `/feed/${secret}.ics`) return null;
      const stamp = (value) =>
        new Date(value)
          .toISOString()
          .replace(/[-:]/g, '')
          .replace(/\.\d{3}/, '');
      const escape = (text) => text.replace(/[\\;,]/g, (c) => `\\${c}`).replace(/\n/g, '\\n');
      const lines = ['BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//JKU Hub mock//EN'];
      for (const e of events) {
        lines.push(
          'BEGIN:VEVENT',
          `UID:mock-${e.id}@jku-hub`,
          `DTSTAMP:${stamp(now())}`,
          `DTSTART:${stamp(e.start)}`,
          `DTEND:${stamp(e.end)}`,
          `SUMMARY:${escape(e.title)}`,
          ...(e.location ? [`LOCATION:${escape(e.location)}`] : []),
          ...(e.status === 'cancelled' ? ['STATUS:CANCELLED'] : []),
          'END:VEVENT',
        );
      }
      lines.push('END:VCALENDAR');
      return `${lines.join('\r\n')}\r\n`;
    },
  };
}

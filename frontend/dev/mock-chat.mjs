// Development only: an invented chat with Claude for mock-api.mjs. Nothing is sent anywhere; the
// answers are canned, picked by keywords in the question (today, due, exam, ECTS, Mensa, plan my
// week), and stream in as application/x-ndjson with small delays.
//
// Switches (POST /__mock):
//   {"chat": "no-key"}        not set up: GET /api/chat says how, asking answers 409
//   {"chat": "busy"}          asking answers 409, as while another answer is being written
//   {"chat": "stream-error"}  some text, then an error event (the question stays, unanswered)
//   {"chat": "refusal"}       Claude declines: only a notice
//   {"chat": "cut-off"}       the answer stops early with a notice
//   {"chat": "malformed"}     one line in the middle of the answer is not JSON
//   {"chat": "slow"}          long pauses between the pieces, to try Stop
//   {"chat": null}            back to normal answers
// Closing the request (Stop) ends the answer: the question stays, the partial answer does not.

import { Failure } from './mock-campus.mjs';

const MIN = 60_000;
const DAY = 24 * 60 * MIN;

/** Returned by `ask` once it has taken over the response. */
export const STREAMED = Symbol('streamed');

const SETUP =
  "Run jku-hub set-anthropic-key on the machine (or in the server's terminal) to turn on the assistant.";

const ANSWERS = [
  {
    match: /plan my week|plan.*week|week.*plan/i,
    tools: ['Week', 'Deadlines', 'Study plan', 'Study time'],
    text: `## A plan for this week

You have **3 deadlines** and 9 classes this week. A realistic split:

| Day | Classes | Study block |
|---|---|---|
| Mon | Erfundene Algorithmen 08:30 | Übungsblatt 13, 2 h |
| Tue | Lineare Beispielgebra 08:30 | Read *Skriptum* ch. 7 |
| Wed | Verschobene Vorlesung 12:00 | Betriebssysteme: \`fork()\` exercise |
| Thu | Erfundene Algorithmen exam 09:00 | Rest after the exam |

1. Start **Übungsblatt 13** on Monday: it is due Wednesday 23:59.
2. Keep Thursday light, the exam is at 09:00 in HS 91.
   - Revise graphs and \`Dijkstra\` on Tuesday evening.
3. You studied 6 h 40 min last week; 8 h fits this plan.

The sheet is on [Moodle](https://moodle.jku.at/course/view.php?id=4711).`,
  },
  {
    match: /exam|prüfung/i,
    tools: ['Exams', 'Courses'],
    text: `Your next exams:

- **Erfundene Algorithmen** (VL): Thursday 09:00, HS 91. You are *registered*.
- **Lineare Beispielgebra**: 20 January, registration still open in KUSSS.

Registration closes three days before the exam. JKU Hub cannot register you; use [KUSSS](https://www.kusss.jku.at/kusss/szsearchexam.action).`,
  },
  {
    match: /ects|progress|credits/i,
    tools: ['Study progress', 'Grades'],
    text: `You have **96 of 180 ECTS** (unofficial), 53%.

- Passed this term: *Einführung ins Erfinden* (6 ECTS, grade 2)
- Open with a grade soon: Betriebssysteme zum Schein UE (3 ECTS)

Your unofficial average is \`2.31\`. For the official transcript see the [KUSSS](https://www.kusss.jku.at) page.`,
  },
  {
    match: /mensa|lunch|essen|food/i,
    tools: ['Mensa'],
    text: `Today at the **JKU Mensa** (11:00–14:00):

- *Menü 1*: Kürbisrisotto with parmesan, € 5.90
- *Menü 2*: Schnitzel with potato salad, € 6.70
- *Classic*: Gemüsecurry, € 5.20

Allergens are on the [Mensa page](https://www.mensen.at/standort/mensa-jku/), which I cannot link here.`,
  },
  {
    match: /due|deadline|abgabe/i,
    tools: ['Deadlines', 'Course'],
    text: `Due in the next 7 days:

1. **Übungsblatt 13**, Erfundene Algorithmen: Wednesday 23:59, *not submitted yet*
2. **Quiz 5**, Lineare Beispielgebra: Friday 12:00
3. **Abgabe Shell**, Betriebssysteme zum Schein: Sunday 23:59, submit \`shell.c\` only

Open [Übungsblatt 13 on Moodle](https://moodle.jku.at/mod/assign/view.php?id=90210). A summary of the topic is on [Wikipedia](https://en.wikipedia.org/wiki/Shortest_path_problem).`,
  },
  {
    match: /today|heute/i,
    tools: ['Today', 'Mensa'],
    text: `Today, Monday:

- 08:30–10:00 **Erfundene Algorithmen**, HS 91
- 13:45–15:15 **Betriebssysteme zum Schein** UE, K 999A

Between them there is time for lunch: the Mensa has *Kürbisrisotto*. Bring your \`ssh\` key for the UE. Slides are on [Moodle](https://moodle.jku.at/course/view.php?id=4711); the reading is [on GitHub](https://github.com/example/os-notes).`,
  },
];

const FALLBACK = {
  tools: ['Search', "What's new"],
  text: `I searched your courses and found this:

- **Erfundene Algorithmen**: new slides *Folien Woche 13 – Graphen*
- **Betriebssysteme zum Schein**: the UE moved to K 999A

Search terms like \`Graphen\` also match file names. Everything is on [Moodle](https://moodle.jku.at/my/), and [this blog](https://blog.example.org/study-tips) has general study tips.`,
};

const answerFor = (question) => ANSWERS.find((a) => a.match.test(question)) ?? FALLBACK;

/** The answer's text in small pieces, as the model streams it. */
const piecesOf = (text) => text.match(/(?:\S+\s*){1,3}|\s+/g) ?? [];

const titleOf = (question) => {
  const line = question.trim().split('\n')[0].trim();
  return line.length > 60 ? `${line.slice(0, 59)}…` : line;
};

export function createChat({ now, iso }) {
  let threads;
  let nextId;
  let usage;
  /** The answer being written; one at a time, like the server. */
  let answering = false;

  function seed() {
    const thread = (id, daysAgo, question) => {
      const at = now() - daysAgo * DAY;
      const answer = answerFor(question);
      return {
        id,
        title: titleOf(question),
        updated: at + MIN,
        turns: [
          { role: 'user', text: question, at },
          { role: 'assistant', text: answer.text, tools: answer.tools, notice: null, at: at + MIN },
        ],
      };
    };
    threads = [
      thread(3, 1, 'What is due this week?'),
      thread(2, 3, 'How many ECTS do I have?'),
      thread(1, 9, 'Plan my week around the Algorithmen exam'),
    ];
    nextId = 4;
    usage = {
      answers: 14,
      input_tokens: 182_400,
      output_tokens: 9_870,
      cache_read_tokens: 401_200,
      cache_write_tokens: 61_300,
    };
  }
  seed();

  const find = (id) => threads.find((t) => t.id === id);

  return {
    setFlags(flags) {
      if (flags.reset) seed();
    },

    status(flags) {
      const off = flags.chat === 'no-key';
      return {
        enabled: !off,
        model: 'claude-opus-5-5',
        setup: off ? SETUP : null,
        usage_month: { ...usage },
      };
    },

    threads() {
      return [...threads]
        .sort((a, b) => b.updated - a.updated)
        .map((t) => ({ id: t.id, title: t.title, updated_at: iso(t.updated) }));
    },

    thread(id) {
      const t = find(id);
      if (!t) throw new Failure(404, 'no such thread');
      return {
        id: t.id,
        title: t.title,
        turns: t.turns.map((turn) => ({ ...turn, at: iso(turn.at) })),
      };
    },

    remove(id) {
      if (!find(id)) throw new Failure(404, 'no such thread');
      threads = threads.filter((t) => t.id !== id);
      return null;
    },

    /** POST /api/chat/ask: validates, then streams the answer into `response`. */
    ask(flags, body, response) {
      const question = typeof body.question === 'string' ? body.question : '';
      if (question.trim() === '') throw new Failure(422, 'the question is empty');
      if (question.length > 4000)
        throw new Failure(422, 'the question is longer than 4000 characters');
      if (flags.chat === 'no-key') throw new Failure(409, SETUP);
      if (flags.chat === 'busy' || answering) {
        throw new Failure(409, 'Another question is still being answered.');
      }
      const id = body.thread_id ?? null;
      let thread = id === null ? null : find(id);
      if (thread === undefined) throw new Failure(404, 'no such thread');
      if (thread === null) {
        thread = { id: nextId++, title: titleOf(question), updated: now(), turns: [] };
        threads.push(thread);
      }
      // The question is saved before the answer begins, and stays if the answer fails or stops.
      thread.turns.push({ role: 'user', text: question, at: now() });
      thread.updated = now();

      const mode = flags.chat ?? null;
      const answer = answerFor(question);
      const tools = mode === 'refusal' ? [] : answer.tools;
      const pieces = piecesOf(answer.text);
      /** What is sent after the thread line, in order. */
      const events = [];
      let text = '';
      let notice = null;
      if (mode === 'refusal') {
        notice = 'Claude declined to answer this.';
        events.push({ type: 'notice', text: notice });
      } else {
        for (const label of tools) events.push({ type: 'tool', label });
        const cut =
          mode === 'stream-error'
            ? Math.ceil(pieces.length / 3)
            : mode === 'cut-off'
              ? Math.ceil(pieces.length * 0.6)
              : pieces.length;
        pieces.slice(0, cut).forEach((piece, n) => {
          events.push({ type: 'text', text: piece });
          if (mode === 'malformed' && n === Math.floor(cut / 2))
            events.push('{"type": "text", "te');
        });
        text = pieces.slice(0, cut).join('');
        if (mode === 'cut-off') {
          notice = 'The answer was cut off.';
          events.push({ type: 'notice', text: notice });
        }
        if (mode === 'stream-error') {
          notice = 'Anthropic is overloaded right now. Try again in a minute.';
          events.push({ type: 'error', message: notice });
        }
      }
      events.push({ type: 'done' });

      answering = true;
      response.statusCode = 200;
      response.setHeader('Content-Type', 'application/x-ndjson');
      response.setHeader('Cache-Control', 'no-store');
      const write = (event) =>
        response.write(`${typeof event === 'string' ? event : JSON.stringify(event)}\n`);
      write({ type: 'thread', id: thread.id, title: thread.title });

      let timer = null;
      let finished = false;
      const pause = () => (mode === 'slow' ? 600 + Math.random() * 900 : 30 + Math.random() * 50);
      const next = () => {
        const event = events.shift();
        write(event);
        if (event.type !== 'done') {
          timer = setTimeout(next, pause());
          return;
        }
        finished = true;
        answering = false;
        // Like the server: after an error nothing partial is kept, the question stays unanswered.
        if (mode !== 'stream-error') {
          thread.turns.push({ role: 'assistant', text, tools, notice, at: now() });
          thread.updated = now();
        }
        usage.answers += 1;
        usage.input_tokens += 9_000 + question.length * 3;
        usage.output_tokens += Math.ceil(text.length / 4);
        usage.cache_read_tokens += 24_000;
        response.end();
      };
      // Stop closes the request: the timers end, the question stays, the partial answer does not.
      response.on('close', () => {
        if (finished) return;
        clearTimeout(timer);
        answering = false;
      });
      timer = setTimeout(next, pause());
      return STREAMED;
    },
  };
}

// A small Markdown subset for Claude's answers, parsed into a tree that Markdown.svelte renders
// with Svelte elements. The text is untrusted (the model reads JKU data), so nothing here ever
// becomes HTML: raw HTML stays text, images show their alt text, and only https links to jku.at
// (`jkuUrl`) become links. Unbalanced markers stay literal text. The parser is linear in the
// length of the text, also for inputs made of nothing but markers.

export type Inline =
  | { type: 'text'; text: string }
  /** A single newline inside a paragraph, heading, list item or table cell. */
  | { type: 'break' }
  | { type: 'strong'; children: Inline[] }
  | { type: 'em'; children: Inline[] }
  | { type: 'code'; text: string }
  /** Only with an href that passed `jkuUrl`. */
  | { type: 'link'; href: string; children: Inline[] };

export interface ListItem {
  children: Inline[];
  /** One level of nesting; deeper items join this level. */
  sublist: List | null;
}

export interface List {
  type: 'list';
  ordered: boolean;
  /** The number of the first item of an ordered list. */
  start: number;
  items: ListItem[];
}

/** `key` is the line the block starts on: stable while an answer streams in. */
export type Block = { key: number } & (
  | { type: 'paragraph'; children: Inline[] }
  | { type: 'heading'; level: 1 | 2 | 3; children: Inline[] }
  | List
  /** A fenced code block, shown as plain preformatted text. */
  | { type: 'code'; text: string }
  /** Every row has as many cells as the header. */
  | { type: 'table'; header: Inline[][]; rows: Inline[][][] }
);

/**
 * The URL to link to, or null when `url` must not be a link: only https, without user name or
 * password, on jku.at or a subdomain of it.
 */
export function jkuUrl(url: string): string | null {
  let parsed: URL;
  try {
    parsed = new URL(url);
  } catch {
    return null;
  }
  if (parsed.protocol !== 'https:' || parsed.username !== '' || parsed.password !== '') return null;
  const host = parsed.hostname;
  if (host !== 'jku.at' && !host.endsWith('.jku.at')) return null;
  return parsed.href;
}

// -- blocks -------------------------------------------------------------------------------------

const FENCE = /^ {0,3}(`{3,})[^`]*$/;
const HEADING = /^ {0,3}(#+)(?:[ \t](.*))?$/;
const ITEM = /^( *)([-*]|(\d{1,9})[.)])[ \t]+(.*)$/;
const DELIMITER_CELL = /^:?-+:?$/;
export const MAX_TABLE_COLUMNS = 20;
export const MAX_TABLE_ROWS = 200;

const isBlank = (line: string): boolean => line.trim() === '';

interface ItemLine {
  indent: number;
  ordered: boolean;
  number: number;
  text: string;
}

function itemOf(line: string): ItemLine | null {
  const m = ITEM.exec(line);
  if (!m) return null;
  return {
    indent: m[1]!.length,
    ordered: m[3] !== undefined,
    number: m[3] === undefined ? 1 : Number(m[3]),
    text: m[4]!,
  };
}

/** The cells of a table row: split at every `|` that is not escaped, outer pipes dropped. */
function cellsOf(line: string): string[] {
  let row = line.trim();
  if (row.startsWith('|')) row = row.slice(1);
  if (row.endsWith('|') && !row.endsWith('\\|')) row = row.slice(0, -1);
  const cells: string[] = [];
  let start = 0;
  for (let i = 0; i < row.length; i++) {
    if (row[i] === '\\') i++;
    else if (row[i] === '|') {
      cells.push(row.slice(start, i));
      start = i + 1;
    }
  }
  cells.push(row.slice(start));
  return cells.map((cell) => cell.trim().replaceAll('\\|', '|'));
}

function startsTable(lines: string[], i: number): boolean {
  const next = lines[i + 1];
  return (
    lines[i]!.includes('|') &&
    next !== undefined &&
    next.includes('-') &&
    cellsOf(next).every((cell) => DELIMITER_CELL.test(cell)) &&
    cellsOf(lines[i]!).length === cellsOf(next).length
  );
}

/** A heading's text without the optional closing `#`s (no regex: linear for any spaces). */
function headingText(raw: string): string {
  const text = raw.trim();
  let end = text.length;
  while (end > 0 && text[end - 1] === '#') end--;
  if (end === text.length) return text;
  if (end === 0) return '';
  const before = text[end - 1];
  return before === ' ' || before === '	' ? text.slice(0, end).trim() : text;
}

/** Whether this line begins a block other than a paragraph, ending the paragraph before it. */
function interrupts(lines: string[], i: number): boolean {
  const line = lines[i]!;
  if (FENCE.test(line) || HEADING.test(line) || startsTable(lines, i)) return true;
  const item = itemOf(line);
  // As in CommonMark, an ordered list interrupts a paragraph only when it starts at 1.
  return item !== null && item.text.trim() !== '' && (!item.ordered || item.number === 1);
}

/** Parses Markdown into blocks. Never throws; anything it does not know stays text. */
export function parseMarkdown(source: string): Block[] {
  const lines = source.replace(/\r\n?/g, '\n').split('\n');
  const blocks: Block[] = [];
  let i = 0;
  while (i < lines.length) {
    const line = lines[i]!;
    const key = i;
    if (isBlank(line)) {
      i++;
      continue;
    }

    const fence = FENCE.exec(line);
    if (fence) {
      // Ends at a fence at least as long; an unclosed one runs to the end (still being written).
      const close = new RegExp(`^ {0,3}\`{${fence[1]!.length},}[ \\t]*$`);
      const body: string[] = [];
      i++;
      while (i < lines.length && !close.test(lines[i]!)) body.push(lines[i++]!);
      i++;
      blocks.push({ key, type: 'code', text: body.join('\n') });
      continue;
    }

    const heading = HEADING.exec(line);
    if (heading) {
      const level = Math.min(heading[1]!.length, 3) as 1 | 2 | 3;
      const children = parseInline(headingText(heading[2] ?? ''));
      blocks.push({ key, type: 'heading', level, children });
      i++;
      continue;
    }

    if (startsTable(lines, i)) {
      // Capped, so a hostile answer cannot make rows × columns cells: rows beyond the cap
      // continue as plain text, columns beyond it are cut like cells beyond the header.
      const header = cellsOf(line).slice(0, MAX_TABLE_COLUMNS);
      const rows: Inline[][][] = [];
      i += 2;
      while (
        i < lines.length &&
        rows.length < MAX_TABLE_ROWS &&
        !isBlank(lines[i]!) &&
        lines[i]!.includes('|')
      ) {
        const cells = cellsOf(lines[i++]!);
        rows.push(header.map((_, c) => parseInline(cells[c] ?? '')));
      }
      blocks.push({ key, type: 'table', header: header.map((cell) => parseInline(cell)), rows });
      continue;
    }

    const first = itemOf(line);
    if (first) {
      const list = parseList(lines, i, first);
      blocks.push({ key, ...list.list });
      i = list.end;
      continue;
    }

    const text: string[] = [line.trim()];
    i++;
    while (i < lines.length && !isBlank(lines[i]!) && !interrupts(lines, i)) {
      text.push(lines[i++]!.trim());
    }
    blocks.push({ key, type: 'paragraph', children: parseInline(text.join('\n')) });
  }
  return blocks;
}

/** A list from line `start`, whose first item is `first`, with at most one nested level. */
function parseList(lines: string[], start: number, first: ItemLine): { list: List; end: number } {
  const list: List = { type: 'list', ordered: first.ordered, start: first.number, items: [] };
  const nestedFrom = first.indent + 2;
  /** Raw text of the item being read; nested items go into `sub`. */
  let text: string[] = [first.text];
  let sub: { list: List; text: string[][] } | null = null;

  const closeItem = (): void => {
    let sublist: List | null = null;
    if (sub) {
      sublist = sub.list;
      sublist.items = sub.text.map((t) => ({ children: parseInline(t.join('\n')), sublist: null }));
    }
    list.items.push({ children: parseInline(text.join('\n')), sublist });
    sub = null;
  };

  let i = start + 1;
  while (i < lines.length) {
    const line = lines[i]!;
    let next = i;
    // A blank line continues the list only when another item follows it.
    if (isBlank(line)) {
      while (next < lines.length && isBlank(lines[next]!)) next++;
      if (next === lines.length || itemOf(lines[next]!) === null) break;
    }
    const current = lines[next]!;
    if (FENCE.test(current) || HEADING.test(current) || startsTable(lines, next)) break;
    const item = itemOf(current);
    if (item && item.indent >= nestedFrom) {
      if (sub) sub.text.push([item.text]);
      else {
        sub = {
          list: { type: 'list', ordered: item.ordered, start: item.number, items: [] },
          text: [[item.text]],
        };
      }
    } else if (item) {
      // Another kind of list (or a blank line before a nested one) starts a new list.
      if (item.ordered !== list.ordered) break;
      closeItem();
      text = [item.text];
    } else {
      // Continuation of the item (or nested item) being read.
      const target = sub ? sub.text[sub.text.length - 1]! : text;
      target.push(current.trim());
    }
    i = next + 1;
  }
  closeItem();
  return { list, end: i };
}

// -- inlines ------------------------------------------------------------------------------------

/** Emphasis nested deeper stays literal: keeps the recursion shallow for any input. */
const MAX_DEPTH = 12;

const ASCII_PUNCTUATION = /[!-/:-@[-`{-~]/;
const PUNCTUATION = /[\p{P}\p{S}]/u;
const isSpace = (c: string): boolean => c === '' || /\s/.test(c);
const isPunct = (c: string): boolean => c !== '' && PUNCTUATION.test(c);

/** Characters that may begin something other than text. */
const SPECIAL = /[\\\n`![*_]/g;

type Token =
  | { kind: 'node'; node: Inline }
  /** A run of 1 to 3 `*` or `_` that may open and/or close emphasis. */
  | { kind: 'delim'; raw: string; open: boolean; close: boolean };

/** Adds a node, merging neighbouring text. */
function append(nodes: Inline[], node: Inline): void {
  const last = nodes[nodes.length - 1];
  if (node.type === 'text' && last?.type === 'text') last.text += node.text;
  else nodes.push(node.type === 'text' ? { ...node } : node);
}

/** `[label](url)` from the `[` at `at`, or null. No brackets in the label, none in the URL. */
function bracketAt(s: string, at: number): { label: string; url: string; end: number } | null {
  let j = at + 1;
  while (j < s.length && s[j] !== '[' && s[j] !== ']') j += s[j] === '\\' ? 2 : 1;
  if (s[j] !== ']' || s[j + 1] !== '(') return null;
  let k = j + 2;
  while (k < s.length && !/[\s()[\]<>]/.test(s[k]!)) k++;
  if (s[k] !== ')' || k === j + 2) return null;
  return { label: s.slice(at + 1, j), url: s.slice(j + 2, k), end: k + 1 };
}

/** Inline Markdown into nodes. Never throws; newlines become breaks. */
export function parseInline(s: string): Inline[] {
  const tokens = tokenize(s);
  const matched = pairs(tokens);
  const out: Inline[] = [];

  function walk(from: number, to: number, depth: number, into: Inline[]): void {
    let i = from;
    while (i < to) {
      const token = tokens[i]!;
      const close = token.kind === 'delim' ? matched.get(i) : undefined;
      if (token.kind === 'node') append(into, token.node);
      else if (close === undefined || depth >= MAX_DEPTH)
        append(into, { type: 'text', text: token.raw });
      else {
        const children: Inline[] = [];
        walk(i + 1, close, depth + 1, children);
        if (token.raw.length === 1) into.push({ type: 'em', children });
        else if (token.raw.length === 2) into.push({ type: 'strong', children });
        else into.push({ type: 'strong', children: [{ type: 'em', children }] });
        i = close;
      }
      i++;
    }
  }

  walk(0, tokens.length, 0, out);
  return out;
}

function tokenize(s: string): Token[] {
  const tokens: Token[] = [];
  let text = '';
  const flush = (): void => {
    if (text !== '') tokens.push({ kind: 'node', node: { type: 'text', text } });
    text = '';
  };
  const push = (node: Inline): void => {
    flush();
    tokens.push({ kind: 'node', node });
  };

  // Every backtick run, by length, so that an opening run finds its closing run in one pass.
  const runs = new Map<number, number[]>();
  for (const m of s.matchAll(/`+/g)) {
    const list = runs.get(m[0].length) ?? [];
    list.push(m.index);
    runs.set(m[0].length, list);
  }
  const seen = new Map<number, number>();
  /** The start of the next run of exactly `length` backticks after `after`, or -1. */
  const closingRun = (length: number, after: number): number => {
    const list = runs.get(length) ?? [];
    let n = seen.get(length) ?? 0;
    while (n < list.length && list[n]! <= after) n++;
    seen.set(length, n);
    return n < list.length ? list[n]! : -1;
  };

  let i = 0;
  while (i < s.length) {
    SPECIAL.lastIndex = i;
    const at = SPECIAL.exec(s)?.index ?? s.length;
    text += s.slice(i, at);
    i = at;
    if (i >= s.length) break;
    const c = s[i]!;
    let end = i + 1;
    while ((c === '`' || c === '*' || c === '_') && s[end] === c) end++;

    if (c === '\\') {
      const next = s[i + 1] ?? '';
      text += ASCII_PUNCTUATION.test(next) ? next : '\\';
      i += ASCII_PUNCTUATION.test(next) ? 2 : 1;
    } else if (c === '\n') {
      push({ type: 'break' });
      i++;
    } else if (c === '`') {
      const length = end - i;
      // A run whose first backtick was escaped is not a run of this length: it stays literal.
      const close = s[i - 1] === '`' ? -1 : closingRun(length, i);
      if (close === -1) {
        text += s.slice(i, end);
        i = end;
        continue;
      }
      let code = s.slice(end, close).replaceAll('\n', ' ');
      if (code.length > 2 && code.startsWith(' ') && code.endsWith(' ') && code.trim() !== '') {
        code = code.slice(1, -1);
      }
      push({ type: 'code', text: code });
      i = close + length;
    } else if (c === '!' && s[i + 1] === '[') {
      // Images never load: only their alt text shows, as it was written.
      const image = bracketAt(s, i + 1);
      text += image ? image.label : '!';
      i = image ? image.end : i + 1;
    } else if (c === '[') {
      const link = bracketAt(s, i);
      if (link) {
        const children = parseInline(link.label);
        const href = jkuUrl(link.url);
        if (href !== null) push({ type: 'link', href, children });
        // Any other link shows only its text.
        else for (const child of children) push(child);
        i = link.end;
      } else {
        text += '[';
        i++;
      }
    } else if (c === '!') {
      text += '!';
      i++;
    } else {
      // A run of `*` or `_`, with CommonMark's flanking rules.
      const raw = s.slice(i, end);
      const before = s[i - 1] ?? '';
      const after = s[end] ?? '';
      const left = !isSpace(after) && (!isPunct(after) || isSpace(before) || isPunct(before));
      const right = !isSpace(before) && (!isPunct(before) || isSpace(after) || isPunct(after));
      // No emphasis with `_` inside words: snake_case stays as it is.
      const open = c === '*' ? left : left && (!right || isPunct(before));
      const close = c === '*' ? right : right && (!left || isPunct(after));
      if (raw.length > 3) text += raw;
      else {
        flush();
        tokens.push({ kind: 'delim', raw, open, close });
      }
      i = end;
    }
  }
  flush();
  return tokens;
}

/**
 * Pairs each closing run with the nearest open run of the same characters, as in CommonMark;
 * runs between a pair can no longer pair. Linear: a kind that found no opener below some height
 * never searches below it again.
 */
function pairs(tokens: Token[]): Map<number, number> {
  const matched = new Map<number, number>();
  const stack: number[] = [];
  const bottom = new Map<string, number>();
  tokens.forEach((token, i) => {
    if (token.kind !== 'delim') return;
    if (token.close) {
      let found = -1;
      for (let h = stack.length - 1; h >= (bottom.get(token.raw) ?? 0); h--) {
        const opener = tokens[stack[h]!] as { raw: string };
        if (opener.raw === token.raw) {
          found = h;
          break;
        }
      }
      if (found !== -1) {
        matched.set(stack[found]!, i);
        stack.length = found;
        for (const [raw, height] of bottom) bottom.set(raw, Math.min(height, found));
        return;
      }
      bottom.set(token.raw, stack.length);
    }
    if (token.open) stack.push(i);
  });
  return matched;
}

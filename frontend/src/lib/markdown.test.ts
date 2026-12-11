import { describe, expect, it } from 'vitest';
import {
  jkuUrl,
  MAX_TABLE_COLUMNS,
  MAX_TABLE_ROWS,
  parseInline,
  parseMarkdown,
  type Block,
  type Inline,
} from './markdown';

const text = (t: string): Inline => ({ type: 'text', text: t });
const para = (children: Inline[]) => ({ type: 'paragraph', children });

/** Every inline node of the blocks, at any depth. */
function inlinesOf(blocks: Block[]): Inline[] {
  const all: Inline[] = [];
  const walk = (nodes: Inline[]): void => {
    for (const node of nodes) {
      all.push(node);
      if ('children' in node) walk(node.children);
    }
  };
  for (const block of blocks) {
    if (block.type === 'paragraph' || block.type === 'heading') walk(block.children);
    else if (block.type === 'list') {
      for (const item of block.items) {
        walk(item.children);
        for (const sub of item.sublist?.items ?? []) walk(sub.children);
      }
    } else if (block.type === 'table') {
      for (const cell of [...block.header, ...block.rows.flat()]) walk(cell);
    }
  }
  return all;
}

const links = (source: string) =>
  inlinesOf(parseMarkdown(source)).filter((node) => node.type === 'link');

/** The visible text of the blocks, the way Markdown.svelte shows it. */
function plain(nodes: Inline[]): string {
  return nodes
    .map((n) =>
      n.type === 'text' || n.type === 'code'
        ? n.text
        : n.type === 'break'
          ? '\n'
          : plain(n.children),
    )
    .join('');
}

describe('jkuUrl', () => {
  it.each([
    'https://www.jku.at/x',
    'https://moodle.jku.at/course/view.php?id=1',
    'https://jku.at',
    'https://JKU.AT/a',
    'https://www.kusss.jku.at/kusss/index.action#top',
  ])('lets %s through', (url) => {
    expect(jkuUrl(url)).toBe(new URL(url).href);
  });

  it.each([
    'javascript:alert(1)',
    'JaVaScRiPt:alert(1)',
    'data:text/html,<script>alert(1)</script>',
    'http://jku.at',
    'https://jku.at.evil.example',
    'https://evil.example/?jku.at',
    'https://evil.example#.jku.at',
    'https://user@evil.example',
    'https://jku.at@evil.example',
    'https://user@jku.at',
    'https://user:pw@moodle.jku.at',
    'https://evil-jku.at',
    'https://notjku.at',
    'https://jku.at.',
    '//jku.at',
    '/relative',
    'jku.at',
    'ftp://jku.at',
    '',
  ])('rejects %j', (url) => {
    expect(jkuUrl(url)).toBeNull();
  });
});

describe('blocks', () => {
  it('keeps single newlines in a paragraph as breaks and splits at blank lines', () => {
    expect(parseMarkdown('one\ntwo\n\n\nthree')).toEqual([
      { key: 0, ...para([text('one'), { type: 'break' }, text('two')]) },
      { key: 4, ...para([text('three')]) },
    ]);
  });

  it('reads Windows line ends', () => {
    expect(parseMarkdown('a\r\nb\r\n\r\nc')).toEqual([
      { key: 0, ...para([text('a'), { type: 'break' }, text('b')]) },
      { key: 3, ...para([text('c')]) },
    ]);
  });

  it('returns nothing for empty or blank text', () => {
    expect(parseMarkdown('')).toEqual([]);
    expect(parseMarkdown('  \n\n \t')).toEqual([]);
  });

  it('reads headings 1 to 3 and treats deeper ones as 3', () => {
    expect(parseMarkdown('# One\n## Two\n### Three\n#### Four\n###### Six ##')).toEqual([
      { key: 0, type: 'heading', level: 1, children: [text('One')] },
      { key: 1, type: 'heading', level: 2, children: [text('Two')] },
      { key: 2, type: 'heading', level: 3, children: [text('Three')] },
      { key: 3, type: 'heading', level: 3, children: [text('Four')] },
      { key: 4, type: 'heading', level: 3, children: [text('Six')] },
    ]);
  });

  it('needs a space after the #', () => {
    expect(parseMarkdown('#hashtag')).toEqual([{ key: 0, ...para([text('#hashtag')]) }]);
    expect(parseMarkdown('# C#')).toEqual([
      { key: 0, type: 'heading', level: 1, children: [text('C#')] },
    ]);
  });

  it('ends a paragraph at a heading', () => {
    expect(parseMarkdown('text\n## Next').map((b) => b.type)).toEqual(['paragraph', 'heading']);
  });

  it('reads unordered lists with - and *', () => {
    expect(parseMarkdown('- one\n- **two**\n* three')).toEqual([
      {
        key: 0,
        type: 'list',
        ordered: false,
        start: 1,
        items: [
          { children: [text('one')], sublist: null },
          { children: [{ type: 'strong', children: [text('two')] }], sublist: null },
          { children: [text('three')], sublist: null },
        ],
      },
    ]);
  });

  it('reads ordered lists with their first number', () => {
    expect(parseMarkdown('3. three\n4. four')).toEqual([
      {
        key: 0,
        type: 'list',
        ordered: true,
        start: 3,
        items: [
          { children: [text('three')], sublist: null },
          { children: [text('four')], sublist: null },
        ],
      },
    ]);
  });

  it('nests one level, and deeper items join that level', () => {
    const [list] = parseMarkdown('1. Mon\n   - Algorithms\n      - deeper\n2. Tue\n  * Mensa');
    expect(list).toEqual({
      key: 0,
      type: 'list',
      ordered: true,
      start: 1,
      items: [
        {
          children: [text('Mon')],
          sublist: {
            type: 'list',
            ordered: false,
            start: 1,
            items: [
              { children: [text('Algorithms')], sublist: null },
              { children: [text('deeper')], sublist: null },
            ],
          },
        },
        {
          children: [text('Tue')],
          sublist: {
            type: 'list',
            ordered: false,
            start: 1,
            items: [{ children: [text('Mensa')], sublist: null }],
          },
        },
      ],
    });
  });

  it('keeps a list across blank lines between items, and continues items on the next line', () => {
    const blocks = parseMarkdown('- one\n  more\n\n- two\n\nafter');
    expect(blocks).toEqual([
      {
        key: 0,
        type: 'list',
        ordered: false,
        start: 1,
        items: [
          { children: [text('one'), { type: 'break' }, text('more')], sublist: null },
          { children: [text('two')], sublist: null },
        ],
      },
      { key: 5, ...para([text('after')]) },
    ]);
  });

  it('starts a new list when the kind of list changes', () => {
    const blocks = parseMarkdown('- a\n1. b');
    expect(blocks.map((b) => b.type === 'list' && b.ordered)).toEqual([false, true]);
  });

  it('lets a list interrupt a paragraph, an ordered one only from 1', () => {
    expect(parseMarkdown('Due:\n- a\n- b').map((b) => b.type)).toEqual(['paragraph', 'list']);
    expect(parseMarkdown('Steps:\n1. a').map((b) => b.type)).toEqual(['paragraph', 'list']);
    expect(parseMarkdown('in the year\n2026. It was').map((b) => b.type)).toEqual(['paragraph']);
  });

  it('does not read *emphasis* or **bold** at the start of a line as a list', () => {
    expect(parseMarkdown('*Note:* x\n**Bold** y').map((b) => b.type)).toEqual(['paragraph']);
  });

  it('shows fenced code as it is, without formatting or links', () => {
    const source = '```python\n**not bold** [x](https://www.jku.at)\n  <b>kept</b>\n```\nafter';
    expect(parseMarkdown(source)).toEqual([
      { key: 0, type: 'code', text: '**not bold** [x](https://www.jku.at)\n  <b>kept</b>' },
      { key: 4, ...para([text('after')]) },
    ]);
  });

  it('closes a fence only with at least as many backticks', () => {
    expect(parseMarkdown('````\n```\n````')).toEqual([{ key: 0, type: 'code', text: '```' }]);
  });

  it('runs an unclosed fence to the end, as while it is still being written', () => {
    expect(parseMarkdown('text\n```\nline 1\nline 2')).toEqual([
      { key: 0, ...para([text('text')]) },
      { key: 1, type: 'code', text: 'line 1\nline 2' },
    ]);
  });

  it('reads simple tables, padding and cutting rows to the header', () => {
    const source =
      'Courses:\n| Course | ECTS |\n|:---|---:|\n| **Algo** | 6 |\n| a \\| b |\n| x | y | z |\n\nafter';
    expect(parseMarkdown(source)).toEqual([
      { key: 0, ...para([text('Courses:')]) },
      {
        key: 1,
        type: 'table',
        header: [[text('Course')], [text('ECTS')]],
        rows: [
          [[{ type: 'strong', children: [text('Algo')] }], [text('6')]],
          [[text('a | b')], []],
          [[text('x')], [text('y')]],
        ],
      },
      { key: 7, ...para([text('after')]) },
    ]);
  });

  it('caps tables, so a hostile answer cannot make millions of cells', () => {
    const width = 3000;
    const source = [
      '|' + ' h |'.repeat(width),
      '|' + '---|'.repeat(width),
      ...Array.from({ length: 3000 }, () => '|'),
    ].join('\n');
    const started = performance.now();
    const blocks = parseMarkdown(source);
    expect(performance.now() - started).toBeLessThan(500);
    const table = blocks[0];
    if (table?.type !== 'table') throw new Error('expected a table first');
    expect(table.header).toHaveLength(MAX_TABLE_COLUMNS);
    expect(table.rows).toHaveLength(MAX_TABLE_ROWS);
    const cells = blocks.reduce(
      (n, b) => n + (b.type === 'table' ? b.rows.length * b.header.length : 0),
      0,
    );
    expect(cells).toBeLessThanOrEqual(MAX_TABLE_COLUMNS * MAX_TABLE_ROWS);
  });

  it('keeps pipes as text without a delimiter row of the same width', () => {
    expect(parseMarkdown('a | b\nc | d').map((b) => b.type)).toEqual(['paragraph']);
    expect(parseMarkdown('| a | b |\n|---|').map((b) => b.type)).toEqual(['paragraph']);
    expect(parseMarkdown('| a | b |\n| x | y |').map((b) => b.type)).toEqual(['paragraph']);
  });

  it('keys blocks by their first line, so that streaming more text keeps earlier keys', () => {
    const partial = parseMarkdown('# Hi\n\n- a\n- b');
    const more = parseMarkdown('# Hi\n\n- a\n- b\n\nMore text');
    expect(partial.map((b) => b.key)).toEqual([0, 2]);
    expect(more.map((b) => b.key)).toEqual([0, 2, 5]);
  });
});

describe('inlines', () => {
  it('reads bold, italic and inline code', () => {
    expect(parseInline('**bold**, *it* and _it_ with `co*de*`')).toEqual([
      { type: 'strong', children: [text('bold')] },
      text(', '),
      { type: 'em', children: [text('it')] },
      text(' and '),
      { type: 'em', children: [text('it')] },
      text(' with '),
      { type: 'code', text: 'co*de*' },
    ]);
  });

  it('nests emphasis', () => {
    expect(parseInline('**a *b* c**')).toEqual([
      { type: 'strong', children: [text('a '), { type: 'em', children: [text('b')] }, text(' c')] },
    ]);
    expect(parseInline('***both***')).toEqual([
      { type: 'strong', children: [{ type: 'em', children: [text('both')] }] },
    ]);
  });

  it('keeps unbalanced markers as text', () => {
    for (const source of [
      '**open',
      'close**',
      '*a',
      '**a*',
      'a * b * c',
      '`code',
      '_a',
      '****x****',
    ]) {
      expect(parseInline(source)).toEqual([text(source)]);
    }
  });

  it('does not read underscores inside words as emphasis', () => {
    expect(parseInline('snake_case_name and 2*3*4')).toEqual([
      text('snake_case_name and 2'),
      { type: 'em', children: [text('3')] },
      text('4'),
    ]);
    expect(parseInline('my_var_')).toEqual([text('my_var_')]);
  });

  it('keeps everything in code spans literal, also links and HTML', () => {
    expect(parseInline('`[x](https://www.jku.at)` `` a`b `` ` <b> `')).toEqual([
      { type: 'code', text: '[x](https://www.jku.at)' },
      text(' '),
      { type: 'code', text: 'a`b' },
      text(' '),
      { type: 'code', text: '<b>' },
    ]);
  });

  it('reads backslash escapes', () => {
    expect(parseInline('\\*not\\* \\[x\\](https://www.jku.at) a\\b \\`x`')).toEqual([
      text('*not* [x](https://www.jku.at) a\\b `x`'),
    ]);
  });

  it('turns newlines into breaks', () => {
    expect(parseInline('a\nb')).toEqual([text('a'), { type: 'break' }, text('b')]);
  });

  it('links to jku.at, with formatting in the text', () => {
    expect(
      parseInline('see [the **course**](https://moodle.jku.at/course/view.php?id=1).'),
    ).toEqual([
      text('see '),
      {
        type: 'link',
        href: 'https://moodle.jku.at/course/view.php?id=1',
        children: [text('the '), { type: 'strong', children: [text('course')] }],
      },
      text('.'),
    ]);
  });

  it.each(['https://www.jku.at/x', 'https://moodle.jku.at/course/view.php?id=1', 'https://jku.at'])(
    'makes a link of %s',
    (url) => {
      expect(links(`[x](${url})`)).toEqual([
        { type: 'link', href: new URL(url).href, children: [text('x')] },
      ]);
    },
  );

  it('shows only the text of a link elsewhere, without auto-linking bare URLs', () => {
    expect(
      parseInline('[Wikipedia](https://en.wikipedia.org/wiki/JKU) https://www.jku.at'),
    ).toEqual([text('Wikipedia https://www.jku.at')]);
  });
});

describe('untrusted text', () => {
  it.each([
    '<script>alert(1)</script>',
    '<img src=x onerror=alert(1)>',
    '<a href="https://evil.example">x</a>',
  ])('keeps raw HTML as text: %s', (source) => {
    expect(parseMarkdown(source)).toEqual([{ key: 0, ...para([text(source)]) }]);
  });

  it.each([
    ['[x](JaVaScRiPt:alert(1))', '[x](JaVaScRiPt:alert(1))'],
    ['[x](javascript:alert(1))', '[x](javascript:alert(1))'],
    ['[x](javascript:alert`1`)', 'x'],
    [
      '[x](data:text/html,<script>alert(1)</script>)',
      '[x](data:text/html,<script>alert(1)</script>)',
    ],
    ['[x](data:text/html,hi)', 'x'],
    ['[x](http://jku.at)', 'x'],
    ['[x](https://jku.at.evil.example)', 'x'],
    ['[x](https://evil.example/?jku.at)', 'x'],
    ['[x](https://evil.example#.jku.at)', 'x'],
    ['[x](https://user@evil.example)', 'x'],
    ['[x](https://jku.at@evil.example)', 'x'],
    ['[x](https://user:pw@moodle.jku.at)', 'x'],
    ['[x](//jku.at)', 'x'],
    ['[x](/relative)', 'x'],
    ['![a](https://jku.at/x.png)', 'a'],
    ['![a](https://evil.example/x.png)', 'a'],
    ['[![a](https://jku.at/x.png)](https://jku.at)', '[a](https://jku.at)'],
    // A nested [ in the text: the inner link is the only candidate, and it is not to jku.at.
    ['[a [b](https://evil.example) c](https://jku.at)', '[a b c](https://jku.at)'],
    ['[a [b] c](https://www.jku.at)', '[a [b] c](https://www.jku.at)'],
    // A ) or ( in the URL: the URL ends at the first ), and one with a ( is no link at all.
    [
      '[x](https://jku.at.evil.example/(https://jku.at))',
      '[x](https://jku.at.evil.example/(https://jku.at))',
    ],
    ['[x](https://evil.example/)https://jku.at)', 'xhttps://jku.at)'],
    ['[x](https://evil.example https://jku.at)', '[x](https://evil.example https://jku.at)'],
    ['[x](<https://jku.at>)', '[x](<https://jku.at>)'],
    ['[x](https://evil.example "https://jku.at")', '[x](https://evil.example "https://jku.at")'],
    ['https://www.jku.at/bare', 'https://www.jku.at/bare'],
  ])('makes no link of %s', (source, shown) => {
    expect(links(source)).toEqual([]);
    expect(plain(inlinesOf(parseMarkdown(source)))).toBe(shown);
  });

  it('makes no link in headings, list items or table cells either', () => {
    const source =
      '# [h](javascript:x)\n- [l](https://evil.example)\n\n| [t](http://jku.at) |\n|---|';
    expect(links(source)).toEqual([]);
    expect(inlinesOf(parseMarkdown(source)).every((n) => n.type === 'text')).toBe(true);
  });

  it('links exactly what it checked', () => {
    for (const source of [
      '[x](https://www.jku.at/a)b)',
      '[x](https://www.jku.at\\@evil.example)',
      '[x](https:\\\\evil.example\\@www.jku.at)',
      '[x](https://www.jku.at%2F@evil.example)',
      '[x](https://evil.example\\.jku.at)',
    ]) {
      for (const link of links(source) as { href: string }[]) {
        expect(new URL(link.href).hostname.endsWith('.jku.at')).toBe(true);
        expect(jkuUrl(link.href)).toBe(link.href);
      }
    }
  });

  it.each([
    ['*', 20_000],
    ['[', 20_000],
    ['_', 20_000],
    ['`', 20_000],
    ['*a ', 7_000],
    ['**a ', 5_000],
    ['[a](', 5_000],
    ['[a](https://jku.at/', 1_000],
    ['![', 10_000],
    ['\\`', 10_000],
    ['` ``', 5_000],
    ['_a *b ', 4_000],
    ['- ', 10_000],
    ['# ', 10_000],
    ['| ', 10_000],
    ['```\n', 5_000],
  ])('parses %j × %i in under 200 ms', (piece, times) => {
    const source = piece.repeat(times);
    const started = performance.now();
    const blocks = parseMarkdown(source);
    const elapsed = performance.now() - started;
    expect(source.length).toBeGreaterThanOrEqual(10_000);
    expect(blocks.length).toBeGreaterThanOrEqual(1);
    expect(elapsed).toBeLessThan(200);
  });

  it('parses 20,000 characters of mixed markers in under 200 ms', () => {
    const source = Array.from(
      { length: 20_000 },
      (_, i) => '*_[]()`!\\ \n#|-'[(i * 7919) % 15],
    ).join('');
    const started = performance.now();
    parseMarkdown(source);
    expect(performance.now() - started).toBeLessThan(200);
  });

  it('keeps deep emphasis literal instead of nesting without end', () => {
    const source = '*a '.repeat(1000) + 'x' + ' b*'.repeat(1000);
    let depth = 0;
    let nodes = parseInline(source);
    while (nodes.some((n) => n.type === 'em')) {
      nodes = (nodes.find((n) => n.type === 'em') as { children: Inline[] }).children;
      depth++;
    }
    expect(depth).toBeLessThanOrEqual(12);
    expect(plain(parseInline(source)).replaceAll('*', '')).toBe(source.replaceAll('*', ''));
  });
});

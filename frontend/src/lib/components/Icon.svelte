<script module lang="ts">
  // Outline icons on a 24 by 24 grid, drawn for this app.
  const PATHS = {
    check: 'M5 12.5l4.5 4.5L19 7.5',
    alert: 'M12 4L2.8 19.5h18.4zM12 10v4.5M12 17v.4',
    cross: 'M6 6l12 12M18 6L6 18',
    ban: 'M12 3.5a8.5 8.5 0 100 17 8.5 8.5 0 000-17zM6 6l12 12',
    arrow: 'M4 12h15M13.5 6.5L19 12l-5.5 5.5',
    swap: 'M4 8h15l-4-4M20 16H5l4 4',
    pin: 'M12 21s-6.5-6-6.5-11a6.5 6.5 0 0113 0c0 5-6.5 11-6.5 11zM12 12.2a2.2 2.2 0 100-4.4 2.2 2.2 0 000 4.4z',
    external: 'M14 4h6v6M20 4l-9 9M18 14v5a1 1 0 01-1 1H5a1 1 0 01-1-1V7a1 1 0 011-1h5',
    sync: 'M20 11a8 8 0 00-14.5-3.5L4 9M4 4v5h5M4 13a8 8 0 0014.5 3.5L20 15M20 20v-5h-5',
    sun: 'M12 8a4 4 0 100 8 4 4 0 000-8zM12 2.5v2M12 19.5v2M2.5 12h2M19.5 12h2M5.3 5.3l1.4 1.4M17.3 17.3l1.4 1.4M5.3 18.7l1.4-1.4M17.3 6.7l1.4-1.4',
    moon: 'M20 14.5A8.5 8.5 0 019.5 4a8.5 8.5 0 1010.5 10.5z',
    screen: 'M3.5 5h17v11h-17zM9 20h6M12 16v4',
    key: 'M8 11a4 4 0 100 8 4 4 0 000-8zM11 12.2L20 3.5M16 7.5l3 3',
    left: 'M14.5 5.5L8 12l6.5 6.5',
    right: 'M9.5 5.5L16 12l-6.5 6.5',
    plus: 'M12 5v14M5 12h14',
    clock: 'M12 3.5a8.5 8.5 0 100 17 8.5 8.5 0 000-17zM12 7.5V12l3 2',
    dots: 'M5 12h.01M12 12h.01M19 12h.01',
    minus: 'M6 12h12',
    circle: 'M12 3.5a8.5 8.5 0 100 17 8.5 8.5 0 000-17z',
    unknown:
      'M12 3.5a8.5 8.5 0 100 17 8.5 8.5 0 000-17zM9.6 9.5a2.4 2.4 0 113.6 2.1c-.8.5-1.2 1-1.2 1.9M12 16.6v.3',
    search: 'M10.5 4a6.5 6.5 0 100 13 6.5 6.5 0 000-13zM15.5 15.5L20.5 20.5',
    down: 'M5.5 9.5L12 16l6.5-6.5',
    download: 'M12 4v11M7 10.5l5 5 5-5M5 19.5h14',
    out: 'M10 4H5a1 1 0 00-1 1v14a1 1 0 001 1h5M9.5 12H20M15.5 7.5L20 12l-4.5 4.5',
    calendar: 'M4.5 6h15v14h-15zM4.5 10.5h15M8.5 3.5v4M15.5 3.5v4',
    menu: 'M4 6.5h16M4 12h16M4 17.5h16',
    info: 'M12 3.5a8.5 8.5 0 100 17 8.5 8.5 0 000-17zM12 11v5.5M12 7.8v.2',
    play: 'M8 5.5v13l10.5-6.5z',
    stop: 'M7 7h10v10H7z',
    trash: 'M4.5 7h15M9.5 7V4.5h5V7M6.5 7l1 12.5h9l1-12.5',
    offline:
      'M3.5 3.5l17 17M8.6 16.2a4.8 4.8 0 016.8 0M5.2 12.6a9.6 9.6 0 014.2-2.3M14.6 10.4a9.6 9.6 0 014.2 2.2M2 9a14 14 0 015-2.9M12 5a14 14 0 0110 4M12 19.6v.2',
    bell: 'M6.5 16.5V11a5.5 5.5 0 0111 0v5.5l1.5 1.5H5zM10 20.5h4',
    copy: 'M9 9h10.5v10.5H9zM15 9V4.5H4.5V15H9',
    spark: 'M12 3.5l1.9 5.6 5.6 1.9-5.6 1.9L12 18.5l-1.9-5.6L4.5 11l5.6-1.9z',
    // The shell's navigation.
    chat: 'M5 4.5h14A1.5 1.5 0 0120.5 6v9a1.5 1.5 0 01-1.5 1.5h-7.5L7 20v-3.5H5A1.5 1.5 0 013.5 15V6A1.5 1.5 0 015 4.5z',
    today: 'M4.5 6h15v14h-15zM4.5 10.5h15M8.5 3.5v4M15.5 3.5v4M10.5 14h3v3h-3z',
    week: 'M4.5 6h15v14h-15zM4.5 10.5h15M8.5 3.5v4M15.5 3.5v4M9.5 10.5V20M14.5 10.5V20',
    flag: 'M5.5 21V4M5.5 4.5h12l-2.5 4 2.5 4h-12',
    exam: 'M6.5 3.5h7l4 4v13h-11zM13.5 3.5v4h4M9 12.5h6M9 16h4',
    grades: 'M4.5 20h15M7 16.5v-4M12 16.5v-9M17 16.5V10',
    book: 'M12 6.5C10.5 5 8 4.5 4 4.5v13c4 0 6.5.5 8 2 1.5-1.5 4-2 8-2v-13c-4 0-6.5.5-8 2zM12 6.5v13',
    news: 'M4.5 5h12v13.5A1.5 1.5 0 0018 20H6a1.5 1.5 0 01-1.5-1.5zM16.5 9h3v9.5a1.5 1.5 0 01-3 0M8 9h5M8 12.5h5M8 16h3',
    planner:
      'M4 6.5l1.5 1.5L8.5 5M4 12.5l1.5 1.5 3-3M4 18.5l1.5 1.5 3-3M11.5 7h8.5M11.5 13h8.5M11.5 19h8.5',
    mensa: 'M7 3.5v6a2 2 0 002 2v9M11 3.5v6a2 2 0 01-2 2M9 3.5v5M17 20.5v-17c-2 1.5-3 4-3 7v3h3',
    door: 'M6 20.5v-16a1 1 0 011-1h10a1 1 0 011 1v16M4 20.5h16M14.5 12v.5',
    stopwatch:
      'M12 7.5a6.5 6.5 0 100 13 6.5 6.5 0 000-13zM12 11v3l2 1.5M10 3h4M12 3v4.5M18 6.5l1.5-1.5',
    sliders: 'M4 7h9M17 7h3M4 17h3M11 17h9M15 5v4M9 15v4',
    compose:
      'M11 4.5H6A1.5 1.5 0 004.5 6v12A1.5 1.5 0 006 19.5h12a1.5 1.5 0 001.5-1.5v-5M17.5 3.5l3 3L12 15H9v-3z',
    pulse: 'M3 12h4l2.5-6 5 12 2.5-6h4',
  } as const;

  export type IconName = keyof typeof PATHS;
</script>

<script lang="ts">
  interface Props {
    name: IconName;
    size?: string;
    spin?: boolean;
  }
  let { name, size = '1em', spin = false }: Props = $props();
</script>

<svg
  class={['inline-block shrink-0', spin && 'animate-spin']}
  width={size}
  height={size}
  viewBox="0 0 24 24"
  fill="none"
  stroke="currentColor"
  stroke-width="2"
  stroke-linecap="round"
  stroke-linejoin="round"
  aria-hidden="true"
>
  <path d={PATHS[name]} />
</svg>

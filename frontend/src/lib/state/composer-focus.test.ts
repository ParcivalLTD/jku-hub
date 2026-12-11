import { describe, expect, it } from 'vitest';
import { composerFocus } from './composer-focus.svelte';

describe('composerFocus', () => {
  it('the thread page takes the ask from home once', () => {
    composerFocus.askedFromHome();
    expect(composerFocus.takeAskedFromHome()).toBe(true);
    expect(composerFocus.takeAskedFromHome()).toBe(false);
  });

  it('an ask that led nowhere is forgotten', () => {
    composerFocus.askedFromHome();
    composerFocus.forgetAskedFromHome();
    expect(composerFocus.takeAskedFromHome()).toBe(false);
  });

  it('wants the focus until a composer took it', () => {
    composerFocus.request();
    expect(composerFocus.wanted).toBe(true);
    composerFocus.done();
    expect(composerFocus.wanted).toBe(false);
  });
});

import { describe, expect, it } from 'vitest';
import { compareTerms, isTerm, termName } from './terms';

describe('compareTerms', () => {
  it('puts the newest term first, the winter term after the summer term of its year', () => {
    const terms = ['2029W', '2030S', '2031S', '2030W', '2029S'];
    expect(terms.sort(compareTerms)).toEqual(['2031S', '2030W', '2030S', '2029W', '2029S']);
  });

  it('puts unknown formats after all terms and a missing term last', () => {
    const terms = [null, 'Sommer', '2001W', 'Anerkannt'];
    expect(terms.sort(compareTerms)).toEqual(['2001W', 'Anerkannt', 'Sommer', null]);
  });

  it('is zero for equal terms', () => {
    expect(compareTerms('2030W', '2030W')).toBe(0);
    expect(compareTerms(null, null)).toBe(0);
  });
});

describe('isTerm', () => {
  it('accepts only the way JKU writes terms', () => {
    expect(['2030W', '2030S'].every(isTerm)).toBe(true);
    expect(['2030w', '2030', '30W', ' 2030W', '', null].some(isTerm)).toBe(false);
  });
});

describe('termName', () => {
  it('names winter and summer terms', () => {
    expect(termName('2030W')).toBe('Winter term 2030/31');
    expect(termName('2030S')).toBe('Summer term 2030');
  });

  it('writes the turn of a century with two digits', () => {
    expect(termName('2099W')).toBe('Winter term 2099/00');
    expect(termName('2108W')).toBe('Winter term 2108/09');
  });

  it.each([null, '', '2030', '2030X', 'x2030W'])('is empty for %j', (term) => {
    expect(termName(term)).toBe('');
  });
});

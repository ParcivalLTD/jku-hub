// Where the focus goes when a page changes under the user's hands: into the chat composer.

/** The wanted focus on the composer; the composer that is on screen takes it. */
class ComposerFocus {
  wanted = $state(false);
  /** Set by the home page when it asks; the thread page it leads to takes it. */
  #asked = false;

  /** The next composer to be on screen, or the one that is, takes the focus. */
  request(): void {
    this.wanted = true;
  }

  /** A composer took the focus. */
  done(): void {
    this.wanted = false;
  }

  /** The home page asks: the thread page that follows focuses its composer. */
  askedFromHome(): void {
    this.#asked = true;
  }

  /** Whether the page opened because of an ask on the home page; asks once. */
  takeAskedFromHome(): boolean {
    const asked = this.#asked;
    this.#asked = false;
    return asked;
  }

  /** The ask did not lead anywhere. */
  forgetAskedFromHome(): void {
    this.#asked = false;
  }
}

export const composerFocus = new ComposerFocus();

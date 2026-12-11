declare global {
  namespace App {
    interface PageData {
      /**
       * The page fills the height below the banners and scrolls inside itself, e.g. a chat with
       * its composer at the bottom. Return `{ fullHeight: true }` from the page's `load`.
       */
      fullHeight?: boolean;
    }
  }
}

export {};

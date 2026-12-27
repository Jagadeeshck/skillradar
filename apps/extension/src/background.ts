import { createBackground, type ChromeLike } from "./background-core";
import type { PopupMessage } from "./messages";

declare const __API_URL__: string;

if (typeof chrome !== "undefined" && chrome.runtime?.onMessage) {
  const background = createBackground({
    chrome: chrome as unknown as ChromeLike,
    fetch: (input, init) => fetch(input, init),
    apiBase: __API_URL__,
  });
  void background.init();
  chrome.runtime.onInstalled.addListener(() => void background.init());
  chrome.runtime.onMessage.addListener((message: PopupMessage, sender, sendResponse) => {
    void background.handle(message, sender).then(sendResponse);
    return true;
  });
}

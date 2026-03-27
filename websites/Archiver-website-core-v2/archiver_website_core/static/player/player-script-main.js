import { qsParam, delay } from "./player-script-utils.js";
import initPlayer from "./player-script-player.js";
import initChat from "./player-script-chat.js";
import initSuggest from "./player-script-suggest.js";

(async function bootstrap() {
  const lookup = qsParam("id");
  const mediaType = qsParam("type");
  const apiBase = (window.config && window.config.api_base_url) || "/api";
  let item = {};
  try {
    const response = await fetch(`${apiBase}/item/${encodeURIComponent(lookup)}`);
    if (response.ok) {
      item = await response.json();
    }
  } catch (err) {
    console.warn("Failed to fetch item data:", err);
  }

  initPlayer({
    apiBase,
    mediaType: item.type || mediaType,
    mediaId: item.media_key || lookup,
    playbackUrl: item.playback_url,
    downloadUrl: item.download_url,
  });

  // Show chat column and init chat replay if this item has chat.
  // initChat does its own probe and gracefully no-ops if the DB is empty.
  if (item.has_chat) {
    const chatCol = document.getElementById("chat-col");
    if (chatCol) chatCol.classList.remove("chat-hidden");
    initChat({ apiBase, mediaId: item.media_key || lookup });
  }

  await initSuggest({ apiBase, mediaId: item.media_key || lookup, mediaType: item.type || mediaType, item });
})();

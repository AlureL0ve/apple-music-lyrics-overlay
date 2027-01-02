// Writes Apple Music's own lyrics, as Ampify reads them, to a JSON file.
// Does not open the lyrics pane and does not press the lyrics button.

function snapshot() {
  const state = Ampify.player.state() || {};
  const track = state.track || null;
  let lyrics = null;
  try {
    lyrics = Ampify.player.lyrics();
  } catch (err) {
    Ampify.log("lyrics read failed: " + err);
  }
  const payload = {
    source: "ampify",
    updated: Date.now(),
    title: track ? track.title || "" : "",
    artist: track ? track.artist || "" : "",
    album: track ? track.album || "" : "",
    durationMs: track ? track.durationMs || 0 : 0,
    catalogId: track ? track.catalogId || "" : "",
    playing: !!state.playing,
    lyrics: lyrics
  };
  const ok = Ampify.fs.writeText("lyrics.json", JSON.stringify(payload));
  if (!ok) Ampify.log("could not write lyrics.json");
}

let lastKey = "";
function tick() {
  try {
    const state = Ampify.player.state() || {};
    const track = state.track || {};
    const lyrics = Ampify.player.lyrics();
    const key = [track.title || "", track.artist || "", lyrics ? (lyrics.lines || []).length : -1, lyrics ? lyrics.synced : ""].join("|");
    if (key !== lastKey) {
      lastKey = key;
      snapshot();
    } else {
      snapshot();
    }
  } catch (err) {
    Ampify.log("tick failed: " + err);
  }
}

Ampify.player.on("trackchange", tick);
Ampify.player.on("lyricschange", tick);
tick();
setInterval(tick, 1500);
Ampify.log("lyrics bridge started");


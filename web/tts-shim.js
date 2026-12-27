/* Android WebView has no speechSynthesis. This shim maps the Web Speech API
   onto the native TextToSpeech engine exposed by MainActivity as AndroidBridge.
   With the voice pack (tools/build_voice_pack.py; web/build.py puts its index in __VOICE_PACK__), a line whose every
   sentence is recorded plays the recordings back to back. Any other line, and whatever is left of a line when a
   recording won't play, goes to the engine, so nothing is ever silent. */
(function () {
  var B = window.AndroidBridge;
  if (!B) return;
  var pending = {}, n = 0, voices = [], playing = null;
  var PACK = window.__VOICE_PACK__ || {}, clips = PACK.clips || {};
  // the same rule as sentences() in tools/voice_lines.py
  function split(t) {
    return String(t).replace(/\s+/g, " ").trim().replace(/([.!?]) /g, "$1\n").split("\n").filter(function (s) { return /\w/.test(s); });
  }
  function has(s) { return Object.prototype.hasOwnProperty.call(clips, s); }
  // A line's recordings, or null if any is missing. A list with no recording of its own ("cloud, star, moon.") is put
  // together from its pieces ("cloud," "star," "moon."), as pieces() in tools/voice_lines.py does.
  function parts(t) {
    var out = [];
    split(t).forEach(function (s) { out = out.concat(has(s) ? [s] : s.replace(/, /g, ",\n").split("\n")); });
    return out.length && out.every(has) ? out : null;
  }
  function engine(id, u, text) {
    B.speak(text, id, Number(u.rate) || 1, Number(u.pitch) || 1, u.voice && u.voice.name !== PACK.voice ? u.voice.name : "");
  }
  function hush() { if (playing) { playing.pause(); playing = null; } }
  function playClips(id, u, list) {
    var sounds = list.map(function (s) { var a = new Audio("voice/" + clips[s]); a.preload = "auto"; a.playbackRate = Number(u.rate) || 1; return a; });
    (function next(i) {
      if (!pending[id]) return;  // stopped, or replaced by a newer line
      if (i === sounds.length) { playing = null; window.__ttsEvent(id, "end"); return; }
      var a = playing = sounds[i], over = false;
      function once(f) { return function () { if (over) return; over = true; if (pending[id]) f(); }; }
      var failed = once(function () { playing = null; engine(id, u, list.slice(i).join(" ")); });
      a.onended = once(function () { next(i + 1); });
      a.onerror = failed;
      a.play().then(function () { if (i === 0) window.__ttsEvent(id, "start"); }, failed);
    })(0);
  }
  function loadVoices() {
    try {
      voices = JSON.parse(B.voices()).map(function (v, i) {
        var region = (v.lang.split("-")[1] || "").toUpperCase();
        return { name: v.name, lang: v.lang, voiceURI: v.name, localService: !v.network, default: false, builtin: !!v.builtin,
                 label: v.label || "Voice " + (i + 1) + (region ? " (" + region + ")" : "") + (v.network ? " · needs internet" : "") };
      });
    } catch (e) { voices = []; }
    // the recordings are a voice too, so a grown-up can pick another one (an app with Rootha's voice built in lists it itself)
    if (PACK.voice && !voices.some(function (v) { return v.builtin; }))
      voices.unshift({ name: PACK.voice, lang: "en-GB", voiceURI: PACK.voice, localService: true, default: true, builtin: true, label: "Rootha's voice" });
  }
  window.__ttsEvent = function (id, ev) {
    var u = pending[id]; if (!u) return;
    if (ev === "start") { if (u.onstart) u.onstart({}); return; }
    delete pending[id];
    if (ev === "stop") return;
    var f = ev === "error" ? (u.onerror || u.onend) : u.onend;
    if (f) f({});
  };
  window.__ttsReady = function () { loadVoices(); if (synth.onvoiceschanged) synth.onvoiceschanged(); };
  function Utterance(text) { this.text = text || ""; this.rate = 1; this.pitch = 1; this.volume = 1; this.voice = null; this.lang = "en-US";
    this.onstart = null; this.onend = null; this.onerror = null; }
  var synth = {
    speaking: false, pending: false, paused: false, onvoiceschanged: null,
    speak: function (u) { var id = "u" + (++n), found = !u.voice || u.voice.builtin ? parts(u.text) : null; pending[id] = u;
      if (found) playClips(id, u, found);
      else engine(id, u, String(u.text)); },
    cancel: function () { pending = {}; hush(); B.stop(); },
    getVoices: function () { if (!voices.length && B.ready()) loadVoices(); return voices; },
    pause: function () {}, resume: function () {}
  };
  try { Object.defineProperty(window, "speechSynthesis", { value: synth, configurable: true }); } catch (e) { window.speechSynthesis = synth; }
  window.SpeechSynthesisUtterance = Utterance;
})();

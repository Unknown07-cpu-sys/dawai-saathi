/* The voice phone (hackathon build). Plain JavaScript, no libraries, no API key.

   Listening : the browser's SpeechRecognition (Chrome / Edge), language hi-IN
   Speaking  : the browser's speechSynthesis, language hi-IN
   Thinking  : our own server (POST /api/voice/{id}/pickup, /reply, /no-answer)

   If the browser cannot listen or speak, the example-answer buttons and the text box still work.
   Typed answers are labelled "typed" in the records, so they are never confused with spoken ones. */
(function () {
  "use strict";

  var $ = function (id) { return document.getElementById(id); };
  var SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  var canSpeak = "speechSynthesis" in window && "SpeechSynthesisUtterance" in window;

  var current = null;          // the reminder (occurrence) id of the call in progress
  var listening = false;
  var recognition = null;
  var busy = false;            // true while waiting for the server, so a double tap is ignored
  var lastSaid = "";           // the last sentence the phone spoke, for the "Hear again" button

  // ---------------------------------------------------------------- small helpers
  function addBubble(who, text, meta) {
    var box = document.createElement("div");
    box.className = "bubble " + who;
    var p = document.createElement("p");
    p.textContent = text;            // textContent: never HTML, whatever was heard
    box.appendChild(p);
    if (meta) {
      var small = document.createElement("small");
      small.textContent = meta;
      box.appendChild(small);
    }
    $("chat").appendChild(box);
    $("chat").scrollTop = $("chat").scrollHeight;
  }

  function setMicStatus(text) { $("mic-status").textContent = text || ""; }

  // The page carries a secret CSRF token (see app/security.py). Every request that can change something sends it back.
  function csrfToken() {
    var meta = document.querySelector('meta[name="csrf-token"]');
    return meta ? meta.getAttribute("content") : "";
  }

  function api(method, url, body) {
    var options = { method: method, headers: { "X-CSRF-Token": csrfToken() }, credentials: "same-origin" };
    if (body !== undefined) {
      options.headers["Content-Type"] = "application/json";
      options.body = JSON.stringify(body);
    }
    return fetch(url, options).then(function (response) {
      if (response.status === 401) {          // the login ended: go to the sign-in page
        window.location.href = "/login";
        throw new Error("Please sign in again.");
      }
      return response.json().then(function (data) {
        if (!response.ok) {
          var detail = data && data.detail;
          var message = (detail && detail.message) || (typeof detail === "string" ? detail : "Something went wrong.");
          throw new Error(message);
        }
        return data;
      });
    });
  }

  // ---------------------------------------------------------------- speaking
  function hindiVoice() {
    var voices = window.speechSynthesis.getVoices();
    for (var i = 0; i < voices.length; i++) {
      if ((voices[i].lang || "").toLowerCase().replace("_", "-").indexOf("hi") === 0) return voices[i];
    }
    return null;
  }

  function speak(text, then) {
    lastSaid = text;
    if (!canSpeak) { if (then) then(); return; }
    var done = false;
    function finish() { if (!done) { done = true; if (then) then(); } }
    try {
      window.speechSynthesis.cancel();
      var utterance = new SpeechSynthesisUtterance(text);
      utterance.lang = "hi-IN";
      var voice = hindiVoice();
      if (voice) utterance.voice = voice;
      utterance.rate = 0.9;          // a little slower for an elder
      utterance.onend = finish;
      utterance.onerror = finish;
      window.speechSynthesis.speak(utterance);
      // Some browsers never fire onend: do not wait forever.
      setTimeout(finish, Math.max(4000, text.length * 160));
    } catch (e) { finish(); }
  }

  // ---------------------------------------------------------------- listening
  function setListening(on) {
    listening = on;
    $("mic-btn").classList.toggle("on", on);
    $("mic-label").textContent = on ? "Listening... speak now" : "Tap and speak";
  }

  function stopListening() {
    if (recognition) { try { recognition.abort(); } catch (e) { /* already stopped */ } }
    setListening(false);
  }

  function startListening() {
    if (!SpeechRecognition || !current || listening || busy) return;
    stopSpeaking();
    recognition = new SpeechRecognition();
    recognition.lang = "hi-IN";
    recognition.interimResults = false;
    recognition.maxAlternatives = 1;
    var gotResult = false;
    recognition.onresult = function (event) {
      gotResult = true;
      var heard = event.results[0][0].transcript;
      sendReply(heard, "voice");
    };
    recognition.onerror = function (event) {
      if (event.error === "no-speech") setMicStatus("Nothing was heard. Tap the microphone and try again. (Nothing was saved.)");
      else if (event.error === "not-allowed" || event.error === "service-not-allowed")
        setMicStatus("The microphone is blocked. Allow it in the address bar, or use the example buttons.");
      else if (event.error === "network")
        setMicStatus("Speech recognition needs an internet connection in this browser. Use the example buttons.");
      else if (event.error !== "aborted") setMicStatus("Could not listen (" + event.error + "). Use the example buttons.");
    };
    recognition.onend = function () {
      setListening(false);
      if (!gotResult && !$("mic-status").textContent) setMicStatus("Nothing was heard. Tap the microphone to try again.");
    };
    try {
      setMicStatus("");
      recognition.start();
      setListening(true);
    } catch (e) {
      setListening(false);
      setMicStatus("Could not start the microphone. Use the example buttons.");
    }
  }

  function stopSpeaking() { if (canSpeak) { try { window.speechSynthesis.cancel(); } catch (e) { /* ignore */ } } }

  // ---------------------------------------------------------------- the conversation
  function sendReply(text, source) {
    if (!current || busy) return;
    text = (text || "").trim();
    if (!text) return;
    busy = true;
    stopListening();
    addBubble("elder", text, source === "voice" ? "heard by voice" : "typed (simulated)");
    api("POST", "/api/voice/" + current + "/reply", { text: text, source: source })
      .then(function (turn) {
        var meta = turn.saved
          ? "Saved: " + (turn.report_type || "").replace(/_/g, " ").toLowerCase() + " (rule " + turn.rule_id + ")"
          : "Nothing saved (rule " + turn.rule_id + ")";
        if (turn.notification_created) meta += " | note added to the caregiver dashboard (nobody has been contacted)";
        addBubble("app", turn.reply, meta);
        busy = false;
        refresh();
        speak(turn.reply, function () { if (turn.keep_listening) startListening(); });
      })
      .catch(function (error) {
        busy = false;
        addBubble("system", error.message);
      });
  }

  function refresh() {
    if (!current) return;
    api("GET", "/api/voice/" + current + "/state").then(function (state) {
      $("records").hidden = false;
      $("rec-status").textContent = "Status: " + state.status_label;
      $("rec-attempts").textContent = state.attempts.length
        ? "Call attempts: " + state.attempts.map(function (a) { return "#" + a.attempt_no + " " + a.outcome; }).join(", ")
        : "No call attempts yet.";
      var list = $("rec-list");
      list.innerHTML = "";
      state.reports.forEach(function (r) {
        var li = document.createElement("li");
        li.textContent = r.time + "  " + r.report_type.replace(/_/g, " ").toLowerCase() +
          '  - heard (' + (r.source === "simulator_voice" ? "voice" : "typed") + '): "' + r.heard_text + '"';
        list.appendChild(li);
      });
      updateCallCard(state);
    }).catch(function () { /* the next action refreshes again */ });
  }

  function updateCallCard(state) {
    var card = document.querySelector('.call[data-id="' + current + '"] .call-status');
    if (card) {
      card.textContent = state.status_label + (state.attempts.length ? " | " + state.attempts.length + " attempt(s)" : "");
      card.setAttribute("data-status", state.status);
    }
  }

  function openCall(id, reopen) {
    current = id;
    $("chat").innerHTML = "";
    setMicStatus("");
    $("phone-idle").hidden = true;
    $("phone-call").hidden = false;
    $("in-call").hidden = true;
    $("ringing").hidden = false;
    $("phone-title").textContent = "Phone: incoming call";
    document.querySelectorAll(".call").forEach(function (el) {
      el.classList.toggle("selected", el.getAttribute("data-id") === String(id));
    });
    if (reopen) { answer(); } else { refresh(); }
    $("phone").scrollIntoView({ behavior: "smooth", block: "start" });
  }

  function answer() {
    if (!current || busy) return;
    busy = true;
    api("POST", "/api/voice/" + current + "/pickup")
      .then(function (data) {
        busy = false;
        $("ringing").hidden = true;
        $("in-call").hidden = false;
        $("phone-title").textContent = "Phone: on a call";
        addBubble("app", data.greeting, "reminder text written from the caregiver's schedule");
        refresh();
        speak(data.greeting, function () { startListening(); });
      })
      .catch(function (error) {
        busy = false;
        $("ringing").hidden = true;
        $("in-call").hidden = false;
        addBubble("system", error.message);
      });
  }

  function missCall() {
    if (!current || busy) return;
    busy = true;
    api("POST", "/api/voice/" + current + "/no-answer")
      .then(function (data) {
        busy = false;
        var text = "Call not answered (attempt " + data.attempt_no + "). Nothing is reported as taken or not taken.";
        if (data.caregiver_note_created) text += " After two missed calls a note was added to the caregiver dashboard (nobody has been contacted).";
        else text += " The app may ring once more.";
        $("ringing").hidden = true;
        $("in-call").hidden = false;
        addBubble("system", text);
        refresh();
      })
      .catch(function (error) {
        busy = false;
        $("ringing").hidden = true;
        $("in-call").hidden = false;
        addBubble("system", error.message);
      });
  }

  function hangUp() {
    stopListening();
    stopSpeaking();
    current = null;
    $("phone-call").hidden = true;
    $("phone-idle").hidden = false;
    $("phone-title").textContent = "Phone";
    document.querySelectorAll(".call").forEach(function (el) { el.classList.remove("selected"); });
  }

  // ---------------------------------------------------------------- automatic incoming calls
  var ringingId = null;        // the reminder that is ringing now (null when none)
  var dismissedId = null;      // the elder pressed "Not now" for this one; do not show it again while it rings
  var audioContext = null;
  var ringTimer = null;
  var baseTitle = document.title;

  function unlockAudio() {
    try {
      var AudioContext = window.AudioContext || window.webkitAudioContext;
      if (AudioContext && !audioContext) audioContext = new AudioContext();
      if (audioContext && audioContext.state === "suspended") audioContext.resume();
      if (audioContext) $("incoming-hint").hidden = true;
    } catch (e) { /* no ring sound; the banner still shows */ }
  }

  function beep() {
    if (!audioContext || audioContext.state !== "running") return;
    var oscillator = audioContext.createOscillator();
    var gain = audioContext.createGain();
    oscillator.type = "sine";
    oscillator.frequency.value = 660;
    gain.gain.value = 0.15;
    oscillator.connect(gain);
    gain.connect(audioContext.destination);
    oscillator.start();
    oscillator.stop(audioContext.currentTime + 0.35);
  }

  function showRinging(call) {
    ringingId = call.id;
    $("incoming-text").textContent = "\uD83D\uDCDE Incoming call: " + call.when + " " + call.medicine +
      " (" + call.elder + ") | rings for " + call.seconds_left + " s more";
    $("incoming").hidden = false;
    document.title = "\uD83D\uDCDE Incoming call - " + baseTitle;
    if (!ringTimer) { beep(); ringTimer = window.setInterval(beep, 2000); }
  }

  function hideRinging() {
    ringingId = null;
    $("incoming").hidden = true;
    document.title = baseTitle;
    if (ringTimer) { window.clearInterval(ringTimer); ringTimer = null; }
  }

  function pollRinging() {
    if (current) { hideRinging(); return; }  // already on a call
    api("GET", "/api/voice/ringing").then(function (data) {
      var first = data.ringing.filter(function (c) { return c.id !== dismissedId; })[0];
      if (first) showRinging(first); else hideRinging();
      if (!data.ringing.some(function (c) { return c.id === dismissedId; })) dismissedId = null;
    }).catch(function () { /* the next poll tries again */ });
  }

  function initIncoming() {
    document.addEventListener("click", unlockAudio);
    document.addEventListener("keydown", unlockAudio);
    $("incoming-answer").addEventListener("click", function () {
      var id = ringingId;
      hideRinging();
      if (id !== null) { openCall(id, true); }
    });
    $("incoming-dismiss").addEventListener("click", function () { dismissedId = ringingId; hideRinging(); });
    pollRinging();
    window.setInterval(pollRinging, 3000);
  }

  // ---------------------------------------------------------------- wiring
  function init() {
    var note = $("browser-note");
    var problems = [];
    if (!SpeechRecognition) problems.push("This browser cannot listen (use Chrome or Edge on localhost or HTTPS to speak). The example buttons and text box work everywhere.");
    if (!canSpeak) problems.push("This browser cannot speak aloud; replies are shown as text.");
    if (problems.length) { note.textContent = problems.join(" "); note.hidden = false; }
    if (!SpeechRecognition) $("mic-btn").hidden = true;
    // Many browsers load their voices a moment after the page opens: check again before warning about Hindi.
    function checkHindiVoice() {
      if (!canSpeak || hindiVoice()) { if (canSpeak) { note.hidden = problems.length === 0; } return; }
      var hint = "No Hindi voice was found in this browser, so the reply may be read in another accent. " +
                 "The Hindi text is always shown. For a spoken Hindi voice use Chrome or Edge with a Hindi voice installed.";
      note.textContent = problems.concat([hint]).join(" ");
      note.hidden = false;
    }
    if (canSpeak) {
      window.speechSynthesis.onvoiceschanged = function () {
        if (hindiVoice()) { note.textContent = problems.join(" "); note.hidden = problems.length === 0; }
      };
      window.setTimeout(checkHindiVoice, 2500);
    }

    document.querySelectorAll(".pickup-btn").forEach(function (button) {
      button.addEventListener("click", function () {
        openCall(parseInt(button.getAttribute("data-id"), 10), button.getAttribute("data-reopen") === "1");
      });
    });
    $("answer-btn").addEventListener("click", answer);
    $("miss-btn").addEventListener("click", missCall);
    $("hangup-btn").addEventListener("click", hangUp);
    $("again-btn").addEventListener("click", function () {
      if (!lastSaid) return;
      stopListening();
      speak(lastSaid, function () {});
    });
    if (!canSpeak) $("again-btn").hidden = true;
    $("mic-btn").addEventListener("click", function () {
      if (listening) stopListening(); else startListening();
    });
    document.querySelectorAll(".chip").forEach(function (chip) {
      chip.addEventListener("click", function () { sendReply(chip.getAttribute("data-say"), "text"); });
    });
    $("say-form").addEventListener("submit", function (event) {
      event.preventDefault();
      var input = $("say-input");
      var text = input.value;
      input.value = "";
      sendReply(text, "text");
    });
    var seed = $("seed-btn");
    if (seed) seed.addEventListener("click", function () {
      api("POST", "/api/demo/seed").then(function () { window.location.reload(); })
        .catch(function (error) { alert(error.message); });
    });
  }

  init();
  initIncoming();
})();

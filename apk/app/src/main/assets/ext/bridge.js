/* Per-session native bridge.
 *
 * Runs at document_start in the top frame of every lane document. GeckoView
 * routes this port to the MessageDelegate of the GeckoSession that owns the
 * page, which is what lets the app script six isolated lanes at once. The
 * background page is global, so its own port can only ever see the active
 * tab; this port is the one that knows which lane a command belongs to.
 */
(function () {
  "use strict";

  try {
    if (window.top !== window) {
      return;
    }
  } catch (error) {
    return;
  }

  var port = null;
  var retry = null;

  function reply(id, value) {
    if (!port) {
      return;
    }
    try {
      port.postMessage({ id: id, ok: true, value: value === undefined ? null : value });
    } catch (error) {
      // Java times out and retries; nothing else to do.
    }
  }

  function fail(id, error) {
    if (!port) {
      return;
    }
    try {
      port.postMessage({
        id: id,
        ok: false,
        error: String(error && error.message ? error.message : error)
      });
    } catch (ignored) {
    }
  }

  function readCookies() {
    var out = [];
    var raw = String(document.cookie || "");
    var parts = raw ? raw.split(";") : [];
    for (var i = 0; i < parts.length; i++) {
      var part = parts[i];
      var eq = part.indexOf("=");
      if (eq < 1) {
        continue;
      }
      out.push({
        name: part.slice(0, eq).trim(),
        value: part.slice(eq + 1).trim()
      });
    }
    return out;
  }

  function handle(message) {
    var id = message && message.id;
    var op = message && message.op;
    if (op === "cookies") {
      reply(id, readCookies());
      return;
    }
    if (op === "exec") {
      /* The background runs the script in the tab that sent this message, so
       * sender.tab always points at this exact lane even when other lanes are
       * loading or active. */
      browser.runtime.sendMessage({ op: "lane_exec", code: message.code })
        .then(function (value) {
          reply(id, value === undefined ? null : value);
        })
        .catch(function (error) {
          fail(id, error);
        });
      return;
    }
    fail(id, "unknown op: " + op);
  }

  function connect() {
    retry = null;
    var candidate = null;
    try {
      candidate = browser.runtime.connectNative("chand");
    } catch (error) {
      candidate = null;
    }
    if (!candidate) {
      retry = setTimeout(connect, 500);
      return;
    }
    port = candidate;
    port.onMessage.addListener(handle);
    port.onDisconnect.addListener(function () {
      if (port === candidate) {
        port = null;
      }
      if (!retry) {
        retry = setTimeout(connect, 600);
      }
    });
  }

  connect();
})();

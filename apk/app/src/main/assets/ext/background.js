/* Bridge between the embedded GeckoView app and the page DOM.
 * The app posts {id, op, code}; we reply {id, ok, value} or {id, ok:false, error}.
 */

let port = null;
let connectTimer = null;

function connect() {
  if (connectTimer) {
    clearTimeout(connectTimer);
    connectTimer = null;
  }
  let candidate = null;
  try {
    candidate = browser.runtime.connectNative("chand");
  } catch (error) {
    candidate = null;
  }
  if (!candidate) {
    connectTimer = setTimeout(connect, 600);
    return;
  }
  port = candidate;
  port.onMessage.addListener(handleCommand);
  port.onDisconnect.addListener(() => {
    if (port === candidate) {
      port = null;
    }
    connectTimer = setTimeout(connect, 600);
  });
}

function reply(id, value) {
  if (!port) {
    return;
  }
  try {
    port.postMessage({ id: id, ok: true, value: value === undefined ? null : value });
  } catch (error) {
    // The Java side will time out and retry.
  }
}

function fail(id, error) {
  if (!port) {
    return;
  }
  try {
    port.postMessage({ id: id, ok: false, error: String(error && error.message ? error.message : error) });
  } catch (ignored) {
  }
}

async function activeTab() {
  try {
    const tabs = await browser.tabs.query({});
    if (tabs && tabs.length) {
      const active = tabs.find((tab) => tab.active);
      return active || tabs[tabs.length - 1];
    }
  } catch (error) {
    // Fall through to the implicit active tab.
  }
  return null;
}

/* Inject code into the page. GeckoView does not always expose every session
 * through tabs.query, so fall back to the implicit active tab when needed. */
async function runCode(code) {
  const tab = await activeTab();
  const options = { code: code, runAt: "document_start" };
  if (tab && typeof tab.id === "number") {
    try {
      return await browser.tabs.executeScript(tab.id, options);
    } catch (error) {
      // Retry without an explicit tab id below.
    }
  }
  return browser.tabs.executeScript(options);
}

async function handleCommand(message) {
  const id = message && message.id;
  const op = message && message.op;
  try {
    if (op === "exec") {
      if (!message.code) {
        throw new Error("empty script");
      }
      const results = await runCode(message.code);
      reply(id, Array.isArray(results) && results.length ? results[0] : null);
      return;
    }
    if (op === "cookies") {
      const cookies = await browser.cookies.getAll({});
      reply(id, (cookies || []).map((cookie) => ({
        name: cookie.name,
        value: cookie.value,
        domain: cookie.domain,
        path: cookie.path,
        secure: cookie.secure,
        httpOnly: cookie.httpOnly,
        session: cookie.session,
        expirationDate: cookie.expirationDate
      })));
      return;
    }
    if (op === "diag") {
      let tabs = [];
      try {
        tabs = await browser.tabs.query({});
      } catch (error) {
        tabs = [];
      }
      reply(id, {
        tabs: tabs.length,
        ids: tabs.map((tab) => tab.id),
        active: tabs.filter((tab) => tab.active).length,
        urls: tabs.map((tab) => tab.url || "")
      });
      return;
    }
    throw new Error("unknown op: " + op);
  } catch (error) {
    fail(id, error);
  }
}

/* Run lane scripts in the tab that asked for them. The per-session bridge
 * content script sends {op:"lane_exec", code}; sender.tab is exactly that
 * lane's tab, so concurrent lanes never execute in each other's pages. */
browser.runtime.onMessage.addListener(function (message, sender) {
  if (!message || message.op !== "lane_exec" || !message.code) {
    return undefined;
  }
  const tabId = sender && sender.tab ? sender.tab.id : null;
  if (typeof tabId !== "number") {
    /* Without the sender's tab there is no safe way to know which lane this
     * belongs to; failing beats filling the wrong account. */
    return Promise.reject(new Error("lane tab unknown"));
  }
  return Promise.resolve(browser.tabs.executeScript(tabId, { code: message.code }))
    .then(function (results) {
      return Array.isArray(results) && results.length ? results[0] : null;
    });
});

/* Drop images, fonts and media: the registration form is text + CSS and this
 * is the biggest page-load win on a phone connection. */
try {
  browser.webRequest.onBeforeRequest.addListener(
    function () {
      return { cancel: true };
    },
    { urls: ["<all_urls>"], types: ["image", "font", "media"] },
    ["blocking"]
  );
} catch (error) {
  // Without blocking support the tool still works, just slower.
}

connect();

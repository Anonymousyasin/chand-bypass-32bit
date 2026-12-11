package com.chand.bypass32;

import android.app.Activity;
import android.content.Context;
import android.os.Handler;
import android.os.Looper;

import org.json.JSONArray;
import org.json.JSONObject;
import org.mozilla.geckoview.GeckoRuntime;
import org.mozilla.geckoview.GeckoRuntimeSettings;
import org.mozilla.geckoview.GeckoSession;
import org.mozilla.geckoview.GeckoSessionSettings;
import org.mozilla.geckoview.GeckoView;
import org.mozilla.geckoview.StorageController;
import org.mozilla.geckoview.WebExtension;

import java.util.Collection;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;

/**
 * Turns GeckoView plus the bundled WebExtension into a small, WebDriver-shaped
 * command pipe. The Python tool only ever sees JSON in and JSON out.
 */
public final class ChandBrowser {

    private static final String EXT_URI = "resource://android/assets/ext/";
    private static final String EXT_ID = "chand@yasin.local";
    private static final String NATIVE_APP = "chand";

    private static final Handler MAIN = new Handler(Looper.getMainLooper());
    private static final AtomicInteger SEQ = new AtomicInteger(1);
    private static final Map<Integer, Pending> PENDING = new ConcurrentHashMap<>();
    private static final AtomicInteger UA_TURN = new AtomicInteger(0);
    private static final String[] DESKTOP_UAS = {
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:153.0) Gecko/20100101 Firefox/153.0",
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10.15; rv:153.0) Gecko/20100101 Firefox/153.0",
        "Mozilla/5.0 (X11; Linux x86_64; rv:153.0) Gecko/20100101 Firefox/153.0",
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:152.0) Gecko/20100101 Firefox/152.0",
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10.15; rv:152.0) Gecko/20100101 Firefox/152.0"
    };

    private static GeckoRuntime runtime;
    private static GeckoSession session;
    private static GeckoView geckoView;
    private static volatile WebExtension.Port port;
    private static volatile String currentUrl = "about:blank";
    private static volatile boolean installStarted = false;
    private static volatile boolean sessionOpen = false;
    private static volatile boolean crashed = false;
    private static volatile boolean pageStarted = false;
    private static volatile CountDownLatch readyLatch = new CountDownLatch(1);

    private ChandBrowser() {
    }

    private static final class Pending {
        final CountDownLatch latch = new CountDownLatch(1);
        volatile Object response;
        volatile String error;
    }

    public static void attach(Activity activity, GeckoView view) {
        final Context app = activity.getApplicationContext();
        geckoView = view;
        MAIN.post(() -> {
            try {
                if (runtime == null) {
                    GeckoRuntimeSettings settings = new GeckoRuntimeSettings.Builder()
                            .consoleOutput(false)
                            .remoteDebuggingEnabled(false)
                            .aboutConfigEnabled(false)
                            .javaScriptEnabled(true)
                            .webFontsEnabled(false)
                            .build();
                    runtime = GeckoRuntime.create(app, settings);
                }
                ensureSessionOnMain();
                if (view != null && session != null && view.getSession() != session) {
                    view.setSession(session);
                }
                installExtension();
            } catch (Throwable error) {
                AppBridge.log("[!] engine init failed: " + error + "\n");
            }
        });
    }

    private static void ensureSessionOnMain() {
        if (session != null && sessionOpen && !crashed) {
            return;
        }
        try {
            if (session != null) {
                try {
                    session.setActive(false);
                } catch (Throwable ignored) {
                }
                try {
                    session.close();
                } catch (Throwable ignored) {
                }
            }
        } finally {
            session = null;
            sessionOpen = false;
        }

        GeckoSessionSettings settings = new GeckoSessionSettings.Builder()
                .userAgentMode(GeckoSessionSettings.USER_AGENT_MODE_DESKTOP)
                .userAgentOverride(DESKTOP_UAS[Math.abs(UA_TURN.getAndIncrement()) % DESKTOP_UAS.length])
                .viewportMode(GeckoSessionSettings.VIEWPORT_MODE_DESKTOP)
                .suspendMediaWhenInactive(false)
                .build();
        GeckoSession fresh = new GeckoSession(settings);
        fresh.setContentDelegate(new GeckoSession.ContentDelegate() {
            @Override
            public void onCrash(GeckoSession crashedSession) {
                crashed = true;
                sessionOpen = false;
                AppBridge.log("[!] browser content process crashed\n");
            }

            @Override
            public void onKill(GeckoSession killedSession) {
                crashed = true;
                sessionOpen = false;
            }
        });
        fresh.setNavigationDelegate(new GeckoSession.NavigationDelegate() {
            @Override
            public void onLocationChange(
                    GeckoSession changed,
                    String url,
                    List<GeckoSession.PermissionDelegate.ContentPermission> permissions,
                    Boolean hasUserGesture) {
                if (url != null && !url.isEmpty()) {
                    currentUrl = url;
                }
            }
        });
        fresh.setProgressDelegate(new GeckoSession.ProgressDelegate() {
            @Override
            public void onPageStart(GeckoSession progressSession, String url) {
                pageStarted = true;
            }

            @Override
            public void onPageStop(GeckoSession progressSession, boolean success) {
            }
        });
        if (runtime == null) {
            throw new RuntimeException("GeckoRuntime not ready");
        }
        fresh.open(runtime);
        fresh.setActive(true);
        session = fresh;
        sessionOpen = true;
        crashed = false;
        currentUrl = "about:blank";
        if (geckoView != null && geckoView.getSession() != fresh) {
            geckoView.setSession(fresh);
        }
        try {
            runtime.getWebExtensionController().setTabActive(fresh, true);
        } catch (Throwable error) {
            AppBridge.log("[!] tab registration failed: " + error + "\n");
        }
    }

    private static void installExtension() {
        if (runtime == null || installStarted) {
            return;
        }
        installStarted = true;
        runtime.getWebExtensionController()
                .ensureBuiltIn(EXT_URI, EXT_ID)
                .accept(extension -> {
                    if (extension == null) {
                        installStarted = false;
                        AppBridge.log("[!] extension install returned null\n");
                        return;
                    }
                    extension.setMessageDelegate(new WebExtension.MessageDelegate() {
                        @Override
                        public void onConnect(WebExtension.Port connected) {
                            bindPort(connected);
                        }
                    }, NATIVE_APP);
                    AppBridge.state("Embedded engine ready");
                    AppBridge.log("[*] engine ready\n");
                }, error -> {
                    installStarted = false;
                    AppBridge.log("[!] extension install failed: " + error + "\n");
                    MAIN.postDelayed(ChandBrowser::installExtension, 2500);
                });
    }

    private static void bindPort(WebExtension.Port connected) {
        port = connected;
        readyLatch.countDown();
        connected.setDelegate(new WebExtension.PortDelegate() {
            @Override
            public void onPortMessage(Object message, WebExtension.Port source) {
                if (!(message instanceof JSONObject)) {
                    return;
                }
                JSONObject payload = (JSONObject) message;
                int id = payload.optInt("id", -1);
                Pending pending = PENDING.remove(id);
                if (pending == null) {
                    return;
                }
                pending.response = payload.opt("value");
                if (!payload.optBoolean("ok", true)) {
                    pending.error = payload.optString("error", "engine command failed");
                }
                pending.latch.countDown();
            }

            @Override
            public void onDisconnect(WebExtension.Port source) {
                if (port != source) {
                    return;
                }
                port = null;
                readyLatch = new CountDownLatch(1);
                PENDING.forEach((id, pending) -> {
                    pending.error = "extension bridge disconnected";
                    pending.latch.countDown();
                });
                PENDING.clear();
                AppBridge.log("[!] extension bridge disconnected\n");
            }
        });
        AppBridge.log("[*] extension bridge connected\n");
    }

    public static boolean awaitReady(long timeoutMs) {
        try {
            CountDownLatch latch = readyLatch;
            return latch.await(timeoutMs, TimeUnit.MILLISECONDS) && port != null;
        } catch (InterruptedException error) {
            Thread.currentThread().interrupt();
            return false;
        }
    }

    public static boolean alive() {
        return runtime != null && session != null && sessionOpen && !crashed && port != null;
    }

    public static void navigate(String url) {
        if (url == null || url.isEmpty()) {
            return;
        }
        MAIN.post(() -> {
            try {
                ensureSessionOnMain();
                if (session != null) {
                    session.setActive(true);
                    pageStarted = false;
                    currentUrl = url;
                    session.loadUri(url);
                    retryLoad(0);
                }
            } catch (Throwable error) {
                AppBridge.log("[!] navigate failed: " + error + "\n");
            }
        });
    }

    private static void retryLoad(int tries) {
        if (tries >= 6) {
            return;
        }
        MAIN.postDelayed(() -> {
            if (pageStarted || session == null) {
                return;
            }
            try {
                session.setActive(true);
                session.loadUri(currentUrl);
                AppBridge.log("[!] load did not start, retrying (" + (tries + 1) + ")\n");
            } catch (Throwable ignored) {
            }
            retryLoad(tries + 1);
        }, 3500);
    }

    /** Re-assert the session while the app is backgrounded so loads keep running. */
    public static void keepActive() {
        MAIN.post(() -> {
            try {
                if (session != null && sessionOpen && !crashed) {
                    session.setActive(true);
                    if (geckoView != null && geckoView.getSession() != session) {
                        geckoView.setSession(session);
                    }
                }
            } catch (Throwable ignored) {
            }
        });
    }

    public static String url() {
        return currentUrl;
    }

    public static void clearCookies() {
        clearCookiesBlocking();
    }

    /** Make sure a live session exists, then wipe cookies before the next account. */
    public static void reset() {
        final CountDownLatch done = new CountDownLatch(1);
        MAIN.post(() -> {
            try {
                ensureSessionOnMain();
                if (session != null) {
                    session.setActive(true);
                    session.getSettings().setUserAgentOverride(
                            DESKTOP_UAS[Math.abs(UA_TURN.getAndIncrement()) % DESKTOP_UAS.length]);
                }
            } catch (Throwable error) {
                AppBridge.log("[!] reset failed: " + error + "\n");
            }
            clearCookiesOnMain(done);
        });
        try {
            done.await(6, TimeUnit.SECONDS);
        } catch (InterruptedException error) {
            Thread.currentThread().interrupt();
        }
    }

    public static String cookies() {
        Object value = command(null, "cookies", 30000);
        if (value == null || value == JSONObject.NULL) {
            return "[]";
        }
        if (value instanceof JSONArray) {
            return value.toString();
        }
        if (value instanceof Collection) {
            return new JSONArray((Collection<?>) value).toString();
        }
        String text = String.valueOf(value).trim();
        return text.startsWith("[") ? text : "[]";
    }

    /** Ask the extension what it can see; surfaced in the app log while testing. */
    public static String diag() {
        Object value = command(null, "diag", 20000);
        return jsonText(value);
    }

    public static String exec(String code, String argsJson, long timeoutMs) {
        return exec(code, argsJson, timeoutMs, false);
    }

    public static String exec(String code, String argsJson, long timeoutMs, boolean async) {
        String args = (argsJson == null || argsJson.trim().isEmpty()) ? "[]" : argsJson;
        String wrapped;
        if (async) {
            wrapped = "new Promise(function(resolve,reject){try{(function(){ " + code
                    + "\n }).apply(null, (" + args + ").concat([resolve]));}"
                    + "catch(e){reject(new Error(String(e)));}})";
        } else {
            wrapped = "(function(__args){ " + code + "\n }).apply(null, " + args + ")";
        }
        JSONObject payload = new JSONObject();
        try {
            payload.put("code", wrapped);
        } catch (Exception error) {
            throw new RuntimeException("bad script payload");
        }
        Object value = command(payload, "exec", Math.max(1000, timeoutMs));
        return jsonText(value);
    }

    private static void clearCookiesBlocking() {
        final CountDownLatch done = new CountDownLatch(1);
        MAIN.post(() -> clearCookiesOnMain(done));
        try {
            done.await(5, TimeUnit.SECONDS);
        } catch (InterruptedException error) {
            Thread.currentThread().interrupt();
        }
    }

    private static void clearCookiesOnMain(CountDownLatch done) {
        try {
            GeckoRuntime active = runtime;
            if (active == null) {
                done.countDown();
                return;
            }
            active.getStorageController()
                    .clearData(StorageController.ClearFlags.COOKIES)
                    .accept(value -> done.countDown(), error -> done.countDown());
        } catch (Throwable error) {
            done.countDown();
        }
    }

    private static Object command(JSONObject payload, String op, long timeoutMs) {
        WebExtension.Port active = port;
        if (active == null) {
            throw new RuntimeException("browser engine is not ready");
        }
        int id = SEQ.incrementAndGet();
        Pending pending = new Pending();
        PENDING.put(id, pending);
        JSONObject message = new JSONObject();
        try {
            message.put("id", id);
            message.put("op", op);
            if (payload != null && payload.has("code")) {
                message.put("code", payload.get("code"));
            }
        } catch (Exception error) {
            PENDING.remove(id);
            throw new RuntimeException("bad command payload");
        }
        MAIN.post(() -> {
            try {
                active.postMessage(message);
            } catch (Throwable error) {
                Pending current = PENDING.remove(id);
                if (current != null) {
                    current.error = "post failed: " + error.getMessage();
                    current.latch.countDown();
                }
            }
        });
        try {
            if (!pending.latch.await(Math.max(1000, timeoutMs), TimeUnit.MILLISECONDS)) {
                PENDING.remove(id);
                throw new RuntimeException("engine timeout");
            }
        } catch (InterruptedException error) {
            Thread.currentThread().interrupt();
            PENDING.remove(id);
            throw new RuntimeException("engine interrupted");
        }
        if (pending.error != null) {
            throw new RuntimeException(pending.error);
        }
        return pending.response;
    }

    private static String jsonText(Object value) {
        if (value == null || value == JSONObject.NULL) {
            return "null";
        }
        if (value instanceof String) {
            return JSONObject.quote((String) value);
        }
        if (value instanceof Boolean || value instanceof Number) {
            return String.valueOf(value);
        }
        if (value instanceof JSONArray || value instanceof JSONObject) {
            return value.toString();
        }
        if (value instanceof Collection) {
            return new JSONArray((Collection<?>) value).toString();
        }
        if (value instanceof Map) {
            return new JSONObject((Map<?, ?>) value).toString();
        }
        return JSONObject.quote(String.valueOf(value));
    }
}

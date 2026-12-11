package com.chand.bypass32;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.provider.Settings;
import android.text.InputFilter;
import android.text.InputType;
import android.util.Log;
import android.view.View;
import android.view.WindowManager;
import android.widget.Button;
import android.widget.EditText;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;

import org.json.JSONObject;
import org.mozilla.geckoview.GeckoView;

public class MainActivity extends Activity {

    private static final int REQUEST_WRITE_STORAGE = 4101;
    private static final int REQUEST_NOTIFICATIONS = 4102;
    private final Handler keepHandler = new Handler(Looper.getMainLooper());
    private long runStartedAt = 0L;
    private long lastNotifyAt = 0L;
    private String lastNotifyText = "";
    private final Runnable keepTick = new Runnable() {
        @Override
        public void run() {
            if (AppBridge.isRunning()) {
                ChandBrowser.keepActive();
                keepHandler.postDelayed(this, 1000);
            }
        }
    };

    private TextView statusLine;
    private TextView storageLine;
    private TextView logView;
    private ScrollView logScroll;
    private EditText countField;
    private EditText igCountField;
    private EditText passwordField;
    private Button startButton;
    private Button stopButton;
    private Button storageButton;
    private View detailCard;
    private TextView uidLine;
    private TextView urlLine;
    private TextView passLine;
    private TextView twofaLine;
    private TextView codeLine;
    private TextView cookieLine;
    private TextView xlsxLine;
    private EditText checkField;
    private Button checkButton;
    private TextView checkView;
    private TextView keeperStats;
    private View pageCreate;
    private View pageAccounts;
    private Button tabCreate;
    private Button tabAccounts;
    private GeckoView engineView;
    private GeckoView igEngineView;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_main);

        AppBridge.init(getApplicationContext());
        statusLine = findViewById(R.id.status_line);
        storageLine = findViewById(R.id.storage_line);
        logView = findViewById(R.id.log_view);
        logScroll = findViewById(R.id.log_scroll);
        countField = findViewById(R.id.count_field);
        igCountField = findViewById(R.id.ig_count_field);
        passwordField = findViewById(R.id.password_field);
        startButton = findViewById(R.id.btn_run);
        stopButton = findViewById(R.id.btn_stop);
        storageButton = findViewById(R.id.btn_storage);
        detailCard = findViewById(R.id.detail_card);
        uidLine = findViewById(R.id.uid_line);
        urlLine = findViewById(R.id.url_line);
        passLine = findViewById(R.id.pass_line);
        twofaLine = findViewById(R.id.twofa_line);
        codeLine = findViewById(R.id.code_line);
        cookieLine = findViewById(R.id.cookie_line);
        xlsxLine = findViewById(R.id.xlsx_line);
        checkField = findViewById(R.id.check_field);
        checkButton = findViewById(R.id.btn_check);
        checkView = findViewById(R.id.check_view);
        keeperStats = findViewById(R.id.keeper_stats);
        pageCreate = findViewById(R.id.page_create);
        pageAccounts = findViewById(R.id.page_accounts);
        tabCreate = findViewById(R.id.tab_create);
        tabAccounts = findViewById(R.id.tab_accounts);
        engineView = findViewById(R.id.engine_view);
        igEngineView = findViewById(R.id.ig_engine_view);

        countField.setFilters(new InputFilter[]{new InputFilter.LengthFilter(5)});
        countField.setInputType(InputType.TYPE_CLASS_NUMBER);
        igCountField.setFilters(new InputFilter[]{new InputFilter.LengthFilter(5)});
        igCountField.setInputType(InputType.TYPE_CLASS_NUMBER);

        startButton.setOnClickListener(v -> beginRun());
        stopButton.setOnClickListener(v -> {
            AppBridge.requestStop();
            stopButton.setEnabled(false);
            stopButton.setText("Stopping");
        });
        storageButton.setOnClickListener(v -> requestStorageAccess());
        checkButton.setOnClickListener(v -> checkUids());
        tabCreate.setOnClickListener(v -> showTab(true));
        tabAccounts.setOnClickListener(v -> showTab(false));
        findViewById(R.id.btn_open_workbook).setOnClickListener(v ->
                copyToClipboard("accounts.xlsx", AppBridge.workbookPath()));
        findViewById(R.id.btn_folder).setOnClickListener(v ->
                copyToClipboard("chand folder", AppBridge.storageRoot()));
        findViewById(R.id.btn_workbook).setOnClickListener(v ->
                copyToClipboard("accounts.xlsx", AppBridge.workbookPath()));
        findViewById(R.id.btn_ig_workbook).setOnClickListener(v ->
                copyToClipboard("instagram.xlsx", AppBridge.instagramWorkbookPath()));
        findViewById(R.id.btn_github).setOnClickListener(v ->
                openUrl("https://github.com/Anonymousyasin/chand-bypass-32bit"));

        setStatus("Starting the embedded engine ...");
        AppBridge.attach(this);
        ChandBrowser.attach(this, engineView, igEngineView);
        updateStorageUi();
    }

    @Override
    protected void onResume() {
        super.onResume();
        keepHandler.removeCallbacks(keepTick);
        AppBridge.init(getApplicationContext());
        AppBridge.attach(this);
        updateStorageUi();
    }

    @Override
    protected void onPause() {
        super.onPause();
        keepHandler.removeCallbacks(keepTick);
        if (AppBridge.isRunning()) {
            keepHandler.postDelayed(keepTick, 500);
        }
    }

    @Override
    protected void onDestroy() {
        AppBridge.detach(this);
        super.onDestroy();
    }

    private void showTab(boolean create) {
        pageCreate.setVisibility(create ? View.VISIBLE : View.GONE);
        pageAccounts.setVisibility(create ? View.GONE : View.VISIBLE);
        tabCreate.setBackgroundTintList(android.content.res.ColorStateList.valueOf(
                getColor(create ? R.color.ember : R.color.ink)));
        tabCreate.setTextColor(getColor(create ? R.color.ink : R.color.bone));
        tabAccounts.setBackgroundTintList(android.content.res.ColorStateList.valueOf(
                getColor(create ? R.color.ink : R.color.ember)));
        tabAccounts.setTextColor(getColor(create ? R.color.bone : R.color.ink));
        if (!create) {
            refreshKeeperStats();
        }
    }

    private void refreshKeeperStats() {
        final String path = checkField.getText().toString().trim().isEmpty()
                ? AppBridge.workbookPath() : checkField.getText().toString().trim();
        keeperStats.setText("reading ...");
        new Thread(() -> {
            String text;
            try {
                ensurePython(getApplicationContext());
                text = String.valueOf(Python.getInstance()
                        .getModule("chand_android")
                        .callAttr("workbook_stats", path));
            } catch (Throwable error) {
                text = "workbook stats failed: " + error;
            }
            final String output = text;
            runOnUiThread(() -> keeperStats.setText(output));
        }, "chand-keeper-stats").start();
    }

    private void requestBatteryExemption() {
        android.os.PowerManager power =
                (android.os.PowerManager) getSystemService(POWER_SERVICE);
        if (power == null || power.isIgnoringBatteryOptimizations(getPackageName())) {
            return;
        }
        new AlertDialog.Builder(this)
                .setTitle("Keep running in background")
                .setMessage("Allow chand to run without battery restrictions? This keeps account creation alive with the screen off.")
                .setPositiveButton("Allow", (dialog, which) -> {
                    try {
                        startActivity(new Intent(
                                Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS,
                                Uri.parse("package:" + getPackageName())));
                    } catch (Exception error) {
                        startActivity(new Intent(
                                Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS));
                    }
                })
                .setNegativeButton("Later", null)
                .show();
    }

    private void checkUids() {
        if (AppBridge.isRunning()) {
            toast("Wait for the account run to finish");
            return;
        }
        String path = checkField.getText().toString().trim();
        if (path.isEmpty()) {
            path = AppBridge.workbookPath();
        }
        final String target = path;
        checkButton.setEnabled(false);
        checkButton.setText("Checking ...");
        checkView.setText("Reading " + target);
        new Thread(() -> {
            String result;
            try {
                ensurePython(getApplicationContext());
                result = String.valueOf(Python.getInstance()
                        .getModule("chand_android")
                        .callAttr("check_uids", target));
            } catch (Throwable error) {
                result = "check failed: " + error;
            }
            final String output = result;
            runOnUiThread(() -> {
                checkView.setText(output);
                checkButton.setEnabled(true);
                checkButton.setText(getString(R.string.checker_button));
                refreshKeeperStats();
            });
        }, "chand-uid-check").start();
    }

    private void updateStorageUi() {
        if (checkField != null && checkField.getText().toString().trim().isEmpty()) {
            checkField.setText(AppBridge.workbookPath());
        }
        boolean external = AppBridge.externalStorageGranted();
        if (external) {
            storageLine.setText(getString(R.string.storage_external)
                    + "\n" + AppBridge.workbookPath()
                    + "\n" + AppBridge.instagramWorkbookPath());
            storageButton.setVisibility(View.GONE);
        } else {
            storageLine.setText(getString(R.string.storage_private)
                    + "\n\n" + AppBridge.workbookPath()
                    + "\n" + AppBridge.instagramWorkbookPath());
            storageButton.setVisibility(View.VISIBLE);
        }
    }

    private void requestStorageAccess() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            try {
                Intent intent = new Intent(
                        Settings.ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION,
                        Uri.parse("package:" + getPackageName()));
                startActivity(intent);
                return;
            } catch (Exception ignored) {
            }
            try {
                startActivity(new Intent(Settings.ACTION_MANAGE_ALL_FILES_ACCESS_PERMISSION));
                return;
            } catch (Exception ignored) {
            }
            toast("Open Settings > Apps > chand standalone > Permissions");
            return;
        }
        requestPermissions(new String[]{android.Manifest.permission.WRITE_EXTERNAL_STORAGE},
                REQUEST_WRITE_STORAGE);
    }

    @Override
    public void onRequestPermissionsResult(int requestCode, String[] permissions, int[] grantResults) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults);
        if (requestCode != REQUEST_WRITE_STORAGE) {
            return;
        }
        boolean granted = grantResults.length > 0
                && grantResults[0] == PackageManager.PERMISSION_GRANTED;
        updateStorageUi();
        toast(granted ? "Storage granted" : "Storage not granted; using app-private folder");
    }

    private int readCount(EditText field, int low) {
        String raw = field.getText().toString().trim();
        int value;
        try {
            value = Integer.parseInt(raw);
        } catch (NumberFormatException error) {
            value = low;
        }
        if (value < low) {
            value = low;
        }
        if (value > 10000) {
            value = 10000;
        }
        field.setText(String.valueOf(value));
        return value;
    }

    private void beginRun() {
        if (AppBridge.isRunning()) {
            toast("A run is already active");
            return;
        }
        if (!AppBridge.externalStorageGranted()) {
            toast("Grant All files access first");
            requestStorageAccess();
            return;
        }
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU
                && checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS)
                != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(
                    new String[]{android.Manifest.permission.POST_NOTIFICATIONS},
                    REQUEST_NOTIFICATIONS);
        }
        requestBatteryExemption();
        final int count = readCount(countField, 0);
        final int igCount = readCount(igCountField, 0);
        if (count == 0 && igCount == 0) {
            toast("Set a Facebook or Instagram account count");
            return;
        }
        final String password = passwordField.getText().toString().trim();
        AppBridge.clearStop();
        AppBridge.setRunning(true);
        runStartedAt = System.currentTimeMillis();
        lastNotifyAt = 0L;
        lastNotifyText = "";
        AppBridge.clearLog();
        logView.setText("");
        detailCard.setVisibility(View.GONE);
        startButton.setEnabled(false);
        stopButton.setEnabled(true);
        stopButton.setText(getString(R.string.stop));
        setStatus("Starting Python and opening the registration page ...");
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        RunService.start(getApplicationContext());

        new Thread(() -> {
            try {
                ensurePython(getApplicationContext());
                Python.getInstance()
                        .getModule("chand_android")
                        .callAttr("run", count, password, igCount);
            } catch (Throwable error) {
                String trace = Log.getStackTraceString(error);
                AppBridge.log("\n[!] java: " + trace + "\n");
                String message = String.valueOf(error);
                AppBridge.finished("{\"error\":" + JSONObject.quote(message) + "}");
            }
        }, "chand-python").start();
    }

    private static synchronized void ensurePython(Context context) {
        if (!Python.isStarted()) {
            Python.start(new AndroidPlatform(context.getApplicationContext()));
        }
    }

    public void syncFromBridge(String log, boolean running, boolean stopping) {
        logView.setText(log == null ? "" : log);
        scrollLogToBottom();
        startButton.setEnabled(!running);
        stopButton.setEnabled(running && !stopping);
        stopButton.setText(stopping ? "Stopping" : getString(R.string.stop));
        updateLiveStatus(log);
    }

    public void appendLog(String text) {
        if (text == null) {
            return;
        }
        logView.setText(text);
        scrollLogToBottom();
        updateLiveStatus(text);
    }

    private void updateLiveStatus(String log) {
        if (!AppBridge.isRunning() || log == null) {
            return;
        }
        int made = 0;
        int target = 0;
        int attempt = 0;
        int igMade = 0;
        int igTarget = 0;
        java.util.regex.Matcher counts =
                java.util.regex.Pattern.compile("\\[fb\\]\\s+\\[(\\d+)/(\\d+)\\]").matcher(log);
        while (counts.find()) {
            made = Integer.parseInt(counts.group(1));
            target = Integer.parseInt(counts.group(2));
        }
        java.util.regex.Matcher igCounts =
                java.util.regex.Pattern.compile("\\[ig\\]\\s+\\[(\\d+)/(\\d+)\\]").matcher(log);
        while (igCounts.find()) {
            igMade = Integer.parseInt(igCounts.group(1));
            igTarget = Integer.parseInt(igCounts.group(2));
        }
        java.util.regex.Matcher tries =
                java.util.regex.Pattern.compile("attempt (\\d+)/(\\d+)").matcher(log);
        while (tries.find()) {
            attempt = Integer.parseInt(tries.group(1));
        }
        long elapsedMs = Math.max(0, System.currentTimeMillis() - runStartedAt);
        double seconds = elapsedMs / 1000.0;
        int done = Math.max(0, made - 1) + Math.max(0, igMade - 1);
        String avg = done > 0
                ? String.format(java.util.Locale.US, "%.1fs avg", seconds / done)
                : String.format(java.util.Locale.US, "%.0fs", seconds);
        StringBuilder progress = new StringBuilder();
        if (target > 0) {
            progress.append("fb ").append(made).append("/").append(target);
        }
        if (igTarget > 0) {
            if (progress.length() > 0) {
                progress.append(" · ");
            }
            progress.append("ig ").append(igMade).append("/").append(igTarget);
        }
        String line = progress + " · attempt " + attempt + " · " + avg;
        setStatus(line);
        long now = System.currentTimeMillis();
        if (!line.equals(lastNotifyText) && now - lastNotifyAt > 2000) {
            lastNotifyAt = now;
            lastNotifyText = line;
            RunService.update(getApplicationContext(), line);
        }
    }

    private void scrollLogToBottom() {
        logScroll.post(() -> logScroll.fullScroll(View.FOCUS_DOWN));
    }

    public void setStatus(String text) {
        statusLine.setText(text == null ? "" : text);
    }

    public void showRecord(String json) {
        JSONObject record = AppBridge.parse(json);
        if (record == null) {
            return;
        }
        String uid = record.optString("uid", "");
        if (uid.isEmpty()) {
            return;
        }
        String url = record.optString("url", "https://www.facebook.com/profile.php?id=" + uid);
        uidLine.setText(uid);
        urlLine.setText(url);
        passLine.setText(record.optString("fb pass", ""));
        twofaLine.setText(record.optString("2fa key", "not enrolled"));
        codeLine.setText(record.optString("2fa code", ""));
        cookieLine.setText(record.optString("cookie", ""));
        xlsxLine.setText(record.optString("xlsx", AppBridge.workbookPath()));
        detailCard.setVisibility(View.VISIBLE);
    }

    public void finishRun(String json) {
        startButton.setEnabled(true);
        stopButton.setEnabled(false);
        stopButton.setText(getString(R.string.stop));
        getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        RunService.stop(getApplicationContext());
        JSONObject result = AppBridge.parse(json);
        if (result == null) {
            setStatus("Run finished");
            return;
        }
        if (result.has("error")) {
            setStatus("Run failed: " + result.optString("error", "unknown error"));
            return;
        }
        int made = result.optInt("made", 0);
        int target = result.optInt("target", made);
        int seconds = result.optInt("seconds", 0);
        int attempts = result.optInt("attempts", 0);
        JSONObject lanes = result.optJSONObject("lanes");
        String detail = "";
        if (lanes != null) {
            JSONObject fb = lanes.optJSONObject("facebook");
            JSONObject ig = lanes.optJSONObject("instagram");
            if (fb != null) {
                detail += "fb " + fb.optInt("made", 0) + "/" + fb.optInt("target", 0);
            }
            if (ig != null) {
                if (!detail.isEmpty()) {
                    detail += " · ";
                }
                detail += "ig " + ig.optInt("made", 0) + "/" + ig.optInt("target", 0);
            }
        }
        String total = detail.isEmpty() ? made + "/" + target : detail;
        setStatus("Done: " + total + " accounts in " + seconds + "s ("
                + attempts + " attempt" + (attempts == 1 ? "" : "s") + ")");
    }

    @Override
    public void onBackPressed() {
        if (!AppBridge.isRunning()) {
            super.onBackPressed();
            return;
        }
        new AlertDialog.Builder(this)
                .setTitle("Run in progress")
                .setMessage("An account is being created. It can keep running in the background.")
                .setPositiveButton("Run in background", (dialog, which) -> moveTaskToBack(true))
                .setNeutralButton("Stop and exit", (dialog, which) -> {
                    AppBridge.requestStop();
                    finish();
                })
                .setNegativeButton("Keep running", null)
                .show();
    }

    private void copyToClipboard(String label, String text) {
        try {
            ClipboardManager clipboard = (ClipboardManager) getSystemService(CLIPBOARD_SERVICE);
            if (clipboard != null) {
                clipboard.setPrimaryClip(ClipData.newPlainText(label, text));
                toast("Copied: " + text);
            }
        } catch (Exception error) {
            toast("Could not copy");
        }
    }

    private void openUrl(String url) {
        try {
            startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(url)));
        } catch (Exception error) {
            toast("No browser available");
        }
    }

    private void toast(String message) {
        Toast.makeText(this, message, Toast.LENGTH_SHORT).show();
    }
}

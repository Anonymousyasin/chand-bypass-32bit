package com.chand.bypass32;

import android.app.Activity;
import android.app.AlertDialog;
import android.app.PendingIntent;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.ComponentName;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.provider.Settings;
import android.text.InputFilter;
import android.text.InputType;
import android.widget.EditText;
import android.widget.TextView;
import android.widget.Toast;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;

public class MainActivity extends Activity implements ResultReceiver.TermuxResultListener {

    private static final String TERMUX_PACKAGE = "com.termux";
    private static final String RUN_COMMAND_SERVICE = "com.termux.app.RunCommandService";
    private static final String ACTION_RUN_COMMAND = "com.termux.RUN_COMMAND";
    private static final String TERMUX_PERMISSION = "com.termux.permission.RUN_COMMAND";

    private static final String EXTRA_COMMAND_PATH = "com.termux.RUN_COMMAND_PATH";
    private static final String EXTRA_ARGUMENTS = "com.termux.RUN_COMMAND_ARGUMENTS";
    private static final String EXTRA_WORKDIR = "com.termux.RUN_COMMAND_WORKDIR";
    private static final String EXTRA_BACKGROUND = "com.termux.RUN_COMMAND_BACKGROUND";
    private static final String EXTRA_SESSION_ACTION = "com.termux.RUN_COMMAND_SESSION_ACTION";
    private static final String EXTRA_SESSION_NAME = "com.termux.RUN_COMMAND_SESSION_NAME";
    private static final String EXTRA_PENDING_INTENT = "com.termux.RUN_COMMAND_PENDING_INTENT";

    private static final String TERMUX_HOME = "/data/data/com.termux/files/home";
    private static final String TERMUX_BASH = "/data/data/com.termux/files/usr/bin/bash";
    private static final String ALLOW_EXTERNAL_COMMAND =
            "echo 'allow-external-apps=true' >> ~/.termux/termux.properties && termux-reload-settings";

    private static final int REQUEST_RUN_COMMAND_PERMISSION = 1001;

    private TextView statusLine;
    private TextView payloadLine;
    private EditText countField;
    private String payloadBase64;
    private Runnable pendingAction;
    private int pendingIntentCode = 4000;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_main);

        statusLine = findViewById(R.id.status_line);
        payloadLine = findViewById(R.id.payload_line);
        countField = findViewById(R.id.count_field);

        countField.setFilters(new InputFilter[]{new InputFilter.LengthFilter(2)});
        countField.setInputType(InputType.TYPE_CLASS_NUMBER);

        payloadBase64 = readAssetBase64("chand_bypass.py");
        if (payloadBase64 == null) {
            payloadLine.setText("payload missing from apk");
            statusLine.setText("Rebuild the APK: asset chand_bypass.py was not packaged.");
        } else {
            payloadLine.setText("embedded payload  " + (payloadBase64.length() * 3 / 4 / 1024) + " KB");
        }

        ResultReceiver.listener = this;

        findViewById(R.id.btn_setup).setOnClickListener(v -> withTermuxPermission(this::confirmSetup));
        findViewById(R.id.btn_run).setOnClickListener(v -> withTermuxPermission(this::runTool));
        findViewById(R.id.btn_check).setOnClickListener(v -> withTermuxPermission(this::checkSetup));
        findViewById(R.id.btn_stop).setOnClickListener(v -> withTermuxPermission(this::stopTool));
        findViewById(R.id.btn_exports).setOnClickListener(v -> withTermuxPermission(this::openExportsFolder));
        findViewById(R.id.btn_workbook).setOnClickListener(v -> withTermuxPermission(this::openWorkbook));
        findViewById(R.id.btn_github).setOnClickListener(v -> openUrl("https://github.com/Anonymousyasin/chand-bypass-32bit"));

        refreshTermuxState();
    }

    @Override
    protected void onResume() {
        super.onResume();
        ResultReceiver.listener = this;
        refreshTermuxState();
    }

    @Override
    protected void onDestroy() {
        if (ResultReceiver.listener == this) {
            ResultReceiver.listener = null;
        }
        super.onDestroy();
    }

    private void refreshTermuxState() {
        if (!isTermuxInstalled()) {
            statusLine.setText("Termux is not installed. Setup needs Termux from F-Droid.");
            return;
        }
        if (hasTermuxPermission()) {
            statusLine.setText("Termux ready. Run setup once, then start creating.");
        } else {
            statusLine.setText("Termux found. Tap setup and allow the Termux command permission.");
        }
    }

    private boolean isTermuxInstalled() {
        try {
            getPackageManager().getPackageInfo(TERMUX_PACKAGE, 0);
            return true;
        } catch (PackageManager.NameNotFoundException e) {
            return false;
        }
    }

    private boolean hasTermuxPermission() {
        return checkSelfPermission(TERMUX_PERMISSION) == PackageManager.PERMISSION_GRANTED;
    }

    private void withTermuxPermission(Runnable action) {
        if (!isTermuxInstalled()) {
            showTermuxDialog();
            return;
        }
        if (hasTermuxPermission()) {
            action.run();
            return;
        }
        pendingAction = action;
        statusLine.setText("Waiting for the Termux command permission.");
        requestPermissions(new String[]{TERMUX_PERMISSION}, REQUEST_RUN_COMMAND_PERMISSION);
    }

    @Override
    public void onRequestPermissionsResult(int requestCode, String[] permissions, int[] grantResults) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults);
        if (requestCode != REQUEST_RUN_COMMAND_PERMISSION) return;
        boolean granted = grantResults.length > 0 && grantResults[0] == PackageManager.PERMISSION_GRANTED;
        if (granted) {
            Runnable action = pendingAction;
            pendingAction = null;
            refreshTermuxState();
            if (action != null) action.run();
        } else {
            pendingAction = null;
            showPermissionDeniedDialog();
        }
    }

    private void confirmSetup() {
        new AlertDialog.Builder(this)
                .setTitle("Set up Termux")
                .setMessage("This installs python, firefox and geckodriver in Termux, copies the embedded tool to ~/chand_bypass.py, and asks Termux for storage access.\n\nFirst run downloads roughly 200 MB. Keep the Termux window open until it finishes.")
                .setPositiveButton("Start setup", (d, w) -> runSetup())
                .setNegativeButton("Cancel", null)
                .show();
    }

    private void runSetup() {
        if (payloadBase64 == null) {
            toast("Payload missing from APK");
            return;
        }
        String command = "set -e\n"
                + "echo \"[chand] updating package index\"\n"
                + "pkg update -y >/dev/null 2>&1 || true\n"
                + "echo \"[chand] installing python firefox geckodriver\"\n"
                + "pkg install -y python firefox geckodriver\n"
                + "echo \"[chand] writing ~/chand_bypass.py\"\n"
                + "mkdir -p \"$HOME\"\n"
                + "printf '%s' '" + payloadBase64 + "' | base64 -d > \"$HOME/chand_bypass.py\"\n"
                + "chmod +x \"$HOME/chand_bypass.py\"\n"
                + "if command -v termux-setup-storage >/dev/null 2>&1; then termux-setup-storage || true; fi\n"
                + "mkdir -p /sdcard/AUTO_CREATE_CHAND 2>/dev/null || true\n"
                + "echo \"[chand] setup complete: $(wc -c < \"$HOME/chand_bypass.py\") bytes\"\n"
                + "echo \"[chand] press RUN in the app, or: cd $HOME && python chand_bypass.py\"\n";
        if (sendToTermux(command, false, "chand-setup")) {
            statusLine.setText("Setup running in Termux. Watch that window.");
        }
    }

    private void runTool() {
        int count = readCount();
        String command = "cd \"$HOME\" && python chand_bypass.py -n " + count;
        if (sendToTermux(command, false, "chand-run")) {
            statusLine.setText("Started " + count + " account" + (count == 1 ? "" : "s") + " in Termux.");
        }
    }

    private int readCount() {
        String raw = countField.getText().toString().trim();
        int value;
        try {
            value = Integer.parseInt(raw);
        } catch (NumberFormatException e) {
            value = 1;
        }
        if (value < 1) value = 1;
        if (value > 20) value = 20;
        countField.setText(String.valueOf(value));
        return value;
    }

    private void checkSetup() {
        String command = "echo \"[chand] python: $(python --version 2>&1)\"\n"
                + "echo \"[chand] firefox: $(firefox --version 2>&1 | head -1)\"\n"
                + "echo \"[chand] geckodriver: $(geckodriver --version 2>&1 | head -1)\"\n"
                + "ls -l \"$HOME/chand_bypass.py\" 2>/dev/null || echo \"[chand] script not installed - run setup\"\n";
        if (sendToTermux(command, false, "chand-check")) {
            statusLine.setText("Checking installed engines in Termux.");
        }
    }

    private void stopTool() {
        String command = "pkill -f chand_bypass.py 2>/dev/null; pkill -f geckodriver 2>/dev/null; echo \"[chand] stopped\"\n";
        if (sendToTermux(command, true, "chand-stop")) {
            statusLine.setText("Stop signal sent.");
        }
    }

    private void openExportsFolder() {
        sendToTermux("termux-open /sdcard/AUTO_CREATE_CHAND 2>/dev/null || echo \"[chand] folder not created yet\"\n",
                true, "chand-open");
    }

    private void openWorkbook() {
        sendToTermux("termux-open /sdcard/AUTO_CREATE_CHAND/exports/accounts.xlsx 2>/dev/null || echo \"[chand] no workbook yet\"\n",
                true, "chand-open");
    }

    private boolean sendToTermux(String command, boolean background, String sessionName) {
        if (!hasTermuxPermission()) {
            showPermissionDeniedDialog();
            return false;
        }
        Intent resultIntent = new Intent(this, ResultReceiver.class);
        int flags = PendingIntent.FLAG_UPDATE_CURRENT;
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            flags |= PendingIntent.FLAG_MUTABLE;
        }
        PendingIntent resultPendingIntent = PendingIntent.getBroadcast(
                this, pendingIntentCode++, resultIntent, flags);

        Intent intent = new Intent();
        intent.setComponent(new ComponentName(TERMUX_PACKAGE, RUN_COMMAND_SERVICE));
        intent.setAction(ACTION_RUN_COMMAND);
        intent.putExtra(EXTRA_COMMAND_PATH, TERMUX_BASH);
        intent.putExtra(EXTRA_ARGUMENTS, new String[]{"-c", command});
        intent.putExtra(EXTRA_WORKDIR, TERMUX_HOME);
        intent.putExtra(EXTRA_BACKGROUND, background);
        intent.putExtra(EXTRA_SESSION_ACTION, "0");
        intent.putExtra(EXTRA_SESSION_NAME, sessionName);
        intent.putExtra(EXTRA_PENDING_INTENT, resultPendingIntent);
        try {
            startService(intent);
            return true;
        } catch (SecurityException e) {
            showExternalAppsDialog();
        } catch (Exception e) {
            statusLine.setText("Termux rejected the command: " + e.getClass().getSimpleName());
            showExternalAppsDialog();
        }
        return false;
    }

    @Override
    public void onTermuxResult(String errmsg) {
        if (errmsg != null && !errmsg.isEmpty()) {
            if (errmsg.contains("allow-external-apps")) {
                statusLine.setText("Termux blocked the command: allow-external-apps is off.");
                showExternalAppsDialog();
            } else {
                statusLine.setText("Termux error: " + errmsg);
            }
        } else {
            statusLine.setText("Termux finished the last command. Check the session output.");
        }
    }

    private void showTermuxDialog() {
        new AlertDialog.Builder(this)
                .setTitle("Termux required")
                .setMessage("This app is the installer and launcher for the chand 32-bit tool. It drives Termux, which supplies Python, Firefox and geckodriver.\n\nInstall Termux from F-Droid (not the Play Store build), open it once, then come back.")
                .setPositiveButton("Get Termux", (d, w) -> openUrl("https://f-droid.org/packages/com.termux/"))
                .setNegativeButton("Close", null)
                .show();
    }

    private void showPermissionDeniedDialog() {
        new AlertDialog.Builder(this)
                .setTitle("Termux permission needed")
                .setMessage("Android did not grant the Termux command permission. Without it this app cannot start anything inside Termux.\n\nOpen the app settings and allow the Termux permission, then try again.")
                .setPositiveButton("App settings", (d, w) -> {
                    Intent intent = new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
                            Uri.parse("package:" + getPackageName()));
                    try {
                        startActivity(intent);
                    } catch (Exception e) {
                        toast("Open app settings manually");
                    }
                })
                .setNegativeButton("Close", null)
                .show();
    }

    private void showExternalAppsDialog() {
        new AlertDialog.Builder(this)
                .setTitle("Allow external commands")
                .setMessage("Termux is blocking commands from other apps.\n\nRun this in Termux:\n\n" + ALLOW_EXTERNAL_COMMAND
                        + "\n\nThen fully close Termux (swipe it away), reopen it, and try again.")
                .setPositiveButton("Copy command", (d, w) -> copyToClipboard(ALLOW_EXTERNAL_COMMAND))
                .setNeutralButton("Open Termux", (d, w) -> {
                    Intent launch = getPackageManager().getLaunchIntentForPackage(TERMUX_PACKAGE);
                    if (launch != null) startActivity(launch);
                })
                .setNegativeButton("Close", null)
                .show();
    }

    private void copyToClipboard(String text) {
        ClipboardManager clipboard = (ClipboardManager) getSystemService(CLIPBOARD_SERVICE);
        if (clipboard != null) {
            clipboard.setPrimaryClip(ClipData.newPlainText("termux", text));
            toast("Command copied");
        }
    }

    private String readAssetBase64(String name) {
        try (InputStream in = getAssets().open(name);
             ByteArrayOutputStream out = new ByteArrayOutputStream()) {
            byte[] buffer = new byte[8192];
            int read;
            while ((read = in.read(buffer)) != -1) {
                out.write(buffer, 0, read);
            }
            return android.util.Base64.encodeToString(out.toByteArray(), android.util.Base64.NO_WRAP);
        } catch (Exception e) {
            return null;
        }
    }

    private void openUrl(String url) {
        try {
            startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(url)));
        } catch (Exception e) {
            toast("No browser available");
        }
    }

    private void toast(String message) {
        Toast.makeText(this, message, Toast.LENGTH_SHORT).show();
    }
}

package com.chand.labeler;

import android.Manifest;
import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Color;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Environment;
import android.provider.Settings;
import android.text.InputType;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.ScaleGestureDetector;
import android.view.ViewGroup;
import android.view.WindowManager;
import android.widget.Button;
import android.widget.EditText;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.widget.Toast;

import java.io.BufferedReader;
import java.io.BufferedWriter;
import java.io.File;
import java.io.FileReader;
import java.io.FileWriter;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

public class MainActivity extends Activity {
    private static final int CREAM = Color.rgb(244, 239, 229);
    private static final int INK = Color.rgb(42, 38, 33);
    private static final int MUTED = Color.rgb(122, 112, 100);
    private static final int RUST = Color.rgb(178, 84, 54);
    private static final int MOSS = Color.rgb(92, 108, 74);
    private static final int LINE = Color.rgb(214, 204, 190);

    private final File dir = new File(Environment.getExternalStorageDirectory(), "captcha");
    private final File labels = new File(dir, "captcha_labels.csv");
    private final List<File> pending = new ArrayList<>();
    private final Set<String> labeled = new HashSet<>();

    private TextView status;
    private TextView counter;
    private ImageView preview;
    private EditText input;
    private Button save;
    private Button skip;
    private Button undo;
    private int index = 0;
    private float zoom = 1f;
    private float panX = 0f;
    private float panY = 0f;
    private float downX = 0f;
    private float downY = 0f;
    private ScaleGestureDetector pinch;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        setContentView(buildView());
        if (!hasStorage()) {
            requestStorage();
            return;
        }
        load();
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (hasStorage() && pending.isEmpty() && labeled.isEmpty()) {
            load();
        }
    }

    private boolean hasStorage() {
        if (Build.VERSION.SDK_INT >= 30) {
            return Environment.isExternalStorageManager();
        }
        return checkSelfPermission(Manifest.permission.READ_EXTERNAL_STORAGE)
                == PackageManager.PERMISSION_GRANTED;
    }

    private void requestStorage() {
        if (Build.VERSION.SDK_INT >= 30) {
            try {
                Intent intent = new Intent(Settings.ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION,
                        Uri.parse("package:" + getPackageName()));
                startActivity(intent);
            } catch (Exception exc) {
                startActivity(new Intent(Settings.ACTION_MANAGE_ALL_FILES_ACCESS_PERMISSION));
            }
        } else {
            requestPermissions(new String[]{Manifest.permission.READ_EXTERNAL_STORAGE,
                    Manifest.permission.WRITE_EXTERNAL_STORAGE}, 7);
        }
        status.setText("grant all files access for root storage, then reopen");
    }

    @Override
    public void onRequestPermissionsResult(int code, String[] perms, int[] results) {
        super.onRequestPermissionsResult(code, perms, results);
        if (hasStorage()) {
            load();
        } else {
            status.setText("storage permission denied");
        }
    }

    private TextView text(String value, int size, int color) {
        TextView view = new TextView(this);
        view.setText(value);
        view.setTextSize(size);
        view.setTextColor(color);
        view.setPadding(0, 10, 0, 10);
        return view;
    }

    private Button button(String label, int color) {
        Button view = new Button(this);
        view.setText(label);
        view.setAllCaps(false);
        view.setTextColor(Color.WHITE);
        view.setBackgroundColor(color);
        return view;
    }

    private LinearLayout buildView() {
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(CREAM);
        root.setPadding(40, 48, 40, 40);

        root.addView(text("captcha labeler", 24, INK));
        root.addView(text(dir.getAbsolutePath() + "/captcha_labels.csv", 11, MUTED));

        status = text("loading", 12, MUTED);
        root.addView(status);

        counter = text("", 34, INK);
        counter.setGravity(Gravity.CENTER);
        root.addView(counter);

        preview = new ImageView(this);
        preview.setAdjustViewBounds(true);
        preview.setScaleType(ImageView.ScaleType.FIT_CENTER);
        preview.setBackgroundColor(Color.WHITE);
        root.addView(preview, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));
        pinch = new ScaleGestureDetector(this, new ScaleGestureDetector.SimpleOnScaleGestureListener() {
            @Override
            public boolean onScale(ScaleGestureDetector detector) {
                zoom = Math.max(1f, Math.min(8f, zoom * detector.getScaleFactor()));
                applyZoom();
                return true;
            }
        });
        preview.setOnTouchListener((view, event) -> {
            pinch.onTouchEvent(event);
            if (event.getPointerCount() == 1 && zoom > 1f) {
                switch (event.getActionMasked()) {
                    case MotionEvent.ACTION_DOWN:
                        downX = event.getX();
                        downY = event.getY();
                        break;
                    case MotionEvent.ACTION_MOVE:
                        panX += event.getX() - downX;
                        panY += event.getY() - downY;
                        downX = event.getX();
                        downY = event.getY();
                        applyZoom();
                        break;
                }
            }
            return true;
        });

        input = new EditText(this);
        input.setHint("type the captcha text");
        input.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS);
        input.setTextSize(22);
        input.setTextColor(INK);
        input.setHintTextColor(MUTED);
        root.addView(input);

        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setPadding(0, 18, 0, 0);
        undo = button("undo", MUTED);
        skip = button("skip", RUST);
        save = button("save", MOSS);
        LinearLayout.LayoutParams third = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
        third.setMarginEnd(12);
        row.addView(undo, third);
        row.addView(skip, new LinearLayout.LayoutParams(third));
        row.addView(save, new LinearLayout.LayoutParams(third));
        root.addView(row);

        TextView rule = new TextView(this);
        rule.setBackgroundColor(LINE);
        LinearLayout.LayoutParams ruleParams = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 2);
        ruleParams.topMargin = 20;
        root.addView(rule, ruleParams);

        save.setOnClickListener(v -> saveLabel());
        skip.setOnClickListener(v -> advance());
        undo.setOnClickListener(v -> undoLast());

        return root;
    }

    private void load() {
        pending.clear();
        labeled.clear();
        if (labels.exists()) {
            try (BufferedReader reader = new BufferedReader(new FileReader(labels))) {
                String line;
                boolean head = true;
                while ((line = reader.readLine()) != null) {
                    if (head) {
                        head = false;
                        if (line.startsWith("file,")) {
                            continue;
                        }
                    }
                    int comma = line.indexOf(',');
                    if (comma > 0) {
                        labeled.add(line.substring(0, comma));
                    }
                }
            } catch (Exception exc) {
                status.setText("labels read error: " + exc.getMessage());
            }
        }
        File[] files = dir.listFiles();
        if (files == null) {
            status.setText("cannot list " + dir.getAbsolutePath());
            return;
        }
        List<File> all = new ArrayList<>();
        for (File file : files) {
            String name = file.getName().toLowerCase();
            if (name.endsWith(".jpg") || name.endsWith(".jpeg") || name.endsWith(".png")) {
                if (!labeled.contains(file.getName())) {
                    all.add(file);
                }
            }
        }
        all.sort((a, b) -> a.getName().compareTo(b.getName()));
        pending.addAll(all);
        index = 0;
        status.setText(labeled.size() + " labeled · " + pending.size() + " left");
        show();
    }

    private void applyZoom() {
        float maxX = preview.getWidth() * (zoom - 1f) / 2f;
        float maxY = preview.getHeight() * (zoom - 1f) / 2f;
        panX = Math.max(-maxX, Math.min(maxX, panX));
        panY = Math.max(-maxY, Math.min(maxY, panY));
        preview.setScaleX(zoom);
        preview.setScaleY(zoom);
        preview.setTranslationX(panX);
        preview.setTranslationY(panY);
    }

    private void resetZoom() {
        zoom = 1f;
        panX = 0f;
        panY = 0f;
        applyZoom();
    }

    private void show() {
        if (index >= pending.size()) {
            preview.setImageDrawable(null);
            resetZoom();
            counter.setText("");
            status.setText(labeled.size() + " labeled · nothing left");
            input.setText("");
            return;
        }
        File file = pending.get(index);
        Bitmap bitmap = BitmapFactory.decodeFile(file.getAbsolutePath());
        preview.setImageBitmap(bitmap);
        resetZoom();
        counter.setText((index + 1) + " / " + pending.size());
        status.setText(file.getName());
        input.setText("");
        input.requestFocus();
    }

    private void saveLabel() {
        String value = input.getText().toString().trim().replace(",", "").replace("\n", "");
        if (value.isEmpty()) {
            Toast.makeText(this, "type the text first", Toast.LENGTH_SHORT).show();
            return;
        }
        File file = pending.get(index);
        try (BufferedWriter writer = new BufferedWriter(new FileWriter(labels, true))) {
            if (labels.length() == 0) {
                writer.write("file,text");
                writer.newLine();
            }
            writer.write(file.getName() + "," + value);
            writer.newLine();
        } catch (Exception exc) {
            Toast.makeText(this, "save failed: " + exc.getMessage(), Toast.LENGTH_LONG).show();
            return;
        }
        labeled.add(file.getName());
        advance();
    }

    private void undoLast() {
        if (labeled.isEmpty()) {
            return;
        }
        List<String> lines = new ArrayList<>();
        String lastFile = null;
        try (BufferedReader reader = new BufferedReader(new FileReader(labels))) {
            String line;
            while ((line = reader.readLine()) != null) {
                lines.add(line);
            }
        } catch (Exception exc) {
            return;
        }
        for (int i = lines.size() - 1; i >= 1; i--) {
            int comma = lines.get(i).indexOf(',');
            if (comma > 0) {
                lastFile = lines.get(i).substring(0, comma);
                lines.remove(i);
                break;
            }
        }
        if (lastFile == null) {
            return;
        }
        try (BufferedWriter writer = new BufferedWriter(new FileWriter(labels, false))) {
            for (String line : lines) {
                writer.write(line);
                writer.newLine();
            }
        } catch (Exception exc) {
            return;
        }
        labeled.remove(lastFile);
        index = Math.max(0, index - 1);
        status.setText("undo " + lastFile);
        show();
    }

    private void advance() {
        index++;
        show();
    }
}

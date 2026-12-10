package com.chand.bypass32;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.os.Bundle;

public class ResultReceiver extends BroadcastReceiver {

    public interface TermuxResultListener {
        void onTermuxResult(String errmsg);
    }

    public static volatile TermuxResultListener listener;

    @Override
    public void onReceive(Context context, Intent intent) {
        String errmsg = null;
        Bundle result = intent.getBundleExtra("result");
        if (result != null) {
            errmsg = result.getString("errmsg");
        }
        TermuxResultListener current = listener;
        if (current != null) {
            current.onTermuxResult(errmsg);
        }
    }
}

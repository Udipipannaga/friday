package tech.frieday.mobile;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.content.DialogInterface;
import android.graphics.Color;
import android.net.Uri;
import android.net.http.SslError;
import android.os.Bundle;
import android.view.View;
import android.webkit.CookieManager;
import android.webkit.PermissionRequest;
import android.webkit.SslErrorHandler;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.TextView;

public final class MainActivity extends Activity {
    private static final int BG = Color.rgb(16,19,22);
    private static final int FG = Color.rgb(233,247,246);
    private WebView web;
    private ProgressBar progress;
    private LinearLayout errorPanel;
    private TextView errorText;
    private boolean failed;

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        getWindow().setStatusBarColor(BG);
        getWindow().setNavigationBarColor(BG);
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(BG);
        LinearLayout header = new LinearLayout(this);
        header.setGravity(android.view.Gravity.CENTER_VERTICAL);
        header.setPadding(dp(16), dp(4), dp(8), dp(4));
        TextView title = new TextView(this);
        title.setText("FRIDAY");
        title.setTextColor(FG);
        title.setTextSize(20);
        title.setLetterSpacing(.13f);
        header.addView(title, new LinearLayout.LayoutParams(0, dp(48), 1));
        Button refresh = button("Reload");
        refresh.setOnClickListener(new View.OnClickListener() { public void onClick(View v) { confirmReload(); } });
        header.addView(refresh);
        Button browser = button("Browser");
        browser.setOnClickListener(new View.OnClickListener() { public void onClick(View v) { openExternal(NavigationPolicy.HOME); } });
        header.addView(browser);
        root.addView(header);
        progress = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
        progress.setIndeterminate(true);
        root.addView(progress, new LinearLayout.LayoutParams(-1, dp(2)));

        errorPanel = new LinearLayout(this);
        errorPanel.setOrientation(LinearLayout.VERTICAL);
        errorPanel.setPadding(dp(24), dp(32), dp(24), dp(24));
        errorText = new TextView(this);
        errorText.setTextColor(FG);
        errorText.setTextSize(16);
        errorPanel.addView(errorText);
        Button retry = button("Try again");
        retry.setOnClickListener(new View.OnClickListener() { public void onClick(View v) { loadHome(); } });
        errorPanel.addView(retry);
        errorPanel.setVisibility(View.GONE);
        root.addView(errorPanel);

        web = new WebView(this);
        web.setBackgroundColor(BG);
        WebView.setWebContentsDebuggingEnabled(false);
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true); // existing React client
        s.setDomStorageEnabled(true);
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(false);
        s.setAllowFileAccessFromFileURLs(false);
        s.setAllowUniversalAccessFromFileURLs(false);
        s.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        s.setJavaScriptCanOpenWindowsAutomatically(false);
        s.setSupportMultipleWindows(false);
        s.setSafeBrowsingEnabled(true);
        s.setGeolocationEnabled(false);
        CookieManager cookies = CookieManager.getInstance();
        cookies.setAcceptCookie(true);
        cookies.setAcceptThirdPartyCookies(web, false);
        web.setWebChromeClient(new WebChromeClient() {
            @Override public void onPermissionRequest(PermissionRequest r) {
                r.deny(); // preview has no camera/microphone capture permissions
            }
            @Override public boolean onShowFileChooser(WebView v,
                android.webkit.ValueCallback<Uri[]> callback, FileChooserParams params) {
                callback.onReceiveValue(null);
                return true;
            }
        });
        web.setWebViewClient(new WebViewClient() {
            @Override public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
                if (!r.isForMainFrame()) return !NavigationPolicy.trusted(r.getUrl().toString());
                String url = r.getUrl().toString();
                if (NavigationPolicy.trusted(url)) return false;
                if (r.hasGesture() && NavigationPolicy.externalHttps(url)) openExternal(url);
                return true;
            }
            @Override public void onPageStarted(WebView v, String url, android.graphics.Bitmap icon) {
                if (!NavigationPolicy.trusted(url)) {
                    v.stopLoading();
                    showError("Blocked a navigation outside the FRIDAY website.");
                    return;
                }
                failed = false;
                progress.setVisibility(View.VISIBLE);
            }
            @Override public void onPageFinished(WebView v, String url) {
                progress.setVisibility(View.GONE);
                if (!failed && NavigationPolicy.trusted(url)) {
                    errorPanel.setVisibility(View.GONE);
                    v.setVisibility(View.VISIBLE);
                }
                CookieManager.getInstance().flush();
            }
            @Override public void onReceivedError(WebView v, WebResourceRequest r, WebResourceError err) {
                if (r.isForMainFrame()) showError("FRIDAY could not connect. Check your connection and try again.");
            }
            @Override public void onReceivedHttpError(WebView v, WebResourceRequest r, WebResourceResponse response) {
                if (r.isForMainFrame()) showError("FRIDAY returned HTTP " + response.getStatusCode()
                    + ". Try again or open the official site in your browser.");
            }
            @Override public void onReceivedSslError(WebView v, SslErrorHandler handler, SslError error) {
                handler.cancel();
                showError("Secure connection failed. FRIDAY will not bypass certificate checks.");
            }
        });
        web.setDownloadListener(new android.webkit.DownloadListener() {
            public void onDownloadStart(String url, String agent, String disposition, String mime, long length) {
            new AlertDialog.Builder(MainActivity.this).setTitle("Report download")
                .setMessage("This preview does not download private reports. Open the FRIDAY website in your browser and sign in there to download.")
                .setPositiveButton("Open website", new DialogInterface.OnClickListener() { public void onClick(DialogInterface d, int w) { openExternal(NavigationPolicy.HOME); } })
                .setNegativeButton("Cancel", null).show(); }});
        root.addView(web, new LinearLayout.LayoutParams(-1, 0, 1));
        setContentView(root);
        loadHome();
    }

    private Button button(String label) {
        Button b = new Button(this);
        b.setText(label);
        b.setAllCaps(false);
        b.setTextSize(12);
        return b;
    }
    private int dp(int n) {
        return Math.round(n * getResources().getDisplayMetrics().density);
    }
    private void loadHome() {
        failed = false;
        errorPanel.setVisibility(View.GONE);
        web.setVisibility(View.VISIBLE);
        web.loadUrl(NavigationPolicy.HOME);
    }
    private void confirmReload() {
        new AlertDialog.Builder(this).setTitle("Reload FRIDAY?")
            .setMessage("Unsent text may be lost. Server-side work can keep running.")
            .setPositiveButton("Reload", new DialogInterface.OnClickListener() { public void onClick(DialogInterface d, int w) { loadHome(); } })
            .setNegativeButton("Cancel", null).show();
    }
    private void showError(String message) {
        failed = true;
        web.setVisibility(View.GONE);
        progress.setVisibility(View.GONE);
        errorText.setText(message);
        errorPanel.setVisibility(View.VISIBLE);
    }
    private void openExternal(String url) {
        if (!NavigationPolicy.externalHttps(url)) return;
        try {
            Intent intent = new Intent(Intent.ACTION_VIEW, Uri.parse(url));
            intent.addCategory(Intent.CATEGORY_BROWSABLE);
            startActivity(intent);
        } catch (android.content.ActivityNotFoundException e) {
            new AlertDialog.Builder(this).setMessage("No browser is available.")
                .setPositiveButton("OK", null).show();
        }
    }
    @Override public void onBackPressed() {
        if (web != null && !failed && web.canGoBack()) web.goBack();
        else super.onBackPressed();
    }
    @Override protected void onDestroy() {
        if (web != null) {
            web.stopLoading();
            web.destroy();
        }
        super.onDestroy();
    }
}

package com.zhiguo.tour;

import android.Manifest;
import android.annotation.SuppressLint;
import android.app.Activity;
import android.app.AlertDialog;
import android.content.Context;
import android.content.DialogInterface;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.graphics.Typeface;
import android.net.Uri;
import android.os.Bundle;
import android.text.InputType;
import android.view.Gravity;
import android.view.Menu;
import android.view.MenuItem;
import android.view.View;
import android.view.ViewGroup;
import android.webkit.GeolocationPermissions;
import android.webkit.JavascriptInterface;
import android.webkit.PermissionRequest;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.widget.Toast;

import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;

/**
 * 智游中国安卓壳。
 *
 * 前端 H5 构建产物打包在 APK assets 中，通过虚拟 HTTPS 域名加载；
 * 后端 Flask 仍运行在电脑上，首次启动由用户填写电脑局域网地址，
 * 之后可在右上角“服务器设置”修改。定位与录音走 WebView 运行时权限。
 */
public class MainActivity extends Activity {
    private static final String ASSET_HOST = "appassets.androidplatform.net";
    private static final String START_URL = "https://" + ASSET_HOST + "/index.html";
    private static final String PREFS = "zhiguo_tour_mobile";
    private static final String KEY_SERVER = "server_url";
    private static final int REQ_RUNTIME = 1001;
    private static final int MENU_SERVER = 2001;

    private WebView webView;
    private String serverUrl;

    @SuppressLint("SetJavaScriptEnabled")
    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setTitle(R.string.app_name);

        SharedPreferences prefs = getSharedPreferences(PREFS, MODE_PRIVATE);
        serverUrl = normalizeServer(prefs.getString(KEY_SERVER, ""));

        webView = new WebView(this);
        webView.setBackgroundColor(Color.rgb(247, 243, 234));
        FrameLayout root = new FrameLayout(this);
        root.addView(
            webView,
            new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.MATCH_PARENT
            )
        );
        setContentView(root);
        setupWebView();

        if (serverUrl == null) {
            showServerDialog(true);
        } else {
            requestRuntimePermissions();
            loadApp();
        }
    }

    @SuppressLint("SetJavaScriptEnabled")
    private void setupWebView() {
        WebSettings settings = webView.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setDatabaseEnabled(true);
        settings.setMediaPlaybackRequiresUserGesture(false);
        settings.setMixedContentMode(WebSettings.MIXED_CONTENT_ALWAYS_ALLOW);
        settings.setAllowFileAccess(false);
        settings.setAllowContentAccess(false);
        settings.setUseWideViewPort(true);
        settings.setLoadWithOverviewMode(true);
        settings.setCacheMode(WebSettings.LOAD_DEFAULT);

        webView.setWebViewClient(new WebViewClient() {
            @Override
            public WebResourceResponse shouldInterceptRequest(WebView view, WebResourceRequest request) {
                Uri uri = request.getUrl();
                if (uri != null
                    && "https".equals(uri.getScheme())
                    && ASSET_HOST.equals(uri.getHost())) {
                    return serveAsset(uri);
                }
                return super.shouldInterceptRequest(view, request);
            }

            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                Uri uri = request.getUrl();
                if (uri == null) return false;
                if (ASSET_HOST.equals(uri.getHost())) return false;
                String scheme = uri.getScheme();
                if ("http".equals(scheme) || "https".equals(scheme)) {
                    try {
                        startActivity(new Intent(Intent.ACTION_VIEW, uri));
                    } catch (Exception ignored) {
                        // 外部地图 App 不可用时忽略，页面仍可复制导航链接。
                    }
                    return true;
                }
                return false;
            }
        });

        webView.setWebChromeClient(new WebChromeClient() {
            @Override
            public void onGeolocationPermissionsShowPrompt(
                String origin,
                GeolocationPermissions.Callback callback
            ) {
                boolean granted = hasLocationPermission();
                callback.invoke(origin, granted, false);
                if (!granted) requestRuntimePermissions();
            }

            @Override
            public void onPermissionRequest(PermissionRequest request) {
                boolean audioOnly = true;
                for (String resource : request.getResources()) {
                    if (!PermissionRequest.RESOURCE_AUDIO_CAPTURE.equals(resource)) {
                        audioOnly = false;
                    }
                }
                if (audioOnly && hasAudioPermission()) {
                    request.grant(request.getResources());
                } else {
                    request.deny();
                    if (audioOnly) requestRuntimePermissions();
                }
            }
        });
        webView.addJavascriptInterface(new NativeBridge(), "ZhiguoNative");
    }

    /**
     * 提供给 H5 打开高德/百度等外部地图链接的桥接。
     * 仅允许 http/https，使用系统浏览器或地图 App 打开，不会在 WebView 内加载外部页面。
     */
    private class NativeBridge {
        @JavascriptInterface
        public boolean openExternal(String url) {
            if (url == null) return false;
            if (!url.startsWith("http://") && !url.startsWith("https://")) return false;
            try {
                Intent intent = new Intent(Intent.ACTION_VIEW, Uri.parse(url));
                intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                startActivity(intent);
                return true;
            } catch (Exception error) {
                return false;
            }
        }
    }

    /**
     * 返回 APK assets 里的文件；/assets/... 是 uni-app H5 的构建产物路径。
     */
    private WebResourceResponse serveAsset(Uri uri) {
        String path = uri.getPath();
        if (path == null || path.isEmpty() || "/".equals(path)) path = "/index.html";
        String clean = path.startsWith("/") ? path.substring(1) : path;
        if (clean.contains("..") || clean.startsWith("/")) {
            return textResponse(404, "Not Found", "404");
        }
        try {
            InputStream stream = getAssets().open(clean);
            String mime = mimeType(clean);
            String encoding = isTextMime(mime) ? "UTF-8" : null;
            Map<String, String> headers = new HashMap<>();
            headers.put("Cache-Control", "no-cache");
            return new WebResourceResponse(mime, encoding, 200, "OK", headers, stream);
        } catch (IOException error) {
            return textResponse(404, "Not Found", "404");
        }
    }

    private static WebResourceResponse textResponse(int status, String reason, String body) {
        return new WebResourceResponse(
            "text/plain",
            "UTF-8",
            status,
            reason,
            new HashMap<String, String>(),
            new ByteArrayInputStream(body.getBytes(StandardCharsets.UTF_8))
        );
    }

    private static boolean isTextMime(String mime) {
        return mime.startsWith("text/")
            || mime.contains("javascript")
            || mime.contains("json")
            || mime.contains("svg");
    }

    private static String mimeType(String path) {
        int dot = path.lastIndexOf('.');
        String ext = dot >= 0 ? path.substring(dot + 1).toLowerCase(Locale.ROOT) : "";
        switch (ext) {
            case "html":
            case "htm":
                return "text/html";
            case "js":
            case "mjs":
                return "text/javascript";
            case "css":
                return "text/css";
            case "json":
                return "application/json";
            case "svg":
                return "image/svg+xml";
            case "png":
                return "image/png";
            case "jpg":
            case "jpeg":
                return "image/jpeg";
            case "webp":
                return "image/webp";
            case "gif":
                return "image/gif";
            case "ico":
                return "image/x-icon";
            case "woff2":
                return "font/woff2";
            case "woff":
                return "font/woff";
            case "ttf":
                return "font/ttf";
            case "wasm":
                return "application/wasm";
            default:
                return "application/octet-stream";
        }
    }

    private void loadApp() {
        if (serverUrl == null) return;
        String url = START_URL + "?server=" + Uri.encode(serverUrl);
        webView.loadUrl(url);
    }

    private boolean hasLocationPermission() {
        return checkSelfPermission(Manifest.permission.ACCESS_FINE_LOCATION)
                == PackageManager.PERMISSION_GRANTED
            || checkSelfPermission(Manifest.permission.ACCESS_COARSE_LOCATION)
                == PackageManager.PERMISSION_GRANTED;
    }

    private boolean hasAudioPermission() {
        return checkSelfPermission(Manifest.permission.RECORD_AUDIO)
            == PackageManager.PERMISSION_GRANTED;
    }

    private void requestRuntimePermissions() {
        List<String> missing = new ArrayList<>();
        if (!hasLocationPermission()) {
            missing.add(Manifest.permission.ACCESS_FINE_LOCATION);
            missing.add(Manifest.permission.ACCESS_COARSE_LOCATION);
        }
        if (!hasAudioPermission()) {
            missing.add(Manifest.permission.RECORD_AUDIO);
        }
        if (!missing.isEmpty()) {
            requestPermissions(missing.toArray(new String[0]), REQ_RUNTIME);
        }
    }

    private void showServerDialog(boolean firstRun) {
        SharedPreferences prefs = getSharedPreferences(PREFS, MODE_PRIVATE);
        String current = prefs.getString(KEY_SERVER, "");
        if (current == null || current.trim().isEmpty()) {
            current = getString(R.string.default_server);
        }

        float density = getResources().getDisplayMetrics().density;
        int pad = Math.round(22 * density);
        LinearLayout container = new LinearLayout(this);
        container.setOrientation(LinearLayout.VERTICAL);
        container.setPadding(pad, Math.round(8 * density), pad, 0);

        TextView hint = new TextView(this);
        hint.setText(
            "请填写运行后端的电脑地址，手机与电脑需连接同一 WiFi。\n"
                + "例如：http://192.168.1.10:5000\n"
                + "电脑端请先双击桌面上的“启动智游中国”。"
        );
        hint.setTextSize(14);
        hint.setTextColor(Color.rgb(61, 73, 86));
        hint.setLineSpacing(0, 1.18f);
        container.addView(hint, new LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT
        ));

        final EditText input = new EditText(this);
        input.setSingleLine(true);
        input.setTextSize(16);
        input.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        input.setHint("http://电脑IP:5000");
        input.setText(current);
        input.selectAll();
        LinearLayout.LayoutParams inputParams = new LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT
        );
        inputParams.topMargin = Math.round(10 * density);
        container.addView(input, inputParams);

        AlertDialog dialog = new AlertDialog.Builder(this)
            .setTitle(firstRun ? "连接智游中国后端" : "服务器设置")
            .setView(container)
            .setPositiveButton("连接并打开", null)
            .setNegativeButton(firstRun ? "退出" : "取消", new DialogInterface.OnClickListener() {
                @Override
                public void onClick(DialogInterface d, int which) {
                    if (firstRun) finish();
                }
            })
            .setOnCancelListener(new DialogInterface.OnCancelListener() {
                @Override
                public void onCancel(DialogInterface d) {
                    if (firstRun) finish();
                }
            })
            .create();
        dialog.setCancelable(!firstRun);
        dialog.setOnShowListener(new DialogInterface.OnShowListener() {
            @Override
            public void onShow(DialogInterface ignored) {
                dialog.getButton(AlertDialog.BUTTON_POSITIVE)
                    .setOnClickListener(new View.OnClickListener() {
                        @Override
                        public void onClick(View v) {
                            String normalized = normalizeServer(input.getText().toString());
                            if (normalized == null) {
                                input.setError("地址格式不正确，例如 http://192.168.1.10:5000");
                                input.requestFocus();
                                return;
                            }
                            prefs.edit().putString(KEY_SERVER, normalized).apply();
                            serverUrl = normalized;
                            dialog.dismiss();
                            requestRuntimePermissions();
                            loadApp();
                        }
                    });
                }
            });
        dialog.show();
        input.requestFocus();
    }

    /**
     * 把用户输入规范成 http(s) origin；只保留协议、主机和端口，忽略路径。
     */
    private static String normalizeServer(String raw) {
        if (raw == null) return null;
        String value = raw.trim();
        if (value.isEmpty()) return null;
        if (!value.matches("(?i)^https?://.*")) value = "http://" + value;
        try {
            Uri uri = Uri.parse(value);
            String scheme = uri.getScheme();
            String host = uri.getHost();
            if (scheme == null || host == null || host.isEmpty()) return null;
            scheme = scheme.toLowerCase(Locale.ROOT);
            if (!"http".equals(scheme) && !"https".equals(scheme)) return null;
            int port = uri.getPort();
            if (port < -1 || port > 65535) return null;
            return scheme + "://" + host + (port > 0 ? ":" + port : "");
        } catch (Exception error) {
            return null;
        }
    }

    @Override
    public boolean onCreateOptionsMenu(Menu menu) {
        MenuItem item = menu.add(Menu.NONE, MENU_SERVER, Menu.NONE, "服务器设置");
        item.setShowAsAction(MenuItem.SHOW_AS_ACTION_NEVER);
        return true;
    }

    @Override
    public boolean onOptionsItemSelected(MenuItem item) {
        if (item.getItemId() == MENU_SERVER) {
            showServerDialog(false);
            return true;
        }
        return super.onOptionsItemSelected(item);
    }

    @Override
    @SuppressWarnings("deprecation")
    public void onBackPressed() {
        if (webView != null && webView.canGoBack()) {
            webView.goBack();
        } else {
            super.onBackPressed();
        }
    }

    @Override
    protected void onDestroy() {
        if (webView != null) {
            webView.removeAllViews();
            webView.destroy();
            webView = null;
        }
        super.onDestroy();
    }
}

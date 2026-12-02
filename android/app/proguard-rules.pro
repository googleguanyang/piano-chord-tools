# Keep WebView, AndroidX WebKit, and JS bridge methods intact under R8
-keep class androidx.webkit.** { *; }
-keepattributes JavascriptInterface
-keepclassmembers class * {
    @android.webkit.JavascriptInterface <methods>;
}

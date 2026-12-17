package com.juhwan.posaeng

import android.annotation.SuppressLint
import android.graphics.Color
import android.os.Bundle
import android.view.View
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebView
import android.webkit.WebViewClient
import androidx.appcompat.app.AppCompatActivity
import androidx.core.view.WindowCompat
import androidx.webkit.WebViewAssetLoader
import com.google.android.gms.ads.AdRequest
import com.google.android.gms.ads.AdSize
import com.google.android.gms.ads.AdView
import com.google.android.gms.ads.MobileAds

/**
 * 오늘의 편의점 — 화면은 미니앱과 같은 HTML(index.html + data.json + 스프라이트)을 그대로 쓴다.
 *
 *  · 캐시한 파일은 WebViewAssetLoader 로 https://appassets.androidplatform.net/site/... 로 서빙한다
 *    (file:// 로 열면 fetch(data.json) 이 막히고, 자바스크립트에 파일 접근 권한을 줄 필요도 없다).
 *  · 광고는 화면 **아래 칸에 붙는 배너 하나**뿐이다(전면 광고 없음). 앱 모드(#app)에서는
 *    웹 쪽 광고 자리(.adbar)를 숨기고 네이티브 배너가 그 자리를 차지한다.
 *  · 상태 표시줄·내비게이션 바 뒤까지 그리되, 그 높이만큼 ScreenInsets 가 콘텐츠를 안쪽으로 들인다.
 */
class MainActivity : AppCompatActivity() {

    private val screen by lazy { ScreenLayout(this) }
    private var adView: AdView? = null
    private val sync by lazy { SiteSync(this) }

    private val web: WebView get() = screen.web

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        // 시스템 바 뒤까지 그린다(안드로이드 15 는 targetSdk 35 면 어차피 이 상태다).
        // 그 대신 ScreenInsets 가 그 높이만큼 루트에 여백을 줘서 글씨·버튼이 가리지 않게 한다.
        // 인셋 리스너는 setContentView 전에 붙인다(붙자마자 첫 인셋이 오기 때문).
        WindowCompat.setDecorFitsSystemWindows(window, false)
        ScreenInsets.attach(screen.root) { keyboardUp ->
            // 키보드가 올라오면 배너는 잠시 숨긴다 — 배너가 키보드 위로 떠오르면 검색 결과를 가린다.
            screen.adHost.visibility = if (keyboardUp) View.GONE else View.VISIBLE
        }
        setContentView(screen.root)

        // 배경이 밝은 크림색이라 상태 표시줄·내비게이션 바 아이콘은 어두운 색으로.
        WindowCompat.getInsetsController(window, screen.root).apply {
            isAppearanceLightStatusBars = true
            isAppearanceLightNavigationBars = true
        }

        screen.retry.setOnClickListener { startSync(force = true) }

        // 웹뷰 설정
        web.settings.apply {
            javaScriptEnabled = true
            domStorageEnabled = true
            allowFileAccess = false
            allowContentAccess = false
            cacheMode = android.webkit.WebSettings.LOAD_DEFAULT
            mediaPlaybackRequiresUserGesture = true
        }

        val assetLoader = WebViewAssetLoader.Builder()
            .addPathHandler("/site/", WebViewAssetLoader.InternalStoragePathHandler(this, sync.siteDir))
            .build()
        web.webViewClient = object : WebViewClient() {
            override fun shouldInterceptRequest(view: WebView, request: WebResourceRequest): WebResourceResponse? =
                assetLoader.shouldInterceptRequest(request.url)
        }

        MobileAds.initialize(this) {}
        startSync(force = false)
    }

    private fun startSync(force: Boolean) {
        if (!sync.hasCache()) {
            screen.status.visibility = View.VISIBLE
            screen.statusText.text = ScreenLayout.SEED_TEXT
            screen.retry.visibility = View.GONE
        }
        // 1) 첫 실행이면 APK 에 넣어 둔 씨앗을 먼저 푼다 — 인터넷이 없어도 화면이 뜬다.
        sync.ensureLocalSite {
            if (sync.hasCache()) showSite()
            // 2) 서버가 살아 있으면 그 위에 최신 데이터를 덮는다. 없으면 씨앗 그대로 연다(조용히).
            sync.update(force) { ok, message ->
                if (ok || sync.hasCache()) {
                    showSite()
                } else {
                    screen.status.visibility = View.VISIBLE
                    screen.statusText.text = "데이터를 받지 못했어요.\n인터넷 연결을 확인해 주세요.\n\n" + (message ?: "")
                    screen.retry.visibility = View.VISIBLE
                }
            }
        }
    }

    private fun showSite() {
        screen.status.visibility = View.GONE
        screen.retry.visibility = View.GONE
        openSite()
    }

    private fun openSite() {
        val url = "https://appassets.androidplatform.net/site/index.html#app"
        if (web.url != url) web.loadUrl(url)
        showBanner()
    }

    /**
     * 하단 배너 1개 — 화면 폭에 맞춘 적응형 배너.
     * 배너는 웹 화면과 **다른 칸**(screen.adHost)에 들어가므로, 상품 상세 시트의 '확인' 버튼처럼
     * 화면 아래에 붙는 웹 요소를 가리지 않는다.
     */
    private fun showBanner() {
        if (adView != null) return
        val ad = AdView(this)
        ad.adUnitId = BuildConfig.ADMOB_BANNER_UNIT_ID
        ad.setBackgroundColor(Color.parseColor(ScreenLayout.BG))
        screen.addBanner(ad)
        adView = ad
        // 폭은 배너 자리의 실제 폭에 맞춘다(가로 화면·컷아웃 여백으로 줄어든 폭 반영).
        screen.adHost.post {
            val density = resources.displayMetrics.density
            val widthDp = (screen.adHost.width / density).toInt()
            if (widthDp > 0) {
                ad.setAdSize(AdSize.getCurrentOrientationAnchoredAdaptiveBannerAdSize(this, widthDp))
            }
            ad.loadAd(AdRequest.Builder().build())
        }
    }

    override fun onResume() {
        super.onResume()
        adView?.resume()
        // 6시간에 한 번만 새 데이터를 확인한다(열 때마다 900KB 를 받지 않도록)
        val sixHours = 6 * 60 * 60 * 1000L
        if (sync.hasCache() && System.currentTimeMillis() - sync.lastCheck > sixHours) startSync(force = false)
    }

    override fun onPause() {
        adView?.pause()
        super.onPause()
    }

    override fun onDestroy() {
        adView?.destroy()
        web.destroy()
        super.onDestroy()
    }
}

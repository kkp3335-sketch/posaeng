package com.juhwan.posaeng

import android.content.Context
import android.net.Uri
import android.os.Looper
import androidx.test.core.app.ApplicationProvider
import androidx.webkit.WebViewAssetLoader
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import java.io.File

/**
 * 기기(에뮬레이터) 없이 앱의 첫 실행 경로를 그대로 돌려 보는 시험 — Robolectric 이 안드로이드 프레임워크를
 * 흉내 낸다. 확인하는 것:
 *   1) APK assets/site 가 진짜 AssetManager 로 filesDir/site 에 풀리는가 (SiteSync.ensureLocalSite)
 *   2) 풀린 폴더가 WebViewAssetLoader 의 /site/ 경로로 https://appassets.androidplatform.net/site/... 에
 *      서빙되는가 — 화면(index.html)과 data.json 이 200 으로 나오는지
 */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35])
class SiteSyncSeedTest {

    private fun idleUntil(timeoutMs: Long = 120_000, done: () -> Boolean) {
        val end = System.currentTimeMillis() + timeoutMs
        while (!done() && System.currentTimeMillis() < end) {
            // ensureLocalSite 의 결과는 메인 스레드로 post 된다 — 대기 중인 작업을 직접 돌린다.
            shadowOf(Looper.getMainLooper()).idle()
            Thread.sleep(20)
        }
    }

    @Test
    fun `첫 실행에 APK 씨앗이 filesDir-site 로 풀리고 WebViewAssetLoader 로 서빙된다`() {
        val ctx = ApplicationProvider.getApplicationContext<Context>()
        val sync = SiteSync(ctx)
        assertFalse("처음에는 캐시가 없다", sync.hasCache())

        var result: Boolean? = null
        sync.ensureLocalSite { result = it }
        idleUntil { result != null }

        assertEquals("씨앗 풀기 결과", true, result)
        assertTrue("캐시가 생겨야 한다", sync.hasCache())

        // 화면·데이터·스프라이트가 제자리에 있다
        assertTrue(File(sync.siteDir, "index.html").isFile)
        assertTrue(File(sync.siteDir, "data.json").isFile)
        val sheets = File(sync.siteDir, "img").listFiles()?.filter { it.name.endsWith(".jpg") }?.size ?: 0
        assertEquals(64, sheets)

        // .version 은 씨앗 data.json 의 version 과 같아야 한다(서버에 같은 버전이면 다시 안 받게)
        val version = JSONObject(File(sync.siteDir, "data.json").readText()).optString("version")
        assertTrue("version 값이 있어야 한다", version.isNotEmpty())
        assertEquals(version, sync.savedVersion())

        // 앱이 실제로 쓰는 로더 경로 — MainActivity 와 같은 구성
        val loader = WebViewAssetLoader.Builder()
            .addPathHandler("/site/", WebViewAssetLoader.InternalStoragePathHandler(ctx, sync.siteDir))
            .build()

        val indexUrl = "https://appassets.androidplatform.net/site/index.html"
        val index = loader.shouldInterceptRequest(Uri.parse(indexUrl))
        assertNotNull("index.html 이 로더에서 나와야 한다", index)
        // statusCode 는 Robolectric 이 채우지 않는다(0) — 응답 내용으로 확인한다.
        val html = index!!.data.readBytes().toString(Charsets.UTF_8)
        assertTrue("화면 HTML 이어야 한다", html.contains("오늘의 편의점"))

        val data = loader.shouldInterceptRequest(Uri.parse("https://appassets.androidplatform.net/site/data.json"))
        assertNotNull("data.json 이 로더에서 나와야 한다", data)
        val json = data!!.data.readBytes().toString(Charsets.UTF_8)
        assertTrue("행사 상품이 들어 있어야 한다", json.contains("\"products\""))

        val sprite = loader.shouldInterceptRequest(
            Uri.parse("https://appassets.androidplatform.net/site/img/sheet_00.jpg")
        )
        assertNotNull("스프라이트가 로더에서 나와야 한다", sprite)
        assertTrue("스프라이트는 비어 있으면 안 된다", sprite!!.data.readBytes().isNotEmpty())
    }
}

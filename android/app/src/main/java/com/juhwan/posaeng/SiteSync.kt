package com.juhwan.posaeng

import android.content.Context
import android.os.Handler
import android.os.Looper
import org.json.JSONObject
import java.io.File
import java.io.FileOutputStream
import java.net.HttpURLConnection
import java.net.URL
import java.util.concurrent.Executors

/**
 * 사이트 캐시 — 서버(data.json + 스프라이트)를 앱 저장소로 내려받아 오프라인에서도 연다.
 *
 * 구조
 *   filesDir/site/index.html          화면
 *   filesDir/site/data.json           그날 행사 상품
 *   filesDir/site/img/sheet_NN.jpg    상품 사진 스프라이트
 *   filesDir/site/.version            지금 받아 둔 데이터의 version 값
 *
 * 씨앗
 *   서버 주소가 아직 비어 있을 때도 첫 화면이 열려야 해서, 같은 파일들을 APK assets/site 에
 *   넣어 두었다. 첫 실행(캐시 없음)에는 그 씨앗을 filesDir/site 로 풀어 바로 연다(ensureLocalSite).
 *   서버가 살아 있으면 update() 가 그 위에 최신 데이터를 덮는다 — 씨앗은 출발점일 뿐이다.
 *
 * 갱신 규칙
 *   앱을 열 때 data.json 의 version 만 먼저 확인(수십 KB)하고, 지금 것과 다를 때만
 *   data.json·index.html·스프라이트를 새로 받는다. 받는 도중 실패하면 기존 캐시를 그대로 쓴다.
 *   (받다 만 파일로 화면이 깨지지 않도록 새 폴더에 받고 마지막에 자리를 바꾼다.)
 */
class SiteSync(private val ctx: Context) {

    val siteDir: File get() = File(ctx.filesDir, "site")
    private val main = Handler(Looper.getMainLooper())
    private val io = Executors.newSingleThreadExecutor()
    @Volatile private var busy = false
    @Volatile var lastCheck: Long = 0L

    fun hasCache(): Boolean = File(siteDir, "index.html").exists() && File(siteDir, "data.json").exists()

    fun savedVersion(): String = try {
        File(siteDir, ".version").readText().trim()
    } catch (e: Exception) {
        ""
    }

    /** 캐시가 없으면 무조건, 있으면 원격 version 이 다를 때만 내려받는다. */
    fun update(force: Boolean = false, onDone: (ok: Boolean, message: String?) -> Unit) {
        if (busy) { main.post { onDone(hasCache(), null) }; return }
        busy = true
        lastCheck = System.currentTimeMillis()
        io.execute {
            // 씨앗도 없고 캐시도 없으면 네트워크를 붙기 전에 APK 안의 사이트를 먼저 풀어 둔다.
            if (!hasCache()) seedLocked()
            val base = BuildConfig.DATA_BASE_URL.trimEnd('/') + "/"
            try {
                val remote = fetchText(base + "data.json?ts=" + System.currentTimeMillis())
                val newVersion = try { JSONObject(remote).optString("version") } catch (e: Exception) { "" }
                if (!force && newVersion.isNotEmpty() && newVersion == savedVersion() && hasCache()) {
                    busy = false
                    main.post { onDone(true, null) }
                    return@execute
                }
                val doc = JSONObject(remote)
                val sheets = doc.optInt("sheets", 0)

                val tmp = File(ctx.filesDir, "site.tmp")
                tmp.deleteRecursively()
                File(tmp, "img").mkdirs()

                write(tmp, "data.json", remote.toByteArray())
                write(tmp, "index.html", fetchBytes(base + "index.html"))
                var got = 0
                for (i in 0 until sheets) {
                    val name = String.format("sheet_%02d.jpg", i)
                    try {
                        write(tmp, "img/$name", fetchBytes(base + "img/$name"))
                        got++
                    } catch (e: Exception) {
                        // 한 장 실패는 치명적이지 않다 — 그 카드는 사진 대신 아이콘 타일로 보인다.
                    }
                }
                write(tmp, ".version", (if (newVersion.isEmpty()) "v" + System.currentTimeMillis() else newVersion).toByteArray())

                siteDir.deleteRecursively()
                if (!tmp.renameTo(siteDir)) {
                    tmp.copyRecursively(siteDir, overwrite = true)
                    tmp.deleteRecursively()
                }
                main.post { onDone(true, "사진 $got/${sheets}장") }
            } catch (e: Exception) {
                main.post { onDone(false, e.message) }
            } finally {
                busy = false
            }
        }
    }

    /**
     * APK assets/site 를 filesDir/site 로 푼다(첫 실행용 씨앗). 이미 캐시가 있으면 아무것도 하지 않는다.
     * 복사는 백그라운드 스레드에서 하고 결과는 메인에서 알려 준다.
     */
    fun ensureLocalSite(onDone: (ok: Boolean) -> Unit) {
        if (hasCache()) { main.post { onDone(true) }; return }
        if (busy) { main.post { onDone(hasCache()) }; return }
        busy = true
        io.execute {
            val ok = seedLocked()
            busy = false
            main.post { onDone(ok) }
        }
    }

    /** assets 의 씨앗을 풀어 siteDir 로 자리를 바꾼다. 성공하면 true. (io 스레드에서 부른다) */
    private fun seedLocked(): Boolean {
        val tmp = File(ctx.filesDir, "site.seed.tmp")
        return try {
            tmp.deleteRecursively()
            val copied = SiteSeed.copy(AssetManagerTree(ctx.assets), SiteSeed.ASSET_ROOT, tmp)
            // 화면과 데이터가 있어야 쓸 수 있다 — 스프라이트는 일부가 빠져도 아이콘 타일로 뜬다.
            if (copied <= 0 || !File(tmp, "index.html").exists() || !File(tmp, "data.json").exists()) {
                tmp.deleteRecursively()
                return false
            }
            // 씨앗의 version 을 적어 둔다 — 서버에 같은 version 이 있으면 다시 받지 않는다.
            val version = try {
                JSONObject(File(tmp, "data.json").readText()).optString("version")
            } catch (e: Exception) {
                ""
            }
            File(tmp, ".version").writeText(if (version.isEmpty()) "bundle" else version)

            siteDir.deleteRecursively()
            if (!tmp.renameTo(siteDir)) {
                tmp.copyRecursively(siteDir, overwrite = true)
                tmp.deleteRecursively()
            }
            true
        } catch (e: Exception) {
            tmp.deleteRecursively()
            false
        }
    }

    private fun write(dir: File, rel: String, bytes: ByteArray) {
        val f = File(dir, rel)
        f.parentFile?.mkdirs()
        FileOutputStream(f).use { it.write(bytes) }
    }

    private fun fetch(url: String): ByteArray {
        val c = URL(url).openConnection() as HttpURLConnection
        c.connectTimeout = 15000
        c.readTimeout = 30000
        c.instanceFollowRedirects = true
        c.setRequestProperty("User-Agent", "PosaengApp/1.0 (Android)")
        try {
            val code = c.responseCode
            if (code !in 200..299) throw RuntimeException("HTTP $code · $url")
            return c.inputStream.use { it.readBytes() }
        } finally {
            c.disconnect()
        }
    }

    private fun fetchText(url: String) = String(fetch(url), Charsets.UTF_8)
    private fun fetchBytes(url: String) = fetch(url)
}

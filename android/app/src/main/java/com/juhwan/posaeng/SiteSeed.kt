package com.juhwan.posaeng

import android.content.res.AssetManager
import java.io.File
import java.io.FileOutputStream
import java.io.InputStream

/**
 * APK assets 에 넣어 둔 '씨앗 사이트' 를 앱 저장소로 풀어 놓는 복사기.
 *
 * 서버(GitHub Pages)가 아직 없어도 첫 화면이 바로 열려야 해서, index.html·data.json·스프라이트를
 * APK 안에 같이 넣어 두고 첫 실행 때 filesDir/site 로 꺼낸다. 서버가 살아나면 SiteSync 의
 * 갱신 로직이 이 씨앗 위에 새 데이터를 덮는다(씨앗은 출발점일 뿐이다).
 *
 * AssetManager 를 직접 쓰지 않고 [AssetTree] 를 거쳐 읽는다 — 기기 없이 JVM 단위 시험
 * (app/src/test)에서 같은 복사 로직을 그대로 돌려 볼 수 있게 하려는 것이다.
 */
interface AssetTree {
    /** [rel] 이 폴더면 그 안의 이름들, 파일이면 null. */
    fun children(rel: String): List<String>?

    fun open(rel: String): InputStream
}

/** 실제 APK assets 를 읽는 구현. */
class AssetManagerTree(private val assets: AssetManager) : AssetTree {

    override fun children(rel: String): List<String>? {
        val names = try {
            assets.list(rel)
        } catch (e: Exception) {
            null
        } ?: return null
        // AssetManager.list 는 파일에도 빈 배열을 준다 — 비어 있으면 파일로 본다.
        return if (names.isEmpty()) null else names.toList()
    }

    override fun open(rel: String): InputStream = assets.open(rel)
}

object SiteSeed {

    /** APK assets 안에서 사이트가 들어 있는 폴더 이름. */
    const val ASSET_ROOT = "site"

    /**
     * assets/[assetRoot] 아래를 [dest] 로 그대로 복사하고, 복사한 파일 수를 돌려준다.
     * 한 파일이 깨져도 나머지는 계속 복사한다(사진 한 장이 빠져도 화면은 뜨게).
     */
    fun copy(tree: AssetTree, assetRoot: String, dest: File): Int = copyDir(tree, assetRoot, dest)

    private fun copyDir(tree: AssetTree, assetDir: String, destDir: File): Int {
        val names = tree.children(assetDir) ?: return 0
        destDir.mkdirs()
        var files = 0
        for (name in names) {
            val assetChild = "$assetDir/$name"
            val destChild = File(destDir, name)
            val kids = tree.children(assetChild)
            files += if (kids != null) {
                copyDir(tree, assetChild, destChild)
            } else {
                copyFile(tree, assetChild, destChild)
            }
        }
        return files
    }

    private fun copyFile(tree: AssetTree, assetPath: String, dest: File): Int = try {
        dest.parentFile?.mkdirs()
        tree.open(assetPath).use { input ->
            FileOutputStream(dest).use { out -> input.copyTo(out) }
        }
        1
    } catch (e: Exception) {
        0
    }
}

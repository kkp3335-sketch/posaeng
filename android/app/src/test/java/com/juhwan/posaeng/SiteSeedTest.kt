package com.juhwan.posaeng

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Assume.assumeTrue
import org.junit.Test
import java.io.ByteArrayInputStream
import java.io.File
import java.io.InputStream

/**
 * SiteSeed(APK assets → filesDir/site 복사) 단위 시험 — 기기·에뮬레이터 없이 JVM 에서 돈다.
 *
 *  · 작은 가짜 assets 로 폴더 구조·파일 내용이 그대로 풀리는지
 *  · 실제 ../../preview(빌드에 들어 가는 원본)를 풀었을 때 index.html·data.json·스프라이트 64장이
 *    WebViewAssetLoader 가 서빙할 자리(/site/index.html, /site/img/sheet_NN.jpg)에 그대로 생기는지
 */
class SiteSeedTest {

    /** Map 으로 만든 가짜 assets. "dir/file" 형태의 키를 쓴다. */
    private class MapTree(private val files: Map<String, ByteArray>) : AssetTree {
        override fun children(rel: String): List<String>? {
            val prefix = if (rel.isEmpty()) "" else "$rel/"
            val kids = files.keys.filter { it.startsWith(prefix) && it != rel }
                .map { it.removePrefix(prefix).substringBefore('/') }
                .distinct()
            return kids.ifEmpty { null }
        }

        override fun open(rel: String): InputStream =
            files[rel]?.let { ByteArrayInputStream(it) } ?: throw java.io.FileNotFoundException(rel)
    }

    /** 실제 폴더를 assets 처럼 읽는 구현(원본 preview 검증용, 시험 전용). 폴더 자체가 assets/site 가 된다. */
    private class DirTree(private val root: File) : AssetTree {
        private fun path(rel: String): File =
            if (rel == SiteSeed.ASSET_ROOT) root
            else File(root, rel.removePrefix(SiteSeed.ASSET_ROOT + "/"))

        override fun children(rel: String): List<String>? {
            val dir = path(rel)
            if (!dir.isDirectory) return null
            return dir.list()?.sorted()?.takeIf { it.isNotEmpty() }
        }

        override fun open(rel: String): InputStream = path(rel).inputStream()
    }

    @Test
    fun `폴더 구조와 파일 내용이 그대로 풀린다`() {
        val png = ByteArray(1024) { (it % 251).toByte() }
        val jpg = ByteArray(2048) { (it % 97).toByte() }
        val tree = MapTree(
            mapOf(
                "site/index.html" to "<html>ok</html>".toByteArray(),
                "site/data.json" to "{\"version\":\"v1\"}".toByteArray(),
                "site/img/sheet_00.jpg" to png,
                "site/img/sheet_01.jpg" to jpg,
            )
        )
        val dest = File.createTempFile("seed", ".tmp").let { f ->
            f.delete(); File(f.parentFile, f.name).also { it.mkdirs() }
        }
        try {
            val copied = SiteSeed.copy(tree, SiteSeed.ASSET_ROOT, dest)

            assertEquals(4, copied)
            assertEquals("<html>ok</html>", File(dest, "index.html").readText())
            assertEquals("{\"version\":\"v1\"}", File(dest, "data.json").readText())
            assertTrue(File(dest, "img").isDirectory)
            assertTrue(png.contentEquals(File(dest, "img/sheet_00.jpg").readBytes()))
            assertTrue(jpg.contentEquals(File(dest, "img/sheet_01.jpg").readBytes()))
        } finally {
            dest.deleteRecursively()
        }
    }

    @Test
    fun `실제 preview 원본을 풀면 화면과 스프라이트 64장이 자리에 놓인다`() {
        // 시험 작업 폴더는 app 모듈이다: app → android → backend → posaeng-app 이므로 ../../../preview
        val preview = File("../../../preview")
        assumeTrue("preview 원본이 없어 건너뜀: ${preview.absolutePath}", preview.isDirectory)

        val dest = File.createTempFile("seed-preview", ".tmp").let { f ->
            f.delete(); File(f.parentFile, f.name)
        }
        try {
            val copied = SiteSeed.copy(DirTree(preview), SiteSeed.ASSET_ROOT, dest)
            val sheets = File(preview, "img").listFiles()?.count { it.name.endsWith(".jpg") } ?: 0
            val allFiles = preview.walkTopDown().count { it.isFile }

            assertTrue("index.html 이 있어야 한다", File(dest, "index.html").isFile)
            assertTrue("data.json 이 있어야 한다", File(dest, "data.json").isFile)
            assertEquals("원본의 모든 파일이 풀려야 한다", allFiles, copied)
            assertEquals(64, sheets)
            for (i in 0 until sheets) {
                val name = String.format("img/sheet_%02d.jpg", i)
                val f = File(dest, name)
                assertTrue("스프라이트가 빠졌다: $name", f.isFile && f.length() > 0)
            }
            assertTrue(
                "스프라이트는 미리보기 원본과 바이트가 같아야 한다",
                File(preview, "img/sheet_00.jpg").readBytes()
                    .contentEquals(File(dest, "img/sheet_00.jpg").readBytes())
            )
        } finally {
            dest.deleteRecursively()
        }
    }
}

package com.juhwan.posaeng

import android.content.Context
import android.widget.FrameLayout
import androidx.core.graphics.Insets
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
import androidx.test.core.app.ApplicationProvider
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

/**
 * 상단 가림(상태 표시줄) 수정의 핵심 로직을 기기 없이 확인한다 — Robolectric 이 안드로이드 프레임워크를
 * 흉내 내므로, 인셋을 직접 만들어 루트 뷰에 밀어 넣고 패딩이 그대로 잡히는지 본다.
 *
 *  1) 상태 표시줄 높이만큼 위를 비킨다 → 제목이 시계·배터리에 가리지 않는다
 *  2) 내비게이션 바 높이만큼 아래를 비킨다 → 배너·버튼이 제스처 바에 가리지 않는다
 *  3) 인셋이 바뀌어도(회전 등) 여백이 쌓이지 않고 다시 정해진다
 *  4) 키보드가 올라오면 그 높이만큼 아래를 비키고, 콜백으로 알린다
 *  5) 가로 화면 컷아웃(좌우)도 비킨다
 */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35])
class ScreenInsetsTest {

    private fun ctx(): Context = ApplicationProvider.getApplicationContext()

    private fun insets(
        statusTop: Int = 0,
        navBottom: Int = 0,
        cutoutLeft: Int = 0,
        cutoutRight: Int = 0,
        imeBottom: Int = 0,
    ): WindowInsetsCompat {
        val b = WindowInsetsCompat.Builder()
            .setInsets(
                WindowInsetsCompat.Type.systemBars(),
                Insets.of(0, statusTop, 0, navBottom)
            )
        if (cutoutLeft + cutoutRight > 0) {
            b.setInsets(
                WindowInsetsCompat.Type.displayCutout(),
                Insets.of(cutoutLeft, 0, cutoutRight, 0)
            )
        }
        if (imeBottom > 0) {
            b.setInsets(WindowInsetsCompat.Type.ime(), Insets.of(0, 0, 0, imeBottom))
        }
        return b.build()
    }

    @Test
    fun `상태 표시줄 높이만큼 루트 위쪽을 비킨다`() {
        val root = FrameLayout(ctx())
        ScreenInsets.attach(root)

        ViewCompat.dispatchApplyWindowInsets(root, insets(statusTop = 96, navBottom = 48))

        assertEquals("상태 표시줄(시계·배터리) 높이", 96, root.paddingTop)
        assertEquals("내비게이션 바 높이", 48, root.paddingBottom)
        assertEquals(0, root.paddingLeft)
        assertEquals(0, root.paddingRight)
    }

    @Test
    fun `인셋이 바뀌어도 여백이 쌓이지 않는다`() {
        val root = FrameLayout(ctx())
        ScreenInsets.attach(root)

        ViewCompat.dispatchApplyWindowInsets(root, insets(statusTop = 96, navBottom = 48))
        // 회전·시스템 바 숨김 등으로 인셋이 줄어들면 패딩도 줄어야 한다(더하면 안 된다)
        ViewCompat.dispatchApplyWindowInsets(root, insets(statusTop = 0, navBottom = 24))

        assertEquals(0, root.paddingTop)
        assertEquals(24, root.paddingBottom)
    }

    @Test
    fun `키보드가 올라오면 그 높이만큼 아래를 비키고 알린다`() {
        val root = FrameLayout(ctx())
        var imeUp: Boolean? = null
        ScreenInsets.attach(root) { imeUp = it }

        ViewCompat.dispatchApplyWindowInsets(root, insets(statusTop = 96, navBottom = 48, imeBottom = 800))

        assertEquals("키보드가 내비게이션 바보다 크면 키보드 높이만큼", 800, root.paddingBottom)
        assertEquals(true, imeUp)

        // 키보드가 내려가면 내비게이션 바 높이로 돌아오고 콜백도 false
        ViewCompat.dispatchApplyWindowInsets(root, insets(statusTop = 96, navBottom = 48))
        assertEquals(48, root.paddingBottom)
        assertEquals(false, imeUp)
    }

    @Test
    fun `가로 화면 컷아웃은 좌우로 비킨다`() {
        val root = FrameLayout(ctx())
        ScreenInsets.attach(root)

        ViewCompat.dispatchApplyWindowInsets(root, insets(statusTop = 72, cutoutLeft = 120, cutoutRight = 0))

        assertEquals(120, root.paddingLeft)
        assertEquals(72, root.paddingTop)
    }

    @Test
    fun `인셋이 없으면 여백도 없다`() {
        val root = FrameLayout(ctx())
        var imeUp: Boolean? = null
        ScreenInsets.attach(root) { imeUp = it }

        ViewCompat.dispatchApplyWindowInsets(root, insets())

        val p = ScreenInsets.paddingOf(insets())
        assertEquals(ScreenInsets.Padding(0, 0, 0, 0), p)
        assertEquals(0, p.vertical)
        assertEquals(0, p.horizontal)
        assertFalse(imeUp!!)
        assertEquals(0, root.paddingTop)
        assertTrue("아무것도 비키지 않는다", root.paddingBottom == 0)
    }
}

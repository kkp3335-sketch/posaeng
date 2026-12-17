package com.juhwan.posaeng

import android.content.Context
import android.view.View
import android.view.ViewGroup
import android.widget.FrameLayout
import android.widget.LinearLayout
import androidx.test.core.app.ApplicationProvider
import org.junit.Assert.assertEquals
import org.junit.Assert.assertSame
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

/**
 * 하단 가림(배너가 상품 상세 시트의 '확인' 버튼을 덮는 문제) 수정이 **구조**로 막혔는지 기기 없이 확인한다.
 *
 * 웹 화면의 상품 상세 시트는 `position:fixed; bottom:0` 이라 **웹뷰의 아래 끝**에 붙는다.
 * 배너가 웹뷰와 겹치는 구조라면 시트의 확인 버튼은 어떤 여백으로도 다시 가려질 수 있다.
 * 그래서 배너 자리가 웹뷰와 **다른 칸**에 있고, 화면을 위아래로 나눠 쓰는지 본다.
 *
 * (Robolectric 의 WebView 는 실제 측정을 하지 않아 스스로 0 크기가 되므로, 배치 계산은 웹뷰 자리에
 *  같은 LayoutParams 를 가진 평범한 뷰를 넣어 확인한다. 검사하는 것은 우리 레이아웃의 계산이다.)
 */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35])
class ScreenLayoutTest {

    private val width = 1080
    private val height = 1920
    private val bannerHeight = 150

    private fun ctx(): Context = ApplicationProvider.getApplicationContext()

    @Test
    fun `배너 자리는 웹뷰 아래 칸이고 화면 세로로 나눠 쓴다`() {
        val screen = ScreenLayout(ctx())

        // 배너는 웹뷰와 형제지만 다른 칸 — 웹뷰 안에 겹쳐 있지 않다
        assertSame("웹뷰는 세로 칸에 들어 있다", screen.column, screen.web.parent)
        assertSame("배너 자리도 세로 칸에 들어 있다", screen.column, screen.adHost.parent)
        assertEquals("배너 자리는 웹뷰 다음 칸", 1, screen.column.indexOfChild(screen.adHost))
        assertEquals(0, screen.column.indexOfChild(screen.web))
        assertEquals(LinearLayout.VERTICAL, screen.column.orientation)

        val webLp = screen.web.layoutParams as LinearLayout.LayoutParams
        assertEquals("웹뷰는 남는 높이를 다 쓴다(0dp + weight 1)", 0, webLp.height)
        assertEquals(1f, webLp.weight)
        assertEquals(ViewGroup.LayoutParams.MATCH_PARENT, webLp.width)

        val adLp = screen.adHost.layoutParams as LinearLayout.LayoutParams
        assertEquals("배너 자리 높이는 배너가 정한다", ViewGroup.LayoutParams.WRAP_CONTENT, adLp.height)
        assertEquals("배너 자리에 weight 를 주지 않는다", 0f, adLp.weight)
    }

    @Test
    fun `배너가 들어오면 웹뷰 끝이 배너 위에서 멈춘다`() {
        val screen = ScreenLayout(ctx())
        val banner = View(ctx())
        screen.addBanner(banner)
        (banner.layoutParams as FrameLayout.LayoutParams).height = bannerHeight
        replaceWebWithPlainView(screen)   // Robolectric WebView 는 측정을 못 한다 — 자리만 같은 뷰로

        layoutRoot(screen, padTop = 0, padBottom = 0)

        val web = screen.column.getChildAt(0)
        assertEquals("배너는 화면 맨 아래", height, screen.adHost.bottom)
        assertEquals("배너가 차지한 높이", bannerHeight, screen.adHost.height)
        assertEquals("웹뷰는 배너 자리를 뺀 높이", height - bannerHeight, web.height)
        assertEquals("웹뷰 아래 끝 = 배너 자리 위 끝 (겹침 0)", screen.adHost.top, web.bottom)
        assertEquals(0, web.top)
        assertEquals(bannerHeight, banner.height)
    }

    @Test
    fun `상태 표시줄 인셋이 잡히면 웹뷰도 배너도 그만큼 안으로 들어온다`() {
        val screen = ScreenLayout(ctx())
        val banner = View(ctx())
        screen.addBanner(banner)
        (banner.layoutParams as FrameLayout.LayoutParams).height = bannerHeight
        replaceWebWithPlainView(screen)

        // 실제로는 ScreenInsets 리스너가 루트 패딩을 채운다 — 같은 값(위 96 / 아래 48)을 직접 준다
        layoutRoot(screen, padTop = 96, padBottom = 48)

        val web = screen.column.getChildAt(0)
        assertEquals("세로 칸이 상태 표시줄 아래에서 시작", 96, screen.column.top)
        assertEquals("웹뷰 아래 끝 = 배너 위", screen.adHost.top, web.bottom)
        assertEquals("배너는 내비게이션 바 위에서 끝난다", height - 48, screen.column.bottom)
        assertEquals("배너 자리 아래 끝 = 세로 칸 아래 끝", screen.column.height, screen.adHost.bottom)
        assertEquals(height - 48 - 96, screen.column.height)
        assertEquals("웹뷰는 여백과 배너를 뺀 높이", height - 96 - 48 - bannerHeight, web.height)
        assertTrue(screen.adHost.top >= web.bottom)
    }

    @Test
    fun `배너가 없으면 웹뷰가 화면을 다 쓴다`() {
        val screen = ScreenLayout(ctx())
        replaceWebWithPlainView(screen)

        layoutRoot(screen, padTop = 0, padBottom = 0)

        val web = screen.column.getChildAt(0)
        assertEquals(height, web.height)
        assertEquals("빈 배너 자리는 높이 0", 0, screen.adHost.height)
        assertEquals(web.bottom, screen.adHost.top)
    }

    /** Robolectric 의 WebView 는 측정을 흉내 내지 않는다 — 같은 LayoutParams 의 평범한 뷰로 바꿔 계산만 본다. */
    private fun replaceWebWithPlainView(screen: ScreenLayout) {
        val lp = screen.web.layoutParams
        val index = screen.column.indexOfChild(screen.web)
        screen.column.removeViewAt(index)
        screen.column.addView(View(ctx()), index, lp)
    }

    private fun layoutRoot(screen: ScreenLayout, padTop: Int, padBottom: Int) {
        screen.root.setPadding(0, padTop, 0, padBottom)
        screen.root.measure(
            View.MeasureSpec.makeMeasureSpec(width, View.MeasureSpec.EXACTLY),
            View.MeasureSpec.makeMeasureSpec(height, View.MeasureSpec.EXACTLY)
        )
        screen.root.layout(0, 0, width, height)
    }
}

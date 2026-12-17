package com.juhwan.posaeng

import android.view.View
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat

/**
 * 상태 표시줄(시계·배터리)·내비게이션 바·화면 컷아웃·키보드가 차지하는 만큼 화면 안쪽으로 비켜 준다.
 *
 * 앱은 화면을 시스템 바 뒤까지 그린다(안드로이드 15 부터는 targetSdk 35 면 강제). 그래서 웹 화면을
 * 그냥 채우면 맨 위 제목이 상태 표시줄에, 맨 아래 버튼이 내비게이션 바에 가린다.
 * 테마·배경색은 그대로 두고 **콘텐츠만** 아래·옆으로 들여서 해결한다.
 *
 * 웹 쪽 env(safe-area-inset-top/bottom) 은 WebView 기본 설정에서 항상 0 이라 쓸 수 없다.
 */
object ScreenInsets {

    /** 인셋에서 '비켜 줄 여백'을 계산한다. 키보드가 올라와 있으면 그 높이만큼 아래를 더 비킨다. */
    fun paddingOf(insets: WindowInsetsCompat): Padding {
        val bars = insets.getInsets(
            WindowInsetsCompat.Type.systemBars() or WindowInsetsCompat.Type.displayCutout()
        )
        val ime = insets.getInsets(WindowInsetsCompat.Type.ime())
        return Padding(
            left = maxOf(bars.left, ime.left),
            top = bars.top,
            right = maxOf(bars.right, ime.right),
            bottom = maxOf(bars.bottom, ime.bottom),
        )
    }

    /** 키보드가 올라와 있는가(키보드 높이가 0 보다 크면 올라온 것으로 본다). */
    fun isImeVisible(insets: WindowInsetsCompat): Boolean =
        insets.getInsets(WindowInsetsCompat.Type.ime()).bottom > 0

    /**
     * 루트 뷰에 인셋 리스너를 붙인다. 인셋이 올 때마다 시스템 바 높이만큼만 패딩을 **다시 정한다**
     * (더하지 않는다 — 회전·키보드·바 숨김으로 인셋이 바뀌어도 여백이 쌓이지 않게).
     *
     * @param onImeChange 키보드가 올라오고 내려갈 때 알림(광고 배너를 잠시 숨기는 데 쓴다)
     */
    fun attach(root: View, onImeChange: (Boolean) -> Unit = {}) {
        ViewCompat.setOnApplyWindowInsetsListener(root) { view, windowInsets ->
            val p = paddingOf(windowInsets)
            view.setPadding(p.left, p.top, p.right, p.bottom)
            onImeChange(isImeVisible(windowInsets))
            windowInsets
        }
    }

    /** 비켜 줄 여백(픽셀). */
    data class Padding(val left: Int, val top: Int, val right: Int, val bottom: Int) {
        /** 세로 합 — 이만큼 화면 높이가 줄어든다. */
        val vertical: Int get() = top + bottom

        /** 가로 합 — 이만큼 화면 폭이 줄어든다. */
        val horizontal: Int get() = left + right
    }
}

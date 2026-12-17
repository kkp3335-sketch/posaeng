package com.juhwan.posaeng

import android.content.Context
import android.graphics.Color
import android.view.Gravity
import android.view.View
import android.view.ViewGroup.LayoutParams.MATCH_PARENT
import android.view.ViewGroup.LayoutParams.WRAP_CONTENT
import android.widget.Button
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.TextView
import android.webkit.WebView

/**
 * 앱 화면의 뼈대. 위아래로 **나눠서** 놓아 서로 겹치지 않는다.
 *
 * ```
 * root (FrameLayout — 시스템 바 인셋만큼 패딩, ScreenInsets)
 *  ├─ column (세로)
 *  │    ├─ web    : 남는 높이 전부(weight 1)
 *  │    └─ adHost : 광고 배너 자리. 높이는 배너가 정하고, 웹 화면의 **아래 칸**이다
 *  └─ status : 데이터를 여는 동안 덮는 화면
 * ```
 *
 * 1.0.1 까지는 배너를 루트에 겹쳐 얹고 웹뷰에 56dp 패딩을 줬는데, 웹뷰에서 `position:fixed`
 * 요소(상품 상세 바텀시트)는 그 패딩을 무시하고 웹뷰 끝에 붙는다. 그래서 시트의 '확인' 버튼이
 * 배너 뒤로 들어갔다. 배너를 웹뷰 바깥 칸으로 옮기면 시트는 배너 위에서 끝나므로 구조적으로
 * 겹칠 수가 없다.
 */
internal class ScreenLayout(context: Context) {

    companion object {
        /** 앱 배경(테마·웹 화면과 같은 크림색) — 시스템 바 뒤로 보이는 부분도 이 색이다. */
        const val BG = "#FFF7EF"

        const val WAIT_TEXT = "오늘의 행사 상품을 받아오는 중…"
        const val SEED_TEXT = "앱에 들어 있는 데이터를 여는 중…"
    }

    val root = FrameLayout(context)
    val column = LinearLayout(context)
    val web = WebView(context)
    val adHost = FrameLayout(context)
    val status = LinearLayout(context)
    val statusText = TextView(context)
    val retry = Button(context)

    init {
        val bg = Color.parseColor(BG)
        root.setBackgroundColor(bg)

        // 위: 웹 화면(남는 높이 전부) / 아래: 배너 자리(배너 높이만큼)
        column.orientation = LinearLayout.VERTICAL
        column.addView(web, LinearLayout.LayoutParams(MATCH_PARENT, 0, 1f))
        adHost.setBackgroundColor(bg)
        column.addView(adHost, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))
        root.addView(column, FrameLayout.LayoutParams(MATCH_PARENT, MATCH_PARENT))

        // 데이터를 처음 여는 동안 보여 줄 화면
        status.orientation = LinearLayout.VERTICAL
        status.gravity = Gravity.CENTER
        status.setBackgroundColor(bg)
        status.setPadding(48, 48, 48, 48)
        statusText.text = WAIT_TEXT
        statusText.setTextColor(Color.parseColor("#221B16"))
        statusText.textSize = 15f
        statusText.gravity = Gravity.CENTER
        retry.text = "다시 시도"
        retry.visibility = View.GONE
        status.addView(statusText)
        status.addView(retry)
        root.addView(status, FrameLayout.LayoutParams(MATCH_PARENT, MATCH_PARENT))
    }

    /** 웹 화면을 가리지 않게 배너 자리를 만들고, 그 안에 배너 뷰를 넣는다. */
    fun addBanner(banner: View): FrameLayout.LayoutParams {
        val lp = FrameLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT)
        adHost.addView(banner, lp)
        return lp
    }
}

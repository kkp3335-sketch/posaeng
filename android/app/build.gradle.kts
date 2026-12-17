import java.util.Properties

plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

// 설정은 gradle.properties 한 곳에 모아 둔다(광고 ID·데이터 주소 교체 지점).
val props = Properties().apply {
    val f = rootProject.file("gradle.properties")
    if (f.exists()) f.inputStream().use { load(it) }
}
fun prop(key: String, def: String): String = (props.getProperty(key) ?: def).trim().removeSurrounding("\"")

// ── 사이트 '씨앗' 번들 ──────────────────────────────────────────
// 서버(data.json 주소)가 아직 없어도 첫 화면이 열리도록, 미니앱/프리뷰 화면 전체를
// APK assets/site 로 넣는다. 원본은 ../../preview 하나뿐이라 여기서 복사해 온다.
// 서버가 살아나면 앱이 그 위에 최신 데이터를 덮으므로 씨앗은 출발점 역할만 한다.
val siteSource = rootProject.file("../../preview")

// assets 의 뿌리가 되는 폴더 — 그 아래 site/ 가 통째로 APK assets/site 가 된다.
val siteAssetsDir = layout.buildDirectory.dir("generated/siteAssets")

val bundleSite = tasks.register<Copy>("bundleSite") {
    group = "build"
    description = "preview 의 화면·데이터·스프라이트를 APK assets/site 로 넣는다"
    doFirst {
        if (!siteSource.isDirectory) {
            logger.warn("⚠️ 사이트 원본이 없습니다: ${siteSource.absolutePath} — 씨앗 없이 빌드합니다.")
        }
    }
    from(siteSource) {
        include("index.html", "data.json", "privacy.html")
        include("img/**")
    }
    into(siteAssetsDir.map { it.dir("site") })
}

// 단위 시험용 Robolectric 런타임(안드로이드 프레임워크 jar) — 미리 받아 build/robolectric-deps 에 둔다.
// (Robolectric 이 시험 도중 직접 내려받지 않게 해서, 네트워크가 막힌 PC 에서도 시험이 돌게 한다.)
val robolectricRuntime: Configuration by configurations.creating

dependencies {
    robolectricRuntime("org.robolectric:android-all-instrumented:15-robolectric-12650502-i7")
}

val fetchRobolectricRuntime = tasks.register<Copy>("fetchRobolectricRuntime") {
    group = "build"
    description = "Robolectric 이 쓰는 안드로이드 런타임 jar 를 미리 받아 둔다"
    from(robolectricRuntime)
    into(layout.buildDirectory.dir("robolectric-deps"))
}

tasks.withType<Test>().configureEach { dependsOn(fetchRobolectricRuntime) }

android {
    namespace = "com.juhwan.posaeng"
    compileSdk = 35

    // 첫 실행 씨앗(assets/site) — 위 bundleSite 가 만든 폴더를 assets 에 넣는다.
    sourceSets.getByName("main").assets.srcDir(siteAssetsDir)
    tasks.matching {
        (it.name.startsWith("merge") && it.name.endsWith("Assets")) || it.name.contains("lint", ignoreCase = true)
    }.configureEach { dependsOn(bundleSite) }

    defaultConfig {
        applicationId = "com.juhwan.posaeng"
        minSdk = 24
        targetSdk = 35
        versionCode = 3
        versionName = "1.0.2"

        // 앱이 데이터를 받아오는 주소와 애드몹 ID — 위 gradle.properties 가 유일한 설정 지점
        // (아래 기본값은 gradle.properties 가 없을 때만 쓰이는 안전망이라 같은 확정값을 둔다.)
        buildConfigField("String", "DATA_BASE_URL", "\"${prop("POSAENG_DATA_URL", "https://kkp3335-sketch.github.io/posaeng/")}\"")
        buildConfigField("String", "ADMOB_BANNER_UNIT_ID", "\"${prop("POSAENG_AD_UNIT", "ca-app-pub-6892791986749738/1087292208")}\"")
        manifestPlaceholders["admobAppId"] = prop("POSAENG_AD_APP_ID", "ca-app-pub-6892791986749738~6788184759")
    }

    buildFeatures {
        buildConfig = true
    }

    signingConfigs {
        create("release") {
            // 키스토어는 저장소에 넣지 않는다(.gitignore). 없으면 서명 없이 빌드된다.
            val ks = rootProject.file("keystore/posaeng-release.jks")
            val pass = System.getenv("POSAENG_STORE_PASS") ?: prop("POSAENG_STORE_PASS", "")
            if (ks.exists()) {
                storeFile = ks
                storePassword = pass
                keyAlias = System.getenv("POSAENG_KEY_ALIAS") ?: prop("POSAENG_KEY_ALIAS", "posaeng")
                keyPassword = System.getenv("POSAENG_KEY_PASS") ?: prop("POSAENG_KEY_PASS", pass)
            }
        }
    }

    buildTypes {
        release {
            // 난독화(R8)는 끄고 내보낸다 — 앱이 작아 얻는 것보다, 낮은 사양 PC 에서 빌드가
            // 메모리 부족으로 실패하는 위험이 크다. 켜고 싶으면 아래 두 줄을 true 로.
            isMinifyEnabled = false
            isShrinkResources = false
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"), "proguard-rules.pro")
            if (rootProject.file("keystore/posaeng-release.jks").exists()) {
                signingConfig = signingConfigs.getByName("release")
            }
        }
        debug {
            applicationIdSuffix = ".debug"
            versionNameSuffix = "-debug"
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions {
        jvmTarget = "17"
    }

    // 단위 시험에서도 진짜 assets(씨앗 사이트)와 프레임워크를 쓰기 위해
    testOptions {
        unitTests.isIncludeAndroidResources = true
        // Robolectric 이 안드로이드 런타임 jar 를 받아 두는 곳(기본값 user.home 이 비어 있는 환경 대비)
        val robolectricDeps = layout.buildDirectory.dir("robolectric-deps").get().asFile
        // 시험용 임시 폴더 — 시스템 /tmp 가 작은 환경(128MB tmpfs 등)에서도 돌게 build 아래를 쓴다.
        val testTmp = layout.buildDirectory.dir("tmp/unit-tests").get().asFile
        unitTests.all { t ->
            t.doFirst { testTmp.mkdirs() }
            t.systemProperty("robolectric.dependency.dir", robolectricDeps.absolutePath)
            t.systemProperty("java.io.tmpdir", testTmp.absolutePath)
        }
    }
}

dependencies {
    implementation("androidx.core:core-ktx:1.13.1")
    implementation("androidx.webkit:webkit:1.12.1")
    implementation("androidx.appcompat:appcompat:1.7.0")
    implementation("com.google.android.gms:play-services-ads:23.5.0")

    // 기기 없이 assets 풀기 로직만 돌려 보는 단위 시험 (app/src/test)
    testImplementation("junit:junit:4.13.2")
    // 진짜 AssetManager·WebViewAssetLoader 경로까지 기기 없이 확인
    testImplementation("org.robolectric:robolectric:4.14.1")
    testImplementation("androidx.test:core:1.6.1")
}

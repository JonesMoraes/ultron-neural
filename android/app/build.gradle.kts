plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

val frontendDist = rootProject.file("../frontend/dist")
val bundledFrontend = layout.buildDirectory.dir("generated/assets/ultronFrontend")
val bundleFrontend by tasks.registering(Copy::class) {
    from(frontendDist)
    from(rootProject.file("../ULTRON_SOUL.md"))
    into(bundledFrontend)
    doFirst {
        if (!frontendDist.resolve("index.html").isFile) {
            throw GradleException("Frontend não compilado. Execute 'npm run build' em frontend/ antes do build Android.")
        }
    }
}

android {
    namespace = "br.com.jonesmoraes.ultron"
    compileSdk = 35

    defaultConfig {
        applicationId = "br.com.jonesmoraes.ultron"
        minSdk = 26
        targetSdk = 35
        versionCode = 20803
        versionName = "2.8.3"
        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
    }

    buildTypes {
        release {
            isMinifyEnabled = true
            proguardFiles(
                getDefaultProguardFile("proguard-android-optimize.txt"),
                "proguard-rules.pro"
            )
        }
        debug {
            isMinifyEnabled = false
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions {
        jvmTarget = "17"
    }

    buildFeatures {
        buildConfig = true
    }

    sourceSets.getByName("main").assets.srcDir(bundledFrontend)
}

tasks.named("preBuild").configure {
    dependsOn(bundleFrontend)
}

dependencies {
    implementation("androidx.core:core-ktx:1.13.1")
    implementation("androidx.appcompat:appcompat:1.7.0")
    implementation("com.google.android.material:material:1.12.0")
    implementation("androidx.webkit:webkit:1.11.0")
    implementation("androidx.lifecycle:lifecycle-runtime-ktx:2.8.4")
    implementation("androidx.security:security-crypto:1.1.0-alpha06")
    implementation("com.squareup.okhttp3:okhttp:4.12.0")

    // QR Code scanner
    implementation("androidx.camera:camera-core:1.3.4")
    implementation("androidx.camera:camera-camera2:1.3.4")
    implementation("androidx.camera:camera-lifecycle:1.3.4")
    implementation("androidx.camera:camera-view:1.3.4")
    implementation("com.google.mlkit:barcode-scanning:17.3.0")

    testImplementation("junit:junit:4.13.2")
    testImplementation("org.json:json:20240303")
    androidTestImplementation("androidx.test.ext:junit:1.2.1")
    androidTestImplementation("androidx.test.espresso:espresso-core:3.6.1")
}

Plugins {
    alias(libs.plugins.multiplatform).apply(false)
    alias(libs.plugins.android.library).apply(false)
    alias(libs.plugins.compose.compiler) apply false
    alias(libs.plugins.compose.multiplatform) apply false
    alias(libs.plugins.jetbrains.kotlin.android) apply false
    alias(libs.plugins.paparazzi) apply false
    alias(libs.plugins.android.application) apply false
    alias(libs.plugins.android.test) apply false
    alias(libs.plugins.dokka) apply false
    alias(libs.plugins.poko) apply false
    alias(libs.plugins.spotless)
}

spotless {
    kotlin {
        target("**/*.kt")
        targetExclude("**/build/**", "**/com/composables/**")
        ktlint("1.5.0")
            .setEditorConfigPath("$rootDir/.editorconfig")
            .editorConfigOverride(
                mapOf(
                    "ktlint_function_naming_ignore_when_annotated_with" to "Composable",
                    "ktlint_standard_filename" to "disabled",
                ),
            )
        trimTrailingWhitespace()
        endWithNewline()
    }
    kotlinGradle {
        target("**/*.gradle.kts")
        targetExclude("**/build/**")
        ktlint("1.5.0")
        trimTrailingWhitespace()
        endWithNewline()
    }
}

// ─── Verification entry point ───────────────────────────────────────────────────────────────────
// `./gradlew verifyAll` runs every check CI runs. scripts/verify.sh calls the same task and narrows
// it with -Pcamerak.verify.modules=<a,b> and -Pcamerak.verify.targets=<desktop,android,ios,
// screenshots,lint,sample>; with neither property set, everything runs.

val libraryModules =
    listOf(
        "cameraK-core",
        "cameraK",
        "ImageSaverPlugin",
        "qrScannerPlugin",
        "ocrPlugin",
        "analyzerPlugin",
    )
// Published modules that are not libraries: test fixtures, which apps add to test source sets only.
// Every gate that holds a published module reads publishedModules, so a fixture module is held to all
// of them; checkTestOnlyDependencies names the one exception.
val testFixtureModules = listOf("cameraK-testing")
val publishedModules = libraryModules + testFixtureModules

// Published modules that are a resource jar: java-library, no Kotlin. They take the coordinates, the BOM,
// the publish step and the POM checks, and none of the Kotlin, Android, ABI or classpath gates, which read
// publishedModules. ocrTessdata is camerak-ocr-tessdata-eng, Tesseract's English model for desktop OCR.
val resourceModules = listOf("ocrTessdata")
val screenshotModule = "cameraKScreenshotTests"

// Every check the lint target runs is a task in this group, in any project: verifyAll runs them all,
// and writes their paths for scripts/verify_report.py to require. Adding a check means registering
// it in this group and nothing else. Modules read it as rootProject.extra["lintGroup"].
val lintGroup = "camerak lint"
extra["lintGroup"] = lintGroup

tasks.named("spotlessCheck") { group = lintGroup }

val bomModule = "camerak-bom"

// The published modules' shared setup (targets, Java 17, explicit API mode, the ABI check, the SDK levels,
// Dokka, publishing) is build-logic's convention plugins: camerak.kmp-library and camerak.publish
// (scripts/check_repo_policy.py module_build_files_use_convention_plugins).

// The artifact id a module publishes, from its own gradle.properties, where vanniktech reads it.
fun pomArtifactId(module: String): String =
    java.util
        .Properties()
        .apply {
            layout.projectDirectory
                .file("$module/gradle.properties")
                .asFile
                .reader()
                .use(::load)
        }.getProperty("POM_ARTIFACT_ID")
        .orEmpty()

// The libraries ship only bytedeco's Java bindings. Whatever runs them here (desktop tests, the
// Sample) adds the natives for this machine, under JavaCPP's platform name, as
// compose.desktop.currentOs does for Skiko. Modules read it as rootProject.extra["javacppPlatform"].
extra["javacppPlatform"] =
    run {
        val os = System.getProperty("os.name").lowercase()
        val family =
            when {
                os.startsWith("mac") -> "macosx"
                os.startsWith("windows") -> "windows"
                os.startsWith("linux") -> "linux"
                else -> throw GradleException("No bytedeco natives for os.name '$os'")
            }
        val arch =
            when (val name = System.getProperty("os.arch")) {
                "aarch64", "arm64" -> "arm64"
                "amd64", "x86_64" -> "x86_64"
                else -> throw GradleException("No bytedeco natives for os.arch '$name'")
            }
        "$family-$arch"
    }

// One version and group for every published module, from gradle.properties (vanniktech reads the
// same keys for the published coordinates). Nothing publishes under LEGACY_GROUP, the 1.x group.
subprojects {
    if (name in publishedModules + resourceModules || name == bomModule) {
        group = providers.gradleProperty("GROUP").get()
        version = providers.gradleProperty("VERSION_NAME").get()
    }
}

// The BOM constrains every published library, so consumers can declare
// platform("dev.kashifmehmood:camerak-bom:<version>") and leave the versions off the rest.
project(":$bomModule") {
    plugins.withId("java-platform") {
        dependencies {
            constraints {
                (publishedModules + resourceModules).forEach { add("api", project(":$it")) }
            }
        }
    }
}
// The publish step of scripts/verify.sh --full: every published module and the BOM publish, unsigned, to a scratch repository under build/verify, and verify_report.py checks
// that every coordinate in publishedCoordinatesFile is there. Compiling the tests never builds what a
// release uploads (the metadata compilations behind each root artifact), so only publishing shows it.
val verifyPublishRepository = providers.gradleProperty("camerak.verify.publishRepo").orNull
// Gradle names the publish task after the repository: publishAllPublicationsToVerifyScratchRepository.
val verifyPublishRepositoryName = "verifyScratch"
val publishedCoordinatesFile = layout.buildDirectory.file("verify/published-coordinates.json")
val publishingProjects =
    (publishedModules + resourceModules).map { ":$it" } + ":$bomModule"

// UploadLibToCentral.yml runs publishLibraries: one Central Portal deployment of everything under GROUP.
val centralPublishTask = "publishAllPublicationsToMavenCentralRepository"

fun publishingProjectsIn(groupProperty: String): List<String> =
    providers.gradleProperty(groupProperty).get().let { wanted ->
        publishingProjects.filter { project(it).group.toString() == wanted }
    }

val unreleasedProjects = publishingProjects - publishingProjectsIn("GROUP")
require(unreleasedProjects.isEmpty()) {
    "$unreleasedProjects do not publish under GROUP, so no release task uploads them"
}
tasks.register("publishLibraries") {
    group = "publishing"
    description = "Publishes the libraries, the resource jars and the BOM, everything under GROUP, to Maven Central"
    dependsOn(publishingProjectsIn("GROUP").map { "$it:$centralPublishTask" })
}

if (verifyPublishRepository != null) {
    publishingProjects.forEach { path ->
        project(path).plugins.withId("maven-publish") {
            project(path).extensions.configure<PublishingExtension> {
                repositories.maven {
                    name = verifyPublishRepositoryName
                    url = uri(verifyPublishRepository)
                }
            }
        }
    }
}

// What the publish step must find: each published module's root artifact, each resource module's root
// artifact and the BOM's root. Each module's
// Kotlin targets (lowercased, as the Kotlin plugin names the variant's artifact id) are listed so
// verify_report.py can compare them with its own fixed list of variants, which is what it requires; the
// resource artifacts are listed so it can compare them with its RESOURCE_ARTIFACTS.
fun expectedPublishedCoordinates(): Map<String, Any> {
    val modules =
        publishedModules.associate { module ->
            val targets =
                project(":$module")
                    .extensions
                    .getByType<org.jetbrains.kotlin.gradle.dsl.KotlinMultiplatformExtension>()
                    .targets
                    .filterNot { it.platformType == org.jetbrains.kotlin.gradle.plugin.KotlinPlatformType.common }
                    .map { it.name.lowercase() }
                    .sorted()
            pomArtifactId(module) to targets
        }
    return mapOf(
        "group" to providers.gradleProperty("GROUP").get(),
        "version" to providers.gradleProperty("VERSION_NAME").get(),
        "modules" to modules,
        "resourceArtifacts" to resourceModules.map(::pomArtifactId),
        "bom" to pomArtifactId(bomModule),
    )
}

val allVerifyTargets = listOf("desktop", "android", "ios", "screenshots", "lint", "sample")

fun csvProperty(name: String): List<String>? =
    providers
        .gradleProperty(name)
        .orNull
        ?.split(',')
        ?.map(String::trim)
        ?.filter(String::isNotEmpty)

val verifyModules = csvProperty("camerak.verify.modules") ?: publishedModules
(verifyModules - publishedModules).let { unknown ->
    require(unknown.isEmpty()) { "Unknown module(s) $unknown; expected one of $publishedModules" }
}

// Screenshots exist only for cameraK, and the Sample build depends on every module, so those two
// targets do not apply to a narrower module set. Asking for one anyway is an error rather than a
// verifyAll with nothing to run.
fun targetApplies(target: String): Boolean =
    when (target) {
        "screenshots" -> "cameraK" in verifyModules
        "sample" -> verifyModules.containsAll(libraryModules)
        else -> true
    }

val verifyTargets = csvProperty("camerak.verify.targets") ?: allVerifyTargets.filter(::targetApplies)
val recordScreenshots = providers.gradleProperty("camerak.recordScreenshots").orNull.toBoolean()

(verifyTargets - allVerifyTargets).let { unknown ->
    require(unknown.isEmpty()) { "Unknown target(s) $unknown; expected one of $allVerifyTargets" }
}
verifyTargets.filterNot(::targetApplies).let { inapplicable ->
    require(inapplicable.isEmpty()) {
        "Target(s) $inapplicable do not apply to module(s) $verifyModules: screenshots needs cameraK, " +
            "sample needs every module"
    }
}

// A test task that is UP-TO-DATE or FROM-CACHE leaves old result files behind, and the report
// would count tests that did not run in this invocation. verify.sh sets this so every requested
// test task executes.
if (providers.gradleProperty("camerak.verify.rerunTests").orNull.toBoolean()) {
    subprojects {
        tasks.withType<AbstractTestTask>().configureEach {
            outputs.upToDateWhen { false }
            outputs.cacheIf { false }
        }
    }
}

// kotlinx-coroutines-test on a consumer's runtime classpath hijacks Dispatchers.Main (#165).
// This fails the build if it, or any other test library, reaches what a published variant gives
// consumers: the desktop and Android runtime classpaths (debug too, though only release is published)
// and the klibs every iOS target compiles against.
val coroutinesTestModule = Regex("""^org\.jetbrains\.kotlinx:kotlinx-coroutines-test""")
val testOnlyModules =
    listOf(
        coroutinesTestModule,
        Regex("""^org\.jetbrains\.kotlin:kotlin-test"""),
        Regex("""^junit:junit$"""),
        Regex("""^org\.junit(\.[^:]+)?:"""),
        Regex("""^org\.robolectric:"""),
        Regex("""^androidx\.test(\.[^:]+)?:"""),
        Regex("""^app\.cash\.paparazzi:"""),
    )
val publishedGraphs =
    listOf(
        "desktopRuntimeClasspath",
        "releaseRuntimeClasspath",
        "debugRuntimeClasspath",
        "iosArm64CompileKlibraries",
        "iosSimulatorArm64CompileKlibraries",
    )
subprojects {
    if (name !in publishedModules) return@subprojects
    val moduleName = name
    val components =
        publishedGraphs.associateWith { configurationName ->
            provider {
                configurations
                    .getByName(configurationName)
                    .incoming.resolutionResult.allComponents
                    .mapNotNull { it.moduleVersion }
                    .map { "${it.group}:${it.name}" }
            }
        }
    tasks.register("checkTestOnlyDependencies") {
        group = "verification"
        description = "Fails if a test library is on a classpath a published variant hands to consumers"
        doLast {
            val leaks = testOnlyLeaks(moduleName, components.mapValues { (_, graph) -> graph.get() })
            check(leaks.isEmpty()) { "Test-only libraries on a published classpath:\n" + leaks.joinToString("\n") }
        }
    }
}

// What a published library hands consumers. Desktop apps get the bytedeco Java bindings a library
// imports and choose their own natives: a *-platform umbrella or a native classifier jar would ship
// every OS's binaries to every app. ocrPlugin alone imports Tesseract and Leptonica.
val nativeClassifierJar = Regex("""-(linux|macosx|windows|android|ios)-[a-z0-9_]+\.jar$""")
val coreBytedecoBindings = setOf("javacv", "javacpp", "ffmpeg", "videoinput")
val bytedecoBindings =
    publishedModules.associateWith {
        if (it == "ocrPlugin") coreBytedecoBindings + setOf("tesseract", "leptonica") else coreBytedecoBindings
    }

// Consumers compile against what a library declares api. Core's public signatures expose javacv's
// FrameGrabber, whose Frame is built on javacpp; no public signature exposes FFmpeg or videoInput.
// camerak and camerak-testing reach javacv only through api(project(":cameraK-core")).
val exportedBytedeco = mapOf("cameraK-core" to setOf("javacv", "javacpp"))

// The artifacts camerak-core may not hand consumers: Compose, and the AndroidX libraries that exist
// for it. Compose UI lives in camerak.
val composeArtifacts =
    listOf(
        Regex("""^androidx\.compose\."""),
        Regex("""^org\.jetbrains\.compose\."""),
        Regex("""^org\.jetbrains\.skiko:"""),
        Regex("""^androidx\.activity:activity-compose$"""),
        Regex("""^(org\.jetbrains\.)?androidx\.lifecycle:lifecycle-[a-z-]*compose"""),
        Regex("""^androidx\.camera:camera-compose$"""),
        Regex("""^androidx\.camera\.viewfinder:viewfinder-compose$"""),
    )

data class ClasspathRule(
    val module: String,
    val configurations: List<String>,
    val forbidden: Regex,
    val reason: String,
)

// The rules 1.x held cameraK to. camerak's graph contains camerak-core's, and it may not add these either.
fun coreClasspathRules(module: String) =
    listOf(
        ClasspathRule(module, publishedGraphs, Regex("""^io\.coil-kt"""), "core imports no Coil"),
        ClasspathRule(module, publishedGraphs, Regex("""^io\.ktor:"""), "core imports no Ktor"),
        ClasspathRule(
            module,
            publishedGraphs,
            Regex("""^com\.google\.zxing:"""),
            "core imports no ZXing; qrScannerPlugin declares the ZXing it uses",
        ),
        ClasspathRule(
            module,
            publishedGraphs,
            Regex("""^androidx\.camera:camera-extensions$"""),
            "core imports no androidx.camera.extensions",
        ),
        ClasspathRule(
            module,
            publishedGraphs,
            Regex("""^co\.touchlab:kermit"""),
            "CameraK logs through CameraKLogger",
        ),
    )

val forbiddenOnPublishedClasspath =
    listOf(
        ClasspathRule(
            "analyzerPlugin",
            listOf("releaseRuntimeClasspath"),
            Regex("""^com\.google\.mlkit:"""),
            "analyzerPlugin imports no ML Kit",
        ),
        ClasspathRule(
            "qrScannerPlugin",
            listOf("desktopRuntimeClasspath"),
            Regex("""^com\.google\.zxing:javase$"""),
            "the desktop scanner reads luminance through zxing core; javase is test-only",
        ),
    ) + coreClasspathRules("cameraK-core") + coreClasspathRules("cameraK") +
        composeArtifacts.map {
            ClasspathRule("cameraK-core", publishedGraphs, it, "camerak-core is Compose-free; Compose UI is in camerak")
        } +
        // camerak-testing exports kotlinx-coroutines-test, which takes over Dispatchers.Main in any app
        // whose runtime classpath it reaches (#165), so no other published module may depend on it.
        (publishedModules - testFixtureModules).map {
            ClasspathRule(
                it,
                publishedGraphs,
                Regex(
                    "^${Regex.escape(providers.gradleProperty("GROUP").get())}:camerak-testing$",
                    RegexOption.IGNORE_CASE,
                ),
                "camerak-testing is for test source sets only",
            )
        }

// Consumers compile against every dependency a library declares api, so api is only for libraries
// whose types its public signatures expose. A rule names a library (null for every library) and a
// dependency that must not be on its JVM or Android *ApiElements configurations. Only there does the
// scope matter: the Kotlin Gradle plugin puts implementation dependencies on the Kotlin/Native and
// metadata ApiElements too, because a klib's dependencies are needed to compile against it.
data class ApiExportRule(
    val module: String?,
    val forbidden: Regex,
    val reason: String,
)

val jvmApiElements = setOf("desktopApiElements", "releaseApiElements", "debugApiElements")

val forbiddenApiExports =
    listOf(
        ApiExportRule(
            "cameraK",
            Regex("""^androidx\.activity:activity-compose$"""),
            "only camerak's 1.x permission launcher uses activity-compose",
        ),
        ApiExportRule(
            "cameraK-core",
            Regex("""^androidx\.startup:startup-runtime$"""),
            "CameraK uses no androidx.startup; apps that need it declare it",
        ),
        ApiExportRule(
            "cameraK",
            Regex("""^androidx\.startup:startup-runtime$"""),
            "CameraK uses no androidx.startup; apps that need it declare it",
        ),
        ApiExportRule(
            null,
            Regex("""^org\.jetbrains\.kotlinx:atomicfu$"""),
            "concurrency utilities are never api and no public signature exposes an atomicfu type",
        ),
    )

subprojects {
    if (name !in publishedModules) return@subprojects
    val moduleName = name
    val components =
        publishedGraphs.associateWith { configurationName ->
            provider {
                configurations
                    .getByName(configurationName)
                    .incoming.resolutionResult.allComponents
                    .mapNotNull { it.moduleVersion }
                    .map { "${it.group}:${it.name}" }
            }
        }
    val desktopArtifacts =
        provider {
            configurations
                .getByName("desktopRuntimeClasspath")
                .incoming
                .artifactView { componentFilter { it is ModuleComponentIdentifier } }
                .artifacts.artifacts
                .map { it.file }
        }
    val desktopApiBytedeco =
        provider {
            configurations
                .getByName("desktopApiElements")
                .allDependencies
                .filter { it.group == "org.bytedeco" }
                .map { it.name }
        }
    val apiExports =
        provider {
            configurations
                .filter { it.isCanBeConsumed && it.name in jvmApiElements }
                .associate { configuration ->
                    configuration.name to configuration.allDependencies.map { "${it.group}:${it.name}" }
                }
        }
    tasks.register("checkPublishedClasspath") {
        group = "verification"
        description = "Fails if this library hands consumers natives, um

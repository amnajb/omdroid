package com.phoshdroid.app.settings

import android.content.Context
import android.content.Intent
import android.net.Uri

/**
 * The Android apps the guest may ask the host to open, by a fixed key.
 *
 * The request mailbox ([AndroidControlRequests]) never carries a package name, an intent or a URL
 * from the guest: the guest sends `app-<key>` and everything else comes from this table. The keys
 * are the gaming apps that do on Android what the guest cannot (hardware video decode, a paired
 * controller, x86 game streaming); the guest's `omdroid-gaming android-app <key>` is the caller.
 *
 * A key resolves to the first installed package of its list. When none is installed the fallback
 * is the first package's store page, or the service's own web page where the service is a web app
 * on Android. The host publishes [keys] to `<bridge>/apps` so a guest can tell this build from an
 * older one that would drop the request silently.
 */
object AndroidApps {
    const val PREFIX = "app-"
    const val CAPABILITY_FILE = "apps"

    data class Target(
        val packages: List<String>,
        val web: String? = null,
    )

    val targets: Map<String, Target> =
        linkedMapOf(
            "geforce-now" to Target(listOf("com.nvidia.geforcenow")),
            "xbox" to
                Target(
                    listOf("com.gamepass", "com.gamepass.beta", "com.microsoft.xboxone.smartglass"),
                    "https://www.xbox.com/play",
                ),
            "luna" to Target(emptyList(), "https://luna.amazon.com/"),
            "boosteroid" to Target(emptyList(), "https://cloud.boosteroid.com/"),
            "steam-link" to Target(listOf("com.valvesoftware.steamlink")),
            "moonlight" to Target(listOf("com.limelight", "com.limelight.noir")),
            "retroarch" to Target(listOf("com.retroarch.aarch64", "com.retroarch", "com.retroarch.ra32")),
            "windows-games" to Target(listOf("com.winlator"), "https://github.com/brunodev85/winlator/releases"),
        )

    val keys: Set<String> get() = targets.keys

    /** The key of a mailbox request, or null when the text is not a known `app-<key>`. */
    fun key(request: String): String? = request.removePrefix(PREFIX).takeIf { request.startsWith(PREFIX) && it in targets }

    /** One key per line, the body of the capability file. */
    fun capabilities(): String = keys.joinToString(separator = "\n", postfix = "\n")

    /**
     * What to start for [key]: the installed app, else the web page, else the store page.
     * [launchIntent] is `PackageManager.getLaunchIntentForPackage`; it is a parameter so the
     * choice can be tested without a device. The manifest's `<queries>` lists every package here,
     * which is what lets that lookup see them on Android 11 and later.
     */
    fun choose(
        key: String,
        launchIntent: (String) -> Intent?,
    ): Choice? {
        val target = targets[key] ?: return null
        for (name in target.packages) {
            launchIntent(name)?.let { return Choice.App(name, it) }
        }
        target.web?.let { return Choice.Link(it) }
        return target.packages.firstOrNull()?.let { Choice.Link("market://details?id=$it") }
    }

    sealed interface Choice {
        data class App(val packageName: String, val intent: Intent) : Choice

        data class Link(val uri: String) : Choice
    }

    fun intent(
        context: Context,
        key: String,
    ): Intent? =
        when (val choice = choose(key) { context.packageManager.getLaunchIntentForPackage(it) }) {
            is Choice.App -> choice.intent
            is Choice.Link -> Intent(Intent.ACTION_VIEW, Uri.parse(choice.uri))
            null -> null
        }?.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
}

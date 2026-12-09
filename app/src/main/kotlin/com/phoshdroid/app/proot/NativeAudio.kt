package com.phoshdroid.app.proot

import java.io.File

/**
 * One native Android audio output owned by the guest service, at unity gain.
 *
 * Idle cost (docs/fork/performance.md). Termux's `module-aaudio-sink` keeps its AAudio stream
 * running while the sink is idle and renders silence into it, and its default performance mode
 * is low latency: on the Pad 7 that callback thread ("AudioTrack") burned 75-80 % of a core
 * with nothing playing. `pm=1` asks for AAUDIO_PERFORMANCE_MODE_POWER_SAVING (the module adds
 * the value to AAUDIO_PERFORMANCE_MODE_NONE), which uses the deep buffer and wakes far less
 * often, at the price of some output latency that a desktop does not notice.
 *
 * `module-suspend-on-idle` is deliberately NOT loaded: suspending this sink calls
 * `AAudioStream_close()` on the sink thread while the data callback is blocked waiting for that
 * same thread, and the server deadlocks (seen on the device). The module's `no_close_hack` avoids
 * the close but opens a new stream on every resume without closing the old one.
 *
 * The server is restarted when it exits on its own ([RestartBudget]), so a server that had to be
 * killed comes back without a session restart.
 */
class NativeAudio(
    private val prefix: File,
    private val directory: File,
    private val budget: RestartBudget = RestartBudget(),
    private val log: (String) -> Unit,
) {
    private var process: Process? = null
    private var restartThread: Thread? = null
    @Volatile private var stopped = false

    @Synchronized fun start() {
        stopped = false
        restartThread?.interrupt()
        restartThread = null
        launch()
    }

    @Synchronized private fun launch() {
        if (stopped || process?.isAlive == true) return
        val binary = File(prefix, "bin/pulseaudio")
        if (!binary.isFile) {
            log("audio: bundled pulseaudio is missing")
            return
        }
        // Outside the guest's shared /tmp: its symlinks cannot redirect host log/state writes.
        val runtime = File(directory, "run").apply { mkdirs() }
        val state = File(directory, "state").apply { mkdirs() }
        val config = File(directory, "config").apply { mkdirs() }
        File(config, "pulse").mkdirs()
        try {
            val child = ProcessBuilder(command(prefix, binary))
                .redirectErrorStream(true).redirectOutput(File(directory, "server.log")).apply {
                    environment().putAll(mapOf(
                        "LD_LIBRARY_PATH" to "${prefix.absolutePath}/lib",
                        "PULSE_RUNTIME_PATH" to runtime.absolutePath,
                        "PULSE_STATE_PATH" to state.absolutePath,
                        "PULSE_CONFIG_PATH" to config.absolutePath,
                        "XDG_CONFIG_HOME" to config.absolutePath,
                        "TMPDIR" to "${prefix.absolutePath}/tmp",
                    ))
                }.start()
            process = child
            Thread({
                val code = child.waitFor()
                log("audio: native output exited ($code)")
                onExit(child)
            }, "NativeAudioMonitor").apply { isDaemon = true; start() }
            log("audio: started native Android output")
        } catch (error: Exception) {
            log("audio: could not start native output: ${error.message}")
        }
    }

    private fun onExit(child: Process) {
        synchronized(this) {
            if (stopped || process !== child) return
            process = null
        }
        val delay = budget.next(System.nanoTime() / 1_000_000L)
        if (delay == null) {
            log("audio: native output exited too often; not restarting until the next session")
            return
        }
        val thread = Thread({
            try {
                Thread.sleep(delay)
            } catch (_: InterruptedException) {
                return@Thread
            }
            if (stopped) return@Thread
            log("audio: restarting native output")
            launch()
        }, "NativeAudioRestart").apply { isDaemon = true }
        synchronized(this) {
            if (stopped || process?.isAlive == true) return
            restartThread = thread
        }
        thread.start()
    }

    @Synchronized fun stop() {
        stopped = true
        restartThread?.interrupt()
        restartThread = null
        val child = process ?: return
        process = null
        ProcessStop.stopAsync("NativeAudioStop", JavaProcessStoppable(child), 1000, 1000) {
            log("audio: native output stopped ($it)")
        }
    }

    companion object {
        /** AAUDIO_PERFORMANCE_MODE_POWER_SAVING, as the module's offset from ..._NONE. */
        const val PERFORMANCE_MODE_POWER_SAVING = 1

        fun command(prefix: File, binary: File): List<String> = listOf(
            "/system/bin/linker64", binary.absolutePath,
            "-n", "--daemonize=no", "--fail=yes", "--use-pid-file=no",
            "--exit-idle-time=-1", "--disable-shm=yes", "--enable-memfd=no",
            "--dl-search-path=${prefix.absolutePath}/lib/pulseaudio/modules",
            "--load=module-aaudio-sink pm=$PERFORMANCE_MODE_POWER_SAVING",
            "--load=module-native-protocol-tcp listen=127.0.0.1 port=4715 auth-ip-acl=127.0.0.1",
        )
    }
}

/**
 * How often an audio server that exits on its own is started again: at most [max] restarts in any
 * [windowMs], each after [delayMs]. Returns the delay, or null once the window is used up.
 */
class RestartBudget(
    private val max: Int = 3,
    private val windowMs: Long = 5 * 60_000L,
    private val delayMs: Long = 2_000L,
) {
    private val restarts = ArrayDeque<Long>()

    @Synchronized fun next(now: Long): Long? {
        while (restarts.isNotEmpty() && now - restarts.first() >= windowMs) restarts.removeFirst()
        if (restarts.size >= max) return null
        restarts.addLast(now)
        return delayMs
    }
}

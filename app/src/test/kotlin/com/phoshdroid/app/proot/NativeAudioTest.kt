package com.phoshdroid.app.proot

import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertFalse
import org.junit.jupiter.api.Assertions.assertNull
import org.junit.jupiter.api.Assertions.assertTrue
import org.junit.jupiter.api.Test
import java.io.File

/** The host audio server's command line and its restart budget (docs/fork/performance.md). */
class NativeAudioTest {
    private val prefix = File("/data/user/0/app/files/usr")
    private val cmd = NativeAudio.command(prefix, File(prefix, "bin/pulseaudio"))

    @Test
    fun `the AAudio sink asks for the power-saving mode`() {
        assertTrue("--load=module-aaudio-sink pm=1" in cmd, cmd.toString())
    }

    @Test
    fun `suspend-on-idle stays off because it deadlocks this sink`() {
        assertFalse(cmd.any { "suspend-on-idle" in it }, cmd.toString())
        assertFalse(cmd.any { "no_close_hack" in it }, cmd.toString())
    }

    @Test
    fun `the guest still reaches the server on the loopback port`() {
        assertEquals(
            "--load=module-native-protocol-tcp listen=127.0.0.1 port=4715 auth-ip-acl=127.0.0.1",
            cmd.last(),
        )
        assertEquals("/system/bin/linker64", cmd.first())
    }

    @Test
    fun `restarts are bounded per window and come back after it`() {
        val budget = RestartBudget(max = 3, windowMs = 1000, delayMs = 50)
        assertEquals(50L, budget.next(0))
        assertEquals(50L, budget.next(10))
        assertEquals(50L, budget.next(20))
        assertNull(budget.next(30))
        assertNull(budget.next(999))
        assertEquals(50L, budget.next(1000))
    }
}

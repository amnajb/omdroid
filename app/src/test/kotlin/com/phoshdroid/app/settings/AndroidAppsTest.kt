package com.phoshdroid.app.settings

import org.junit.jupiter.api.Assertions.*
import org.junit.jupiter.api.Test

class AndroidAppsTest {
    @Test fun `only fixed app keys are requests`() {
        assertEquals("geforce-now", AndroidApps.key("app-geforce-now"))
        assertEquals("app-steam-link", AndroidControlRequests.parse("app-steam-link\n"))
        for (input in listOf("app-", "app-com.evil.app", "geforce-now", "app-xbox extra", "app-../xbox")) {
            assertNull(AndroidApps.key(input))
            assertNull(AndroidControlRequests.parse(input))
        }
    }

    @Test fun `every key fits the mailbox and is published`() {
        for (key in AndroidApps.keys) {
            assertTrue((AndroidApps.PREFIX + key).length <= AndroidControlRequests.MAX_BYTES - 1, key)
        }
        assertEquals(AndroidApps.keys.toList(), AndroidApps.capabilities().trim().lines())
    }

    @Test fun `without an installed app the choice is the web page or the store page`() {
        assertEquals(AndroidApps.Choice.Link("https://www.xbox.com/play"), AndroidApps.choose("xbox") { null })
        assertEquals(
            AndroidApps.Choice.Link("market://details?id=com.valvesoftware.steamlink"),
            AndroidApps.choose("steam-link") { null },
        )
        assertNull(AndroidApps.choose("unknown") { null })
    }
}

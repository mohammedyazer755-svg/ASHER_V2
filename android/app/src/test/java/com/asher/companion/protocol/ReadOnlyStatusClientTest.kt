package com.asher.companion.protocol

import com.asher.companion.security.PermissionPolicy
import org.junit.Test

class ReadOnlyStatusClientTest {
    @Test(expected = SecurityException::class)
    fun unpairedStatusNeverReachesTransport() {
        val transport = object : StatusTransport {
            override fun exchange(encryptedFrame: ByteArray): ByteArray =
                throw AssertionError("Unpaired request reached transport")
        }
        ReadOnlyStatusClient(SecureChannel(ByteArray(32), "fixture"), transport,
            PermissionPolicy(), paired = { false }).refresh()
    }
}

package com.asher.companion.protocol

import com.asher.companion.security.AuthorizationContext
import com.asher.companion.security.CompanionCapability
import com.asher.companion.security.PermissionPolicy
import org.json.JSONObject

/** The host must supply verified TLS 1.3 with the locally approved PC identity.
 * No socket, background service or arbitrary command is supplied by this slice.
 */
interface StatusTransport {
    fun exchange(encryptedFrame: ByteArray): ByteArray
}

data class RemoteTaskStatus(val id: String, val status: String, val dryRun: Boolean)
data class RemoteStatus(val state: String, val jobs: List<RemoteTaskStatus>)

class ReadOnlyStatusClient(
    private val channel: SecureChannel,
    private val transport: StatusTransport,
    private val policy: PermissionPolicy,
    private val paired: () -> Boolean,
    private val onStatus: (RemoteStatus) -> Unit = {},
) : AutoCloseable {
    @Synchronized
    fun refresh(): RemoteStatus {
        if (!policy.evaluate(CompanionCapability.READ_STATUS, AuthorizationContext(paired = paired())).allowed) {
            throw SecurityException("Read status permission denied")
        }
        try {
            val response = channel.decrypt(transport.exchange(channel.encrypt(MessageType.COMMAND, "{\"command\":\"read_status\"}")))
            if (response.type != MessageType.COMMAND_RESULT) throw SecurityException("Unexpected status reply")
            val json = JSONObject(response.payload)
            if (json.keys().asSequence().toSet() != setOf("v", "scope", "state", "jobs") || json.getInt("v") != Protocol.VERSION || json.getString("scope") != "status.read") {
                throw ProtocolException("Invalid status schema")
            }
            val jobs = json.getJSONArray("jobs")
            if (jobs.length() > 20) throw ProtocolException("Status budget exceeded")
            val items = (0 until jobs.length()).map { index ->
                val job = jobs.getJSONObject(index)
                if (job.keys().asSequence().toSet() != setOf("id", "status", "dry_run")) throw ProtocolException("Invalid job status")
                RemoteTaskStatus(job.getString("id"), job.getString("status"), job.getBoolean("dry_run"))
            }
            return RemoteStatus(json.getString("state"), items).also(onStatus)
        } catch (error: Exception) {
            channel.close()
            throw error
        }
    }

    override fun close() = channel.close()
}

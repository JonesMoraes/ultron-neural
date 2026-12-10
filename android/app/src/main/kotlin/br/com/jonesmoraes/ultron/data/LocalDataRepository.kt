package br.com.jonesmoraes.ultron.data

import java.util.UUID

enum class RecordCategory { CONVERSATION, MEMORY, DIARY, AGENDA }

data class LocalRecord(
    val id: String,
    val category: RecordCategory,
    val title: String,
    val content: String,
    val createdAt: Long,
    val updatedAt: Long,
    val version: Long
)

interface LocalRecordStorage {
    fun readAll(): List<LocalRecord>
    fun writeAll(records: List<LocalRecord>)
}

class LocalDataRepository(private val storage: LocalRecordStorage) {
    @Synchronized
    fun list(category: RecordCategory): List<LocalRecord> = storage.readAll()
        .filter { it.category == category }
        .sortedBy { it.createdAt }

    @Synchronized
    fun create(category: RecordCategory, title: String, content: String): LocalRecord {
        require(title.isNotBlank()) { "Informe um título." }
        require(content.isNotBlank()) { "O conteúdo não pode ficar vazio." }
        val now = System.currentTimeMillis()
        val record = LocalRecord(UUID.randomUUID().toString(), category, title.trim(), content.trim(), now, now, 1)
        storage.writeAll(storage.readAll() + record)
        return record
    }

    @Synchronized
    fun update(id: String, title: String, content: String): LocalRecord {
        require(title.isNotBlank()) { "Informe um título." }
        require(content.isNotBlank()) { "O conteúdo não pode ficar vazio." }
        val records = storage.readAll().toMutableList()
        val index = records.indexOfFirst { it.id == id }
        require(index >= 0) { "Este registro não existe mais neste aparelho." }
        val previous = records[index]
        val updated = previous.copy(
            title = title.trim(),
            content = content.trim(),
            updatedAt = maxOf(System.currentTimeMillis(), previous.updatedAt + 1),
            version = previous.version + 1
        )
        records[index] = updated
        storage.writeAll(records)
        return updated
    }

    @Synchronized
    fun delete(id: String) {
        val records = storage.readAll()
        require(records.any { it.id == id }) { "Este registro não existe mais neste aparelho." }
        storage.writeAll(records.filterNot { it.id == id })
    }

    @Synchronized
    fun appendConversation(role: String, content: String): LocalRecord {
        require(role in setOf("user", "assistant")) { "Tipo de mensagem inválido." }
        require(content.isNotBlank()) { "A mensagem não pode ficar vazia." }
        val now = System.currentTimeMillis()
        val record = LocalRecord(UUID.randomUUID().toString(), RecordCategory.CONVERSATION, role, content.trim(), now, now, 1)
        storage.writeAll(storage.readAll() + record)
        return record
    }
}

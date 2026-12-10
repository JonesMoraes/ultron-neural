package br.com.jonesmoraes.ultron.data

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class LocalDataRepositoryTest {
    @Test
    fun createsListsUpdatesAndDeletesRecordsByCategory() {
        val repository = LocalDataRepository(InMemoryLocalRecordStorage())
        val memory = repository.create(RecordCategory.MEMORY, "Preferência", "Gosta de respostas curtas.")
        val diary = repository.create(RecordCategory.DIARY, "Hoje", "Concluí a primeira etapa.")

        assertEquals(listOf(memory), repository.list(RecordCategory.MEMORY))
        assertEquals(listOf(diary), repository.list(RecordCategory.DIARY))

        val updated = repository.update(memory.id, "Preferência", "Prefere respostas claras e curtas.")

        assertEquals("Prefere respostas claras e curtas.", updated.content)
        assertTrue(updated.version > memory.version)
        assertNotEquals(memory.updatedAt, updated.updatedAt)

        repository.delete(memory.id)
        assertTrue(repository.list(RecordCategory.MEMORY).isEmpty())
        assertFalse(repository.list(RecordCategory.DIARY).isEmpty())
    }

    @Test
    fun appendsConversationEventsAndKeepsThemAfterRepositoryRecreation() {
        val storage = InMemoryLocalRecordStorage()
        val first = LocalDataRepository(storage)
        first.appendConversation("user", "Oi, ULTRON.")
        first.appendConversation("assistant", "Olá, Jones.")

        val reopened = LocalDataRepository(storage)

        assertEquals(listOf("Oi, ULTRON.", "Olá, Jones."), reopened.list(RecordCategory.CONVERSATION).map { it.content })
    }

    @Test(expected = IllegalArgumentException::class)
    fun rejectsBlankRecordContent() {
        LocalDataRepository(InMemoryLocalRecordStorage()).create(RecordCategory.MEMORY, "", " ")
    }
}

private class InMemoryLocalRecordStorage : LocalRecordStorage {
    private var records = emptyList<LocalRecord>()

    override fun readAll(): List<LocalRecord> = records.toList()

    override fun writeAll(records: List<LocalRecord>) {
        this.records = records.toList()
    }
}

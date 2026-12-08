package br.com.jonesmoraes.ultron.conversation
import br.com.jonesmoraes.ultron.data.*
import org.junit.Assert.*
import org.junit.Test
class PersonalContextTest {
    @Test fun profileSurvivesRepositoryRecreationAndDeletionRemovesContext() {
        val storage = object : LocalRecordStorage {
            var records = emptyList<LocalRecord>()
            override fun readAll() = records
            override fun writeAll(records: List<LocalRecord>) { this.records = records }
        }
        val repo = LocalDataRepository(storage)
        val profile = repo.create(RecordCategory.MEMORY, "Meu perfil", "Meu nome: Jones")
        repo.create(RecordCategory.DIARY, "Privado", "diary-secret")
        val context = PersonalContext(LocalDataRepository(storage)) { "Personalidade ULTRON\n## Capacidades\nabrir programas" }
        assertTrue(context.instruction().contains("Jones"))
        assertFalse(context.instruction().contains("diary-secret"))
        assertFalse(context.instruction().contains("abrir programas"))
        repo.delete(profile.id)
        assertFalse(context.instruction().contains("Jones"))
    }
}

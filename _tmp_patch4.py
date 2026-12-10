from pathlib import Path

path = Path(__file__).resolve().parent / 'elo_face_db.py'
text = path.read_bytes().decode('utf-8').replace('\r\n', '\n')


def once(t, old, new):
    assert t.count(old) == 1, (old[:50], t.count(old))
    return t.replace(old, new)


# 1) detecção vira função de módulo (a biblioteca de fotos reaproveita)
old_detect = '''    def _detect(self, rgb: np.ndarray) -> list[tuple[tuple[int, int, int, int], np.ndarray]]:
        try:
            with _pkg_resources_fallback():
                import face_recognition
        except Exception as exc:
            raise FaceDependencyError(INSTALL_HINT) from exc
        locations = face_recognition.face_locations(rgb)
        encodings = face_recognition.face_encodings(rgb, locations)
        return list(zip(locations, encodings))
'''
new_detect = '''    def _detect(self, rgb: np.ndarray) -> list[tuple[tuple[int, int, int, int], np.ndarray]]:
        return detect_faces(rgb)
'''
text = once(text, old_detect, new_detect)

func = '''def detect_faces(rgb: np.ndarray) -> list[tuple[tuple[int, int, int, int], np.ndarray]]:
    """Detecta rostos num RGB; devolve [((top, right, bottom, left), vetor de 128)]."""
    try:
        with _pkg_resources_fallback():
            import face_recognition
    except Exception as exc:
        raise FaceDependencyError(INSTALL_HINT) from exc
    locations = face_recognition.face_locations(rgb)
    encodings = face_recognition.face_encodings(rgb, locations)
    return list(zip(locations, encodings))


class FaceDB:'''
text = once(text, 'class FaceDB:', func)

# 2) register passa a usar add_embeddings
start = text.index('        if not accepted:\n            return result\n        with self._lock:')
end = text.index('    def remove(self, nome: str)')
new_tail = '''        if not accepted:
            return result
        result.update(self.add_embeddings(nome, accepted, consent=True))
        return result

    def add_embeddings(self, nome: str, vectors: Any, consent: bool = False) -> dict[str, Any]:
        """Adiciona vetores já calculados (ex.: grupos da biblioteca de fotos) a uma pessoa."""
        if consent is not True:
            raise PermissionError('O cadastro exige o consentimento explícito da pessoa.')
        nome = normalize_name(nome)
        rows = [np.asarray(v, dtype=float) for v in vectors]
        rows = [v for v in rows if v.shape == (DIM,)]
        if not rows:
            raise ValueError('Nenhum vetor facial válido.')
        result: dict[str, Any] = {'nome': nome, 'aceitas': len(rows), 'nuvem': 'nao_configurada'}
        with self._lock:
            nome = self._canonical_name(nome)
            self.vecs = np.vstack([self.vecs, np.array(rows)])
            self.nomes = np.append(self.nomes, [nome] * len(rows))
            self.synced = np.append(self.synced, [False] * len(rows))
            self._save_cache()
            result['nome'] = nome
            if self.configured:
                try:
                    self._push_pending()
                    result['nuvem'] = 'sincronizado'
                except FaceCloudError as exc:
                    LOG.warning('Cadastro salvo só localmente: %s', exc)
                    result['nuvem'] = 'somente_local'
        return result

'''
text = text[:start] + new_tail + text[end:]
path.write_bytes(text.replace('\n', '\r\n').encode('utf-8'))
print('ok')

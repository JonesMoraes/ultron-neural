# Biblioteca de fotos local

O módulo `elo_photo_library.py` implementa a primeira versão local da experiência semelhante ao Google Fotos. Ele não copia nem move imagens: guarda no SQLite apenas o caminho original, tamanho, alteração, data EXIF, GPS e vetores/caixas faciais.

## Uso rápido

```python
from elo_photo_library import PhotoLibrary
from elo_face_db import FaceDB

library = PhotoLibrary()
library.index([r'C:\Fotos'], detect=True)
library.group_unknown_faces()
print(library.groups())
library.label_group(1, 'Maria', face_db=FaceDB(), consent=True)
print(library.hud_search('fotos da Maria em 2024'))
```

A indexação é incremental. Uma foto sem alterações é reprocessada para detecção facial se essa etapa estiver pendente, por exemplo após um índice criado com `detect=False` ou sem dlib. Para acompanhar uma varredura em segundo plano, passe `progress=`. O callback recebe `path`, `scanned`, `added` e `faces`.

## Agrupamento e nomeação

`group_unknown_faces()` usa distância euclidiana entre os vetores dlib para associar novos rostos a grupos existentes ou criar grupos locais. O limite padrão é `0.52`, mais conservador que o padrão do dlib. `label_group()` exige `consent=True`, grava o nome no SQLite e, se receber um `FaceDB`, adiciona os vetores ao cadastro facial já existente sem reprocessar as fotos.

Grupos de crianças, perfis ou imagens escuras podem exigir correção manual. O SQLite já permite separar/reagrupar em uma etapa de UI futura por meio de `faces.group_id`.

## Busca

`search(person='Maria', year=2024)` retorna caminhos, data e coordenadas. `hud_search()` aceita a forma natural `fotos da Maria em 2024` e retorna um objeto serializável com `query`, `total` e `items`, pronto para o HUD. Busca por conteúdo como “praia” ou “cachorro” não é ativada nesta etapa; isso deve ser um indexador separado, local ou Gemini, sem misturar metadados faciais.

## Privacidade

Tudo é armazenado na máquina. A integração opcional do `FaceDB` com Supabase continua enviando apenas embeddings e nomes, nunca imagens. O SQLite deve ser tratado como índice local e não como substituto de backup das fotos.

## Dependências

A leitura EXIF usa Pillow. A detecção facial usa a dependência opcional `face_recognition`/dlib já documentada em `docs/guias/RECONHECIMENTO-FACIAL.md`. Sem ela, a indexação de metadados continua funcionando e as faces são simplesmente adiadas.

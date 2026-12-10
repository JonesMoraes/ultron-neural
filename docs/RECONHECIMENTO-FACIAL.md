# Reconhecimento facial (local, com Supabase opcional)

O ULTRON reconhece rostos **100% local**, com NumPy, sobre um cache em
`%LOCALAPPDATA%\EloCommercial\faces\faces_cache.npz`. O Supabase é opcional e
só guarda e sincroniza os vetores entre dispositivos; sem ele (ou offline) tudo
continua funcionando com o cache.

Só são guardados **vetores de 128 números e o nome**. Nenhuma foto é salva.

## Ferramentas para o Elo (voz ou texto)

| Ferramenta | Grupo de permissão | O que faz |
|---|---|---|
| `register_face` | Controle do computador | Cadastra um rosto a partir da webcam ou de fotos. Exige `consent_given=True`. |
| `identify_face_on_camera` | Controle do computador | Diz quem está na webcam (precisa estar ligada). |
| `list_known_faces` | Controle do computador | Lista pessoas e quantidade de amostras. |
| `forget_face` | Controle do computador | Apaga o cadastro (primeiro na nuvem, depois local). |
| `sync_face_database` | Internet e pesquisa | Envia pendências e baixa o que houver no Supabase. |

Regras de privacidade embutidas:

- O cadastro só acontece com consentimento explícito da própria pessoa; o Elo
  é instruído a perguntar antes.
- Só entram fotos com **exatamente um rosto**.
- O frame da webcam fica apenas em memória, só o último, e é descartado quando
  a câmera é desligada. Frames com mais de 10 s são ignorados.
- Limiar de distância `0,5` (mais rígido que o `0,6` padrão do dlib). Ajuste com
  a variável `ELO_FACE_TOLERANCE` (aceita de 0,3 a 0,7).
- **Não use como autenticação de segurança**: uma foto impressa ou na tela pode
  enganar o reconhecimento.

## Instalação (opcional)

O módulo importa `face_recognition` (dlib) só quando precisa detectar rostos.
Sem ele, as demais funções (listar, remover, sincronizar) funcionam, e cadastrar
ou reconhecer responde com a instrução de instalação. Por isso ele **não** está
no `requirements.txt`.

No Windows o dlib costuma falhar ao compilar. Caminho sugerido, que evita a
compilação (instale nesta ordem):

```powershell
.\.venv\Scripts\python.exe -m pip install dlib-bin
.\.venv\Scripts\python.exe -m pip install face-recognition --no-deps
.\.venv\Scripts\python.exe -m pip install face-recognition-models Click
```

Esse passo a passo ainda não foi validado numa instalação real; a suíte de
testes usa um detector falso e não depende do dlib.

## Supabase (opcional)

1. No SQL Editor do projeto:

```sql
create extension if not exists vector;

create table pessoas (
  id uuid primary key default gen_random_uuid(),
  nome text unique not null,
  consentimento_em timestamptz not null default now()
);

create table faces (
  id uuid primary key default gen_random_uuid(),
  pessoa_id uuid not null references pessoas(id) on delete cascade,
  embedding vector(128) not null,
  criado_em timestamptz default now()
);

alter table pessoas enable row level security;
alter table faces   enable row level security;
-- sem policies: só a service key lê e escreve
```

2. Guarde as credenciais no cofre criptografado (DPAPI no Windows), sem
   deixar a chave no histórico do terminal:

```powershell
.\.venv\Scripts\python.exe elo_face_db.py configurar
```

   Alternativa: variáveis de ambiente `SUPABASE_URL` e `SUPABASE_SERVICE_KEY`.
   Nunca grave a chave em arquivo versionado nem em `.env` commitado.

3. Sincronize: peça ao Elo ou rode `.\.venv\Scripts\python.exe elo_face_db.py sincronizar`.

A `service key` ignora a RLS e dá acesso total ao projeto. Use um projeto
Supabase só para isso e **não distribua o instalador do ULTRON com a chave**:
ela deve existir apenas no cofre de cada máquina de confiança.

## Linha de comando

```powershell
.\.venv\Scripts\python.exe elo_face_db.py cadastrar "Maria" foto1.jpg foto2.jpg --consentimento
.\.venv\Scripts\python.exe elo_face_db.py listar
.\.venv\Scripts\python.exe elo_face_db.py remover "Maria"
```

## Comportamento de sincronização

- Cadastros novos ficam marcados como pendentes até subirem. Se a nuvem falhar,
  o cadastro fica salvo localmente e sobe na próxima sincronização.
- `sincronizar` primeiro envia as pendências e só então refaz o cache a partir
  da nuvem, para nunca apagar amostras que ainda não subiram.
- `forget_face` apaga na nuvem antes do cache local; se a nuvem falhar, nada é
  apagado e o erro é informado, para o rosto não voltar na próxima sincronização.

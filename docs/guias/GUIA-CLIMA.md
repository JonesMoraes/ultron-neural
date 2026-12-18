# Clima sem chave — MET Norway

No Painel, abra **Localização & Clima**. Preencha cidade, estado (pode ficar vazio
fora do Brasil), código do país, latitude e longitude. Confira as coordenadas em
um mapa de sua escolha e marque a confirmação. O aplicativo não usa GPS, IP ou
geocoder para descobrir sua localização. Ao mudar cidade/estado/país, o pino antigo
é limpo e a confirmação desmarcada; ao editar coordenadas, confirme novamente.

Na identificação pública, use nome/versão do seu aplicativo e contato público
real, por exemplo seu site HTTPS ou e-mail público. Esse texto é enviado ao MET
como User-Agent; **não é senha nem chave de API**. Não coloque segredo nele.
Sem identificação, localização confirmada ou permissão Internet, não há consulta.
Campos vazios de coordenadas não viram zero; zero digitado é um valor válido.

Privacidade: a consulta envia as coordenadas confirmadas e o IP público da sua
conexão ao MET Norway; não é anônima. Não ocorre coleta automática da posição.
O serviço não garante disponibilidade. Em distribuição de grande escala, os
limites são por aplicativo, não uma cota independente para cada comprador;
consulte os termos antes de escalar. Não é necessário contratar nada neste teste.

Salve e pergunte sobre o clima da sua cidade. Elo e Jinx usam a mesma configuração
e cache MET. Perguntas sobre outra cidade exigem configurar/confirmar a nova
localização; não há troca silenciosa nem consulta a provedor alternativo.

O cartão informa fonte, atualização do modelo, intervalo da previsão e links de
atribuição MET Norway/CC BY 4.0. Horários ISO com Z estão em UTC; não confunda
atualização do modelo com hora do intervalo previsto. Trata-se de previsão, não
termômetro local nem medição instantânea. Dados ausentes aparecem como —; não
inventamos sensação, mínimas/máximas ou temperatura interna.

Erro de rede/limite do fornecedor não derruba o app nem fabrica uma temperatura.
Consultas são sob demanda, com cache em memória; não há coletor em segundo plano.
Identificação pública vazia pode ser salva para terminar outras configurações,
mas clima ficará indisponível até preenchê-la.

Para mais detalhes sobre as fontes de previsão, consulte as condições do serviço em:
- https://docs.api.met.no/doc/TermsOfService.html
- https://docs.api.met.no/doc/License.html

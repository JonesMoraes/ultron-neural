# Acesso remoto do ULTRON

Use um túnel HTTPS temporário do Cloudflare para acessar o ULTRON de outra rede, inclusive pela internet móvel. Mantenha o computador ligado e com o ULTRON aberto.

1. Instale o `cloudflared` no Windows. O ULTRON procura o executável no PATH e em `C:\Program Files (x86)\cloudflared\cloudflared.exe`.
2. Abra o **Painel de Controle → Acesso remoto**, informe o e-mail autorizado e clique em **Gerar QR Code**.
3. A interface inicia um túnel protegido pelo Cloudflare, aguarda o endereço HTTPS ficar acessível e então mostra o convite.
4. Aponte a câmera do celular para o QR Code e confirme o e-mail na tela do Cloudflare. Depois toque em **Vincular este navegador**.
5. Para confirmar o acesso de outra rede, teste no celular com o Wi-Fi desligado e os dados móveis ligados.

O convite vale por dez minutos e vincula um navegador uma única vez. Use **Revogar acesso** para invalidar o convite/sessão e encerrar o túnel. A opção de ver a tela exige liberação no computador.

[Cloudflare Quick Tunnels](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/do-more-with-tunnels/trycloudflare/)

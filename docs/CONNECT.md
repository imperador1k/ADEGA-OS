# ADEGA Connect no menu cinematográfico

[Guia SSH, diagnóstico e reversão](https://github.com/imperador1k/Adega/blob/feature/adega-connect/docs/releases/CONNECT.md)

O botão junto ao relógio abre as Definições. Com o teclado, navegar para a direita a partir do último separador, premir Enter, escolher uma área e confirmar. A seta direita passa aos controlos, a esquerda regressa à lista e Esc fecha. O menu fica bloqueado para lançamentos enquanto o diálogo estiver aberto.

## Capturas

Execução real de GTK 3 e Xfwm num ecrã virtual 1280 × 720, com o IP de teste 10.0.0.7. O QR foi produzido pelo binário qrencode e descodificado pelo ZXing. O ambiente não tem o NetworkManager do Acer, as suas saídas de som nem os serviços do proprietário. Por isso, essas leituras surgem como indisponíveis. Não usar este QR para emparelhar.

![Menu e roda dentada](connect/menu.png)
![ADEGA Connect](connect/connect.png)
![Rede e Internet](connect/settings1.png)
![Som](connect/settings2.png)
![Imagem](connect/settings3.png)
![Estado do sistema](connect/settings4.png)
![Energia](connect/settings5.png)

## Limites de autoridade

O menu consulta o endereço IPv4 privado da rota principal, o NetworkManager, os dispositivos PulseAudio ou PipeWire com suporte a pactl, o XRandR, /proc, /sys e a partição raiz. O QR muda com a rota. A leitura de serviços fica inválida após 12 segundos sem atualização. A confirmação de Core, ponte e TLS resulta da resposta HTTPS e da identidade da sessão. O estado do publicador não garante entrega de multicast até ao telefone.

A ligação Wi-Fi, o volume, a seleção da saída e a energia exigem uma aprovação individual pela conta de manutenção. O processo GTK só abre um socket Unix local temporário, valida SO_PEERCRED e aceita a confirmação de root. O assistente executado pelo proprietário verifica o UID do menu, limita os argumentos e exige confirmação no terminal SSH. Não ficam processos privilegiados a escutar, novas entradas sudoers ou palavras-passe guardadas pelo menu. Apenas o nmcli pede os dados da rede, pela ligação SSH. O NetworkManager pode guardar o perfil segundo a política do Acer. Os comandos de áudio executam na sessão do próprio menu. As permissões de sistema já existentes fora do menu não são alteradas.

A instalação incremental destina-se a uma instalação cinematográfica existente. Compara os dois ficheiros alterados com a base, recusa destinos novos já existentes, cria cópias em .connect-backup e verifica SHA-256. A troca é atómica por ficheiro. Uma falha durante a escrita tenta a reversão. Após corte de energia usar rollback com a sessão parada. Nunca executar o instalador original do launcher sobre esta instalação.

# ADEGA OS · Revisão cinematográfica

**Branch** `feature/adega-os-cinematic-redesign` · **Referência** `01b08f6`

[Instalar ou reverter](DEPLOYMENT.md) · [Design](DESIGN_SYSTEM.md) · [Arquitetura](GTK_ARCHITECTURE.md) · [Medições](PERFORMANCE.md) · [Segurança](SECURITY_REGRESSION.md)

## Antes e depois

A versão anterior apresentava uma faixa de texto, uma grelha uniforme e informação interna de versão. Mantivemos o acesso direto às oito aplicações no início. O novo menu usa uma composição com luz lateral, saudação dependente da hora, navegação central e atalhos ilustrados. O foco regressa à posição de origem. O comando de manutenção fica separado no rodapé.

![Novo início](screens/home.webp)

<details>
<summary>Ver o início da versão anterior</summary>

![Versão 01b08f6](screens/before.webp)
</details>

## Uma sala para cada momento

As imagens mostram o GTK em execução em Xvfb a 1366 × 768 com Xfwm4 sem composição. Para a galeria, o ensaio simulou a disponibilidade das aplicações e provocou os estados de abertura e erro sem abrir serviços de entretenimento. A hora pertence ao ambiente de teste. Os cenários são ilustrações genéricas. Nenhuma captura prova a instalação no Acer.

### Ver

![Televisão e cinema](screens/Television.webp)

### Ouvir

![Música e rádio](screens/Music.webp)

### Jogar

![Jogos](screens/Gaming.webp)

### Ambiente opcional

![Modo ambiente](screens/ambient.webp)

| Abertura e regresso | Manutenção |
| --- | --- |
| ![Abertura](screens/opening.webp) | ![Manutenção](screens/maintenance.webp) |

[Ver o diálogo de erro](screens/error.webp)

## Implementado

- Python e GTK3 mantidos, sem novos pacotes Python obrigatórios. As fontes usam Fontconfig através de ctypes, com alternativas de sistema. As imagens locais dependem dos carregadores JPEG e SVG do GdkPixbuf.
- Menu, ilustrações, estados de disponibilidade, foco, transições, estado de abertura, diálogo de erro, retorno flutuante, confirmação de manutenção e relógio ambiente opcional. A navegação recorda a posição de cada área durante a sessão.
- Abertura e consultas de janelas fora do ciclo gráfico. A ponte reconhece a conclusão assíncrona antes da resposta. O supervisor, o Core, os identificadores e os argumentos autorizados mantêm-se.
- Atualizador de âmbito limitado, verificação do conteúdo, cópia protegida e reversão. Nenhuma alteração foi aplicada à instalação do Acer.

## Testado

O repositório de partida não tinha testes descobertos por unittest. A nova suite passou **24 testes** em cada uma das três resoluções principais, 1280 × 720, 1366 × 768 e 1920 × 1080. Foram exercitados o catálogo, a navegação, os limites de acesso, a disponibilidade, falhas de processo, a sessão, o socket Unix temporário, a recuperação do foco, o despertar, o cancelamento e a manutenção. As mensagens de erro provocadas nos testes de falha são intencionais. A ausência de gestor de sessão XFCE completo no ecrã virtual originou avisos do Xfwm4.

Duas janelas GTK inofensivas, uma fullscreen e uma maximizada, foram lançadas através da ponte local. Uma foi fechada através de app.home e a outra através da ativação do botão flutuante. A suite verificou a presença do foco após o regresso e a recusa de um segundo lançamento. O fecho da ponte na saída 42 foi verificado com um substituto de teste. O teste separado do socket real confirmou a remoção do socket temporário.

A primeira inspeção encontrou margens assimétricas, foco inesperado e fundo claro em diálogos. Ajustámos os tamanhos, o movimento do ponteiro, a recuperação de seleção, o fundo e a legibilidade das caixas. Repetimos a revisão e ensaiámos também 2560 × 1440 com escala GTK 2. A renderização nessa escala motivou a redução dos efeitos em resoluções mais altas.

O manifesto validou 31 ficheiros. O ensaio de atualização com ficheiros da base 01b08f6, num diretório temporário sem privilégios, repôs os originais byte a byte. Os testes cobrem ainda erros a meio da instalação, ficheiros inesperados, diferenças locais e permissões inadequadas.

## Parcialmente validado

A memória de pico do processo aumentou de 40,7 para 87,8 MiB. A navegação rápida consumiu 11,11% de um núcleo no ensaio local, contra 10,98% na referência. Consultar a [metodologia e limitações](PERFORMANCE.md). Os tempos não estimam a fluidez real do Acer. Os testes de instalação não exercitaram a conta root nem a árvore de produção.

## Não validado no Acer

1. Confirmar a resolução, as margens de overscan, a leitura a partir do sofá e o foco com o teclado e rato físicos.
2. Experimentar início de sessão dedicado, descoberta pelo Android, troca de proprietário do comando, rato, escrita e volume. Certificar que o comando não interage com a sessão pessoal.
3. Abrir cada serviço real. Confirmar especificamente RTP Play com DRM e as restrições de navegação. Ensaiar falta de Internet e ponte desligada sem perder o menu local.
4. Testar regresso pelo Android e pelo botão sobre jogos, vídeo e janelas múltiplas. Confirmar que o botão não tapa legendas ou controlos.
5. Validar o supervisor e a volta a LightDM através da manutenção. Confirmar a autenticação Linux. Manter a reversão disponível até concluir o ensaio.

## Pendente

O menu não divulga histórico, metadados pessoais, sugestões ou votos. Uma futura experiência de música em reprodução pode usar MPRIS assíncrono, apenas se a sessão expuser metadados autorizados. Para convívios, o Core precisaria de fornecer uma leitura limitada aos dados públicos do encontro ativo, com autorização do anfitrião, expiração e revogação. Evitar acesso direto à base de dados ou credenciais de administração no kiosk.

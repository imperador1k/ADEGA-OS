# Organização e ciclo de vida

- `session.py` inicia o Xfwm4 e supervisiona o launcher. A implementação original foi mantida. A saída 42 identifica a manutenção. Uma falha leva ao reinício enquanto o gestor de janelas estiver ativo, com limite de cinco falhas curtas.
- `launcher.py` mantém AdegaLauncher, lançamento, diálogo, retorno, acompanhamento e fecho da ponte. `adega_ui/screen.py` compõe o menu uma vez, gere a seleção e aplica a escala. `widgets.py` cria os controlos. A galeria não é um executável alternativo.
- `catalog.py` reúne os títulos, descrições, cenários e comandos. O primeiro e o último campos continuam a ser nome e argv. Os dois acessos ao Kodi têm o mesmo comando. O dicionário é local e não autoriza operações remotas.
- `navigation.py` escolhe o vizinho pela geometria da fila. Os extremos laterais param. Subir na primeira fila leva à categoria. Descer na última leva à manutenção e subir recupera a posição. Cada categoria tem a sua memória apenas durante a sessão. O rato muda a seleção quando se move sobre uma aplicação.
- `ambient.py` usa o relógio já existente. Quando ativado, espera pela inatividade da janela em primeiro plano. Alterna imagem e posição a cada cinco minutos. A primeira interação acorda o menu. Não pede foco nem altera a gestão de energia.
- `theme.py` e `theme.css` controlam a tipografia, as imagens e a hierarquia de foco. A ausência de uma cena deixa a camada escura. Um SVG em falta não impede o acesso pelo nome.

## Lançamento

O launcher consulta executáveis e o pacote Flatpak do Spotify num trabalhador. Não testa a Internet nem faz instalações. Reiniciar a sessão após instalar uma aplicação. A presença de um executável não confirma que o serviço ou o DRM funcionem.

A seleção mostra feedback e reserva a abertura. A lista inicial de janelas, o ficheiro de log e Popen são tratados fora do GTK. A função `launch(button, name, argv)` mantém os argumentos e devolve um Future para a ponte local, ou None se recusar o pedido. O estado active_app continua a identificar nome, processo e WindowTracker após a criação do processo.

A ponte conserva a validação do Core e o contrato do socket. O resultado launched confirma a criação do processo. O ecrã pode ainda estar a abrir. A ponte espera até 2,5 s e tenta cancelar uma reserva ainda pendente em caso de timeout. Uma operação que já entrou em Popen pode terminar depois do timeout. Confirmar no ecrã antes de repetir.

O ciclo consulta wmctrl de 200 em 200 ms apenas com uma aplicação ativa e sem inspeção pendente. As conclusões regressam por GLib.idle_add. O botão flutuante e app.home usam o mesmo percurso. O rastreador compara as janelas com as que já existiam. O regresso restaura a categoria e o botão de origem. O supervisor, app_windows.py, o socket do Core e os comandos multimédia permanecem intactos.

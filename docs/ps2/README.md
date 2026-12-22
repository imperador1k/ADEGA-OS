# ADEGA OS · PlayStation 2

Candidato para revisão sobre ADEGA OS RC9.1, base 0311199. Código do componente em a355f49. O instalador usa a transação assinada já existente. Não substituas manualmente a pasta ativa, o launcher de arranque ou o ficheiro de estado do agente.

![Menu Jogar](ps2-menu.png)
![Biblioteca](ps2.png)

Capturas do GTK em Xvfb com um catálogo sintético, disponibilidade simulada e ilustrações locais. Nenhuma imagem de disco ou BIOS acompanha o projeto.

## Utilização no sofá

1. Abre Jogar → PlayStation 2. Usa esquerda e direita em Jogar ou na fila de capas para percorrer a seleção. A fila apresenta até seis jogos de cada vez. Um clique numa capa seleciona o jogo.
2. X ou Enter ativa o botão em foco. Círculo ou Esc recua. Quadrado ou F alterna o favorito. Triângulo ou O abre opções. L1 e R1 ou Page Up e Page Down trocam de secção. Com mais de quatro títulos há pesquisa e ordenação. Usa o teclado do Remote para pesquisar.
3. Guarda no jogo. Mantém SELECT e START do mesmo comando durante dois segundos ou pede o regresso pelo Remote. Escolhe Sair do jogo e confirma também no PCSX2 se necessário. Continuar e Cancelar fecham o pedido. O jogo pode continuar a correr durante a pergunta. O sistema não envia sinais para forçar a saída.
4. O tempo é medido do arranque do processo até à saída normal, incluindo pausas. Big Picture não atribui tempo a jogos individuais. Continuar ordena pelo último arranque concluído e não carrega automaticamente uma gravação.

## Pré-verificação por SSH

No Windows, PowerShell 7.4 ou posterior, usa os três clones irmãos limpos. O diretório abaixo é o da instalação original. Substitui-o se mudou. O diagnóstico requer a sessão gráfica aberta e o emulador fechado. Revê o script antes de o executar. A conta de manutenção pode precisar da sua autorização sudo para executar verificações como utilizador gráfico. Não dês sudo ao kiosk.

```powershell
Set-Location "$HOME\Documents\PRECIOSO\Code\Projetos_pessoais\ADEGA-RC9"
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
git -C ADEGA-OS fetch origin
git -C ADEGA-OS switch feature/ps2-console-integration
git -C ADEGA-OS pull --ff-only origin feature/ps2-console-integration
git -C Adega fetch origin
git -C Adega switch feature/adega-rc9-1-distribution
git -C Adega pull --ff-only origin feature/adega-rc9-1-distribution
git -C Adega-Website fetch origin
git -C Adega-Website switch main
git -C Adega-Website pull --ff-only origin main
.\Adega\Adega.ps1 status
$acer = Read-Host 'Nome ou IP acessível por SSH'
$dest = "imperador1k@$acer"
ssh $dest 'systemctl --user is-active adega-update.socket && cd /opt/adega-update/runtime && readlink current && python -c "import json; d=json.load(open(\"state.json\")); print(d[\"slots\"][d[\"active\"]][\"versions\"],d[\"high\"],d.get(\"seen\"))"'
$check = ".\ADEGA-OS\scripts\ps2-check.sh"
$hash = (Get-FileHash $check).Hash.ToLowerInvariant()
scp $check "${dest}:ps2-$hash.sh"
ssh -t $dest "echo '$hash  ps2-$hash.sh' | sha256sum -c - && sed -i 's/\r$//' ps2-$hash.sh && bash ps2-$hash.sh"
```

Para repetir em Arch, a partir de uma cópia revista do repositório, executa `bash scripts/ps2-check.sh`. Variáveis opcionais de diagnóstico e sessão são ADEGA_PS2_ROOT e ADEGA_PS2_CONFIG. ADEGA_KIOSK_USER aplica-se só ao diagnóstico. O launcher herda o UID, DISPLAY e D-Bus da sessão gráfica.

Confirma que a revisão RC9.1 está efetivamente instalada, o agente está operacional e os dois js são legíveis. Se ainda estiver em RC9, valida primeiro a migração RC9.1. Se a ajuda não apresentar os três parâmetros, interrompe e confirma na sessão gráfica com `flatpak run net.pcsx2.PCSX2 -help`. A [versão 2.8.2](https://github.com/PCSX2/pcsx2/blob/v2.8.2/pcsx2-qt/QtHost.cpp) compara literalmente -help. O teste offscreen pode falhar se a plataforma Qt não estiver disponível. Verifica as permissões já concedidas ao Flatpak e o acesso à BIOS. O launcher apenas acrescenta acesso de leitura ao ficheiro selecionado para essa execução. Não reduz permissões preexistentes.

## Preparação e instalação incremental

O repositório Adega testado foi 8760713 e o Website 81c735d. Se mudaram, revê as versões e repete os testes antes de assinar. Usa Git sem conversão automática para CRLF nos ficheiros do pacote. Se a validação de origem falhar, para e compara a revisão e os finais de linha. Nunca regeneres hashes para contornar divergências.

```powershell
python -I -B .\ADEGA-OS\scripts\deploy.py source
$seq = [long](Read-Host 'Sequência global nova acima de high, seen e dos canais publicados')
$version = Read-Host 'Versão aprovada para o candidato'
.\ADEGA-OS\scripts\ps2-stage.ps1 -Sequence $seq -Version $version
```

Este ensaio só prepara o diretório development no perfil local. Confirma os ficheiros. O comando seguinte é opcional e exige autorização para assinar localmente o candidato beta. O manifesto beta terá outro hash. A chave fica no Windows.

```powershell
git -C Adega-Website switch feature/adega-rc9-1-distribution
git -C Adega-Website pull --ff-only origin feature/adega-rc9-1-distribution
git -C Adega-Website merge --ff-only origin/main
.\ADEGA-OS\scripts\ps2-stage.ps1 -Sequence $seq -Version $version -SignBeta
git -C Adega-Website status --short
```

Para distribuição posterior, só com autorização, revê o ZIP e o manifesto e segue o processo de revisão do Website com `.\Adega\Adega.ps1 publish`. Isso envia a branch para revisão. A publicação HTTPS da beta requer aprovação separada. Após a publicação valida com `.\Adega\Adega.ps1 verify`. Não há alteração ao APK nem à versão estável. Não é possível instalar pelo canal público antes da distribuição.

Liga o Acer à corrente, fecha jogos, aplicações e partidas e volta ao início. No Android como proprietário escolhe Perfil → Atualizações da ADEGA → Transferir e aguardar confirmação → Canal beta → Confirmar → Procurar no Acer → Transferir no Acer. Confirma a versão e escolhe Autorizar instalação no Acer. O serviço existente valida a assinatura, a sequência, a integridade da instalação e o espaço. Cria o novo diretório com apenas o componente os atualizado, preserva a revisão anterior e verifica os serviços após a mudança. Não é necessário alterar systemd, LightDM ou os scripts manuais. Não uses sudo adega-ps2 em simultâneo.

## Reversão

Com o menu livre e o Acer à corrente, em Atualizações da ADEGA escolhe Recuperar a versão anterior e confirma. Verifica novamente a versão ativa pelo comando SSH acima. O agente recupera automaticamente a revisão anterior se falhar a ativação. Se não existir revisão anterior ou houver divergência, preserva os diretórios e consulta `journalctl --user -u adega-update.service -n 80 --no-pager` pela conta de manutenção. Não edites state.json. A reversão preserva os favoritos na conta gráfica, sem tocar nos cartões de memória do PCSX2.

## Contrato de importação e segurança

- A pasta predefinida é /srv/adega/games/ps2. Coloca os discos em games diretamente, sem subpastas. Mantém a transferência por rsync para nome temporário oculto, valida SHA-256 na importação e renomeia atomicamente no mesmo volume. Evita --inplace. O monitor Gio, dois segundos de estabilidade e uma reconciliação a cada 120 segundos verificam o catálogo sem ler discos inteiros. A verificação de cabeçalho ISO 9660, CHD v3–5 ou CSO não prova a integridade. Um CHD parcial já com nome definitivo pode parecer válido. Usa Atualizar se necessário.
- Capas PNG ou JPEG até 8 MB e 16 megapíxeis em covers, depois na pasta covers da configuração PCSX2. Usa o nome base, título ou serial, por exemplo SLES-52541.jpg. Nenhum fornecedor externo foi configurado. O cache em memória usa 14 entradas. Na falta de capa, o sistema desenha paisagens locais.
- Ao lado de Nome.iso podes colocar Nome.json com os campos opcionais title, genre, year, description, players (número local confirmado) e serial. Exemplo mínimo para o disco identificado pelo proprietário, `{"serial":"SLES-52541"}`. Não há pesquisa de metadados na Internet. A secção Recentes usa a data de alteração de metadados do sistema de ficheiros.
- A base SQLite é criada de forma idempotente em ~/.local/state/adega/ps2.sqlite. A chave dispositivo e inode acompanha renomeações no mesmo volume. Uma cópia nova pode perder a associação e a reutilização de um inode pode herdar histórico. A pasta de jogos deve ser gravável apenas pelo importador de confiança.
- Não se alteram BIOS, perfis, governadores ou SDL. O arranque usa uma lista de argumentos com -batch -fullscreen -- e caminho absoluto. A sessão fica ocupada até o processo terminar. O pedido de fecho procura uma nova janela da classe PCSX2 e usa WM_DELETE_WINDOW via wmctrl. O atalho joydev não captura dispositivos em exclusivo. O emulador também pode receber essas teclas. A presença de uma BIOS é uma heurística de pasta e tamanho, não uma autenticação do conteúdo.
- O Remote usa os controlos de teclado, ponteiro e regresso já protegidos. Para uma futura API, o Core deverá autenticar antes de consultar identificadores opacos, capas reduzidas, estado e contagem de comandos. Exigir controlo exclusivo em cada seleção, lançamento e regresso. Resolver o identificador no kiosk e recusar caminhos, URLs, argumentos e ações fora da lista permitida. Nenhum endpoint novo nesta revisão.

## Ensaio e aceitação

Em Linux com as dependências de scripts/test-x11.sh e os três clones irmãos, executa os comandos seguintes. O último ensaio exige que a beta de referência contenha todos os componentes e ainda esteja válida. O teste usa uma chave descartável e simula os serviços.

```bash
python3 -IB scripts/deploy.py source
node scripts/test-policy.cjs
for size in 1280x720 1366x768 1920x1080; do
  SIZE="$size" PYTHON=/usr/bin/python3 sh scripts/test-x11.sh || exit 1
done
python3 -IB scripts/ps2-rehearsal.py
```

No Acer valida a ordem física UCOM (índices assumidos 0–5, 8 e 9, eixos 0/1 e 6/7), ligação a quente, ausência de duplicação, conflitos do atalho, foco após saída, Big Picture e leitura da BIOS. Experimenta um jogo real, grava, sai e volta a carregar a gravação. Confirma o Remote Android e a televisão sem WAN, a chegada de uma importação real e o desempenho com dois jogadores. O ensaio X11 usa processos de teste. Não estabelece compatibilidade física nem mede FPS.

### Resultados desta revisão

No laboratório passaram 72 testes por resolução, com GTK 3, Xvfb e Xfwm4, nas três dimensões indicadas. As durações da bateria local foram 51,0 s, 53,4 s e 59,5 s. A entrada simulada veio de eventos joydev, sem USB físico. Uma janela GTK de teste com classe PCSX2 recebeu o pedido de fecho normal. O teste de regressão da ponte usa um socket local. A validação do manifesto de origem cobriu 49 ficheiros, e a política web passou. O ensaio PowerShell 7 em Linux e a transação de laboratório produziram o mesmo ZIP de 1 255 199 bytes, SHA-256 `e4bff8a95904f0781c3d3fa9690b3bbf24dd3be5256c0334ac5a659a6b58bb8d`. A reversão recuperou todos os hashes da RC9.1. Este valor identifica o ZIP de ensaio e não aprova qualquer manifesto. Não foi feita publicação nem instalação no Acer.

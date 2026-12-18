# ADEGA OS · Sistema e conectividade

Atualização opcional para a instalação em `/opt/adega-kiosk-pilot`. A base exigida é `feature/adega-final-integration` em `c285a7391f8aa51127f7378af44771224b9cd328`. A revisão instalável é `6374de1b9052602ef9abafed714459cdc56559aa`. As imagens e este manual ficam no repositório, fora da instalação.

![Menu da televisão](system-experience/system-menu.png)

## Instalação por SSH

Reserva uma pausa sem partidas, downloads ou reprodução. Tem à mão um teclado físico e confirma que consegues aceder à consola local do Acer antes de testar o Wi-Fi. Usa a conta de manutenção. Nunca executes o instalador como adega-kiosk. Se algum passo falhar, para e conserva a mensagem de erro.

### 1. Entrar a partir do Windows

Em PowerShell, indica o IPv4 privado que o Acer mostra agora. Confirma a identidade SSH do equipamento antes de aceitar uma nova impressão digital.

```powershell
$acer = Read-Host "IPv4 atual do Acer"
ssh -t "imperador1k@$acer"
```

Em Linux podes usar `read -rp 'IPv4 atual do Acer? ' acer && ssh -t "imperador1k@$acer"`. Os comandos seguintes correm no Acer, em Bash.

### 2. Confirmar a origem e a instalação atual

Usa um diretório novo. O Git precisa de acesso de leitura ao repositório. Se for privado, usa as credenciais Git já configuradas na conta de manutenção ou a origem SSH do GitHub. Não coloques tokens no URL.

```bash
test "$(id -un)" = imperador1k &&
git clone --branch feature/adega-system-experience --single-branch https://github.com/imperador1k/ADEGA-OS.git "$HOME/adega-system-experience" &&
cd "$HOME/adega-system-experience" &&
git switch --detach 6374de1b9052602ef9abafed714459cdc56559aa &&
test "$(git rev-parse HEAD^)" = c285a7391f8aa51127f7378af44771224b9cd328 &&
git diff --stat HEAD^ HEAD &&
test -z "$(git status --porcelain)" &&
python -I -B scripts/deploy.py source &&
sudo /usr/bin/python -I -B scripts/system_experience.py check
```

A validação da origem deve indicar 42 ficheiros. O instalador verifica o proprietário, permissões e SHA-256 dos 40 ficheiros de base, incluindo o After Hours, e recusa colisões com os dois novos módulos ou o backup. Se houver divergências, não apagues ficheiros, não edites o manifesto e não executes uma instalação completa por cima.

```bash
command -v nmcli ip getent busctl pactl qrencode &&
systemctl is-active NetworkManager &&
python -I -c 'import gi, ssl; gi.require_version("Gtk","3.0"); from gi.repository import Gtk, Gio'
command -v iw || echo "Velocidade Wi-Fi poderá ficar indisponível"
systemctl is-active avahi-daemon
loginctl list-sessions
```

A ausência do Avahi afeta o anúncio local. Não há alterações automáticas de serviços ou pacotes. Para identificar a tecla de regresso à televisão, consulta a sessão gráfica de adega-kiosk.

```bash
read -rp 'ID da sessão gráfica ADEGA? ' sid
loginctl show-session "$sid" -p VTNr -p Type
```

### 3. Sair do menu e aplicar o incremento

Na TV escolhe **Definições → Energia → Terminar sessão ADEGA**. Dentro de dois minutos, executa no SSH o comando de autorização existente. Confere a operação antes de escrever `CONFIRMO`.

```bash
sudo -k /usr/bin/python -I -B /opt/adega-kiosk-pilot/adega_ui/approval.py
```

Espera pelo fim da sessão. O comando seguinte deve ficar sem resultados. Se houver reinício automático e a conta continuar ativa, interrompe a instalação até teres uma janela de manutenção com a sessão encerrada. Não forces a saída e não alteres o LightDM.

```bash
pgrep -a -u adega-kiosk
```

```bash
cd "$HOME/adega-system-experience" &&
test "$(git rev-parse HEAD)" = 6374de1b9052602ef9abafed714459cdc56559aa &&
test -z "$(git status --porcelain)" &&
sudo /usr/bin/python -I -B scripts/system_experience.py install &&
sudo /usr/bin/python -I -B scripts/system_experience.py verify
```

O instalador impede escrita com processos da conta kiosk. Faz uma cópia dos quatro ficheiros substituídos em `/opt/adega-kiosk-pilot/.system-experience-backup`, verifica-a, instala seis ficheiros por substituição atómica individual e tenta reverter em caso de exceção durante a aplicação. Não há migrações de dados. A verificação confere o backup e os 42 ficheiros finais. Espera por **ADEGA System Experience · OK** e volta a entrar na sessão habitual da televisão.

### 4. Reverter

Fecha a sessão ADEGA como no passo 3. Usa a mesma revisão e o mesmo diretório, sem alterações locais.

```bash
cd "$HOME/adega-system-experience" &&
test "$(git rev-parse HEAD)" = 6374de1b9052602ef9abafed714459cdc56559aa &&
test -z "$(git status --porcelain)" &&
sudo /usr/bin/python -I -B scripts/system_experience.py rollback &&
sudo /usr/bin/python -I -B scripts/system_experience.py check
```

A reversão verifica o backup, recusa sobrescrever alterações desconhecidas nos seis destinos, repõe os quatro originais e retira os dois módulos novos. O backup passa a `.system-restored-<instante>`. Em caso de interrupção elétrica ou backup incompleto, mantém a sessão encerrada e investiga qualquer recusa de integridade. O rollback da interface não altera o estado escolhido no NetworkManager.

## Utilização e limites

**Barra superior.** O relógio e a data partilham a área com sinal, Ethernet ativa, volume ou silêncio, bateria e alimentação. A roda dentada continua a ser o único destino de foco desta zona. A barra usa o temporizador de 15 segundos existente e eventos de rede Gio agrupados. As leituras correm em segundo plano, sem novo serviço. Os indicadores podem demorar um ciclo a refletir uma alteração.

**Rede e Internet.** A intensidade pertence ao Wi-Fi. IPv4, gateway, DNS e velocidade pertencem à interface da rota principal identificada. Sem rota privada inequívoca, alguns dados podem faltar. A velocidade é a da ligação, não um teste de débito. O estado de Internet usa a verificação do NetworkManager quando ativa. Se estiver desativada ou sem resultados, o estado fica desconhecido. Não são contactados serviços externos adicionais para testar a Internet.

![Rede e Internet](system-experience/system-network.png)

A pesquisa usa o NetworkManager. Em redes guardadas podes consultar os perfis Wi-Fi visíveis, escolher um para voltar a ligar ou desligar a ligação atual. Os perfis existentes não são editados nem apagados. As redes novas abertas, WPA2 pessoal ou WPA3 SAE usam um perfil temporário em memória sem ligação automática. Para evitar guardar a palavra-passe, o perfil novo usa `psk-flags=2`. Os perfis temporários podem permanecer visíveis até ao reinício do NetworkManager. Redes empresariais, ocultas e WEP ficam fora deste fluxo.

**Sem Wi-Fi e sem SSH.** Usa um teclado físico para abrir Rede e Internet e ativar o interruptor. Prime Ctrl+Alt+F3, entra como imperador1k e executa `adega-autorizar` se o atalho de confiança já estiver instalado. Em alternativa usa o comando completo do passo 3. Valida a ação e o identificador, escreve `CONFIRMO` e, quando solicitado, introduz a palavra-passe da rede apenas no pedido do nmcli. Sai com `exit` e regressa com Ctrl+Alt e a tecla de função correspondente à VT gráfica identificada antes. Se necessário escolhe a rede guardada e autoriza a segunda operação. Esta aprovação local funciona sem rede e exige a conta do anfitrião. Não há sudo novo para o kiosk. Um bloqueio físico de rádio exige intervenção no equipamento.

[Confirmação antes de desligar](system-experience/system-confirm.png) · [Wi-Fi desligado](system-experience/system-offline.png)

**Energia.** O painel lê a primeira bateria interna disponível em sysfs. A saúde é a relação entre a capacidade de carga completa e a de origem. Autonomia, capacidade e alimentação desconhecidas ficam por preencher. Sem bateria, desaparece a percentagem da barra. Em descarga até 15%, surge um aviso de oito segundos quando o menu está livre, com reposição ao ligar à corrente ou atingir 20%. Sem mudanças à tampa, suspensão ou energia do sistema.

![Energia](system-experience/system-energy.png)

[Aviso de bateria fraca](system-experience/system-low.png)

**ADEGA Connect.** A prontidão do comando usa o estado recente do serviço local. O anúncio depende também do Avahi. O QR Android identifica o endereço privado e pode aparecer mesmo quando o comando está por confirmar. A app mantém a validação e autenticação. Para o acesso web, o diagnóstico contacta o IPv4 privado do Acer na porta 9445 com SNI e validação normal do certificado de adega-connect.duckdns.org. Consulta a página Remote Web, a saúde da ponte e o catálogo de jogos. Um catálogo acessível não garante uma partida completa nem testa WebSockets. A ausência de confirmação também pode refletir uma falha da camada HTTPS.

![Entradas por plataforma](system-experience/system-connect.png)
![Diagnóstico com DNS público](system-experience/system-diagnostics.png)

Se o nome resolver para um IP público, o servidor privado pode continuar a responder corretamente. O QR do Safari só aparece quando o nome resolve exclusivamente para o IPv4 privado atual no Acer e a página e a saúde web estão validadas. Confirma também o DNS do iPhone. A interface não corrige DNS, não abre portas e não ignora certificados. Para comparar os resultados na conta de manutenção com a sessão da televisão ativa, executa o diagnóstico de leitura na cópia verificada.

```bash
cd "$HOME/adega-system-experience" &&
getent ahosts adega-connect.duckdns.org
python -B -c 'from adega_ui.telemetry import diagnostics; ip,ready,published,_,details,ios=diagnostics(); print(ip,ready,published,details,bool(ios))'
```

A visibilidade do ficheiro de estado pode diferir entre contas. Não alteres permissões.

## Relatório de validação

GTK 3 real em Xvfb com gestor de janelas Xfwm4 e D-Bus isolado. Os PNG são capturas diretas destas sessões. Os sensores, rede, disponibilidade dos serviços e dados do QR nas capturas são de teste. Não uses o QR de demonstração para emparelhar.

| Resolução | Suíte completa | Captura |
|---|---|---|
| 1280 × 720 | 59 passaram em 19,367 s | [Início](system-experience/menu-720.png) |
| 1366 × 768 | 59 passaram em 18,162 s | [Rede](system-experience/rede-768.png) |
| 1920 × 1080 | 59 passaram em 20,620 s | [Início](system-experience/system-menu.png) |

- Exercitados no GTK o foco, navegação, transição do interruptor, cancelamento e confirmação, estado desligado, reativação solicitada, indicador de carga e supressão de avisos repetidos. As ações privilegiadas foram intercetadas.
- Simulados sysfs sem bateria, periférico, corrente, carga e descarga, Ethernet, rádio desligado, Wi-Fi sem ligação, Internet limitada, portal, perda de IP, DNS vazio e público, timeout e certificado rejeitado. Testada a recusa de identificadores inválidos e de operações sobre interfaces ou perfis de outro tipo.
- Executados em diretório temporário com ficheiros extraídos do commit base os passos check, install, verify, rollback e novo check. Divergências no After Hours bloquearam check e install. Divergências no módulo de aprovação bloquearam verify e rollback. Não foi feita uma instalação privilegiada em /opt.
- Para repetir num ambiente Linux de teste com todo o histórico, GTK 3, PyGObject, Xvfb, xauth, xfwm4, wmctrl, D-Bus e qrencode, na raiz do repositório, executa o seguinte.

```bash
for size in 1280x720 1366x768 1920x1080; do
  mkdir -p "/tmp/adega-$size"
  SIZE="$size" ADEGA_PREVIEW="/tmp/adega-$size" sh scripts/test-x11.sh || break
done
```

**Validação física pendente.** Confirma legibilidade e ícones na TV, áudio e silêncio, leituras da bateria e alimentação, métricas e consumo no Acer. Testa o cancelamento e a expiração antes de autorizar uma troca de rede fora de uma partida. Confirma a reativação pela consola sem SSH, o perfil temporário e o regresso à rede guardada. Verifica a descoberta e o QR no Android, o certificado público e o Safari na rede local. Termina com uma partida After Hours completa e uma retoma do comando. O código do After Hours, os jogos, os perfis existentes, o arranque, o router e os certificados ficaram intactos.

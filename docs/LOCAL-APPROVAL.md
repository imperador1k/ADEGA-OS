# ADEGA — fundo dos seletores e autorização local

Base: c02e386741e13b90c6ad2ed21043e7d83a294e27. A janela, conteúdo, lista e viewport do seletor usam fundos opacos explícitos, incluindo o nome CSS da janela; títulos e texto têm contraste explícito. Preserva as opções e a lógica anterior.

O pedido de terminar sessão passa pelo mesmo canal local de aprovação que Wi-Fi e energia. O anfitrião autoriza através da conta pessoal. Não se recolhe a palavra-passe Linux no GTK/X11 partilhado. Não se adicionam serviços privilegiados, regras sudoers, credenciais, PINs ou permissões de rede. O SSH continua como alternativa. A entrada local é numa consola virtual separada, não num modal ADEGA. Esta abordagem não impede todos os modos de terminar uma sessão Linux (por exemplo, comandos físicos do sistema); protege a opção no menu.

## Preparação
```bash
git clone --branch fix/adega-picker-local-approval --single-branch https://github.com/imperador1k/ADEGA-OS.git ~/adega-local
cd ~/adega-local
python -I -B scripts/deploy.py source
python -B -m unittest discover -s tests -p test_settings.py -v
sudo python -I -B scripts/local_approval.py check
```

Antes de instalar a atualização, confirmar que a consola local funciona (teclado físico, Ctrl+Alt+F3, login com a conta imperador1k; verificar a VT gráfica por `loginctl list-sessions` e `loginctl show-session ID -p VTNr`). Regressar à sessão gráfica com Ctrl+Alt+F<número>. Se necessário, iniciar getty@tty3.service a partir da conta de manutenção. Não modificar getty/autologin por tentativa.

## Instalar
Com a sessão ADEGA parada (LightDM parado, sem processos de adega-kiosk):
```bash
cd ~/adega-local
sudo python -I -B scripts/local_approval.py install &&
sudo python -I -B scripts/local_approval.py verify
```
O instalador só modifica os quatro ficheiros de aplicação; backup em .local-auth-backup. Para tornar o comando curto disponível localmente, verificar o conteúdo de scripts/adega-autorizar e instalar sem sobrescrever outro comando:
```bash
sudo test ! -e /usr/local/bin/adega-autorizar &&
sudo install -o root -g root -m 0755 scripts/adega-autorizar /usr/local/bin/adega-autorizar
sudo systemctl start lightdm
```
Se /usr/local/bin não estiver no PATH, usar o caminho absoluto. Em caso de conflito, não sobrescrever.

## Uso sem SSH
1. Escolher Wi-Fi, Energia ou Terminar sessão ADEGA no menu. O pedido tem 2 minutos de validade.
2. Com teclado físico, Ctrl+Alt+F3 para consola Linux, entrar como imperador1k (se necessário).
3. Executar adega-autorizar. Introduzir a palavra-passe habitual no sudo. Conferir operação; escrever CONFIRMO. Para Wi-Fi, nmcli solicita a palavra-passe da rede na consola, se necessário.
4. Regressar à VT gráfica identificada. Se foi pedido encerramento/reinício, aguardar; se foi pedido terminar sessão, deverá surgir o login ou reinício de sessão consoante LightDM. Escrever exit na consola pessoal após utilização (antes de voltar à sessão gráfica, se aplicável).

Se a operação expirar, regressar e repetir. Não fotografar nem enviar palavras-passe. Um teclado físico e acesso ao ecrã da consola são necessários. A futura autorização nativa na televisão exige isolamento efetivo da entrada remota e de outros clientes X11, ou outro canal autenticado do anfitrião.

## Reversão
Parar LightDM, aguardar fim da sessão e executar sudo python -I -B scripts/local_approval.py rollback. O helper curto continua compatível com a aprovação anterior de rede/energia; pode ser removido pelo proprietário se foi instalado por este procedimento. Não altera boot, Firefox, jogos, Android, TLS, políticas ou sessões do sistema.

Estado: implementação e testes incluídos, ainda não executados no Acer nem em GTK virtual. Testar fundo dos quatro seletores, autorização local, recusa/expiração, saída de sessão e Wi-Fi. O teste de parsing não substitui a validação de uma operação real.

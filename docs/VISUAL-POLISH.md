# ADEGA Visual Polish

Base: Smart Experience 4eb2a5990070bfd719c42dfe95e283abb3c4dc3d, após a integração Web Games.

O CSS anterior atribuía um fundo a todos os boxes descendentes do painel, incluindo contentores dentro dos botões. Retirámos essa regra e tornámos transparentes os contentores estruturais, texto e ícones. O fundo opaco pertence ao painel e às superfícies de interação. Os quatro seletores (cenário, ambiente, resolução/frequência e saída de áudio) usam linhas ADEGA e uma lista modal própria, com escolha atual, cancelamento e navegação. A atualização periódica não reconstrói o painel enquanto a lista está aberta. A lógica de guardar, som, autorização e reversão de modo mantém-se.

## Preparação
```bash
git clone --branch feature/adega-smart-experience-visual-polish --single-branch https://github.com/imperador1k/ADEGA-OS.git ~/adega-visual
cd ~/adega-visual
python -I -B scripts/deploy.py source
python -B -m unittest discover -s tests -p test_smart.py -v
sudo python -I -B scripts/visual.py check
```

Antes da instalação, testar GTK em ambiente virtual (requer Xvfb, xfwm4, wmctrl, PyGObject, GTK3 e dependências do launcher):
```bash
for size in 1280x720 1366x768 1920x1080; do
    SIZE="$size" sh scripts/test-x11.sh || break
done
```
O teste GTK contém seleção, cancelamento e regresso do foco. Para capturas, usar ADEGA_PREVIEW com uma pasta absoluta criada previamente e executar scripts/test-x11.sh. Nenhum destes ensaios foi executado pelo autor desta alteração; não há capturas reais novas.

## Instalação incremental
Fechar aplicações e parar LightDM a partir de SSH como imperador1k. Esperar que pgrep -a -u adega-kiosk não devolva processos. Executar:
```bash
cd ~/adega-visual
sudo python -I -B scripts/visual.py install &&
sudo python -I -B scripts/visual.py verify
```
Se ambos passarem, sudo systemctl start lightdm. Se falhar, não forçar. O instalador exige hashes exatos, guarda os ficheiros anteriores em .visual-backup e só altera settings.py, theme.css e o novo picker.py. Não altera boot, Firefox, jogos, ponte, rede, áudio ou preferências guardadas.

## Reversão
Parar LightDM, aguardar fim da sessão e executar sudo python -I -B scripts/visual.py rollback. Voltar a iniciar LightDM após confirmar sucesso. Validar visualmente todas as secções, navegação local e remota, lista longa de resoluções, cancelamento, áudio e preferências após fechar/reabrir.

# ADEGA Web Games

Atualização independente da branch Connect. Acrescenta duas áreas de topo, Festa e Cartas, sem modificar screen.py, as Definições, Spotify, a ponte, o Android ou o arranque. Os quatro atalhos numéricos existentes continuam 1–4; usar setas ou ponteiro para as novas áreas. Reutiliza os pictogramas e o cenário xadrez. Os jogos PC continuam em Jogar.

## Validação inicial (sem alterações no Acer)

```bash
git clone --branch feature/adega-web-games --single-branch https://github.com/imperador1k/ADEGA-OS.git ~/adega-web-games
cd ~/adega-web-games
python -I -B scripts/deploy.py source
sudo python -I -B scripts/web_games.py check
sudo find /opt /etc /usr/lib -name policies.json -print 2>/dev/null
```

Não substituir a política real pelo ficheiro de referência. Identificar a política ativa do Firefox restrito, incluindo possíveis links simbólicos, e confirmar o bloqueio global. O gerador lê JSON por stdin e apenas adiciona exceções HTTPS de anfitriões explícitos. Exemplo para um ficheiro real já confirmado (substituir CAMINHO pela localização efetiva):

```bash
sudo cat CAMINHO | python -I -B scripts/web_policy.py > "$HOME/adega-games-policies.json"
```

Comparar o resultado com a política real antes de instalação; guardar uma cópia protegida. A instalação da política deverá ser feita pelo proprietário após identificar a localização ativa. Não autorizar domínios externos genéricos, páginas de autenticação ou CDNs por antecipação. WebsiteFilter controla a navegação, não é uma firewall completa. Não alterar o navegador predefinido, DRM, extensões ou sessões.

## Instalar catálogo

Só após confirmar a política e com a sessão kiosk parada. Se houver autologin, parar temporariamente LightDM a partir de SSH. O instalador recusa processos kiosk ativos e um catálogo que não corresponda à versão de base. Não usar o instalador cinematográfico original. 

```bash
cd ~/adega-web-games
sudo python -I -B scripts/web_games.py install
sudo python -I -B scripts/web_games.py verify
```

Retomar LightDM se foi parado. Verificar os separadores, abrir cada cartão, criar uma sala privada, entrar por telefone, jogar e voltar à ADEGA. Confirmar que um site não autorizado continua bloqueado. Em particular, JoTo Party e a transição de Gartic TV precisam de confirmação real; não foi possível verificar todas as rotas interativas por pesquisa. Gartic Phone, PlayingCards.io e Codenames podem exigir páginas individuais dos participantes em vez de um modo TV dedicado. Não introduzir credenciais em sites não verificados.

Reverter apenas o catálogo com a sessão parada: `sudo python -I -B scripts/web_games.py rollback`. Restaurar a política original separadamente. Se outra atualização tiver modificado o catálogo, não forçar a instalação ou reversão; integrar a alteração na branch seguinte.

Estado: código preparado, sem ensaio GTK, Firefox ou partidas no Acer. Não amplia a lista remota de ações do Android; o touchpad pode navegar pelos cartões locais.

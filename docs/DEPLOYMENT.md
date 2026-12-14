# Atualização controlada no Acer

A aplicação instalada não foi modificada durante o desenvolvimento. Usar a conta pessoal de manutenção e a cópia revista da branch. Não dar sudo à conta adega-kiosk. Os comandos seguintes são para uma janela de manutenção decidida pelo proprietário.

## 1. Preparação

São necessários Arch Linux com Python 3.10 ou superior, PyGObject, GTK 3.24, GdkPixbuf com JPEG e SVG, Fontconfig, X11, Xfwm4, xfconf-query, wmctrl, xdotool, pactl e o Firefox restrito já configurado. Fontconfig é usado para os tipos locais. A ausência da família ativa a alternativa do GTK. Os testes gráficos em isolamento precisam também de xvfb-run, Xvfb, xauth e dbus-run-session. Não é feita instalação de pacotes.

Num clone limpo, rever as alterações e confirmar a origem do código antes de executar qualquer operação administrativa.

```bash
git fetch origin
git switch feature/adega-os-cinematic-redesign
git status --short
git diff 01b08f6..HEAD -- launcher.py kiosk_remote.py adega_ui scripts
/usr/bin/python -I scripts/deploy.py source
```

O modo source valida os 31 ficheiros enumerados em scripts/release.json, a sintaxe Python e os recursos. Qualquer edição posterior requer revisão do manifesto. Guardar a revisão exata para permitir a reversão.

## 2. Verificar e instalar

Terminar a sessão ADEGA pela opção Manutenção. Evitar novos inícios de sessão durante a atualização. Fazer a verificação a partir da raiz do clone revisto. O modo check não instala ficheiros.

```bash
sudo /usr/bin/python -I scripts/deploy.py check
```

Confirmar a instalação em /opt/adega-kiosk-pilot. O instalador espera launcher.py e kiosk_remote.py idênticos a 01b08f6, sem adega_ui nem cópia pendente. Se já houver alterações no Acer, parar e compará-las com a base antes de preparar uma nova revisão. Não desativar as verificações.

```bash
sudo /usr/bin/python -I scripts/deploy.py install
sudo /usr/bin/python -I scripts/deploy.py verify
```

O instalador recusa operações de alteração com processos da conta kiosk ativos. Cria o diretório protegido .adega-cinematic-rollback na instalação, guarda os dois ficheiros originais e preserva os respetivos modos e proprietários. Adiciona adega_ui e substitui apenas os dois módulos revistos. O modo verify verifica os resumos e a proteção dos ficheiros instalados e da cópia. Uma exceção durante a substituição desencadeia uma tentativa de recuperação. As mudanças são atómicas por ficheiro, não para o conjunto em caso de corte de energia.

## 3. Ensaio

Voltar à sessão dedicada pelo LightDM. Confirmar os quatro menus, a aplicação Android, o retorno em ecrã inteiro e a reprodução da RTP Play. Testar a saída, a exigência de credenciais Linux e a indisponibilidade do comando na sessão pessoal. Consultar a [lista de aceitação](REDESIGN_REPORT.md).

O modo ambiente está desligado por defeito. A variável de ambiente ADEGA_AMBIENT_MINUTES=10 na sessão dedicada ativa-o após dez minutos. Aceita minutos inteiros de 1 a 999. A avaliação pode demorar até ao próximo ciclo do relógio, de 15 segundos. ADEGA_REDUCED_MOTION=1 reduz as animações. O instalador não edita os ficheiros da sessão para definir estas opções.

## 4. Reverter

Com a sessão dedicada encerrada, na mesma revisão do repositório, executar a partir da conta de manutenção.

```bash
sudo /usr/bin/python -I scripts/deploy.py rollback
sudo /usr/bin/python -I scripts/deploy.py check
```

A reversão verifica a cópia, recusa ficheiros inesperados na árvore instalada, repõe os dois originais e retira os recursos específicos desta atualização. A cópia temporária é consumida após a reposição. Se uma verificação falhar, preservar a cópia e investigar antes de continuar. Não substituir a pasta inteira nem copiar reference/firefox-policies.json sobre a política instalada.

## Diagnóstico

Se faltar uma aplicação, confirmar a instalação na conta dedicada e reiniciar a sessão. Se não houver controlo remoto, verificar a sessão, o áudio e o estado da ponte numa sessão de manutenção. Se a atualização não terminar, manter a conta kiosk desligada, verificar os ficheiros e usar o rollback antes de tentar nova instalação. Não partilhar o conteúdo bruto de logs.

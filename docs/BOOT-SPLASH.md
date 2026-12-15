# ADEGA — ecrã de arranque Plymouth

Tema independente do launcher, da ponte, da rede, das políticas Firefox e da sessão LightDM. Reutiliza a imagem existente `adega_ui/assets/scenes/sala.jpg`, o arco original `arch.svg` e as fontes já incluídas. Não gera uma nova identidade. Usa o módulo nativo two-step do tema spinner do Plymouth, preservando as animações e os diálogos de arranque do pacote. A imagem tem 480 × 270 px, fundo escuro e margens suaves; o indicador de atividade fica separado.

## 1. Preparar sem alterar o arranque

Na conta pessoal, num clone revisto desta branch. Instalar as dependências a partir de uma instalação Arch atualizada, sem fazer atualização parcial da base de dados de pacotes.

```bash
sudo pacman -S --needed plymouth python-pillow librsvg
python3 boot/plymouth/build_theme.py "$HOME/adega-plymouth"
```

O gerador não usa sudo, não modifica /boot, não descarrega imagens e recusa sobrescrever uma pasta de saída existente. Inspecionar `$HOME/adega-plymouth/watermark.png` e `adega.plymouth`. Confirmar que os PNG do spinner e dos diálogos existem.

```bash
test ! -e /usr/share/plymouth/themes/adega && sudo install -d -o root -g root -m 0755 /usr/share/plymouth/themes/adega &&
sudo cp -r --no-preserve=mode,ownership "$HOME/adega-plymouth/." /usr/share/plymouth/themes/adega/ &&
sudo chown -R root:root /usr/share/plymouth/themes/adega &&
sudo find /usr/share/plymouth/themes/adega -type d -exec chmod 0755 {} + &&
sudo find /usr/share/plymouth/themes/adega -type f -exec chmod 0644 {} +
plymouth-set-default-theme -l
```

Isto instala apenas os recursos; não seleciona o tema nem muda o kernel ou o initramfs.

## 2. Identificar o arranque antes de ativar

```bash
cat /proc/cmdline
findmnt /boot; findmnt /efi; findmnt /boot/efi
ls /etc/mkinitcpio.d/ 2>/dev/null
grep -nE '^[[:space:]]*HOOKS=' /etc/mkinitcpio.conf /etc/mkinitcpio.conf.d/*.conf 2>/dev/null
ls /boot/loader/entries/ /boot/grub/ /etc/kernel/cmdline 2>/dev/null
bootctl status --no-pager
lsblk -o NAME,FSTYPE,MOUNTPOINTS
```

Confirmar o carregador real, a montagem das partições, o método de criação do initramfs, espaço livre e se há volumes encriptados. Guardar os ficheiros atuais (configuração Plymouth, mkinitcpio, entrada do carregador e imagens necessárias), fora da pasta de execução, antes de alterações. Ter acesso físico e suporte de recuperação. Não alterar cegamente as opções de root/resume/encriptação.

Para mkinitcpio, acrescentar o hook `plymouth` segundo a ordem apropriada à configuração efetiva (depois de systemd quando utilizado e antes do hook de encriptação aplicável). Preservar os restantes hooks. Selecionar o tema com `sudo plymouth-set-default-theme adega`, reconstruir os initramfs com `sudo mkinitcpio -P` e verificar a conclusão antes de reiniciar. Acrescentar apenas `quiet splash` à linha de parâmetros do kernel, pelo procedimento do carregador real (GRUB, systemd-boot, UKI, etc.). Se GRUB, regenerar a configuração na localização real; se UKI, confirmar se é necessária nova reconstrução/assinatura. Não automatizar esta fase sem conhecer a instalação. Em caso de erro, não reiniciar; restaurar e reconstruir. Não ativar ocultação adicional de mensagens críticas.

Referência: https://wiki.archlinux.org/title/Plymouth e https://wiki.archlinux.org/title/Kernel_parameters

## 3. Validação e recuperação

Testar primeiro no Acer com acesso físico: imagem no HDMI e ecrã interno, arranque e encerramento, Esc para detalhes, eventuais pedidos de password, LightDM e autologin, SSH e os três serviços ADEGA. O firmware/UEFI e o carregador podem mostrar os seus próprios ecrãs antes do Plymouth. Não há garantia de transição sem flashes em todos os dispositivos.

Para diagnóstico num arranque, editar temporariamente a entrada do carregador e remover `quiet splash` sem alterar as outras opções. Caso necessário, usar o suporte de recuperação. Para reversão permanente, restaurar a configuração anterior do carregador, o tema anterior e a configuração de initramfs; reconstruir conforme o método original. Só remover a pasta do tema após desativar a referência a adega e regenerar as imagens.

Estado: gerador e instruções preparados; renderização com os recursos reais, execução Plymouth, integração do initramfs e ensaio físico ainda não realizados. Não altera a instalação atual automaticamente.

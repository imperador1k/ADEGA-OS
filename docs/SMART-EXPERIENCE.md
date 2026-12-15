# ADEGA Smart Experience · primeira etapa

Base: feature/adega-web-games. O catálogo, políticas do Firefox, Spotify, ADEGA Connect, ponte, serviços e Plymouth ficam intactos. Não é uma alteração completa da arquitetura de autorizações.

## Entregue
- Cruz no canto superior direito das Definições e Escape para fechar; Manutenção transferida para Energia, mantendo o diálogo de confirmação e o login Linux.
- Barra de volume, mute e seleção de saídas reais na sessão sem sudo; alterações agrupadas, leitura periódica e preservação dos controlos.
- Pesquisa Wi-Fi na abertura e a cada aproximadamente 20 segundos (sujeita a permissões do NetworkManager), sinal, segurança, IP e perfis visíveis. A aprovação SSH existente continua para ligar a redes e energia. A sessão de manutenção continua como alternativa local.
- Modos XRandR anunciados pelo único ecrã ativo. Ensaio de resolução/frequência com processo independente de reversão após 15 s ou EOF; não persiste modos nem altera topologia. Em caso de remoção do cabo, falha do X11 ou do próprio processo de recuperação, pode ser necessário intervir fisicamente.
- Personalização do cenário inicial, redução de movimento e modo ambiente (0/5/10/15 min), preferências guardadas na conta dedicada.
- Atalhos 1–6 para as páginas, foco inferior regressa à roda dentada.

## Ainda não entregue
Não recolher credenciais administrativas na sessão X11 partilhada com o navegador e a injeção de entrada remota. Polkit sozinho não garante isolamento contra outros clientes X11. Para gestão administrativa inteiramente local será necessária uma sessão de autenticação separada/protegida, com validação da suspensão de entrada remota, ou outra arquitetura equivalente. Não adicionámos sudoers ou permissões Polkit. Liga/desliga Wi-Fi, gestão de autoligação e password local dentro da ADEGA ainda não implementados. Também faltam alternância de múltiplos ecrãs, escala independente, persistência de modos, indicador global de volume sobre outras apps e ensaios reais. A seleção de saída define a saída padrão; a migração de streams existentes depende do servidor de áudio.

## Instalação experimental
Como imperador1k, pelo SSH, com acesso físico. Não executar os instaladores originais.

```bash
git clone --branch feature/adega-smart-experience --single-branch https://github.com/imperador1k/ADEGA-OS.git ~/adega-smart
cd ~/adega-smart
python -I -B scripts/deploy.py source
python -B -m unittest discover -s tests -p test_smart.py -v
sudo python -I -B scripts/smart.py check
```

Antes da instalação, testar GTK em ambiente virtual conforme scripts/test-x11.sh; rever a configuração de dependências. Se o teste ou check falhar, parar. Quando o launcher estiver fechado, parar LightDM e esperar até `pgrep -a -u adega-kiosk` não apresentar processos. Não terminar a conta de manutenção. Depois:

```bash
cd ~/adega-smart
sudo python -I -B scripts/smart.py install &&
sudo python -I -B scripts/smart.py verify
sudo systemctl start lightdm
```

Se o instalador falhar, verificar a causa; reativar LightDM para regressar à interface quando os ficheiros estiverem numa versão coerente. Backup: /opt/adega-kiosk-pilot/.smart-backup. Para rollback, parar novamente a sessão e executar `sudo python -I -B scripts/smart.py rollback`. O instalador verifica o catálogo da versão de jogos mas nunca o modifica. Não altera configurações administrativas. Não apagar as preferências do utilizador durante rollback.

## Validação física
Testar primeiro áudio e foco por teclado/touchpad, procura automática sem rede, ligação por método existente, QR após mudança de IP, modo de imagem e reversão sem confirmar (com HDMI e teclado local acessível), aparência após reinício, saída de Manutenção, todas as páginas e retorno do Firefox. Testar 720p, 1366×768 e 1080p. Os testes novos estão incluídos mas não foram executados pelo autor desta alteração; também não foram produzidas capturas reais.

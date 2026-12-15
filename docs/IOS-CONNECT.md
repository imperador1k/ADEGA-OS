# ADEGA Connect — Android e iOS

Base de instalação: fix/adega-picker-local-approval (de1a1a5). Mantém QR Android ADEGA:1:IP. O QR iOS contém apenas https://adega-connect.duckdns.org:9445/. Só é mostrado se o Core responder através do HTTPS público no IP privado atual e o DNS do Acer resolver exclusivamente esse IP. Não usa -k, não modifica DNS, não lê chaves nem tokens. O estado local do Acer não garante acesso pelo iPhone (DNS distinto, isolamento Wi-Fi, etc.). O endereço temporário do hotspot não será publicado.

## Instalar

```bash
git clone --branch feature/adega-ios-connect --single-branch https://github.com/imperador1k/ADEGA-OS.git ~/adega-ios-connect
cd ~/adega-ios-connect
python -I -B scripts/deploy.py source
python -B -m unittest discover -s tests -p test_web_connect.py -v
sudo python -I -B scripts/ios_connect.py check
```

Se o check falhar, não forçar: a base instalada deve ser Local Approval. Parar LightDM via SSH e confirmar que pgrep -a -u adega-kiosk não devolve processos. Depois:

```bash
sudo python -I -B scripts/ios_connect.py install &&
sudo python -I -B scripts/ios_connect.py verify
```

Voltar a iniciar LightDM. Reversão: parar LightDM, aguardar fim da sessão e executar sudo python -I -B scripts/ios_connect.py rollback, reiniciar LightDM. Backup independente .ios-connect-backup. Só settings.py e web_connect.py são alterados. 

Testes unitários e verificação de hashes preparados; ainda não executados no Acer. Testar visualmente o painel a 720p e 1080p, QR Android e leitura com iPhone após configurar DNS definitivo. Não publicar a ligação Vercel antes do teste real.

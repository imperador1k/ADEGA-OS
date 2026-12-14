# ADEGA OS

Menu de entretenimento para televisão em Python e GTK 3.24. O launcher continua a correr na sessão dedicada do Acer.

![Início da ADEGA no ecrã virtual](docs/screens/home.webp)

**[Galeria e relatório da revisão](docs/REDESIGN_REPORT.md)** · [Instalação e reversão](docs/DEPLOYMENT.md) · [Navegação e arquitetura](docs/GTK_ARCHITECTURE.md)

A imagem mostra o GTK em Xvfb com disponibilidade simulada. A sala é uma ilustração da identidade ADEGA. A validação no Acer continua pendente.

## Usar o menu

Usa as setas para escolher e Enter para abrir. Sobe a partir da primeira fila para escolher a categoria. As teclas 1 a 4 abrem Início, Ver, Ouvir e Jogar. Com uma aplicação aberta, usa **← ADEGA** ou a ação de regresso do comando Android. A manutenção termina a sessão e devolve o controlo ao gestor de início de sessão Linux.

## Rever antes da instalação

```bash
python3 -I scripts/deploy.py source
python3 -m unittest discover -s tests -v
sh scripts/test-x11.sh
```

O primeiro comando verifica os recursos. O segundo executa os testes independentes e ignora os que precisam do ecrã isolado. O terceiro executa o conjunto completo com Xvfb, xauth, Xfwm4, D-Bus, wmctrl, GTK3 e PyGObject. Consultar [segurança](docs/SECURITY_REGRESSION.md), [desempenho](docs/PERFORMANCE.md) e [sistema visual](docs/DESIGN_SYSTEM.md). Não executar o launcher como root nem numa sessão pessoal.

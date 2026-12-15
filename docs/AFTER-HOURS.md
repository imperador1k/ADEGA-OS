# ADEGA Originals · After Hours

[Instalação no Acer, API e guia de ensaio](https://github.com/imperador1k/Adega/blob/feature/adega-after-hours/docs/after-hours/README.md)

A partir de d507f62. A área Jogar preserva as três aplicações PC e acrescenta um cartão independente. Os comandos permitidos na ponte continuam iguais. A integração não lança outro browser, não toca em Plymouth, Firefox, LightDM ou UKI e não recebe credenciais do Core. A janela ocupa o ecrã, usa o cenário de xadrez e regressa com Esc ou Voltar. O anfitrião encerra a sala separadamente no Remote Web.

O cliente GTK lê o estado público da TV a cada 850 ms, numa tarefa sem sobreposição. Abre uma ligação HTTPS ao IPv4 privado do próprio Acer e valida o nome adega-connect.duckdns.org. O QR usa esse nome para os jogadores. O som sintetizado requer paplay. A opção Silêncio também silencia os exercícios de ouvido. As animações seguem inicialmente a preferência do menu.

## Capturas

Execução GTK real em Xvfb a 1920 × 1080. Estados de teste do motor com participantes fictícios. A ligação à API foi substituída por estes estados no ensaio visual. O PIN não é de uma sala ativa.

![Espera](after-hours/lobby.png)
![Pergunta](after-hours/answer.png)
![Revelação](after-hours/result.png)
![Pódio](after-hours/podium.png)
![Roleta](after-hours/spin.png)

## Validação

45 testes passaram por resolução a 1280 × 720, 1366 × 768 e 1920 × 1080. O teste herdado de catálogo ainda comparava os jogos web já existentes com o conjunto anterior à sua introdução. Mantém-se o hash dos comandos originais e verifica-se também o conjunto completo da base iOS. O instalador verifica o catálogo e os hashes de screen.py e theme.css antes da troca. O ensaio de reversão numa árvore temporária incluiu a recusa de ficheiros alterados.

A verificação incremental inclui também system.py, widgets.py e web_connect.py. Uma instalação sem o suporte iOS esperado fica bloqueada antes da troca. O teste adicional em tests/test_after_install.py passou isoladamente e a sequência check, install, verify, rollback e check passou numa cópia da base d507f62.

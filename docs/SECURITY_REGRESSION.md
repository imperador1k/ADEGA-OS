# Segurança e regressões

## Evidência nesta revisão

- O catálogo preserva os argumentos da referência 01b08f6. O teste compara o resumo SHA-256 dos vetores completos. As seis entradas de navegador mantêm o Firefox restrito e as opções originais. A política com EncryptedMediaExtensions permanece em reference apenas para consulta.
- O Core, session.py, app_windows.py e reference não foram alterados. Continuam autorizados remotamente oito identificadores. As entradas locais adicionais não passam na validação de app.launch. Não foram criados endpoints, acessos à base de dados nem serviços.
- O adaptador GTK continua a enviar operações de interface por GLib.idle_add. O ensaio utilizou sockets privados temporários, verificação do UID de teste e janelas GTK inofensivas. Durante a manutenção, as ações são recusadas. A saída fecha a ponte e devolve 42 ao supervisor.
- Não se recolhem senhas Linux. Os erros visíveis não mostram comandos, caminhos ou exceções. O log local mantém stdout e stderr das aplicações lançadas e deve ser tratado como privado. O launcher recusa iniciar como root.
- A instalação não mexe em certificados, contas, systemd, LightDM, perfis, DRM ou regras de navegação. O modo de ensaio não simula autenticação no produto.

## Limites

X11 não constitui isolamento absoluto. O WindowTracker compara o conjunto atual de janelas com o observado antes de abrir a aplicação. Uma janela alheia criada posteriormente pode entrar no mesmo conjunto. Manter a sessão dedicada sem outros lançadores e testar diálogos e aplicações com várias janelas. O fecho usa wmctrl para os alvos. O cancelamento inicial sem janela só sinaliza o grupo criado para esse lançamento. Não há encerramento por nome de processo.

A verificação de disponibilidade é local e não garante rede, sessão iniciada no serviço ou reprodução DRM. A base inclui módulos de integração, sem a totalidade da infraestrutura em produção. A validação real dos UID, da ponte de produção, da conta dedicada, de LightDM e das políticas instaladas requer o Acer. O instalador pressupõe um repositório de confiança revisto pelo proprietário. O manifesto deteta diferenças de conteúdo e não autentica a origem da distribuição.

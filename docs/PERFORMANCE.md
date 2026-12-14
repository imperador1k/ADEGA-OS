# Desempenho medido

A comparação foi feita num ecrã virtual Xvfb a 1366 × 768, com Debian 13, GTK 3.24, Xfwm4 sem composição e Python do sistema. Cada coluna resulta de uma execução. Não houve ligação ao Acer nem arranque de serviços de produção. A carga do computador partilhado e as caches influenciam os resultados.

| Medida do processo | Base 01b08f6 | Revisão final |
| --- | ---: | ---: |
| Importação do launcher até map-event | 337,7 ms | 317,0 ms |
| Pico de memória residente | 40,7 MiB | 87,8 MiB |
| CPU em repouso, 3 s | 0,23% | 0,18% |
| CPU em 20 mudanças de página, 200 ms entre comandos | 10,98% | 11,11% |
| Mediana da chamada show_page | 5,36 ms | 0,76 ms |

A CPU representa tempo do processo em relação a um núcleo. Não inclui o servidor X nem o gestor de janelas. A mediana mede a atualização síncrona do estado e exclui a pintura posterior. O arranque não inclui o supervisor, a verificação de áudio ou a ponte. Não extrapolar estas diferenças para latência física ou taxa de imagens.

## Decisões

A primeira medição com transições em todas as mudanças atingiu 39,24% de CPU na sequência rápida. Desativar a mistura dos fundos em rajadas reduziu para 28,92%. Suspender também a animação dos botões nessa sequência levou aos 11,11% medidos. Abaixo de 380 ms entre mudanças substitui-se o cenário diretamente e as transições dos botões regressam após 400 ms de pausa. Acima de Full HD físico evita-se a mistura dos cenários. A opção de movimento reduzido mantém-se disponível.

As quatro páginas são reutilizadas. A memória adicional inclui cenas JPEG descodificadas, tipos de letra, pictogramas e widgets. O cache de SVG é limitado a 48 entradas. O modo ambiente é opcional e não precisa de mais um temporizador. O foco não altera o tamanho dos controlos. A inspeção das janelas decorre fora da thread GTK, com um único pedido de inspeção pendente.

## Repetir

Em cada diretório de código, apontar BENCH para o caminho absoluto do ficheiro scripts/benchmark.py da nova versão. Usar uma conta de ensaio sem privilégios e uma sessão virtual isolada.

```bash
export PYTHONPATH="$PWD" ADEGA_TEST_XVFB=1
export BENCH=/caminho/para/ADEGA-OS/scripts/benchmark.py
xvfb-run -a -s '-screen 0 1366x768x24 -nolisten tcp' dbus-run-session -- sh -c '
  xfwm4 --compositor=off &
  sleep 1
  python3 "$BENCH"
'
```

No Acer, repetir a frio e a quente, comparar a 720p e 1080p, percorrer as categorias com o Android, verificar o atraso até ao primeiro fotograma e observar a memória e a fluidez com o Spotify, o Firefox e jogos em funcionamento. Medir também o consumo total da sessão e a leitura à distância real.

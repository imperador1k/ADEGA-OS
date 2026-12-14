# Identidade visual da televisão

A sala surge antes dos atalhos. A fotografia ilustrativa ocupa o fundo superior, com luz à direita e texto à esquerda. O utilizador vê as aplicações sem ter de passar pelo título. Ver, Ouvir e Jogar mudam o cenário para cinema, gira-discos e xadrez. Os quatro cenários são imagens genéricas criadas para a identidade ADEGA, reaproveitadas do trabalho visual do portal. Não representam a sala real. O arco vem da mesma identidade. Os pictogramas SVG dos atalhos foram desenhados para este projeto.

## Tipografia e cor

O título usa Cormorant Garamond 600, com o último elemento em itálico. A navegação usa Manrope 500 e 700. Os ficheiros latinos foram convertidos para TTF com nomes internos Adega Serif e Adega Sans. Incluem licenças OFL em `adega_ui/assets/type`. Fontconfig regista-os apenas para o processo. Se falhar, o GTK usa Serif e Sans.

| Função | Aplicação |
| --- | --- |
| Fundo e superfícies | #140E0B, #1C1410 e #302119 |
| Hierarquia de leitura | #F3E9D7, #EADCC9 e #CDBBA4 |
| Seleção e foco | #C9A66B e #E8C88C |
| Atalhos | Pares de cores e tinta do pictograma em catalog.py |

A camada escura sobre os cenários protege o texto. A aplicação selecionada tem contorno de 3 unidades, reforço interior e ilustração mais luminosa. A categoria atual conserva o sublinhado enquanto o foco se desloca. Os botões de aplicação fornecem nome e descrição ao GTK. Uma aplicação ausente mostra «Indisponível» e pode explicar o motivo ao ser selecionada. A disponibilidade não desloca o foco.

## Como adaptar

A referência de `theme.css` é 1366 × 768. O gerador converte o sufixo u para píxeis lógicos antes de entregar a folha ao GTK. A escala usa a menor das razões de largura e altura. As margens laterais são de 5,2% e os intervalos entre aplicações são de 18 unidades. Título de 89, atalhos de 24, navegação de 19 e descrições de 15. Os botões usam raios de 12 a 16. O controlo flutuante é opaco para o Xfwm4 sem composição.

A mudança de fundo usa Gtk.Stack durante 210 ms. O foco usa transições GTK de 125 a 140 ms e a abertura usa Gtk.Revealer durante 130 ms. Em mudanças rápidas, a prioridade é a resposta ao comando. A opção GTK de redução de movimento e a variável ADEGA_REDUCED_MOTION=1 permitem desativar as animações. O contraste e o tamanho aparentes ainda devem ser verificados no televisor à distância do sofá.

# Reels Lab

Crie três versões de um vídeo vertical e descubra qual abertura teve o melhor resultado. O Reels Lab roda no seu computador e funciona sem conta da Meta. A publicação dos vídeos e a coleta dos Insights são manuais.

## Comece por aqui

1. Instale [Python 3.9 ou mais recente](https://www.python.org/downloads/) e [FFmpeg com ffprobe](https://ffmpeg.org/download.html). O FFmpeg precisa incluir `drawtext`, `libx264` e AAC. Em vídeos HDR, a conversão para SDR também requer `zscale` e `tonemap`. Use uma fonte instalada entre Arial Bold, DejaVu Sans Bold e Liberation Sans Bold.
2. Baixe o projeto pelo botão **Code → Download ZIP** e descompacte a pasta. Não abra o HTML diretamente.
3. No Mac, use **Reels Lab.command**. Se o arquivo veio sem permissão de execução, abra o Terminal na pasta do projeto e rode `python3 start.py`. No Windows, abra **Reels Lab.bat** ou execute `py -3 start.py`. No Linux, use `python3 start.py`.
4. O inicializador verifica os programas e abre [o app local](http://127.0.0.1:8765/). Deixe o terminal aberto durante o uso. Para encerrar, pressione Ctrl+C e aguarde a conclusão da exportação em andamento.

Não há pacotes Python adicionais. Se quiser apenas iniciar o servidor, use `python3 app.py`. A opção **Ver demonstração** mostra como comparar resultados com dados fictícios, sem alterar os seus testes.

## Crie o primeiro teste

Em **Novo teste**, escolha um vídeo próprio de até 3 minutos e 300 MB. São aceitos MP4, MOV, WebM, MKV e AVI que o FFmpeg consiga ler. Dê um nome ao teste e escreva três aberturas diferentes. Para facilitar a leitura, use frases curtas, sem emojis, de até 100 caracteres.

| Opção | Vídeo | Áudio quando presente |
| --- | --- | --- |
| Alta qualidade | H.264, CRF 18, preset fast | AAC a 192 kb/s |
| Compacta | H.264, CRF 23, preset veryfast | AAC a 128 kb/s |

As duas opções geram MP4 em 1080 × 1920 por padrão. O vídeo mantém a proporção e, quando sobra espaço, ganha um fundo desfocado. Uma fonte pequena pode ser ampliada, mas o aumento de resolução não recupera detalhes perdidos. A prévia do formulário simula a abertura. Confira nos arquivos finais a posição e a quebra do texto, que fica visível nos primeiros três segundos.

Clique em **Gerar três vídeos**. Acompanhe a versão em processamento e, ao terminar, revise A, B e C. O app processa um teste por vez. Se precisar recarregar a página após o envio, o navegador tenta retomar o acompanhamento. Use os botões de download para levar os vídeos ao celular e conferir legibilidade e sincronia antes de publicar.

## Compare com o mesmo tempo no ar

1. Publique manualmente os Reels em condições semelhantes. Evite mudar a legenda ou a edição entre as versões.
2. Em **Registrar métricas**, informe quando cada Reel foi publicado e, se quiser, o link HTTPS. Os horários seguem o relógio local. O painel calcula a previsão de coleta a partir da publicação de cada versão.
3. Selecione **24 h**, **48 h** ou **72 h** e copie os valores acumulados de cada Reel dos Insights. Use zero se o resultado for zero. Deixe ausentes os números que a plataforma não mostrar. Salve as métricas.
4. Em **Resultados**, escolha retenção em 3 segundos, visualizações, alcance, tempo médio assistido ou interações. O gráfico destaca a maior medida somente com as três versões preenchidas na mesma janela. Empates são indicados. A diferença de retenção é expressa em pontos percentuais.
5. Use **Exportar CSV** para baixar os nove registros do teste. O arquivo usa UTF-8, ponto e vírgula como separador e vírgula decimal.

O destaque descreve os valores registrados. Horário, público e distribuição podem influenciar a comparação. Repita o teste antes de atribuir o resultado apenas ao gancho.

## Dados e privacidade

- Cada teste concluído fica em `renders/<id>/`, com três MP4s e um `batch.json`. Faça uma cópia de `renders/` antes de mudar o projeto de lugar. Os vídeos e as métricas não são enviados ao GitHub.
- A cópia temporária do vídeo de entrada é removida após o processamento. Uma queda de energia ou interrupção forçada pode deixar arquivos parciais fora do histórico. Seu arquivo original permanece na pasta de origem.
- O app escuta em `127.0.0.1`. Use em um computador confiável, com arquivos seus. Não exponha o servidor à internet. Não há login ou separação de usuários no mesmo computador.
- Pastas antigas sem `batch.json` ficam preservadas, mas não aparecem automaticamente. Para importar um lote anterior de três MP4s, use a função `storage.import_batch` documentada no código e testada em `test_app.py`. Ela copia os arquivos sem recodificá-los.
- Configure `REELS_LAB_DIR` para escolher a pasta de dados, `REELS_LAB_PORT` para mudar a porta e `REELS_LAB_SIZE` para alterar a resolução de saída (por exemplo, `720x1280`). Use apenas uma instância do servidor por pasta de dados.

## Desenvolvimento

A interface usa HTML, CSS e JavaScript locais. A API usa a biblioteca padrão do Python e chama FFmpeg e ffprobe. Para validar a API, os lançadores e a exportação, execute `python3 -m unittest discover -v`. Os testes de vídeo usam arquivos temporários gerados pelo FFmpeg. Para verificar a comparação e a exportação CSV, use `node --test test_dashboard.js` com Node.js 18 ou posterior. Node.js é necessário apenas para esses testes.

Projeto independente distribuído sob [licença MIT](LICENSE).

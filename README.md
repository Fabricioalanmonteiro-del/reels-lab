# Reels Lab

Transforme um vídeo em três Reels com aberturas diferentes. O app gera os MP4s no seu computador e permite comparar os resultados depois de 24, 48 e 72 horas. A publicação no Instagram e a coleta dos Insights são manuais.

## Abra o app

1. Instale [Python 3.9 ou mais recente](https://www.python.org/downloads/) e uma distribuição completa do [FFmpeg com ffprobe](https://ffmpeg.org/download.html). A exportação usa `drawtext`, `libx264` e AAC. Para material HDR, o FFmpeg também precisa de `zscale` e `tonemap`.
2. Baixe o projeto pelo botão **Code → Download ZIP** no GitHub e descompacte a pasta. No macOS, abra **Reels Lab.command**. No Windows, abra **Reels Lab.bat**. No Linux ou se o duplo clique falhar, abra um terminal na pasta e rode `python3 start.py` ou, no Windows, `py -3 start.py`.
3. O inicializador abre [o painel no navegador](http://127.0.0.1:8765/). Mantenha a janela do inicializador aberta durante o uso. Pressione Ctrl+C para encerrar. Em **Ver demonstração**, você pode experimentar a comparação com dados fictícios.

O editor e a exportação usam a biblioteca padrão do Python. Para desenhar o texto, o app procura fontes do sistema como Arial Bold, Georgia Bold, Courier New Bold e Impact. No Linux, o pacote de fontes DejaVu fornece alternativas para as quatro famílias.

## Monte as três aberturas

1. Em **Novo teste**, escolha um MP4, MOV, WebM, MKV ou AVI de até 3 minutos e 300 MB. Dê um nome ao teste e escreva três ganchos diferentes de até 100 caracteres. Prefira frases que dê para ler em três segundos e evite emojis.
2. Em **Design**, escolha um estilo pronto entre **Essencial**, **Editorial**, **Impacto** e **Minimal**. Ajuste a fonte, o tamanho, a posição e as cores disponíveis para cada estilo. Para a entrada, escolha **Estático**, **Dissolver**, **Deslizar** ou **Pulso**. O editor indica quando o contraste pode dificultar a leitura.
3. Alterne entre **A**, **B** e **C** na prévia e reproduza a abertura. Os três ganchos compartilham o mesmo estilo para facilitar a comparação. Em um teste concluído, **Novo com este estilo** usa os ajustes como ponto de partida para outro vídeo.
4. Escolha **Alta qualidade** ou **Compacta** e clique em **Gerar três vídeos**. Ao terminar, assista às versões e baixe os MP4s. O app exporta em H.264, com áudio AAC quando presente, e usa 1080 × 1920 por padrão. Preserva a proporção do vídeo e preenche o espaço livre com um fundo desfocado.

## Ative as sugestões de IA, se quiser

Instale e abra o [Ollama](https://ollama.com/download). No terminal, execute o comando abaixo uma vez para baixar o modelo. Se o serviço não iniciar com o sistema, use `ollama serve` em outra janela. O Reels Lab procura o modelo local na porta 11434. [Modelo Qwen3 de 4 bilhões de parâmetros](https://ollama.com/library/qwen3:4b) · [Comandos do Ollama](https://docs.ollama.com/cli)

```sh
ollama pull qwen3:4b
```

Com o Ollama em execução, abra **Novo teste** e clique em **Sugerir com IA**. Você pode selecionar um vídeo, escrever um resumo em **Adicionar contexto** ou combinar os dois. Abra **Conferir o que a IA leu** para revisar as fontes disponíveis. Clique em uma sugestão para aplicá-la ao campo correspondente ou em **Usar as três**. Todos os ganchos continuam editáveis.

- **Texto na tela**. O app lê até oito quadros com o Vision no macOS ou com o Tesseract, quando instalado com dados de português ou inglês. Textos rápidos, pequenos ou desfocados podem escapar. No macOS, alguns objetos e cenários também podem servir de pista.
- **Fala**. A transcrição em português é opcional. Em Macs com Apple Silicon, ela requer `mlx_whisper` e uma cópia local de `mlx-community/whisper-large-v3-turbo` no cache padrão do Hugging Face. O app detecta a instalação e usa os arquivos locais.
- **Resumo**. Se o trecho for silencioso ou a leitura não captar o assunto, descreva no contexto o que acontece em cena. Você também pode gerar ideias a partir de um resumo de até 800 caracteres antes de escolher o arquivo.

Revise nomes, números e afirmações antes de gerar os vídeos. O app executa uma análise ou uma exportação por vez e pede ao Ollama que libere a memória do modelo ao devolver as sugestões.

## Compare os resultados

Publique as versões em condições semelhantes. Em **Registrar métricas**, informe a data e a hora local de cada publicação e, se quiser, o link do Reel. O painel calcula os horários de coleta para cada versão.

Selecione **24 h**, **48 h** ou **72 h** e copie os totais acumulados dos Insights. Use zero para um resultado medido como zero e deixe em branco os dados indisponíveis. Em **Resultados**, escolha retenção em 3 segundos, visualizações, alcance, tempo médio assistido ou interações. Com as três medidas preenchidas na mesma janela, o painel indica o maior valor ou um empate. A diferença de retenção aparece em pontos percentuais.

**Exportar CSV** reúne as três versões nas três janelas em nove linhas. Horário, público e distribuição também influenciam os resultados. Repita o teste antes de atribuir a diferença ao gancho.

## Dados e privacidade

O servidor escuta em `127.0.0.1`. A análise usa cópias temporárias e envia somente o texto de contexto e o material extraído ao Ollama local. O histórico guarda os ganchos usados, o estilo, as métricas e os MP4s. Transcrições e materiais lidos pela IA ficam fora desse histórico.

Cada teste concluído fica em `renders/<id>/`, com três vídeos e um `batch.json`. Faça backup dessa pasta. Uma interrupção forçada pode deixar arquivos parciais. Pastas antigas sem `batch.json` podem ser importadas por meio de `storage.import_batch`.

Para mudar a pasta de dados, a porta ou a resolução de saída, configure respectivamente `REELS_LAB_DIR`, `REELS_LAB_PORT` e `REELS_LAB_SIZE`. A resolução aceita dimensões pares, como `720x1280`. Use uma instância do servidor por pasta de dados.

## Testes

Na pasta do projeto, rode a suíte Python e os testes da interface. Os testes de exportação usam vídeos temporários gerados pelo FFmpeg. Node.js 18 ou mais recente é necessário apenas para os testes JavaScript.

```sh
python3 -m unittest discover -v
node --test test_dashboard.js test_studio.js
```

Projeto independente distribuído sob a [licença MIT](LICENSE).
